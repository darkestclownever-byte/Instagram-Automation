"""Small text utilities: keyword extraction, slugging, similarity."""
from __future__ import annotations

import re
import unicodedata

from ..knowledge import STOPWORDS

_WORD_RE = re.compile(r"[A-Za-z0-9\u0900-\u097F]+")
_HASHTAG_RE = re.compile(r"#([A-Za-z0-9_\u0900-\u097F]+)")


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD_RE.findall(text or "")]


def extract_hashtags(text: str) -> list[str]:
    return [m.lower() for m in _HASHTAG_RE.findall(text or "")]


def keywords_from(text: str, limit: int = 10) -> list[str]:
    """Frequency + bigram aware keyword extraction (language agnostic-ish)."""
    toks = words(text)
    if not toks:
        return []
    counts: dict[str, int] = {}
    ngrams: dict[str, int] = {}
    for i, tok in enumerate(toks):
        if len(tok) < 3 or tok in STOPWORDS or tok.isdigit():
            continue
        counts[tok] = counts.get(tok, 0) + 1
        if i + 1 < len(toks):
            nxt = toks[i + 1]
            if len(nxt) >= 3 and nxt not in STOPWORDS and not nxt.isdigit():
                bi = f"{tok} {nxt}"
                ngrams[bi] = ngrams.get(bi, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], len(kv[0])))
    out: list[str] = []
    for bi, c in sorted(ngrams.items(), key=lambda kv: -kv[1])[:3]:
        if c >= 1 and len(bi.split()) == 2:
            out.append(bi)
    for tok, _ in ranked:
        if tok not in out:
            out.append(tok)
        if len(out) >= limit:
            break
    return out[:limit]


def slug(tag: str) -> str:
    tag = tag.strip().lstrip("#").lower()
    tag = unicodedata.normalize("NFKD", tag)
    tag = re.sub(r"[^a-z0-9_\u0900-\u097F]", "", tag)
    return tag


def topic_from_filename(filename: str) -> str:
    """'home-workout_beginner v2.mp4' → 'home workout beginner'."""
    base = re.sub(r"\.[A-Za-z0-9]{2,5}$", "", filename or "")
    base = re.sub(r"[_\-+.]+", " ", base)
    base = re.sub(r"\b(final|copy|v\d+|hd|4k|1080p|export|render)\b", " ", base, flags=re.I)
    base = re.sub(r"\s+", " ", base).strip()
    return base[:80]


def similarity(a: str, b: str) -> float:
    """Jaccard similarity of word sets (0–1)."""
    sa = {w for w in words(a) if w not in STOPWORDS}
    sb = {w for w in words(b) if w not in STOPWORDS}
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def titlecase_soft(text: str) -> str:
    """Keep user casing but capitalise the very first letter."""
    text = (text or "").strip()
    return text[:1].upper() + text[1:] if text else text


def clip(text: str, limit: int) -> str:
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    if " " in cut:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(",;:- ") + "…"


def detect_niche(text: str, threshold: int = 1) -> str:
    """Guess a niche from topic/brief/filename words. '' if not confident."""
    from ..knowledge import NICHE_LIBRARY

    low = (text or "").lower()
    if not low.strip():
        return ""
    best, best_score = "", 0.0
    for niche, info in NICHE_LIBRARY.items():
        if niche == "general":
            continue
        score = 0.0
        for kw in info.get("keywords", []):
            kw = kw.lower()
            if len(kw) < 3 or kw not in low:
                continue
            # longer / multi-word matches are stronger signals
            weight = 1.0 + (len(kw.split()) - 1) * 0.8 + min(len(kw), 12) * 0.05
            if " " in kw and kw in low:
                weight += 0.6
            score += weight
        if score > best_score:
            best, best_score = niche, score
    return best if best_score >= threshold else ""
