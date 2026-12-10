"""Instagram Reel Studio — bulk reels → captions, SEO, timing, scheduling."""
from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import random
import re
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import ALLOWED_VIDEO_EXT, MAX_UPLOAD_BYTES, MAX_UPLOAD_MB, PUBLIC_MEDIA_BASE_URL, STATIC_DIR, UPLOAD_DIR
from .db import (
    execute, get_settings, log, one, public_settings, query, recent_activity, save_settings,
)
from .knowledge import BENCHMARKS, NICHE_LIBRARY, PLAYBOOK, LANG_LABEL, niche_choices
from .mediaprobe import preflight, probe_video
from .services import instagram
from .services.caption import generate_for_reel
from .services.scoring import score_reel
from .services.scheduler import scheduler
from .services.timing import best_slots, slot_label, tz_for
from .services.text import keywords_from, topic_from_filename

JSON_FIELDS = {"keywords", "hashtags", "score_breakdown", "warnings", "tips", "metrics"}
STATUS_LABEL = {
    "draft": "Draft",
    "ready": "Ready",
    "scheduled": "Scheduled",
    "publishing": "Publishing",
    "published": "Published",
    "failed": "Failed",
}


# ── helpers ─────────────────────────────────────────────────────────────
def _loads(value: Any, fallback):
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value or "")
    except (json.JSONDecodeError, TypeError):
        return fallback


def serialise_reel(row: Any, settings: dict[str, Any]) -> dict[str, Any]:
    r = dict(row)
    for field in JSON_FIELDS:
        col = "score_breakdown" if field == "score_breakdown" else field
        r[field] = _loads(r.get(col), {} if field in {"score_breakdown", "metrics"} else [])
    r.pop("score_breakdown", None)
    r["breakdown"] = _loads(row["score_breakdown"], [])
    if isinstance(r["breakdown"], dict):
        r["breakdown"] = []
    r["media_url"] = f"/media/{r['stored_name']}" if r.get("stored_name") else ""
    r["size_mb"] = round((r.get("size_bytes") or 0) / (1024 * 1024), 2)
    r["duration_s"] = round((r.get("duration_ms") or 0) / 1000, 2)
    r["aspect"] = (f"{r['width']}×{r['height']}" if r.get("width") and r.get("height") else "")
    r["status_label"] = STATUS_LABEL.get(r.get("status") or "draft", r.get("status") or "")
    if r.get("scheduled_at"):
        r["scheduled_iso"] = datetime.fromtimestamp(
            float(r["scheduled_at"]), tz=tz_for(settings)
        ).isoformat()
        r["scheduled_label"] = slot_label(
            datetime.fromtimestamp(float(r["scheduled_at"]), tz=tz_for(settings))
        )
    else:
        r["scheduled_iso"] = ""
        r["scheduled_label"] = ""
    if r.get("published_at"):
        r["published_iso"] = datetime.fromtimestamp(
            float(r["published_at"]), tz=tz_for(settings)
        ).isoformat()
    else:
        r["published_iso"] = ""
    m = r.get("metrics") or {}
    if isinstance(m, dict) and m.get("reach"):
        rate = m.get("reach") or 0
        r["engagement_rate"] = round(
            (sum(m.get(k, 0) for k in ("likes", "comments", "saves", "shares")) / rate) * 100, 2
        )
    else:
        r["engagement_rate"] = 0
    return r


def all_reels(settings: dict[str, Any], where: str = "1=1", params: Iterable[Any] = ()) -> list[dict]:
    rows = query(f"SELECT * FROM reels WHERE {where} ORDER BY id DESC", params)
    return [serialise_reel(r, settings) for r in rows]


def get_reel(reel_id: int, settings: dict[str, Any]) -> dict:
    row = one("SELECT * FROM reels WHERE id=?", (reel_id,))
    if not row:
        raise HTTPException(404, "Reel nahi mila")
    return serialise_reel(row, settings)


def taken_slots(settings: dict[str, Any], exclude: int | None = None) -> list[datetime]:
    rows = query(
        "SELECT scheduled_at FROM reels WHERE scheduled_at IS NOT NULL "
        "AND status IN ('scheduled','publishing') AND (? IS NULL OR id<>?)",
        (exclude, exclude),
    )
    tz = tz_for(settings)
    return [datetime.fromtimestamp(float(r["scheduled_at"]), tz=tz) for r in rows]


def history_for_timing(settings: dict[str, Any]) -> dict:
    from .services.timing import history_weights
    rows = query("SELECT published_at, metrics FROM reels WHERE status='published' AND published_at IS NOT NULL")
    parsed = [{"published_at": r["published_at"], "metrics": _loads(r["metrics"], {})} for r in rows]
    return history_weights(parsed)


def _pick_slot(settings: dict[str, Any], niche: str, exclude: int | None = None) -> dict | None:
    slots = best_slots(
        settings, 1, niche, taken_slots(settings, exclude), history_for_timing(settings)
    )
    return slots[0] if slots else None


async def process_reel(
    reel_id: int,
    settings: dict[str, Any],
    *,
    seed: int | None = None,
    schedule: bool = True,
    keep_slot: bool = False,
) -> dict:
    """Generate content → score → (auto) schedule one reel."""
    row = one("SELECT * FROM reels WHERE id=?", (reel_id,))
    if not row:
        raise HTTPException(404, "Reel nahi mila")
    reel = serialise_reel(row, settings)

    gen = await generate_for_reel(reel, settings, seed=seed)
    niche = gen["niche"]
    slot = None
    if keep_slot and reel.get("scheduled_at"):
        slot = {"ts": reel["scheduled_at"], "label": reel.get("scheduled_label")}
    elif schedule:
        slot = _pick_slot(settings, niche, exclude=reel_id)

    siblings = [r for r in all_reels(settings, "id<>?", (reel_id,)) if r.get("caption")]
    merged = {
        **reel,
        "caption": gen["caption"],
        "hashtags": gen["hashtags"],
        "hook": gen["hook"],
        "cta": gen["cta"],
        "niche": niche,
        "keywords": gen["keywords"],
    }
    scored = score_reel(
        merged, settings, slot["ts"] if slot else None, siblings,
        followers=int(settings.get("followers", 1000) or 1000),
    )

    status = reel["status"]
    if status in {"draft", "ready", "failed"}:
        status = "scheduled" if slot else "ready"

    execute(
        """UPDATE reels SET caption=?, hook=?, cta=?, hashtags=?, hashtag_text=?, keywords=?,
           niche=?, language=?, score=?, score_breakdown=?, warnings=?, tips=?, predicted_reach=?,
           status=?, scheduled_at=?, slot_reason=?, updated_at=? WHERE id=?""",
        (
            gen["caption"], gen["hook"], gen["cta"],
            json.dumps(gen["hashtags"]), gen["hashtag_text"], json.dumps(gen["keywords"]),
            niche, gen["language"], scored["score"], json.dumps(scored["breakdown"]),
            json.dumps(scored["warnings"] + [t for t in gen["tips"] if t not in scored["warnings"]]),
            json.dumps(scored["tips"]), scored["predicted_reach"],
            status,
            slot["ts"] if slot else None,
            (slot.get("reasons") and " · ".join(slot["reasons"])) or ("Auto-picked best slot" if slot else ""),
            time.time(), reel_id,
        ),
    )
    log("generate", f"Reel #{reel_id} caption + score {scored['score']:.0f}/100", reel_id=reel_id)
    return get_reel(reel_id, settings)


def stats_block(settings: dict[str, Any]) -> dict[str, Any]:
    rows = query("SELECT status, COUNT(*) n, AVG(score) s, SUM(predicted_reach) p FROM reels GROUP BY status")
    by_status = {r["status"]: dict(r) for r in rows}
    total = sum(int(r["n"]) for r in rows)
    published = by_status.get("published", {}).get("n", 0)
    total_actual = one(
        "SELECT SUM(json_extract(metrics, '$.reach')) r FROM reels WHERE status='published'"
    )
    avg_score = one("SELECT AVG(score) s FROM reels WHERE score > 0")
    upcoming = query(
        "SELECT * FROM reels WHERE status='scheduled' AND scheduled_at IS NOT NULL "
        "ORDER BY scheduled_at ASC LIMIT 5"
    )
    last_24h = one(
        "SELECT COUNT(*) n FROM reels WHERE status='published' AND published_at >= ?",
        (time.time() - 86400,),
    )
    return {
        "total": total,
        "draft": by_status.get("draft", {}).get("n", 0),
        "ready": by_status.get("ready", {}).get("n", 0),
        "scheduled": by_status.get("scheduled", {}).get("n", 0),
        "publishing": by_status.get("publishing", {}).get("n", 0),
        "published": published,
        "failed": by_status.get("failed", {}).get("n", 0),
        "avg_score": round(float(avg_score["s"] or 0), 1) if avg_score else 0,
        "predicted_reach": int(sum(int(r["p"] or 0) for r in rows if r["status"] in ("scheduled", "ready", "draft"))),
        "actual_reach": int((total_actual or {})["r"] or 0),
        "published_24h": int((last_24h or {})["n"] or 0),
        "daily_cap": int(settings.get("daily_cap", 3) or 3),
        "upcoming": [serialise_reel(r, settings) for r in upcoming],
        "mode": settings.get("publish_mode"),
        "followers": int(settings.get("followers", 1000) or 1000),
    }


# ── bulk upload pipeline ────────────────────────────────────────────────
async def save_upload(file: UploadFile, index: int) -> dict[str, Any]:
    original = file.filename or f"reel_{index}.mp4"
    ext = Path(original).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXT:
        return {"ok": False, "filename": original, "error": f"Format {ext or 'unknown'} support nahi hai (mp4/mov chahiye)."}
    stored = f"{int(time.time())}_{uuid.uuid4().hex[:8]}{ext}"
    dest = UPLOAD_DIR / stored
    size = 0
    try:
        with open(dest, "wb") as fh:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    fh.close()
                    dest.unlink(missing_ok=True)
                    return {"ok": False, "filename": original, "error": f"File {MAX_UPLOAD_MB} MB se badi hai."}
                fh.write(chunk)
    finally:
        await file.close()

    info = probe_video(str(dest))
    pf = preflight(info)
    now = time.time()
    cur = execute(
        """INSERT INTO reels (created_at, updated_at, filename, stored_name, size_bytes, video_url,
           duration_ms, width, height, fps, codec, has_audio, probe_error, status)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?, 'draft')""",
        (
            now, now, original, stored, size, public_media_url_for(stored),
            info.get("duration_ms", 0), info.get("width", 0), info.get("height", 0),
            info.get("fps", 0), info.get("codec", ""), 1 if info.get("has_audio") else 0,
            info.get("probe_error", ""),
        ),
    )
    return {
        "ok": True,
        "id": cur.lastrowid,
        "filename": original,
        "duration_s": round(info.get("duration_ms", 0) / 1000, 2),
        "spec_ok": pf["ok"],
        "spec_notes": pf["issues"] + pf["notes"],
    }


def public_media_url_for(stored: str) -> str:
    base = (PUBLIC_MEDIA_BASE_URL or "").rstrip("/")
    return f"{base}/media/{stored}" if base else ""


# ── app ─────────────────────────────────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    await scheduler.start()
    yield
    await scheduler.stop()


app = FastAPI(title="Instagram Reel Studio", version="1.0.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/media/{name}")
async def media(name: str):
    safe = os.path.basename(name)
    path = UPLOAD_DIR / safe
    if not path.exists():
        raise HTTPException(404, "File nahi mila")
    return FileResponse(path, media_type="video/mp4")


@app.get("/api/health")
async def health():
    s = get_settings()
    return {
        "ok": True,
        "mode": s.get("publish_mode"),
        "scheduler": {
            "status": scheduler.status,
            "last_tick": scheduler.last_tick,
            "last_message": scheduler.last_message,
        },
        "timezone": s.get("timezone"),
        "now": datetime.now(tz_for(s)).isoformat(),
    }


@app.get("/api/bootstrap")
async def bootstrap():
    s = get_settings()
    return {
        "settings": public_settings(),
        "reels": all_reels(s),
        "stats": stats_block(s),
        "activity": recent_activity(30),
        "niches": niche_choices(),
        "languages": [{"value": k, "label": v} for k, v in LANG_LABEL.items()],
        "playbook": PLAYBOOK,
        "benchmarks": BENCHMARKS,
        "scheduler": {"status": scheduler.status, "last_tick": scheduler.last_tick},
        "server_time": datetime.now(tz_for(s)).isoformat(),
    }


@app.get("/api/reels")
async def list_reels(status: str | None = None):
    s = get_settings()
    if status:
        return {"reels": all_reels(s, "status=?", (status,))}
    return {"reels": all_reels(s)}


@app.post("/api/upload")
async def upload(
    files: list[UploadFile] = File(...),
    topic: str = Form(""),
    brief: str = Form(""),
    niche: str = Form(""),
    language: str = Form(""),
    auto_process: bool = Form(True),
):
    s = get_settings()
    results = []
    for i, file in enumerate(files):
        res = await save_upload(file, i)
        results.append(res)

    created_ids = [r["id"] for r in results if r.get("ok")]
    if created_ids and (topic or brief or niche):
        execute(
            "UPDATE reels SET topic=?, brief=?, niche=?, language=? WHERE id IN (%s)"
            % ",".join("?" * len(created_ids)),
            (topic, brief, niche, language, *created_ids),
        )
    if not topic and created_ids:
        for rid in created_ids:
            row = one("SELECT filename FROM reels WHERE id=?", (rid,))
            if row:
                execute("UPDATE reels SET topic=? WHERE id=?", (topic_from_filename(row["filename"]), rid))

    processed: list[dict] = []
    if created_ids and auto_process:
        for rid in created_ids:
            try:
                processed.append(await process_reel(rid, s, schedule=bool(s.get("auto_schedule_on_upload"))))
            except Exception as exc:  # keep the rest of the batch alive
                log("upload", f"Auto-process fail reel #{rid}", str(exc), "warn", rid)

    ok = [r for r in results if r.get("ok")]
    bad = [r for r in results if not r.get("ok")]
    log("upload", f"{len(ok)} reel upload hue, {len(bad)} skip")
    return {
        "uploaded": len(ok),
        "skipped": len(bad),
        "results": results,
        "reels": processed,
        "stats": stats_block(s),
    }


@app.post("/api/reels/{reel_id}/generate")
async def generate_one(reel_id: int, body: dict | None = None):
    s = get_settings()
    body = body or {}
    seed = body.get("seed")
    schedule = bool(body.get("schedule", True))
    return await process_reel(reel_id, s, seed=seed, schedule=schedule, keep_slot=bool(body.get("keep_slot")))


@app.post("/api/generate-all")
async def generate_all(body: dict | None = None):
    body = body or {}
    s = get_settings()
    targets = query(
        "SELECT id FROM reels WHERE status IN ('draft','ready','failed') OR caption='' ORDER BY id ASC"
    )
    ids = [r["id"] for r in targets]
    slots = best_slots(
        s, len(ids), s.get("niche", "general"), taken_slots(s), history_for_timing(s)
    )
    out = []
    for i, rid in enumerate(ids):
        row = one("SELECT niche, scheduled_at FROM reels WHERE id=?", (rid,))
        niche = (row["niche"] or s.get("niche") or "general") if row else "general"
        res = await process_reel(
            rid, s, seed=body.get("seed"), schedule=not body.get("no_schedule", False),
            keep_slot=bool(row and row["scheduled_at"] and body.get("keep_slots")),
        )
        out.append(res)
    log("generate", f"Bulk generate: {len(out)} reels")
    return {"count": len(out), "reels": out, "stats": stats_block(s),
            "slots": [x["label"] for x in slots[: len(ids)]]}


@app.patch("/api/reels/{reel_id}")
async def update_reel(reel_id: int, body: dict):
    s = get_settings()
    current = get_reel(reel_id, s)
    allowed = {
        "topic", "brief", "niche", "language", "tone", "caption", "hashtag_text",
        "audio_name", "collaborators", "cover_note", "cover_url", "video_url",
    }
    patch = {k: v for k, v in (body or {}).items() if k in allowed}
    if "caption" in patch:
        # keep hashtag column in sync when the user edits the caption by hand
        tags = re.findall(r"#([A-Za-z0-9_\u0900-\u097F]+)", patch["caption"] or "")
        patch["hashtags"] = json.dumps([t.lower() for t in tags])
        patch["hashtag_text"] = " ".join("#" + t for t in tags)
    if "hashtag_text" in patch and "caption" not in patch:
        tags = re.findall(r"#([A-Za-z0-9_\u0900-\u097F]+)", patch["hashtag_text"] or "")
        patch["hashtags"] = json.dumps([t.lower() for t in tags])
        base = re.sub(r"\s*#\S+", "", current.get("caption") or "").strip()
        patch["caption"] = (base + "\n\n" + patch["hashtag_text"]).strip()
    if patch:
        sets = ", ".join(f"{k}=?" for k in patch)
        execute(
            f"UPDATE reels SET {sets}, updated_at=? WHERE id=?",
            (*patch.values(), time.time(), reel_id),
        )
        log("edit", f"Reel #{reel_id} edit hua: {', '.join(patch)}", reel_id=reel_id)
    updated = get_reel(reel_id, s)
    # rescore so the UI reflects manual edits immediately
    scored = score_reel(
        updated, s, updated.get("scheduled_at"), all_reels(s, "id<>?", (reel_id,)),
        int(s.get("followers", 1000) or 1000),
    )
    execute(
        "UPDATE reels SET score=?, score_breakdown=?, warnings=?, tips=?, predicted_reach=?, updated_at=? WHERE id=?",
        (scored["score"], json.dumps(scored["breakdown"]), json.dumps(scored["warnings"]),
         json.dumps(scored["tips"]), scored["predicted_reach"], time.time(), reel_id),
    )
    return get_reel(reel_id, s)


@app.delete("/api/reels/{reel_id}")
async def delete_reel(reel_id: int):
    row = one("SELECT stored_name FROM reels WHERE id=?", (reel_id,))
    if not row:
        raise HTTPException(404, "Reel nahi mila")
    if row["stored_name"]:
        (UPLOAD_DIR / row["stored_name"]).unlink(missing_ok=True)
    execute("DELETE FROM reels WHERE id=?", (reel_id,))
    log("delete", f"Reel #{reel_id} delete hua", reel_id=reel_id)
    return {"ok": True}


@app.post("/api/reels/{reel_id}/schedule")
async def schedule_reel(reel_id: int, body: dict | None = None):
    body = body or {}
    s = get_settings()
    reel = get_reel(reel_id, s)
    if body.get("ts"):
        ts = float(body["ts"])
        reason = "Manual time"
    else:
        slot = _pick_slot(s, reel.get("niche") or "general", exclude=reel_id)
        if not slot:
            raise HTTPException(400, "Koi slot available nahi mila — settings me posting days/cap check karo.")
        ts = slot["ts"]
        reason = " · ".join(slot.get("reasons") or []) or "Auto-picked best slot"
    execute(
        "UPDATE reels SET status='scheduled', scheduled_at=?, slot_reason=?, updated_at=? WHERE id=?",
        (ts, reason, time.time(), reel_id),
    )
    updated = get_reel(reel_id, s)
    scored = score_reel(updated, s, ts, all_reels(s, "id<>?", (reel_id,)),
                        int(s.get("followers", 1000) or 1000))
    execute(
        "UPDATE reels SET score=?, score_breakdown=?, tips=?, predicted_reach=?, updated_at=? WHERE id=?",
        (scored["score"], json.dumps(scored["breakdown"]), json.dumps(scored["tips"]),
         scored["predicted_reach"], time.time(), reel_id),
    )
    return get_reel(reel_id, s)


@app.post("/api/reels/{reel_id}/unschedule")
async def unschedule_reel(reel_id: int):
    s = get_settings()
    execute(
        "UPDATE reels SET status='ready', scheduled_at=NULL, slot_reason='', updated_at=? WHERE id=?",
        (time.time(), reel_id),
    )
    return get_reel(reel_id, s)


@app.post("/api/reels/{reel_id}/publish-now")
async def publish_now(reel_id: int):
    s = get_settings()
    reel = get_reel(reel_id, s)
    if reel["status"] == "published":
        raise HTTPException(400, "Ye reel already publish ho chuki hai.")
    if not (reel.get("caption") or "").strip():
        raise HTTPException(400, "Pehle caption generate karo, phir publish karo.")
    execute(
        "UPDATE reels SET status='scheduled', scheduled_at=?, slot_reason='Manual publish now', updated_at=? WHERE id=?",
        (time.time() - 1, time.time(), reel_id),
    )
    await scheduler.tick()
    return get_reel(reel_id, s)


@app.post("/api/reels/{reel_id}/reset")
async def reset_reel(reel_id: int):
    s = get_settings()
    execute(
        "UPDATE reels SET status='ready', attempts=0, last_error='', container_id='', updated_at=? WHERE id=?",
        (time.time(), reel_id),
    )
    return get_reel(reel_id, s)


@app.get("/api/slots")
async def slots(count: int = 6, niche: str | None = None):
    s = get_settings()
    out = best_slots(
        s, max(1, min(count, 30)), niche or s.get("niche", "general"),
        taken_slots(s), history_for_timing(s),
    )
    return {"slots": out, "timezone": s.get("timezone")}


@app.get("/api/settings")
async def get_settings_api():
    return {"settings": public_settings(), "niches": niche_choices()}


@app.put("/api/settings")
async def put_settings(patch: dict[str, Any]):
    saved = save_settings(patch or {})
    log("settings", f"Settings update: {', '.join(list((patch or {}).keys())[:8])}")
    return {"ok": True, "settings": public_settings()}


@app.post("/api/settings/test")
async def test_connection():
    s = get_settings()
    try:
        account = await instagram.verify_connection(s)
        if account.get("followers_count"):
            save_settings({"followers": int(account["followers_count"])})
        limit = None
        try:
            limit = await instagram.publishing_limit(s)
        except instagram.IGError:
            limit = None
        log("instagram", f"Connection OK: @{account.get('username')} · {account.get('followers_count')} followers")
        return {"ok": True, "account": account, "limit": limit, "settings": public_settings()}
    except instagram.IGError as exc:
        log("instagram", "Connection test fail", exc.message, "error")
        return JSONResponse(status_code=400, content={"ok": False, "error": exc.message, "code": exc.code})


@app.post("/api/settings/connect")
async def connect_account(body: dict[str, Any]):
    """Token paste karo → account id, username, followers sab auto-detect."""
    token = str((body or {}).get("access_token") or "").strip()
    if not token:
        raise HTTPException(400, "Access token paste karo.")
    api_version = str((body or {}).get("api_version") or get_settings().get("api_version") or "v23.0")
    try:
        info = await instagram.discover_account(token, api_version)
    except instagram.IGError as exc:
        log("instagram", "Connect fail", exc.message, "error")
        return JSONResponse(status_code=400, content={"ok": False, "error": exc.message})
    except Exception as exc:  # noqa: BLE001 - never leak a 500 to the UI
        msg = f"{type(exc).__name__}: {exc}"
        log("instagram", "Connect fail", msg, "error")
        return JSONResponse(status_code=400, content={"ok": False, "error": msg})

    save_settings({
        "access_token": token,
        "ig_user_id": info["ig_user_id"],
        "ig_username": info.get("username", ""),
        "ig_account_type": info.get("account_type", ""),
        "api_version": api_version,
    })
    if info.get("followers"):
        save_settings({"followers": int(info["followers"])})

    limit = None
    try:
        verified = await instagram.verify_connection(get_settings())
        info.update({
            "username": verified.get("username") or info.get("username"),
            "followers": verified.get("followers_count") or info.get("followers"),
            "media_count": verified.get("media_count") or info.get("media_count"),
        })
        limit = await instagram.publishing_limit(get_settings())
    except instagram.IGError as exc:
        info["warning"] = exc.message
    log("instagram", f"Connected as @{info.get('username')} ({info['ig_user_id']})")
    return {"ok": True, "account": info, "limit": limit, "settings": public_settings()}


@app.get("/api/live-check")
async def live_check():
    """Live publish se pehle ka poora checklist + exact blockers."""
    s = get_settings()
    checks: list[dict[str, Any]] = []

    def add(ok: bool, label: str, detail: str = "", fix: str = "", critical: bool = True):
        checks.append({"ok": bool(ok), "label": label, "detail": detail, "fix": fix,
                       "critical": bool(critical) and not ok})

    token = bool(s.get("access_token"))
    add(token, "Access token saved", "Token missing." if not token else "", "Settings me token paste karo ya 'Auto-detect account' dabao.")

    ig_id = bool(str(s.get("ig_user_id") or "").strip())
    add(ig_id, "Business account ID", f"@{s.get('ig_username')}" if s.get("ig_username") else "",
        "Token se auto-detect karo.")

    account_type = (s.get("ig_account_type") or "").upper()
    if account_type:
        add("CREATOR" not in account_type and "BUSINESS" in account_type,
            "Account type Business",
            f"Current: {account_type}",
            "Instagram app → Settings → Account type → Business (Creator se API publish nahi hota).")

    limit_info = None
    if token and ig_id:
        try:
            account = await instagram.verify_connection(s)
            add(True, "Token working", f"@{account.get('username')} · {account.get('followers_count')} followers")
            limit_info = await instagram.publishing_limit(s)
            add(limit_info["usage"] < limit_info["total"], "24h publish quota",
                f"{limit_info['usage']}/{limit_info['total']} used",
                "Quota full hai — kal try karo.")
        except instagram.IGError as exc:
            add(False, "Token working", exc.message, "Naya long-lived token banao.")

    queued = query(
        "SELECT * FROM reels WHERE status IN ('scheduled','ready','draft') ORDER BY scheduled_at ASC LIMIT 20"
    )
    base = (s.get("public_media_base_url") or "").strip()
    no_url: list[str] = []
    bad_specs: list[str] = []
    no_caption: list[str] = []
    for row in queued:
        reel = dict(row)
        url = instagram.public_video_url(s, reel)
        if not url:
            no_url.append(f"#{reel['id']}")
        elif not url.startswith("https://"):
            no_url.append(f"#{reel['id']} (https nahi)")
        elif "localhost" in url or "127.0.0.1" in url:
            no_url.append(f"#{reel['id']} (localhost)")
        pf = preflight({
            "duration_ms": reel.get("duration_ms") or 0, "width": reel.get("width") or 0,
            "height": reel.get("height") or 0, "fps": reel.get("fps") or 0,
            "codec": reel.get("codec") or "", "has_audio": bool(reel.get("has_audio")),
            "size_bytes": reel.get("size_bytes") or 0,
        })
        if not reel.get("is_demo") and not pf["ok"]:
            bad_specs.append(f"#{reel['id']}")
        if not (reel.get("caption") or "").strip():
            no_caption.append(f"#{reel['id']}")

    add(not no_url, "Har reel ka public video URL",
        "Missing: " + ", ".join(no_url[:5]) if no_url else "Sab reels ke paas URL hai.",
        "Deploy public host pe + PUBLIC_MEDIA_BASE_URL set karo, ya har reel me hosted URL daalo.")
    add(bool(base) or not no_url, "Media hosting configured",
        f"Base URL: {base}" if base else "Koi public base URL set nahi hai.",
        "PUBLIC_MEDIA_BASE_URL=https://aapka-domain.com — Meta khud /media/<file> download karega.", critical=False)
    add(not bad_specs, "Video specs (9:16 · 5–90s · ≤100MB)",
        "Fix: " + ", ".join(bad_specs[:5]) if bad_specs else "Sab theek.", "", critical=False)
    add(not no_caption, "Captions ready",
        "Missing: " + ", ".join(no_caption[:5]) if no_caption else "Sab ready.", "Generate all dabao.", critical=False)
    add(s.get("publish_mode") == "live", "Mode = Live",
        f"Current: {s.get('publish_mode')}", "Settings me publish mode Live karo.", critical=False)

    blockers = [c for c in checks if c["critical"]]
    return {
        "ready": not blockers,
        "checks": checks,
        "blockers": len(blockers),
        "queued": len(queued),
        "account": {"username": s.get("ig_username"), "ig_user_id": s.get("ig_user_id"),
                    "account_type": s.get("ig_account_type")},
        "limit": limit_info,
        "mode": s.get("publish_mode"),
    }


@app.post("/api/check-url")
async def check_url(body: dict[str, Any]):
    return await instagram.check_public_url(str((body or {}).get("url") or ""))


@app.get("/api/analytics")
async def analytics():
    s = get_settings()
    reels = all_reels(s)
    published = [r for r in reels if r["status"] == "published"]
    with_metrics = [r for r in published if (r.get("metrics") or {}).get("reach")]

    by_day: dict[str, dict[str, Any]] = {}
    for r in reels:
        if r["status"] == "published" and r.get("published_iso"):
            day = r["published_iso"][:10]
            entry = by_day.setdefault(day, {"date": day, "count": 0, "predicted": 0, "actual": 0})
            entry["count"] += 1
            entry["predicted"] += r.get("predicted_reach") or 0
            entry["actual"] += (r.get("metrics") or {}).get("reach", 0) or 0
    timeline = sorted(by_day.values(), key=lambda x: x["date"])[-30:]

    hour_perf: dict[int, list[int]] = {}
    for r in with_metrics:
        if r.get("published_at"):
            dt = datetime.fromtimestamp(float(r["published_at"]), tz=tz_for(s))
            hour_perf.setdefault(dt.hour, []).append(int((r["metrics"] or {}).get("reach", 0)))
    best_hours = [
        {"hour": h, "avg_reach": int(sum(v) / len(v)), "samples": len(v)}
        for h, v in sorted(hour_perf.items())
    ]

    tag_counts: dict[str, int] = {}
    for r in reels:
        for t in (r.get("hashtags") or []):
            tag_counts[t] = tag_counts.get(t, 0) + 1
    top_tags = sorted(tag_counts.items(), key=lambda kv: -kv[1])[:15]

    score_buckets = {f"{i}-{i+9}": 0 for i in range(0, 100, 10)}
    for r in reels:
        sc = r.get("score") or 0
        if sc > 0:
            key = f"{int(sc // 10) * 10}-{int(sc // 10) * 10 + 9}"
            if int(sc // 10) * 10 == 100:
                key = "90-99"
            score_buckets[key] = score_buckets.get(key, 0) + 1

    tot_reach = sum(int((r["metrics"] or {}).get("reach", 0)) for r in with_metrics)
    tot_eng = sum(
        sum(int((r["metrics"] or {}).get(k, 0)) for k in ("likes", "comments", "saves", "shares"))
        for r in with_metrics
    )
    return {
        "totals": {
            "reels": len(reels),
            "published": len(published),
            "with_metrics": len(with_metrics),
            "actual_reach": tot_reach,
            "engagement_rate": round(tot_eng / tot_reach * 100, 2) if tot_reach else 0,
            "avg_score": round(sum(r.get("score") or 0 for r in reels if (r.get("score") or 0) > 0)
                               / max(1, len([r for r in reels if (r.get("score") or 0) > 0])), 1),
            "predicted_reach_queued": sum(
                r.get("predicted_reach") or 0 for r in reels if r["status"] in ("scheduled", "ready")
            ),
        },
        "timeline": timeline,
        "best_hours": best_hours,
        "top_tags": [{"tag": t, "count": c} for t, c in top_tags],
        "score_buckets": score_buckets,
        "top_reels": sorted(
            with_metrics, key=lambda r: -int((r["metrics"] or {}).get("reach", 0))
        )[:5],
    }


@app.get("/api/activity")
async def activity(limit: int = 40):
    return {"activity": recent_activity(max(1, min(limit, 200)))}


@app.get("/api/export.csv")
async def export_csv():
    s = get_settings()
    reels = all_reels(s)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "id", "filename", "status", "score", "predicted_reach", "scheduled_at",
        "published_at", "reach", "likes", "comments", "saves", "shares",
        "topic", "niche", "language", "caption", "hashtags", "permalink",
    ])
    for r in reels:
        m = r.get("metrics") or {}
        writer.writerow([
            r["id"], r["filename"], r["status"], r["score"], r["predicted_reach"],
            r.get("scheduled_iso", ""), r.get("published_iso", ""),
            m.get("reach", ""), m.get("likes", ""), m.get("comments", ""),
            m.get("saves", ""), m.get("shares", ""), r["topic"], r["niche"],
            r["language"], (r["caption"] or "").replace("\n", " | "),
            " ".join("#" + t for t in (r.get("hashtags") or [])), r.get("permalink", ""),
        ])
    buf.seek(0)
    filename = f"reel-studio-{datetime.now().strftime('%Y%m%d-%H%M')}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ── demo data ───────────────────────────────────────────────────────────
DEMO_ROWS = [
    ("morning_home_workout.mp4", "fitness", "hinglish", "5 minute morning home workout",
     "Bina equipment 5 minute ka morning workout.\n3 exercises: squats, knee pushups, plank.\nHar exercise 40 second, 20 second rest."),
    ("high-protein-paneer-bowl.mp4", "food", "hinglish", "high protein paneer bowl",
     "5 minute high protein paneer bowl recipe.\n200g paneer, curd, sprouts, chaat masala.\n32g protein ek bowl me."),
    ("delhi-hidden-cafe.mp4", "travel", "en", "hidden cafe in Delhi",
     "Hidden cafe in Delhi with a 200 rupee coffee.\nRooftop view, no crowd before 4pm.\nNear Hauz Khas, exact location in caption."),
    ("freelance-client-script.mp4", "business", "hinglish", "freelance client outreach script",
     "Client ko pehla message kaise bhejein.\n3 line ka script jo reply laata hai.\nPrice pehle mat bolo, value pehle bolo."),
    ("sip-basics-1lakh.mp4", "finance", "hinglish", "SIP basics for first salary",
     "First salary se SIP kaise start karein.\n5000 per month ka example calculation.\nStep-up SIP se 10 saal me difference."),
    ("relatable-monday-skits.mp4", "entertainment", "hinglish", "relatable Monday office skit",
     "Monday morning office skit.\nAlarm 5 baar snooze karna.\nManager ka 9am message."),
]


@app.post("/api/demo")
async def seed_demo():
    s = get_settings()
    existing = one("SELECT COUNT(*) n FROM reels WHERE is_demo=1")
    if existing and int(existing["n"]) > 0:
        return {"ok": True, "created": 0, "skipped": True, "reels": all_reels(s),
                "stats": stats_block(s), "message": "Demo data already present"}
    now = time.time()
    created = []
    for i, (filename, niche, language, topic, brief) in enumerate(DEMO_ROWS):
        cur = execute(
            """INSERT INTO reels (created_at, updated_at, filename, stored_name, size_bytes,
               duration_ms, width, height, fps, codec, has_audio, topic, brief, niche, language,
               status, is_demo, predicted_reach)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?, 'draft', 1, 0)""",
            (now - i * 60, now, filename, "", 8_400_000 + i * 300_000,
             14_000 + i * 2200, 1080, 1920, 30.0, "avc1", 1, topic, brief, niche, language),
        )
        created.append(cur.lastrowid)
    for rid in created:
        await process_reel(rid, get_settings(), schedule=True)
    # a couple of finished posts so analytics has something to show
    for rid, days_ago, reach in zip(created[:2], (2, 1), (4200, 6900)):
        execute(
            "UPDATE reels SET status='published', published_at=?, ig_media_id=?, permalink=?, metrics=?, metrics_at=? WHERE id=?",
            (
                now - days_ago * 86400,
                f"dryrun_{rid}",
                f"https://www.instagram.com/reel/dry-run-{rid}/",
                json.dumps({
                    "reach": reach, "plays": int(reach * 1.4), "likes": int(reach * 0.08),
                    "comments": int(reach * 0.006), "saves": int(reach * 0.021),
                    "shares": int(reach * 0.014), "simulated": True,
                }),
                now, rid,
            ),
        )
    log("demo", f"{len(created)} demo reels add hue")
    return {"ok": True, "created": len(created), "reels": all_reels(get_settings()),
            "stats": stats_block(get_settings())}


@app.delete("/api/demo")
async def clear_demo():
    execute("DELETE FROM reels WHERE is_demo=1")
    log("demo", "Demo data clear ho gaya")
    s = get_settings()
    return {"ok": True, "stats": stats_block(s), "reels": all_reels(s)}


@app.delete("/api/all")
async def clear_all():
    for row in query("SELECT stored_name FROM reels WHERE stored_name <> ''"):
        (UPLOAD_DIR / row["stored_name"]).unlink(missing_ok=True)
    execute("DELETE FROM reels")
    execute("DELETE FROM activity")
    log("reset", "Saara data clear ho gaya")
    s = get_settings()
    return {"ok": True, "stats": stats_block(s), "reels": []}


@app.exception_handler(HTTPException)
async def http_exc(request: Request, exc: HTTPException):
    return JSONResponse(status_code=exc.status_code, content={"ok": False, "error": exc.detail})
