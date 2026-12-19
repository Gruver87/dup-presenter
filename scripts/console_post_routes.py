"""POST API route dispatcher for the local DUP Presenter console (split from console_server.py)."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
DECKS_DIR = ROOT / "decks"
OUT_DIR = ROOT / "out"
WORK_DIR = ROOT / "work"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from asset_store import (  # noqa: E402
    AssetStoreError,
    MAX_UPLOAD_BYTES,
    bind_asset_to_slide,
    save_from_url,
    save_uploaded_bytes,
    unlicensed_deck_assets,
    update_asset_meta,
)
from batch_factory import BatchFactoryError, run_batch_factory  # noqa: E402
from build_deck import (  # noqa: E402
    ALLOWED_CAPTION_STYLES,
    ALLOWED_SPEAKERS,
    ALLOWED_SPEAKERS_BY_LANG,
    ALLOWED_THEMES,
    ASPECT_DIMS,
    DeckValidationError,
    prepare_deck,
    validate_deck,
)
from cinema_api import (  # noqa: E402
    CinemaApiError,
    build_cinema_prompts,
    cinema_api_status,
    generate_batch_runway,
)
from console_system import (  # noqa: E402
    _load_user_env_into_os,
    _valid_slug,
    bootstrap_environment,
    build_timeline,
    provider_info,
)
from director_presets import DirectorPresetError, apply_director_preset  # noqa: E402
from fetch_repo import RepoFetchError, looks_like_remote, normalize_git_url  # noqa: E402
from idea_engine import (  # noqa: E402
    IdeaDeckExistsError,
    IdeaEngineError,
    auto_fix_deck,
    critique_deck,
    generate_ideas,
    slugify_topic,
    write_idea_deck,
)
from md_deck import MarkdownDeckError, MarkdownDeckExists, MarkdownImportError, write_deck_from_markdown  # noqa: E402
from plan_deck import voice_ssml  # noqa: E402
from research_agent import ResearchAgentError, analyze_topic, solve_problem  # noqa: E402
from secret_guard import SecretLeakError  # noqa: E402
from storyboard_gate import StoryboardGateError, approve as sb_approve, gate_status, revoke as sb_revoke  # noqa: E402
from blender_stage_export import (  # noqa: E402
    BlenderExportError,
    BlenderNotFoundError,
    export_blender_stage as export_blender_stage_scene,
)
from studio_3d import (  # noqa: E402
    MAX_GLB_BYTES,
    MAX_IMG_BYTES,
    Studio3DError,
    MAX_FBX_BYTES,
    convert_fbx_to_glb as studio_3d_fbx_to_glb,
    generate_glb as studio_3d_generate,
    rig_glb_via_tripo as studio_3d_rig,
    save_glb_bytes as studio_3d_save_glb,
)
from actor_catalog import (  # noqa: E402
    ActorCatalogError,
    ensure_starter_assets as actors_ensure_starters,
    import_glb_to_catalog as actors_import_glb,
    list_catalog_with_status as actors_catalog_list,
    promote_studio_model as actors_promote_model,
)
from sequence_studio import (  # noqa: E402
    MAX_FRAME_BYTES as SEQ_MAX_FRAME_BYTES,
    SequenceError,
    add_frame as seq_add_frame,
    build_slideshow as seq_build_slideshow,
    build_stopmotion as seq_build_stopmotion,
    convert_frames_to_models as seq_frames_to_3d,
    remove_frame as seq_remove_frame,
    reorder_frames as seq_reorder_frames,
    set_frame_model as seq_set_frame_model,
)
import timeline_studio as tl  # noqa: E402
from console_timeline_routes import handle_timeline_post as _handle_timeline_post  # noqa: E402
from thumbnail_studio import ThumbnailError, build_thumbnail_props, render_thumbnail  # noqa: E402
from tiktok_uploader import refresh_access_token as tiktok_refresh, tiktok_status  # noqa: E402
from tts_engines import KOKORO_DEFAULT  # noqa: E402
from video_pack import VideoPackError, pack_cli_args, plan_video_pack  # noqa: E402
from workspace_tools import (  # noqa: E402
    WorkspaceGuardError,
    allowed_roots,
    create_dir,
    find_files,
    list_dir,
    list_project_dirs,
    project_browse_roots,
    read_text_file,
)


def _paid_required(h: Any, srv: Any, action: str, *, qty: float = 1) -> None:
    mode = srv.power_mode.get_mode()
    if mode == "paid_confirm":
        msg = "Это платная операция — подтверди цену в окне оплаты."
    else:
        msg = (f"Это платная операция, а сейчас режим «{srv.power_mode.MODE_LABELS[mode]}» — платное заблокировано. "
               "Переключи режим на «Платно с подтверждением», если бесплатное не справилось.")
    h._json(402, {"ok": False, "paid_required": True, "action": action, "qty": qty, "mode": mode, "error": msg})


def _sync_internet_logged(srv: Any) -> None:
    """Refresh the «Интернет» egress grants before a networked job; failures are logged, not hidden.

    Not fail-closed here on purpose: the egress guard still refuses any host without a live grant.
    """
    try:
        errors = srv._sync_internet_approvals(srv.INTERNET_ENABLED)
    except Exception as exc:  # noqa: BLE001 - any grant-store failure must reach the log
        errors = [f"{type(exc).__name__}: {exc}"]
    for line in errors or []:
        print(f"[internet] approval sync: {line}", file=sys.stderr)


# Binary PPTX/PDF → deck import (office_deck).
def _post_import_office_binary(h: Any, srv: Any, parsed: Any) -> None:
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
    up_dir = WORK_DIR / "_office_import"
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


# Binary upload for live voice / podcast recordings (Descript-style Voice-to-Deck).
def _post_voice_to_deck_upload(h: Any, srv: Any, parsed: Any) -> None:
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
    up_dir = WORK_DIR / slug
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


# Binary upload path for drag-and-drop files (up to MAX_UPLOAD_BYTES = 100 MB).
def _post_assets_upload_binary(h: Any, srv: Any, parsed: Any) -> None:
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
            deck_path = DECKS_DIR / f"{slug}.json"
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


# Tab 07 montage: binary upload of one media file (image/video/audio/3D), streamed to disk.
def _post_tl_upload(h: Any, srv: Any, parsed: Any) -> None:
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


# Binary upload of ONE story frame image into a sequence (UI uploads frames one by one).
def _post_sequence_add_frame(h: Any, srv: Any, parsed: Any) -> None:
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


# Binary upload of local .glb into 3D Studio (up to 50 MB).
def _post_3d_upload_glb(h: Any, srv: Any, parsed: Any) -> None:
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


# Binary .fbx (Mixamo "FBX Binary, With Skin") -> local headless Blender -> models3d/*.glb -> actor catalog.
def _post_3d_import_fbx(h: Any, srv: Any, parsed: Any) -> None:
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


# Binary image upload -> external Image-to-3D API (Tripo3D / Fal.ai, fail-closed).
def _post_3d_generate(h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/3d/generate."""
    _load_user_env_into_os()
    qs = parse_qs(parsed.query)
    name = (qs.get("name") or ["model"])[0].strip()
    provider = (qs.get("provider") or ["auto"])[0].strip()
    try:
        length = int(h.headers.get("Content-Length") or 0)
    except ValueError:
        length = 0
    if length <= 0:
        h._json(400, {"ok": False, "error": "Загрузи картинку (вид спереди) для генерации 3D"})
        return
    if length > MAX_IMG_BYTES:
        h._json(413, {"ok": False, "error": f"Картинка превышает лимит {MAX_IMG_BYTES // (1024 * 1024)} МБ"})
        return
    raw = h.rfile.read(length)
    from studio_3d import configured_provider as _studio3d_provider

    chosen3d = provider.lower() if provider.lower() in {"tripo3d", "fal"} else (_studio3d_provider() or "")
    if not chosen3d:
        h._json(503, {"ok": False, "error": "3D API не настроен: задай TRIPO_API_KEY (Tripo3D) или FAL_KEY (Fal.ai)."})
        return
    action3d = "fal_image_to_3d" if chosen3d == "fal" else "tripo_image_to_3d"
    paid = srv.power_mode.consume((qs.get("paid_token") or [""])[0], action3d)
    if paid is None:
        _paid_required(h, srv, action3d)
        return
    try:
        model = studio_3d_generate(raw, name=name, provider=chosen3d)
    except Studio3DError as exc:
        h._json(503 if "не настроен" in str(exc) else 502, {"ok": False, "error": str(exc)})
        return
    finally:
        srv.close_paid_window(paid)
    h._json(200, {"ok": True, "model": model})
    return


# Art restyle (pollinations / hf_space / comfyui) — fail-closed:
# path allowlist, offline_only default True, Origin/Host via console_server._guard_local_request.
def _post_art_restyle(h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/art/restyle."""
    try:
        body = h._read_json()
    except json.JSONDecodeError as exc:
        h._json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
        return
    try:
        from art_restyler import (
            ArtRestylerError,
            UPLOADS,
            clamp_image_dims,
            resolve_path,
            run_image,
            run_video,
            slugify,
            validate_hf_space,
        )
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"art_restyler import failed: {exc}"})
        return
    mode = str(body.get("mode") or "image").strip().lower()
    if mode not in {"image", "video"}:
        h._json(400, {"ok": False, "error": f"mode must be image|video, got {mode!r}"})
        return
    # Default local: comfyui. Cloud providers require offline_only=false explicitly.
    provider = str(body.get("provider") or "comfyui").strip().lower()
    if provider not in {"pollinations", "hf_space", "comfyui"}:
        h._json(400, {"ok": False, "error": f"provider must be pollinations|hf_space|comfyui, got {provider!r}"})
        return
    style = body.get("style") or None
    prompt = body.get("prompt") or None
    # Fail-closed: offline unless client explicitly sets offline_only=false.
    if "offline_only" not in body:
        offline_only = True
    else:
        offline_only = bool(body.get("offline_only"))
    try:
        slug = slugify(str(body.get("slug") or "nexus"))
        space = validate_hf_space(str(body["space"]) if body.get("space") is not None else None)
        width, height = clamp_image_dims(
            int(body.get("width") or 1920),
            int(body.get("height") or 1080),
        )
        inp = resolve_path(str(body.get("input") or "").strip() or None, purpose="read")
        out_raw = str(body.get("out") or "").strip() or None
        if mode == "video":
            if inp is None:
                h._json(400, {"ok": False, "error": "video mode requires input image path"})
                return
            out = resolve_path(out_raw, purpose="write") or (UPLOADS / f"clip_{slug}.mp4")
            path_out = run_video(
                provider=provider,
                input_image=inp,
                out=out,
                space=space,
                prompt=str(prompt) if prompt else None,
                offline_only=offline_only,
            )
        else:
            out = resolve_path(out_raw, purpose="write") or (UPLOADS / f"art_{slug}.png")
            seed_val = None
            if body.get("seed") is not None:
                seed_val = int(body["seed"])
                if seed_val < 0 or seed_val > 2_147_483_647:
                    raise ArtRestylerError(f"seed out of range: {seed_val}")
            path_out = run_image(
                provider=provider,
                style=str(style) if style else None,
                prompt=str(prompt) if prompt else None,
                input_image=inp,
                out=out,
                slug=slug,
                space=space,
                offline_only=offline_only,
                width=width,
                height=height,
                seed=seed_val,
            )
    except ArtRestylerError as exc:
        h._json(400 if "refused" in str(exc).lower() or "invalid" in str(exc).lower() or "out of range" in str(exc).lower() else 503, {"ok": False, "error": str(exc)})
        return
    except (TypeError, ValueError) as exc:
        h._json(400, {"ok": False, "error": f"invalid field: {exc}"})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"art restyle failed: {exc}"})
        return
    rel = path_out.relative_to(ROOT).as_posix() if path_out.is_relative_to(ROOT) else str(path_out)
    h._json(200, {"ok": True, "file": rel, "mode": mode, "provider": provider, "slug": slug, "offline_only": offline_only})
    return


# Image Studio: binary drag-drop upload → public/uploads/art_src_*.
def _post_art_upload(h: Any, srv: Any, parsed: Any) -> None:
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


# Direct binary .glb import (Mixamo / Sketchfab / Ready Player Me) into public/actors/ or public/stages/.
def _post_actors_import_glb(h: Any, srv: Any, parsed: Any) -> None:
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


def _post_actors_promote(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/actors/promote."""
    model_rel = str(body.get("file") or "").strip()
    kind = str(body.get("kind") or "actor").strip().lower()
    item_id = str(body.get("id") or "").strip()
    label = str(body.get("label") or "").strip()
    voice_en = str(body.get("voice_en") or "af_bella").strip() or "af_bella"
    voice_ru = str(body.get("voice_ru") or "dmitry").strip() or "dmitry"
    try:
        entry = actors_promote_model(
            model_rel,
            kind=kind,
            item_id=item_id,
            label=label,
            default_voice_en=voice_en,
            default_voice_ru=voice_ru,
        )
    except ActorCatalogError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "kind": kind, "entry": entry, "catalog": actors_catalog_list(ensure_starters=False)})
    return


# Auto-rig a humanoid models3d/*.glb via Tripo v3 (paid credits) and register it as an actor.
def _post_3d_rig(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/3d/rig."""
    _load_user_env_into_os()
    model_rel = str(body.get("file") or "").strip()
    spec = str(body.get("spec") or "mixamo").strip().lower()
    with_idle = bool(body.get("idle", True))
    if not os.environ.get("TRIPO_API_KEY", "").strip():
        h._json(503, {"ok": False, "error": "Автоскелет не настроен: нужен TRIPO_API_KEY."})
        return
    rig_action = "tripo_rig_idle" if with_idle else "tripo_rig"
    paid = srv.power_mode.consume(str(body.get("paid_token") or ""), rig_action)
    if paid is None:
        _paid_required(h, srv, rig_action)
        return
    try:
        model = studio_3d_rig(model_rel, spec=spec, with_idle=with_idle)
        stem = Path(model["file"]).stem
        entry = actors_promote_model(model["file"], kind="actor", item_id=stem, label=stem)
    except (Studio3DError, ActorCatalogError) as exc:
        msg = str(exc)
        h._json(503 if "не настроен" in msg else 502, {"ok": False, "error": msg})
        return
    finally:
        srv.close_paid_window(paid)
    h._json(200, {"ok": True, "model": model, "entry": entry, "catalog": actors_catalog_list(ensure_starters=False)})
    return


def _post_timeline(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/tl/ (prefix)."""
    _handle_timeline_post(h, path, body)
    return


def _post_sequence_reorder(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/reorder."""
    try:
        manifest = seq_reorder_frames(str(body.get("slug") or ""), list(body.get("order") or []))
    except SequenceError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "sequence": manifest})
    return


def _post_sequence_remove_frame(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/remove-frame."""
    try:
        manifest = seq_remove_frame(str(body.get("slug") or ""), str(body.get("file") or ""))
    except SequenceError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "sequence": manifest})
    return


def _post_sequence_set_model(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/set-model."""
    try:
        manifest = seq_set_frame_model(str(body.get("slug") or ""), str(body.get("file") or ""), str(body.get("model") or ""))
    except SequenceError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "sequence": manifest})
    return


def _post_sequence_build_slideshow(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/build-slideshow."""
    try:
        res = seq_build_slideshow(
            str(body.get("slug") or ""),
            seconds_per_frame=float(body.get("seconds") or 1.0),
            zoom=bool(body.get("zoom")),
        )
    except (SequenceError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_sequence_frames_to_3d(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/frames-to-3d."""
    _load_user_env_into_os()
    try:
        res = seq_frames_to_3d(str(body.get("slug") or ""))
    except SequenceError as exc:
        status = 503 if "не настроен" in str(exc) else 502
        h._json(status, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_sequence_build_stopmotion(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/build-stopmotion."""
    try:
        res = seq_build_stopmotion(
            str(body.get("slug") or ""),
            frames_per_step=int(body.get("frames_per_step") or 15),
            engine=str(body.get("engine") or "eevee"),
            yaw_deg=float(body.get("yaw_deg") or 0.0),
        )
    except (SequenceError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_actors_init_starters(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/actors/init-starters."""
    overwrite = bool(body.get("overwrite", False))
    try:
        actors_ensure_starters(overwrite_glbs=overwrite)
        cat = actors_catalog_list(ensure_starters=False)
    except ActorCatalogError as exc:
        h._json(500, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, **cat})
    return


def _post_actors_export_blender(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/actors/export-blender."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    slide_id = str(body.get("slide_id")).strip() if body.get("slide_id") else None
    engine = str(body.get("engine") or "eevee").strip().lower()
    device = str(body.get("device") or "auto").strip().lower()
    samples = int(body.get("samples", 32))
    raw_sf = body.get("still_frame")
    still_frame = int(raw_sf) if raw_sf is not None and str(raw_sf).strip() != "" else None
    raw_fr = body.get("frame_range")
    frame_range = [int(raw_fr[0]), int(raw_fr[1])] if isinstance(raw_fr, list) and len(raw_fr) == 2 else None
    do_write = bool(body.get("write", True))
    do_render = bool(body.get("render", False))
    do_master = bool(body.get("master", False))
    burn_captions = bool(body.get("burn_captions", True))
    try:
        res = export_blender_stage_scene(
            deck_path,
            slide_id=slide_id,
            engine=engine,
            device=device,
            samples=samples,
            still_frame=still_frame,
            frame_range=frame_range,
            write=do_write,
            render=do_render,
            master=do_master,
            burn_captions=burn_captions,
        )
    except (BlenderExportError, BlenderNotFoundError, RuntimeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    # Add safe browser-loadable URLs for immediate preview in Console UI
    blender_root = (WORK_DIR / "blender").resolve()
    out_p = Path(res["out_media"]).resolve()
    if res.get("rendered") and blender_root in out_p.parents:
        rel_b = out_p.relative_to(blender_root).as_posix()
        res["preview_url"] = f"/work/blender/{rel_b}"
    m_info = res.get("master")
    if isinstance(m_info, dict) and m_info.get("master_mp4"):
        mp = Path(m_info["master_mp4"]).resolve()
        if OUT_DIR.resolve() in mp.parents:
            res["master_url"] = f"/video/{mp.name}"
    h._json(200, res)
    return


def _post_cinema_stage_save_slide(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema-stage/save-slide."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    slide_id = str(body.get("slide_id") or "").strip()
    cs_payload = body.get("cinema_stage")
    if not slide_id or not isinstance(cs_payload, dict):
        h._json(400, {"ok": False, "error": "Нужны slide_id и объект cinema_stage"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        h._json(500, {"ok": False, "error": f"Ошибка чтения колоды: {exc}"})
        return
    slides = deck.get("slides") or []
    target = next((s for s in slides if isinstance(s, dict) and str(s.get("id") or "") == slide_id), None)
    if target is None:
        h._json(404, {"ok": False, "error": f"Слайд {slide_id!r} не найден в {slug}"})
        return
    if target.get("type") != "cinema_stage":
        h._json(400, {"ok": False, "error": f"Слайд {slide_id!r} имеет тип {target.get('type')!r}, ожидается cinema_stage"})
        return
    target["cinema_stage"] = cs_payload
    if isinstance(body.get("title"), str) and body["title"].strip():
        target["title"] = body["title"].strip()
    try:
        prepare_deck(deck, check_assets=True)
    except DeckValidationError as exc:
        h._json(400, {"ok": False, "error": f"Валидация cinema_stage не пройдена: {exc}"})
        return
    tmp = deck_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(deck_path)
    h._json(200, {"ok": True, "slug": slug, "slide_id": slide_id, "cinema_stage": target["cinema_stage"]})
    return


def _post_slides_reorder(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/slides/reorder."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    order = body.get("order")
    if not isinstance(order, list) or not order:
        h._json(400, {"ok": False, "error": "Передай непустой список id слайдов в поле 'order'"})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    slides = deck.get("slides") or []
    by_id = {str(s.get("id")): s for s in slides}
    req_ids = [str(x) for x in order]
    if len(req_ids) != len(slides) or set(req_ids) != set(by_id.keys()):
        h._json(400, {"ok": False, "error": "Список 'order' должен точно совпадать с текущими id слайдов"})
        return
    deck["slides"] = [by_id[sid] for sid in req_ids]
    try:
        validate_deck(deck)
    except DeckValidationError as exc:
        h._json(400, {"ok": False, "error": f"Валидация не прошла: {exc}"})
        return
    deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    h._json(200, {"ok": True, "slug": slug, "order": req_ids, "timeline": build_timeline(slug, deck)})
    return


def _post_cinema_clip_edit(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/clip_edit."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    slide_id = str(body.get("slide_id") or "").strip()
    action = str(body.get("action") or "").strip().lower()
    if not slide_id:
        h._json(400, {"ok": False, "error": "slide_id is required"})
        return
    if action not in {"trim", "split"}:
        h._json(400, {"ok": False, "error": "action must be trim|split"})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        from cinema_clip_edit import CinemaClipEditError, split_cinema_clip, trim_cinema_clip

        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        if action == "trim":
            if body.get("start_sec") is None:
                h._json(400, {"ok": False, "error": "trim requires start_sec"})
                return
            end_raw = body.get("end_sec")
            end_sec = None if end_raw is None or str(end_raw).strip() == "" else float(end_raw)
            deck = trim_cinema_clip(
                deck,
                slide_id,
                start_sec=float(body.get("start_sec")),
                end_sec=end_sec,
            )
        else:
            if body.get("at_sec") is None:
                h._json(400, {"ok": False, "error": "split requires at_sec"})
                return
            deck = split_cinema_clip(deck, slide_id, at_sec=float(body.get("at_sec")))
        validate_deck(deck, check_assets=False)
    except (CinemaClipEditError, DeckValidationError, ValueError, TypeError, json.JSONDecodeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    tmp = deck_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(deck_path)
    h._json(
        200,
        {
            "ok": True,
            "slug": slug,
            "action": action,
            "slide_id": slide_id,
            "slide_count": len(deck.get("slides") or []),
            "timeline": build_timeline(slug, deck),
        },
    )
    return


def _post_nle(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/nle/op, /api/nle/preview."""
    # Bounded scene ops only — CapCut clone is an explicit non-goal.
    try:
        from nle_preview import ALLOWED_OPS, NlePreviewError, apply_op, boundary_doc, inspect_deck
    except ImportError as exc:
        h._json(500, {"ok": False, "error": f"nle_preview unavailable: {exc}"})
        return
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        h._json(400, {"ok": False, "error": f"deck unreadable: {exc}"})
        return
    if path == "/api/nle/preview":
        h._json(200, {**inspect_deck(deck, slug=slug), "boundary": boundary_doc()})
        return
    op = str(body.get("op") or "").strip().lower()
    if op not in ALLOWED_OPS:
        h._json(
            400,
            {
                "ok": False,
                "error": f"op must be one of {sorted(ALLOWED_OPS)}",
                "boundary": boundary_doc(),
            },
        )
        return
    write = bool(body.get("write", False))
    try:
        result = apply_op(
            deck,
            op,
            slide_id=str(body.get("slide_id") or "").strip() or None,
            start_sec=float(body["start_sec"]) if body.get("start_sec") is not None else None,
            end_sec=float(body["end_sec"]) if body.get("end_sec") is not None else None,
            duration_sec=float(body["duration_sec"]) if body.get("duration_sec") is not None else None,
            src=str(body.get("src") or "").strip() or None,
        )
        if result["changed"]:
            validate_deck(result["deck"], check_assets=False)
        if result["changed"] and write:
            tmp = deck_path.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(result["deck"], ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            tmp.replace(deck_path)
        report = result["report"]
        report["written"] = bool(result["changed"] and write)
        report["boundary"] = boundary_doc()
        h._json(200, report)
    except (NlePreviewError, DeckValidationError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc), "boundary": boundary_doc()})
    return


def _post_assets_upload(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/assets/upload."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    slide_id = str(body.get("slide_id") or "").strip()
    url = str(body.get("url") or "").strip()
    meta = body.get("meta") if isinstance(body.get("meta"), dict) else {}
    if not url:
        h._json(400, {"ok": False, "error": "Укажи https:// ссылку (url) или отправь файл бинарно"})
        return
    try:
        asset = save_from_url(slug, url, meta=meta)
        if slide_id:
            deck_path = DECKS_DIR / f"{slug}.json"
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


def _post_assets_meta(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/assets/meta."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    rel_file = str(body.get("file") or "").strip()
    patch = body.get("meta") if isinstance(body.get("meta"), dict) else body
    try:
        updated = update_asset_meta(slug, rel_file, patch)
    except AssetStoreError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "asset": updated})
    return


def _post_browse_projects(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/browse-projects."""
    # In-dashboard folder browser (no WinForms focus steal).
    try:
        res = list_project_dirs(str(body.get("path") or ""))
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_pick_folder(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/pick-folder."""
    # Legacy native dialog — optional fallback only (steals focus to WinForms).
    # Prefer /api/browse-projects + in-page modal.
    mode = str(body.get("mode") or "native").strip().lower()
    if mode == "roots":
        h._json(
            200,
            {
                "ok": True,
                "roots": [str(p) for p in project_browse_roots()],
                "prefer": "browse-projects",
                "honesty": "Native FolderBrowserDialog steals focus — use in-dashboard browse.",
            },
        )
        return
    picker = SCRIPTS / "pick_folder.ps1"
    res = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-STA",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(picker),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    chosen = (res.stdout or "").strip().splitlines()
    path_out = next((ln.strip() for ln in chosen if ln.strip()), "")
    h._json(
        200,
        {
            "ok": bool(path_out),
            "path": path_out,
            "native": True,
            "honesty": "Native dialog — focus may leave the browser; prefer in-dashboard picker.",
        },
    )
    return


def _post_generate(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/generate."""
    source = str(body.get("folder") or "").strip()
    if not source:
        h._json(400, {"ok": False, "error": "Укажи локальную папку проекта или ссылку GitHub."})
        return
    suggested_slug = ""
    if looks_like_remote(source):
        try:
            source, suggested_slug = normalize_git_url(source)
        except RepoFetchError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
    elif not Path(source).is_dir():
        h._json(400, {"ok": False, "error": f"Папка проекта не найдена: {source!r}"})
        return
    else:
        suggested_slug = Path(source).name
    try:
        slug = _valid_slug(str(body.get("slug") or suggested_slug))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    provider = "cloud" if body.get("provider") == "cloud" else "ollama"
    lang = "en" if body.get("lang") == "en" else "ru"
    speaker = str(body.get("speaker") or (KOKORO_DEFAULT if lang == "en" else "dmitry")).strip()
    if speaker not in ALLOWED_SPEAKERS_BY_LANG[lang]:
        h._json(400, {"ok": False, "error": f"Голос {speaker!r} не подходит для языка {lang!r}"})
        return
    theme = str(body.get("theme") or "neon_cyber").strip()
    if theme not in ALLOWED_THEMES:
        h._json(400, {"ok": False, "error": f"Неизвестная тема: {theme}"})
        return
    aspect = "9:16" if body.get("aspect") == "9:16" else "16:9"
    voice_mode = "podcast" if body.get("voice_mode") == "podcast" else "single"
    burn_captions = body.get("burn_captions", True) is not False
    model = str(body.get("model") or "").strip()
    slides = int(body.get("slides") or 6)
    slides = max(3, min(12, slides))
    cmd = [
        sys.executable, str(SCRIPTS / "make_project_deck.py"),
        source, "--slug", slug, "--provider", provider, "--slides", str(slides),
        "--lang", lang, "--speaker", speaker, "--theme", theme,
        "--aspect", aspect, "--voice-mode", voice_mode, "--render", "--draft",
    ]
    if not burn_captions:
        cmd.append("--no-captions")
    if model:
        cmd += ["--model", model]
    if body.get("real_media"):
        if body.get("offline_only"):
            h._json(400, {"ok": False, "error": "--real-media refused under offline_only"})
            return
        cmd.append("--real-media")
        src = str(body.get("real_media_source") or "all").strip().lower()
        if src:
            cmd += ["--real-media-source", src]
        if body.get("real_media_count") is not None:
            try:
                cnt = int(body["real_media_count"])
            except (TypeError, ValueError):
                h._json(400, {"ok": False, "error": "real_media_count must be int"})
                return
            if not (1 <= cnt <= 24):
                h._json(400, {"ok": False, "error": "real_media_count must be in 1..24"})
                return
            cmd += ["--real-media-count", str(cnt)]
        if body.get("real_media_consensus") or body.get("consensus") or body.get("multi_agent"):
            cmd.append("--consensus")
    if not srv.JOBS.start("generate", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "generate"})
    return


def _post_feedback(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/feedback."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    feedback = str(body.get("feedback") or "").strip()
    if not feedback:
        h._json(400, {"ok": False, "error": "Напиши, что нужно поменять в ролике."})
        return
    provider = "cloud" if body.get("provider") == "cloud" else "ollama"
    lang = "en" if body.get("lang") == "en" else "ru"
    speaker = str(body.get("speaker") or "").strip()
    theme = str(body.get("theme") or "neon_cyber").strip()
    aspect = "9:16" if body.get("aspect") == "9:16" else "16:9"
    voice_mode = "podcast" if body.get("voice_mode") == "podcast" else "single"
    burn_captions = body.get("burn_captions", True) is not False
    model = str(body.get("model") or "").strip()
    cmd = [
        sys.executable, str(SCRIPTS / "make_project_deck.py"),
        "--slug", slug, "--feedback", feedback, "--provider", provider, "--lang", lang,
        "--theme", theme, "--aspect", aspect, "--voice-mode", voice_mode, "--render", "--draft",
    ]
    if speaker:
        cmd += ["--speaker", speaker]
    if not burn_captions:
        cmd.append("--no-captions")
    if model:
        cmd += ["--model", model]
    if not srv.JOBS.start("feedback", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "feedback"})
    return


def _post_import_md(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/import-md."""
    markdown = str(body.get("markdown") or "")
    if not markdown.strip():
        h._json(400, {"ok": False, "error": "Вставь Markdown-текст с блоком front matter (slug, lang и слайды)."})
        return
    try:
        deck = write_deck_from_markdown(markdown, DECKS_DIR)
    except MarkdownDeckExists as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    except MarkdownImportError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except MarkdownDeckError as exc:
        h._json(400, {"ok": False, "error": f"Markdown не разобран: {exc}"})
        return
    h._json(200, {"ok": True, "slug": deck["slug"]})
    return


def _post_ideas(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/ideas."""
    _load_user_env_into_os()
    topic = str(body.get("topic") or "").strip()
    lang = str(body.get("lang") or "ru").strip().lower()
    genre = str(body.get("genre") or "all").strip().lower()
    mode = str(body.get("mode") or "template").strip().lower()
    model = str(body.get("model") or "").strip()
    try:
        count = int(body.get("count") or 5)
    except (TypeError, ValueError):
        h._json(400, {"ok": False, "error": "count должен быть числом от 1 до 7"})
        return
    web_search = bool(body.get("web_search", False))
    multi_agent = bool(body.get("multi_agent", False))
    ma_models = None
    raw_models = str(body.get("multi_agent_models") or "").strip()
    if raw_models:
        ma_models = [p.strip().lower() for p in raw_models.split(",") if p.strip()]
    ma_judge = str(body.get("multi_agent_judge") or "").strip() or None
    try:
        res = generate_ideas(
            topic,
            lang=lang,
            genre=genre,
            count=count,
            mode=mode,
            model=model,
            web_search=web_search,
            multi_agent=multi_agent,
            multi_agent_models=ma_models,
            multi_agent_judge=ma_judge,
            multi_agent_slug=slugify_topic(topic) if topic else "ideas",
        )
    except IdeaEngineError as exc:
        h._json(
            400 if (mode == "template" or web_search or multi_agent) else 502,
            {"ok": False, "error": str(exc)},
        )
        return
    h._json(200, res)
    return


def _post_ideas_to_deck(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/ideas/to-deck."""
    idea = body.get("idea")
    slug = str(body.get("slug") or "").strip()
    overwrite = bool(body.get("overwrite", False))
    try:
        deck, deck_path = write_idea_deck(idea, DECKS_DIR, slug=slug, overwrite=overwrite)
    except IdeaDeckExistsError as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    except (IdeaEngineError, DeckValidationError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "slug": deck["slug"], "path": str(deck_path)})
    return


def _post_cinema_prompts(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/prompts."""
    topic = str(body.get("topic") or "").strip()
    raw_scenes = body.get("scenes")
    if isinstance(raw_scenes, str):
        scenes = [line.strip() for line in raw_scenes.splitlines() if line.strip()]
    elif isinstance(raw_scenes, list):
        scenes = [str(x).strip() for x in raw_scenes if str(x).strip()]
    else:
        scenes = []
    style = str(body.get("style") or "").strip()
    try:
        prompts = build_cinema_prompts(topic, scenes, style=style) if style else build_cinema_prompts(topic, scenes)
    except CinemaApiError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "prompts": prompts, "cinema_api": cinema_api_status()})
    return


def _post_cinema_generate(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/generate."""
    _load_user_env_into_os()
    provider = str(body.get("provider") or "runway").strip().lower()
    kind = str(body.get("kind") or "image").strip().lower()
    prompt = str(body.get("prompt") or "").strip()
    ratio = str(body.get("ratio") or "1280:720").strip()
    try:
        slug = _valid_slug(str(body.get("slug") or "cinema-gen"))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    name = re.sub(r"[^a-zA-Z0-9_-]", "_", str(body.get("name") or "scene_00"))[:48] or "scene_00"
    out_dir = ROOT / "public" / "cinema" / "generated" / slug
    try:
        from cinema_router import CinemaRouterError, route_generate
        img_path: Path | None = None
        if kind == "video":
            image_rel = str(body.get("image_path") or "").strip()
            if not image_rel:
                raise CinemaApiError("image_path is required for image-to-video")
            img_path = Path(image_rel).resolve()
            allowed_root = (ROOT / "public" / "cinema").resolve()
            if allowed_root not in img_path.parents:
                raise CinemaApiError("image_path must be inside public/cinema")
        ext = ".mp4" if kind == "video" else ".png"
        res = route_generate(
            provider,
            kind,
            prompt=prompt,
            out_path=out_dir / f"{name}{ext}",
            ratio=ratio,
            model=str(body.get("model") or "").strip(),
            duration=int(body.get("duration") or 5),
            image_path=img_path,
            workflow=body.get("workflow") if isinstance(body.get("workflow"), dict) else None,
        )
    except (CinemaApiError, CinemaRouterError, SecretLeakError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_cinema_batch(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/batch."""
    _load_user_env_into_os()
    raw_scenes = body.get("scenes")
    if isinstance(raw_scenes, str):
        scenes = [line.strip() for line in raw_scenes.splitlines() if line.strip()]
    elif isinstance(raw_scenes, list):
        scenes = [str(x).strip() for x in raw_scenes if str(x).strip()]
    else:
        scenes = []
    topic = str(body.get("topic") or "").strip()
    make_video = bool(body.get("make_video", False))
    try:
        duration = int(body.get("duration") or 5)
        slug = _valid_slug(str(body.get("slug") or "cinema-batch"))
    except (TypeError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    out_dir = ROOT / "public" / "cinema" / "generated" / slug
    try:
        res = generate_batch_runway(
            scenes, topic=topic, out_dir=out_dir, make_video=make_video, duration=duration
        )
    except (CinemaApiError, SecretLeakError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200 if res.get("ok") else 502, res)
    return


def _post_avatar_status(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/avatar/status."""
    _load_user_env_into_os()
    try:
        from avatar_adapter import avatar_status

        h._json(200, avatar_status())
    except Exception as exc:  # noqa: BLE001 — status must never 500 opaque
        h._json(500, {"ok": False, "error": str(exc)})
    return


def _post_upscale_status(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/upscale/status."""
    try:
        from cloud_upscale import upscale_status

        h._json(200, upscale_status())
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": str(exc)})
    return


def _post_avatar_generate(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/avatar/generate."""
    _load_user_env_into_os()
    try:
        from avatar_adapter import AvatarAdapterError, generate_avatar_clip

        provider = str(body.get("provider") or "").strip().lower()
        script = str(body.get("script") or "").strip()
        avatar_id = str(body.get("avatar_id") or "").strip()
        slug = _valid_slug(str(body.get("slug") or "avatar-clip"))
        if not provider:
            h._json(400, {"ok": False, "error": "provider is required (opt-in; never default)"})
            return
        out = ROOT / "public" / "cinema" / "avatars" / f"{slug}.mp4"
        if out.is_file() and not body.get("overwrite"):
            h._json(409, {"ok": False, "error": f"avatar already exists: {out.name}; pass overwrite=true"})
            return
        # Estimate duration from script when caller omitted duration_sec (~14 chars/sec EN/RU).
        dur_raw = body.get("duration_sec")
        if dur_raw is None or str(dur_raw).strip() == "":
            duration_sec = max(5, min(120, max(10, len(script) // 14)))
        else:
            duration_sec = int(dur_raw)
        res = generate_avatar_clip(
            provider=provider,
            script=script,
            avatar_id=avatar_id,
            out_path=out,
            duration_sec=duration_sec,
            voice_id=str(body.get("voice_id") or ""),
            offline_only=bool(body.get("offline_only", False)),
        )
        res["public_rel"] = f"cinema/avatars/{slug}.mp4"
        res["ai_disclosure"] = "AI-generated talking avatar (HeyGen); C2PA not embedded"
    except (AvatarAdapterError, SecretLeakError, OSError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_transcript_retime(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/transcript/retime."""
    try:
        from transcript_retime import (
            TranscriptRetimeError,
            apply_retime_to_slide,
            apply_retime_with_audio,
        )

        slug = _valid_slug(str(body.get("slug") or ""))
        slide_id = str(body.get("slide_id") or "").strip()
        edited = str(body.get("edited_text") or "")
        warp_audio = bool(body.get("warp_audio", False))
        if not slide_id:
            h._json(400, {"ok": False, "error": "slide_id is required"})
            return
        deck_path = DECKS_DIR / f"{slug}.json"
        if not deck_path.is_file():
            h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
            return
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        slides = deck.get("slides") or []
        idx = next((i for i, s in enumerate(slides) if str(s.get("id")) == slide_id), -1)
        if idx < 0:
            h._json(400, {"ok": False, "error": f"slide_id {slide_id!r} not found"})
            return
        warnings: list[str] = []
        slide0 = slides[idx]
        if slide0.get("voice_ssml"):
            warnings.append("voice_ssml dropped by retime (plain voice_text wins)")
        if slide0.get("dialogue"):
            warnings.append("dialogue field present; retime does not rewrite dialogue turns")
        warnings.append(
            "build_deck TTS alignment may overwrite captions at render unless voice_audio is bound"
        )
        if warp_audio or slide0.get("voice_audio"):
            slides[idx], audio_warn = apply_retime_with_audio(
                slides[idx],
                edited,
                public_root=ROOT / "public",
                warp_audio=warp_audio,
            )
            warnings.extend(audio_warn)
        else:
            slides[idx] = apply_retime_to_slide(slides[idx], edited)
        validate_deck(deck, check_assets=False)
        tmp = deck_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(deck_path)
    except (TranscriptRetimeError, DeckValidationError, ValueError, TypeError, json.JSONDecodeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(
        200,
        {
            "ok": True,
            "slug": slug,
            "slide_id": slide_id,
            "captions": slides[idx].get("captions"),
            "voice_audio": slides[idx].get("voice_audio"),
            "warp_audio": warp_audio,
            "warnings": warnings,
        },
    )
    return


def _post_broll_search(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/broll/search."""
    try:
        from broll_media import BrollMediaError, search_broll

        query = str(body.get("query") or "").strip()
        if len(query) < 2:
            h._json(400, {"ok": False, "error": "query too short"})
            return
        provider = str(body.get("provider") or "pexels").strip().lower()
        offline_only = bool(body.get("offline_only", False))
        limit = int(body.get("limit") or 6)
        items = search_broll(
            query,
            provider=provider,
            aspect=str(body.get("aspect") or "16:9"),
            limit=limit,
            offline_only=offline_only,
        )
    except (BrollMediaError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "provider": provider, "query": query, "items": items})
    return


# Image Studio: stock still search (Pexels/Pixabay) — refuse when offline_only.
def _post_art_stock_search(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/stock-search."""
    try:
        from stock_media import StockMediaError, load_media_keys, search_stock_items

        query = str(body.get("query") or "").strip()
        if len(query) < 2:
            h._json(400, {"ok": False, "error": "query too short"})
            return
        if "offline_only" not in body:
            offline_only = True
        else:
            offline_only = bool(body.get("offline_only"))
        if offline_only:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "offline_only refuses stock search — turn Internet ON in sidebar",
                },
            )
            return
        keys = load_media_keys()
        provider = str(body.get("provider") or "").strip().lower()
        if not provider:
            # Prefer whichever key is actually present on this PC.
            if keys.get("PEXELS_API_KEY"):
                provider = "pexels"
            elif keys.get("PIXABAY_API_KEY"):
                provider = "pixabay"
            else:
                provider = "pexels"
        elif provider == "pexels" and not keys.get("PEXELS_API_KEY") and keys.get("PIXABAY_API_KEY"):
            provider = "pixabay"
        limit = int(body.get("limit") or 8)
        search_q = query
        translated_q = None
        # Cyrillic → short English keywords (Pixabay/Pexels expect latin).
        if re.search(r"[а-яА-ЯёЁ]", query):
            _load_user_env_into_os()
            from cloud_llm import cloud_llm_config

            cloud = cloud_llm_config()
            if cloud:
                api_key, base_url, cloud_model = cloud
                try:
                    import urllib.request as _ur

                    req_body = json.dumps(
                        {
                            "model": cloud_model,
                            "temperature": 0.0,
                            "max_tokens": 40,
                            "messages": [
                                {
                                    "role": "system",
                                    "content": (
                                        "Translate the user's Russian stock-photo request into "
                                        "2-5 concise English keywords for Pexels/Pixabay. "
                                        "Output ONLY the English keywords, no quotes."
                                    ),
                                },
                                {"role": "user", "content": query},
                            ],
                        }
                    ).encode("utf-8")
                    req = _ur.Request(
                        f"{base_url.rstrip('/')}/chat/completions",
                        data=req_body,
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json",
                        },
                        method="POST",
                    )
                    with _ur.urlopen(req, timeout=15.0) as resp:
                        raw = json.loads(resp.read().decode("utf-8", errors="replace"))
                    cand = str(
                        (((raw.get("choices") or [{}])[0].get("message") or {}).get("content")) or ""
                    ).strip().strip("\"'.,")
                    # Keep only latin words for validate_query.
                    cand_clean = re.sub(r"[^A-Za-z \-]+", " ", cand).strip()
                    cand_clean = re.sub(r"\s+", " ", cand_clean)
                    if len(cand_clean) >= 2:
                        search_q = cand_clean[:60]
                        translated_q = search_q
                except Exception:  # noqa: BLE001
                    # Fail-closed fallback for common RU intents (no silent wrong cloud).
                    low = query.lower()
                    if "четч" in low or "резк" in low or "ясн" in low:
                        search_q = "sharp clear detailed"
                        translated_q = search_q
                    elif "сервер" in low:
                        search_q = "server room"
                        translated_q = search_q
                    elif "дашборд" in low or "интерфейс" in low:
                        search_q = "dashboard ui neon"
                        translated_q = search_q
                    else:
                        search_q = "cinematic abstract neon"
                        translated_q = search_q
            else:
                low = query.lower()
                if "четч" in low or "резк" in low:
                    search_q = "sharp clear detailed"
                else:
                    search_q = "cinematic neon abstract"
                translated_q = search_q
        items = search_stock_items(provider, search_q, kind="image", limit=limit)
    except (StockMediaError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    payload = {
        "ok": True,
        "provider": provider,
        "query": query,
        "items": items,
        "ready": False,
        "honesty": "Stock search is not PASS / soak.",
        "keys": {
            "PEXELS_API_KEY": bool(keys.get("PEXELS_API_KEY")),
            "PIXABAY_API_KEY": bool(keys.get("PIXABAY_API_KEY")),
        },
    }
    if translated_q:
        payload["translated_query"] = translated_q
    h._json(200, payload)
    return


# Image Studio: allowlisted CDN URL → local upload (fail-closed offline).
def _post_art_import_url(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/import-url."""
    try:
        from art_studio import ArtStudioError, import_image_url

        url = str(body.get("url") or "").strip()
        slug = str(body.get("slug") or "web").strip() or "web"
        if "offline_only" not in body:
            offline_only = True
        else:
            offline_only = bool(body.get("offline_only"))
        res = import_image_url(url, slug=slug, offline_only=offline_only)
    except (ArtStudioError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


# Image Studio: smart path router — probe → score → one execute (or plan_only).
def _post_art_smart(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/smart."""
    paid = None
    try:
        from art_restyler import resolve_path, slugify
        from task_router import TaskRouterError, run_smart

        _load_user_env_into_os()
        instruction = str(body.get("instruction") or body.get("prompt") or "").strip()
        input_raw = str(body.get("input") or "").strip()
        plan_only = bool(body.get("plan_only"))
        paid = None if plan_only else srv.power_mode.consume(str(body.get("paid_token") or ""), "fal_image_edit")
        allow_paid = paid is not None or (plan_only and srv.power_mode.get_mode() == "paid_confirm")
        if "offline_only" not in body:
            offline_only = False
        else:
            offline_only = bool(body.get("offline_only"))
        if srv.power_mode.get_mode() == "local":
            offline_only = True
            if not body.get("preferred_provider") and not body.get("provider"):
                body["preferred_provider"] = "comfyui"
        if "use_llm" in body:
            use_llm = bool(body.get("use_llm"))
        else:
            use_llm = True
        if len(instruction) < 3:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "напиши задачу: например «сделай более насыщенную fantasy-модель»",
                },
            )
            return
        src = None
        if input_raw:
            src = resolve_path(input_raw, purpose="read")
            if src is None or not src.is_file():
                h._json(400, {"ok": False, "error": f"input not found: {input_raw}"})
                return
        if not plan_only and not offline_only:
            _sync_internet_logged(srv)
        slug = slugify(str(body.get("slug") or "smart"))
        ui_preset = str(body.get("ui_preset") or body.get("preset") or "").strip() or None
        ui_intensity = (
            str(body.get("ui_intensity") or body.get("intensity") or "").strip() or None
        )
        studio_job = str(body.get("studio_job") or body.get("job") or "").strip().lower() or None
        preferred_provider = (
            str(body.get("preferred_provider") or body.get("provider") or "").strip().lower()
            or None
        )
        if preferred_provider in {"auto", "smart"}:
            preferred_provider = None
        style_ref = None
        style_raw = str(body.get("style_ref") or body.get("moodboard") or "").strip()
        if style_raw:
            style_ref = resolve_path(style_raw, purpose="read")
            if style_ref is None or not style_ref.is_file():
                h._json(400, {"ok": False, "error": f"style_ref not found: {style_raw}"})
                return
        res = run_smart(
            instruction,
            source=src,
            slug=slug,
            allow_paid=allow_paid,
            offline_only=offline_only,
            plan_only=plan_only,
            use_llm=use_llm,
            ui_preset=ui_preset,
            ui_intensity=ui_intensity,
            style_ref=style_ref,
            studio_job=studio_job,
            preferred_provider=preferred_provider,
        )
    except (TaskRouterError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"smart failed: {type(exc).__name__}: {exc}"})
        return
    finally:
        srv.close_paid_window(paid)
    h._json(200, res)
    return


# Image Studio: instruction edit of the CURRENT image — free-first chain, not T2I from scratch.
def _post_art_edit(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/edit."""
    paid = None
    try:
        from art_restyler import resolve_path, slugify
        from art_studio import ArtStudioError, edit_image_auto

        _load_user_env_into_os()
        input_raw = str(body.get("input") or "").strip()
        instruction = str(body.get("instruction") or body.get("prompt") or "").strip()
        provider = str(body.get("provider") or "auto").strip().lower() or "auto"
        paid = srv.power_mode.consume(str(body.get("paid_token") or ""), "fal_image_edit")
        allow_paid = paid is not None
        if provider in {"fal", "openai"} and not allow_paid:
            _paid_required(h, srv, "openai_image_edit" if provider == "openai" else "fal_image_edit")
            return
        if srv.power_mode.get_mode() == "local" and provider not in {"comfyui", "comfy"}:
            provider = "comfyui"
        if "refine" in body:
            refine = bool(body.get("refine"))
        else:
            refine = True
        if not input_raw:
            h._json(400, {"ok": False, "error": "нужен исходник (input) — та картинка, которую правим"})
            return
        if len(instruction) < 3:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "напиши что хочешь: например «сделай современный тёмный дашборд SaaS»",
                },
            )
            return
        if "offline_only" not in body:
            offline_only = True
        else:
            offline_only = bool(body.get("offline_only"))
        local_comfy = provider in {"comfyui", "comfy", "free"}
        if offline_only and not local_comfy:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "offline_only refuses cloud edit — включи Интернет ON или выбери ComfyUI",
                },
            )
            return
        if not local_comfy:
            _sync_internet_logged(srv)
        src = resolve_path(input_raw, purpose="read")
        if src is None or not src.is_file():
            h._json(400, {"ok": False, "error": f"input not found: {input_raw}"})
            return
        slug = slugify(str(body.get("slug") or "edit"))
        # Default auto provider → smart router (best path + paid_better).
        if provider in {"auto", "smart", "free", "comfyui", "comfy"}:
            from task_router import TaskRouterError, run_smart

            try:
                res = run_smart(
                    instruction,
                    source=src,
                    slug=slug,
                    allow_paid=False if local_comfy else allow_paid,
                    offline_only=False,
                    plan_only=False,
                    use_llm=refine,
                    preferred_provider=(
                        "comfyui"
                        if provider in {"comfyui", "comfy"}
                        else ("free" if provider == "free" else None)
                    ),
                )
            except TaskRouterError as exc:
                h._json(400, {"ok": False, "error": str(exc)})
                return
        else:
            res = edit_image_auto(
                src,
                instruction,
                slug=slug,
                provider=provider,
                offline_only=False,
                allow_paid=allow_paid,
                refine=refine,
            )
    except (ArtStudioError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"edit failed: {type(exc).__name__}: {exc}"})
        return
    finally:
        srv.close_paid_window(paid)
    h._json(200, res)
    return


def _post_art_save(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/save."""
    try:
        from art_studio import ArtStudioError, save_art_named

        rel = str(body.get("file") or body.get("input") or "").strip()
        name = str(body.get("name") or "").strip()
        res = save_art_named(rel, name=name)
    except (ArtStudioError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_art_delete(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/delete."""
    try:
        from art_studio import ArtStudioError, delete_art_file

        rel = str(body.get("file") or "").strip()
        res = delete_art_file(rel)
    except (ArtStudioError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


# Image Studio: multi-ref compose (character + props → one coherent still). Fal Kontext /multi.
def _post_art_compose(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/compose."""
    paid = None
    try:
        from art_restyler import resolve_path, slugify
        from art_studio import ArtStudioError, compose_images_fal

        _load_user_env_into_os()
        raw_files = body.get("files") or body.get("images") or []
        if isinstance(raw_files, str):
            raw_files = [x.strip() for x in raw_files.split(",") if x.strip()]
        if not isinstance(raw_files, list):
            h._json(400, {"ok": False, "error": "files: нужен список путей (персонаж + референсы)"})
            return
        instruction = str(body.get("instruction") or body.get("prompt") or "").strip()
        labels_raw = body.get("labels") or []
        if isinstance(labels_raw, str):
            labels = [x.strip() for x in labels_raw.split(",") if x.strip()]
        elif isinstance(labels_raw, list):
            labels = [str(x).strip() for x in labels_raw if str(x).strip()]
        else:
            labels = []
        if "offline_only" not in body:
            offline_only = True
        else:
            offline_only = bool(body.get("offline_only"))
        if offline_only:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "offline_only refuses compose — включи Интернет ON (нужен FAL_KEY)",
                },
            )
            return
        paid = srv.power_mode.consume(str(body.get("paid_token") or ""), "fal_compose")
        if paid is None:
            _paid_required(h, srv, "fal_compose")
            return
        _sync_internet_logged(srv)
        paths = []
        for item in raw_files:
            rel = str(item or "").strip()
            if not rel:
                continue
            src = resolve_path(rel, purpose="read")
            if src is None or not src.is_file():
                h._json(400, {"ok": False, "error": f"file not found: {rel}"})
                return
            paths.append(src)
        slug = slugify(str(body.get("slug") or "compose"))
        res = compose_images_fal(
            paths,
            instruction,
            labels=labels,
            slug=slug,
            offline_only=False,
        )
    except (ArtStudioError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"compose failed: {type(exc).__name__}: {exc}"})
        return
    finally:
        srv.close_paid_window(paid)
    h._json(200, res)
    return


# Image Studio: Real-ESRGAN / Lanczos sharpen+upscale (no HF Space).
def _post_art_upscale(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/upscale."""
    try:
        from art_restyler import ArtRestylerError, resolve_path, slugify
        from upscale_images import ImageUpscaleError, upscale_image
        import shutil

        input_raw = str(body.get("input") or "").strip()
        if not input_raw:
            h._json(400, {"ok": False, "error": "upscale requires input path (public/uploads/...)"})
            return
        src = resolve_path(input_raw, purpose="read")
        if src is None or not src.is_file():
            h._json(400, {"ok": False, "error": f"input not found: {input_raw}"})
            return
        slug = slugify(str(body.get("slug") or "upscale"))
        width = int(body.get("width") or 1920)
        height = int(body.get("height") or 1080)
        width = max(640, min(width, 3840))
        height = max(360, min(height, 2160))
        result = upscale_image(src, target_w=width, target_h=height)
        uploads = ROOT / "public" / "uploads"
        uploads.mkdir(parents=True, exist_ok=True)
        out = uploads / f"art_up_{slug}_{width}x{height}.png"
        shutil.copy2(result.path, out)
        rel = out.relative_to(ROOT).as_posix()
    except (ArtRestylerError, ImageUpscaleError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"upscale failed: {type(exc).__name__}: {exc}"})
        return
    h._json(
        200,
        {
            "ok": True,
            "file": rel,
            "url": "/" + rel,
            "method": result.method,
            "cached": result.cached,
            "fallback_reason": result.fallback_reason,
            "ready": False,
            "honesty": "Upscale is not PASS / soak.",
        },
    )
    return


def _post_scorm_pack(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/scorm/pack."""
    try:
        from scorm_pack import ScormPackError, build_scorm_pack

        slug = _valid_slug(str(body.get("slug") or ""))
        mp4 = ROOT / "out" / f"{slug}.mp4"
        title = str(body.get("title") or slug)
        res = build_scorm_pack(mp4, title=title, zip_pack=bool(body.get("zip", True)))
    except (ScormPackError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_cinema_oneshot(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/oneshot."""
    # Async via JobRunner (same pattern as /api/generate) — oneshot can take minutes.
    _load_user_env_into_os()
    topic = str(body.get("topic") or "").strip()
    if len(topic) < 8:
        h._json(400, {"ok": False, "error": "topic must be at least 8 characters"})
        return
    try:
        slug = _valid_slug(str(body.get("slug") or "cinema-oneshot"))
        duration = int(body.get("duration") or 20)
        if not (10 <= duration <= 40):
            h._json(400, {"ok": False, "error": "duration must be 10..40"})
            return
        tier = str(body.get("tier") or "previs").strip().lower()
        provider = str(body.get("provider") or "auto").strip().lower()
        mode = str(body.get("mode") or "stitched").strip().lower()
        if body.get("budget") is None or str(body.get("budget")).strip() == "":
            h._json(400, {"ok": False, "error": "budget is required (credit limit for this run)"})
            return
        budget = int(body.get("budget"))
        if budget < 1:
            h._json(400, {"ok": False, "error": "budget must be >= 1"})
            return
        if tier == "hero" and not bool(body.get("approve_all", False)):
            h._json(400, {"ok": False, "error": "tier=hero requires approve_all"})
            return
        lang = "en" if str(body.get("lang") or "ru").strip().lower() == "en" else "ru"
        voice_text = str(body.get("voice_text") or "").strip()
        hq = bool(body.get("hq", False))
        render = bool(body.get("render", False)) or hq
        cmd = [
            sys.executable,
            str(SCRIPTS / "cinema_oneshot.py"),
            "--topic",
            topic,
            "--slug",
            slug,
            "--duration",
            str(duration),
            "--budget",
            str(budget),
            "--provider",
            provider,
            "--tier",
            tier,
            "--mode",
            mode,
            "--lang",
            lang,
        ]
        if bool(body.get("keep_native_audio", False)):
            cmd.append("--keep-native-audio")
        if bool(body.get("approve_all", False)):
            cmd.append("--approve-all")
        if bool(body.get("offline_only", False)):
            cmd.append("--offline-only")
        if render:
            cmd.append("--render")
        if hq:
            cmd.append("--hq")
        if voice_text:
            cmd += ["--voice-text", voice_text]
        plan_source = str(body.get("plan_source") or "llm").strip().lower()
        if plan_source not in {"template", "script", "llm"}:
            h._json(400, {"ok": False, "error": "plan_source must be template|script|llm"})
            return
        cmd += ["--plan-source", plan_source]
        plan_script = str(body.get("plan_script") or "").strip()
        if plan_source == "script":
            if not plan_script:
                h._json(400, {"ok": False, "error": "plan_source=script requires plan_script path"})
                return
            script_path = Path(plan_script)
            if not script_path.is_absolute():
                script_path = (ROOT / script_path).resolve()
            if not script_path.is_file():
                h._json(400, {"ok": False, "error": f"plan_script not found: {script_path}"})
                return
            try:
                roots = list(allowed_roots())
            except Exception:  # noqa: BLE001
                roots = [ROOT]
            under_root = False
            for root in roots:
                try:
                    script_path.resolve().relative_to(Path(root).resolve())
                    under_root = True
                    break
                except ValueError:
                    continue
            if not under_root:
                h._json(400, {"ok": False, "error": "plan_script must be under allowed workspace roots"})
                return
            cmd += ["--plan-script", str(script_path)]
        elif plan_script:
            h._json(400, {"ok": False, "error": "plan_script is only valid with plan_source=script"})
            return
        ref_pack = str(body.get("ref_pack") or "").strip()
        claim_lock = bool(body.get("claim_identity_lock", False))
        if claim_lock and not ref_pack:
            h._json(400, {"ok": False, "error": "claim_identity_lock requires ref_pack"})
            return
        if ref_pack:
            cmd += ["--ref-pack", ref_pack]
        if claim_lock:
            cmd.append("--claim-identity-lock")
    except (ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    if not bool(body.get("offline_only", False)):
        if srv.power_mode.consume(str(body.get("paid_token") or ""), "cloud_video_job") is None:
            _paid_required(h, srv, "cloud_video_job", qty=duration)
            return
    if not srv.JOBS.start("cinema_oneshot", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "cinema_oneshot", "async": True})
    return


def _post_workspace_list(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/workspace/list."""
    try:
        res = list_dir(str(body.get("path") or ""))
        res["allowed_roots"] = [str(p) for p in allowed_roots()]
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_workspace_find(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/workspace/find."""
    try:
        res = find_files(str(body.get("pattern") or ""), str(body.get("root") or ""))
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_workspace_read(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/workspace/read."""
    try:
        res = read_text_file(str(body.get("path") or ""))
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_workspace_mkdir(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/workspace/mkdir."""
    try:
        res = create_dir(str(body.get("path") or ""))
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_internet(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/internet."""
    enabled = bool(body.get("enabled", True))
    current = srv.power_mode.get_mode()
    target = "local" if not enabled else (current if current != "local" else "free_cloud")
    res = srv.apply_power_mode(target)
    payload = dict(res["internet_state"])
    payload["power_mode"] = res["mode"]
    if res.get("sync_errors"):
        payload["sync_errors"] = res["sync_errors"]
    h._json(200, payload)
    return


def _post_power_mode(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/power/mode."""
    try:
        h._json(200, srv.apply_power_mode(str(body.get("mode") or "")))
    except srv.power_mode.PowerModeError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
    return


def _post_power_quote(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/power/quote."""
    try:
        q = srv.power_mode.quote(str(body.get("action") or ""), body.get("qty") or 1)
    except srv.power_mode.PowerModeError as exc:
        h._json(403, {"ok": False, "error": str(exc), "mode": srv.power_mode.get_mode()})
        return
    h._json(200, {"ok": True, "quote": q})
    return


def _post_power_confirm(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/power/confirm."""
    try:
        confirmed = srv.power_mode.confirm(str(body.get("quote_id") or ""))
    except srv.power_mode.PowerModeError as exc:
        h._json(403, {"ok": False, "error": str(exc)})
        return
    ids = srv.open_paid_window(confirmed)
    srv.power_mode.attach_approvals(confirmed["paid_token"], ids)
    h._json(200, {"ok": True, "paid_token": confirmed["paid_token"], "action": confirmed["action"],
                  "window_min": confirmed["window_min"], "total_usd": confirmed["total_usd"],
                  "hosts_opened": len(ids)})
    return


def _post_research_solve(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/research/solve."""
    _load_user_env_into_os()
    try:
        res = solve_problem(
            str(body.get("question") or ""),
            num_results=int(body.get("num_results") or 6),
            pages_to_read=int(body.get("pages_to_read") or 5),
            save_report=bool(body.get("save_report", True)),
        )
    except (ResearchAgentError, SecretLeakError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_research_analyze(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/research/analyze."""
    _load_user_env_into_os()
    try:
        res = analyze_topic(
            str(body.get("query") or ""),
            num_results=int(body.get("num_results") or 6),
            inspect_github=bool(body.get("inspect_github", True)),
            save_report=bool(body.get("save_report", False)),
        )
    except (ResearchAgentError, SecretLeakError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_critique(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/critique."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        report = critique_deck(deck, lang=str(body.get("lang") or ""))
    except IdeaEngineError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, report)
    return


def _post_critique_autofix(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/critique/autofix."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        fixed, changes = auto_fix_deck(deck)
        deck_path.write_text(json.dumps(fixed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (IdeaEngineError, DeckValidationError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "slug": slug, "changes": changes, "critique": critique_deck(fixed)})
    return


def _post_doctor(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/doctor."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        from deck_doctor import load_and_diagnose

        report = load_and_diagnose(deck_path, overwrite=bool(body.get("overwrite", False)))
    except Exception as exc:  # noqa: BLE001 — surface doctor failures honestly
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, {"ok": bool(report.get("ok")), "slug": slug, **report})
    return


def _post_claim_audit(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/claim-audit."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    repo_raw = str(body.get("repo") or "").strip()
    if not repo_raw:
        h._json(400, {"ok": False, "error": "repo path is required"})
        return
    repo_path = Path(repo_raw)
    if not repo_path.is_absolute():
        repo_path = (ROOT / repo_path).resolve()
    if not repo_path.is_dir():
        h._json(400, {"ok": False, "error": f"repo is not a directory: {repo_path}"})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        from claim_audit import audit_deck

        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        report = audit_deck(deck, repo_root=repo_path)
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, {"ok": bool(report.get("ok")), "slug": slug, "repo": str(repo_path), **report})
    return


def _post_translate_deck(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/translate-deck."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    target_lang = str(body.get("target_lang") or "").strip().lower()
    write = bool(body.get("write", False))
    overwrite = bool(body.get("overwrite", False))
    offline_only = bool(body.get("offline_only", False))
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        from translate_deck import SUPPORTED_TARGET_LANGS, DeckTranslationError, translate_deck

        if target_lang not in SUPPORTED_TARGET_LANGS:
            h._json(
                400,
                {"ok": False, "error": f"target_lang must be one of {sorted(SUPPORTED_TARGET_LANGS)}"},
            )
            return
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        translated = translate_deck(deck, target_lang=target_lang, offline_only=offline_only)
        out_slug = str(translated.get("slug") or f"{slug}-{target_lang}")
        out_path = DECKS_DIR / f"{out_slug}.json"
        written = False
        if write:
            if out_path.is_file() and not overwrite:
                h._json(409, {"ok": False, "error": f"exists: {out_path.name}; pass overwrite=true"})
                return
            validate_deck(translated)
            out_path.write_text(json.dumps(translated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            written = True
    except (DeckTranslationError, DeckValidationError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(
        200,
        {
            "ok": True,
            "written": written,
            "source_slug": slug,
            "slug": out_slug,
            "target_lang": target_lang,
            "slides": len(translated.get("slides") or []),
            "path": str(out_path.relative_to(ROOT)).replace("\\", "/") if written else "",
        },
    )
    return


def _post_brands_apply(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/brands/apply."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    kit_id = str(body.get("brand_kit") or body.get("kit_id") or "").strip()
    if not kit_id:
        h._json(400, {"ok": False, "error": "brand_kit is required"})
        return
    write = bool(body.get("write", False))
    override_existing = bool(body.get("override_existing", False))
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        from brand_kits import BrandKitError, apply_brand_kit

        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        updated, changes = apply_brand_kit(deck, kit_id, override_existing=override_existing)
        validate_deck(updated)
        written = False
        if write:
            deck_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            written = True
    except (BrandKitError, DeckValidationError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "written": written, "slug": slug, "brand_kit": kit_id, "changes": changes})
    return


def _post_apply_preset(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/apply-preset."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    preset_id = str(body.get("preset") or "").strip()
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        updated = apply_director_preset(deck, preset_id, override_existing=True)
        validate_deck(updated)
        deck_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (DirectorPresetError, DeckValidationError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "slug": slug, "preset": preset_id})
    return


def _post_thumbnail(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/thumbnail."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        props = build_thumbnail_props(
            deck=deck,
            accent_badge=str(body.get("badge") or ""),
        )
        out_png = OUT_DIR / f"{slug}_cover.png"
        res = render_thumbnail(out_png, props, dry_run=False)
    except ThumbnailError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_video_pack_plan(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/video-pack/plan."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        plan = plan_video_pack(
            deck_path,
            include_short=bool(body.get("include_short", True)),
            include_thumbnail=bool(body.get("include_thumbnail", True)),
            translate_to=str(body.get("translate_to") or ""),
            preset=str(body.get("preset") or ""),
        )
    except (VideoPackError, DirectorPresetError, DeckValidationError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, plan)
    return


def _post_video_pack_build(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/video-pack/build."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    # Fail-closed: video_pack renders master with --require-storyboard, so check the gate up front.
    try:
        sb_status = gate_status(slug)
    except StoryboardGateError as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    if not sb_status["can_master"]:
        h._json(409, {"ok": False, "error": f"Video Pack заблокирован: {sb_status['reason']}", "storyboard": sb_status})
        return
    # Never replace existing MP4s implicitly: overwrite only on explicit opt-in.
    cmd = [
        sys.executable,
        str(SCRIPTS / "video_pack.py"),
        *pack_cli_args(
            deck_path,
            include_short=bool(body.get("include_short", True)),
            include_thumbnail=bool(body.get("include_thumbnail", True)),
            translate_to=str(body.get("translate_to") or "").strip(),
            overwrite=body.get("overwrite") is True,
        ),
    ]
    if not srv.JOBS.start("video_pack", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт сборка. Дождись окончания в «Логах»."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "video_pack"})
    return


def _post_save_deck(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/save-deck."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    if "theme" in body and body["theme"] in ALLOWED_THEMES:
        deck["theme"] = body["theme"]
    if "aspect" in body and body["aspect"] in ASPECT_DIMS:
        # A format change rewrites the master's dimensions. Refuse unless explicitly confirmed, and
        # refuse before writing anything, so a stale console selector cannot silently re-aspect a deck.
        old_aspect = str(deck.get("aspect") or "16:9")
        if body["aspect"] != old_aspect and not bool(body.get("confirm_aspect_change")):
            h._json(409, {
                "ok": False,
                "error": f"Смена формата {old_aspect} → {body['aspect']} не подтверждена. "
                         "Сохранение отменено, файл не изменён.",
            })
            return
        deck["aspect"] = body["aspect"]
        deck["width"], deck["height"] = ASPECT_DIMS[body["aspect"]]
    if "burn_captions" in body:
        deck["burn_captions"] = bool(body["burn_captions"])
    if "caption_style" in body:
        style = str(body.get("caption_style") or "").strip()
        if style not in ALLOWED_CAPTION_STYLES:
            h._json(400, {"ok": False, "error": f"Стиль субтитров {style!r} не поддерживается; допустимо: {sorted(ALLOWED_CAPTION_STYLES)}"})
            return
        deck["caption_style"] = style
    if "background_enabled" in body:
        existing_bg = deck.get("background") if isinstance(deck.get("background"), dict) else {}
        prov = str(body.get("background_provider") or existing_bg.get("provider") or "pixabay")
        deck["background"] = {
            **existing_bg,
            "enabled": bool(body["background_enabled"]),
            "provider": prov if prov in {"pexels", "pixabay"} else "pixabay",
        }
    if "music_enabled" in body:
        existing_music = deck.get("music") if isinstance(deck.get("music"), dict) else {}
        deck["music"] = {
            **existing_music,
            "enabled": bool(body["music_enabled"]),
            "volume": existing_music.get("volume", 0.12),
        }
    voice = deck.setdefault("voice", {})
    if body.get("speaker"):
        voice["speaker"] = str(body["speaker"])
    if body.get("voice_mode") in {"single", "podcast"}:
        voice["mode"] = body["voice_mode"]

    edits = body.get("slides")
    if isinstance(edits, list):
        by_id = {s.get("id"): s for s in deck.get("slides") or []}
        for ed in edits:
            target = by_id.get(ed.get("id"))
            if not target:
                continue
            if "title" in ed:
                target["title"] = str(ed["title"]).strip()
            if "subtitle" in ed:
                target["subtitle"] = str(ed["subtitle"]).strip()
            if "background_query" in ed:
                bq = str(ed["background_query"] or "").strip()
                if bq:
                    target["background_query"] = bq
                else:
                    target.pop("background_query", None)
            if "voice_text" in ed:
                vt = str(ed["voice_text"]).strip()
                if vt:
                    target["voice_text"] = vt
                    target["voice_ssml"] = voice_ssml(vt, rate=voice.get("rate", "95%"))
            if isinstance(ed.get("bullets"), list) and "bullets" in target:
                for i, b_ed in enumerate(ed["bullets"]):
                    if i < len(target["bullets"]):
                        target["bullets"][i]["title"] = str(b_ed.get("title", "")).strip()
                        target["bullets"][i]["desc"] = str(b_ed.get("desc", "")).strip()
            if isinstance(ed.get("kpis"), list) and target.get("type") == "kpi":
                kpis_new = []
                for k_ed in ed["kpis"]:
                    value = str(k_ed.get("value", "")).strip()
                    label = str(k_ed.get("label", "")).strip()
                    if not (1 <= len(value) <= 12) or not label:
                        h._json(400, {"ok": False, "error": f"Slide {target.get('id')}: kpi value must be 1..12 chars and label required"})
                        return
                    kpis_new.append({"value": value, "label": label})
                target["kpis"] = kpis_new

    try:
        validate_deck(deck)
    except DeckValidationError as exc:
        h._json(400, {"ok": False, "error": f"Валидация не прошла: {exc}"})
        return
    deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2), encoding="utf-8")

    if body.get("render", True):
        # Saving edits changes the deck, which invalidates any storyboard approval:
        # the save path builds a DRAFT only. Master MP4 needs a new approval (/api/render).
        cmd = [sys.executable, str(SCRIPTS / "build_deck.py"), str(deck_path), "--render", "--draft"]
        if not srv.JOBS.start("save-render", slug, cmd):
            h._json(409, {"ok": False, "error": "Сохранено, но уже идёт другая сборка."})
            return
        h._json(202, {"ok": True, "slug": slug, "step": "save-render"})
        return
    h._json(200, {"ok": True, "slug": slug, "saved": True})
    return


def _post_render(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/render."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    speaker = str(body.get("speaker") or "").strip()
    if speaker:
        if speaker not in ALLOWED_SPEAKERS:
            h._json(400, {"ok": False, "error": f"Неизвестный голос: {speaker}"})
            return
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        deck.setdefault("voice", {})["speaker"] = speaker
        try:
            validate_deck(deck)
        except DeckValidationError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2), encoding="utf-8")

    is_draft = bool(body.get("draft"))
    cmd = [sys.executable, str(SCRIPTS / "build_deck.py"), str(deck_path), "--render"]
    if is_draft:
        cmd.append("--draft")
    elif str(body.get("only_slide") or "").strip():
        h._json(400, {"ok": False, "error": "Мастер-сборка по одному слайду не допускается: для проверки собери черновик"})
        return
    else:
        # Fail-closed: master MP4 only for a storyboard-approved deck + draft (build_deck re-checks).
        try:
            sb_status = gate_status(slug)
        except StoryboardGateError as exc:
            h._json(409, {"ok": False, "error": str(exc)})
            return
        if not sb_status["can_master"]:
            h._json(409, {"ok": False, "error": f"Мастер заблокирован: {sb_status['reason']}", "storyboard": sb_status})
            return
        cmd.append("--require-storyboard")
    only_slide = str(body.get("only_slide") or "").strip()
    if only_slide:
        if not re.match(r"^[A-Za-z0-9_-]+$", only_slide):
            h._json(400, {"ok": False, "error": "Invalid only_slide id"})
            return
        cmd += ["--only-slide", only_slide]
    if body.get("offline_only"):
        cmd.append("--offline-only")
    if body.get("real_media"):
        if body.get("offline_only"):
            h._json(400, {"ok": False, "error": "--real-media refused under offline_only"})
            return
        cmd.append("--real-media")
        src = str(body.get("real_media_source") or "all").strip().lower()
        if src:
            cmd += ["--real-media-source", src]
        if body.get("real_media_count") is not None:
            try:
                cnt = int(body["real_media_count"])
            except (TypeError, ValueError):
                h._json(400, {"ok": False, "error": "real_media_count must be int"})
                return
            if not (1 <= cnt <= 24):
                h._json(400, {"ok": False, "error": "real_media_count must be in 1..24"})
                return
            cmd += ["--real-media-count", str(cnt)]
        if body.get("multi_agent") or body.get("consensus") or body.get("real_media_consensus"):
            cmd.append("--consensus")
    elif body.get("multi_agent") or body.get("consensus"):
        h._json(
            400,
            {
                "ok": False,
                "error": "multi_agent/consensus on /api/render requires real_media=true "
                "(Idea Engine has its own multi_agent flag)",
            },
        )
        return
    quality = str(body.get("quality") or "standard").strip().lower()
    if quality not in ("standard", "high", "uhd"):
        h._json(400, {"ok": False, "error": "quality must be 'standard', 'high', or 'uhd'"})
        return
    if quality == "uhd":
        cmd.append("--uhd")
    elif quality == "high":
        # build_deck refuses --hq with --no-sharpen/--legacy-reencode; the console sends neither.
        cmd.append("--hq")
    if body.get("crf") is not None:
        try:
            crf_val = int(body["crf"])
        except (TypeError, ValueError):
            h._json(400, {"ok": False, "error": "Invalid crf integer"})
            return
        if not (14 <= crf_val <= 32):
            h._json(400, {"ok": False, "error": "crf must be in [14, 32]"})
            return
        cmd += ["--crf", str(crf_val)]
    hw_accel = str(body.get("hw_accel") or "auto").strip().lower()
    if hw_accel not in ("auto", "qsv", "cpu"):
        h._json(400, {"ok": False, "error": "hw_accel must be 'auto', 'qsv', or 'cpu'"})
        return
    cmd += ["--hw-accel", hw_accel]
    if not srv.JOBS.start("render", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "render", "only_slide": only_slide or None, "draft": is_draft,
                  "quality": quality})
    return


def _post_storyboard_build(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/storyboard/build."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    try:
        sb_status = gate_status(slug)
    except StoryboardGateError as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    if not sb_status["draft_fresh"]:
        h._json(409, {"ok": False, "error": f"Нельзя собрать раскадровку: {sb_status['reason']}", "storyboard": sb_status})
        return
    cmd = [sys.executable, str(SCRIPTS / "storyboard_gate.py"), "build", slug]
    if not srv.JOBS.start("storyboard", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "storyboard"})
    return


def _post_storyboard_decision(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/storyboard/approve, /api/storyboard/revoke."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    try:
        sb_status = sb_approve(slug) if path.endswith("/approve") else sb_revoke(slug)
    except StoryboardGateError as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "status": sb_status})
    return


def _post_pronunciation(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/pronunciation."""
    from ru_speech import get_latin_ru, save_pronunciation_overrides  # noqa: E402

    raw = body.get("overrides")
    if not isinstance(raw, dict):
        h._json(400, {"ok": False, "error": "Expected JSON object 'overrides'"})
        return
    save_pronunciation_overrides({str(k): str(v) for k, v in raw.items()})
    h._json(200, {"ok": True, "overrides": raw, "total_entries": len(get_latin_ru())})
    return


def _post_cutdown(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cutdown."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    src_deck = DECKS_DIR / f"{slug}.json"
    if not src_deck.is_file():
        h._json(404, {"ok": False, "error": f"Deck not found: {slug}"})
        return
    from make_cutdown import build_short_cutdown  # noqa: E402

    try:
        deck_data = json.loads(src_deck.read_text(encoding="utf-8"))
        short = build_short_cutdown(deck_data, max_slides=int(body.get("max_slides") or 4))
        out_p = DECKS_DIR / f"{short['slug']}.json"
        out_p.write_text(json.dumps(short, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "slug": short["slug"], "slides": len(short["slides"]), "aspect": short["aspect"]})
    return


def _post_qa(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/qa."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    mp4 = OUT_DIR / f"{slug}.mp4"
    if not mp4.is_file():
        h._json(404, {"ok": False, "error": f"MP4 not found: out/{slug}.mp4"})
        return
    from media_qa import run_media_qa  # noqa: E402

    qa_quality = str(body.get("quality") or "").strip().lower() or None
    if qa_quality is not None and qa_quality not in ("standard", "high", "uhd"):
        h._json(400, {"ok": False, "error": "quality must be 'standard', 'high', or 'uhd'"})
        return
    resolved_path = ROOT / "work" / "deck_resolved.json"
    resolved = None
    if resolved_path.is_file():
        try:
            resolved = json.loads(resolved_path.read_text(encoding="utf-8"))
            if str(resolved.get("slug") or "") != slug:
                resolved = None
        except (OSError, json.JSONDecodeError):
            resolved = None
    try:
        rep = run_media_qa(
            mp4,
            resolved=resolved,
            expect_loudnorm=bool(body.get("expect_loudnorm", True)),
            quality=qa_quality,
        )
    except Exception as exc:
        h._json(500, {"ok": False, "error": str(exc)})
        return
    h._json(200 if rep["ok"] else 422, rep)
    return


def _post_github_release(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/github-release."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    mp4 = OUT_DIR / f"{slug}.mp4"
    if not mp4.is_file():
        h._json(404, {"ok": False, "error": f"MP4 not found: out/{slug}.mp4"})
        return
    cmd = [sys.executable, str(SCRIPTS / "github_release_uploader.py"), "--mp4", str(mp4)]
    repo = str(body.get("repo") or "").strip()
    tag = str(body.get("tag") or "").strip()
    if repo:
        cmd += ["--repo", repo]
    if tag:
        cmd += ["--tag", tag]
    if body.get("dry_run", True):
        cmd.append("--dry-run")
    if not srv.JOBS.start("github-release", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая задача. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "github-release", "dry_run": bool(body.get("dry_run", True))})
    return


def _post_bootstrap(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/bootstrap."""
    status = bootstrap_environment(start_ollama=True)
    h._json(200, {"ok": True, "system": status, "provider": provider_info()})
    return


def _post_tiktok_refresh(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/tiktok/refresh."""
    res = tiktok_refresh(persist=True)
    h._json(200 if res.get("ok") else 400, {**res, "tiktok": tiktok_status()})
    return


def _post_tiktok_recheck(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/tiktok/recheck."""
    # Re-query uploads TikTok accepted but has not confirmed yet (audit log). Runs as a job.
    cmd = [sys.executable, str(SCRIPTS / "tiktok_uploader.py"), "--recheck-pending", "--verify-wait-sec", "120"]
    if not srv.JOBS.start("tiktok_recheck", "", cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая задача. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "step": "tiktok_recheck"})
    return


def _post_tiktok_upload(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/tiktok/upload."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    mp4 = OUT_DIR / f"{slug}.mp4"
    if not mp4.is_file():
        h._json(404, {"ok": False, "error": f"MP4 не найден: out/{slug}.mp4"})
        return
    # Fail-closed: if this slug has a deck, refuse upload unless storyboard is approved for current deck.
    # Merged videos from Tab 03 have no decks/<slug>.json and remain uploadable.
    if (DECKS_DIR / f"{slug}.json").is_file():
        # Fail-closed: any uploaded asset in the deck without a licence blocks publishing.
        try:
            deck_obj = json.loads((DECKS_DIR / f"{slug}.json").read_text(encoding="utf-8"))
            unlicensed = unlicensed_deck_assets(slug, deck_obj)
        except (OSError, json.JSONDecodeError, AssetStoreError) as exc:
            h._json(409, {"ok": False, "error": f"Проверка лицензий не пройдена: {exc}"})
            return
        if unlicensed:
            h._json(
                409,
                {
                    "ok": False,
                    "error": (
                        "Отправка в TikTok заблокирована: у ассетов не указана лицензия. "
                        "Откройте инспектор ассета, выберите лицензию (CC0, own, PDM, CC BY…) и сохраните: "
                        + ", ".join(unlicensed)
                    ),
                    "unlicensed": unlicensed,
                },
            )
            return
        try:
            sb_status = gate_status(slug)
        except StoryboardGateError as exc:
            h._json(409, {"ok": False, "error": str(exc)})
            return
        if not sb_status["can_master"]:
            h._json(
                409,
                {
                    "ok": False,
                    "error": f"Отправка в TikTok заблокирована: {sb_status['reason']}",
                    "storyboard": sb_status,
                },
            )
            return
    mode = str(body.get("mode") or "inbox").strip().lower()
    if mode not in {"inbox", "direct"}:
        mode = "inbox"
    caption = str(body.get("caption") or "").strip()[:2200]
    dry_run = bool(body.get("dry_run", False))
    cmd = [
        sys.executable,
        str(SCRIPTS / "tiktok_uploader.py"),
        "--mp4", str(mp4),
        "--mode", mode,
    ]
    if caption:
        cmd += ["--caption", caption]
    if dry_run:
        cmd.append("--dry-run")
    if not srv.JOBS.start("tiktok", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая задача. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "tiktok", "mode": mode})
    return


def _post_merge(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/merge."""
    try:
        out_slug = _valid_slug(str(body.get("out_slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    raw_clips = body.get("clips")
    if not isinstance(raw_clips, list) or len(raw_clips) < 2:
        h._json(400, {"ok": False, "error": "Выбери минимум 2 видео для склейки."})
        return
    clips: list[str] = []
    for c in raw_clips:
        try:
            cs = _valid_slug(str(c))
        except ValueError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        if not (OUT_DIR / f"{cs}.mp4").is_file():
            h._json(404, {"ok": False, "error": f"Видео не найдено: out/{cs}.mp4"})
            return
        clips.append(cs)
    cmd = [sys.executable, str(SCRIPTS / "merge_videos.py"), "--out", out_slug, *clips]
    if not srv.JOBS.start("merge", out_slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": out_slug, "step": "merge"})
    return


def _post_batch_factory(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/batch-factory."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_file = DECKS_DIR / f"{slug}.json"
    if not deck_file.is_file():
        h._json(404, {"ok": False, "error": f"Дека не найдена: decks/{slug}.json"})
        return
    raw_langs = body.get("langs")
    langs = [str(x).strip().lower() for x in raw_langs if str(x).strip()] if isinstance(raw_langs, list) else None
    try:
        res = run_batch_factory(
            deck_file,
            langs=langs,
            include_short=bool(body.get("include_short", True)),
            include_otio=bool(body.get("include_otio", True)),
            include_thumbnails=bool(body.get("include_thumbnails", True)),
            translate=bool(body.get("translate", False)),
            offline_only=bool(body.get("offline_only", False)),
            render=False,
            dry_run=bool(body.get("dry_run", True)),
            decks_dir=DECKS_DIR,
        )
    except BatchFactoryError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_reframe_render(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/reframe/render."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
        start = float(body.get("start"))
        duration = float(body.get("duration"))
        focus_x = float(body.get("focus_x", 0.5))
        track = bool(body.get("track", False))
    except (TypeError, ValueError) as exc:
        h._json(400, {"ok": False, "error": f"invalid reframe parameters: {exc}"})
        return
    try:
        from reframe_viral import ReframeError, reframe_to_vertical
        src = OUT_DIR / f"{slug}.mp4"
        res = reframe_to_vertical(src, start=start, duration=duration, focus_x=focus_x, track=track)
    except ReframeError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_music_fetch(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/music/fetch."""
    try:
        from music_hub import MusicHubError, fetch_music_track
        res = fetch_music_track(
            str(body.get("asset_url") or ""),
            filename=str(body.get("filename") or ""),
            source=str(body.get("source") or "freepd"),
            license_name=str(body.get("license") or "CC0-1.0"),
            creator=str(body.get("creator") or ""),
            title=str(body.get("title") or ""),
        )
    except (MusicHubError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_real_media_run(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/real-media/run."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    if body.get("offline_only"):
        h._json(400, {"ok": False, "error": "real-media refused under offline_only"})
        return
    try:
        from real_media_sourcing import RealMediaError, apply_real_media_to_deck

        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        source = str(body.get("source") or "all").strip().lower()
        count = int(body.get("count") or 24)
        if not (1 <= count <= 24):
            raise ValueError("count must be in 1..24")
        consensus = bool(
            body.get("consensus") or body.get("multi_agent") or body.get("real_media_consensus")
        )
        result = apply_real_media_to_deck(
            deck, source=source, count=count, consensus=consensus
        )
        validate_deck(result["deck"], check_assets=True)
        if not body.get("dry_run"):
            deck_path.write_text(
                json.dumps(result["deck"], ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        h._json(
            200,
            {
                "ok": True,
                "slug": slug,
                "wired": result["wired"],
                "scenes": [
                    {
                        "id": s["id"],
                        "file": (s.get("asset") or {}).get("file"),
                        "title": (s.get("asset") or {}).get("title"),
                        "source": (s.get("asset") or {}).get("source"),
                        "reason": s.get("reason"),
                        "alternates": [
                            {"file": a.get("file"), "title": a.get("title"), "source": a.get("source")}
                            for a in (s.get("alternates") or [])
                        ],
                    }
                    for s in result["scenes"]
                ],
                "written": not bool(body.get("dry_run")),
            },
        )
    except (RealMediaError, DeckValidationError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    return


def _post_real_media_override(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/real-media/override."""
    """Replace a slide's primary real-media pick with alternate index from last run scenes payload."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
        slide_id = str(body.get("slide_id") or "").strip()
        alt_index = int(body.get("alt_index"))
    except (ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": f"bad override args: {exc}"})
        return
    deck_path = DECKS_DIR / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    scenes = body.get("scenes")
    if not isinstance(scenes, list):
        h._json(400, {"ok": False, "error": "scenes from last /api/real-media/run required"})
        return
    scene = next((s for s in scenes if isinstance(s, dict) and s.get("id") == slide_id), None)
    if scene is None:
        h._json(404, {"ok": False, "error": f"slide {slide_id} not in scenes"})
        return
    alts = list(scene.get("alternates") or [])
    primary = {"file": scene.get("file"), "title": scene.get("title"), "source": scene.get("source")}
    choices = [primary] + alts
    if alt_index < 0 or alt_index >= len(choices) or not choices[alt_index].get("file"):
        h._json(400, {"ok": False, "error": f"alt_index out of range 0..{len(choices)-1}"})
        return
    pick = choices[alt_index]
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        slide = next((s for s in deck.get("slides") or [] if s.get("id") == slide_id), None)
        if slide is None:
            raise ValueError(f"slide {slide_id} missing in deck")
        st = slide.get("type")
        if st == "cinema_clip":
            slide.setdefault("cinema", {})["src"] = pick["file"]
            slide.pop("background_query", None)
        elif st == "broll_cinematic":
            slide.setdefault("broll", {})["image"] = pick["file"]
            slide.pop("background_query", None)
        else:
            raise ValueError(f"slide type {st!r} not eligible")
        validate_deck(deck, check_assets=True)
        deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        h._json(200, {"ok": True, "slug": slug, "slide_id": slide_id, "file": pick["file"], "alt_index": alt_index})
    except (DeckValidationError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    return


def _post_media_insert_slide(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/media/insert-slide."""
    try:
        from media_hub_insert import MediaInsertError, insert_media_into_slide
        res = insert_media_into_slide(
            slug=str(body.get("slug") or ""),
            slide_id=str(body.get("slide_id") or "").strip(),
            slide_index=int(body["slide_index"]) if body.get("slide_index") is not None else None,
            asset_url=str(body.get("asset_url") or "").strip(),
            local_path=str(body.get("local_path") or "").strip(),
            kind_hint=str(body.get("kind") or "image").strip().lower(),
            title=str(body.get("title") or "").strip(),
            creator=str(body.get("creator") or "").strip(),
            license_name=str(body.get("license") or "").strip(),
            source=str(body.get("source") or "").strip(),
            page_url=str(body.get("page_url") or "").strip(),
        )
    except (MediaInsertError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_polyhaven_fetch(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/polyhaven/fetch."""
    asset_id = str(body.get("id") or "").strip().lower()
    kind = str(body.get("kind") or "hdris").strip().lower()
    resolution = str(body.get("resolution") or "1k").strip().lower()
    try:
        from polyhaven_catalog import PolyHavenError, fetch_polyhaven_asset
        res = fetch_polyhaven_asset(asset_id, kind=kind, resolution=resolution)
    except PolyHavenError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_export_otio(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/export/otio."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_file = DECKS_DIR / f"{slug}.json"
    if not deck_file.is_file():
        h._json(404, {"ok": False, "error": f"Дека не найдена: decks/{slug}.json"})
        return
    try:
        from export_otio import OTIOExportError, export_otio
        res = export_otio(
            deck_file,
            overwrite=True,
            require_resolved=bool(body.get("require_resolved", False)),
            include_music=bool(body.get("include_music", True)),
            out_dir=OUT_DIR,
        )
        res["rel_path"] = f"out/{slug}.otio"
    except OTIOExportError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_export_pptx(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/export/pptx."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_file = DECKS_DIR / f"{slug}.json"
    if not deck_file.is_file():
        h._json(404, {"ok": False, "error": f"Дека не найдена: decks/{slug}.json"})
        return
    try:
        from export_pptx import PptxExportError, export_deck_pptx

        res = export_deck_pptx(
            deck_file,
            out=str(body.get("out") or "").strip() or None,
            overwrite=bool(body.get("overwrite", True)),
        )
        res["rel_path"] = f"out/{slug}.pptx"
    except PptxExportError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_import_office(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/import-office."""
    source = str(body.get("source") or "").strip()
    if not source:
        h._json(400, {"ok": False, "error": "source path required (or POST binary to /api/import-office)"})
        return
    try:
        from office_deck import OfficeDeckError, import_office_file

        res = import_office_file(
            source,
            slug=str(body.get("slug") or "").strip() or None,
            lang=str(body.get("lang") or "en").strip().lower() or "en",
            write=bool(body.get("write", True)),
            overwrite=bool(body.get("overwrite", False)),
        )
    except OfficeDeckError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, {k: v for k, v in res.items() if k != "deck"})
    return


def _post_transcript_cut(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/transcript/cut."""
    try:
        from transcript_cut import (
            TranscriptCutError,
            asr_words_from_media,
            cut_from_captions,
            extract_words_from_captions,
            plan_keep_intervals,
        )

        mode = str(body.get("mode") or "subsequence").strip().lower()
        edited = str(body.get("edited_text") or "")
        dry = bool(body.get("dry_run", True))
        src = str(body.get("src") or "").strip()
        if mode == "asr_realign":
            if not src:
                h._json(400, {"ok": False, "error": "asr_realign requires src media path"})
                return
            words = asr_words_from_media(
                src,
                model_size=str(body.get("asr_model") or "base"),
                language=str(body.get("asr_language") or "").strip() or None,
            )
            honesty = "ASR phonetic plan via faster-whisper"
        else:
            captions = body.get("captions")
            if not isinstance(captions, list):
                h._json(400, {"ok": False, "error": "subsequence mode requires captions list"})
                return
            words = extract_words_from_captions(captions)
            honesty = "subsequence deletion plan; pass dry_run=false + src/dest to cut"
        intervals = plan_keep_intervals(words, edited)
        if dry:
            h._json(
                200,
                {
                    "ok": True,
                    "dry_run": True,
                    "mode": mode,
                    "intervals": [{"start": s, "end": e} for s, e in intervals],
                    "kept_sec": round(sum(e - s for s, e in intervals), 3),
                    "honesty": honesty,
                },
            )
            return
        dest = str(body.get("dest") or "").strip()
        if not src or not dest:
            h._json(400, {"ok": False, "error": "src and dest required when dry_run=false"})
            return
        kind = str(body.get("kind") or "audio").strip().lower()
        caps = body.get("captions") if isinstance(body.get("captions"), list) else None
        res = cut_from_captions(
            caps,
            edited,
            src,
            dest,
            kind=kind,
            mode=mode,
            asr_model=str(body.get("asr_model") or "base"),
            asr_language=str(body.get("asr_language") or "").strip() or None,
        )
        h._json(200, res)
        return
    except TranscriptCutError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_qa_contact_sheet_init(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/qa/contact-sheet/init."""
    try:
        from contact_sheet_review import ContactSheetReviewError, init_from_frames

        slug = _valid_slug(str(body.get("slug") or ""))
        limit = int(body.get("limit") or 8)
        res = init_from_frames(slug, out_dir=OUT_DIR, work_dir=WORK_DIR, max_frames=limit)
        h._json(200, {k: v for k, v in res.items() if k != "review"})
        return
    except (ContactSheetReviewError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_qa_contact_sheet_pin(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/qa/contact-sheet/pin."""
    try:
        from contact_sheet_review import ContactSheetReviewError, add_pin

        slug = _valid_slug(str(body.get("slug") or ""))
        res = add_pin(
            slug,
            sec=float(body.get("sec")),
            note=str(body.get("note") or ""),
            severity=str(body.get("severity") or "info"),
            frame_file=str(body.get("frame_file") or "").strip() or None,
            work_dir=WORK_DIR,
        )
        h._json(200, res)
        return
    except (ContactSheetReviewError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_voice_trim(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/voice/trim."""
    try:
        from voice_trim import VoiceTrimError, plan_voice_trim

        script = str(body.get("script") or "")
        words = body.get("words")
        captions = body.get("captions")
        if isinstance(words, list):
            raw_words = words
        elif isinstance(captions, list):
            from transcript_cut import extract_words_from_captions

            raw_words = extract_words_from_captions(captions)
        else:
            h._json(400, {"ok": False, "error": "provide words[] or captions[]"})
            return
        extra = body.get("extra_fillers")
        extras = [str(x) for x in extra] if isinstance(extra, list) else []
        res = plan_voice_trim(script, raw_words, extra_fillers=extras)
        h._json(200, res)
        return
    except VoiceTrimError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_reframe_screen(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/reframe/screen."""
    try:
        from screen_reframe import ScreenReframeError, plan_screen_focus, reframe_screen_demo

        src = str(body.get("src") or "").strip()
        if not src:
            slug = _valid_slug(str(body.get("slug") or ""))
            src = str(OUT_DIR / f"{slug}.mp4")
        start = float(body.get("start", 0.0))
        duration = body.get("duration")
        duration_f = float(duration) if duration is not None else None
        cursor_boost = bool(body.get("cursor_boost", True))
        if bool(body.get("render", False)):
            res = reframe_screen_demo(
                src,
                body.get("out") or None,
                start=start,
                duration=duration_f,
                cursor_boost=cursor_boost,
            )
        else:
            res = plan_screen_focus(src, start=start, duration=duration_f, cursor_boost=cursor_boost)
        h._json(200, res)
        return
    except (ScreenReframeError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_shorts_semantic(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/shorts/semantic."""
    try:
        from semantic_shorts import SemanticShortsError, find_semantic_windows

        src = str(body.get("src") or "").strip()
        if not src:
            slug = _valid_slug(str(body.get("slug") or ""))
            src = str(OUT_DIR / f"{slug}.mp4")
        caps = body.get("captions")
        caps_path = str(body.get("captions_path") or "").strip() or None
        res = find_semantic_windows(
            src,
            captions=caps if isinstance(caps, list) else None,
            captions_path=caps_path,
            clip_sec=float(body.get("length") or 45),
            top_n=int(body.get("clips") or 3),
        )
        h._json(200, res)
        return
    except (SemanticShortsError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_provenance_write(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/provenance/write."""
    try:
        from c2pa_sidecar import C2PASidecarError, write_provenance_sidecar

        media = str(body.get("media") or "").strip()
        if not media:
            slug = _valid_slug(str(body.get("slug") or ""))
            media = str(OUT_DIR / f"{slug}.mp4")
        claims = body.get("claims") if isinstance(body.get("claims"), list) else []
        res = write_provenance_sidecar(
            media,
            tool=str(body.get("tool") or "dup-presenter"),
            action=str(body.get("action") or "render"),
            claims=[str(c) for c in claims],
            overwrite=bool(body.get("overwrite", False)),
        )
        h._json(200, res)
        return
    except (C2PASidecarError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_cinema_budget_release(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/budget/release."""
    try:
        from cinema_api import budget_release

        res = budget_release(
            int(body.get("cost") or 0),
            reason=str(body.get("reason") or ""),
            task_id=str(body.get("task_id") or "").strip() or None,
            confirm=bool(body.get("confirm", False)),
        )
        h._json(200, res)
        return
    except (CinemaApiError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


_RAW_POST_ROUTES: dict[str, Callable[[Any, Any, Any], None]] = {
    "/api/voice-to-deck/upload": _post_voice_to_deck_upload,
    "/api/tl/upload": _post_tl_upload,
    "/api/sequence/add-frame": _post_sequence_add_frame,
    "/api/3d/upload-glb": _post_3d_upload_glb,
    "/api/3d/import-fbx": _post_3d_import_fbx,
    "/api/3d/generate": _post_3d_generate,
    "/api/art/restyle": _post_art_restyle,
    "/api/art/upload": _post_art_upload,
    "/api/actors/import-glb": _post_actors_import_glb,
}

_JSON_POST_ROUTES: dict[str, Callable[[Any, Any, str, dict], None]] = {
    "/api/actors/promote": _post_actors_promote,
    "/api/3d/rig": _post_3d_rig,
    "/api/sequence/reorder": _post_sequence_reorder,
    "/api/sequence/remove-frame": _post_sequence_remove_frame,
    "/api/sequence/set-model": _post_sequence_set_model,
    "/api/sequence/build-slideshow": _post_sequence_build_slideshow,
    "/api/sequence/frames-to-3d": _post_sequence_frames_to_3d,
    "/api/sequence/build-stopmotion": _post_sequence_build_stopmotion,
    "/api/actors/init-starters": _post_actors_init_starters,
    "/api/actors/export-blender": _post_actors_export_blender,
    "/api/cinema-stage/save-slide": _post_cinema_stage_save_slide,
    "/api/slides/reorder": _post_slides_reorder,
    "/api/cinema/clip_edit": _post_cinema_clip_edit,
    "/api/nle/op": _post_nle,
    "/api/nle/preview": _post_nle,
    "/api/assets/upload": _post_assets_upload,
    "/api/assets/meta": _post_assets_meta,
    "/api/browse-projects": _post_browse_projects,
    "/api/pick-folder": _post_pick_folder,
    "/api/generate": _post_generate,
    "/api/feedback": _post_feedback,
    "/api/import-md": _post_import_md,
    "/api/ideas": _post_ideas,
    "/api/ideas/to-deck": _post_ideas_to_deck,
    "/api/cinema/prompts": _post_cinema_prompts,
    "/api/cinema/generate": _post_cinema_generate,
    "/api/cinema/batch": _post_cinema_batch,
    "/api/avatar/status": _post_avatar_status,
    "/api/upscale/status": _post_upscale_status,
    "/api/avatar/generate": _post_avatar_generate,
    "/api/transcript/retime": _post_transcript_retime,
    "/api/broll/search": _post_broll_search,
    "/api/art/stock-search": _post_art_stock_search,
    "/api/art/import-url": _post_art_import_url,
    "/api/art/smart": _post_art_smart,
    "/api/art/edit": _post_art_edit,
    "/api/art/save": _post_art_save,
    "/api/art/delete": _post_art_delete,
    "/api/art/compose": _post_art_compose,
    "/api/art/upscale": _post_art_upscale,
    "/api/scorm/pack": _post_scorm_pack,
    "/api/cinema/oneshot": _post_cinema_oneshot,
    "/api/workspace/list": _post_workspace_list,
    "/api/workspace/find": _post_workspace_find,
    "/api/workspace/read": _post_workspace_read,
    "/api/workspace/mkdir": _post_workspace_mkdir,
    "/api/internet": _post_internet,
    "/api/power/mode": _post_power_mode,
    "/api/power/quote": _post_power_quote,
    "/api/power/confirm": _post_power_confirm,
    "/api/research/solve": _post_research_solve,
    "/api/research/analyze": _post_research_analyze,
    "/api/critique": _post_critique,
    "/api/critique/autofix": _post_critique_autofix,
    "/api/doctor": _post_doctor,
    "/api/claim-audit": _post_claim_audit,
    "/api/translate-deck": _post_translate_deck,
    "/api/brands/apply": _post_brands_apply,
    "/api/apply-preset": _post_apply_preset,
    "/api/thumbnail": _post_thumbnail,
    "/api/video-pack/plan": _post_video_pack_plan,
    "/api/video-pack/build": _post_video_pack_build,
    "/api/save-deck": _post_save_deck,
    "/api/render": _post_render,
    "/api/storyboard/build": _post_storyboard_build,
    "/api/storyboard/approve": _post_storyboard_decision,
    "/api/storyboard/revoke": _post_storyboard_decision,
    "/api/pronunciation": _post_pronunciation,
    "/api/cutdown": _post_cutdown,
    "/api/qa": _post_qa,
    "/api/github-release": _post_github_release,
    "/api/bootstrap": _post_bootstrap,
    "/api/tiktok/refresh": _post_tiktok_refresh,
    "/api/tiktok/recheck": _post_tiktok_recheck,
    "/api/tiktok/upload": _post_tiktok_upload,
    "/api/merge": _post_merge,
    "/api/batch-factory": _post_batch_factory,
    "/api/reframe/render": _post_reframe_render,
    "/api/music/fetch": _post_music_fetch,
    "/api/real-media/run": _post_real_media_run,
    "/api/real-media/override": _post_real_media_override,
    "/api/media/insert-slide": _post_media_insert_slide,
    "/api/polyhaven/fetch": _post_polyhaven_fetch,
    "/api/export/otio": _post_export_otio,
    "/api/export/pptx": _post_export_pptx,
    "/api/import-office": _post_import_office,
    "/api/transcript/cut": _post_transcript_cut,
    "/api/qa/contact-sheet/init": _post_qa_contact_sheet_init,
    "/api/qa/contact-sheet/pin": _post_qa_contact_sheet_pin,
    "/api/voice/trim": _post_voice_trim,
    "/api/reframe/screen": _post_reframe_screen,
    "/api/shorts/semantic": _post_shorts_semantic,
    "/api/provenance/write": _post_provenance_write,
    "/api/cinema/budget/release": _post_cinema_budget_release,
}


def dispatch_post(h: Any, srv: Any) -> None:
    """Handle all POST API routes for ConsoleHandler.

    Raw-body uploads are matched before the JSON body is read; every other route gets the parsed JSON body.
    """
    parsed = urlparse(h.path)
    path = parsed.path

    if path == "/api/import-office" and "application/json" not in (h.headers.get("Content-Type") or "").lower():
        _post_import_office_binary(h, srv, parsed)
        return
    if path == "/api/assets/upload" and "application/json" not in (h.headers.get("Content-Type") or "").lower():
        _post_assets_upload_binary(h, srv, parsed)
        return
    raw_handler = _RAW_POST_ROUTES.get(path)
    if raw_handler is not None:
        raw_handler(h, srv, parsed)
        return

    try:
        body = h._read_json()
    except json.JSONDecodeError as exc:
        h._json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
        return

    handler = _JSON_POST_ROUTES.get(path)
    if handler is None and path.startswith("/api/tl/"):
        handler = _post_timeline
    if handler is None:
        h._json(404, {"ok": False, "error": "Not found"})
        return
    handler(h, srv, path, body)
