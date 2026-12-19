"""Binary upload routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); this module owns no mutable global state.
"""

from __future__ import annotations



import json
import sys
from pathlib import Path
from typing import Any
from typing import Callable
from urllib.parse import parse_qs



_SCRIPTS_DIR = Path(__file__).resolve().parent

if str(_SCRIPTS_DIR) not in sys.path:

    sys.path.insert(0, str(_SCRIPTS_DIR))



from console_context import ConsoleCtx  # noqa: E402

from actor_catalog import (  # noqa: E402
    ActorCatalogError,
    list_catalog_with_status as actors_catalog_list,
    import_glb_to_catalog as actors_import_glb,
    promote_studio_model as actors_promote_model,
)
from asset_store import (  # noqa: E402
    AssetStoreError,
    MAX_UPLOAD_BYTES,
    bind_asset_to_slide,
    save_uploaded_bytes,
)
from console_system import _valid_slug  # noqa: E402
from sequence_studio import (  # noqa: E402
    MAX_FRAME_BYTES as SEQ_MAX_FRAME_BYTES,
    SequenceError,
    add_frame as seq_add_frame,
)
from studio_3d import (  # noqa: E402
    MAX_FBX_BYTES,
    MAX_GLB_BYTES,
    Studio3DError,
    convert_fbx_to_glb as studio_3d_fbx_to_glb,
    save_glb_bytes as studio_3d_save_glb,
)
import timeline_studio as tl  # noqa: E402

def _post_import_office_binary(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/import-office (non-JSON upload)."""
    qs = parse_qs(parsed.query)
    filename = (qs.get("filename") or ["deck.pptx"])[0].strip() or "deck.pptx"
    slug_q = (qs.get("slug") or [""])[0].strip()
    lang_q = (qs.get("lang") or ["en"])[0].strip().lower() or "en"
    overwrite = (qs.get("overwrite") or ["0"])[0].strip().lower() in {"1", "true", "yes"}
    ext = Path(filename).suffix.lower()
    if ext not in {".pptx", ".pdf"}:
        h._json(400, {"ok": False, "error": f"unsupported office format {ext!r}; use .pptx or .pdf"})
        return
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        h._json(400, {"ok": False, "error": "empty office upload"})
        return
    if length > MAX_UPLOAD_BYTES:
        h._json(413, {"ok": False, "error": f"file exceeds {MAX_UPLOAD_BYTES // (1024 * 1024)} MB"})
        return
    raw = h.rfile.read(length)
    up_dir = ctx.work_dir / "_office_import"
    up_dir.mkdir(parents=True, exist_ok=True)
    up_path = up_dir / Path(filename).name
    up_path.write_bytes(raw)
    try:
        from office_deck import OfficeDeckError, import_office_file

        res = import_office_file(
            up_path,
            slug=slug_q or None,
            lang=lang_q if lang_q in {"en", "ru"} else "en",
            write=True,
            overwrite=overwrite,
        )
    except OfficeDeckError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, {k: v for k, v in res.items() if k != "deck"})
    return


def _post_voice_to_deck_upload(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/voice-to-deck/upload."""
    qs = parse_qs(parsed.query)
    raw_slug = (qs.get("slug") or [""])[0].strip().lower()
    title = (qs.get("title") or ["Live Voice Deck"])[0].strip() or "Live Voice Deck"
    lang_q = (qs.get("lang") or [""])[0].strip().lower() or None
    model_size = (qs.get("model") or ["small"])[0].strip() or "small"
    trim_flag = (qs.get("trim") or ["1"])[0].strip().lower() not in {"0", "false", "no"}
    filename = (qs.get("filename") or ["voice.wav"])[0].strip()
    try:
        slug = _valid_slug(raw_slug)
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    ext = Path(filename).suffix.lower()
    if ext not in {".wav", ".mp3", ".m4a", ".flac", ".ogg"}:
        h._json(400, {"ok": False, "error": f"Неподдерживаемый формат аудио {ext!r}; нужны WAV/MP3/M4A/FLAC/OGG"})
        return
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        h._json(400, {"ok": False, "error": "Пустой аудиофайл"})
        return
    if length > MAX_UPLOAD_BYTES:
        h._json(413, {"ok": False, "error": f"Файл превышает лимит {MAX_UPLOAD_BYTES // (1024 * 1024)} МБ"})
        return
    raw = h.rfile.read(length)
    up_dir = ctx.work_dir / slug
    up_dir.mkdir(parents=True, exist_ok=True)
    up_path = up_dir / f"live_upload{ext}"
    up_path.write_bytes(raw)
    try:
        from voice_to_deck import VoiceToDeckError, build_live_voice_deck
        res = build_live_voice_deck(
            up_path,
            slug=slug,
            title=title,
            lang=lang_q if lang_q in {"ru", "en"} else None,
            model_size=model_size,
            trim=trim_flag,
        )
    except VoiceToDeckError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_assets_upload_binary(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/assets/upload (non-JSON upload)."""
    qs = parse_qs(parsed.query)
    raw_slug = (qs.get("slug") or [""])[0]
    slide_id = (qs.get("slide_id") or [""])[0].strip()
    filename = (qs.get("filename") or [""])[0].strip()
    try:
        slug = _valid_slug(raw_slug)
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        h._json(400, {"ok": False, "error": "Пустой запрос загрузки"})
        return
    if length > MAX_UPLOAD_BYTES:
        h._json(413, {"ok": False, "error": f"Файл превышает лимит {MAX_UPLOAD_BYTES // (1024 * 1024)} МБ"})
        return
    raw = h.rfile.read(length)
    try:
        asset = save_uploaded_bytes(slug, raw, filename=filename)
        if slide_id:
            deck_path = ctx.decks_dir / f"{slug}.json"
            if not deck_path.is_file():
                h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
                return
            deck = json.loads(deck_path.read_text(encoding="utf-8"))
            updated = bind_asset_to_slide(deck, slide_id, asset)
            deck_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except AssetStoreError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "asset": asset, "bound_slide": slide_id or None})
    return


def _post_tl_upload(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/tl/upload."""
    qs = parse_qs(parsed.query)
    slug = (qs.get("slug") or [""])[0].strip()
    filename = (qs.get("filename") or ["file"])[0].strip()
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    try:
        entry = tl.import_media_stream(slug, filename, h.rfile, length)
        proj = tl.load_project(slug)
    except tl.TimelineError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "media": entry, "project": proj})
    return


def _post_sequence_add_frame(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/sequence/add-frame."""
    qs = parse_qs(parsed.query)
    slug = (qs.get("slug") or [""])[0].strip()
    filename = (qs.get("filename") or ["frame.png"])[0].strip()
    title = (qs.get("title") or [""])[0].strip()
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        h._json(400, {"ok": False, "error": "Пустой файл картинки"})
        return
    if length > SEQ_MAX_FRAME_BYTES:
        h._json(413, {"ok": False, "error": f"Картинка превышает лимит {SEQ_MAX_FRAME_BYTES // (1024 * 1024)} МБ"})
        return
    raw = h.rfile.read(length)
    try:
        manifest = seq_add_frame(slug, filename, raw, title=title)
    except SequenceError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "sequence": manifest})
    return


def _post_3d_upload_glb(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/3d/upload-glb."""
    qs = parse_qs(parsed.query)
    filename = (qs.get("filename") or ["model.glb"])[0].strip()
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        h._json(400, {"ok": False, "error": "Пустой файл .glb"})
        return
    if length > MAX_GLB_BYTES:
        h._json(413, {"ok": False, "error": f".glb превышает лимит {MAX_GLB_BYTES // (1024 * 1024)} МБ"})
        return
    raw = h.rfile.read(length)
    try:
        model = studio_3d_save_glb(raw, name=Path(filename).stem or "model", source="local-upload")
    except Studio3DError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "model": model})
    return


def _post_3d_import_fbx(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/3d/import-fbx."""
    qs = parse_qs(parsed.query)
    filename = (qs.get("filename") or ["model.fbx"])[0].strip()
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        h._json(400, {"ok": False, "error": "Пустой файл .fbx"})
        return
    if length > MAX_FBX_BYTES:
        h._json(413, {"ok": False, "error": f".fbx превышает лимит {MAX_FBX_BYTES // (1024 * 1024)} МБ"})
        return
    raw = h.rfile.read(length)
    stem = Path(filename).stem or "model"
    try:
        model = studio_3d_fbx_to_glb(raw, name=stem)
        entry = actors_promote_model(model["file"], kind="actor", item_id=stem, label=stem)
    except (Studio3DError, ActorCatalogError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "model": model, "entry": entry, "catalog": actors_catalog_list(ensure_starters=False)})
    return


def _post_art_upload(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/art/upload."""
    qs = parse_qs(parsed.query)
    filename = (qs.get("filename") or ["shot.png"])[0].strip() or "shot.png"
    slug = (qs.get("slug") or ["shot"])[0].strip() or "shot"
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        h._json(400, {"ok": False, "error": "empty image upload"})
        return
    try:
        from art_studio import MAX_ART_BYTES, ArtStudioError, save_art_upload
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"art_studio import failed: {exc}"})
        return
    if length > MAX_ART_BYTES:
        h._json(413, {"ok": False, "error": f"image exceeds {MAX_ART_BYTES // (1024 * 1024)} MB"})
        return
    raw = h.rfile.read(length)
    try:
        res = save_art_upload(raw, filename=filename, slug=slug)
    except ArtStudioError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_actors_import_glb(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/actors/import-glb."""
    qs = parse_qs(parsed.query)
    kind = (qs.get("kind") or ["actor"])[0].strip().lower()
    filename = (qs.get("filename") or ["actor.glb"])[0].strip()
    item_id = (qs.get("id") or [Path(filename).stem or kind])[0].strip()
    label = (qs.get("label") or [item_id])[0].strip()
    voice_en = (qs.get("voice_en") or ["af_bella"])[0].strip() or "af_bella"
    voice_ru = (qs.get("voice_ru") or ["dmitry"])[0].strip() or "dmitry"
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        h._json(400, {"ok": False, "error": "Пустой файл .glb"})
        return
    if length > MAX_GLB_BYTES:
        h._json(413, {"ok": False, "error": f".glb превышает лимит {MAX_GLB_BYTES // (1024 * 1024)} МБ"})
        return
    raw = h.rfile.read(length)
    try:
        entry = actors_import_glb(
            raw,
            kind=kind,
            item_id=item_id,
            label=label,
            source=f"local-import:{Path(filename).name}",
            default_voice_en=voice_en,
            default_voice_ru=voice_ru,
            filename_hint=filename,
        )
    except ActorCatalogError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "kind": kind, "entry": entry, "catalog": actors_catalog_list(ensure_starters=False)})
    return

ROUTES_RAW: dict[str, Callable[[Any, Any, Any], None]] = {
    "/api/voice-to-deck/upload": _post_voice_to_deck_upload,
    "/api/tl/upload": _post_tl_upload,
    "/api/sequence/add-frame": _post_sequence_add_frame,
    "/api/3d/upload-glb": _post_3d_upload_glb,
    "/api/3d/import-fbx": _post_3d_import_fbx,
    "/api/art/upload": _post_art_upload,
    "/api/actors/import-glb": _post_actors_import_glb,
}
