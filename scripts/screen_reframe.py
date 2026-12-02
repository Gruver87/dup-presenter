"""Screen-demo saliency / cursor-aware 16:9 → 9:16 reframe (fail-closed).

For product UI recordings (not talking-head). Focus is chosen from:

1. Frame-diff motion energy (OpenCV) — UI clicks / panel changes.
2. Optional small bright-blob proxy for a light cursor (heuristic, not OS cursor API).

Honesty: this is a motion/cursor **proxy**, not OCR UI understanding or accessibility tree tracking.
Face tracking remains ``reframe_viral`` — do not mix modes silently.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from media_qa import MediaQAError
from reframe_viral import (
    ReframeError,
    _full_ffmpeg,
    _require_cv2,
    _require_landscape_16x9,
    reframe_to_vertical,
)
from visual_qa_frames import VisualQAError, probe_video_meta

ROOT = Path(__file__).resolve().parent.parent
ANALYSIS_W = 640
MOTION_SAMPLE_FPS = 4.0


class ScreenReframeError(ReframeError):
    """Screen-demo reframe refused."""


def _motion_centers(
    src: Path,
    *,
    start: float,
    duration: float,
    sample_fps: float = MOTION_SAMPLE_FPS,
    cursor_boost: bool = True,
) -> list[tuple[float, float | None]]:
    cv2 = _require_cv2()
    meta = probe_video_meta(src)
    _require_landscape_16x9(meta)
    src_h = int(meta["height"])
    src_w = int(meta["width"])
    an_w = ANALYSIS_W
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
    assert proc.stdout is not None
    results: list[tuple[float, float | None]] = []
    prev: np.ndarray | None = None
    idx = 0
    try:
        while True:
            buf = proc.stdout.read(frame_bytes)
            if len(buf) < frame_bytes:
                break
            gray = np.frombuffer(buf, dtype=np.uint8).reshape(an_h, an_w)
            t = round(idx / sample_fps, 3)
            focus: float | None = None
            if prev is not None:
                diff = cv2.absdiff(gray, prev)
                _, th = cv2.threshold(diff, 18, 255, cv2.THRESH_BINARY)
                # Column energy → focus_x
                col = th.astype(np.float64).sum(axis=0)
                if float(col.sum()) > 50.0:
                    xs = np.arange(an_w, dtype=np.float64)
                    focus = float((col * xs).sum() / col.sum() / an_w)
                if cursor_boost:
                    # Small bright motion blobs as cursor proxy
                    bright = (gray > 200).astype(np.uint8) * 255
                    mask = cv2.bitwise_and(bright, th)
                    n_lab, labels, stats, centroids = cv2.connectedComponentsWithStats(mask, connectivity=8)
                    best = None
                    for i in range(1, n_lab):
                        area = int(stats[i, cv2.CC_STAT_AREA])
                        if 4 <= area <= 400:
                            cx = float(centroids[i][0]) / an_w
                            best = cx if best is None else 0.6 * best + 0.4 * cx
                    if best is not None:
                        focus = best if focus is None else (0.55 * best + 0.45 * focus)
            results.append((t, None if focus is None else round(min(1.0, max(0.0, focus)), 5)))
            prev = gray
            idx += 1
    finally:
        proc.stdout.close()
        rc = proc.wait()
        err = proc.stderr.read().decode("utf-8", "replace") if proc.stderr else ""
    if rc != 0:
        raise ScreenReframeError(f"motion sampling decode failed: {err[:240]}")
    if not results:
        raise ScreenReframeError("no frames sampled for screen saliency")
    return results


def plan_screen_focus(
    src: Path | str,
    *,
    start: float = 0.0,
    duration: float | None = None,
    cursor_boost: bool = True,
) -> dict[str, Any]:
    """Return mean / median focus_x from motion (+ optional cursor proxy)."""
    p = Path(src)
    if not p.is_file():
        raise ScreenReframeError(f"source not found: {p}")
    try:
        meta = probe_video_meta(p)
    except VisualQAError as exc:
        raise ScreenReframeError(str(exc)) from exc
    _require_landscape_16x9(meta)
    dur = float(duration) if duration is not None else float(meta["duration"])
    if dur < 1.0 or dur > 180.0:
        raise ScreenReframeError(f"duration must be 1..180 s, got {dur}")
    if start < 0 or start + dur > float(meta["duration"]) + 0.05:
        raise ScreenReframeError("window outside source duration")
    centers = _motion_centers(p, start=start, duration=dur, cursor_boost=cursor_boost)
    known = [x for _, x in centers if x is not None]
    if not known:
        focus = 0.5
        mode = "center_static"
        reason = "no_motion"
    else:
        focus = float(np.median(np.array(known, dtype=np.float64)))
        mode = "motion_saliency"
        reason = "ok"
    return {
        "ok": True,
        "source": str(p),
        "start": round(start, 3),
        "duration": round(dur, 3),
        "focus_x": round(focus, 5),
        "samples": len(centers),
        "motion_hits": len(known),
        "mode": mode,
        "reason": reason,
        "cursor_boost": bool(cursor_boost),
        "honesty": "motion/cursor proxy for screen demos; not OCR UI understanding",
    }


def reframe_screen_demo(
    src: Path | str,
    dest: Path | str | None = None,
    *,
    start: float = 0.0,
    duration: float | None = None,
    cursor_boost: bool = True,
    track: bool = True,
) -> dict[str, Any]:
    """Render 9:16 crop using screen saliency focus (wraps ``reframe_to_vertical``)."""
    plan = plan_screen_focus(src, start=start, duration=duration, cursor_boost=cursor_boost)
    src_p = Path(src)
    out = Path(dest) if dest else (
        ROOT / "out" / "shorts" / f"{src_p.stem}_screen_{int(start)}_{int(plan['duration'])}.mp4"
    )
    # When track=True, feed motion centers into viral track builder via focus + static first;
    # reframe_to_vertical(track=True) uses face detector — for screen we force static crop at plan focus
    # unless we inject a custom track path. Prefer honest static saliency crop for v1.
    result = reframe_to_vertical(
        src_p,
        start=float(plan["start"]),
        duration=float(plan["duration"]),
        focus_x=float(plan["focus_x"]),
        track=False,  # face track would mislead on UI; saliency focus is static median
        out_path=out,
    )
    result["screen"] = plan
    result["tracking"] = {
        "mode": "screen_saliency_static",
        "focus_x": plan["focus_x"],
        "note": "v1 uses median motion focus; face tracking disabled for screen demos",
    }
    return result


def main() -> int:
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Screen-demo saliency reframe 16:9→9:16")
    parser.add_argument("source")
    parser.add_argument("--start", type=float, default=0.0)
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--no-cursor-boost", action="store_true")
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--out", default="")
    args = parser.parse_args()
    try:
        if args.render:
            res = reframe_screen_demo(
                args.source,
                args.out or None,
                start=args.start,
                duration=args.duration,
                cursor_boost=not args.no_cursor_boost,
            )
        else:
            res = plan_screen_focus(
                args.source,
                start=args.start,
                duration=args.duration,
                cursor_boost=not args.no_cursor_boost,
            )
    except (ScreenReframeError, ReframeError, MediaQAError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
