"""Auto-Reframe 16:9 -> 9:16 and viral-window finder for rendered MP4s (fail-closed).

Three steps:

1. ``find_viral_windows(mp4)``: decodes the audio track to mono 16 kHz PCM with FFmpeg, computes an RMS
   energy envelope, and returns the top non-overlapping windows of 30..60 s with the highest mean energy.
   This is an ENERGY proxy (loud, dense, emphatic speech and music peaks). It does not understand meaning.

2. ``detect_face_centers(mp4, start, duration)``: samples frames at ``sample_fps`` (downscaled to 640 px wide),
   runs the OpenCV Haar frontal-face detector bundled in ``opencv-python-headless`` (no model download),
   and returns the horizontal centre of the largest face per sampled frame (0..1 of the frame width).

3. ``reframe_to_vertical(mp4, start, duration, focus_x, track)``: renders a 9:16 crop scaled to 1080x1920.
   - ``track=False``: STATIC crop at ``focus_x`` for the whole clip (FFmpeg crop + scale only).
   - ``track=True``: per-frame crop that follows the smoothed face centre. If no face is detected in the
     window, the render falls back to the static ``focus_x`` crop and the result says so explicitly
     (``tracking.mode = "static_no_face"``). It never pretends a track exists.

Fail-closed rules:
  - The source must be landscape 16:9 (refused otherwise, so a crop never silently distorts).
  - Window search needs an audio track (refused otherwise, no silent time-based fallback).
  - Windows must lie inside the probed duration; clip lengths 30..60 s; render durations 5..180 s.
  - ``focus_x`` outside [0, 1] is refused.
  - Tracking without OpenCV is refused with the install command (no silent downgrade to static).

CLI::

    python scripts/reframe_viral.py out/<slug>.mp4 --clips 3 --length 45
    python scripts/reframe_viral.py out/<slug>.mp4 --render --start 12.0 --duration 40 --track
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
from pathlib import Path
from typing import Any, Callable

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
FACE_ANALYSIS_W = 640
TRACK_SMOOTHING_ALPHA = 0.12  # exponential smoothing per output frame (0..1, lower = smoother camera)
# Stability gate: a single stray detection (e.g. a Haar false positive on a machine-like object) must not
# steer the whole clip. Tracking engages only with >= TRACK_MIN_FACE_SAMPLES detections AND >= this ratio of samples.
TRACK_MIN_FACE_SAMPLES = 3
TRACK_MIN_FACE_RATIO = 0.2

FaceDetector = Callable[[np.ndarray], list[tuple[int, int, int, int]]]


class ReframeError(RuntimeError):
    """Raised when reframing or viral analysis cannot be performed safely."""


def _full_ffmpeg() -> Path:
    """A full FFmpeg build (s16le muxer, crop/scale/libx264). The Remotion compositor build is stripped,
    so it is not used. Reuses the media_qa selector, which verifies the required filters; fail closed."""
    try:
        return _find_video_qa_ffmpeg()
    except MediaQAError as exc:
        raise ReframeError(f"full ffmpeg build not available: {exc}") from exc


def _require_cv2() -> Any:
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError as exc:
        raise ReframeError(
            "Missing optional dependency 'opencv-python-headless' required for face tracking. "
            "Install with: pip install -r requirements.txt"
        ) from exc
    return cv2


def _require_landscape_16x9(meta: dict[str, Any]) -> None:
    w, h = int(meta["width"]), int(meta["height"])
    if h <= 0 or w <= 0:
        raise ReframeError(f"invalid source size {w}x{h}")
    ratio = w / h
    if abs(ratio - 16 / 9) > 0.02:
        raise ReframeError(f"source must be 16:9 landscape for 9:16 reframe, got {w}x{h} (ratio {ratio:.3f})")


def _probe_fps(src: Path) -> float:
    """Frame rate from the ffmpeg banner. Fail closed when it cannot be read."""
    res = subprocess.run([str(_full_ffmpeg()), "-hide_banner", "-i", str(src)], capture_output=True, text=True, timeout=60)
    m = re.search(r"(\d+(?:\.\d+)?)\s+fps", res.stderr)
    if not m:
        raise ReframeError("could not read source frame rate")
    fps = float(m.group(1))
    if not (1.0 <= fps <= 240.0):
        raise ReframeError(f"implausible frame rate {fps}")
    return fps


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
    return np.frombuffer(res.stdout, dtype="<i2").astype(np.float32) / 32768.0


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
    means = (csum[k:] - csum[:-k]) / float(k)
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


def find_viral_windows(src: Path, *, clip_sec: float = 45.0, top_n: int = 3) -> dict[str, Any]:
    """Analyse ``src`` and return the top energy windows. Refuses non-16:9 or silent sources."""
    try:
        meta = probe_video_meta(src)
    except VisualQAError as exc:
        raise ReframeError(str(exc)) from exc
    _require_landscape_16x9(meta)
    env = rms_envelope(decode_mono_pcm(src))
    return {
        "ok": True,
        "source": str(src),
        "duration": meta["duration"],
        "width": meta["width"],
        "height": meta["height"],
        "method": "rms_energy_proxy",
        "windows": best_windows(env, clip_sec=clip_sec, top_n=top_n),
    }


def _haar_detector() -> FaceDetector:
    """OpenCV frontal-face Haar cascade bundled with opencv-python-headless (offline, no model download)."""
    cv2 = _require_cv2()
    cascade_path = Path(cv2.data.haarcascades) / "haarcascade_frontalface_default.xml"
    cascade = cv2.CascadeClassifier(str(cascade_path))
    if cascade.empty():
        raise ReframeError(f"Haar cascade failed to load: {cascade_path}")

    def detect(gray: np.ndarray) -> list[tuple[int, int, int, int]]:
        faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=5, minSize=(32, 32))
        return [(int(x), int(y), int(w), int(h)) for (x, y, w, h) in faces]

    return detect


def detect_face_centers(
    src: Path,
    *,
    start: float,
    duration: float,
    sample_fps: float = 4.0,
    detector: FaceDetector | None = None,
) -> list[tuple[float, float | None]]:
    """Sample the window at ``sample_fps`` and return ``(t_sec, centre_x_norm or None)`` per sample.

    ``centre_x_norm`` is the horizontal centre of the LARGEST detected face, in 0..1 of the frame width.
    """
    meta = probe_video_meta(src)
    _require_landscape_16x9(meta)
    det = detector or _haar_detector()
    src_w, src_h = int(meta["width"]), int(meta["height"])
    an_w = FACE_ANALYSIS_W
    an_h = max(2, int(round(an_w * src_h / src_w / 2)) * 2)
    frame_bytes = an_w * an_h
    ffmpeg = str(_full_ffmpeg())
    cmd = [
        ffmpeg, "-v", "error",
        "-ss", f"{start:.3f}", "-t", f"{duration:.3f}",
        "-i", str(src),
        "-vf", f"fps={sample_fps},scale={an_w}:{an_h},format=gray",
        "-f", "rawvideo", "-pix_fmt", "gray", "-",
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    results: list[tuple[float, float | None]] = []
    assert proc.stdout is not None
    idx = 0
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            gray = np.frombuffer(buf, dtype=np.uint8).reshape(an_h, an_w)
            rects = det(gray)
            t = round(idx / sample_fps, 3)
            if rects:
                x, _y, w, _h = max(rects, key=lambda r: r[2] * r[3])
                results.append((t, round((x + w / 2.0) / an_w, 5)))
            else:
                results.append((t, None))
            idx += 1
    finally:
        proc.stdout.close()
        rc = proc.wait()
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
    if rc != 0:
        raise ReframeError(f"face sampling decode failed: {err[:240]}")
    if not results:
        raise ReframeError("no frames sampled from the window")
    return results


def build_track(
    centers: list[tuple[float, float | None]],
    *,
    n_frames: int,
    fps: float,
    focus_x: float,
    alpha: float = TRACK_SMOOTHING_ALPHA,
) -> tuple[list[float], dict[str, Any]]:
    """Per-output-frame horizontal centre (0..1), smoothed; plus an honest tracking report.

    Samples without a face are filled from the nearest detected face in time. Tracking engages only when the
    detections pass the stability gate (``TRACK_MIN_FACE_SAMPLES`` and ``TRACK_MIN_FACE_RATIO``); otherwise every
    frame uses ``focus_x`` and ``mode`` is ``static_no_face`` with a ``reason`` (``no_face`` or ``face_too_sparse``).
    """
    if n_frames <= 0:
        raise ReframeError("n_frames must be positive")
    known = [(t, x) for t, x in centers if x is not None]
    min_samples = max(TRACK_MIN_FACE_SAMPLES, math.ceil(TRACK_MIN_FACE_RATIO * len(centers)))
    report: dict[str, Any] = {
        "samples": len(centers),
        "faces_detected": len(known),
        "min_face_samples": min_samples,
        "mode": "face_tracking",
    }
    if not known:
        report |= {"mode": "static_no_face", "reason": "no_face"}
        return [focus_x] * n_frames, report
    if len(known) < min_samples:
        report |= {"mode": "static_no_face", "reason": "face_too_sparse"}
        return [focus_x] * n_frames, report
    kt = np.array([t for t, _ in known], dtype=np.float64)
    kx = np.array([x for _, x in known], dtype=np.float64)
    frame_t = np.arange(n_frames, dtype=np.float64) / float(fps)
    raw = np.interp(frame_t, kt, kx)  # holds the nearest face at both ends, linear in between
    smoothed = np.empty_like(raw)
    prev = float(raw[0])
    for i, v in enumerate(raw):
        prev = prev + alpha * (float(v) - prev)
        smoothed[i] = prev
    return [float(min(1.0, max(0.0, v))) for v in smoothed], report


def crop_x_for_focus(src_w: int, crop_w: int, focus_x: float) -> int:
    """Left x-offset of the crop so that ``focus_x`` (0..1 of the frame) is centred, clamped to the frame."""
    if not (0.0 <= focus_x <= 1.0):
        raise ReframeError(f"focus_x must be in [0, 1], got {focus_x}")
    x = int(round(focus_x * src_w - crop_w / 2.0))
    return max(0, min(src_w - crop_w, x))


def _crop_geometry(src_w: int, src_h: int) -> int:
    crop_w = int(src_h * 9 / 16)
    return crop_w - crop_w % 2  # even width for yuv420p


def _static_render(src: Path, *, start: float, duration: float, focus_x: float, dst: Path, meta: dict[str, Any]) -> dict[str, Any]:
    src_w, src_h = int(meta["width"]), int(meta["height"])
    crop_w = _crop_geometry(src_w, src_h)
    x = crop_x_for_focus(src_w, crop_w, focus_x)
    vf = f"crop={crop_w}:{src_h}:{x}:0,scale={TARGET_W}:{TARGET_H}:flags=lanczos,setsar=1"
    cmd = [
        str(_full_ffmpeg()), "-y", "-v", "error",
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
    return {"crop_x": x, "crop_w": crop_w, "tracking": {"mode": "static", "focus_x": focus_x}}


def _tracked_render(
    src: Path,
    *,
    start: float,
    duration: float,
    focus_x: float,
    dst: Path,
    meta: dict[str, Any],
    detector: FaceDetector | None,
) -> dict[str, Any]:
    cv2 = _require_cv2()
    src_w, src_h = int(meta["width"]), int(meta["height"])
    crop_w = _crop_geometry(src_w, src_h)
    fps = _probe_fps(src)
    n_frames = max(1, int(round(duration * fps)))
    centers = detect_face_centers(src, start=start, duration=duration, detector=detector)
    track, report = build_track(centers, n_frames=n_frames, fps=fps, focus_x=focus_x)
    frame_bytes = src_w * src_h * 3
    ffmpeg = str(_full_ffmpeg())
    dec = subprocess.Popen(
        [ffmpeg, "-v", "error", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(src),
         "-map", "0:v:0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    enc = subprocess.Popen(
        [ffmpeg, "-y", "-v", "error",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{TARGET_W}x{TARGET_H}", "-r", f"{fps:.6f}", "-i", "-",
         "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(src),
         "-map", "0:v:0", "-map", "1:a:0?",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(dst)],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    assert dec.stdout is not None and enc.stdin is not None
    written = 0
    try:
        for i in range(n_frames):
            buf = dec.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            frame = np.frombuffer(buf, dtype=np.uint8).reshape(src_h, src_w, 3)
            x = crop_x_for_focus(src_w, crop_w, track[i])
            crop = frame[:, x:x + crop_w, :]
            out = cv2.resize(crop, (TARGET_W, TARGET_H), interpolation=cv2.INTER_LANCZOS4)
            enc.stdin.write(np.ascontiguousarray(out).tobytes())
            written += 1
    finally:
        dec.stdout.close()
        dec.wait()
        enc.stdin.close()
        enc_rc = enc.wait()
    dec_err = dec.stderr.read().decode("utf-8", "replace") if dec.stderr else ""
    enc_err = enc.stderr.read().decode("utf-8", "replace") if enc.stderr else ""
    if dec.returncode != 0:
        raise ReframeError(f"tracked decode failed: {dec_err[:240]}")
    if enc_rc != 0 or not dst.is_file() or dst.stat().st_size == 0:
        raise ReframeError(f"tracked encode failed: {enc_err[:240]}")
    if written == 0:
        raise ReframeError("no frames were rendered")
    return {
        "crop_x": None,
        "crop_w": crop_w,
        "frames_written": written,
        "fps": round(fps, 3),
        "tracking": report | {"focus_x": focus_x},
    }


def reframe_to_vertical(
    src: Path,
    *,
    start: float,
    duration: float,
    focus_x: float = 0.5,
    track: bool = False,
    detector: FaceDetector | None = None,
    out_path: Path | None = None,
) -> dict[str, Any]:
    """Render a 9:16 1080x1920 H.264 clip of ``src`` from ``start`` for ``duration`` seconds.

    ``track=False``: static crop at ``focus_x``. ``track=True``: per-frame face-following crop; if no face is
    detected the result reports ``tracking.mode = "static_no_face"`` and the static ``focus_x`` crop is used.
    """
    if not (DURATION_MIN_SEC <= duration <= DURATION_MAX_SEC):
        raise ReframeError(f"duration must be in [{DURATION_MIN_SEC}, {DURATION_MAX_SEC}] s, got {duration}")
    if start < 0:
        raise ReframeError("start must be >= 0")
    if not (0.0 <= focus_x <= 1.0):
        raise ReframeError(f"focus_x must be in [0, 1], got {focus_x}")
    try:
        meta = probe_video_meta(src)
    except VisualQAError as exc:
        raise ReframeError(str(exc)) from exc
    _require_landscape_16x9(meta)
    if start + duration > float(meta["duration"]) + 1e-6:
        raise ReframeError(f"window {start}+{duration}s exceeds source duration {meta['duration']}s")

    dst = out_path or (OUT_SHORTS_DIR / f"{src.stem}_916_{int(round(start))}s{'_track' if track else ''}.mp4")
    dst.parent.mkdir(parents=True, exist_ok=True)
    if track:
        info = _tracked_render(src, start=start, duration=duration, focus_x=focus_x, dst=dst, meta=meta, detector=detector)
    else:
        info = _static_render(src, start=start, duration=duration, focus_x=focus_x, dst=dst, meta=meta)
    out_meta = probe_video_meta(dst)
    if (out_meta["width"], out_meta["height"]) != (TARGET_W, TARGET_H):
        raise ReframeError(f"output is {out_meta['width']}x{out_meta['height']}, expected {TARGET_W}x{TARGET_H}")
    return {
        "ok": True,
        "out": str(dst),
        "width": out_meta["width"],
        "height": out_meta["height"],
        "duration": out_meta["duration"],
        **info,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Find viral windows and render 9:16 shorts from a 16:9 MP4")
    ap.add_argument("src", type=Path, help="16:9 MP4")
    ap.add_argument("--clips", type=int, default=3, help="how many windows to list (default 3)")
    ap.add_argument("--length", type=float, default=45.0, help="window length in seconds, 30..60 (default 45)")
    ap.add_argument("--render", action="store_true", help="render the window given by --start/--duration")
    ap.add_argument("--start", type=float, default=None)
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--focus-x", type=float, default=0.5)
    ap.add_argument("--track", action="store_true", help="follow the detected face (OpenCV Haar)")
    args = ap.parse_args(argv)
    try:
        if args.render:
            if args.start is None or args.duration is None:
                raise ReframeError("--render needs --start and --duration")
            res = reframe_to_vertical(
                args.src, start=args.start, duration=args.duration, focus_x=args.focus_x, track=args.track,
            )
        else:
            res = find_viral_windows(args.src, clip_sec=args.length, top_n=args.clips)
    except ReframeError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
