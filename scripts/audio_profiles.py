"""Audio profiles (Wave 4D): broadcast/streaming loudness targets and named global SFX gain presets.

Fail-closed: an unknown profile name is refused, never silently mapped to a default. The default
profiles reproduce the pre-4D behaviour exactly (``broadcast`` = -16.0 LUFS / -1.5 dBTP, ``standard``
= x1.0 SFX gain), so decks without these keys render the same bytes as before.

Scope of ``sfx.profile``: it scales the global transition whoosh and UI pop bus (``sfx.volume``).
It does not change per-slide ``sfx[]`` cues, which keep their own explicit ``volume``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Contract: schema volume bound for the global SFX bus (matches build_deck validation).
SFX_BUS_MAX_VOLUME = 0.5


class AudioProfileError(ValueError):
    """Unknown or malformed audio profile (fail-closed)."""


@dataclass(frozen=True)
class LoudnessProfile:
    id: str
    target_lufs: float
    true_peak_dbtp: float
    description: str


@dataclass(frozen=True)
class SfxProfile:
    id: str
    gain: float
    description: str


LOUDNESS_PROFILES: dict[str, LoudnessProfile] = {
    "broadcast": LoudnessProfile(
        id="broadcast",
        target_lufs=-16.0,
        true_peak_dbtp=-1.5,
        description="Default. Broadcast/web-video reference, -16 LUFS, -1.5 dBTP (pre-4D behaviour).",
    ),
    "streaming": LoudnessProfile(
        id="streaming",
        target_lufs=-14.0,
        true_peak_dbtp=-1.0,
        description="Loud streaming/social target, -14 LUFS, -1.0 dBTP.",
    ),
}
DEFAULT_LOUDNESS_PROFILE = "broadcast"

SFX_PROFILES: dict[str, SfxProfile] = {
    "subtle": SfxProfile(id="subtle", gain=0.6, description="Quieter transitions (x0.6 of sfx.volume)."),
    "standard": SfxProfile(id="standard", gain=1.0, description="Default. sfx.volume unchanged."),
    "punchy": SfxProfile(id="punchy", gain=1.4, description="Louder transitions (x1.4 of sfx.volume)."),
}
DEFAULT_SFX_PROFILE = "standard"


def resolve_loudness_profile(audio: dict[str, Any] | None) -> LoudnessProfile:
    """Return the loudness profile named by ``deck.audio.loudness_profile`` (default ``broadcast``)."""
    raw = (audio or {}).get("loudness_profile", DEFAULT_LOUDNESS_PROFILE)
    if not isinstance(raw, str) or raw not in LOUDNESS_PROFILES:
        raise AudioProfileError(
            f"audio.loudness_profile {raw!r} is not supported; allowed: {sorted(LOUDNESS_PROFILES)}"
        )
    return LOUDNESS_PROFILES[raw]


def resolve_sfx_profile(sfx: dict[str, Any] | None) -> SfxProfile:
    """Return the SFX gain preset named by ``deck.sfx.profile`` (default ``standard``)."""
    raw = (sfx or {}).get("profile", DEFAULT_SFX_PROFILE)
    if not isinstance(raw, str) or raw not in SFX_PROFILES:
        raise AudioProfileError(f"sfx.profile {raw!r} is not supported; allowed: {sorted(SFX_PROFILES)}")
    return SFX_PROFILES[raw]


def effective_sfx_volume(sfx: dict[str, Any] | None, base_volume: float) -> float:
    """Global SFX bus volume after the profile gain. Refuses a result above the schema bound (no clamping)."""
    profile = resolve_sfx_profile(sfx)
    effective = round(float(base_volume) * profile.gain, 6)
    if not 0.0 <= effective <= SFX_BUS_MAX_VOLUME:
        raise AudioProfileError(
            f"sfx.volume {base_volume} x profile {profile.id!r} (gain {profile.gain}) = {effective}; "
            f"must be within [0, {SFX_BUS_MAX_VOLUME}]. Lower sfx.volume or choose a smaller profile."
        )
    return effective


def loudness_within_target(lufs: float, target_lufs: float, tolerance: float = 2.5) -> bool:
    """True when integrated loudness is within ``target_lufs`` +/- ``tolerance`` LU."""
    return (target_lufs - tolerance) <= lufs <= (target_lufs + tolerance)
