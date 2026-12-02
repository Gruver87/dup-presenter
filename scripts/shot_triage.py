#!/usr/bin/env python3
"""Phase 1 — Shot Ingest Triage & Motion Gate for DUP Presenter (fail-closed).

Inspects cinema video shots BEFORE assembly / TTS / Remotion rendering so dead stills,
fake ``zoompan`` Ken-Burns videos, crushed-black renders, and low-res / low-bitrate clips
are rejected or trimmed at ingest instead of wasting a full render.

Measurements per shot:
  1. Stream metadata via ``ffprobe`` (width, height, fps, duration, bitrate, codec, pix_fmt).
  2. Per-frame luma percentiles (p5 / p50 / p95), mean luma, dark-frame ratio, highlight clipping.
  3. Dense Farneback optical flow (``cv2.calcOpticalFlowFarneback``) + 6-parameter global affine
     flow regression (OLS) + affine-warped interior pixel residual.
     - Distinguishes genuine 3D parallax / object motion from a static still or ``ffmpeg zoompan``
       (on a pure zoom/pan still, global affine flow explains ~95%+ of the flow field and the
       warp-compensated interior pixel difference collapses to near zero).
  4. Contiguous valid-span finder -> emits ``PASS``, ``TRIM`` (with exact ``recommended_trim``
     ``start_sec`` / ``end_sec``), or ``REJECT`` (with explicit machine-readable ``reasons``).
  5. Labeled 6-frame contact strip (``work/triage/<sha16>/strip.png``) + SHA-256 cached JSON report.

CLI:
    python scripts/shot_triage.py public/cinema/dup_00_solar_intro_hd.mp4 --profile cinema --strip
    python scripts/shot_triage.py decks/dup-labs-universe-director-cut.json --profile cinema --strict
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image, ImageDraw

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from audio_fx import AudioFXError, find_ffprobe  # noqa: E402

ROOT = SCRIPTS_DIR.parent
PUBLIC_DIR = ROOT / "public"
WORK_DIR = ROOT / "work"
TRIAGE_CACHE_DIR = WORK_DIR / "triage"
SCHEMA_VERSION = "dup-shot-triage/1"

LOG = logging.getLogger("dup.shot_triage")

ANALYSIS_WIDTH = 320
DEFAULT_SAMPLE_COUNT = 12
STRIP_TILES = 6
STRIP_TILE_W = 480
STRIP_TILE_H = 270
STRIP_HEADER_H = 26


class ShotTriageError(RuntimeError):
    """Raised when shot triage fails closed (unreadable asset or rejected shot)."""


@dataclass(frozen=True)
class TriageThresholds:
    """Explicit fail-closed thresholds for a triage profile."""

    profile: str
    min_width: int
    min_height: int
    min_bitrate_bps: int
    min_duration_sec: float
    min_hold_sec: float
    min_luma_p95: float
    min_luma_mean: float
    max_dark_frame_ratio: float
    # Motion floors (measured at ANALYSIS_WIDTH=320, normalized per second)
    min_flow_px_per_sec: float
    min_frame_diff_per_sec: float
    # Anti-zoompan thresholds: a pure global zoom/pan still has high affine R^2 AND tiny
    # non-affine flow AND tiny warp-compensated interior pixel residual.
    zoompan_affine_r2_ceiling: float
    zoompan_max_non_affine_ratio: float
    zoompan_max_warp_residual: float


PROFILES: dict[str, TriageThresholds] = {
    "cinema": TriageThresholds(
        profile="cinema",
        min_width=1920,
        min_height=1080,
        min_bitrate_bps=1_200_000,
        min_duration_sec=1.0,
        min_hold_sec=1.5,
        min_luma_p95=28.0,
        min_luma_mean=9.0,
        max_dark_frame_ratio=0.25,
        min_flow_px_per_sec=0.45,
        min_frame_diff_per_sec=0.80,
        zoompan_affine_r2_ceiling=0.90,
        zoompan_max_non_affine_ratio=0.28,
        zoompan_max_warp_residual=8.5,
    ),
    "standard": TriageThresholds(
        profile="standard",
        min_width=1280,
        min_height=720,
        min_bitrate_bps=400_000,
        min_duration_sec=0.8,
        min_hold_sec=1.0,
        min_luma_p95=22.0,
        min_luma_mean=7.0,
        max_dark_frame_ratio=0.30,
        min_flow_px_per_sec=0.35,
        min_frame_diff_per_sec=0.60,
        zoompan_affine_r2_ceiling=0.92,
        zoompan_max_non_affine_ratio=0.25,
        zoompan_max_warp_residual=7.5,
    ),
}


def get_thresholds(profile: str = "cinema") -> TriageThresholds:
    """Return validated triage thresholds for ``profile`` (``cinema`` | ``standard``)."""
    key = str(profile or "cinema").strip().lower()
    if key not in PROFILES:
        raise ShotTriageError(f"Unknown shot triage profile {profile!r}; allowed: {sorted(PROFILES)}")
    return PROFILES[key]


def file_sha256(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Streamed SHA-256 digest of a media file."""
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            buf = fh.read(chunk_size)
            if not buf:
                break
            h.update(buf)
    return h.hexdigest()


def probe_video_stream(video_path: Path) -> dict[str, Any]:
    """Probe video stream dimensions, fps, duration, bitrate, and codec via ffprobe (fail-closed)."""
    if not video_path.is_file():
        raise ShotTriageError(f"Video file not found: {video_path}")
    try:
        ffprobe = find_ffprobe()
    except AudioFXError as exc:
        raise ShotTriageError(f"ffprobe unavailable: {exc}") from exc

    cmd = [
        str(ffprobe),
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,avg_frame_rate,codec_name,pix_fmt,bit_rate,duration",
        "-show_entries", "format=duration,bit_rate,size",
        "-of", "json",
        str(video_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    if res.returncode != 0:
        raise ShotTriageError(f"ffprobe failed on {video_path} (exit={res.returncode}): {res.stderr.strip()[:240]}")

    try:
        data = json.loads(res.stdout or "{}")
        streams = data.get("streams") or []
        fmt = data.get("format") or {}
        if not streams:
            raise ShotTriageError(f"No video stream in {video_path}")
        st = streams[0]
        width = int(st["width"])
        height = int(st["height"])
    except (ValueError, KeyError, TypeError) as exc:
        raise ShotTriageError(f"Malformed ffprobe output for {video_path}: {exc}") from exc

    def _parse_rate(val: Any) -> float:
        s = str(val or "").strip()
        if "/" in s:
            num, den = s.split("/", 1)
            d = float(den)
            return float(num) / d if d > 0 else 0.0
        try:
            return float(s)
        except ValueError:
            return 0.0

    fps = _parse_rate(st.get("avg_frame_rate")) or _parse_rate(st.get("r_frame_rate"))
    dur_raw = st.get("duration") or fmt.get("duration") or 0.0
    try:
        duration_sec = float(dur_raw)
    except (ValueError, TypeError):
        duration_sec = 0.0

    br_raw = st.get("bit_rate") or fmt.get("bit_rate") or 0
    try:
        bitrate_bps = int(float(br_raw))
    except (ValueError, TypeError):
        bitrate_bps = 0

    if bitrate_bps <= 0 and duration_sec > 0:
        size_bytes = int(fmt.get("size") or video_path.stat().st_size)
        bitrate_bps = int(round((size_bytes * 8.0) / duration_sec))

    if width <= 0 or height <= 0 or duration_sec <= 0:
        raise ShotTriageError(f"Invalid video metadata for {video_path}: {width}x{height}, {duration_sec}s")

    return {
        "width": width,
        "height": height,
        "fps": round(fps, 3) if fps > 0 else 0.0,
        "duration_sec": round(duration_sec, 3),
        "bitrate_bps": bitrate_bps,
        "codec": str(st.get("codec_name") or ""),
        "pix_fmt": str(st.get("pix_fmt") or ""),
    }


def _sample_timestamps(start_sec: float, end_sec: float, count: int) -> list[float]:
    """Return ``count`` evenly-spaced timestamps strictly inside ``[start_sec, end_sec]``."""
    span = max(0.0, end_sec - start_sec)
    if count <= 1 or span <= 0.05:
        return [round(start_sec + span * 0.5, 4)]
    margin = min(0.08, span * 0.03)
    lo = start_sec + margin
    hi = max(lo, end_sec - margin)
    return [round(lo + (hi - lo) * (i / (count - 1)), 4) for i in range(count)]


def _read_sampled_frames(
    video_path: Path,
    timestamps: list[float],
    *,
    analysis_width: int = ANALYSIS_WIDTH,
) -> list[tuple[float, np.ndarray, np.ndarray]]:
    """Decode frames at ``timestamps`` using OpenCV; returns ``[(t_sec, gray_small, rgb_full)]``."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise ShotTriageError(f"OpenCV failed to open video: {video_path}")
    try:
        frames: list[tuple[float, np.ndarray, np.ndarray]] = []
        for ts in timestamps:
            cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
            ok, bgr = cap.read()
            if not ok or bgr is None or bgr.size == 0:
                continue
            h, w = bgr.shape[:2]
            if w <= 0 or h <= 0:
                continue
            scale = analysis_width / float(w)
            target_h = max(32, int(round(h * scale)) & ~1)
            small_bgr = cv2.resize(bgr, (analysis_width, target_h), interpolation=cv2.INTER_AREA)
            gray = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2GRAY)
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            frames.append((ts, gray, rgb))
        if not frames:
            raise ShotTriageError(f"Decoded zero readable frames from {video_path}")
        return frames
    finally:
        cap.release()


def _analyze_pair_motion(prev_gray: np.ndarray, curr_gray: np.ndarray, dt_sec: float) -> dict[str, float]:
    """Compute dense optical flow + 6-param affine-regression residual between two frames.

    On a static still with ``ffmpeg zoompan`` (pure zoom + pan), the optical flow field
    ``(u, v)`` is globally affine: ``u = a0*x + a1*y + a2``, ``v = b0*x + b1*y + b2``.
    Fitting that affine field via OLS and warping ``prev_gray`` into ``curr_gray`` yields:
      - ``affine_r2`` near 1.0
      - ``non_affine_ratio`` near 0.0
      - ``warp_residual_luma`` (interior 80% crop, excluding edge borders) near 0.0
    Genuine 3D parallax, rotating/deforming objects, fluid/particles, or lighting evolution
    produce significantly higher non-affine residual flow and/or warp-compensated pixel delta.
    """
    dt = max(dt_sec, 1e-3)
    diff_raw = float(np.mean(np.abs(curr_gray.astype(np.float32) - prev_gray.astype(np.float32))))
    frame_diff_per_sec = diff_raw / dt

    flow = cv2.calcOpticalFlowFarneback(
        prev_gray,
        curr_gray,
        None,
        pyr_scale=0.5,
        levels=3,
        winsize=15,
        iterations=3,
        poly_n=5,
        poly_sigma=1.2,
        flags=0,
    )
    h, w = prev_gray.shape[:2]
    # Use interior 80% region to avoid border crop/padding artifacts from zoompan or camera edges
    my, mx = max(4, int(h * 0.10)), max(4, int(w * 0.10))
    u = flow[my : h - my, mx : w - mx, 0].astype(np.float64)
    v = flow[my : h - my, mx : w - mx, 1].astype(np.float64)
    mag = np.hypot(u, v)
    flow_med = float(np.median(mag))
    flow_p90 = float(np.percentile(mag, 90))
    flow_px_per_sec = flow_p90 / dt

    # Fit global 6-parameter affine model to (u, v) via deterministic least squares
    ih, iw = u.shape
    ys, xs = np.mgrid[0:ih, 0:iw]
    xn = (xs.astype(np.float64) - iw * 0.5) / max(iw * 0.5, 1.0)
    yn = (ys.astype(np.float64) - ih * 0.5) / max(ih * 0.5, 1.0)
    design = np.column_stack([xn.ravel(), yn.ravel(), np.ones(ih * iw, dtype=np.float64)])
    u_flat = u.ravel()
    v_flat = v.ravel()
    cu, _, _, _ = np.linalg.lstsq(design, u_flat, rcond=None)
    cv_, _, _, _ = np.linalg.lstsq(design, v_flat, rcond=None)
    u_hat = design @ cu
    v_hat = design @ cv_

    res_u = u_flat - u_hat
    res_v = v_flat - v_hat
    ss_res = float(np.sum(res_u * res_u + res_v * res_v))
    ss_tot = float(np.sum((u_flat - np.mean(u_flat)) ** 2 + (v_flat - np.mean(v_flat)) ** 2))
    # Also compute total flow energy relative to zero (for pure translation where variance=0)
    flow_energy = float(np.sum(u_flat * u_flat + v_flat * v_flat))
    denom = max(ss_tot, flow_energy, 1e-9)
    affine_r2 = max(0.0, min(1.0, 1.0 - (ss_res / denom)))

    non_affine_mag = np.hypot(res_u, res_v)
    mean_mag = float(np.mean(mag))
    non_affine_ratio = float(np.mean(non_affine_mag)) / max(mean_mag, 1e-6) if mean_mag > 0.05 else 0.0
    non_affine_px_per_sec = float(np.percentile(non_affine_mag, 90)) / dt

    # Warp prev_gray forward using the fitted global affine matrix and measure interior residual
    # Map full-image coordinates (X, Y) -> (X + u_full, Y + v_full)
    cx_full = mx + iw * 0.5
    cy_full = my + ih * 0.5
    sx_inv = 1.0 / max(iw * 0.5, 1.0)
    sy_inv = 1.0 / max(ih * 0.5, 1.0)
    a00 = 1.0 + cu[0] * sx_inv
    a01 = cu[1] * sy_inv
    a02 = cu[2] - cu[0] * cx_full * sx_inv - cu[1] * cy_full * sy_inv
    a10 = cv_[0] * sx_inv
    a11 = 1.0 + cv_[1] * sy_inv
    a12 = cv_[2] - cv_[0] * cx_full * sx_inv - cv_[1] * cy_full * sy_inv
    mat = np.array([[a00, a01, a02], [a10, a11, a12]], dtype=np.float32)
    warped_prev = cv2.warpAffine(prev_gray, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    interior_diff = np.abs(
        curr_gray[my : h - my, mx : w - mx].astype(np.float32)
        - warped_prev[my : h - my, mx : w - mx].astype(np.float32)
    )
    warp_residual_luma = float(np.mean(interior_diff))

    return {
        "dt_sec": round(dt, 4),
        "frame_diff_per_sec": round(frame_diff_per_sec, 4),
        "flow_med_px": round(flow_med, 4),
        "flow_px_per_sec": round(flow_px_per_sec, 4),
        "affine_r2": round(affine_r2, 4),
        "non_affine_ratio": round(non_affine_ratio, 4),
        "non_affine_px_per_sec": round(non_affine_px_per_sec, 4),
        "warp_residual_luma": round(warp_residual_luma, 4),
    }


def _find_best_valid_span(
    timestamps: list[float],
    valid_flags: list[bool],
    clip_start: float,
    clip_end: float,
) -> tuple[float, float] | None:
    """Find the longest contiguous span ``(start_sec, end_sec)`` where frames pass luma & motion."""
    if not timestamps or len(timestamps) != len(valid_flags):
        return None
    n = len(timestamps)
    best: tuple[int, int] | None = None
    cur_start: int | None = None
    for i, ok in enumerate(valid_flags):
        if ok:
            if cur_start is None:
                cur_start = i
        else:
            if cur_start is not None:
                if best is None or (i - 1 - cur_start) > (best[1] - best[0]):
                    best = (cur_start, i - 1)
                cur_start = None
    if cur_start is not None:
        if best is None or (n - 1 - cur_start) > (best[1] - best[0]):
            best = (cur_start, n - 1)
    if best is None:
        return None
    i0, i1 = best
    t0 = clip_start if i0 == 0 else timestamps[i0]
    t1 = clip_end if i1 == n - 1 else timestamps[i1]
    return round(t0, 2), round(t1, 2)


def _render_contact_strip(
    frames: list[tuple[float, np.ndarray, np.ndarray]],
    frame_stats: list[dict[str, Any]],
    out_path: Path,
    *,
    title: str = "",
) -> Path:
    """Write a labeled 3x2 (6-tile) contact strip PNG for fast visual / Vision QA inspection."""
    n = len(frames)
    if n <= STRIP_TILES:
        indices = list(range(n))
    else:
        indices = [int(round(i * (n - 1) / (STRIP_TILES - 1))) for i in range(STRIP_TILES)]

    cols = 3
    rows = max(1, math.ceil(len(indices) / cols))
    banner_h = 30 if title else 0
    tile_total_h = STRIP_TILE_H + STRIP_HEADER_H
    sheet = Image.new("RGB", (cols * STRIP_TILE_W, banner_h + rows * tile_total_h), (16, 18, 22))
    draw = ImageDraw.Draw(sheet)

    if title:
        draw.rectangle([0, 0, sheet.width, banner_h], fill=(24, 28, 36))
        draw.text((10, 8), title[:140], fill=(230, 236, 245))

    for slot, idx in enumerate(indices):
        ts, _gray, rgb = frames[idx]
        st = frame_stats[idx]
        r = slot // cols
        c = slot % cols
        x0 = c * STRIP_TILE_W
        y0 = banner_h + r * tile_total_h

        is_dark = bool(st.get("is_dark"))
        hdr_bg = (96, 28, 28) if is_dark else (28, 32, 40)
        draw.rectangle([x0, y0, x0 + STRIP_TILE_W, y0 + STRIP_HEADER_H], fill=hdr_bg)
        label = (
            f"t={ts:05.2f}s | p50={st['luma_p50']:.0f} p95={st['luma_p95']:.0f} "
            f"| flow={st.get('flow_px_per_sec', 0.0):.1f}"
            + (" [DARK]" if is_dark else "")
        )
        draw.text((x0 + 8, y0 + 6), label, fill=(235, 240, 248))

        img = Image.fromarray(rgb)
        img = img.resize((STRIP_TILE_W, STRIP_TILE_H), Image.Resampling.LANCZOS)
        sheet.paste(img, (x0, y0 + STRIP_HEADER_H))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.png")
    sheet.save(tmp, format="PNG")
    tmp.replace(out_path)
    return out_path


def triage_shot(
    video_path: Path | str,
    *,
    profile: str = "cinema",
    start_sec: float | None = None,
    end_sec: float | None = None,
    sample_count: int = DEFAULT_SAMPLE_COUNT,
    write_strip: bool = True,
    use_cache: bool = True,
    cache_dir: Path = TRIAGE_CACHE_DIR,
) -> dict[str, Any]:
    """Run full fail-closed shot triage on a single video file.

    Returns a structured report dict with:
      - ``verdict``: ``"PASS"`` | ``"TRIM"`` | ``"REJECT"``
      - ``reasons``: list of machine-readable rejection/trim reason codes
      - ``stream``: ffprobe metadata
      - ``luma``: clip-level p5/p50/p95/mean/dark_frame_ratio/highlight_clip_ratio
      - ``motion``: optical flow, frame diff, affine R^2, non-affine ratio, warp residual
      - ``recommended_trim``: ``{"start_sec": ..., "end_sec": ...}`` when ``TRIM``
      - ``strip_path``: path to 6-frame labeled contact strip PNG (if ``write_strip=True``)
    """
    path = Path(video_path)
    if not path.is_file():
        raise ShotTriageError(f"Video shot not found: {path}")

    thr = get_thresholds(profile)
    stream = probe_video_stream(path)
    digest = file_sha256(path)

    clip_start = max(0.0, float(start_sec)) if start_sec is not None else 0.0
    clip_end = min(stream["duration_sec"], float(end_sec)) if end_sec is not None else stream["duration_sec"]
    if clip_end <= clip_start:
        raise ShotTriageError(
            f"Invalid analysis window [{clip_start}, {clip_end}] for {path.name} (duration={stream['duration_sec']}s)"
        )

    cache_key = hashlib.sha256(
        f"{SCHEMA_VERSION}|{digest}|{thr.profile}|{clip_start:.3f}|{clip_end:.3f}|{sample_count}".encode("utf-8")
    ).hexdigest()[:16]
    shot_cache_dir = cache_dir / cache_key
    cache_json = shot_cache_dir / "triage.json"
    strip_file = shot_cache_dir / "strip.png"

    if use_cache and cache_json.is_file():
        try:
            cached = json.loads(cache_json.read_text(encoding="utf-8"))
            if cached.get("schema") == SCHEMA_VERSION and cached.get("sha256") == digest:
                if not write_strip or (cached.get("strip_path") and Path(cached["strip_path"]).is_file()):
                    cached["cached"] = True
                    return cached
        except (OSError, ValueError):
            pass

    effective_dur = clip_end - clip_start
    n_samples = max(4, min(int(sample_count), max(4, int(math.ceil(effective_dur * 2.0)))))
    timestamps = _sample_timestamps(clip_start, clip_end, n_samples)
    frames = _read_sampled_frames(path, timestamps)

    # 1. Per-frame luma statistics
    frame_stats: list[dict[str, Any]] = []
    for ts, gray, _rgb in frames:
        p5, p50, p95 = [float(v) for v in np.percentile(gray, [5, 50, 95])]
        mean_luma = float(np.mean(gray))
        clip_hi = float(np.mean(gray >= 252))
        is_dark = (p95 < thr.min_luma_p95) or (mean_luma < thr.min_luma_mean)
        frame_stats.append(
            {
                "t_sec": round(ts, 3),
                "luma_p5": round(p5, 2),
                "luma_p50": round(p50, 2),
                "luma_p95": round(p95, 2),
                "mean_luma": round(mean_luma, 2),
                "highlight_clip_ratio": round(clip_hi, 4),
                "is_dark": is_dark,
                "flow_px_per_sec": 0.0,
            }
        )

    # 2. Pairwise optical flow & anti-zoompan analysis
    pair_metrics: list[dict[str, float]] = []
    for i in range(len(frames) - 1):
        t0, g0, _ = frames[i]
        t1, g1, _ = frames[i + 1]
        pm = _analyze_pair_motion(g0, g1, t1 - t0)
        pair_metrics.append(pm)
        frame_stats[i]["flow_px_per_sec"] = pm["flow_px_per_sec"]
        if i == len(frames) - 2:
            frame_stats[i + 1]["flow_px_per_sec"] = pm["flow_px_per_sec"]

    luma_summary = {
        "p5": round(float(np.median([s["luma_p5"] for s in frame_stats])), 2),
        "p50": round(float(np.median([s["luma_p50"] for s in frame_stats])), 2),
        "p95": round(float(np.median([s["luma_p95"] for s in frame_stats])), 2),
        "mean": round(float(np.mean([s["mean_luma"] for s in frame_stats])), 2),
        "dark_frame_count": sum(1 for s in frame_stats if s["is_dark"]),
        "dark_frame_ratio": round(sum(1 for s in frame_stats if s["is_dark"]) / float(len(frame_stats)), 4),
        "highlight_clip_ratio": round(float(np.mean([s["highlight_clip_ratio"] for s in frame_stats])), 4),
    }

    if pair_metrics:
        motion_summary = {
            "median_flow_px_per_sec": round(float(np.median([p["flow_px_per_sec"] for p in pair_metrics])), 4),
            "p90_flow_px_per_sec": round(float(np.percentile([p["flow_px_per_sec"] for p in pair_metrics], 90)), 4),
            "median_frame_diff_per_sec": round(float(np.median([p["frame_diff_per_sec"] for p in pair_metrics])), 4),
            "median_affine_r2": round(float(np.median([p["affine_r2"] for p in pair_metrics])), 4),
            "median_non_affine_ratio": round(float(np.median([p["non_affine_ratio"] for p in pair_metrics])), 4),
            "median_non_affine_px_per_sec": round(
                float(np.median([p["non_affine_px_per_sec"] for p in pair_metrics])), 4
            ),
            "median_warp_residual_luma": round(float(np.median([p["warp_residual_luma"] for p in pair_metrics])), 4),
        }
    else:
        motion_summary = {
            "median_flow_px_per_sec": 0.0,
            "p90_flow_px_per_sec": 0.0,
            "median_frame_diff_per_sec": 0.0,
            "median_affine_r2": 1.0,
            "median_non_affine_ratio": 0.0,
            "median_non_affine_px_per_sec": 0.0,
            "median_warp_residual_luma": 0.0,
        }

    # 3. Fail-closed rule evaluation
    hard_reasons: list[str] = []
    trim_reasons: list[str] = []

    if stream["width"] < thr.min_width or stream["height"] < thr.min_height:
        hard_reasons.append(
            f"low_resolution:{stream['width']}x{stream['height']}<{thr.min_width}x{thr.min_height}"
        )
    if stream["bitrate_bps"] < thr.min_bitrate_bps:
        hard_reasons.append(f"low_bitrate:{stream['bitrate_bps']}<{thr.min_bitrate_bps}")
    if effective_dur < thr.min_duration_sec:
        hard_reasons.append(f"too_short:{effective_dur:.2f}s<{thr.min_duration_sec:.2f}s")

    # Static / dead clip check
    is_static = (
        motion_summary["median_flow_px_per_sec"] < thr.min_flow_px_per_sec
        and motion_summary["median_frame_diff_per_sec"] < thr.min_frame_diff_per_sec
    )
    if is_static:
        hard_reasons.append(
            f"static_video:flow={motion_summary['median_flow_px_per_sec']:.2f}px/s,"
            f"diff={motion_summary['median_frame_diff_per_sec']:.2f}/s"
        )

    # Fake zoompan / Ken Burns check (moving globally via affine scale/pan, zero true parallax/change)
    is_zoompan_fake = (
        not is_static
        and motion_summary["median_affine_r2"] >= thr.zoompan_affine_r2_ceiling
        and motion_summary["median_non_affine_ratio"] <= thr.zoompan_max_non_affine_ratio
        and motion_summary["median_warp_residual_luma"] <= thr.zoompan_max_warp_residual
    )
    if is_zoompan_fake:
        hard_reasons.append(
            f"zoompan_fake_motion:affine_r2={motion_summary['median_affine_r2']:.3f},"
            f"non_affine={motion_summary['median_non_affine_ratio']:.3f},"
            f"warp_res={motion_summary['median_warp_residual_luma']:.2f}"
        )

    # Dark / black frame check -> distinguish full dark REJECT vs edge-dark TRIM
    recommended_trim: dict[str, float] | None = None
    valid_flags = [
        (not st["is_dark"])
        and (
            st["flow_px_per_sec"] >= thr.min_flow_px_per_sec * 0.5
            or motion_summary["median_frame_diff_per_sec"] >= thr.min_frame_diff_per_sec
        )
        for st in frame_stats
    ]
    best_span = _find_best_valid_span([s["t_sec"] for s in frame_stats], valid_flags, clip_start, clip_end)

    if luma_summary["dark_frame_ratio"] > thr.max_dark_frame_ratio or luma_summary["dark_frame_count"] > 0:
        if luma_summary["dark_frame_ratio"] > thr.max_dark_frame_ratio:
            if best_span is not None and (best_span[1] - best_span[0]) >= thr.min_hold_sec and not hard_reasons:
                recommended_trim = {"start_sec": best_span[0], "end_sec": best_span[1]}
                trim_reasons.append(
                    f"dark_edge_frames:{luma_summary['dark_frame_count']}/{len(frame_stats)}"
                )
            else:
                hard_reasons.append(
                    f"dark_or_black_footage:dark_ratio={luma_summary['dark_frame_ratio']:.2f},"
                    f"p50={luma_summary['p50']:.1f},p95={luma_summary['p95']:.1f}"
                )
        elif (
            luma_summary["dark_frame_count"] > 0
            and best_span is not None
            and (best_span[0] > clip_start + 0.15 or best_span[1] < clip_end - 0.15)
            and (best_span[1] - best_span[0]) >= thr.min_hold_sec
            and not hard_reasons
        ):
            recommended_trim = {"start_sec": best_span[0], "end_sec": best_span[1]}
            trim_reasons.append(f"dark_edge_frames:{luma_summary['dark_frame_count']}/{len(frame_stats)}")

    if hard_reasons:
        verdict = "REJECT"
        reasons = hard_reasons + trim_reasons
    elif recommended_trim is not None:
        verdict = "TRIM"
        reasons = trim_reasons
    else:
        verdict = "PASS"
        reasons = []

    strip_out: str | None = None
    if write_strip:
        title = (
            f"{path.name} | {verdict} | {stream['width']}x{stream['height']} "
            f"| flow={motion_summary['median_flow_px_per_sec']:.2f} "
            f"| r2={motion_summary['median_affine_r2']:.2f} | res={motion_summary['median_warp_residual_luma']:.2f}"
        )
        strip_out = str(_render_contact_strip(frames, frame_stats, strip_file, title=title))

    report: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "path": str(path),
        "name": path.name,
        "sha256": digest,
        "profile": thr.profile,
        "window": {"start_sec": round(clip_start, 3), "end_sec": round(clip_end, 3)},
        "verdict": verdict,
        "reasons": reasons,
        "recommended_trim": recommended_trim,
        "stream": stream,
        "luma": luma_summary,
        "motion": motion_summary,
        "thresholds": asdict(thr),
        "samples": frame_stats,
        "strip_path": strip_out,
        "cached": False,
    }

    if use_cache:
        shot_cache_dir.mkdir(parents=True, exist_ok=True)
        tmp_j = cache_json.with_suffix(".tmp.json")
        tmp_j.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp_j.replace(cache_json)

    return report


def triage_deck_shots(
    deck: dict[str, Any],
    *,
    public_dir: Path = PUBLIC_DIR,
    profile: str = "cinema",
    write_strips: bool = True,
    enforce: bool = True,
    use_cache: bool = True,
    cache_dir: Path = TRIAGE_CACHE_DIR,
) -> dict[str, Any]:
    """Triage every video shot referenced by ``cinema_clip`` slides in a deck.

    When ``enforce=True`` (default, fail-closed), raises ``ShotTriageError`` if any video shot
    produces ``verdict == "REJECT"``. ``TRIM`` verdicts are reported in ``trimmed`` so callers
    can apply or review exact ``start_sec``/``end_sec`` bounds.
    """
    results: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    trimmed: list[dict[str, Any]] = []

    for slide in deck.get("slides") or []:
        if not isinstance(slide, dict) or slide.get("type") != "cinema_clip":
            continue
        sid = str(slide.get("id") or "?")
        cc = slide.get("cinema") or {}
        if not isinstance(cc, dict):
            continue

        entries: list[tuple[str, dict[str, Any]]] = []
        if isinstance(cc.get("shots"), list):
            for idx, sh in enumerate(cc["shots"]):
                if isinstance(sh, dict):
                    entries.append((f"{sid}.shots[{idx}]", sh))
        elif cc.get("src"):
            entries.append((f"{sid}.cinema", cc))

        for label, item in entries:
            rel = str(item.get("src") or "").strip()
            if not rel:
                continue
            ext = Path(rel).suffix.lower()
            if ext not in {".mp4", ".mov", ".webm", ".mkv"}:
                continue
            clip_path = public_dir / rel
            rep = triage_shot(
                clip_path,
                profile=profile,
                start_sec=item.get("start_sec"),
                end_sec=item.get("end_sec"),
                write_strip=write_strips,
                use_cache=use_cache,
                cache_dir=cache_dir,
            )
            rep["slide_ref"] = label
            rep["rel_path"] = rel
            results.append(rep)
            if rep["verdict"] == "REJECT":
                rejected.append(rep)
            elif rep["verdict"] == "TRIM":
                trimmed.append(rep)

    summary = {
        "ok": len(rejected) == 0,
        "profile": profile,
        "checked_shots": len(results),
        "passed": sum(1 for r in results if r["verdict"] == "PASS"),
        "trimmed": len(trimmed),
        "rejected": len(rejected),
        "shots": results,
    }

    if enforce and rejected:
        lines = [
            f"  - {r['slide_ref']} ({r['rel_path']}): {', '.join(r['reasons'])}"
            for r in rejected
        ]
        raise ShotTriageError(
            f"Shot triage REJECTED {len(rejected)}/{len(results)} cinema video shot(s) "
            f"(profile={profile}):\n" + "\n".join(lines)
        )
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DUP Presenter Phase 1 Shot Ingest Triage & Motion Gate")
    parser.add_argument("target", help="Path to a video file (.mp4/.mov/.webm) or deck JSON")
    parser.add_argument("--profile", default="cinema", choices=sorted(PROFILES), help="Triage profile")
    parser.add_argument("--start-sec", type=float, default=None, help="Optional trim start (video mode)")
    parser.add_argument("--end-sec", type=float, default=None, help="Optional trim end (video mode)")
    parser.add_argument("--no-strip", action="store_true", help="Skip 6-frame contact strip generation")
    parser.add_argument("--no-cache", action="store_true", help="Bypass triage cache")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero on any REJECT verdict")
    parser.add_argument("--json", action="store_true", help="Print full JSON report")
    args = parser.parse_args(argv)

    target = Path(args.target)
    try:
        if target.suffix.lower() == ".json":
            deck = json.loads(target.read_text(encoding="utf-8"))
            res = triage_deck_shots(
                deck,
                profile=args.profile,
                write_strips=not args.no_strip,
                enforce=False,
                use_cache=not args.no_cache,
            )
            if args.json:
                print(json.dumps(res, ensure_ascii=False, indent=2))
            else:
                print(
                    f"[triage] deck={target.name} profile={args.profile} "
                    f"checked={res['checked_shots']} PASS={res['passed']} TRIM={res['trimmed']} REJECT={res['rejected']}"
                )
                for r in res["shots"]:
                    trim_note = f" trim={r['recommended_trim']}" if r["recommended_trim"] else ""
                    reason_note = f" reasons={r['reasons']}" if r["reasons"] else ""
                    print(
                        f"  [{r['verdict']:6s}] {r['slide_ref']} ({r['name']}) "
                        f"flow={r['motion']['median_flow_px_per_sec']:.2f} "
                        f"r2={r['motion']['median_affine_r2']:.2f} "
                        f"warp_res={r['motion']['median_warp_residual_luma']:.2f} "
                        f"luma_p50={r['luma']['p50']:.1f}{trim_note}{reason_note}"
                    )
            return 1 if (args.strict and res["rejected"] > 0) else 0

        rep = triage_shot(
            target,
            profile=args.profile,
            start_sec=args.start_sec,
            end_sec=args.end_sec,
            write_strip=not args.no_strip,
            use_cache=not args.no_cache,
        )
        if args.json:
            print(json.dumps(rep, ensure_ascii=False, indent=2))
        else:
            print(
                f"[{rep['verdict']}] {rep['name']} ({rep['stream']['width']}x{rep['stream']['height']}, "
                f"{rep['stream']['duration_sec']}s, {rep['stream']['bitrate_bps']//1000} kbps) | "
                f"flow={rep['motion']['median_flow_px_per_sec']:.2f}px/s "
                f"diff={rep['motion']['median_frame_diff_per_sec']:.2f} "
                f"affine_r2={rep['motion']['median_affine_r2']:.3f} "
                f"non_aff={rep['motion']['median_non_affine_ratio']:.3f} "
                f"warp_res={rep['motion']['median_warp_residual_luma']:.2f} "
                f"luma_p50={rep['luma']['p50']:.1f} dark={rep['luma']['dark_frame_ratio']:.2f}"
            )
            if rep["reasons"]:
                print(f"  reasons: {', '.join(rep['reasons'])}")
            if rep["recommended_trim"]:
                print(f"  recommended_trim: {rep['recommended_trim']}")
            if rep["strip_path"]:
                print(f"  strip: {rep['strip_path']}")
        return 1 if (args.strict and rep["verdict"] == "REJECT") else 0
    except (ShotTriageError, OSError, ValueError) as exc:
        print(f"[triage] FAIL: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
