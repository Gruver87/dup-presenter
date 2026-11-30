"""Automatic narration pacing (pipeline item 5). Pure math, no TTS imports.

Problem: every deck used to hand-tune `voice.rate` (and `playback_rate`) so RU and EN narration sounded
neither too fast nor too slow. Now a deck may declare a target pace:

    "pacing": {"target_wpm": 150, "tolerance": 0.04, "min_rate_pct": 70, "max_rate_pct": 110}

For each plain-text slide the builder measures words-per-minute on the synthesized audio and, if it is
outside the tolerance, re-synthesizes that slide with a corrected rate (bounded passes, clamped range).
The rate actually used is recorded per slide in the resolved deck, so the result is auditable.

Slides with `voice_ssml` fix their own prosody rate, so pacing does not override them; they are reported.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

MAX_PASSES = 2  # one correction plus one refinement; more passes add cost without measurable gain
_RATE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*%\s*$")


class PacingError(ValueError):
    """Invalid pacing configuration or rate string (fail-closed)."""


@dataclass(frozen=True)
class PacingSpec:
    target_wpm: float
    tolerance: float
    min_rate_pct: float
    max_rate_pct: float


def parse_pacing(cfg: object) -> PacingSpec | None:
    """Return a validated PacingSpec, or None when the deck does not opt in."""
    if cfg is None:
        return None
    if not isinstance(cfg, dict):
        raise PacingError("pacing must be an object")
    try:
        target = float(cfg["target_wpm"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PacingError("pacing.target_wpm is required and must be a number") from exc
    if not 60.0 <= target <= 260.0:
        raise PacingError(f"pacing.target_wpm must be within 60..260, got {target:g}")
    tol = float(cfg.get("tolerance", 0.04))
    if not 0.005 <= tol <= 0.25:
        raise PacingError(f"pacing.tolerance must be within 0.005..0.25, got {tol:g}")
    lo = float(cfg.get("min_rate_pct", 70))
    hi = float(cfg.get("max_rate_pct", 110))
    if not 30.0 <= lo < hi <= 200.0:
        raise PacingError(f"pacing rate bounds must satisfy 30 <= min < max <= 200, got {lo:g}..{hi:g}")
    return PacingSpec(target_wpm=target, tolerance=tol, min_rate_pct=lo, max_rate_pct=hi)


def rate_pct(rate: str) -> float:
    """Parse a deck rate string such as '86%' into 86.0."""
    m = _RATE_RE.match(str(rate))
    if not m:
        raise PacingError(f"voice rate must look like '86%', got {rate!r}")
    return float(m.group(1))


def format_rate(pct: float) -> str:
    return f"{round(pct):d}%"


def words_per_minute(text: str, dur_sec: float) -> float:
    """Words per minute of narration. Zero duration is an error, not a silent 0 wpm."""
    if dur_sec <= 0:
        raise PacingError("cannot measure pace of a zero-length clip")
    words = len(text.split())
    return words * 60.0 / dur_sec


def next_rate(current_pct: float, measured_wpm: float, spec: PacingSpec) -> float | None:
    """Corrected rate in percent, or None when the slide is within tolerance or already at a bound.

    Speech rate is proportional to the TTS rate, so the corrected rate scales by target/measured.
    """
    if measured_wpm <= 0:
        raise PacingError("measured wpm must be positive")
    ratio = spec.target_wpm / measured_wpm
    if abs(ratio - 1.0) <= spec.tolerance:
        return None
    proposed = current_pct * ratio
    clamped = min(max(proposed, spec.min_rate_pct), spec.max_rate_pct)
    if abs(clamped - current_pct) < 0.5:
        return None  # already at the allowed bound in the needed direction
    return round(clamped, 1)


ISO_MIN_RATE_FACTOR = 0.92
ISO_MAX_RATE_FACTOR = 1.12
ISO_TOLERANCE = 0.03


def isochronous_rate(
    current_pct: float,
    measured_dur_sec: float,
    target_dur_sec: float,
    *,
    base_pct: float | None = None,
    min_factor: float = ISO_MIN_RATE_FACTOR,
    max_factor: float = ISO_MAX_RATE_FACTOR,
    tolerance: float = ISO_TOLERANCE,
) -> float | None:
    """Compute a bounded speech rate (%) to match ``target_dur_sec`` for isochronous dubbing.

    Clamps strictly to ``[base_pct * min_factor, base_pct * max_factor]`` (default 0.92x..1.12x)
    so dubbing never sounds chipmunked or slurred. Returns None when already within tolerance
    or already saturated at the safe bound.
    """
    if measured_dur_sec <= 0 or target_dur_sec <= 0:
        raise PacingError("measured_dur_sec and target_dur_sec must be positive")
    if not (0.75 <= min_factor <= 1.0 <= max_factor <= 1.35):
        raise PacingError(f"isochronous rate bounds out of safe range: {min_factor}..{max_factor}")
    ref = float(base_pct if base_pct is not None else current_pct)
    if ref <= 0:
        raise PacingError("base_pct must be positive")
    ratio = measured_dur_sec / target_dur_sec
    if abs(ratio - 1.0) <= tolerance:
        return None
    proposed = current_pct * ratio
    lo = ref * min_factor
    hi = ref * max_factor
    clamped = min(max(proposed, lo), hi)
    if abs(clamped - current_pct) < 0.5:
        return None
    return round(clamped, 1)


def estimate_slide_duration_sec(slide: dict, lang: str = "en") -> float:
    """Estimate reference slide duration (seconds) when no resolved timeline is supplied."""
    for key in ("duration_sec", "target_duration_sec", "min_duration_sec"):
        val = slide.get(key)
        if isinstance(val, (int, float)) and float(val) >= 1.0:
            return round(float(val), 2)
    text = str(slide.get("voice_text") or "").strip()
    if not text and isinstance(slide.get("dialogue"), list):
        text = " ".join(str(t.get("text") or "") for t in slide["dialogue"] if isinstance(t, dict))
    words = len(text.split())
    wpm = 145.0 if lang == "en" else 130.0
    # Add ~1.3s for voice_delay + tail padding matching build_deck.py
    return round(max(3.0, (words * 60.0 / wpm) + 1.3), 2)


def extract_reference_timings(
    source_deck: dict,
    *,
    resolved_deck: dict | None = None,
) -> dict[str, object]:
    """Extract per-slide reference durations and music drop anchors for isochronous dubbing."""
    src_lang = str(source_deck.get("lang") or (source_deck.get("voice") or {}).get("lang") or "en")
    resolved_by_id: dict[str, float] = {}
    if isinstance(resolved_deck, dict):
        for rs in resolved_deck.get("slides") or []:
            if isinstance(rs, dict) and rs.get("id") and isinstance(rs.get("duration_sec"), (int, float)):
                resolved_by_id[str(rs["id"])] = round(float(rs["duration_sec"]), 2)

    per_slide: dict[str, float] = {}
    total_sec = 0.0
    for s in source_deck.get("slides") or []:
        if not isinstance(s, dict) or not s.get("id"):
            continue
        sid = str(s["id"])
        dur = resolved_by_id.get(sid) or estimate_slide_duration_sec(s, lang=src_lang)
        per_slide[sid] = round(float(dur), 2)
        total_sec += dur

    music = source_deck.get("music") if isinstance(source_deck.get("music"), dict) else {}
    drop_sec = music.get("drop_sec")
    if drop_sec is None and isinstance(resolved_deck, dict):
        drop_sec = resolved_deck.get("music_drop_sec")

    return {
        "source_slug": str(source_deck.get("slug") or ""),
        "source_lang": src_lang,
        "slide_durations": per_slide,
        "total_duration_sec": round(total_sec, 2),
        "from_resolved": bool(resolved_by_id),
        "preserved_drop_sec": float(drop_sec) if isinstance(drop_sec, (int, float)) else None,
    }

