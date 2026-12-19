#!/usr/bin/env python3
"""Phase 2 — True Cinema Montage Planner: Beat/Speech Cut Planning, Hard-Cut Grammar & J/L-Cuts.

Replaces uniform 12s looped clips + 16-frame opacity crossfades with editorial cinema pacing:
  1. ``analyze_music_beats(audio_path)`` — deterministic BPM, beat grid, sub-bass drop onsets
     (30–140 Hz), and normalized energy curve (peaks/valleys) via ffmpeg + numpy/scipy STFT.
  2. ``extract_clause_boundaries(word_timings)`` — speech breath/punctuation cut points so edits
     land naturally between thoughts instead of slicing mid-word.
  3. ``plan_cinema_cuts(...)`` — variable-rhythm multi-shot EDL (2.0–4.5s in cinematic mode,
     accelerating on peaks and breathing on valleys), energy-matched shot assignment, strict
     anti-repetition, distributed offset sampling across long source clips, and 0-frame hard cuts.
  4. ``build_jlcut_audio_filter(...)`` — deterministic FFmpeg filter_complex builder for sample-
     accurate J-cuts (``audio_lead_sec``) and L-cuts (``audio_lag_sec``) with click-free fades.

CLI:
    python scripts/montage_planner.py --audio public/music/track.mp3 --json
    python scripts/montage_planner.py --deck decks/my.json --mode cinematic --out decks/my_cut.json
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from scipy.signal import butter, find_peaks, sosfiltfilt, stft

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audio_fx import AudioFXError, find_ffmpeg  # noqa: E402

ROOT = SCRIPTS_DIR.parent
ANALYSIS_SR = 22050
MIN_BPM = 65.0
MAX_BPM = 175.0
MAX_JL_CUT_SEC = 1.5
MAX_SHOTS_PER_CHAPTER = 16


class MontagePlannerError(ValueError):
    """Raised when montage analysis or cut planning fails closed."""


@dataclass(frozen=True)
class PacingMode:
    """Editorial cut-rhythm envelope for a montage mode."""

    name: str
    min_shot_sec: float
    target_shot_sec: float
    max_shot_sec: float
    snap_tolerance_sec: float
    default_j_cut_sec: float
    default_l_cut_sec: float


PACING_MODES: dict[str, PacingMode] = {
    "action": PacingMode(
        name="action",
        min_shot_sec=1.5,
        target_shot_sec=2.3,
        max_shot_sec=3.3,
        snap_tolerance_sec=0.45,
        default_j_cut_sec=0.35,
        default_l_cut_sec=0.25,
    ),
    "cinematic": PacingMode(
        name="cinematic",
        min_shot_sec=2.0,
        target_shot_sec=3.3,
        max_shot_sec=4.8,
        snap_tolerance_sec=0.55,
        default_j_cut_sec=0.45,
        default_l_cut_sec=0.35,
    ),
    "contemplative": PacingMode(
        name="contemplative",
        min_shot_sec=3.6,
        target_shot_sec=5.2,
        max_shot_sec=7.2,
        snap_tolerance_sec=0.65,
        default_j_cut_sec=0.60,
        default_l_cut_sec=0.50,
    ),
}


def get_pacing_mode(mode: str = "cinematic") -> PacingMode:
    """Return validated PacingMode spec (fail-closed on unknown mode)."""
    key = str(mode or "cinematic").strip().lower()
    if key not in PACING_MODES:
        raise MontagePlannerError(f"Unknown montage pacing mode {mode!r}; allowed: {sorted(PACING_MODES)}")
    return PACING_MODES[key]


def _find_full_ffmpeg() -> Path:
    """Prefer the full imageio-ffmpeg build (Remotion's bundled ffmpeg strips filters/muxers)."""
    try:
        import imageio_ffmpeg  # type: ignore[import-not-found]

        cand = Path(imageio_ffmpeg.get_ffmpeg_exe())
        if cand.is_file():
            return cand
    except (ImportError, RuntimeError, OSError):
        pass  # imageio-ffmpeg not installed or its binary missing: Remotion's ffmpeg below
    try:
        return find_ffmpeg()
    except AudioFXError as exc:
        raise MontagePlannerError(f"ffmpeg unavailable for montage planner: {exc}") from exc


def _decode_audio_mono(audio_path: Path, sr: int = ANALYSIS_SR) -> np.ndarray:
    """Decode any audio file to mono float32 PCM in [-1, 1] via full ffmpeg (fail-closed)."""
    if not audio_path.is_file():
        raise MontagePlannerError(f"Audio file not found: {audio_path}")
    ffmpeg = _find_full_ffmpeg()

    cmd = [
        str(ffmpeg),
        "-hide_banner",
        "-loglevel", "error",
        "-i", str(audio_path),
        "-vn",
        "-ac", "1",
        "-ar", str(sr),
        "-f", "f32le",
        "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, timeout=60)
    if res.returncode != 0:
        err = res.stderr.decode("utf-8", errors="replace")[-300:]
        raise MontagePlannerError(f"ffmpeg failed decoding {audio_path.name}: {err}")
    samples = np.frombuffer(res.stdout, dtype=np.float32)
    if samples.size < sr // 4:
        raise MontagePlannerError(f"Audio too short for beat analysis ({samples.size} samples): {audio_path.name}")
    return samples.copy()


def analyze_music_beats(
    audio_path: Path | str,
    *,
    sr: int = ANALYSIS_SR,
) -> dict[str, Any]:
    """Deterministically analyze BPM, beat grid, sub-bass drops, and energy curve of a music track.

    Pure numpy/scipy STFT spectral flux + autocorrelation BPM estimation (no librosa dependency
    required; identical results across runs).
    """
    path = Path(audio_path)
    y = _decode_audio_mono(path, sr=sr)
    duration_sec = float(y.size) / float(sr)

    # 1. STFT spectral flux onset envelope
    nperseg = 1024
    hop = 256
    noverlap = nperseg - hop
    freqs, times, zxx = stft(y, fs=sr, nperseg=nperseg, noverlap=noverlap, window="hann")
    mag = np.abs(zxx)
    log_mag = np.log1p(10.0 * mag)
    flux = np.maximum(0.0, np.diff(log_mag, axis=1, prepend=log_mag[:, :1]))
    onset_env = np.mean(flux, axis=0)
    onset_env = onset_env - float(np.min(onset_env))
    max_o = float(np.max(onset_env))
    if max_o > 1e-9:
        onset_env = onset_env / max_o

    env_fps = float(sr) / float(hop)

    # 2. Sub-bass onset envelope (30..140 Hz) for cinematic drops / 808 hits
    sos_sub = butter(4, [30.0, 140.0], btype="bandpass", fs=sr, output="sos")
    y_sub = sosfiltfilt(sos_sub, y.astype(np.float64)).astype(np.float32)
    win_sub = max(1, int(round(0.06 * sr)))
    sub_rms = np.sqrt(np.convolve(y_sub * y_sub, np.ones(win_sub) / float(win_sub), mode="same") + 1e-12)
    # Downsample to onset_env grid
    frame_idx = np.clip((times * sr).astype(np.int64), 0, sub_rms.size - 1)
    sub_env = sub_rms[frame_idx]
    sub_diff = np.maximum(0.0, np.diff(sub_env, prepend=sub_env[:1]))
    if float(np.max(sub_diff)) > 1e-9:
        sub_diff = sub_diff / float(np.max(sub_diff))

    # 3. Autocorrelation BPM estimation clamped to [MIN_BPM, MAX_BPM]
    centered = onset_env - float(np.mean(onset_env))
    ac = np.correlate(centered, centered, mode="full")[centered.size - 1 :]
    min_lag = max(1, int(round((60.0 / MAX_BPM) * env_fps)))
    max_lag = min(ac.size - 1, int(round((60.0 / MIN_BPM) * env_fps)))
    if max_lag > min_lag and float(np.max(ac[min_lag : max_lag + 1])) > 0:
        best_lag = min_lag + int(np.argmax(ac[min_lag : max_lag + 1]))
        bpm = float(60.0 * env_fps / best_lag)
    else:
        bpm = 120.0
    while bpm < MIN_BPM:
        bpm *= 2.0
    while bpm > MAX_BPM:
        bpm *= 0.5
    beat_period = 60.0 / bpm

    # 4. Beat grid phase-locked to strongest onset phase
    # Test 32 candidate phase offsets in [0, beat_period) to maximize onset alignment
    best_phase = 0.0
    best_score = -1.0
    n_phases = 32
    for p_idx in range(n_phases):
        phase = beat_period * (p_idx / float(n_phases))
        grid_t = np.arange(phase, duration_sec, beat_period)
        grid_i = np.clip(np.round(grid_t * env_fps).astype(np.int64), 0, onset_env.size - 1)
        score = float(np.mean(onset_env[grid_i])) if grid_i.size > 0 else 0.0
        if score > best_score:
            best_score = score
            best_phase = phase

    beats = [round(float(t), 3) for t in np.arange(best_phase, duration_sec, beat_period)]

    # 5. Sub-bass drop peaks (spaced >= 1.2s apart, above 0.45 normalized delta)
    min_drop_dist = max(1, int(round(1.2 * env_fps)))
    drop_idx, _ = find_peaks(sub_diff, height=0.45, distance=min_drop_dist)
    sub_bass_hits = [round(float(times[i]), 3) for i in drop_idx if i < times.size]

    # 6. Macro energy curve (0.5s bins) + peak / valley classification
    bin_sec = 0.5
    n_bins = max(1, int(math.ceil(duration_sec / bin_sec)))
    energy_bins: list[dict[str, float]] = []
    raw_e = np.sqrt(np.mean(mag * mag, axis=0) + 1e-12)
    e_hi = float(np.percentile(raw_e, 95)) or 1.0
    norm_e = np.clip(raw_e / e_hi, 0.0, 1.0)
    for b in range(n_bins):
        t0 = b * bin_sec
        t1 = min(duration_sec, (b + 1) * bin_sec)
        mask = (times >= t0) & (times < t1)
        val = float(np.mean(norm_e[mask])) if np.any(mask) else 0.0
        energy_bins.append({"t_sec": round(t0 + (t1 - t0) * 0.5, 3), "energy": round(val, 4)})

    energies = [e["energy"] for e in energy_bins]
    p70 = float(np.percentile(energies, 70)) if energies else 0.7
    p30 = float(np.percentile(energies, 30)) if energies else 0.3
    peaks = [e["t_sec"] for e in energy_bins if e["energy"] >= p70]
    valleys = [e["t_sec"] for e in energy_bins if e["energy"] <= p30]

    return {
        "path": str(path),
        "duration_sec": round(duration_sec, 3),
        "bpm": round(bpm, 2),
        "beat_period_sec": round(beat_period, 4),
        "beats": beats,
        "sub_bass_hits": sub_bass_hits,
        "energy_curve": energy_bins,
        "peak_times": peaks,
        "valley_times": valleys,
    }


def extract_clause_boundaries(
    word_timings: list[dict[str, Any]] | None,
    *,
    min_pause_sec: float = 0.22,
) -> list[float]:
    """Return natural speech clause/breath timestamps from word timings.

    A timestamp qualifies as a cut-safe speech boundary when either:
      - The word ends with sentence/clause punctuation (``.``, ``!``, ``?``, ``;``, ``:``, ``—``), OR
      - The silent gap before the next word is >= ``min_pause_sec``.
    """
    if not word_timings:
        return []
    punct = (".", "!", "?", ";", ":", "—", "…")
    out: list[float] = []
    for idx, item in enumerate(word_timings):
        if not isinstance(item, dict):
            continue
        word = str(item.get("word") or item.get("text") or "").strip()
        end_t = item.get("end", item.get("end_sec"))
        if not isinstance(end_t, (int, float)):
            continue
        end_f = float(end_t)
        is_punct = any(word.endswith(p) for p in punct)
        is_pause = False
        if idx + 1 < len(word_timings) and isinstance(word_timings[idx + 1], dict):
            nxt_start = word_timings[idx + 1].get("start", word_timings[idx + 1].get("start_sec"))
            if isinstance(nxt_start, (int, float)) and (float(nxt_start) - end_f) >= min_pause_sec:
                is_pause = True
                end_f = end_f + (float(nxt_start) - end_f) * 0.45
        if is_punct or is_pause:
            if not out or (end_f - out[-1]) >= 0.35:
                out.append(round(end_f, 3))
    return out


def _energy_at(energy_curve: list[dict[str, float]] | None, t_sec: float) -> float:
    if not energy_curve:
        return 0.5
    best = min(energy_curve, key=lambda e: abs(float(e["t_sec"]) - t_sec))
    return float(best.get("energy", 0.5))


def _snap_cut_time(
    target_t: float,
    lo_t: float,
    hi_t: float,
    *,
    tolerance: float,
    sub_bass_hits: list[float],
    clause_boundaries: list[float],
    beats: list[float],
) -> tuple[float, str]:
    """Snap ``target_t`` within ``[lo_t, hi_t]`` preferring sub-bass drops -> clauses -> beats."""
    win_lo = max(lo_t, target_t - tolerance)
    win_hi = min(hi_t, target_t + tolerance)
    if win_hi < win_lo:
        return round(max(lo_t, min(hi_t, target_t)), 3), "grid"

    for label, pool in (
        ("sub_bass_drop", sub_bass_hits),
        ("speech_clause", clause_boundaries),
        ("music_beat", beats),
    ):
        cands = [t for t in pool if win_lo <= t <= win_hi]
        if cands:
            chosen = min(cands, key=lambda t: abs(t - target_t))
            return round(chosen, 3), label
    return round(max(lo_t, min(hi_t, target_t)), 3), "grid"


def plan_cinema_cuts(
    chapter_sec: float,
    candidate_shots: list[dict[str, Any]],
    *,
    mode: str = "cinematic",
    beats: list[float] | None = None,
    sub_bass_hits: list[float] | None = None,
    energy_curve: list[dict[str, float]] | None = None,
    clause_boundaries: list[float] | None = None,
    chapter_music_offset_sec: float = 0.0,
    max_shots: int = MAX_SHOTS_PER_CHAPTER,
) -> dict[str, Any]:
    """Plan a variable-rhythm, hard-cut cinema shot sequence for one chapter.

    Returns a dict with:
      - ``cut_style``: ``"hard"``
      - ``crossfade_frames``: ``0``
      - ``mode``: pacing mode name
      - ``shots``: list of ``CinemaShot``-compatible dicts with ``src``, ``duration_sec``,
        ``start_sec``, ``end_sec``, ``zoom``, ``playback_rate``, ``cut_reason``, ``slot_energy``.
      - ``audio_lead_sec`` / ``audio_lag_sec``: recommended chapter J-cut / L-cut overlaps.
    """
    if not isinstance(chapter_sec, (int, float)) or float(chapter_sec) < 1.0:
        raise MontagePlannerError(f"chapter_sec must be >= 1.0, got {chapter_sec!r}")
    if not candidate_shots:
        raise MontagePlannerError("candidate_shots must contain at least 1 shot")
    if not (1 <= max_shots <= MAX_SHOTS_PER_CHAPTER):
        raise MontagePlannerError(f"max_shots must be in 1..{MAX_SHOTS_PER_CHAPTER}, got {max_shots}")

    pm = get_pacing_mode(mode)
    total = float(chapter_sec)

    # Localize musical events to chapter-relative timestamps [0, total]
    off = float(chapter_music_offset_sec)
    rel_beats = [t - off for t in (beats or []) if off <= t <= off + total]
    rel_drops = [t - off for t in (sub_bass_hits or []) if off <= t <= off + total]
    rel_clauses = [t for t in (clause_boundaries or []) if 0.0 <= t <= total]
    rel_energy = [
        {"t_sec": round(float(e["t_sec"]) - off, 3), "energy": float(e["energy"])}
        for e in (energy_curve or [])
        if off - 1.0 <= float(e["t_sec"]) <= off + total + 1.0
    ]

    # 1. Compute variable-length editorial cut points across [0, total]
    cut_points: list[tuple[float, str]] = [(0.0, "chapter_start")]
    cur = 0.0
    while len(cut_points) < max_shots:
        remaining = total - cur
        if remaining <= pm.max_shot_sec:
            break
        # Dynamic tempo: shorter shots on high energy peaks, longer breathing shots on valleys
        local_e = _energy_at(rel_energy, cur + pm.target_shot_sec * 0.5)
        span_w = pm.max_shot_sec - pm.min_shot_sec
        desired_dur = pm.max_shot_sec - local_e * span_w
        # Ensure remainder never falls below min_shot_sec
        lo_t = cur + pm.min_shot_sec
        hi_t = min(cur + pm.max_shot_sec, total - pm.min_shot_sec)
        if hi_t < lo_t:
            break
        target_t = max(lo_t, min(hi_t, cur + desired_dur))
        snapped_t, reason = _snap_cut_time(
            target_t,
            lo_t,
            hi_t,
            tolerance=pm.snap_tolerance_sec,
            sub_bass_hits=rel_drops,
            clause_boundaries=rel_clauses,
            beats=rel_beats,
        )
        cut_points.append((snapped_t, reason))
        cur = snapped_t

    # 2. Score & normalize candidate shots (energy = flow or explicit energy in [0, 1])
    norm_pool: list[dict[str, Any]] = []
    flows = [float(s.get("flow_px_per_sec") or 0.0) for s in candidate_shots]
    max_flow = max(flows) if flows and max(flows) > 0 else 10.0
    for idx, raw in enumerate(candidate_shots):
        src = str(raw.get("src") or "").strip()
        if not src:
            raise MontagePlannerError(f"candidate_shots[{idx}] is missing 'src'")
        clip_dur = float(raw.get("clip_duration_sec") or raw.get("duration_sec") or 12.0)
        base_start = float(raw.get("start_sec") or 0.0)
        base_end = float(raw.get("end_sec") or clip_dur)
        avail = max(0.5, base_end - base_start)
        if raw.get("energy") is not None:
            e_score = max(0.0, min(1.0, float(raw["energy"])))
        elif raw.get("flow_px_per_sec") is not None:
            e_score = max(0.0, min(1.0, float(raw["flow_px_per_sec"]) / max_flow))
        else:
            e_score = 0.5
        norm_pool.append(
            {
                "src": src,
                "clip_duration_sec": round(clip_dur, 2),
                "base_start": base_start,
                "base_end": base_end,
                "avail_sec": avail,
                "energy": round(e_score, 3),
                "used_count": 0,
                "next_offset": base_start,
            }
        )

    # 3. Assign candidate shots to editorial slots (energy-matched + anti-repetition + distributed offsets)
    planned_shots: list[dict[str, Any]] = []
    prev_src: str | None = None
    n_slots = len(cut_points)

    for s_idx in range(n_slots):
        t0, cut_reason = cut_points[s_idx]
        t1 = cut_points[s_idx + 1][0] if s_idx + 1 < n_slots else total
        slot_dur = round(max(0.5, t1 - t0), 3)
        slot_e = _energy_at(rel_energy, (t0 + t1) * 0.5)

        eligible = [c for c in norm_pool if c["src"] != prev_src] if len(norm_pool) > 1 else norm_pool
        # Prefer least-used shots first, then closest energy match
        chosen = min(
            eligible,
            key=lambda c: (c["used_count"], abs(c["energy"] - slot_e)),
        )

        # Distributed offset sampling across source duration so repeated clips show fresh frames
        max_start = max(chosen["base_start"], chosen["base_end"] - slot_dur)
        start_s = chosen["next_offset"]
        if start_s > max_start:
            start_s = chosen["base_start"]
        end_s = min(chosen["base_end"], start_s + slot_dur)
        # Advance cursor by at least slot_dur + 0.5s for next reuse
        chosen["next_offset"] = round(start_s + slot_dur + 0.5, 2)
        if chosen["next_offset"] > max_start:
            chosen["next_offset"] = round(chosen["base_start"] + (chosen["avail_sec"] * 0.35), 2)
            if chosen["next_offset"] > max_start:
                chosen["next_offset"] = chosen["base_start"]
        chosen["used_count"] += 1
        prev_src = chosen["src"]

        planned_shots.append(
            {
                "src": chosen["src"],
                "kind": "video",
                "duration_sec": slot_dur,
                "start_sec": round(start_s, 2),
                "end_sec": round(end_s, 2),
                "playback_rate": 1.0,
                "zoom": 1.0,
                "clip_duration_sec": chosen["clip_duration_sec"],
                "cut_reason": cut_reason,
                "slot_energy": round(slot_e, 3),
            }
        )

    return {
        "mode": pm.name,
        "pacing": asdict(pm),
        "cut_style": "hard",
        "crossfade_frames": 0,
        "chapter_sec": round(total, 3),
        "shot_count": len(planned_shots),
        "audio_lead_sec": pm.default_j_cut_sec,
        "audio_lag_sec": pm.default_l_cut_sec,
        "shots": planned_shots,
    }


def validate_jl_cut_sec(value: Any, field_name: str) -> float:
    """Validate J-cut / L-cut audio overlap offset in ``[0.0, 1.5]`` seconds (fail-closed)."""
    if value is None:
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        raise MontagePlannerError(f"{field_name} must be a finite number in [0.0, {MAX_JL_CUT_SEC}], got {value!r}")
    f = float(value)
    if not (0.0 <= f <= MAX_JL_CUT_SEC):
        raise MontagePlannerError(f"{field_name} must be in [0.0, {MAX_JL_CUT_SEC}], got {f}")
    return round(f, 3)


def build_jlcut_audio_filter(
    segments: list[dict[str, Any]],
    *,
    micro_fade_sec: float = 0.06,
) -> dict[str, Any]:
    """Build a deterministic FFmpeg ``filter_complex`` audio mix graph with J-cuts and L-cuts.

    Each entry in ``segments`` describes one audio input stream (0-indexed) aligned to a picture
    timeline slot:
      - ``picture_start_sec`` (float >= 0)
      - ``picture_dur_sec`` (float > 0)
      - ``audio_lead_sec`` (optional float in [0, 1.5], J-cut: audio starts early before picture cut)
      - ``audio_lag_sec`` (optional float in [0, 1.5], L-cut: audio continues past picture cut)
      - ``gain`` (optional float in [0, 2.0], default 1.0)

    Returns ``{"filter_complex": str, "out_label": "[aout]", "placements": [...]}``.
    """
    if not segments:
        raise MontagePlannerError("segments must be non-empty for build_jlcut_audio_filter")
    if not (0.0 <= micro_fade_sec <= 0.5):
        raise MontagePlannerError(f"micro_fade_sec must be in [0.0, 0.5], got {micro_fade_sec}")

    chains: list[str] = []
    labels: list[str] = []
    placements: list[dict[str, float]] = []

    for idx, seg in enumerate(segments):
        pic_start = float(seg["picture_start_sec"])
        pic_dur = float(seg["picture_dur_sec"])
        if pic_start < 0.0 or pic_dur <= 0.0:
            raise MontagePlannerError(
                f"segments[{idx}] invalid picture window start={pic_start}, dur={pic_dur}"
            )
        lead = validate_jl_cut_sec(seg.get("audio_lead_sec"), f"segments[{idx}].audio_lead_sec")
        lag = validate_jl_cut_sec(seg.get("audio_lag_sec"), f"segments[{idx}].audio_lag_sec")
        gain = float(seg.get("gain", 1.0))
        if not (0.0 <= gain <= 2.0):
            raise MontagePlannerError(f"segments[{idx}].gain must be in [0.0, 2.0], got {gain}")

        # Clamp J-cut so timeline placement never goes negative
        eff_lead = min(lead, pic_start)
        audio_start = round(pic_start - eff_lead, 4)
        audio_dur = round(pic_dur + eff_lead + lag, 4)
        delay_ms = int(round(audio_start * 1000.0))

        fade = min(micro_fade_sec, audio_dur * 0.25)
        fade_out_st = max(0.0, audio_dur - fade)
        lbl = f"[as{idx}]"
        parts = [
            f"[{idx}:a]atrim=0:{audio_dur:.4f}",
            "asetpts=PTS-STARTPTS",
            f"afade=t=in:st=0:d={fade:.4f}",
            f"afade=t=out:st={fade_out_st:.4f}:d={fade:.4f}",
        ]
        if abs(gain - 1.0) > 1e-4:
            parts.append(f"volume={gain:.4f}")
        if delay_ms > 0:
            parts.append(f"adelay={delay_ms}|{delay_ms}")
        chains.append(",".join(parts) + lbl)
        labels.append(lbl)
        placements.append(
            {
                "index": idx,
                "audio_start_sec": audio_start,
                "audio_end_sec": round(audio_start + audio_dur, 4),
                "effective_j_cut_sec": round(eff_lead, 3),
                "effective_l_cut_sec": round(lag, 3),
            }
        )

    if len(labels) == 1:
        chains.append(f"{labels[0]}anull[aout]")
    else:
        chains.append(f"{''.join(labels)}amix=inputs={len(labels)}:duration=longest:normalize=0[aout]")

    return {
        "filter_complex": ";".join(chains),
        "out_label": "[aout]",
        "placements": placements,
    }


def apply_montage_plan_to_deck(
    deck: dict[str, Any],
    *,
    music_path: Path | None = None,
    mode: str = "cinematic",
    enable_jl_cuts: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return a copy of ``deck`` with cinema_clip slides upgraded to hard-cut montage rhythm."""
    out_deck = json.loads(json.dumps(deck))
    beat_info = analyze_music_beats(music_path) if music_path is not None else None
    pm = get_pacing_mode(mode)

    cursor_sec = 0.0
    chapter_plans: list[dict[str, Any]] = []
    slides = out_deck.get("slides") or []

    for idx, slide in enumerate(slides):
        if not isinstance(slide, dict):
            continue
        dur_est = float(slide.get("duration_sec") or 0.0)
        if dur_est <= 0.0:
            words = len(str(slide.get("voice_text") or "").split())
            dur_est = max(6.0, round(words / 2.2, 2))

        if slide.get("type") == "cinema_clip" and isinstance(slide.get("cinema"), dict):
            cc = slide["cinema"]
            pool = list(cc.get("shots") or [])
            if not pool and cc.get("src"):
                pool = [{"src": cc["src"], "clip_duration_sec": cc.get("clip_duration_sec") or 12.0}]
            video_pool = [
                s for s in pool
                if isinstance(s, dict) and Path(str(s.get("src") or "")).suffix.lower() in {".mp4", ".mov", ".webm"}
            ]
            if video_pool:
                plan = plan_cinema_cuts(
                    dur_est,
                    video_pool,
                    mode=pm.name,
                    beats=beat_info["beats"] if beat_info else None,
                    sub_bass_hits=beat_info["sub_bass_hits"] if beat_info else None,
                    energy_curve=beat_info["energy_curve"] if beat_info else None,
                    chapter_music_offset_sec=cursor_sec,
                )
                cc.pop("src", None)
                cc["cut_style"] = "hard"
                cc["crossfade_frames"] = 0
                cc["shots"] = [
                    {
                        "src": sh["src"],
                        "kind": "video",
                        "duration_sec": sh["duration_sec"],
                        "start_sec": sh["start_sec"],
                        "end_sec": sh["end_sec"],
                        "playback_rate": sh["playback_rate"],
                        "zoom": sh["zoom"],
                    }
                    for sh in plan["shots"]
                ]
                if enable_jl_cuts:
                    if idx > 0:
                        slide["audio_lead_sec"] = pm.default_j_cut_sec
                    if idx < len(slides) - 1:
                        slide["audio_lag_sec"] = pm.default_l_cut_sec
                chapter_plans.append({"slide_id": slide.get("id"), **plan})

        cursor_sec += dur_est

    report = {
        "mode": pm.name,
        "music_bpm": beat_info["bpm"] if beat_info else None,
        "chapters_planned": len(chapter_plans),
        "total_shots": sum(c["shot_count"] for c in chapter_plans),
        "chapters": chapter_plans,
    }
    return out_deck, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DUP Presenter Phase 2 Cinema Montage & Beat/J-L-Cut Planner")
    parser.add_argument("--audio", default="", help="Music track to analyze BPM/beats/energy")
    parser.add_argument("--deck", default="", help="Optional deck JSON to apply montage rhythm to")
    parser.add_argument("--out", default="", help="Optional output deck JSON path")
    parser.add_argument("--mode", default="cinematic", choices=sorted(PACING_MODES), help="Editorial pacing mode")
    parser.add_argument("--json", action="store_true", help="Emit JSON summary")
    args = parser.parse_args(argv)

    try:
        if args.deck:
            deck_path = Path(args.deck)
            deck = json.loads(deck_path.read_text(encoding="utf-8"))
            music_path = Path(args.audio) if args.audio else None
            if music_path is None and isinstance(deck.get("music"), dict) and deck["music"].get("file"):
                cand = ROOT / "public" / "music" / str(deck["music"]["file"])
                if cand.is_file():
                    music_path = cand
            updated, rep = apply_montage_plan_to_deck(deck, music_path=music_path, mode=args.mode)
            if args.out:
                out_p = Path(args.out)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps(updated, ensure_ascii=False, indent=2), encoding="utf-8")
            if args.json:
                print(json.dumps(rep, ensure_ascii=False, indent=2))
            else:
                print(
                    f"[montage] mode={rep['mode']} bpm={rep['music_bpm']} "
                    f"chapters={rep['chapters_planned']} total_shots={rep['total_shots']}"
                )
            return 0

        if args.audio:
            info = analyze_music_beats(Path(args.audio))
            if args.json:
                print(json.dumps(info, ensure_ascii=False, indent=2))
            else:
                print(
                    f"[beats] {Path(args.audio).name}: dur={info['duration_sec']}s bpm={info['bpm']} "
                    f"beats={len(info['beats'])} drops={len(info['sub_bass_hits'])}"
                )
            return 0

        parser.error("Provide --audio or --deck")
    except (MontagePlannerError, OSError, ValueError) as exc:
        print(f"[montage] FAIL: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
