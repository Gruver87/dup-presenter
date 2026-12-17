"""Image Studio helpers: upload, gallery, allowlisted URL import (fail-closed)."""

from __future__ import annotations

import hashlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
UPLOADS = ROOT / "public" / "uploads"
MAX_ART_BYTES = 25 * 1024 * 1024
ALLOWED_IMPORT_HOSTS = frozenset(
    {
        "images.pexels.com",
        "www.pexels.com",
        "cdn.pixabay.com",
        "pixabay.com",
        "image.pollinations.ai",
        "i.imgur.com",
        "upload.wikimedia.org",
    }
)
_SAFE_NAME = re.compile(r"[^a-zA-Z0-9._-]+")


class ArtStudioError(RuntimeError):
    """Fail-closed Image Studio error."""


def _safe_stem(raw: str, fallback: str = "shot") -> str:
    s = _SAFE_NAME.sub("-", (raw or "").strip())[:48].strip("-._")
    return s or fallback


def save_art_upload(raw: bytes, *, filename: str = "", slug: str = "shot") -> dict[str, Any]:
    if not raw or len(raw) < 64:
        raise ArtStudioError("empty image upload")
    if len(raw) > MAX_ART_BYTES:
        raise ArtStudioError(f"image exceeds {MAX_ART_BYTES // (1024 * 1024)} MB limit")
    # Basic magic sniff
    head = raw[:16]
    ext = ".png"
    if head.startswith(b"\xff\xd8\xff"):
        ext = ".jpg"
    elif head.startswith(b"RIFF") and b"WEBP" in raw[:32]:
        ext = ".webp"
    elif head.startswith(b"\x89PNG"):
        ext = ".png"
    else:
        # allow gif
        if head.startswith(b"GIF8"):
            ext = ".gif"
        else:
            name = (filename or "").lower()
            if name.endswith((".jpg", ".jpeg")):
                ext = ".jpg"
            elif name.endswith(".webp"):
                ext = ".webp"
            elif name.endswith(".gif"):
                ext = ".gif"
            elif not name.endswith(".png"):
                raise ArtStudioError("unsupported image type (use png/jpg/webp)")

    UPLOADS.mkdir(parents=True, exist_ok=True)
    stem = _safe_stem(Path(filename).stem if filename else slug, "shot")
    ts = time.strftime("%Y%m%dT%H%M%S")
    digest = hashlib.sha256(raw).hexdigest()[:10]
    out = UPLOADS / f"art_src_{stem}_{ts}_{digest}{ext}"
    out.write_bytes(raw)
    rel = out.relative_to(ROOT).as_posix()
    return {
        "ok": True,
        "file": rel,
        "url": "/" + rel,
        "bytes": len(raw),
        "sha256_10": digest,
        "honesty": "Upload stored locally — not PASS.",
    }


def list_art_gallery(*, limit: int = 40) -> dict[str, Any]:
    UPLOADS.mkdir(parents=True, exist_ok=True)
    files = []
    for p in sorted(UPLOADS.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if not p.is_file():
            continue
        if p.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
            continue
        if not (p.name.startswith("art_") or p.name.startswith("comfy_") or p.name.startswith("brand_")):
            # still include generic recent images under uploads for studio
            if not p.name.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
                continue
        files.append(
            {
                "name": p.name,
                "file": p.relative_to(ROOT).as_posix(),
                "url": "/" + p.relative_to(ROOT).as_posix(),
                "bytes": p.stat().st_size,
                "mtime": int(p.stat().st_mtime),
            }
        )
        if len(files) >= max(1, min(int(limit), 100)):
            break
    return {"ok": True, "count": len(files), "items": files, "ready": False}


def import_image_url(url: str, *, slug: str = "web", offline_only: bool = False) -> dict[str, Any]:
    if offline_only:
        raise ArtStudioError("offline_only refuses URL import — turn Internet ON in sidebar")
    raw_url = (url or "").strip()
    if not raw_url.startswith("https://"):
        raise ArtStudioError("URL must be https (http/file/data refused)")
    parsed = urllib.parse.urlsplit(raw_url)
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_IMPORT_HOSTS:
        raise ArtStudioError(
            f"host {host!r} not in allowlist {sorted(ALLOWED_IMPORT_HOSTS)}; "
            "use Pexels/Pixabay/Pollinations CDN links"
        )
    req = urllib.request.Request(
        raw_url,
        headers={"User-Agent": "dup-presenter-art-studio/1.0", "Accept": "image/*,*/*"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read(MAX_ART_BYTES + 1)
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ArtStudioError(f"download failed: {exc}") from exc
    if len(data) > MAX_ART_BYTES:
        raise ArtStudioError("downloaded image too large")
    if ctype and not ctype.startswith("image/") and "octet-stream" not in ctype:
        # still try magic sniff in save_art_upload
        pass
    name = Path(parsed.path).name or f"{slug}.jpg"
    return save_art_upload(data, filename=name, slug=slug)
