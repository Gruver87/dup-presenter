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

class CloudUpscaleError(RuntimeError):
    """Fail-closed cloud upscale error."""


def is_cloud_upscale_productized() -> bool:
    """True only when live evidence pack ``cloud_upscale_submit`` is verified_live."""
    from vendor_schema import is_verified_live

    return is_verified_live("cloud_upscale_submit")


def upscale_status() -> dict[str, Any]:
    productized = is_cloud_upscale_productized()
    return {
        "ok": True,
        "default": False,
        "productized": productized,
        "honesty": (
            "local Lanczos/CAS/Real-ESRGAN is the finish path; cloud upscale is productized "
            "only when docs/evidence/vendor_schema/cloud_upscale_submit.json has verified_live=true"
            if not productized
            else "cloud upscale schema verified_live; still not a soak claim"
        ),
        "runway_keyed": bool(configured_provider()),
        "budget": budget_status(),
        "evidence_feature": "cloud_upscale_submit",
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
    if not is_cloud_upscale_productized():
        raise CloudUpscaleError(
            "cloud upscale is not productized (cloud_upscale_submit verified_live=false); "
            f"refusing {src} -> {out_path}. Use local media_upscale / --hq / --uhd"
        )
    raise CloudUpscaleError(
        "cloud upscale schema verified but submit adapter not wired in this build — refuse"
    )
