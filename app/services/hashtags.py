"""Hashtag strategy engine — tiered, keyword-aware, spam-filtered."""
from __future__ import annotations

import random
import re
from typing import Any, Iterable

from ..knowledge import BANNED_HASHTAGS, niche_info
from .text import extract_hashtags, keywords_from, slug

CITY_TAGS: dict[str, list[str]] = {
    "delhi": ["delhi", "delhidiaries", "delhincr"],
    "new delhi": ["delhi", "delhidiaries"],
    "mumbai": ["mumbai", "mumbai_ig", "mumbaicreators"],
    "bengaluru": ["bangalore", "bengaluru", "nammabengaluru"],
    "bangalore": ["bangalore", "bengaluru"],
    "hyderabad": ["hyderabad", "hydcity", "hyderabadicafe"],
    "pune": ["pune", "punediaries", "punekar"],
    "kolkata": ["kolkata", "kolkatadiaries"],
    "chennai": ["chennai", "chennaidiaries"],
    "jaipur": ["jaipur", "jaipurdiaries", "pinkcity"],
    "lucknow": ["lucknow", "lucknowdiaries"],
    "ahmedabad": ["ahmedabad", "amdbuzz"],
    "chandigarh": ["chandigarh", "chdlife"],
    "indore": ["indore", "indorediaries"],
    "bhopal": ["bhopal", "bhopaldiaries"],
    "agra": ["agra", "agradiaries"],
    "noida": ["noida", "noidadiaries"],
    "gurugram": ["gurgaon", "gurugram"],
    "gurgaon": ["gurgaon", "gurugram"],
    "surat": ["surat", "suratcity"],
    "kochi": ["kochi", "kochigram"],
    "goa": ["goa", "goaindia", "goabeaches"],
}

STRATEGY_MIX = {
    "broad":    {"broad": 5, "mid": 5, "niche": 2},
    "balanced": {"broad": 2, "mid": 5, "niche": 4},
    "niche":    {"broad": 1, "mid": 4, "niche": 7},
}

GENERIC_OVERUSED = {"viral", "trending", "explore", "reels", "foryou", "fyp",
                    "viralreels", "trendingreels", "instagood", "love", "like"}


def _clean(tags: Iterable[str]) -> list[str]:
    out: list[str] = []
    for raw in tags:
        t = slug(raw)
        if not t or len(t) < 3 or len(t) > 40:
            continue
        if t in BANNED_HASHTAGS or t in out:
            continue
        if re.fullmatch(r"\d+", t):
            continue
        out.append(t)
    return out


def _keyword_boost(tags: list[str], kw: list[str]) -> list[str]:
    """Stable sort: tags containing a content keyword first."""
    def score(item: tuple[int, str]) -> tuple[int, int]:
        idx, tag = item
        hit = any(k and len(k) > 3 and k in tag for k in kw)
        return (0 if hit else 1, idx)
    return [t for _, t in sorted(enumerate(tags), key=score)]


def location_tags(location: str) -> list[str]:
    loc = (location or "").strip().lower()
    if not loc:
        return []
    if loc in CITY_TAGS:
        return CITY_TAGS[loc]
    for city, tags in CITY_TAGS.items():
        if city in loc or loc in city:
            return tags
    if loc in {"india", "bharat", "in"}:
        return ["india", "indiancreator", "indianreels"]
    if loc in {"global", "world", "worldwide", "none"}:
        return []
    return [slug(loc)]


def build_hashtags(
    topic: str,
    brief: str,
    niche: str,
    settings: dict[str, Any],
    keywords: list[str] | None = None,
    seed: int = 0,
) -> dict[str, Any]:
    rng = random.Random(seed)
    lib = niche_info(niche)
    kw = keywords if keywords is not None else keywords_from(f"{topic} {brief}")
    kw_slug = [k.replace(" ", "") for k in kw]
    kw_set = set(kw_slug)

    strategy = str(settings.get("hashtag_strategy", "balanced")).lower()
    mix = STRATEGY_MIX.get(strategy, STRATEGY_MIX["balanced"])
    total = max(3, min(30, int(settings.get("hashtag_count", 12) or 12)))

    tiers: dict[str, list[str]] = {
        "broad": _keyword_boost(_clean(lib["broad"]), kw_slug),
        "mid": _keyword_boost(_clean(lib["mid"]), kw_slug),
        "niche": _keyword_boost(_clean(lib["niche"]), kw_slug),
    }

    picked: list[str] = []
    counts: dict[str, int] = {}
    for tier in ("broad", "mid", "niche"):
        want = mix[tier]
        pool = [t for t in tiers[tier] if t not in kw_set]
        take = min(want, len(pool))
        chosen = pool[:take] if take >= len(pool) else rng.sample(pool[: max(take + 6, take)], take)
        picked.extend(chosen)
        counts[tier] = len(chosen)

    # exact keyword tags (if the keyword itself is a sane tag)
    for k in kw_slug:
        if len(picked) >= total:
            break
        if 4 <= len(k) <= 22 and k not in BANNED_HASHTAGS and k not in picked and " " not in k:
            picked.append(k)

    # brand + location + a couple of niche-matched topic tags
    brand = slug(settings.get("brand_hashtag") or settings.get("brand_name") or "")
    if brand and 2 < len(brand) <= 25 and brand not in BANNED_HASHTAGS:
        picked.append(brand)

    loc = location_tags(str(settings.get("location") or ""))
    for tag in loc[:2]:
        if len(picked) < total:
            picked.append(tag)

    # user-typed hashtags inside the brief always win
    manual = [t for t in extract_hashtags(brief) if t not in BANNED_HASHTAGS]

    final: list[str] = []
    for tag in manual + picked:
        if tag and tag not in final:
            final.append(tag)
    final = _clean(final)[: max(total, len(manual))]

    return {
        "tags": final,
        "text": " ".join("#" + t for t in final),
        "tiers": counts,
        "strategy": strategy,
        "keywords": kw,
        "notes": [
            f"{total} tags · mix {counts['broad']} broad / {counts['mid']} mid / {counts['niche']} niche",
            "Banned/spam hashtags automatically filter ho gaye." if BANNED_HASHTAGS else "",
        ],
    }


def analyse_hashtags(tags: list[str], total_setting: int = 12) -> dict[str, Any]:
    """Quality check used by the scorer."""
    issues: list[str] = []
    lower = [t.lower().lstrip("#") for t in tags]
    n = len([t for t in lower if t])
    banned = [t for t in lower if t in BANNED_HASHTAGS]
    dupes = {t for t in lower if lower.count(t) > 1}
    overused = [t for t in lower if t in GENERIC_OVERUSED]

    if n == 0:
        issues.append("Koi hashtag nahi hai — discovery ke liye 8–15 tags chahiye.")
    elif n < 5:
        issues.append(f"Sirf {n} hashtag — 8–15 tag rakho, reach better hoti hai.")
    elif n > 30:
        issues.append(f"{n} hashtags — Instagram ki limit 30 hai, extra tags spam lagte hain.")
    elif n > total_setting + 6:
        issues.append(f"{n} tags thoda zyada hai — 8–15 hi effective rehte hain.")
    if banned:
        issues.append("Spam/banned tags mile: " + ", ".join("#" + b for b in banned[:4]))
    if dupes:
        issues.append("Duplicate tags: " + ", ".join("#" + d for d in list(dupes)[:3]))
    if n and len(overused) >= max(3, n // 2):
        issues.append("Zyada generic tags (#viral #trending) — niche tags zyada rakho.")
    return {"count": n, "banned": banned, "duplicates": sorted(dupes), "issues": issues}
