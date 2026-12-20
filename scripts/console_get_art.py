"""Art studio GET routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); console_get_routes.py assembles the route table.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Callable

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from console_context import ConsoleCtx  # noqa: E402
from console_system import (  # noqa: E402
    _load_user_env_into_os,
)


def _get_art_gallery(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/art/gallery"""
    try:
        from art_studio import list_art_gallery

        lim = 40
        try:
            lim = int((qs.get("limit") or ["40"])[0])
        except (TypeError, ValueError):
            lim = 40
        h._json(200, list_art_gallery(limit=lim))
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_art_styles(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/art/styles"""
    try:
        from art_restyler import STYLE_PRESETS

        h._json(
            200,
            {
                "ok": True,
                "styles": sorted(STYLE_PRESETS.keys()),
                "count": len(STYLE_PRESETS),
                "ready": False,
            },
        )
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_art_ui_presets(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/art/ui-presets"""
    try:
        from art_studio import list_ui_design_presets

        h._json(200, list_ui_design_presets())
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_art_studio(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/art/studio"""
    try:
        from image_studio_ops import list_studio_catalog
        from task_router import probe_capabilities

        _load_user_env_into_os()
        caps = probe_capabilities()
        h._json(200, list_studio_catalog(caps=caps))
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def _get_art_status(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/art/status"""
    try:
        from stock_media import load_media_keys
        from task_router import probe_capabilities

        _load_user_env_into_os()
        keys = load_media_keys()
        pexels = bool(keys.get("PEXELS_API_KEY"))
        pixabay = bool(keys.get("PIXABAY_API_KEY"))
        default_provider = "pexels" if pexels else ("pixabay" if pixabay else "pexels")
        caps = probe_capabilities()
        h._json(
            200,
            {
                "ok": True,
                "ready": False,
                "keys": {
                    "PEXELS_API_KEY": pexels,
                    "PIXABAY_API_KEY": pixabay,
                    "COVERR_API_KEY": bool(keys.get("COVERR_API_KEY")),
                    "FAL_KEY": bool((os.environ.get("FAL_KEY") or "").strip()),
                    "OPENAI_API_KEY": bool((os.environ.get("OPENAI_API_KEY") or "").strip()),
                    "POLLINATIONS_API_KEY": bool(
                        (
                            os.environ.get("POLLINATIONS_API_KEY")
                            or os.environ.get("POLLINATIONS_KEY")
                            or ""
                        ).strip()
                    ),
                    "HF_TOKEN": bool(
                        (
                            os.environ.get("HF_TOKEN")
                            or os.environ.get("HUGGINGFACE_HUB_TOKEN")
                            or ""
                        ).strip()
                    ),
                    "TRIPO_API_KEY": bool((os.environ.get("TRIPO_API_KEY") or "").strip()),
                },
                "features": {
                    "edit": True,
                    "smart_router": True,
                    "compose_multi": True,
                    "compose_backend": "fal-ai/flux-pro/kontext/multi",
                    "upscale": True,
                    "restyle": True,
                    "save_delete": True,
                    "max_compose_images": 4,
                },
                "capabilities": caps,
                "default_stock_provider": default_provider,
                "honesty": (
                    "Key + capability probe only — not PASS / soak. "
                    "Smart router picks one path; Imagine never auto-runs."
                ),
            },
        )
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


ROUTES: dict[str, Callable[[ConsoleCtx, Any, Any, dict, Any], None]] = {
    "/api/art/gallery": _get_art_gallery,
    "/api/art/styles": _get_art_styles,
    "/api/art/ui-presets": _get_art_ui_presets,
    "/api/art/studio": _get_art_studio,
    "/api/art/status": _get_art_status,
}
