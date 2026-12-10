"""Best-time-to-post engine.

Layers:
  1. benchmark hour curves (consensus of public Reels studies)
  2. niche shift (gym crowd ≠ comedy crowd)
  3. competition penalty (crowded hours are harder to break into)
  4. your own published-reel reach, once you have ≥2 samples in a bucket
  5. hard constraints — posting days, min gap, daily cap, avoid hours
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, time as dtime, timedelta
from typing import Any, Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..knowledge import (
    COMPETITION_PENALTY, DAY_COMPETITION, DAYS, HOUR_CURVE, NICHE_TIMING,
    OFFPEAK_HOURS,
)


def tz_for(settings: dict[str, Any]) -> ZoneInfo:
    name = str(settings.get("timezone") or "Asia/Kolkata")
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _parse_days(value: str) -> set[str]:
    days = {d.strip()[:3].title() for d in (value or "").split(",") if d.strip()}
    return {d for d in days if d in DAYS} or set(DAYS)


def _parse_hours(value: str) -> set[int]:
    out: set[int] = set()
    for part in (value or "").split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.add(int(part) % 24)
        except ValueError:
            continue
    return out


def history_weights(published: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """Learn hour-bucket and weekday weights from your own reach numbers."""
    rows = []
    for r in published:
        m = r.get("metrics") or {}
        reach = m.get("reach") or m.get("plays") or 0
        if reach and r.get("published_at"):
            dt = datetime.fromtimestamp(float(r["published_at"]), tz=ZoneInfo("UTC"))
            rows.append((dt, float(reach)))
    if len(rows) < 2:
        return {"hour": {}, "day": {}, "samples": len(rows)}
    overall = sum(v for _, v in rows) / len(rows)
    buckets: dict[int, list[float]] = {}
    days: dict[str, list[float]] = {}
    for dt, reach in rows:
        buckets.setdefault(dt.hour // 3, []).append(reach)
        days.setdefault(DAYS[dt.weekday()], []).append(reach)

    hw: dict[int, float] = {}
    for bucket, vals in buckets.items():
        if len(vals) >= 2:
            ratio = (sum(vals) / len(vals)) / overall
            for hour in range(bucket * 3, bucket * 3 + 3):
                hw[hour] = 0.08 if ratio >= 1.15 else (-0.06 if ratio <= 0.85 else 0.0)
    dw: dict[str, float] = {}
    for day, vals in days.items():
        if len(vals) >= 2:
            ratio = (sum(vals) / len(vals)) / overall
            dw[day] = 0.06 if ratio >= 1.15 else (-0.05 if ratio <= 0.85 else 0.0)
    return {"hour": hw, "day": dw, "samples": len(rows)}


def slot_score(
    dt: datetime,
    settings: dict[str, Any],
    niche: str,
    history: dict[str, Any] | None = None,
) -> tuple[float, list[str]]:
    """Score one local datetime. Returns (0–100, reasons)."""
    day = DAYS[dt.weekday()]
    hour = dt.hour
    reasons: list[str] = []

    base = HOUR_CURVE[day][hour]
    info = NICHE_TIMING.get(niche, {})
    niche_delta = float(info.get("hours", {}).get(hour, 0)) + float(info.get("days", {}).get(day, 0))
    if niche_delta > 0.02:
        reasons.append(f"{niche} audience is slot pe active hai")

    comp = float(COMPETITION_PENALTY.get(hour, 0)) + float(DAY_COMPETITION.get(day, 0))
    if comp >= 0.06:
        reasons.append("competition zyada hai")

    offpeak = float(OFFPEAK_HOURS.get(hour, 0)) if settings.get("allow_late_night") else 0.0
    if offpeak:
        reasons.append("low-competition window (Later/Adobe benchmark)")

    hist_delta = 0.0
    if history:
        hist_delta = float(history.get("hour", {}).get(hour, 0)) + float(history.get("day", {}).get(day, 0))
        if hist_delta > 0.01:
            reasons.append("aapke past reels is slot pe better perform kar chuke hain")

    raw = base + niche_delta - comp + offpeak + hist_delta
    score = max(0.0, min(100.0, raw * 100))
    if raw >= 0.9:
        reasons.insert(0, "benchmark peak window")
    return round(score, 1), reasons[:3]


def _minute_offset(seed_text: str) -> int:
    h = int(hashlib.sha1(seed_text.encode()).hexdigest()[:6], 16)
    return 7 + h % 8          # 7–14 minutes past the hour, avoids the express lane


def slot_label(dt: datetime, settings: dict[str, Any] | None = None) -> str:
    tz = tz_for(settings or {})
    local = dt.astimezone(tz)
    return local.strftime("%a, %d %b · %I:%M %p").replace(" 0", " ")


def best_slots(
    settings: dict[str, Any],
    count: int = 5,
    niche: str = "general",
    taken: Iterable[datetime] | None = None,
    history: dict[str, Any] | None = None,
    start: datetime | None = None,
    horizon_days: int = 21,
) -> list[dict[str, Any]]:
    tz = tz_for(settings)
    now = start or datetime.now(tz)
    allowed_days = _parse_days(str(settings.get("posting_days") or ""))
    avoid_hours = _parse_hours(str(settings.get("avoid_hours") or ""))
    cap = max(1, int(settings.get("daily_cap", 3) or 3))
    gap = max(15, int(settings.get("min_gap_minutes", 180) or 180)) * 60
    allow_night = bool(settings.get("allow_late_night"))

    taken_list = [t.astimezone(tz) for t in (taken or [])]

    # Day-by-day fill: har din ke best hours chuno, phir agle din pe jao.
    # (Pure global sorting reels ko hafton me bikher deta hai — ye queue jaisa
    #  behave karta hai: pehle aaj/parso, phir aage.)
    days: list[tuple[date, str, list[dict[str, Any]]]] = []
    for d in range(horizon_days):
        date = (now + timedelta(days=d)).date()
        day_name = DAYS[date.weekday()]
        if day_name not in allowed_days:
            continue
        cands: list[dict[str, Any]] = []
        for hour in range(24):
            if hour in avoid_hours:
                continue
            if hour in OFFPEAK_HOURS and not allow_night:
                continue
            dt = datetime.combine(
                date, dtime(hour, _minute_offset(f"{date}-{hour}")), tzinfo=tz
            )
            if dt <= now + timedelta(minutes=10):
                continue
            if any(abs((dt - t).total_seconds()) < gap for t in taken_list):
                continue
            score, reasons = slot_score(dt, settings, niche, history)
            cands.append(
                {
                    "dt": dt,
                    "ts": dt.timestamp(),
                    "score": score,
                    "reasons": reasons,
                    "day": day_name,
                    "hour": hour,
                }
            )
        cands.sort(key=lambda c: (-c["score"], c["hour"]))
        days.append((date, day_name, cands))

    all_scores = [c["score"] for _, _, cands in days for c in cands]
    if not all_scores:
        return []
    # itne se neeche score wala slot sirf "budget khatam" hone pe use hoga
    floor = max(48.0, max(all_scores) - 34.0)

    picked: list[dict[str, Any]] = []
    per_day: dict[str, int] = {}
    for date, day_name, cands in days:
        if len(picked) >= count:
            break
        key = date.isoformat()
        for cand in cands:
            if len(picked) >= count or per_day.get(key, 0) >= cap:
                break
            if cand["score"] < floor:
                break
            if any(abs((cand["dt"] - p["dt"]).total_seconds()) < gap for p in picked):
                continue
            per_day[key] = per_day.get(key, 0) + 1
            picked.append(cand)
    # agar target poora nahi hua (bahut tight rules), floor hata ke bharo
    if len(picked) < count:
        for date, day_name, cands in days:
            if len(picked) >= count:
                break
            key = date.isoformat()
            for cand in cands:
                if len(picked) >= count or per_day.get(key, 0) >= cap:
                    break
                if cand["score"] < 30:
                    continue
                if any(abs((cand["dt"] - p["dt"]).total_seconds()) < gap for p in picked):
                    continue
                per_day[key] = per_day.get(key, 0) + 1
                picked.append(cand)

    picked.sort(key=lambda c: c["ts"])
    # chronological numbering per day, for a human-readable reason
    seen_day: dict[str, int] = {}
    for c in picked:
        key = c["dt"].date().isoformat()
        seen_day[key] = seen_day.get(key, 0) + 1
        c["reasons"] = list(c["reasons"]) + [f"us din ka post {seen_day[key]}/{cap}"]
    out = []
    for c in picked:
        local = c["dt"].astimezone(tz)
        out.append(
            {
                "ts": round(c["ts"], 3),
                "iso": local.isoformat(),
                "date": local.date().isoformat(),
                "label": local.strftime("%a, %d %b · %I:%M %p").replace(" 0", " "),
                "day": c["day"],
                "hour": c["hour"],
                "score": c["score"],
                "reasons": c["reasons"],
                "timezone": str(settings.get("timezone") or "Asia/Kolkata"),
            }
        )
    return out


def next_slot(
    settings: dict[str, Any],
    niche: str,
    taken: Iterable[datetime],
    history: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    slots = best_slots(settings, 1, niche, taken, history)
    return slots[0] if slots else None
