"""CC0 / Public Domain music search and download hub (FreePD + Freesound) with DSP passport analysis.

Fail-closed guarantees:
- Strict HTTPS-only host allowlist: ``freepd.com``, ``www.freepd.com``, ``freesound.org``, ``cdn.freesound.org``.
- Freesound API requires ``FREESOUND_API_KEY`` and filters strictly to ``Creative Commons 0``.
- Downloads are capped at 30 MB, restricted to ``.mp3``/``.wav``/``.ogg``, hashed with SHA-256,
  and immediately analyzed by ``music_library.analyze_track`` for BPM, energy, mood, and ``drop_sec``.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from music_library import MUSIC_DIR, analyze_track, scan_music_library

ROOT = Path(__file__).resolve().parent.parent
ALLOWED_MUSIC_HOSTS = frozenset({"freepd.com", "www.freepd.com", "freesound.org", "cdn.freesound.org"})
ALLOWED_AUDIO_EXTS = frozenset({".mp3", ".wav", ".ogg"})
MAX_TRACK_BYTES = 30 * 1024 * 1024
HTTP_TIMEOUT = 25.0
USER_AGENT = "DUP-Presenter/0.1 (MusicHub; https://github.com/Gruver87/dup-presenter)"

FREEPD_INDEX_URL = "https://freepd.com/music/"
FREESOUND_API_URL = "https://freesound.org/apiv2/search/text/"


class MusicHubError(RuntimeError):
    """Raised when music search or CC0 track download fails closed."""


def _validate_music_url(url: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(str(url or "").strip())
    if parsed.scheme.lower() != "https":
        raise MusicHubError(f"Only HTTPS music URLs are allowed, got: {url!r}")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_MUSIC_HOSTS:
        raise MusicHubError(f"Music host {host!r} is not in allowlist {sorted(ALLOWED_MUSIC_HOSTS)}")
    return parsed


def search_freepd(query: str = "", *, limit: int = 8, fetcher: Any = None) -> list[dict[str, Any]]:
    """Search FreePD public-domain (CC0) MP3 catalog via HTTPS (no API key needed)."""
    q_terms = [t for t in str(query or "").lower().split() if t]
    lim = max(1, min(16, int(limit)))
    try:
        if fetcher is not None:
            html = str(fetcher(FREEPD_INDEX_URL))
        else:
            req = urllib.request.Request(FREEPD_INDEX_URL, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                html = resp.read().decode("utf-8", errors="replace")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise MusicHubError(f"FreePD catalog unreachable: {exc}") from exc

    hrefs = re.findall(r'href=["\']([^"\']+\.mp3)["\']', html, flags=re.IGNORECASE)
    seen: set[str] = set()
    items: list[dict[str, Any]] = []
    for raw_href in hrefs:
        fname = urllib.parse.unquote(Path(urllib.parse.urlparse(raw_href).path).name)
        if not fname or fname in seen:
            continue
        seen.add(fname)
        title = Path(fname).stem.replace("_", " ").replace("-", " ").strip()
        if q_terms and not all(t in title.lower() for t in q_terms):
            continue
        full_url = urllib.parse.urljoin(FREEPD_INDEX_URL, raw_href)
        items.append({
            "source": "freepd",
            "title": title,
            "filename": fname,
            "creator": "FreePD / Kevin MacLeod & contributors",
            "license": "CC0-1.0",
            "asset_url": full_url,
            "page_url": "https://freepd.com/",
        })
        if len(items) >= lim:
            break
    return items


def search_freesound(query: str, *, limit: int = 8, fetcher: Any = None) -> list[dict[str, Any]]:
    """Search Freesound API v2 strictly filtered to CC0 tracks (requires FREESOUND_API_KEY)."""
    q = " ".join(str(query or "").split()).strip()
    if not q:
        raise MusicHubError("Freesound search requires a non-empty query")
    key = os.environ.get("FREESOUND_API_KEY", "").strip()
    if not key and fetcher is None:
        raise MusicHubError("FREESOUND_API_KEY is not set in environment")
    lim = max(1, min(16, int(limit)))
    params = urllib.parse.urlencode({
        "query": q,
        "filter": 'license:"Creative Commons 0" duration:[15 TO 360]',
        "fields": "id,name,username,license,duration,url,previews",
        "page_size": lim,
        "token": key,
    })
    url = f"{FREESOUND_API_URL}?{params}"
    try:
        if fetcher is not None:
            data = fetcher(url)
        else:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
        raise MusicHubError(f"Freesound search failed: {exc}") from exc

    out: list[dict[str, Any]] = []
    for row in (data or {}).get("results") or []:
        previews = row.get("previews") or {}
        mp3_url = previews.get("preview-hq-mp3") or previews.get("preview-lq-mp3") or ""
        if not mp3_url:
            continue
        out.append({
            "source": "freesound",
            "id": str(row.get("id") or ""),
            "title": str(row.get("name") or f"Freesound #{row.get('id', '')}"),
            "filename": f"freesound_{row.get('id', 'track')}.mp3",
            "creator": str(row.get("username") or "Freesound"),
            "license": "CC0-1.0",
            "duration_sec": round(float(row.get("duration") or 0.0), 1),
            "asset_url": mp3_url,
            "page_url": str(row.get("url") or "https://freesound.org/"),
        })
    return out[:lim]


def fetch_music_track(
    url: str,
    *,
    filename: str = "",
    source: str = "freepd",
    license_name: str = "CC0-1.0",
    creator: str = "",
    title: str = "",
    music_dir: Path = MUSIC_DIR,
    fetcher: Any = None,
) -> dict[str, Any]:
    """Download an allowlisted CC0 track into ``assets/music/`` and compute its BPM/drop DSP passport."""
    parsed = _validate_music_url(url)
    url_name = Path(urllib.parse.unquote(parsed.path)).name or "track.mp3"
    raw_name = (filename or url_name).strip()
    ext = Path(raw_name).suffix.lower() or Path(url_name).suffix.lower() or ".mp3"
    if ext not in ALLOWED_AUDIO_EXTS:
        raise MusicHubError(f"Unsupported audio extension {ext!r}; allowed: {sorted(ALLOWED_AUDIO_EXTS)}")
    safe_stem = re.sub(r"[^a-zA-Z0-9_-]+", "_", Path(raw_name).stem).strip("_")[:64] or "cc0_track"

    try:
        if fetcher is not None:
            data = bytes(fetcher(parsed.geturl()))
            if len(data) > MAX_TRACK_BYTES:
                raise MusicHubError(f"Track exceeds {MAX_TRACK_BYTES // (1024 * 1024)} MB cap")
        else:
            req = urllib.request.Request(parsed.geturl(), headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT) as resp:
                chunks: list[bytes] = []
                total = 0
                while True:
                    buf = resp.read(256 * 1024)
                    if not buf:
                        break
                    total += len(buf)
                    if total > MAX_TRACK_BYTES:
                        raise MusicHubError(f"Track exceeds {MAX_TRACK_BYTES // (1024 * 1024)} MB cap")
                    chunks.append(buf)
                data = b"".join(chunks)
    except MusicHubError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise MusicHubError(f"Music download failed: {exc}") from exc

    if len(data) < 256:
        raise MusicHubError("Downloaded audio track is empty or truncated")

    music_dir.mkdir(parents=True, exist_ok=True)
    dst = music_dir / f"{safe_stem}{ext}"
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dst)

    meta_existing = {
        "title": title or safe_stem,
        "artist": creator or source,
        "license": license_name or "CC0-1.0",
        "source": source,
        "source_url": parsed.geturl(),
        "sha256": hashlib.sha256(data).hexdigest(),
    }
    passport = analyze_track(dst, existing=meta_existing, tags=[source, "cc0"])
    passport["license"] = meta_existing["license"]
    passport["artist"] = meta_existing["artist"]
    passport["source"] = source
    # Refresh catalog.json so Music Director sees the new track immediately.
    result = {"ok": True, "file": dst.name, "path": str(dst), "passport": passport, "catalog_refreshed": True}
    try:
        scan_music_library(music_dir=music_dir, write_catalog=True)
    except Exception as exc:  # noqa: BLE001 - the track is saved; report why the catalog is stale
        result["catalog_refreshed"] = False
        result["catalog_error"] = f"{type(exc).__name__}: {exc}"[:300]
    return result
