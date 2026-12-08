"""Reach score: one 0–100 number plus exactly what to fix."""
from __future__ import annotations

import json
import re
from typing import Any

from ..knowledge import RISKY_WORDS, STOPWORDS
from ..mediaprobe import preflight
from .hashtags import analyse_hashtags
from .timing import slot_score, tz_for
from .text import extract_hashtags, keywords_from, similarity, words

GENERIC_OPENERS = ("hey guys", "hi guys", "hello everyone", "welcome back",
                   "in this video", "aaj hum baat karenge")


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
            if isinstance(parsed, list):
                return [str(v) for v in parsed]
        except json.JSONDecodeError:
            return [t for t in value.split() if t]
    return []


def _component(key: str, label: str, score: float, maximum: float, note: str) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "score": round(max(0.0, min(maximum, score)), 1),
        "max": maximum,
        "note": note,
    }


def score_reel(
    reel: dict[str, Any],
    settings: dict[str, Any],
    slot_ts: float | None = None,
    siblings: list[dict[str, Any]] | None = None,
    followers: int = 1000,
) -> dict[str, Any]:
    caption = (reel.get("caption") or "").strip()
    tags = _as_list(reel.get("hashtags"))
    if not tags:
        tags = extract_hashtags(caption)
    topic = (reel.get("topic") or "").strip()
    brief = (reel.get("brief") or "").strip()
    niche = (reel.get("niche") or settings.get("niche") or "general").lower()
    kws = keywords_from(f"{topic} {brief} {reel.get('keywords') if isinstance(reel.get('keywords'), str) else ''}")
    primary = kws[0] if kws else ""

    warnings: list[str] = []
    tips: list[str] = []
    lines = [ln for ln in caption.split("\n") if ln.strip()]
    hook = lines[0] if lines else ""
    body_text = " ".join(lines[1:]) if len(lines) > 1 else ""
    low = caption.lower()
    emoji_count = len(re.findall(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", caption))

    comps: list[dict[str, Any]] = []

    # 1 ── hook ---------------------------------------------------------
    s = 0.0
    if hook:
        s += 4 if 15 <= len(hook) <= 125 else 2
        s += 3 if len(hook.split()) <= 18 else 1
        if re.search(r"\d", hook):
            s += 2
        if any(ch in hook for ch in "?👇"):
            s += 2
        if primary and primary in hook.lower():
            s += 3
        if any(low.startswith(g) for g in GENERIC_OPENERS):
            s -= 3
            tips.append("'Hey guys / welcome back' hatao — pehle word me hi value do.")
        if any(r in low for r in RISKY_WORDS):
            s -= 4
            warnings.append("Caption me over-promise wale words hain (guaranteed / 100%) — reach ke liye risky.")
        note = f"Pehli line {len(hook)} chars, {len(hook.split())} words"
    else:
        note = "Caption khaali hai"
        warnings.append("Caption generate karo — bina caption ke discovery signals kam hote hain.")
    comps.append(_component("hook", "Hook (first line)", s, 15, note))

    # 2 ── keywords / SEO ----------------------------------------------
    s = 0.0
    matched = [k for k in kws[:6] if k in low]
    s += min(6.0, len(matched) * 2.0)
    if len(kws) >= 3:
        s += 2
    all_words = [w for w in words(caption) if w not in STOPWORDS]
    density = (sum(all_words.count(w) for w in matched) / len(all_words)) if all_words else 0
    s += 2 if 0 < density <= 0.08 else 1
    tag_hits = sum(1 for k in kws[:6] if any(k.replace(" ", "") in t.lower() for t in tags))
    s += min(5.0, tag_hits * 2.0)
    if primary and primary not in low:
        tips.append(f"Primary keyword '{primary}' caption me nahi hai — pehli line me daalo, search me help karega.")
    comps.append(_component("seo", "Keywords / search", s, 15,
                            f"{len(matched)} keyword caption me, {tag_hits} hashtag se match"))

    # 3 ── caption structure -------------------------------------------
    s = 0.0
    if 120 <= len(caption) <= 900:
        s += 4
    elif 60 <= len(caption) < 120:
        s += 2
        tips.append("Caption thoda chhota hai — 150–400 characters sweet spot hai.")
    elif len(caption):
        s += 1
        if len(caption) > 1200:
            tips.append("Caption bahut lamba hai — log 'more' pe hi ruk jaate hain.")
    if caption.count("\n") >= 2:
        s += 2
    else:
        tips.append("Caption me line breaks daalo — readability aur watch-through dono badhte hain.")
    cta_text = (reel.get("cta") or "")
    if cta_text or re.search(r"(save|share|comment|follow|bhejo|karo👇|bookmark)", low):
        s += 2
    if 1 <= emoji_count <= 6:
        s += 2
    elif emoji_count > 8:
        tips.append("Bahut zyada emoji — 2–5 kaafi hote hain.")
    comps.append(_component("structure", "Caption structure", s, 10,
                            f"{len(caption)} chars · {emoji_count} emoji"))

    # 4 ── hashtags -----------------------------------------------------
    s = 0.0
    analysis = analyse_hashtags(tags, int(settings.get("hashtag_count", 12) or 12))
    n = analysis["count"]
    if 6 <= n <= 18:
        s += 8
    elif 3 <= n <= 25:
        s += 5
    elif n:
        s += 2
    if any(k.replace(" ", "") in t.lower() for t in tags for k in kws[:6]):
        s += 3
    loc = str(settings.get("location") or "").lower()
    if loc and any(loc.split()[0] in t.lower() for t in tags):
        s += 2
    if analysis["banned"]:
        s -= 6
        warnings.append("Banned/spam hashtags mile: " + ", ".join("#" + b for b in analysis["banned"][:3]))
    if analysis["duplicates"]:
        s -= 2
    for issue in analysis["issues"]:
        if "generic" in issue.lower():
            s -= 3
            tips.append(issue)
    if n == 0:
        warnings.append("Hashtags missing — 8–15 tiered tags add karo.")
    comps.append(_component("hashtags", "Hashtag plan", s, 15, f"{n} tags"))

    # 5 ── timing -------------------------------------------------------
    s = 0.0
    t_note = "Schedule nahi hua"
    if slot_ts:
        try:
            from datetime import datetime
            dt = datetime.fromtimestamp(float(slot_ts), tz=tz_for(settings))
            t_score, _ = slot_score(dt, settings, niche)
            s = t_score / 100 * 15
            t_note = f"{dt.strftime('%a %I:%M %p').replace(' 0', ' ')} · slot score {t_score:.0f}/100"
            if t_score < 55:
                tips.append("Ye time benchmark ke hisaab se weak hai — auto-schedule try karo.")
        except (ValueError, OSError, OverflowError):
            t_note = "Slot parse nahi hua"
    else:
        tips.append("Posting time set karo — best slot auto-suggest hota hai.")
    comps.append(_component("timing", "Posting time", s, 15, t_note))

    # 6 ── video specs --------------------------------------------------
    s = 0.0
    info = {
        "duration_ms": reel.get("duration_ms") or 0,
        "width": reel.get("width") or 0,
        "height": reel.get("height") or 0,
        "fps": reel.get("fps") or 0,
        "codec": reel.get("codec") or "",
        "has_audio": bool(reel.get("has_audio")),
        "size_bytes": reel.get("size_bytes") or 0,
    }
    pf = preflight(info)
    dur = (info["duration_ms"] or 0) / 1000
    if not dur and reel.get("is_demo"):
        s += 10  # demo rows have no real file
        v_note = "Demo reel (file nahi) — spec check skipped"
    else:
        if 7 <= dur <= 30:
            s += 6
        elif 5 <= dur <= 60:
            s += 4
        elif dur:
            s += 2
        w, h = info["width"], info["height"]
        if w and h and abs(w / h - 9 / 16) < 0.02:
            s += 4
        if (info["size_bytes"] or 0) < 100 * 1024 * 1024:
            s += 2
        if info["has_audio"]:
            s += 2
        if (info["fps"] or 0) >= 23:
            s += 1
        v_note = f"{dur:.0f}s · {w}×{h}" if dur else "Specs unknown"
    warnings.extend(pf["issues"])
    tips.extend(pf["notes"])
    comps.append(_component("video", "Video specs", s, 15, v_note))

    # 7 ── engagement signals ------------------------------------------
    s = 0.0
    if re.search(r"(save|bookmark|🔖|save karo)", low):
        s += 3
    if re.search(r"(share|send|bhejo|dost|friend)", low):
        s += 3
    if "?" in caption or "comment" in low or "likho" in low:
        s += 2
    if reel.get("audio_name") or reel.get("collaborators"):
        s += 2
    if s < 6:
        tips.append("CTA me save + share dono maango — ye algorithm ke sabse strong signals hain.")
    comps.append(_component("engagement", "Engagement triggers", s, 10,
                            "save/share/comment signals"))

    # 8 ── uniqueness vs queue -----------------------------------------
    s = 5.0
    u_note = "Unique"
    worst = 0.0
    for other in siblings or []:
        sim = similarity(caption, other.get("caption") or "")
        if sim > worst:
            worst = sim
    if worst >= 0.85:
        s = 1.0
        u_note = f"~{worst*100:.0f}% similar to another queued reel"
        warnings.append("Ye caption queue ke dusre reel se almost same hai — vary karo warna reach overlap karegi.")
    elif worst >= 0.6:
        s = 3.0
        u_note = f"~{worst*100:.0f}% similar"
        tips.append("Caption thoda unique karo — same text se audience bore hoti hai.")
    comps.append(_component("unique", "Uniqueness", s, 5, u_note))

    total = round(sum(c["score"] for c in comps), 1)
    total = max(0.0, min(100.0, total))
    multiplier = round(0.4 + total / 100 * 2.6, 2)
    predicted = int(max(200, followers * multiplier))

    # keep the three most valuable tips
    seen: set[str] = set()
    clean_tips = []
    for t in tips:
        if t not in seen:
            seen.add(t)
            clean_tips.append(t)
    if total >= 85:
        clean_tips.insert(0, "Score top hai — bas first-hour engagement pe focus karo (replies + story share).")

    return {
        "score": total,
        "breakdown": comps,
        "warnings": warnings,
        "tips": clean_tips[:4],
        "predicted_reach": predicted,
        "reach_multiplier": multiplier,
        "preflight": pf,
    }
