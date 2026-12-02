"""Optional cloud upscale surface — fail-closed until a verified provider schema is pinned.

Default finish remains local Lanczos/CAS/Real-ESRGAN (``media_upscale`` / ``--hq``).
This module exists so console/docs can query an honest status and so callers get a
typed refuse instead of inventing a Runway upscale payload.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from cinema_api import budget_status, configured_provider
from secret_guard import install_egress_guard

install_egress_guard()

# Flip to True only when a live submit+poll path is implemented and tested with a key.
CLOUD_UPSCALE_PRODUCTIZED = False


class CloudUpscaleError(RuntimeError):
    """Fail-closed cloud upscale error."""


def upscale_status() -> dict[str, Any]:
    return {
        "ok": True,
        "default": False,
        "productized": CLOUD_UPSCALE_PRODUCTIZED,
        "honesty": (
            "local Lanczos/CAS/Real-ESRGAN is the finish path; cloud upscale adapter is "
            "not productized against a verified provider schema in this build"
        ),
        "runway_keyed": bool(configured_provider()),
        "budget": budget_status(),
    }


def upscale_video(
    src: Path,
    out_path: Path,
    *,
    offline_only: bool = False,
) -> dict[str, Any]:
    """Refuse cloud upscale until productized. Never silently falls back to local."""
    if offline_only:
        raise CloudUpscaleError("offline_only forbids cloud upscale")
    if not CLOUD_UPSCALE_PRODUCTIZED:
        raise CloudUpscaleError(
            "cloud upscale is not productized in this build (no verified submit schema); "
            f"refusing {src} -> {out_path}. Use local media_upscale / --hq / --uhd"
        )
    raise CloudUpscaleError("unreachable")  # pragma: no cover
