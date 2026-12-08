"""Instagram Graph API client (Reels publishing + insights).

Supports both login flavours:
  • Instagram API with Instagram Login  → graph.instagram.com  (token starts with IG…)
  • Instagram API with Facebook Login    → graph.facebook.com

Publishing needs an INSTAGRAM BUSINESS account (creator is not supported for
API publishing) and a publicly reachable video URL, because Meta's servers pull
the file themselves.
"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx

PUBLISH_SCOPES_HINT = (
    "instagram_business_basic, instagram_business_content_publish, "
    "instagram_business_manage_insights"
)


class IGError(Exception):
    def __init__(self, message: str, code: Any = None, subcode: Any = None, transient: bool = False):
        super().__init__(message)
        self.message = message
        self.code = code
        self.subcode = subcode
        self.transient = transient


def base_url(settings: dict[str, Any]) -> str:
    token = settings.get("access_token") or ""
    host = "https://graph.instagram.com" if token.startswith("IG") else "https://graph.facebook.com"
    version = (settings.get("api_version") or "v23.0").strip("/")
    return f"{host}/{version}"


def _token(settings: dict[str, Any]) -> str:
    token = (settings.get("access_token") or "").strip()
    if not token:
        raise IGError("Access token set nahi hai. Settings → Instagram me token paste karo.")
    return token


def _user_id(settings: dict[str, Any]) -> str:
    uid = str(settings.get("ig_user_id") or "").strip()
    if not uid:
        raise IGError("Instagram Business account ID set nahi hai (Settings → Instagram).")
    return uid


async def _request(
    settings: dict[str, Any],
    method: str,
    path: str,
    params: dict[str, Any] | None = None,
    data: dict[str, Any] | None = None,
) -> dict[str, Any]:
    url = f"{base_url(settings)}/{path.lstrip('/')}"
    q = dict(params or {})
    q["access_token"] = _token(settings)
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            if method == "GET":
                res = await client.get(url, params=q)
            else:
                res = await client.post(url, params=q, data=data or {})
    except httpx.HTTPError as exc:
        raise IGError(f"Network error: {exc}", transient=True) from exc

    try:
        payload = res.json()
    except ValueError:
        payload = {"error": {"message": res.text[:300]}}

    if res.status_code >= 400 or "error" in payload:
        err = payload.get("error") or {}
        msg = err.get("message") or f"HTTP {res.status_code}"
        code = err.get("code")
        sub = err.get("error_subcode")
        hint = ""
        if code == 190:
            hint = " Token invalid/expired hai — naya long-lived token banao."
        elif code == 10 or code == 200:
            hint = " Permission missing — app review me content_publish scope approve karwao."
        elif code == 9 or sub == 2207042:
            hint = " 24h publishing limit hit ho gayi — thodi der baad try karo."
        elif sub == 2207001:
            hint = " Video processing fail hui — 1–2 retry ke baad naya container banao."
        raise IGError(
            f"{msg}{hint}",
            code=code,
            subcode=sub,
            transient=bool(sub == 2207001 or code in (1, 2) or res.status_code >= 500),
        )
    return payload


async def verify_connection(settings: dict[str, Any]) -> dict[str, Any]:
    """Fetch account basics — doubles as a token test."""
    uid = _user_id(settings)
    data = await _request(
        settings, "GET", uid, {"fields": "username,name,followers_count,media_count,profile_picture_url"}
    )
    return {
        "ok": True,
        "username": data.get("username"),
        "name": data.get("name"),
        "followers_count": data.get("followers_count"),
        "media_count": data.get("media_count"),
        "profile_picture_url": data.get("profile_picture_url"),
    }


async def publishing_limit(settings: dict[str, Any]) -> dict[str, Any]:
    uid = _user_id(settings)
    data = await _request(settings, "GET", f"{uid}/content_publishing_limit", {"fields": "quota_usage,config"})
    items = data.get("data") or [{}]
    first = items[0] if items else {}
    config = first.get("config") or {}
    return {
        "usage": first.get("quota_usage", 0),
        "total": config.get("quota_total", 100),
        "duration": config.get("quota_duration", 86400),
    }


async def create_reel_container(
    settings: dict[str, Any],
    video_url: str,
    caption: str,
    *,
    share_to_feed: bool = True,
    audio_name: str = "",
    collaborators: str = "",
    cover_url: str = "",
    thumb_offset: int | None = None,
) -> str:
    uid = _user_id(settings)
    if not video_url:
        raise IGError("video_url khaali hai — reel ka public URL chahiye.")
    data: dict[str, Any] = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption[:2200],
        "share_to_feed": "true" if share_to_feed else "false",
    }
    if audio_name:
        data["audio_name"] = audio_name[:100]
    if collaborators:
        data["collaborators"] = collaborators
    if cover_url:
        data["cover_url"] = cover_url
    elif thumb_offset is not None:
        data["thumb_offset"] = str(int(thumb_offset))
    res = await _request(settings, "POST", f"{uid}/media", data=data)
    container_id = res.get("id")
    if not container_id:
        raise IGError("Container create hua par id nahi mili.", transient=True)
    return str(container_id)


async def wait_for_container(
    settings: dict[str, Any], container_id: str, timeout: int = 300, interval: float = 5.0
) -> str:
    elapsed = 0.0
    last = "IN_PROGRESS"
    while elapsed < timeout:
        res = await _request(settings, "GET", container_id, {"fields": "status_code,status"})
        last = (res.get("status_code") or "IN_PROGRESS").upper()
        if last == "FINISHED":
            return last
        if last in {"ERROR", "EXPIRED"}:
            raise IGError(
                f"Video processing fail ho gayi (status {last}). Specs check karo: "
                "9:16, H.264/AAC, ≤100 MB, moov atom front.",
                transient=True,
            )
        await asyncio.sleep(interval)
        elapsed += interval
    raise IGError(f"Container 5 minute me ready nahi hua (last status {last}).", transient=True)


async def publish_container(settings: dict[str, Any], container_id: str) -> dict[str, Any]:
    uid = _user_id(settings)
    res = await _request(settings, "POST", f"{uid}/media_publish", data={"creation_id": container_id})
    media_id = str(res.get("id") or "")
    if not media_id:
        raise IGError("Publish hua par media id nahi mili.", transient=True)
    permalink = ""
    try:
        meta = await _request(settings, "GET", media_id, {"fields": "permalink,media_product_type"})
        permalink = meta.get("permalink") or ""
    except IGError:
        pass
    return {"media_id": media_id, "permalink": permalink}


async def publish_reel(settings: dict[str, Any], **kwargs: Any) -> dict[str, Any]:
    container = await create_reel_container(settings, **kwargs)
    await wait_for_container(settings, container)
    return await publish_container(settings, container)


async def media_metrics(settings: dict[str, Any], media_id: str) -> dict[str, Any]:
    metrics = "reach,likes,comments,saves,shares,plays,total_interactions"
    try:
        res = await _request(settings, "GET", f"{media_id}/insights", {"metric": metrics})
    except IGError:
        res = await _request(settings, "GET", f"{media_id}/insights", {"metric": "reach,likes,comments,saves,shares"})
    out: dict[str, Any] = {}
    for item in res.get("data") or []:
        name = item.get("name")
        values = item.get("values") or []
        if name and values:
            out[name] = values[0].get("value", 0)
    return out


def public_video_url(settings: dict[str, Any], reel: dict[str, Any]) -> str:
    direct = (reel.get("video_url") or "").strip()
    if direct:
        return direct
    base = (settings.get("public_media_base_url") or "").strip().rstrip("/")
    stored = reel.get("stored_name") or ""
    if base and stored:
        return f"{base}/media/{stored}"
    return ""


# ── one-shot setup helpers ───────────────────────────────────────────────
async def _raw_get(host: str, version: str, path: str, params: dict[str, Any], token: str) -> dict[str, Any]:
    q = dict(params)
    q["access_token"] = token
    try:
        async with httpx.AsyncClient(timeout=45) as client:
            res = await client.get(f"{host}/{version}/{path.lstrip('/')}", params=q)
    except httpx.HTTPError as exc:
        raise IGError(
            f"Meta tak network nahi pahunch raha ({type(exc).__name__}). "
            "Is machine/environment se graph.instagram.com khulta hona chahiye — "
            "sandbox/preview me outbound block ho sakta hai, apne laptop ya deployed server pe try karo.",
            transient=True,
        ) from exc
    try:
        payload = res.json()
    except ValueError:
        raise IGError(f"Unexpected response: {res.text[:200]}", transient=True)
    if res.status_code >= 400 or "error" in payload:
        err = payload.get("error") or {}
        raise IGError(
            err.get("message") or f"HTTP {res.status_code}",
            code=err.get("code"), subcode=err.get("error_subcode"),
        )
    return payload


async def discover_account(token: str, api_version: str = "v23.0") -> dict[str, Any]:
    """Token se IG business account khud dhoondh lo.

    Handles both login flavours:
      • Instagram Login (token "IG…") → graph.instagram.com/me
      • Facebook Login  (token "EAA…") → /me/accounts → page → instagram_business_account
    """
    token = (token or "").strip()
    version = (api_version or "v23.0").strip("/")
    if not token:
        raise IGError("Token khaali hai.")

    out: dict[str, Any] = {
        "host": "", "ig_user_id": "", "username": "", "account_type": "",
        "followers": 0, "media_count": 0, "login_type": "", "candidates": [],
    }
    errors: list[str] = []

    hosts = ["https://graph.instagram.com"] if token.startswith("IG") else [
        "https://graph.facebook.com", "https://graph.instagram.com"
    ]

    for host in hosts:
        # 1) direct IG user lookup
        for fields in (
            "user_id,username,account_type,followers_count,media_count",
            "id,username,account_type",
            "id,username",
        ):
            try:
                me = await _raw_get(host, version, "me", {"fields": fields}, token)
            except IGError as exc:
                errors.append(f"{host}: {exc.message}")
                break
            uid = str(me.get("user_id") or me.get("id") or "")
            if me.get("username") and uid:
                out.update(
                    host=host, ig_user_id=uid, username=me.get("username", ""),
                    account_type=(me.get("account_type") or me.get("account_type") or ""),
                    followers=int(me.get("followers_count") or 0),
                    media_count=int(me.get("media_count") or 0),
                    login_type="instagram_login" if "instagram.com" in host else "facebook_login",
                )
                out["candidates"].append({"id": uid, "username": out["username"], "source": host})
                return out

        # 2) Facebook page → linked IG business account
        if "facebook.com" in host:
            try:
                pages = await _raw_get(
                    host, version, "me/accounts",
                    {"fields": "name,instagram_business_account{id,username}"}, token,
                )
            except IGError as exc:
                errors.append(f"{host}/me/accounts: {exc.message}")
                pages = {}
            for page in pages.get("data") or []:
                ig = page.get("instagram_business_account") or {}
                if ig.get("id"):
                    out["candidates"].append(
                        {"id": str(ig["id"]), "username": ig.get("username", ""),
                         "source": f"page:{page.get('name', '')}"}
                    )
            if out["candidates"]:
                first = out["candidates"][0]
                out.update(
                    host=host, ig_user_id=first["id"], username=first["username"],
                    login_type="facebook_login",
                )
                return out

    raise IGError(
        "Is token se koi Instagram professional account nahi mila. "
        "Token permissions check karo (instagram_business_basic / content_publish). "
        + ("Details: " + " | ".join(errors[-2:]) if errors else "")
    )


async def check_public_url(url: str) -> dict[str, Any]:
    """Verify that a video URL looks publicly downloadable (Meta needs this)."""
    url = (url or "").strip()
    if not url:
        return {"ok": False, "detail": "URL khaali hai."}
    low = url.lower()
    if any(h in low for h in ("localhost", "127.0.0.1", "0.0.0.0", "::1")):
        return {"ok": False, "detail": "localhost URL Meta ke server tak nahi pahunchta — public host chahiye."}
    if not low.startswith("https://"):
        return {"ok": False, "detail": "Instagram sirf https:// URL accept karta hai."}
    try:
        async with httpx.AsyncClient(timeout=20, follow_redirects=True) as client:
            res = await client.get(url, headers={"Range": "bytes=0-1023"})
    except httpx.HTTPError as exc:
        return {"ok": False, "detail": f"URL reachable nahi: {type(exc).__name__}. (Agar aap local machine se test kar rahe ho to kuch CDNs block karte hain — Meta fir bhi fetch kar sakta hai.)"}
    ctype = res.headers.get("content-type", "")
    length = res.headers.get("content-range") or res.headers.get("content-length", "")
    ok = res.status_code in (200, 206) and ("video" in ctype or "octet-stream" in ctype)
    return {
        "ok": ok,
        "status": res.status_code,
        "content_type": ctype,
        "size_hint": length,
        "detail": "Public URL theek hai." if ok else f"Status {res.status_code}, content-type '{ctype}' — video file hona chahiye.",
    }
