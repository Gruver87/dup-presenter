"""3D generation, sequence-studio, actor and avatar routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); this module owns no mutable global state.
"""

from __future__ import annotations



import os
import sys
from pathlib import Path
from typing import Any
from typing import Callable
from urllib.parse import parse_qs



_SCRIPTS_DIR = Path(__file__).resolve().parent

if str(_SCRIPTS_DIR) not in sys.path:

    sys.path.insert(0, str(_SCRIPTS_DIR))



from console_context import ConsoleCtx, _paid_required  # noqa: E402

from actor_catalog import (  # noqa: E402
    ActorCatalogError,
    list_catalog_with_status as actors_catalog_list,
    ensure_starter_assets as actors_ensure_starters,
    promote_studio_model as actors_promote_model,
)
from blender_stage_export import (  # noqa: E402
    BlenderExportError,
    BlenderNotFoundError,
    export_blender_stage as export_blender_stage_scene,
)
from console_system import _valid_slug  # noqa: E402
from secret_guard import SecretLeakError  # noqa: E402
from sequence_studio import (  # noqa: E402
    SequenceError,
    build_slideshow as seq_build_slideshow,
    build_stopmotion as seq_build_stopmotion,
    convert_frames_to_models as seq_frames_to_3d,
    remove_frame as seq_remove_frame,
    reorder_frames as seq_reorder_frames,
    set_frame_model as seq_set_frame_model,
)
from studio_3d import (  # noqa: E402
    MAX_IMG_BYTES,
    Studio3DError,
    generate_glb as studio_3d_generate,
    rig_glb_via_tripo as studio_3d_rig,
)

def _post_3d_generate(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/3d/generate."""
    ctx.load_user_env_into_os()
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


def _post_3d_rig(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/3d/rig."""
    ctx.load_user_env_into_os()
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


def _post_sequence_reorder(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/reorder."""
    try:
        manifest = seq_reorder_frames(str(body.get("slug") or ""), list(body.get("order") or []))
    except SequenceError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "sequence": manifest})
    return


def _post_sequence_remove_frame(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/remove-frame."""
    try:
        manifest = seq_remove_frame(str(body.get("slug") or ""), str(body.get("file") or ""))
    except SequenceError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "sequence": manifest})
    return


def _post_sequence_set_model(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/set-model."""
    try:
        manifest = seq_set_frame_model(str(body.get("slug") or ""), str(body.get("file") or ""), str(body.get("model") or ""))
    except SequenceError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "sequence": manifest})
    return


def _post_sequence_build_slideshow(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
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


def _post_sequence_frames_to_3d(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/sequence/frames-to-3d."""
    ctx.load_user_env_into_os()
    try:
        res = seq_frames_to_3d(str(body.get("slug") or ""))
    except SequenceError as exc:
        status = 503 if "не настроен" in str(exc) else 502
        h._json(status, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_sequence_build_stopmotion(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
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


def _post_actors_promote(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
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


def _post_actors_init_starters(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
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


def _post_actors_export_blender(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/actors/export-blender."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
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
    blender_root = (ctx.work_dir / "blender").resolve()
    out_p = Path(res["out_media"]).resolve()
    if res.get("rendered") and blender_root in out_p.parents:
        rel_b = out_p.relative_to(blender_root).as_posix()
        res["preview_url"] = f"/work/blender/{rel_b}"
    m_info = res.get("master")
    if isinstance(m_info, dict) and m_info.get("master_mp4"):
        mp = Path(m_info["master_mp4"]).resolve()
        if ctx.out_dir.resolve() in mp.parents:
            res["master_url"] = f"/video/{mp.name}"
    h._json(200, res)
    return


def _post_avatar_status(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/avatar/status."""
    ctx.load_user_env_into_os()
    try:
        from avatar_adapter import avatar_status

        h._json(200, avatar_status())
    except Exception as exc:  # noqa: BLE001 — status must never 500 opaque
        h._json(500, {"ok": False, "error": str(exc)})
    return


def _post_avatar_generate(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/avatar/generate."""
    ctx.load_user_env_into_os()
    try:
        from avatar_adapter import AvatarAdapterError, generate_avatar_clip

        provider = str(body.get("provider") or "").strip().lower()
        script = str(body.get("script") or "").strip()
        avatar_id = str(body.get("avatar_id") or "").strip()
        slug = _valid_slug(str(body.get("slug") or "avatar-clip"))
        if not provider:
            h._json(400, {"ok": False, "error": "provider is required (opt-in; never default)"})
            return
        out = ctx.root / "public" / "cinema" / "avatars" / f"{slug}.mp4"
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


def _post_upscale_status(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/upscale/status."""
    try:
        from cloud_upscale import upscale_status

        h._json(200, upscale_status())
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": str(exc)})
    return


def _post_polyhaven_fetch(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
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

ROUTES_RAW: dict[str, Callable[[Any, Any, Any], None]] = {
    "/api/3d/generate": _post_3d_generate,
}

ROUTES_JSON: dict[str, Callable[[Any, Any, str, dict], None]] = {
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
    "/api/avatar/status": _post_avatar_status,
    "/api/upscale/status": _post_upscale_status,
    "/api/avatar/generate": _post_avatar_generate,
    "/api/polyhaven/fetch": _post_polyhaven_fetch,
}
