import os
import time
import json
import threading
from typing import Any

import instaloader
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

app = FastAPI(title="Instaloader Public Scraper", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET"],
    allow_headers=["*"],
)

_cache: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()
CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "900"))  # 15 min default


def _get_loader() -> instaloader.Instaloader:
    L = instaloader.Instaloader(
        download_pictures=False,
        download_videos=False,
        download_video_thumbnails=False,
        download_geotags=False,
        download_comments=False,
        save_metadata=False,
        compress_json=False,
        quiet=True,
        max_connection_attempts=2,
        request_timeout=20,
    )
    # Optional session file support (not required)
    session_user = os.getenv("IG_USERNAME")
    session_file = os.getenv("IG_SESSION_FILE")
    if session_user and session_file and os.path.exists(session_file):
        try:
            L.load_session_from_file(session_user, session_file)
        except Exception:
            pass
    return L


def _fetch_posts(username: str, limit: int) -> list[dict[str, Any]]:
    L = _get_loader()
    profile = instaloader.Profile.from_username(L.context, username)
    posts: list[dict[str, Any]] = []
    for post in profile.get_posts():
        if len(posts) >= limit:
            break
        caption = (post.caption or "").strip()
        # shorten caption
        caption_short = caption.replace("\n", " ").strip()
        if len(caption_short) > 140:
            caption_short = caption_short[:137].rstrip() + "..."
        posts.append(
            {
                "shortcode": post.shortcode,
                "url": f"https://www.instagram.com/p/{post.shortcode}/",
                "image_url": post.url,
                "is_video": bool(post.is_video),
                "caption": caption_short,
                "timestamp": post.date_utc.isoformat() + "Z" if post.date_utc else None,
                "typename": post.typename,
            }
        )
    return posts


def _get_cached(username: str, limit: int) -> dict[str, Any] | None:
    key = f"{username.lower()}::{limit}"
    with _lock:
        entry = _cache.get(key)
        if not entry:
            return None
        if time.time() - entry["ts"] > CACHE_TTL:
            return None
        return entry["data"]


def _set_cached(username: str, limit: int, data: dict[str, Any]) -> None:
    key = f"{username.lower()}::{limit}"
    with _lock:
        _cache[key] = {"ts": time.time(), "data": data}


@app.get("/")
def root():
    return {
        "ok": True,
        "service": "instaloader-public-scraper",
        "endpoints": ["/health", "/posts?username=academiadeletras.ita&limit=6"],
    }


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/posts")
def posts(username: str = Query(..., min_length=1), limit: int = Query(6, ge=1, le=12), refresh: bool = False):
    username = username.strip().lstrip("@")
    if not refresh:
        cached = _get_cached(username, limit)
        if cached:
            return {**cached, "cached": True}

    try:
        items = _fetch_posts(username, limit)
    except instaloader.exceptions.ProfileNotExistsException:
        raise HTTPException(status_code=404, detail="Profile not found")
    except instaloader.exceptions.PrivateProfileNotFollowedException:
        raise HTTPException(status_code=403, detail="Profile is private")
    except instaloader.exceptions.TooManyRequestsException:
        cached = _get_cached(username, limit)
        if cached:
            return {**cached, "cached": True, "stale": True, "warning": "rate_limited"}
        raise HTTPException(status_code=429, detail="Instagram rate limited. Try again later.")
    except instaloader.exceptions.ConnectionException as e:
        cached = _get_cached(username, limit)
        if cached:
            return {**cached, "cached": True, "stale": True, "warning": str(e)[:200]}
        raise HTTPException(status_code=502, detail=f"Instagram connection error: {str(e)[:200]}")
    except Exception as e:
        cached = _get_cached(username, limit)
        if cached:
            return {**cached, "cached": True, "stale": True, "warning": str(e)[:200]}
        raise HTTPException(status_code=500, detail=str(e)[:300])

    data = {
        "ok": True,
        "username": username,
        "count": len(items),
        "items": items,
        "fetched_at": int(time.time()),
    }
    _set_cached(username, limit, data)
    return {**data, "cached": False}
