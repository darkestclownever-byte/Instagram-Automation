"""SQLite storage layer: schema, settings, reels CRUD, activity log."""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from typing import Any, Iterable

from .config import DB_PATH, ensure_dirs

_local = threading.local()
_init_lock = threading.Lock()
_initialised = False

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reels (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at      REAL NOT NULL,
    updated_at      REAL NOT NULL,

    -- source file
    filename        TEXT NOT NULL,
    stored_name     TEXT NOT NULL,
    size_bytes      INTEGER NOT NULL DEFAULT 0,
    video_url       TEXT DEFAULT '',
    duration_ms     INTEGER DEFAULT 0,
    width           INTEGER DEFAULT 0,
    height          INTEGER DEFAULT 0,
    fps             REAL DEFAULT 0,
    codec           TEXT DEFAULT '',
    has_audio       INTEGER DEFAULT 0,
    probe_error     TEXT DEFAULT '',

    -- brief
    topic           TEXT DEFAULT '',
    brief           TEXT DEFAULT '',
    niche           TEXT DEFAULT '',
    language        TEXT DEFAULT '',
    tone            TEXT DEFAULT '',
    keywords        TEXT DEFAULT '[]',

    -- generated content
    caption         TEXT DEFAULT '',
    hook            TEXT DEFAULT '',
    cta             TEXT DEFAULT '',
    hashtags        TEXT DEFAULT '[]',
    hashtag_text    TEXT DEFAULT '',
    audio_name      TEXT DEFAULT '',
    collaborators   TEXT DEFAULT '',
    cover_note      TEXT DEFAULT '',
    cover_url       TEXT DEFAULT '',

    -- scoring
    score           REAL DEFAULT 0,
    score_breakdown TEXT DEFAULT '{}',
    warnings        TEXT DEFAULT '[]',
    tips            TEXT DEFAULT '[]',
    predicted_reach INTEGER DEFAULT 0,

    -- schedule
    status          TEXT NOT NULL DEFAULT 'draft',
    scheduled_at    REAL,
    slot_reason     TEXT DEFAULT '',

    -- publishing
    container_id    TEXT DEFAULT '',
    ig_media_id     TEXT DEFAULT '',
    permalink       TEXT DEFAULT '',
    published_at    REAL,
    attempts        INTEGER DEFAULT 0,
    last_error      TEXT DEFAULT '',
    metrics         TEXT DEFAULT '{}',
    metrics_at      REAL,

    is_demo         INTEGER DEFAULT 0
);

CREATE INDEX IF NOT EXISTS idx_reels_status ON reels(status);
CREATE INDEX IF NOT EXISTS idx_reels_sched  ON reels(scheduled_at);

CREATE TABLE IF NOT EXISTS activity (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      REAL NOT NULL,
    level   TEXT NOT NULL DEFAULT 'info',
    action  TEXT NOT NULL,
    detail  TEXT DEFAULT '',
    reel_id INTEGER
);
"""


def conn() -> sqlite3.Connection:
    global _initialised
    if not _initialised:
        with _init_lock:
            if not _initialised:
                ensure_dirs()
                c = sqlite3.connect(DB_PATH)
                c.row_factory = sqlite3.Row
                c.executescript(SCHEMA)
                c.commit()
                c.close()
                _initialised = True

    c = getattr(_local, "conn", None)
    if c is None:
        c = sqlite3.connect(DB_PATH)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        _local.conn = c
    return c


def query(sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
    return list(conn().execute(sql, tuple(params)).fetchall())


def one(sql: str, params: Iterable[Any] = ()) -> sqlite3.Row | None:
    return conn().execute(sql, tuple(params)).fetchone()


def execute(sql: str, params: Iterable[Any] = ()) -> sqlite3.Cursor:
    c = conn()
    cur = c.execute(sql, tuple(params))
    c.commit()
    return cur


# ── settings ────────────────────────────────────────────────────────────
DEFAULT_SETTINGS: dict[str, Any] = {
    # identity / api
    "ig_user_id": "",
    "ig_username": "",
    "ig_account_type": "",
    "access_token": "",
    "api_version": "v23.0",
    "publish_mode": "dry_run",          # dry_run | live
    "public_media_base_url": "",
    "auto_refresh_insights": True,
    # content defaults
    "niche": "general",
    "language": "hinglish",             # en | hinglish | hi
    "tone": "friendly",
    "brand_name": "",
    "brand_hashtag": "",
    "cta_template": "Save this reel & share it with a friend",
    "emoji_level": "medium",            # none | low | medium | high
    "hashtag_count": 12,
    "hashtag_strategy": "balanced",     # broad | balanced | niche
    "auto_detect_niche": True,          # detect niche from topic/brief/filename
    "location": "India",
    "followers": 1000,
    # scheduling
    "timezone": "Asia/Kolkata",
    "daily_cap": 3,
    "min_gap_minutes": 180,
    "posting_days": "Mon,Tue,Wed,Thu,Fri,Sat,Sun",
    "avoid_hours": "",                  # e.g. "1,2,3,4,5"
    "allow_late_night": False,
    "share_to_feed": True,
    "auto_schedule_on_upload": True,
    # llm
    "llm_enabled": False,
    "llm_base_url": "https://api.openai.com/v1",
    "llm_api_key": "",
    "llm_model": "gpt-4o-mini",
    # meta
    "onboarded": False,
}

BOOL_KEYS = {"allow_late_night", "share_to_feed", "llm_enabled", "auto_refresh_insights", "onboarded", "auto_detect_niche"}
INT_KEYS = {"hashtag_count", "daily_cap", "min_gap_minutes", "followers"}


def get_settings() -> dict[str, Any]:
    out = dict(DEFAULT_SETTINGS)
    for row in query("SELECT key, value FROM settings"):
        try:
            out[row["key"]] = json.loads(row["value"])
        except (json.JSONDecodeError, TypeError):
            out[row["key"]] = row["value"]
    return out


def public_settings() -> dict[str, Any]:
    """Settings safe to send to the browser (secrets masked)."""
    s = get_settings()
    s["access_token_set"] = bool(s.get("access_token"))
    s["llm_api_key_set"] = bool(s.get("llm_api_key"))
    s["llm_api_key"] = "***" if s.get("llm_api_key") else ""
    s["access_token"] = ("…" + s["access_token"][-4:]) if s.get("access_token") else ""
    return s


def save_settings(patch: dict[str, Any]) -> dict[str, Any]:
    current = get_settings()
    merged = dict(current)
    for key, value in patch.items():
        if key not in DEFAULT_SETTINGS or key in {"access_token_set", "llm_api_key_set"}:
            continue
        # keep secrets when the UI echoes back a mask
        if key in {"access_token", "llm_api_key"} and isinstance(value, str):
            if value.strip() in {"", "***"} or value.startswith("…"):
                continue
        if key in BOOL_KEYS:
            value = bool(value)
        elif key in INT_KEYS:
            try:
                value = int(value)
            except (TypeError, ValueError):
                continue
        merged[key] = value
    for key, value in merged.items():
        execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, json.dumps(value)),
        )
    return get_settings()


# ── activity log ────────────────────────────────────────────────────────
def log(action: str, detail: str = "", level: str = "info", reel_id: int | None = None) -> None:
    execute(
        "INSERT INTO activity(ts, level, action, detail, reel_id) VALUES(?,?,?,?,?)",
        (time.time(), level, action, detail[:2000], reel_id),
    )


def recent_activity(limit: int = 40) -> list[dict[str, Any]]:
    return [dict(r) for r in query("SELECT * FROM activity ORDER BY id DESC LIMIT ?", (limit,))]
