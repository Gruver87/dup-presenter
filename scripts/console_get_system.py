"""System, health, power and catalog GET routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); console_get_routes.py assembles the route table.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Callable

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from console_context import ConsoleCtx  # noqa: E402
from console_system import (  # noqa: E402
    list_decks,
    list_videos,
    provider_info,
)
from director_presets import PRESET_CATALOG  # noqa: E402
from env_registry import check_environment  # noqa: E402
from idea_engine import GENRE_CATALOG  # noqa: E402
from studio_3d import configured_provider as studio_3d_provider, list_models as studio_3d_list  # noqa: E402
from actor_catalog import ActorCatalogError, list_catalog_with_status as actors_catalog_list  # noqa: E402
from blender_stage_export import probe_blender as blender_probe_host  # noqa: E402


def _safe_router_status() -> dict[str, Any]:
    try:
        from cinema_router import router_status
        return router_status()
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def _get_product_status(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/product/status — inventory for the console dashboard, not a PASS."""
    from product_status import product_status

    payload = product_status()
    payload["ok"] = True
    h._json(200, payload)


def _get_live(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/live"""
    h._json(200, {
        "ok": True,
        "live": True,
        "product": "DUP Presenter Console",
        "ready": False,
    })


def _get_health(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/health"""
    h._json(200, {
        "ok": True,
        "live": True,
        "product": "DUP Presenter Console",
        "version": getattr(srv, "CONSOLE_VERSION", "unknown"),
        "git_head": getattr(srv, "CONSOLE_GIT_HEAD", ""),
        "pid": os.getpid(),
        "started_ts": getattr(srv, "STARTED_TS", 0),
        "routes_v2": True,
        "ready": False,
        "honesty": "local studio · localhost Host + Origin guard",
    })


def _get_scratch(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/scratch"""
    h._json(200, {
        "ok": True,
        "ready": False,
        "root": str(ctx.root),
        "decks": str(ctx.decks_dir),
        "out": str(ctx.out_dir),
        "work": str(ctx.work_dir),
        "note": "Presenter scratch = repo decks/out/work — ",
    })


def _get_studio_status(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/studio/status"""
    realesrgan_info: dict = {"available": False, "reason": "not_checked"}
    try:
        from upscale_images import find_realesrgan
        re_bin, re_reason = find_realesrgan()
        realesrgan_info = {
            "available": re_bin is not None,
            "binary": str(re_bin) if re_bin else "",
            "reason": re_reason or "ready",
        }
    except Exception as exc:
        realesrgan_info = {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
    blender_info: dict = {"available": False}
    try:
        from blender_stage_export import probe_blender
        blender_info = probe_blender()
    except Exception as exc:
        blender_info = {"available": False, "error": str(exc)}
    comfy_info: dict = {"available": False}
    try:
        from comfyui_adapter import probe_comfyui
        comfy_info = probe_comfyui(timeout_sec=1.0)
    except Exception as exc:
        comfy_info = {"available": False, "reason": str(exc)}
    whisper_info: dict = {"available": False}
    try:
        from voice_to_deck import probe_faster_whisper
        whisper_info = probe_faster_whisper()
    except Exception as exc:
        whisper_info = {"available": False, "reason": str(exc)}
    h._json(200, {
        "ok": True,
        "version": getattr(srv, "CONSOLE_VERSION", "unknown"),
        "qa_ceilings": {"standard_mbps": 16, "high_mbps": 24},
        "realesrgan": realesrgan_info,
        "blender": blender_info,
        "comfyui": comfy_info,
        "faster_whisper": whisper_info,
        "anti_reuse": True,
        "ai_router": _safe_router_status(),
    })


def _get_state(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/state"""
    h._json(200, {
        "ok": True,
        "decks": list_decks(),
        "videos": list_videos(),
        "provider": provider_info(),
        "genres": GENRE_CATALOG,
        "presets": PRESET_CATALOG,
        "job": srv.JOBS.snapshot(),
    })


def _get_internet(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/internet"""
    h._json(200, srv._internet_status_payload(force_probe=("force" in parsed.query)))


def _get_power(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/power"""
    payload = srv.power_mode.status()
    payload["internet_state"] = srv._internet_status_payload(force_probe=("force" in parsed.query))
    h._json(200, payload)


def _get_env_check(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/env/check — registry check of environment settings (names and states only, never values)."""
    ctx.load_user_env_into_os()
    h._json(200, check_environment())


def _get_env_doctor(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/env/doctor — required laptop nodes for Simple Wizard. ready stays false."""
    from env_doctor import collect_report

    smoke = (qs.get("smoke") or ["1"])[0] != "0"
    try:
        h._json(200, collect_report(smoke=smoke))
    except Exception as exc:
        h._json(500, {"ok": False, "ready": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_avatar_lab(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/avatar/lab"""
    try:
        from avatar_lab import avatar_lab_status

        h._json(200, avatar_lab_status())
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_vendor_schema(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/vendor/schema"""
    try:
        from vendor_schema import vendor_schema_status

        h._json(200, vendor_schema_status())
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_cinema_budget(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/cinema/budget"""
    try:
        from cinema_api import CinemaApiError, budget_audit

        limit = int((qs.get("limit") or ["40"])[0] or 40)
        h._json(200, budget_audit(limit=limit))
    except (CinemaApiError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_brands(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/brands"""
    try:
        from brand_kits import BrandKitError, list_brand_kits

        kits = list_brand_kits()
    except BrandKitError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(
        200,
        {
            "ok": True,
            "kits": [
                {
                    "id": k.get("id"),
                    "name": k.get("name"),
                    "theme": k.get("theme"),
                    "aspect": k.get("aspect"),
                }
                for k in kits
            ],
        },
    )


def _get_pronunciation(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/pronunciation"""
    from ru_speech import get_latin_ru, load_pronunciation_overrides  # noqa: E402

    h._json(200, {
        "ok": True,
        "overrides": load_pronunciation_overrides(),
        "merged": get_latin_ru(),
    })


def _get_actors_catalog(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/actors/catalog"""
    try:
        cat = actors_catalog_list(ensure_starters=True)
    except ActorCatalogError as exc:
        h._json(500, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, **cat, "blender": blender_probe_host()})


def _get_3d_models(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/3d/models"""
    h._json(200, {"ok": True, "provider": studio_3d_provider(), "models": studio_3d_list()})


def _get_3d_export_fbx(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/3d/export-fbx"""
    from studio_3d import Studio3DError, export_glb_as_fbx

    try:
        data, fname = export_glb_as_fbx((qs.get("file") or [""])[0])
    except Studio3DError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", fname)
    h.send_response(200)
    h.send_header("Content-Type", "application/octet-stream")
    h.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
    h.send_header("Content-Length", str(len(data)))
    h.send_header("Cache-Control", "no-store")
    h.end_headers()
    h.wfile.write(data)


ROUTES: dict[str, Callable[[ConsoleCtx, Any, Any, dict, Any], None]] = {
    "/api/live": _get_live,
    "/api/product/status": _get_product_status,
    "/api/health": _get_health,
    "/api/scratch": _get_scratch,
    "/api/studio/status": _get_studio_status,
    "/api/state": _get_state,
    "/api/internet": _get_internet,
    "/api/power": _get_power,
    "/api/env/check": _get_env_check,
    "/api/env/doctor": _get_env_doctor,
    "/api/avatar/lab": _get_avatar_lab,
    "/api/vendor/schema": _get_vendor_schema,
    "/api/cinema/budget": _get_cinema_budget,
    "/api/brands": _get_brands,
    "/api/pronunciation": _get_pronunciation,
    "/api/actors/catalog": _get_actors_catalog,
    "/api/3d/models": _get_3d_models,
    "/api/3d/export-fbx": _get_3d_export_fbx,
}
