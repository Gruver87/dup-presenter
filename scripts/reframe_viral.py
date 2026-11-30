"""Auto-Reframe 16:9 -> 9:16 and viral-window finder for rendered MP4s (fail-closed, no new dependencies).

Two independent steps:

1. ``find_viral_windows(mp4)``: decodes the audio track to mono 16 kHz PCM with FFmpeg, computes an RMS
   energy envelope, and returns the top non-overlapping windows of 30..60 s with the highest mean energy.
   This is an ENERGY proxy (loud, dense, emphatic speech and music peaks). It does not understand meaning.

2. ``reframe_to_vertical(mp4, start, duration, focus_x)``: crops a 16:9 source to a 9:16 window and scales it
   to 1080x1920. The crop is STATIC: one horizontal position for the whole clip, set by ``focus_x`` in [0, 1]
   (0 = left edge, 0.5 = centre, 1 = right edge). It is not face or object tracking; that would need a new
   vision dependency and is not implemented here.

Fail-closed rules:
  - The source must be landscape 16:9 (refused otherwise, so a crop never silently distorts).
  - The source must contain an audio track for window search (refused otherwise, no silent fallback to time-based picks).
  - Clip windows must lie inside the probed duration; durations are bounded to 5..180 s.
  - ``focus_x`` outside [0, 1] is refused.

CLI::

    python scripts/reframe_viral.py out/<slug>.mp4 --clips 3 --length 45
    python scripts/reframe_viral.py out/<slug>.mp4 --render --start 12.0 --duration 40 --focus-x 0.45
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from media_qa import MediaQAError, _find_video_qa_ffmpeg
from visual_qa_frames import VisualQAError, probe_video_meta

ROOT = Path(__file__).resolve().parent.parent
OUT_SHORTS_DIR = ROOT / "out" / "shorts"
ANALYSIS_SR = 16000
ENERGY_WINDOW_SEC = 0.5
CLIP_MIN_SEC = 30.0
CLIP_MAX_SEC = 60.0
DURATION_MIN_SEC = 5.0
DURATION_MAX_SEC = 180.0
TARGET_W = 1080
TARGET_H = 1920


class ReframeError(RuntimeError):
    """Raised when reframing or viral analysis cannot be performed safely."""


def _full_ffmpeg() -> Path:
    """A full FFmpeg build (s16le muxer, crop/scale/libx264). The Remotion compositor build is stripped,
    so it is not used. Reuses the media_qa selector, which verifies the required filters; fail closed."""
    try:
        return _find_video_qa_ffmpeg()
    except MediaQAError as exc:
        raise ReframeError(f"full ffmpeg build not available: {exc}") from exc


def _require_landscape_16x9(meta: dict[str, Any]) -> None:
    w, h = int(meta["width"]), int(meta["height"])
    if h <= 0 or w <= 0:
        raise ReframeError(f"invalid source size {w}x{h}")
    ratio = w / h
    if abs(ratio - 16 / 9) > 0.02:
        raise ReframeError(f"source must be 16:9 landscape for static 9:16 crop, got {w}x{h} (ratio {ratio:.3f})")


def decode_mono_pcm(src: Path, *, sr: int = ANALYSIS_SR) -> np.ndarray:
    """Decode the audio track to mono float32 samples in [-1, 1] using FFmpeg (fail-closed)."""
    if not src.is_file():
        raise ReframeError(f"source not found: {src}")
    ffmpeg = str(_full_ffmpeg())
    cmd = [ffmpeg, "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"]
    res = subprocess.run(cmd, capture_output=True, timeout=600)
    if res.returncode != 0:
        raise ReframeError(f"audio decode failed: {res.stderr.decode('utf-8', 'replace')[:240]}")
    if not res.stdout:
        raise ReframeError("source has no decodable audio track; viral analysis refused (no silent fallback)")
    pcm = np.frombuffer(res.stdout, dtype="<i2").astype(np.float32) / 32768.0
    return pcm


def rms_envelope(samples: np.ndarray, *, sr: int = ANALYSIS_SR, window_sec: float = ENERGY_WINDOW_SEC) -> np.ndarray:
    """RMS energy per ``window_sec`` block. Returns one value per block (trailing partial block dropped)."""
    if window_sec <= 0:
        raise ReframeError("window_sec must be positive")
    block = int(round(sr * window_sec))
    if block <= 0:
        raise ReframeError("window too small for the sample rate")
    n = samples.size // block
    if n == 0:
        raise ReframeError("audio shorter than one energy window")
    trimmed = samples[: n * block].reshape(n, block)
    return np.sqrt(np.mean(trimmed.astype(np.float64) ** 2, axis=1))


def best_windows(
    envelope: np.ndarray,
    *,
    window_sec: float = ENERGY_WINDOW_SEC,
    clip_sec: float,
    top_n: int,
) -> list[dict[str, Any]]:
    """Top ``top_n`` non-overlapping windows of ``clip_sec`` ranked by mean RMS energy."""
    if not (CLIP_MIN_SEC <= clip_sec <= CLIP_MAX_SEC):
        raise ReframeError(f"clip length must be in [{CLIP_MIN_SEC}, {CLIP_MAX_SEC}] s, got {clip_sec}")
    if top_n < 1:
        raise ReframeError("top_n must be >= 1")
    k = int(round(clip_sec / window_sec))
    if k <= 0 or k > envelope.size:
        raise ReframeError(f"clip ({clip_sec}s) longer than analysed audio ({envelope.size * window_sec:.1f}s)")
    csum = np.concatenate([[0.0], np.cumsum(envelope)])
    means = (csum[k:] - csum[:-k]) / float(k)  # mean energy of each window starting at index i
    order = np.argsort(-means, kind="stable")
    picked: list[tuple[int, int]] = []
    out: list[dict[str, Any]] = []
    for idx in order:
        start_i = int(idx)
        end_i = start_i + k
        if any(not (end_i <= a or start_i >= b) for a, b in picked):
            continue
        picked.append((start_i, end_i))
        out.append({
            "start": round(start_i * window_sec, 2),
            "end": round(end_i * window_sec, 2),
            "duration": round(k * window_sec, 2),
            "energy": round(float(means[idx]), 5),
        })
        if len(out) >= top_n:
            break
    if not out:
        raise ReframeError("no viral window could be selected")
    return out


def find_viral_windows(
    src: Path,
    *,
    clip_sec: float = 45.0,
    top_n: int = 3,
) -> dict[str, Any]:
    """Analyse ``src`` and return the top energy windows. Refuses non-16:9 or silent sources."""
    try:
        meta = probe_video_meta(src)
    except VisualQAError as exc:
        raise ReframeError(str(exc)) from exc
    _require_landscape_16x9(meta)
    samples = decode_mono_pcm(src)
    env = rms_envelope(samples)
    windows = best_windows(env, clip_sec=clip_sec, top_n=top_n)
    return {
        "ok": True,
        "source": str(src),
        "duration": meta["duration"],
        "width": meta["width"],
        "height": meta["height"],
        "method": "rms_energy_proxy",
        "windows": windows,
    }


def crop_x_for_focus(src_w: int, crop_w: int, focus_x: float) -> int:
    """Left x-offset of the crop so that ``focus_x`` (0..1 of the frame) is centred, clamped to the frame."""
    if not (0.0 <= focus_x <= 1.0):
        raise ReframeError(f"focus_x must be in [0, 1], got {focus_x}")
    x = int(round(focus_x * src_w - crop_w / 2.0))
    return max(0, min(src_w - crop_w, x))


def reframe_to_vertical(
    src: Path,
    *,
    start: float,
    duration: float,
    focus_x: float = 0.5,
    out_path: Path | None = None,
) -> dict[str, Any]:
    """Render a static 9:16 crop of ``src`` from ``start`` for ``duration`` seconds to 1080x1920 H.264."""
    if not (DURATION_MIN_SEC <= duration <= DURATION_MAX_SEC):
        raise ReframeError(f"duration must be in [{DURATION_MIN_SEC}, {DURATION_MAX_SEC}] s, got {duration}")
    if start < 0:
        raise ReframeError("start must be >= 0")
    try:
        meta = probe_video_meta(src)
    except VisualQAError as exc:
        raise ReframeError(str(exc)) from exc
    _require_landscape_16x9(meta)
    if start + duration > float(meta["duration"]) + 1e-6:
        raise ReframeError(f"window {start}+{duration}s exceeds source duration {meta['duration']}s")

    src_w, src_h = int(meta["width"]), int(meta["height"])
    crop_w = int(src_h * 9 / 16)
    crop_w -= crop_w % 2  # even width for yuv420p
    x = crop_x_for_focus(src_w, crop_w, focus_x)

    ffmpeg = str(_full_ffmpeg())

    dst = out_path or (OUT_SHORTS_DIR / f"{src.stem}_916_{int(round(start))}s.mp4")
    dst.parent.mkdir(parents=True, exist_ok=True)
    vf = f"crop={crop_w}:{src_h}:{x}:0,scale={TARGET_W}:{TARGET_H}:flags=lanczos,setsar=1"
    cmd = [
        ffmpeg, "-y", "-v", "error",
        "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
        "-i", str(src),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(dst),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
    if res.returncode != 0 or not dst.is_file() or dst.stat().st_size == 0:
        raise ReframeError(f"reframe render failed: {res.stderr.strip()[:240]}")
    out_meta = probe_video_meta(dst)
    if (out_meta["width"], out_meta["height"]) != (TARGET_W, TARGET_H):
        raise ReframeError(f"output is {out_meta['width']}x{out_meta['height']}, expected {TARGET_W}x{TARGET_H}")
    return {
        "ok": True,
        "out": str(dst),
        "width": out_meta["width"],
        "height": out_meta["height"],
        "duration": out_meta["duration"],
        "crop_x": x,
        "crop_w": crop_w,
        "focus_x": focus_x,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Find viral windows and render 9:16 shorts from a 16:9 MP4")
    ap.add_argument("src", type=Path, help="16:9 MP4 with audio")
    ap.add_argument("--clips", type=int, default=3, help="how many windows to list (default 3)")
    ap.add_argument("--length", type=float, default=45.0, help="window length in seconds, 30..60 (default 45)")
    ap.add_argument("--render", action="store_true", help="render the window given by --start/--duration")
    ap.add_argument("--start", type=float, default=None)
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--focus-x", type=float, default=0.5)
    args = ap.parse_args(argv)
    try:
        if args.render:
            if args.start is None or args.duration is None:
                raise ReframeError("--render needs --start and --duration")
            res = reframe_to_vertical(args.src, start=args.start, duration=args.duration, focus_x=args.focus_x)
        else:
            res = find_viral_windows(args.src, clip_sec=args.length, top_n=args.clips)
    except ReframeError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
