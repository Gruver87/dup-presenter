"""1-click Media Hub / Poly Haven insertion into a deck slide + automatic attribution credits.

Fail-closed guarantees:
- Only validated slugs (``^[A-Za-z0-9_-]{1,80}$``) are accepted.
- ``local_path`` must resolve strictly inside ``public/`` and exist on disk.
- ``asset_url`` must be ``https://`` (no ``file://``/``http://``), capped at 50 MB, and restricted
  to known visual/3D/HDRI extensions.
- Modified deck passes ``build_deck.prepare_deck(..., check_assets=False)`` before atomic write.
- Attribution is appended (deduplicated) to both ``out/<slug>_visual_credits.txt`` and
  ``deck["credits_lines"]`` so closing credits always reflect external media.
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

ROOT = Path(__file__).resolve().parent.parent
DECKS_DIR = ROOT / "decks"
PUBLIC_DIR = ROOT / "public"
OUT_DIR = ROOT / "out"

SLUG_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")
MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024

ALLOWED_EXTS = {
    "image": {".jpg", ".jpeg", ".png", ".webp"},
    "video": {".mp4", ".webm", ".mov"},
    "model": {".glb", ".gltf"},
    "hdri": {".hdr", ".exr"},
}
ALL_ALLOWED_EXTS = set().union(*ALLOWED_EXTS.values())

CONTENT_TYPE_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "model/gltf-binary": ".glb",
    "image/vnd.radiance": ".hdr",
    "image/x-exr": ".exr",
}


class MediaInsertError(RuntimeError):
    """Raised when media download or slide attachment fails closed."""


def _validate_slug(slug: str) -> str:
    clean = (slug or "").strip()
    if not SLUG_RE.match(clean):
        raise MediaInsertError(f"Invalid deck slug: {slug!r}")
    return clean


def _classify_ext(ext: str) -> str:
    low = ext.lower()
    for kind, exts in ALLOWED_EXTS.items():
        if low in exts:
            return kind
    raise MediaInsertError(f"Unsupported asset extension {ext!r}")


def format_credit_line(
    *,
    title: str = "",
    creator: str = "",
    license_name: str = "",
    source: str = "",
    page_url: str = "",
) -> str:
    """Build a concise, human-readable attribution line for closing credits."""
    parts: list[str] = []
    clean_title = " ".join(str(title or "").split())[:72]
    clean_creator = " ".join(str(creator or "").split())[:48]
    clean_lic = " ".join(str(license_name or "").split())[:32]
    clean_src = " ".join(str(source or "").split())[:32]
    if clean_title:
        parts.append(clean_title)
    if clean_creator:
        parts.append(f"by {clean_creator}")
    meta = ", ".join(p for p in (clean_lic, clean_src) if p)
    if meta:
        parts.append(f"({meta})")
    if not parts and page_url:
        parts.append(str(page_url).strip()[:80])
    return " ".join(parts).strip()


def append_visual_credit(slug: str, line: str, *, out_dir: Path = OUT_DIR) -> Path | None:
    """Append a deduplicated credit line to ``out/<slug>_visual_credits.txt``."""
    clean_line = " ".join(str(line or "").split()).strip()
    if not clean_line:
        return None
    out_dir.mkdir(parents=True, exist_ok=True)
    credits_file = out_dir / f"{slug}_visual_credits.txt"
    existing: list[str] = []
    if credits_file.is_file():
        existing = credits_file.read_text(encoding="utf-8", errors="replace").splitlines()
    if any(x.strip() == clean_line for x in existing):
        return credits_file
    if not existing:
        existing = [f"Visual credits for {slug}:"]
    existing.append(clean_line)
    tmp = credits_file.with_suffix(".txt.tmp")
    tmp.write_text("\n".join(existing) + "\n", encoding="utf-8")
    tmp.replace(credits_file)
    return credits_file


def _resolve_local_public_asset(
    local_path: str,
    slug: str,
    *,
    public_dir: Path,
    assets_dir: Path | None = None,
) -> tuple[str, str]:
    """Validate that ``local_path`` sits inside ``public/`` or ``assets/polyhaven/`` and exists.

    Files under ``assets/polyhaven/`` are copied into ``public/assets/<slug>/`` so Remotion can serve them.
    """
    import shutil

    raw = str(local_path or "").strip().replace("\\", "/")
    if not raw or ".." in Path(raw).parts or raw.startswith("/"):
        raise MediaInsertError(f"Unsafe local_path: {local_path!r}")
    pub_root = public_dir.resolve()
    poly_root = ((assets_dir or (ROOT / "assets")) / "polyhaven").resolve()

    if raw.startswith("assets/polyhaven/"):
        full = (ROOT / raw).resolve()
        try:
            full.relative_to(poly_root)
        except ValueError as exc:
            raise MediaInsertError(f"local_path escapes assets/polyhaven/: {local_path!r}") from exc
        if not full.is_file():
            raise MediaInsertError(f"Poly Haven asset not found: {raw}")
        kind = _classify_ext(full.suffix)
        dst_dir = public_dir / "assets" / slug
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst = dst_dir / f"ph_{full.name}"
        shutil.copy2(full, dst)
        return dst.resolve().relative_to(pub_root).as_posix(), kind

    rel_in_pub = raw[len("public/"):] if raw.startswith("public/") else raw
    full = (public_dir / rel_in_pub).resolve()
    try:
        rel = full.relative_to(pub_root)
    except ValueError as exc:
        raise MediaInsertError(f"local_path escapes public/: {local_path!r}") from exc
    if not full.is_file():
        raise MediaInsertError(f"Local asset not found under public/: {rel_in_pub}")
    kind = _classify_ext(full.suffix)
    return rel.as_posix(), kind


def download_hub_asset(
    url: str,
    slug: str,
    *,
    kind_hint: str = "image",
    public_dir: Path = PUBLIC_DIR,
    timeout: float = 45.0,
) -> tuple[str, str]:
    """Download an HTTPS media URL into ``public/assets/<slug>/`` (capped at 50 MB)."""
    parsed = urllib.parse.urlparse(str(url or "").strip())
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise MediaInsertError(f"Only HTTPS asset URLs are allowed, got: {url!r}")
    url_ext = Path(urllib.parse.unquote(parsed.path)).suffix.lower()
    req = urllib.request.Request(
        parsed.geturl(),
        headers={"User-Agent": "DUP-Presenter/0.1 (MediaHub; https://github.com/Gruver87/dup-presenter)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ctype = (resp.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            ext = url_ext if url_ext in ALL_ALLOWED_EXTS else CONTENT_TYPE_EXT.get(ctype, "")
            if not ext:
                ext = ".mp4" if kind_hint == "video" else ".jpg"
            kind = _classify_ext(ext)
            chunks: list[bytes] = []
            total = 0
            while True:
                buf = resp.read(256 * 1024)
                if not buf:
                    break
                total += len(buf)
                if total > MAX_DOWNLOAD_BYTES:
                    raise MediaInsertError(f"Asset exceeds {MAX_DOWNLOAD_BYTES // (1024 * 1024)} MB cap")
                chunks.append(buf)
            data = b"".join(chunks)
    except MediaInsertError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise MediaInsertError(f"Download failed for {parsed.netloc}: {exc}") from exc

    if len(data) < 64:
        raise MediaInsertError("Downloaded file is unexpectedly empty or truncated")
    digest = hashlib.sha256(data).hexdigest()[:12]
    dst_dir = public_dir / "assets" / slug
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / f"hub_{digest}{ext}"
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(dst)
    rel = dst.resolve().relative_to(public_dir.resolve()).as_posix()
    return rel, kind


def _attach_to_slide(slide: dict[str, Any], rel_path: str, asset_kind: str, title: str) -> str:
    """Attach ``rel_path`` to the slide's canonical field and return the field name."""
    stype = str(slide.get("type") or "")
    if asset_kind == "hdri":
        if stype == "cinema_stage":
            cs = slide.get("cinema_stage") if isinstance(slide.get("cinema_stage"), dict) else {}
            cs["hdri_path"] = rel_path
            slide["cinema_stage"] = cs
            return "cinema_stage.hdri_path"
        slide["hdri_path"] = rel_path
        return "hdri_path"
    if asset_kind == "model":
        m3 = slide.get("model3d") if isinstance(slide.get("model3d"), dict) else {}
        m3["model"] = rel_path
        slide["model3d"] = m3
        return "model3d.model"
    if asset_kind == "video":
        if stype == "radar_heart_3d":
            h3 = slide.get("heart3d") if isinstance(slide.get("heart3d"), dict) else {}
            h3["bg_video"] = rel_path
            slide["heart3d"] = h3
            return "heart3d.bg_video"
        cinema = slide.get("cinema") if isinstance(slide.get("cinema"), dict) else {}
        cinema["src"] = rel_path
        slide["cinema"] = cinema
        return "cinema.src"
    # image
    if stype == "screen_split":
        screens = list(slide.get("screens") or [])
        screens.append({"src": rel_path, "caption": (title or "Media")[:64]})
        slide["screens"] = screens
        return "screens[]"
    if stype == "cinema_clip":
        cinema = slide.get("cinema") if isinstance(slide.get("cinema"), dict) else {}
        cinema["src"] = rel_path
        slide["cinema"] = cinema
        return "cinema.src"
    broll = slide.get("broll") if isinstance(slide.get("broll"), dict) else {}
    broll["image"] = rel_path
    slide["broll"] = broll
    return "broll.image"


def insert_media_into_slide(
    *,
    slug: str,
    slide_id: str = "",
    slide_index: int | None = None,
    asset_url: str = "",
    local_path: str = "",
    kind_hint: str = "image",
    title: str = "",
    creator: str = "",
    license_name: str = "",
    source: str = "",
    page_url: str = "",
    decks_dir: Path = DECKS_DIR,
    public_dir: Path = PUBLIC_DIR,
    out_dir: Path = OUT_DIR,
) -> dict[str, Any]:
    """Attach a local or HTTPS media asset to a slide and record its credit line atomically."""
    from build_deck import DeckValidationError, prepare_deck

    clean_slug = _validate_slug(slug)
    deck_path = decks_dir / f"{clean_slug}.json"
    if not deck_path.is_file():
        raise MediaInsertError(f"Deck not found: {clean_slug}")
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise MediaInsertError(f"Failed to read deck {clean_slug}: {exc}") from exc

    slides = deck.get("slides") or []
    if not isinstance(slides, list) or not slides:
        raise MediaInsertError(f"Deck {clean_slug} has no slides")

    target: dict[str, Any] | None = None
    if slide_id:
        target = next((s for s in slides if isinstance(s, dict) and str(s.get("id") or "") == slide_id), None)
    elif slide_index is not None:
        idx = int(slide_index) - 1
        if 0 <= idx < len(slides) and isinstance(slides[idx], dict):
            target = slides[idx]
    if target is None:
        raise MediaInsertError(f"Target slide not found (slide_id={slide_id!r}, slide_index={slide_index!r})")

    if local_path:
        rel_path, asset_kind = _resolve_local_public_asset(local_path, clean_slug, public_dir=public_dir)
    elif asset_url:
        rel_path, asset_kind = download_hub_asset(
            asset_url, clean_slug, kind_hint=kind_hint, public_dir=public_dir,
        )
    else:
        raise MediaInsertError("Either local_path or asset_url is required")

    attached_field = _attach_to_slide(target, rel_path, asset_kind, title)
    credit_line = format_credit_line(
        title=title, creator=creator, license_name=license_name, source=source, page_url=page_url,
    )
    if credit_line:
        existing_credits = [str(c).strip() for c in (deck.get("credits_lines") or []) if str(c).strip()]
        if credit_line not in existing_credits:
            existing_credits.append(credit_line)
        deck["credits_lines"] = existing_credits

    try:
        prepare_deck(deck, check_assets=False)
    except DeckValidationError as exc:
        raise MediaInsertError(f"Deck validation refused slide update: {exc}") from exc

    tmp = deck_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(deck_path)
    credits_file = append_visual_credit(clean_slug, credit_line, out_dir=out_dir) if credit_line else None

    return {
        "ok": True,
        "slug": clean_slug,
        "slide_id": str(target.get("id") or ""),
        "attached_field": attached_field,
        "public_path": rel_path,
        "asset_kind": asset_kind,
        "credit_line": credit_line,
        "credits_file": str(credits_file) if credits_file else None,
    }
