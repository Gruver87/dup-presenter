"""Visual QA contact-sheet frame extractor for DUP Presenter (fail-closed).

Extracts evenly-spaced preview frames from a rendered ``out/<slug>.mp4`` into
``work/<slug>/qa_frames/`` so the Web Console can inspect rendered visuals and
toggle YouTube 16:9 / TikTok-Reels 9:16 Safe-Zone overlays without external tools.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from audio_fx import AudioFXError, find_ffmpeg, find_ffprobe

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "out"
WORK_DIR = ROOT / "work"
SLUG_RE = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


class VisualQAError(RuntimeError):
    """Raised when QA frame extraction cannot complete."""


def probe_video_meta(mp4_path: Path) -> dict[str, Any]:
    """Probe width, height, and duration of an MP4 via ffprobe (fail-closed)."""
    try:
        ffprobe = str(find_ffprobe())
    except AudioFXError as exc:
        raise VisualQAError(f"ffprobe not found: {exc}") from exc
    if not mp4_path.is_file():
        raise VisualQAError(f"Video not found: {mp4_path}")
    cmd = [
        ffprobe, "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height:format=duration",
        "-of", "json",
        str(mp4_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    if res.returncode != 0:
        raise VisualQAError(f"ffprobe failed ({res.returncode}): {res.stderr.strip()[:240]}")
    try:
        data = json.loads(res.stdout or "{}")
        streams = data.get("streams") or []
        fmt = data.get("format") or {}
        width = int(streams[0]["width"]) if streams else 0
        height = int(streams[0]["height"]) if streams else 0
        duration = float(fmt.get("duration") or 0.0)
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise VisualQAError(f"Invalid ffprobe payload: {exc}") from exc
    if width <= 0 or height <= 0 or duration <= 0:
        raise VisualQAError(f"Unusable video metadata: {width}x{height}, {duration}s")
    return {
        "width": width,
        "height": height,
        "duration": round(duration, 2),
        "is_portrait": height > width,
    }


def analyze_video_flags(
    slug: str,
    *,
    out_dir: Path = OUT_DIR,
    work_dir: Path = WORK_DIR,
) -> dict[str, Any]:
    """Automatic defect flags for ``out/<slug>.mp4``: black spans and frozen spans, with timecodes.

    Reuses the exact measurement from ``media_qa`` (blackdetect + freezedetect). Results are cached
    next to the frames and keyed by the file's size and mtime, so a re-render invalidates them.
    """
    import media_qa  # noqa: E402  (lazy: keeps console startup light)

    clean = (slug or "").strip()
    if not SLUG_RE.match(clean):
        raise VisualQAError(f"Invalid slug: {slug!r}")
    mp4 = out_dir / f"{clean}.mp4"
    meta = probe_video_meta(mp4)
    st = mp4.stat()
    sig = {"mtime_ns": st.st_mtime_ns, "size": st.st_size}
    cache = work_dir / clean / "qa_frames" / ".flags.json"
    if cache.is_file():
        try:
            old = json.loads(cache.read_text(encoding="utf-8"))
            if old.get("sig") == sig and isinstance(old.get("result"), dict):
                return {"ok": True, "slug": clean, "cached": True, **old["result"]}
        except (OSError, ValueError):
            pass

    try:
        raw = media_qa._measure_video_qa(mp4, float(meta["duration"]))
    except media_qa.MediaQAError as exc:
        raise VisualQAError(f"video flag analysis failed: {exc}") from exc

    flags: list[dict[str, Any]] = []
    for b in raw["black_defects"]:
        flags.append({
            "kind": "black",
            "start": b["start"],
            "end": b["end"],
            "message": f"чёрный кадр {b['dur']:.2f}s (порог {media_qa.BLACK_MAX_SEC}s)",
        })
    for f in raw["freeze_spans"]:
        flags.append({
            "kind": "freeze",
            "start": f["start"],
            "end": round(f["start"] + f["dur"], 2),
            "message": f"зависший кадр {f['dur']:.2f}s",
        })
    flags.sort(key=lambda x: x["start"])
    result = {
        "duration": meta["duration"],
        "width": meta["width"],
        "height": meta["height"],
        "flags": flags,
        "black_spans_total": len(raw["black_spans"]),
        "freeze_spans_total": len(raw["freeze_spans"]),
        "max_freeze_sec": raw["max_freeze_sec"],
        "verdict": "FAIL" if flags else "PASS",
    }
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"sig": sig, "result": result}, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, "slug": clean, "cached": False, **result}


def extract_full_frame(
    slug: str,
    sec: float,
    *,
    out_dir: Path = OUT_DIR,
    work_dir: Path = WORK_DIR,
) -> dict[str, Any]:
    """Extract ONE full-resolution JPEG at ``sec`` from ``out/<slug>.mp4`` for the lightbox view.

    The timestamp is validated against the probed duration. The file is cached by its timestamp
    in milliseconds, so repeated clicks do not re-run ffmpeg.
    """
    clean = (slug or "").strip()
    if not SLUG_RE.match(clean):
        raise VisualQAError(f"Invalid slug: {slug!r}")
    mp4 = out_dir / f"{clean}.mp4"
    meta = probe_video_meta(mp4)
    try:
        t = float(sec)
    except (TypeError, ValueError) as exc:
        raise VisualQAError(f"Invalid timestamp: {sec!r}") from exc
    if not (0.0 <= t <= float(meta["duration"])):
        raise VisualQAError(f"Timestamp {t}s is outside the video (0..{meta['duration']}s)")
    try:
        ffmpeg = str(find_ffmpeg())
    except AudioFXError as exc:
        raise VisualQAError(f"ffmpeg not found: {exc}") from exc

    ms = int(round(t * 1000))
    frames_dir = work_dir / clean / "qa_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    fname = f"full_{ms:08d}.jpg"
    dst = frames_dir / fname
    if not dst.is_file():
        cmd = [
            ffmpeg, "-y", "-v", "error",
            "-ss", f"{t:.3f}",
            "-i", str(mp4),
            "-frames:v", "1",
            "-q:v", "2",
            str(dst),
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
        if r.returncode != 0 or not dst.is_file():
            raise VisualQAError(f"ffmpeg full-frame extract failed at {t}s: {r.stderr.strip()[:200]}")
    return {
        "ok": True,
        "slug": clean,
        "sec": round(t, 3),
        "width": meta["width"],
        "height": meta["height"],
        "url": f"/qa-frame/{clean}/{fname}",
    }


def frame_flags(sec: float, flags: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Flags whose span covers the given timestamp (used to badge sampled frames)."""
    return [f for f in flags if f["start"] <= sec <= f["end"]]


def extract_qa_frames(
    slug: str,
    *,
    out_dir: Path = OUT_DIR,
    work_dir: Path = WORK_DIR,
    max_frames: int = 8,
) -> dict[str, Any]:
    """Extract up to ``max_frames`` evenly-spaced JPEG preview frames from ``out/<slug>.mp4``."""
    clean = (slug or "").strip()
    if not SLUG_RE.match(clean):
        raise VisualQAError(f"Invalid slug: {slug!r}")
    mp4 = out_dir / f"{clean}.mp4"
    meta = probe_video_meta(mp4)
    try:
        ffmpeg = str(find_ffmpeg())
    except AudioFXError as exc:
        raise VisualQAError(f"ffmpeg not found: {exc}") from exc

    count = max(1, min(16, int(max_frames)))
    frames_dir = work_dir / clean / "qa_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    stamp_file = frames_dir / ".source_stamp.json"
    mp4_stat = mp4.stat()
    sig = {"mtime_ns": mp4_stat.st_mtime_ns, "size": mp4_stat.st_size, "count": count}

    cached_ok = False
    if stamp_file.is_file():
        try:
            old = json.loads(stamp_file.read_text(encoding="utf-8"))
            if old.get("sig") == sig and isinstance(old.get("frames"), list):
                if all((frames_dir / f["file"]).is_file() for f in old["frames"]):
                    cached_ok = True
                    frames = old["frames"]
        except (OSError, ValueError, KeyError, TypeError):
            cached_ok = False

    if not cached_ok:
        for old_jpg in frames_dir.glob("frame_*.jpg"):
            try:
                old_jpg.unlink()
            except OSError:
                pass
        dur = float(meta["duration"])
        # Sample evenly inside [5%, 95%] of duration so fade-in/out black edges are skipped.
        start_s = min(0.5, dur * 0.05)
        end_s = max(start_s, dur * 0.95)
        step = (end_s - start_s) / max(1, count - 1) if count > 1 else 0.0
        frames = []
        for idx in range(count):
            sec = round(start_s + step * idx, 2)
            fname = f"frame_{idx:02d}.jpg"
            dst = frames_dir / fname
            cmd = [
                ffmpeg, "-y", "-v", "error",
                "-ss", f"{sec:.2f}",
                "-i", str(mp4),
                "-frames:v", "1",
                "-vf", "scale='min(640,iw)':-2",
                "-q:v", "4",
                str(dst),
            ]
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
            if r.returncode != 0 or not dst.is_file():
                raise VisualQAError(f"ffmpeg frame extract failed at {sec}s: {r.stderr.strip()[:200]}")
            frames.append({
                "index": idx,
                "sec": sec,
                "file": fname,
                "url": f"/qa-frame/{clean}/{fname}",
            })
        stamp_file.write_text(
            json.dumps({"sig": sig, "frames": frames}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return {
        "ok": True,
        "slug": clean,
        **meta,
        "frames": frames,
    }


def _laplacian_sharpness(jpeg_path: Path) -> float:
    """Compute Laplacian variance sharpness score on a grayscale image (numpy + PIL, deterministic)."""
    import numpy as np
    from PIL import Image

    with Image.open(jpeg_path) as im:
        arr = np.asarray(im.convert("L"), dtype=np.float32)
    if arr.shape[0] < 3 or arr.shape[1] < 3:
        return 0.0
    lap = (
        arr[:-2, 1:-1] + arr[2:, 1:-1] + arr[1:-1, :-2] + arr[1:-1, 2:]
        - 4.0 * arr[1:-1, 1:-1]
    )
    return round(float(np.var(lap)), 2)


def compare_qa_videos(
    before_slug: str,
    after_slug: str,
    sec: float,
    *,
    out_dir: Path = OUT_DIR,
    work_dir: Path = WORK_DIR,
) -> dict[str, Any]:
    """Compare two rendered MP4s (e.g. standard vs --hq) at timestamp ``sec`` (fail-closed).

    Returns full-res frame URLs for both videos, file sizes, dimensions, Laplacian-variance
    sharpness scores, and percentage sharpness delta.
    """
    b_clean = (before_slug or "").strip()
    a_clean = (after_slug or "").strip()
    if not SLUG_RE.match(b_clean) or not SLUG_RE.match(a_clean):
        raise VisualQAError(f"Invalid slugs for comparison: {before_slug!r}, {after_slug!r}")
    b_mp4 = out_dir / f"{b_clean}.mp4"
    a_mp4 = out_dir / f"{a_clean}.mp4"
    b_meta = probe_video_meta(b_mp4)
    a_meta = probe_video_meta(a_mp4)
    max_t = min(float(b_meta["duration"]), float(a_meta["duration"]))
    try:
        t = float(sec)
    except (TypeError, ValueError) as exc:
        raise VisualQAError(f"Invalid comparison timestamp: {sec!r}") from exc
    if not (0.0 <= t <= max_t):
        raise VisualQAError(f"Timestamp {t}s exceeds shared duration 0..{max_t}s")

    b_frame = extract_full_frame(b_clean, t, out_dir=out_dir, work_dir=work_dir)
    a_frame = extract_full_frame(a_clean, t, out_dir=out_dir, work_dir=work_dir)
    ms = int(round(t * 1000))
    b_jpg = work_dir / b_clean / "qa_frames" / f"full_{ms:08d}.jpg"
    a_jpg = work_dir / a_clean / "qa_frames" / f"full_{ms:08d}.jpg"
    b_sharp = _laplacian_sharpness(b_jpg)
    a_sharp = _laplacian_sharpness(a_jpg)
    delta_pct = round(((a_sharp - b_sharp) / b_sharp) * 100.0, 2) if b_sharp > 0 else 0.0

    return {
        "ok": True,
        "sec": round(t, 3),
        "before": {
            **b_frame,
            "size_mb": round(b_mp4.stat().st_size / (1024 * 1024), 2),
            "sharpness": b_sharp,
        },
        "after": {
            **a_frame,
            "size_mb": round(a_mp4.stat().st_size / (1024 * 1024), 2),
            "sharpness": a_sharp,
        },
        "sharpness_delta_pct": delta_pct,
    }

