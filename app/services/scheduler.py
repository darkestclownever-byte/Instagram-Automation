"""Background worker: publishes due reels and refreshes insights."""
from __future__ import annotations

import asyncio
import json
import random
import time
from datetime import datetime

from ..config import SCHEDULER_TICK
from ..db import execute, get_settings, log, one, query
from . import instagram
from .timing import best_slots, tz_for


def _parse_json(value, fallback):
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value or "")
    except (json.JSONDecodeError, TypeError):
        return fallback


def _simulated_metrics(reel: dict) -> dict:
    base = reel.get("predicted_reach") or 800
    reach = max(120, int(base * random.uniform(0.65, 1.45)))
    return {
        "reach": reach,
        "plays": int(reach * random.uniform(1.15, 1.9)),
        "likes": int(reach * random.uniform(0.04, 0.12)),
        "comments": int(reach * random.uniform(0.002, 0.012)),
        "saves": int(reach * random.uniform(0.004, 0.03)),
        "shares": int(reach * random.uniform(0.003, 0.025)),
        "simulated": True,
    }


class Scheduler:
    def __init__(self) -> None:
        self.task: asyncio.Task | None = None
        self.lock = asyncio.Lock()
        self.last_tick: float = 0.0
        self.status: str = "starting"
        self.last_message: str = ""
        self._last_insight_sweep: float = 0.0

    # ── lifecycle ───────────────────────────────────────────────────────
    async def start(self) -> None:
        if self.task is None or self.task.done():
            self.status = "running"
            self.task = asyncio.create_task(self._loop(), name="reel-scheduler")
            log("scheduler", "Background scheduler start ho gaya")

    async def stop(self) -> None:
        if self.task and not self.task.done():
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        self.status = "stopped"

    async def _loop(self) -> None:
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # keep the loop alive no matter what
                self.status = "error"
                self.last_message = f"{type(exc).__name__}: {exc}"
                log("scheduler", self.last_message, level="error")
            await asyncio.sleep(SCHEDULER_TICK)

    # ── one pass ────────────────────────────────────────────────────────
    async def tick(self) -> None:
        async with self.lock:
            self.last_tick = time.time()
            settings = get_settings()
            self.status = "running"
            live = settings.get("publish_mode") == "live"

            due = query(
                "SELECT * FROM reels WHERE status='scheduled' AND scheduled_at IS NOT NULL "
                "AND scheduled_at <= ? ORDER BY scheduled_at ASC LIMIT 5",
                (time.time() + 2,),
            )
            for row in due:
                reel = dict(row)
                if live and self._published_last_24h() >= int(settings.get("daily_cap", 3) or 3):
                    self._postpone(reel, settings, "Daily cap reached")
                    continue
                await self._publish(reel, settings)
                if live:
                    break

            if live and settings.get("auto_refresh_insights"):
                if time.time() - self._last_insight_sweep > 900:
                    self._last_insight_sweep = time.time()
                    await self._refresh_insights(settings)

            self.status = "idle"

    def _published_last_24h(self) -> int:
        row = one(
            "SELECT COUNT(*) AS n FROM reels WHERE status='published' AND published_at >= ?",
            (time.time() - 86400,),
        )
        return int(row["n"]) if row else 0

    def _postpone(self, reel: dict, settings: dict, reason: str) -> None:
        taken = [
            datetime.fromtimestamp(float(r["scheduled_at"]), tz=tz_for(settings))
            for r in query("SELECT scheduled_at FROM reels WHERE scheduled_at IS NOT NULL AND id<>?", (reel["id"],))
        ]
        slot = best_slots(settings, 1, reel.get("niche") or "general", taken)
        if not slot:
            return
        execute(
            "UPDATE reels SET scheduled_at=?, slot_reason=?, updated_at=? WHERE id=?",
            (slot[0]["ts"], f"{reason} — next best slot", time.time(), reel["id"]),
        )
        log("schedule", f"Reel #{reel['id']} postponed: {reason}", reel_id=reel["id"])

    async def _publish(self, reel: dict, settings: dict) -> None:
        rid = reel["id"]
        execute("UPDATE reels SET status='publishing', updated_at=? WHERE id=?", (time.time(), rid))
        log("publish", f"Publishing reel #{rid} ({settings.get('publish_mode')})", reel_id=rid)
        try:
            if settings.get("publish_mode") == "live":
                url = instagram.public_video_url(settings, reel)
                if not url:
                    raise instagram.IGError(
                        "Public video URL nahi hai. Har reel me video_url do ya "
                        "PUBLIC_MEDIA_BASE_URL set karo (Meta khud video download karta hai)."
                    )
                limit = await instagram.publishing_limit(settings)
                if limit["usage"] >= limit["total"]:
                    raise instagram.IGError(
                        f"24h publishing limit khatam ({limit['usage']}/{limit['total']}). Kal try karo."
                    )
                thumb = None
                if str(reel.get("cover_note") or "").strip().isdigit():
                    thumb = int(str(reel["cover_note"]).strip())
                res = await instagram.publish_reel(
                    settings,
                    video_url=url,
                    caption=reel.get("caption") or "",
                    share_to_feed=bool(settings.get("share_to_feed", True)),
                    audio_name=reel.get("audio_name") or "",
                    collaborators=reel.get("collaborators") or "",
                    cover_url=reel.get("cover_url") or "",
                    thumb_offset=thumb,
                )
                metrics = {}
                try:
                    metrics = await instagram.media_metrics(settings, res["media_id"])
                except instagram.IGError:
                    metrics = {}
                execute(
                    "UPDATE reels SET status='published', published_at=?, ig_media_id=?, "
                    "permalink=?, metrics=?, metrics_at=?, last_error='', updated_at=? WHERE id=?",
                    (time.time(), res["media_id"], res["permalink"],
                     json.dumps(metrics), time.time(), time.time(), rid),
                )
                log("publish", f"Reel #{rid} live → {res['permalink'] or res['media_id']}", reel_id=rid)
            else:
                metrics = _simulated_metrics(reel)
                execute(
                    "UPDATE reels SET status='published', published_at=?, ig_media_id=?, "
                    "permalink=?, metrics=?, metrics_at=?, last_error='', updated_at=? WHERE id=?",
                    (
                        time.time(),
                        f"dryrun_{rid}",
                        f"https://www.instagram.com/reel/dry-run-{rid}/",
                        json.dumps(metrics),
                        time.time(),
                        time.time(),
                        rid,
                    ),
                )
                log("publish", f"Reel #{rid} dry-run publish ho gaya (simulated metrics)", reel_id=rid)
        except Exception as exc:  # noqa: BLE001
            attempts = int(reel.get("attempts") or 0) + 1
            msg = str(exc)[:900]
            if attempts < 3:
                self._postpone(reel, settings, f"Retry {attempts}: {msg[:120]}")
                execute(
                    "UPDATE reels SET status='scheduled', attempts=?, last_error=?, updated_at=? WHERE id=?",
                    (attempts, msg, time.time(), rid),
                )
                log("publish", f"Reel #{rid} fail ({attempts}/3) — rescheduled", msg, "warn", rid)
            else:
                execute(
                    "UPDATE reels SET status='failed', attempts=?, last_error=?, updated_at=? WHERE id=?",
                    (attempts, msg, time.time(), rid),
                )
                log("publish", f"Reel #{rid} failed permanently", msg, "error", rid)

    async def _refresh_insights(self, settings: dict) -> None:
        rows = query(
            "SELECT * FROM reels WHERE status='published' AND ig_media_id NOT LIKE 'dryrun_%' "
            "AND published_at >= ? AND (metrics_at IS NULL OR metrics_at < ?) LIMIT 5",
            (time.time() - 14 * 86400, time.time() - 900),
        )
        for row in rows:
            try:
                metrics = await instagram.media_metrics(settings, row["ig_media_id"])
            except instagram.IGError as exc:
                log("insights", f"Insights fetch fail (reel #{row['id']})", str(exc), "warn", row["id"])
                continue
            if metrics:
                execute(
                    "UPDATE reels SET metrics=?, metrics_at=?, updated_at=? WHERE id=?",
                    (json.dumps(metrics), time.time(), time.time(), row["id"]),
                )


scheduler = Scheduler()
