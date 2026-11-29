"""Deterministic RU + EN acoustic-phonetic viseme engine for DUP Presenter Cinema Stage (Wave 5B).

Combines word-level captions (`[{"word", "start", "end"}, ...]`) with the frame-exact 30 fps
WAV speech envelope (`lip_envelope`) to produce smooth, deterministic viseme weight curves
compatible with ARKit, Ready Player Me, VRM, Oculus OVR LipSync, and DUP procedural starter actors.

Canonical 5 active viseme channels (all clamped to [0.0, 1.0]):
  - `aa`: open jaw vowels        (EN: a, ah;       RU: а, я)        -> jawOpen / viseme_aa
  - `ee`: wide/spread vowels     (EN: e, i, y;     RU: е, э, и, ы)  -> mouthSmile + jawOpen / viseme_E / viseme_I
  - `oh`: rounded mid vowels     (EN: o, aw;       RU: о, ё)        -> mouthFunnel + jawOpen / viseme_O
  - `ou`: tight rounded vowels   (EN: u, oo, w;    RU: у, ю)        -> mouthFunnel / mouthPucker / viseme_U
  - `pp`: bilabial closures      (EN: p, b, m;     RU: п, б, м)     -> mouthClose / mouthPress / viseme_PP

Acoustic gating invariant:
  If the WAV `lip_envelope[f]` is silent (<= SILENCE_FLOOR), all mouth-open visemes (`aa`, `ee`,
  `oh`, `ou`) are gated to 0.0 so the actor never mouths words during real silence.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np

VISEME_CHANNELS: tuple[str, ...] = ("aa", "ee", "oh", "ou", "pp")
SILENCE_FLOOR = 0.04

_WORD_CLEAN_RE = re.compile(r"[^\wа-яА-ЯёЁa-zA-Z]+", re.UNICODE)

# Ordered multi-letter digraph rules (checked before single-letter rules)
_DIGRAPH_RULES: tuple[tuple[str, str], ...] = (
    # English digraphs
    ("oo", "ou"),
    ("ou", "ou"),
    ("ow", "oh"),
    ("aw", "oh"),
    ("oa", "oh"),
    ("oi", "oh"),
    ("oy", "oh"),
    ("ee", "ee"),
    ("ea", "ee"),
    ("ie", "ee"),
    ("ei", "ee"),
    ("ai", "ee"),
    ("ay", "ee"),
    ("ey", "ee"),
    ("au", "aa"),
    ("ar", "aa"),
    ("ph", "pp"),
    # Russian common vowel clusters
    ("ия", "ee"),
    ("ие", "ee"),
    ("ое", "oh"),
    ("ую", "ou"),
    ("ая", "aa"),
)

_CHAR_TO_VISEME: dict[str, str] = {
    # English
    "a": "aa",
    "e": "ee",
    "i": "ee",
    "y": "ee",
    "o": "oh",
    "u": "ou",
    "w": "ou",
    "p": "pp",
    "b": "pp",
    "m": "pp",
    "f": "pp",
    "v": "pp",
    # Russian (Cyrillic)
    "а": "aa",
    "я": "aa",
    "е": "ee",
    "э": "ee",
    "и": "ee",
    "ы": "ee",
    "й": "ee",
    "о": "oh",
    "ё": "oh",
    "у": "ou",
    "ю": "ou",
    "п": "pp",
    "б": "pp",
    "м": "pp",
    "ф": "pp",
    "в": "pp",
}

# Weights for how each viseme modulates mouth opening vs lip shape
_SMOOTH_KERNEL = np.asarray([0.22, 0.56, 0.22], dtype=np.float32)


def word_to_visemes(word: str) -> list[str]:
    """Map a single RU or EN word deterministically to its ordered viseme sequence.

    Always returns at least one viseme for any non-empty alphabetic token (falls back to `aa`
    for consonant-only abbreviations like 'GPU' or 'TLS').
    """
    clean = _WORD_CLEAN_RE.sub("", str(word or "").lower())
    if not clean:
        return []
    seq: list[str] = []
    i = 0
    n = len(clean)
    while i < n:
        matched = False
        if i + 1 < n:
            pair = clean[i : i + 2]
            for dg, vis in _DIGRAPH_RULES:
                if pair == dg:
                    if not seq or seq[-1] != vis:
                        seq.append(vis)
                    i += 2
                    matched = True
                    break
        if matched:
            continue
        vis = _CHAR_TO_VISEME.get(clean[i])
        if vis and (not seq or seq[-1] != vis):
            seq.append(vis)
        i += 1
    if not seq:
        # Consonant-only token (e.g. "RPC", "L1", "SQL") -> subtle open vowel shape
        seq.append("aa")
    return seq


def _smooth_curve(arr: np.ndarray) -> np.ndarray:
    """Apply a deterministic 3-tap temporal smoothing filter (no phase shift)."""
    if arr.size < 3:
        return np.clip(arr, 0.0, 1.0)
    padded = np.pad(arr, (1, 1), mode="edge")
    out = np.convolve(padded, _SMOOTH_KERNEL, mode="valid")
    return np.clip(out, 0.0, 1.0)


def _flatten_word_items(captions: list[dict[str, Any]] | None) -> list[tuple[str, float, float]]:
    """Extract `(word, start_sec, end_sec)` tuples from either CaptionCue lists or flat word lists."""
    out: list[tuple[str, float, float]] = []
    for cap in captions or []:
        if not isinstance(cap, dict):
            continue
        nested = cap.get("words")
        if isinstance(nested, list) and nested:
            for item in nested:
                if not isinstance(item, dict):
                    continue
                word = str(item.get("w") or item.get("word") or item.get("text") or "").strip()
                if not word:
                    continue
                try:
                    s0 = float(item.get("start", item.get("start_sec", 0.0)))
                    s1 = float(item.get("end", item.get("end_sec", s0)))
                except (TypeError, ValueError):
                    continue
                if s1 > s0:
                    out.append((word, s0, s1))
            continue
        word = str(cap.get("w") or cap.get("word") or cap.get("text") or "").strip()
        if not word:
            continue
        try:
            s0 = float(cap.get("start", cap.get("start_sec", 0.0)))
            s1 = float(cap.get("end", cap.get("end_sec", s0)))
        except (TypeError, ValueError):
            continue
        if s1 > s0:
            out.append((word, s0, s1))
    return out


def compute_viseme_tracks(
    word_captions: list[dict[str, Any]],
    lip_envelope: list[float],
    *,
    fps: int = 30,
) -> dict[str, list[float]]:
    """Compute 5 deterministic per-frame viseme weight tracks aligned to `lip_envelope`.

    Args:
        word_captions: Either CaptionCue dicts (`{"words": [{"w", "start", "end"}]}`) from
            `build_word_captions` or flat word dicts (`{"word"|"w", "start", "end"}`), using
            the same time origin as `lip_envelope`.
        lip_envelope: Frame-exact [0..1] speech energy curve from `actor_catalog.compute_lip_envelope`.
        fps: Frame rate (must be > 0, default 30).

    Returns:
        Dict with keys `("aa", "ee", "oh", "ou", "pp")`, each a list of `len(lip_envelope)`
        floats in `[0.0, 1.0]` rounded to 3 decimal places.
    """
    if fps <= 0:
        raise ValueError(f"fps must be > 0, got {fps}")
    n_frames = len(lip_envelope)
    if n_frames == 0:
        return {ch: [] for ch in VISEME_CHANNELS}

    env = np.clip(np.asarray(lip_envelope, dtype=np.float32), 0.0, 1.0)
    raw: dict[str, np.ndarray] = {ch: np.zeros(n_frames, dtype=np.float32) for ch in VISEME_CHANNELS}
    assigned = np.zeros(n_frames, dtype=bool)

    for word, start_s, end_s in _flatten_word_items(word_captions):
        visemes = word_to_visemes(word)
        if not visemes:
            continue

        f0 = max(0, int(round(start_s * fps)))
        f1 = min(n_frames, max(f0 + 1, int(round(end_s * fps))))
        if f0 >= n_frames:
            continue

        span = f1 - f0
        n_vis = len(visemes)
        for f in range(f0, f1):
            frac = (f - f0) / max(1, span)
            v_idx = min(n_vis - 1, int(frac * n_vis))
            v_ch = visemes[v_idx]
            energy = float(env[f])
            if v_ch == "pp":
                # Bilabial closure: presses lips closed right as sound attacks/releases
                if energy >= SILENCE_FLOOR * 0.5:
                    raw["pp"][f] = max(raw["pp"][f], min(1.0, 0.55 + 0.45 * energy))
                    assigned[f] = True
            else:
                if energy > SILENCE_FLOOR:
                    raw[v_ch][f] = max(raw[v_ch][f], energy)
                    assigned[f] = True

    # Acoustic fallback: any frame with real speech energy that fell outside a caption span
    # defaults to neutral open `aa` modulated by `env[f]` so lip-sync never freezes mid-sentence.
    unassigned_speech = (~assigned) & (env > SILENCE_FLOOR)
    raw["aa"][unassigned_speech] = env[unassigned_speech] * 0.85

    # Smooth curves and enforce hard acoustic silence gate on open-mouth visemes
    silent_mask = env <= SILENCE_FLOOR
    result: dict[str, list[float]] = {}
    for ch in VISEME_CHANNELS:
        smoothed = _smooth_curve(raw[ch])
        if ch != "pp":
            smoothed[silent_mask] = 0.0
        else:
            # Keep subtle lip press only near active speech, zero on sustained silence
            smoothed[env <= SILENCE_FLOOR * 0.25] = 0.0
        result[ch] = [round(float(v), 3) for v in smoothed]
    return result


def shift_viseme_tracks(
    tracks: dict[str, list[float]] | None,
    delay_frames: int,
) -> dict[str, list[float]]:
    """Prepend `delay_frames` zeros to every viseme channel (for slide `voice_delay_sec`)."""
    pad = max(0, int(delay_frames))
    out: dict[str, list[float]] = {}
    src = tracks if isinstance(tracks, dict) else {}
    for ch in VISEME_CHANNELS:
        vals = src.get(ch)
        base = [float(v) for v in vals] if isinstance(vals, list) else []
        out[ch] = ([0.0] * pad) + base
    return out
