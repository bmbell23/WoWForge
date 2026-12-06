"""Same-origin caching proxy for Wowhead's model viewer files.

wow.zamimg.com sends no CORS headers, so the browser can't load the viewer's models and
textures from it directly. Successful responses are cached on disk; errors never are.
"""
import hashlib
from pathlib import Path

import httpx
from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from wowforge.config import get_settings

router = APIRouter()

UPSTREAM = "https://wow.zamimg.com/modelviewer/"
TIMEOUT = 60.0
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; WoWForge/0.1; personal character dashboard)"}


def cache_dir() -> Path:
    s = get_settings()
    return Path(s.model_cache_dir)


def _safe(path: str) -> bool:
    return bool(path) and not path.startswith("/") and "\\" not in path and \
        all(part not in ("..", "") for part in path.split("/")) and "\x00" not in path


@router.get("/modelviewer/{path:path}")
def proxy(path: str):
    if not _safe(path):
        raise HTTPException(400, "bad path")
    # Flat, collision-free cache file per path (the content type rides along in a sidecar).
    key = hashlib.sha256(path.encode()).hexdigest()
    body_file, type_file = cache_dir() / key, cache_dir() / f"{key}.type"
    headers = {"Cache-Control": "public, max-age=86400"}
    if body_file.is_file() and type_file.is_file():
        return Response(body_file.read_bytes(), media_type=type_file.read_text() or None, headers=headers)
    try:
        r = httpx.get(UPSTREAM + path, headers=HEADERS, timeout=TIMEOUT, follow_redirects=True)
    except httpx.HTTPError:
        raise HTTPException(502, "model viewer upstream didn't answer")
    ctype = r.headers.get("content-type", "application/octet-stream")
    if r.status_code != 200:
        return Response(r.content, status_code=r.status_code, media_type=ctype)
    cache_dir().mkdir(parents=True, exist_ok=True)
    tmp = body_file.with_suffix(".tmp")
    tmp.write_bytes(r.content)
    tmp.replace(body_file)
    type_file.write_text(ctype)
    return Response(r.content, media_type=ctype, headers=headers)
