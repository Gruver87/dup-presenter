"""Coverr free stock video + music adapter (REST), fail-closed.

Auth: ``COVERR_API_KEY`` via env / Credential Manager / ``secrets/media_keys.env``.
Header: ``x-api-key`` (Coverr recommended). Hosts must be on secret_guard allow-list.

Honesty:
- Demo tier requires attribution (we always emit credit strings).
- ``is_ai_generated`` / ``is_premium`` filtered: free non-AI stock only by default.
- Privacy Lock / ``offline_only`` callers must refuse before calling search.
- No silent fallback to Pexels/Pixabay.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from credstore import available as credstore_available, get_secret

ROOT = Path(__file__).resolve().parent.parent
SECRETS_ENV = ROOT / "secrets" / "media_keys.env"
CACHE_DIR = ROOT / "work" / "stock" / "coverr"
PUBLIC_STOCK_DIR = ROOT / "public" / "stock"
COVERR_BASE = "https://api.coverr.co"
MAX_DOWNLOAD_BYTES = 80 * 1024 * 1024


class CoverrAdapterError(RuntimeError):
    """Coverr call failed; caller must stop (no silent stock substitute)."""


def load_coverr_key() -> str:
    """Resolve COVERR_API_KEY: process env > CredStore > secrets/media_keys.env."""
    env = os.environ.get("COVERR_API_KEY", "").strip()
    if env:
        return env
    if credstore_available():
        stored = get_secret("COVERR_API_KEY")
        if stored:
            return stored.strip()
    if SECRETS_ENV.is_file():
        for raw in SECRETS_ENV.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "COVERR_API_KEY":
                val = v.strip().strip('"').strip("'")
                if val:
                    return val
    raise CoverrAdapterError(
        "COVERR_API_KEY is missing. Add a free key from coverr.co/developers "
        "(Profile → API) to secrets/media_keys.env or env."
    )


def _headers() -> dict[str, str]:
    return {"x-api-key": load_coverr_key(), "Accept": "application/json"}


def search_videos(
    query: str,
    *,
    aspect: str = "16:9",
    limit: int = 8,
    exclude_ai: bool = True,
) -> list[dict[str, Any]]:
    """Search Coverr free stock videos. Returns Media Hub-shaped dicts."""
    import httpx

    q = " ".join(str(query or "").split())
    if len(q) < 2 or len(q) > 80:
        raise CoverrAdapterError(f"Coverr query must be 2..80 chars, got {query!r}")
    lim = max(1, min(20, int(limit)))
    portrait = aspect.strip() in {"9:16", "portrait", "vertical"}
    filters = ["is_premium:false"]
    if exclude_ai:
        filters.append("-is_ai_generated:true")
    if portrait:
        filters.append("is_vertical:true")
    else:
        filters.append("is_vertical:false")
    params = {
        "query": q,
        "page_size": lim,
        "page": 0,
        "urls": "true",
        "filter": ",".join(filters),
        "sort": "popular",
    }
    try:
        with httpx.Client(timeout=30.0) as client:
            r = client.get(f"{COVERR_BASE}/videos", params=params, headers=_headers())
            r.raise_for_status()
            data = r.json() or {}
    except httpx.HTTPStatusError as exc:
        raise CoverrAdapterError(f"Coverr videos HTTP {exc.response.status_code} for {q!r}") from exc
    except httpx.HTTPError as exc:
        raise CoverrAdapterError(f"Coverr videos failed for {q!r}: {type(exc).__name__}") from exc

    out: list[dict[str, Any]] = []
    for hit in data.get("hits") or []:
        urls = hit.get("urls") or {}
        link = str(urls.get("mp4_download") or urls.get("mp4") or "").strip()
        if not link.startswith("https://"):
            continue
        vid = str(hit.get("id") or "")
        title = str(hit.get("title") or f"Coverr {vid}")
        page = f"https://coverr.co/videos/{vid}" if vid else "https://coverr.co"
        author = "Coverr"
        # Prefer creator name when present in tags/description metadata.
        tags = hit.get("tags") or []
        out.append(
            {
                "source": "coverr",
                "provider": "coverr",
                "source_id": vid,
                "id": vid,
                "kind": "video",
                "title": title,
                "creator": author,
                "author": author,
                "license": "Coverr Stock License (attribution required on Demo tier)",
                "source_url": page,
                "page": page,
                "asset_url": link,
                "link": link,
                "thumb_url": str(hit.get("thumbnail") or hit.get("poster") or ""),
                "width": int(hit.get("max_width") or 0),
                "height": int(hit.get("max_height") or 0),
                "duration_sec": float(hit.get("duration") or 0.0),
                "is_ai_generated": bool(hit.get("is_ai_generated")),
                "is_premium": bool(hit.get("is_premium")),
                "tags": list(tags) if isinstance(tags, list) else [],
                "credit": f"Video: {title} · Coverr ({page})",
            }
        )
    return out[:lim]


def search_audios(
    query: str,
    *,
    limit: int = 6,
    exclude_ai: bool = True,
) -> list[dict[str, Any]]:
    """Search Coverr royalty-free music tracks."""
    import httpx

    q = " ".join(str(query or "").split())
    if len(q) < 2 or len(q) > 80:
        raise CoverrAdapterError(f"Coverr audio query must be 2..80 chars, got {query!r}")
    lim = max(1, min(20, int(limit)))
    filters = ["is_premium:false"]
    if exclude_ai:
        filters.append("-is_ai_generated:true")
    params = {
        "query": q,
        "page_size": lim,
        "page": 0,
        "urls": "true",
        "filter": ",".join(filters),
        "sort": "popular",
    }
    try:
        with httpx.Client(timeout=30.0) as client:
            r = client.get(f"{COVERR_BASE}/audios", params=params, headers=_headers())
            r.raise_for_status()
            data = r.json() or {}
    except httpx.HTTPStatusError as exc:
        raise CoverrAdapterError(f"Coverr audios HTTP {exc.response.status_code} for {q!r}") from exc
    except httpx.HTTPError as exc:
        raise CoverrAdapterError(f"Coverr audios failed for {q!r}: {type(exc).__name__}") from exc

    out: list[dict[str, Any]] = []
    for hit in data.get("hits") or []:
        urls = hit.get("urls") or {}
        link = str(
            urls.get("mp3_download")
            or urls.get("mp3")
            or urls.get("download")
            or urls.get("stream")
            or ""
        ).strip()
        if not link.startswith("https://"):
            # Some responses nest under `audio` / preview keys.
            for k, v in urls.items():
                if isinstance(v, str) and v.startswith("https://") and ("mp3" in k or "audio" in k):
                    link = v
                    break
        if not link.startswith("https://"):
            continue
        aid = str(hit.get("id") or "")
        title = str(hit.get("title") or hit.get("name") or f"Coverr Audio {aid}")
        page = f"https://coverr.co/music/{aid}" if aid else "https://coverr.co"
        creator = str(hit.get("artist") or hit.get("creator") or "Coverr")
        out.append(
            {
                "source": "coverr",
                "provider": "coverr",
                "source_id": aid,
                "id": aid,
                "kind": "audio",
                "title": title,
                "creator": creator,
                "author": creator,
                "license": "Coverr Stock License (attribution required on Demo tier)",
                "source_url": page,
                "page": page,
                "asset_url": link,
                "link": link,
                "duration_sec": float(hit.get("duration") or 0.0),
                "credit": f"Music: {title} by {creator} · Coverr ({page})",
            }
        )
    return out[:lim]


def download_video(clip: dict[str, Any]) -> Path:
    """Download Coverr mp4 into work/stock/coverr/ (cached)."""
    import httpx

    vid = str(clip.get("id") or clip.get("source_id") or "")
    link = str(clip.get("link") or clip.get("asset_url") or "")
    if not vid or not link.startswith("https://"):
        raise CoverrAdapterError("Coverr download requires id + https link")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tag = hashlib.sha1(link.encode()).hexdigest()[:12]
    path = CACHE_DIR / f"{vid}_{tag}.mp4"
    if path.is_file() and path.stat().st_size > 100_000:
        return path
    tmp = path.with_suffix(".part")
    written = 0
    try:
        with httpx.Client(timeout=120.0, follow_redirects=True) as client:
            with client.stream("GET", link, headers=_headers()) as r:
                r.raise_for_status()
                with tmp.open("wb") as f:
                    for chunk in r.iter_bytes(1024 * 256):
                        written += len(chunk)
                        if written > MAX_DOWNLOAD_BYTES:
                            raise CoverrAdapterError(
                                f"Coverr clip {vid} exceeds {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB"
                            )
                        f.write(chunk)
    except httpx.HTTPError as exc:
        tmp.unlink(missing_ok=True)
        raise CoverrAdapterError(f"Coverr download failed for {vid}: {type(exc).__name__}") from exc
    if written < 50_000:
        tmp.unlink(missing_ok=True)
        raise CoverrAdapterError(f"Coverr download too small ({written} bytes) for {vid}")
    tmp.replace(path)
    return path


def fetch_background(query: str, aspect: str, slug: str, slide_id: str) -> dict[str, Any]:
    """Search + download Coverr B-roll into ``public/stock/<slug>/<slide_id>.mp4``."""
    import shutil

    hits = search_videos(query, aspect=aspect, limit=5)
    if not hits:
        raise CoverrAdapterError(f"No Coverr free HD clip for {query!r}")
    clip = hits[0]
    cached = download_video(clip)
    dest_dir = PUBLIC_STOCK_DIR / slug
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{slide_id}.mp4"
    shutil.copyfile(cached, dest)
    return {
        "video_file": f"stock/{slug}/{slide_id}.mp4",
        "credit": clip.get("credit") or f"Video · Coverr ({clip.get('page')})",
        "credit_url": clip.get("page") or "https://coverr.co",
        "provider": "coverr",
        "query": query,
        "attribution_required": True,
    }


def adapter_status() -> dict[str, Any]:
    """Honest keyed/offline status for media_catalog (never prints the key)."""
    keyed = False
    try:
        keyed = bool(load_coverr_key())
    except CoverrAdapterError:
        keyed = False
    return {
        "provider": "coverr",
        "kinds": ["video", "audio"],
        "keyed": keyed,
        "base_url": COVERR_BASE,
        "attribution": "required_on_demo_tier",
        "privacy_lock": "refuse when offline_only / internet lock",
        "hosts": ["api.coverr.co", "storage.coverr.co", "coverr.co"],
        "productized": True,
        "notes": "Free stock only (is_premium:false); AI-generated excluded by default",
    }
