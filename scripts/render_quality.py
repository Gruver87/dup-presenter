"""Render quality profiles: ``standard`` / ``high`` (1080p Sharp) / ``uhd`` (4K product path).

Invariants:
- ``standard`` is the default and keeps the current master chain (Remotion PNG frames, CRF 16, slow x264,
  14M maxrate, one final Contrast Adaptive Sharpening pass). Nothing in this module changes that chain.
- ``high`` is opt-in: ``--hq`` on the CLI, ``render.quality: "high"`` in the deck, or the console toggle.
  It renders a near-lossless 4:4:4 intermediate once and encodes the final MP4 exactly once:
  ``scale`` (only when supersampling) -> ``deband`` (dark-gradient banding) -> ``cas`` (sharpening), then
  libx264 medium CRF 15 with the broadcast maxrate, so Media QA's 16 Mbps ceiling still holds.
- ``uhd`` is opt-in 3840×2160 (16:9) / 2160×3840 (9:16): same HQ intermediate chain at native 4K frame
  size; Media QA uses a 50 Mbps ceiling. Not claimed as soaked.
- ``--draft`` previews are always ``standard``; a requested ``high``/``uhd`` is reported, never silently applied.
- Fail-closed: an unknown quality is refused; ``high``/``uhd`` refuse to start without enough free disk for the
  near-lossless intermediate; refuse ffmpeg missing ``cas``/``deband``.
"""

from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

RENDER_QUALITIES = ("standard", "high", "uhd")
DEFAULT_RENDER_QUALITY = "standard"
RENDER_BLOCK_KEYS = frozenset({"quality", "real_media", "real_media_consensus"})

# High-quality chain (single source of truth; build_deck and the tests read these).
# Remotion refuses CRF 0 for H.264 ("not supported anymore", renderer 4.0.546). CRF 1 is the lowest accepted value:
# visually lossless at 4:4:4, so the intermediate still avoids a generation loss before the single final encode.
HQ_INTERMEDIATE_CRF = 1
HQ_INTERMEDIATE_PRESET = "veryfast"  # veryfast keeps the intermediate write fast at this CRF
HQ_INTERMEDIATE_PIXFMT = "yuv444p"  # keep chroma full resolution until the single final 4:2:0 conversion
HQ_FINAL_CRF = 15
HQ_FINAL_PRESET = "medium"
# media_qa dynamic ceiling: 16 Mbps for standard, 24 Mbps for high, 50 Mbps for uhd.
# 22M keeps a 2 Mbps margin under HQ QA; 45M under UHD QA.
HQ_MAXRATE = "22M"
HQ_BUFSIZE = "44M"
UHD_MAXRATE = "45M"
UHD_BUFSIZE = "90M"
HQ_DEBAND_FILTER = "deband=1thr=0.02:range=16"
HQ_CAS_STRENGTH = 0.35
HQ_REQUIRED_FILTERS = frozenset({"cas", "deband", "scale"})

ASPECT_DIMS_UHD = {"16:9": (3840, 2160), "9:16": (2160, 3840), "1:1": (2160, 2160)}

# Conservative budget for the near-lossless intermediate: ~3 GiB per minute of 1080p 4:4:4 (upper bound),
# plus a fixed margin for the final MP4, Remotion's temp frames and the render log.
HQ_BYTES_PER_MINUTE = 3 * 1024**3
HQ_FIXED_MARGIN_BYTES = 5 * 1024**3
# 4K 4:4:4 intermediate ~4× pixels vs 1080p → scale budget via scale**2 when calling assert_hq_disk_budget.


class RenderQualityError(ValueError):
    """Raised for an invalid render quality setting or a high-quality precondition that does not hold."""


def validate_render_block(raw: Any) -> None:
    """Validate the optional deck field ``render``. Absent is fine; anything malformed is refused."""
    if raw is None:
        return
    if not isinstance(raw, dict):
        raise RenderQualityError('render must be an object, e.g. {"quality": "high"}')
    unknown = sorted(set(raw) - RENDER_BLOCK_KEYS)
    if unknown:
        raise RenderQualityError(f"render has unknown key(s) {unknown}; allowed: {sorted(RENDER_BLOCK_KEYS)}")
    quality = raw.get("quality", DEFAULT_RENDER_QUALITY)
    if not isinstance(quality, str) or quality not in RENDER_QUALITIES:
        raise RenderQualityError(f"render.quality must be one of {list(RENDER_QUALITIES)}, got {quality!r}")
    if "real_media" in raw and not isinstance(raw.get("real_media"), bool):
        raise RenderQualityError('render.real_media must be a boolean when set')
    if "real_media_consensus" in raw and not isinstance(raw.get("real_media_consensus"), bool):
        raise RenderQualityError('render.real_media_consensus must be a boolean when set')


def resolve_render_quality(
    deck: dict,
    *,
    cli_hq: bool = False,
    cli_uhd: bool = False,
    draft: bool = False,
) -> tuple[str, str | None]:
    """Return ``(quality, note)`` for a render. ``note`` explains an override and is ``None`` otherwise.

    Precedence: ``--draft`` forces standard; else ``--uhd`` > ``--hq`` > deck ``render.quality`` > standard.
    """
    validate_render_block(deck.get("render"))
    deck_quality = (deck.get("render") or {}).get("quality", DEFAULT_RENDER_QUALITY)
    if cli_uhd:
        requested = "uhd"
    elif cli_hq:
        requested = "high"
    else:
        requested = deck_quality
    if draft:
        note = (
            f"render quality {requested!r} requested but ignored for --draft previews (drafts are always standard)"
            if requested in ("high", "uhd")
            else None
        )
        return "standard", note
    return requested, None


def uhd_frame_size(aspect: str) -> tuple[int, int]:
    """Native 4K frame size for aspect. Fail-closed on unknown aspect."""
    key = str(aspect or "16:9").strip()
    if key not in ASPECT_DIMS_UHD:
        raise RenderQualityError(f"uhd supports aspects {sorted(ASPECT_DIMS_UHD)}, got {aspect!r}")
    return ASPECT_DIMS_UHD[key]


def hq_required_free_bytes(duration_sec: float, *, scale: float = 1.0) -> int:
    """Free bytes needed on the output volume before a high-quality render may start.

    The intermediate has ``scale ** 2`` times the pixels of 1080p (supersampling), so the budget scales with it.
    """
    if not (duration_sec >= 0):
        raise RenderQualityError(f"duration_sec must be a non-negative number, got {duration_sec!r}")
    if not (scale >= 1.0):
        raise RenderQualityError(f"scale must be >= 1.0, got {scale!r}")
    per_minute = HQ_BYTES_PER_MINUTE * (scale ** 2)
    return HQ_FIXED_MARGIN_BYTES + int(per_minute * (duration_sec / 60.0))


def assert_hq_disk_budget(
    out_dir: Path,
    duration_sec: float,
    *,
    scale: float = 1.0,
    free_bytes: int | None = None,
) -> int:
    """Fail-closed disk check for the near-lossless intermediate. Returns the required byte count."""
    need = hq_required_free_bytes(duration_sec, scale=scale)
    if free_bytes is None:
        import shutil

        free_bytes = shutil.disk_usage(out_dir).free
    if free_bytes < need:
        raise RenderQualityError(
            f"high quality needs ~{need / 1024**3:.1f} GiB free on {out_dir} for the near-lossless intermediate; "
            f"only {free_bytes / 1024**3:.1f} GiB free. Free disk space or render standard."
        )
    return need


def hq_intermediate_job_fields(*, scale: float, hardware_acceleration: str) -> dict[str, Any]:
    """Remotion job fields for the near-lossless intermediate of a high-quality master."""
    return {
        "crf": HQ_INTERMEDIATE_CRF,
        "scale": scale,
        "imageFormat": "png",
        "x264Preset": HQ_INTERMEDIATE_PRESET,
        "pixelFormat": HQ_INTERMEDIATE_PIXFMT,
        "intermediate": True,
        "broadcastProfile": False,
        "hardwareAcceleration": hardware_acceleration,
    }


@lru_cache(maxsize=8)
def ffmpeg_filter_names(ffmpeg: str) -> frozenset[str]:
    """Names of the filters an ffmpeg binary provides (``ffmpeg -filters``)."""
    res = subprocess.run([ffmpeg, "-hide_banner", "-filters"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace")
    names: set[str] = set()
    for line in (res.stdout or "").splitlines():
        parts = line.split()
        # Entry format: "<3 flag chars> <name> <In->Out> <description>", e.g. " T.. cas  V->V  ...".
        # Header lines do not start with a 3-char flag made only of T, S, C and '.'.
        if len(parts) >= 3 and len(parts[0]) == 3 and set(parts[0]) <= set("TSC."):
            names.add(parts[1])
    return frozenset(names)


def assert_hq_filters(ffmpeg: str) -> None:
    """Fail-closed: the high-quality chain needs ``cas`` and ``deband`` in the encoder ffmpeg."""
    missing = sorted(HQ_REQUIRED_FILTERS - ffmpeg_filter_names(ffmpeg))
    if missing:
        raise RenderQualityError(
            f"ffmpeg at {ffmpeg} lacks filter(s) {missing}; high quality refuses to run (fail-closed)"
        )



