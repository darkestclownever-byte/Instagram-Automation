"""Caption generator: brief-driven structure, hook + body + CTA + hashtags.

Works fully offline with templated copy; if an OpenAI-compatible key is saved
the same call can be upgraded to an LLM and the templated result is the
fallback whenever the model fails or returns junk.
"""
from __future__ import annotations

import json
import random
import re
from typing import Any

import httpx

from ..knowledge import (
    BODY_LINES, BODY_LINES_NEUTRAL, CTAS, EMOJIS, HOOKS, SKILL_NICHES,
    TONE_OPENERS, VISUAL_NICHES,
)
from .hashtags import build_hashtags
from .text import clip, detect_niche, extract_hashtags, keywords_from, titlecase_soft

MAX_CAPTION = 2200
HOOK_PREVIEW = 125  # characters visible before "more"

_BULLET_SPLIT = re.compile(r"[\n•|;]+|(?<=[.!?])\s+(?=[A-Za-z0-9\u0900-\u097F])")
_NUM_PREFIX = re.compile(r"^\s*(?:[-*•>]|\d+[.)])\s*")


def _brief_lines(brief: str) -> list[str]:
    brief = (brief or "").strip()
    if not brief:
        return []
    raw = [p for p in _BULLET_SPLIT.split(brief) if p.strip()]
    lines = [titlecase_soft(_NUM_PREFIX.sub("", p).strip(" .")) for p in raw]
    lines = [ln for ln in lines if len(ln) > 6]
    if len(lines) == 1 and len(lines[0]) > 110:
        parts = [p.strip() for p in re.split(r",\s*", lines[0]) if p.strip()]
        if len(parts) >= 3:
            lines = [titlecase_soft(p) for p in parts]
    return lines[:5]


def _topic_phrase(topic: str, brief: str, kw: list[str]) -> str:
    if topic.strip():
        return clip(topic.strip().rstrip("."), 60)
    for line in _brief_lines(brief):
        return clip(line.rstrip("."), 60)
    if kw:
        return clip(kw[0], 40)
    return "is topic"


def _emoji(rng: random.Random, level: str, count: int = 1) -> list[str]:
    pool = EMOJIS.get(level, EMOJIS["medium"])
    if not pool:
        return [""] * count
    return [rng.choice(pool) for _ in range(count)]


def _has_risk(text: str, risky: set[str]) -> bool:
    low = text.lower()
    return any(w in low for w in risky)


async def _llm_caption(payload: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any] | None:
    key = settings.get("llm_api_key") or ""
    if not (settings.get("llm_enabled") and key):
        return None
    base = (settings.get("llm_base_url") or "https://api.openai.com/v1").rstrip("/")
    model = settings.get("llm_model") or "gpt-4o-mini"
    lang = {"en": "English", "hinglish": "Hinglish (Roman script)", "hi": "Hindi (Devanagari)"}.get(
        payload["language"], "Hinglish"
    )
    niche = payload.get("niche_label", "general")
    sys_prompt = (
        "You are an Instagram Reels growth copywriter for Indian audiences. "
        "Reply with STRICT JSON only, keys: hook (string), body (array of 2-4 short strings), "
        "cta (string), keywords (array of 3-6 search keywords), audio_name (string).\n"
        f"Language: {lang}. Niche: {niche}. Tone: {payload['tone']}.\n"
        "Rules: hook max 90 characters and must contain the main keyword; no clickbait lies; "
        "no more than 3 emojis total; each body line under 120 characters; "
        "cta asks for a save/share/comment; never mention being an AI."
    )
    user = (
        f"Topic: {payload['topic']}\nBrief: {payload['brief'] or '(none)'}\n"
        f"Known keywords: {', '.join(payload['keywords'][:6])}\n"
        f"Brand: {payload.get('brand') or 'none'}"
    )
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            res = await client.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0.8,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {"role": "system", "content": sys_prompt},
                        {"role": "user", "content": user},
                    ],
                },
            )
            res.raise_for_status()
            data = res.json()
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        if not parsed.get("hook"):
            return None
        return parsed
    except Exception:
        return None


def compose_caption(
    language: str,
    tone: str,
    hook: str,
    body: list[str],
    cta: str,
    hashtag_text: str,
) -> str:
    parts = [hook.strip(), ""]
    if body:
        parts.append("\n".join(body))
        parts.append("")
    parts.append(cta.strip())
    if hashtag_text:
        parts.append("")
        parts.append(hashtag_text)
    caption = "\n".join(parts).strip()
    if len(caption) > MAX_CAPTION:
        caption = caption[: MAX_CAPTION - 1].rstrip() + "…"
    return caption


async def generate_for_reel(
    reel: dict[str, Any],
    settings: dict[str, Any],
    seed: int | None = None,
) -> dict[str, Any]:
    """Generate caption + hashtags + suggestions for one reel row."""
    rng = random.Random(seed if seed is not None else random.randrange(1, 10**9))
    language = (reel.get("language") or settings.get("language") or "hinglish").lower()
    if language not in HOOKS:
        language = "hinglish"
    tone = (reel.get("tone") or settings.get("tone") or "friendly").lower()
    topic = (reel.get("topic") or "").strip()
    brief = (reel.get("brief") or "").strip()
    niche = (reel.get("niche") or "").lower()
    if not niche and settings.get("auto_detect_niche", True):
        niche = detect_niche(f"{topic} {brief} {reel.get('filename', '')}")
    niche = niche or (settings.get("niche") or "general").lower()
    emoji_level = str(settings.get("emoji_level", "medium")).lower()

    kw = keywords_from(f"{topic} {brief}", limit=10)
    topic_phrase = _topic_phrase(topic, brief, kw)
    n_small = rng.choice([3, 5, 7])

    flavour = "skill" if niche in SKILL_NICHES else "showcase"
    hook_pool = HOOKS.get(language, HOOKS["hinglish"])[flavour]
    hook = rng.choice(hook_pool).format(topic=topic_phrase, n=n_small)
    openers = TONE_OPENERS.get(tone, {}).get(language)

    lines = _brief_lines(brief)
    if lines:
        body = []
        numbered = len(lines) >= 3
        numerals = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣"]
        for i, ln in enumerate(lines[:4]):
            prefix = numerals[i] + " " if numbered else ""
            body.append(prefix + clip(ln, 150))
    else:
        pool = BODY_LINES_NEUTRAL if niche in VISUAL_NICHES else BODY_LINES
        picked = rng.sample(pool.get(language, pool["hinglish"]), k=2)
        body = [p.format(topic=topic_phrase, n=n_small) for p in picked]
        if openers:
            body.insert(0, openers)

    cta_setting = (settings.get("cta_template") or "").strip()
    # a fixed CTA string in the account's default language would look odd on a
    # reel written in another language, so fall back to that language's library
    if language != (settings.get("language") or language):
        cta_setting = ""
    if cta_setting and cta_setting.lower() not in {"none", "-"}:
        cta = cta_setting.format(topic=topic_phrase, brand=settings.get("brand_name") or "")
        if not re.search(r"[👇🔖🔥✨💯🙌➡️➡]", cta):
            cta += " 🔖"
    else:
        cta = rng.choice(CTAS.get(language, CTAS["hinglish"])).format(topic=topic_phrase)

    # emoji garnish
    if emoji_level != "none":
        if body and not re.match(r"^\d️⃣", body[0]):
            body[0] = body[0] + " " + _emoji(rng, emoji_level)[0]
        if len(body) > 1 and emoji_level in {"medium", "high"} and not body[1].endswith(("✨", "🔥", "✅")):
            body[-1] = body[-1] + " " + _emoji(rng, emoji_level)[0]

    brand = settings.get("brand_name") or ""
    if brand and language != "hi":
        cta = cta  # brand mention is handled through the hashtag

    # ── optional LLM upgrade ────────────────────────────────────────────
    source = "template"
    if settings.get("llm_enabled") and settings.get("llm_api_key"):
        from ..knowledge import NICHE_LIBRARY
        parsed = await _llm_caption(
            {
                "topic": topic_phrase,
                "brief": brief,
                "keywords": kw,
                "language": language,
                "tone": tone,
                "brand": brand,
                "niche_label": NICHE_LIBRARY.get(niche, {}).get("label", "general"),
            },
            settings,
        )
        if parsed:
            source = "llm"
            hook = str(parsed.get("hook") or hook)[:200]
            llm_body = [str(x)[:200] for x in (parsed.get("body") or [])][:4]
            if llm_body:
                body = llm_body
            if parsed.get("cta"):
                cta = str(parsed["cta"])[:200]
            for extra in parsed.get("keywords") or []:
                extra = str(extra).strip().lower()
                if extra and extra not in kw:
                    kw.append(extra)

    tags = build_hashtags(topic_phrase, brief, niche, settings, keywords=kw, seed=seed or 0)
    caption = compose_caption(language, tone, hook, body, cta, tags["text"])

    tips: list[str] = []
    if not brief:
        tips.append("Brief me 1–2 line context likho (kya dikh raha hai, kya sikhana hai) — caption kaafi better ho jayega.")
    if len(extract_hashtags(caption)) > 15:
        tips.append("15 se zyada hashtag rakhne se engagement rate girta dikha hai — 8–15 try karo.")
    if len((hook or "").split()) > 18:
        tips.append("Hook chhota rakho — 12–14 words tak, warna preview me hi kat jayega.")
    if language == "hinglish" and not any(q in caption for q in ("?",)):
        tips.append("Ek chhota sawaal caption me daalo — comments badhte hain aur wo strong ranking signal hai.")

    return {
        "caption": caption,
        "hook": hook,
        "cta": cta,
        "hashtags": tags["tags"],
        "hashtag_text": tags["text"],
        "keywords": kw,
        "body": body,
        "language": language,
        "niche": niche,
        "source": source,
        "hashtag_notes": [n for n in tags["notes"] if n],
        "tips": tips,
    }
