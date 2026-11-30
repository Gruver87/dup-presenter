"""Poly Haven CC0 Asset Catalog Client for DUP Presenter (HDRIs & 3D models, fail-closed).

Official public API (100% CC0, no API key required):
  - Catalog: https://api.polyhaven.com/assets?t=hdris|models
  - Files:   https://api.polyhaven.com/files/<asset_id>

Downloads are verified (HTTPS-only, size-capped, SHA-256 recorded) and stored under
``assets/polyhaven/<kind>/<asset_id>/`` with a CC0 manifest so Blender Cycles/EEVEE
and the Three.js 3D Studio can use studio HDRI lighting and 3D props offline.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from secret_guard import install_egress_guard

install_egress_guard()

ROOT = Path(__file__).resolve().parent.parent
POLYHAVEN_DIR = ROOT / "assets" / "polyhaven"
API_BASE = "https://api.polyhaven.com"
CDN_THUMB = "https://cdn.polyhaven.com/asset_img/thumbs/{asset_id}.png?height=240"
USER_AGENT = "DUP-Presenter/0.1 (https://github.com/Gruver87/dup-presenter; CC0 Studio Client)"
HTTP_TIMEOUT_SEC = 25.0
MAX_DOWNLOAD_BYTES = 60 * 1024 * 1024

ALLOWED_KINDS = frozenset({"hdris", "models"})
ALLOWED_RESOLUTIONS = frozenset({"1k", "2k"})
ASSET_ID_RE = re.compile(r"^[a-z0-9_-]{1,80}$")
ALLOWED_DOWNLOAD_HOSTS = ("dl.polyhaven.org", "cdn.polyhaven.com")


class PolyHavenError(RuntimeError):
    """Raised when a Poly Haven catalog query or download fails."""


def _http_json(url: str) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC) as resp:
            raw = resp.read()
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise PolyHavenError(f"Poly Haven request failed ({url}): {exc}") from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError as exc:
        raise PolyHavenError(f"Invalid JSON from Poly Haven ({url}): {exc}") from exc


def _check_download_host(url: str) -> None:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme != "https":
        raise PolyHavenError(f"Refusing non-HTTPS download URL: {url}")
    host = (parsed.hostname or "").lower()
    if not any(host == h or host.endswith(f".{h}") for h in ALLOWED_DOWNLOAD_HOSTS):
        raise PolyHavenError(f"Refusing unexpected download host: {host}")


def search_polyhaven(
    query: str = "",
    *,
    kind: str = "hdris",
    limit: int = 8,
    fetcher: Any = None,
) -> list[dict[str, Any]]:
    """Search Poly Haven CC0 HDRIs or 3D models by keyword (name, id, categories, tags)."""
    if kind not in ALLOWED_KINDS:
        raise PolyHavenError(f"Unsupported kind {kind!r}; expected one of {sorted(ALLOWED_KINDS)}")
    lim = max(1, min(24, int(limit)))
    url = f"{API_BASE}/assets?t={urllib.parse.quote(kind)}"
    data = (fetcher or _http_json)(url)
    if not isinstance(data, dict):
        raise PolyHavenError("Unexpected Poly Haven catalog response shape")

    terms = [t for t in re.split(r"[\s,_-]+", (query or "").strip().lower()) if t]
    matches: list[tuple[int, dict[str, Any]]] = []
    for asset_id, meta in data.items():
        if not isinstance(meta, dict) or not ASSET_ID_RE.match(str(asset_id)):
            continue
        name = str(meta.get("name") or asset_id)
        cats = [str(c) for c in (meta.get("categories") or [])]
        tags = [str(t) for t in (meta.get("tags") or [])]
        haystack = " ".join([str(asset_id), name, *cats, *tags]).lower()
        if terms and not all(term in haystack for term in terms):
            continue
        downloads = int(meta.get("download_count") or 0)
        matches.append((
            downloads,
            {
                "id": str(asset_id),
                "name": name,
                "kind": kind,
                "categories": cats[:4],
                "tags": tags[:6],
                "downloads": downloads,
                "license": "CC0-1.0",
                "thumb_url": CDN_THUMB.format(asset_id=asset_id),
                "source_url": f"https://polyhaven.com/a/{asset_id}",
            },
        ))
    matches.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in matches[:lim]]


def _pick_file_entry(files_payload: dict[str, Any], kind: str, resolution: str) -> tuple[str, str]:
    """Select the primary downloadable (url, filename) from a Poly Haven /files/<id> payload."""
    if kind == "hdris":
        node = (files_payload.get("hdri") or {}).get(resolution) or {}
        for fmt in ("hdr", "exr"):
            entry = node.get(fmt)
            if isinstance(entry, dict) and entry.get("url"):
                url = str(entry["url"])
                fname = Path(urllib.parse.urlsplit(url).path).name or f"env_{resolution}.{fmt}"
                return url, fname
        raise PolyHavenError(f"No {resolution} HDRI file found in Poly Haven payload")

    # kind == "models"
    for key in ("gltf", "glb"):
        node = (files_payload.get(key) or {}).get(resolution) or {}
        entry = node.get(key)
        if isinstance(entry, dict) and entry.get("url"):
            url = str(entry["url"])
            fname = Path(urllib.parse.urlsplit(url).path).name or f"model_{resolution}.{key}"
            return url, fname
    raise PolyHavenError(f"No {resolution} glTF/GLB model file found in Poly Haven payload")


def fetch_polyhaven_asset(
    asset_id: str,
    *,
    kind: str = "hdris",
    resolution: str = "1k",
    dest_root: Path = POLYHAVEN_DIR,
    fetcher: Any = None,
) -> dict[str, Any]:
    """Download one CC0 Poly Haven HDRI or 3D model into ``assets/polyhaven/<kind>/<id>/``."""
    cid = (asset_id or "").strip().lower()
    if not ASSET_ID_RE.match(cid):
        raise PolyHavenError(f"Invalid Poly Haven asset id: {asset_id!r}")
    if kind not in ALLOWED_KINDS:
        raise PolyHavenError(f"Unsupported kind: {kind!r}")
    if resolution not in ALLOWED_RESOLUTIONS:
        raise PolyHavenError(f"Unsupported resolution: {resolution!r}")

    files_url = f"{API_BASE}/files/{cid}"
    payload = (fetcher or _http_json)(files_url)
    if not isinstance(payload, dict):
        raise PolyHavenError("Unexpected Poly Haven files payload")
    dl_url, fname = _pick_file_entry(payload, kind, resolution)
    _check_download_host(dl_url)

    out_dir = dest_root / kind / cid
    out_dir.mkdir(parents=True, exist_ok=True)
    dst = out_dir / fname

    req = urllib.request.Request(dl_url, headers={"User-Agent": USER_AGENT})
    h = hashlib.sha256()
    total = 0
    tmp = dst.with_suffix(dst.suffix + ".part")
    try:
        with urllib.request.urlopen(req, timeout=60.0) as resp, tmp.open("wb") as fh:
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    raise PolyHavenError(f"Download exceeded {MAX_DOWNLOAD_BYTES} byte cap")
                h.update(chunk)
                fh.write(chunk)
        tmp.replace(dst)
    except Exception as exc:
        if tmp.is_file():
            try:
                tmp.unlink()
            except OSError:
                pass
        if isinstance(exc, PolyHavenError):
            raise
        raise PolyHavenError(f"Poly Haven download failed ({dl_url}): {exc}") from exc

    manifest = {
        "id": cid,
        "kind": kind,
        "resolution": resolution,
        "file": str(dst.relative_to(ROOT)).replace("\\", "/") if dst.is_relative_to(ROOT) else str(dst),
        "bytes": total,
        "sha256": h.hexdigest(),
        "license": "CC0-1.0",
        "source_url": f"https://polyhaven.com/a/{cid}",
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return {"ok": True, **manifest}


def list_local_polyhaven(dest_root: Path = POLYHAVEN_DIR) -> list[dict[str, Any]]:
    """Return all locally cached Poly Haven CC0 manifests."""
    items: list[dict[str, Any]] = []
    if not dest_root.is_dir():
        return items
    for mpath in sorted(dest_root.glob("*/*/manifest.json")):
        try:
            items.append(json.loads(mpath.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return items
