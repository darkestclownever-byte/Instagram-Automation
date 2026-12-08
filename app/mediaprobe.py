"""Tiny dependency-free MP4 / MOV inspector.

We only need the handful of facts the Instagram pre-flight check cares about:
duration, frame size, frame rate, audio presence and codec. Everything is read
straight from the ISO-BMFF boxes so the app works without ffmpeg installed.
"""
from __future__ import annotations

import os
import struct
from typing import Any, Iterator

CONTAINER_BOXES = {b"moov", b"trak", b"mdia", b"minf", b"stbl", b"edts", b"udta"}


def _boxes(f, start: int, end: int) -> Iterator[tuple[bytes, int, int]]:
    """Yield (type, data_start, box_end) for boxes between start and end."""
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        head = f.read(8)
        if len(head) < 8:
            return
        size = struct.unpack(">I", head[:4])[0]
        btype = head[4:8]
        header = 8
        if size == 1:
            ext = f.read(8)
            if len(ext) < 8:
                return
            size = struct.unpack(">Q", ext)[0]
            header = 16
        elif size == 0:
            size = end - pos
        if size < header or pos + size > end:
            return
        yield btype, pos + header, pos + size
        pos += size


def _find(f, start: int, end: int, btype: bytes) -> tuple[int, int] | None:
    for t, ds, de in _boxes(f, start, end):
        if t == btype:
            return ds, de
    return None


def _mvhd_duration(f, ds: int, de: int) -> tuple[int, int] | None:
    f.seek(ds)
    data = f.read(de - ds)
    if not data:
        return None
    version = data[0]
    try:
        if version == 1:
            timescale = struct.unpack(">I", data[20:24])[0]
            duration = struct.unpack(">Q", data[24:32])[0]
        else:
            timescale = struct.unpack(">I", data[12:16])[0]
            duration = struct.unpack(">I", data[16:20])[0]
    except struct.error:
        return None
    return timescale, duration


def _tkhd_dims(f, ds: int, de: int) -> tuple[int, int]:
    f.seek(ds)
    data = f.read(de - ds)
    if not data:
        return 0, 0
    version = data[0]
    off = 88 if version == 1 else 76
    try:
        w = struct.unpack(">I", data[off:off + 4])[0] >> 16
        h = struct.unpack(">I", data[off + 4:off + 8])[0] >> 16
        return w, h
    except struct.error:
        return 0, 0


def _mdhd(f, ds: int, de: int) -> tuple[int, int] | None:
    f.seek(ds)
    data = f.read(de - ds)
    if not data:
        return None
    version = data[0]
    try:
        if version == 1:
            timescale = struct.unpack(">I", data[20:24])[0]
            duration = struct.unpack(">Q", data[24:32])[0]
        else:
            timescale = struct.unpack(">I", data[12:16])[0]
            duration = struct.unpack(">I", data[16:20])[0]
    except struct.error:
        return None
    return timescale, duration


def _handler(f, ds: int, de: int) -> str:
    f.seek(ds)
    data = f.read(min(de - ds, 32))
    return data[8:12].decode("latin-1", "ignore") if len(data) >= 12 else ""


def _codec(f, ds: int, de: int) -> str:
    f.seek(ds)
    data = f.read(min(de - ds, 64))
    if len(data) < 16:
        return ""
    return data[12:16].decode("latin-1", "ignore").strip("\x00 ")


def _sample_count(f, ds: int, de: int) -> int:
    f.seek(ds)
    data = f.read(min(de - ds, 1024 * 512))
    if len(data) < 8:
        return 0
    entries = struct.unpack(">I", data[4:8])[0]
    total = 0
    for i in range(min(entries, 200000)):
        off = 8 + i * 8
        if off + 8 > len(data):
            break
        total += struct.unpack(">I", data[off:off + 4])[0]
    return total


def probe_video(path: str) -> dict[str, Any]:
    """Return a dict of technical facts about a video file (best effort)."""
    info: dict[str, Any] = {
        "duration_ms": 0,
        "width": 0,
        "height": 0,
        "fps": 0.0,
        "codec": "",
        "has_audio": False,
        "probe_error": "",
    }
    try:
        size = os.path.getsize(path)
        info["size_bytes"] = size
        with open(path, "rb") as f:
            moov = _find(f, 0, size, b"moov")
            if not moov:
                info["probe_error"] = "moov box nahi mila — file corrupt ya non-MP4 hai"
                return info
            mstart, mend = moov

            mvhd_ds, mvhd_de = _find(f, mstart, mend, b"mvhd") or (0, 0)
            if mvhd_ds:
                d = _mvhd_duration(f, mvhd_ds, mvhd_de)
                if d and d[0]:
                    info["duration_ms"] = int(d[1] * 1000 / d[0])

            video_trak_dur = 0
            for t, ts, te in _boxes(f, mstart, mend):
                if t != b"trak":
                    continue
                mdia = _find(f, ts, te, b"mdia")
                if not mdia:
                    continue
                hdlr = _find(f, mdia[0], mdia[1], b"hdlr")
                handler = _handler(f, hdlr[0], hdlr[1]) if hdlr else ""
                if handler == "soun":
                    info["has_audio"] = True
                elif handler == "vide" and not info["width"]:
                    tkhd = _find(f, ts, te, b"tkhd")
                    if tkhd:
                        w, h = _tkhd_dims(f, tkhd[0], tkhd[1])
                        if w and h:
                            info["width"], info["height"] = w, h
                    mdhd = _find(f, mdia[0], mdia[1], b"mdhd")
                    if mdhd:
                        d = _mdhd(f, mdhd[0], mdhd[1])
                        if d and d[0]:
                            video_trak_dur = int(d[1] * 1000 / d[0])
                    minf = _find(f, mdia[0], mdia[1], b"minf")
                    stbl = _find(f, minf[0], minf[1], b"stbl") if minf else None
                    if stbl:
                        stsd = _find(f, stbl[0], stbl[1], b"stsd")
                        if stsd:
                            info["codec"] = _codec(f, stsd[0], stsd[1])
                        stts = _find(f, stbl[0], stbl[1], b"stts")
                        if stts and video_trak_dur:
                            n = _sample_count(f, stts[0], stts[1])
                            if n:
                                info["fps"] = round(n / (video_trak_dur / 1000), 2)
            if not info["duration_ms"]:
                info["duration_ms"] = video_trak_dur
    except Exception as exc:  # pragma: no cover - defensive
        info["probe_error"] = f"{type(exc).__name__}: {exc}"
    return info


def preflight(info: dict[str, Any]) -> dict[str, Any]:
    """Instagram Reels publishing checks. Returns {ok, issues, notes}."""
    issues: list[str] = []
    notes: list[str] = []

    dur = (info.get("duration_ms") or 0) / 1000
    size_mb = (info.get("size_bytes") or 0) / (1024 * 1024)
    w, h = info.get("width") or 0, info.get("height") or 0
    fps = info.get("fps") or 0
    codec = (info.get("codec") or "").lower()

    if not dur:
        issues.append("Video duration detect nahi hui — file play/parse check karo.")
    elif dur < 3:
        issues.append("Reel bahut chhoti hai (3s se kam) — hook dikhne ka time hi nahi milega.")
    elif dur < 5:
        notes.append("5s se chhoti Reel Reels tab eligibility se bahar ho sakti hai — 7–30s best hai.")
    elif dur > 90:
        issues.append("90s se lambi Reel Reels tab me eligible nahi hoti (regular video ban jayegi).")
    elif dur > 60:
        notes.append("60s+ Reels pe retention girta hai — first 3 second pe zyada mehnat karo.")

    if not w or not h:
        notes.append("Frame size detect nahi hua — 1080×1920 (9:16) recommend karte hain.")
    else:
        ratio = w / h
        if abs(ratio - 9 / 16) > 0.02:
            issues.append(f"Aspect ratio {w}×{h} hai, 9:16 (1080×1920) chahiye — warna Reels tab me reach kategi.")
        elif w < 720:
            notes.append(f"Resolution {w}×{h} thoda low hai — 1080×1920 pe text crisp dikhta hai.")

    if fps and fps < 23:
        issues.append(f"Frame rate {fps} fps — Instagram 23–60 fps expect karta hai.")
    if codec and codec not in {"avc1", "avc3", "hvc1", "hev1"}:
        notes.append(f"Codec '{codec}' detected — H.264 (avc1) safest hai, warna upload fail ho sakta hai.")
    if size_mb > 100:
        issues.append(f"File {size_mb:.0f} MB — Instagram limit 100 MB hai, compress karo.")
    if not info.get("has_audio"):
        notes.append("Audio track nahi mila — trending sound ya voiceover add karne se reach badhti hai.")

    return {"ok": not issues, "issues": issues, "notes": notes}
