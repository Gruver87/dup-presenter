"""Flatten a Blender equirectangular 360 PNG sequence into a 16:9 virtual-camera MP4 (FFmpeg ``v360``).

The 360 camera moves inside the scene in Blender; this step only projects the panorama through a fixed
virtual lens into a normal 1920x1080 frame, so the viewer sees the in-world motion on any screen.

    python scripts/vr360_flatten.py --frames work/vr360/A --out public/cinema/vr360_inside_a.mp4

Fail-closed: a missing frame sequence, a non-zero FFmpeg exit, or an output with the wrong frame count
raises ``Vr360FlattenError`` (no silent placeholder MP4).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import cv2  # type: ignore[import-not-found]

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

FFMPEG = Path(
    r"C:\Users\vovun\AppData\Local\Programs\Python\Python313\Lib\site-packages\imageio_ffmpeg\binaries\ffmpeg-win-x86_64-v7.1.exe"
)
SOURCE_FPS = 24
TARGET_FPS = 30


class Vr360FlattenError(RuntimeError):
    """Fail-closed error for 360 -> flat projection."""


def flatten_sequence(
    frames_dir: Path,
    out_mp4: Path,
    *,
    yaw_deg: float = 0.0,
    pitch_deg: float = 0.0,
    h_fov_deg: float = 90.0,
    v_fov_deg: float = 55.0,
    width: int = 1920,
    height: int = 1080,
    crf: int = 14,
) -> dict[str, object]:
    """Project ``frame_NNNN.png`` (2:1 equirect) through one virtual lens into an MP4."""
    frames = sorted(frames_dir.glob("frame_*.png"))
    if not frames:
        raise Vr360FlattenError(f"no frame_*.png in {frames_dir}")
    if not FFMPEG.is_file():
        raise Vr360FlattenError(f"FFmpeg not found: {FFMPEG}")
    first = cv2.imread(str(frames[0]))
    if first is None:
        raise Vr360FlattenError(f"unreadable first frame: {frames[0]}")
    h, w = first.shape[:2]
    if abs((w / h) - 2.0) > 0.01:
        raise Vr360FlattenError(f"input is not 2:1 equirectangular: {w}x{h}")

    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_mp4.with_name(f".{out_mp4.stem}.tmp.mp4")
    vf = (
        f"v360=input=e:output=flat:yaw={yaw_deg}:pitch={pitch_deg}:roll=0:"
        f"h_fov={h_fov_deg}:v_fov={v_fov_deg}:w={width}:h={height}:interp=cubic,"
        f"fps={TARGET_FPS},format=yuv420p"
    )
    cmd = [
        str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(SOURCE_FPS), "-i", str(frames_dir / "frame_%04d.png"),
        "-vf", vf,
        "-c:v", "libx264", "-preset", "slow", "-crf", str(int(crf)),
        "-profile:v", "high", "-color_range", "tv", "-colorspace", "bt709",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-movflags", "+faststart",
        str(tmp),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False)
    if res.returncode != 0 or not tmp.is_file():
        if tmp.is_file():
            tmp.unlink(missing_ok=True)
        raise Vr360FlattenError(f"FFmpeg v360 failed ({res.returncode}): {res.stderr[-400:]}")
    tmp.replace(out_mp4)

    cap = cv2.VideoCapture(str(out_mp4))
    if not cap.isOpened():
        raise Vr360FlattenError(f"cannot reopen flattened MP4: {out_mp4}")
    try:
        n_out = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        out_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        out_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    finally:
        cap.release()
    expected = round(len(frames) * TARGET_FPS / SOURCE_FPS)
    if out_w != width or out_h != height:
        raise Vr360FlattenError(f"output size {out_w}x{out_h} != {width}x{height}")
    if abs(n_out - expected) > 2:
        raise Vr360FlattenError(f"output frames {n_out} != expected ~{expected}")
    return {"out": str(out_mp4), "frames_in": len(frames), "frames_out": n_out, "size": f"{out_w}x{out_h}"}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="DUP 360 -> 16:9 virtual camera flattening")
    p.add_argument("--frames", required=True, help="directory with frame_NNNN.png equirect frames")
    p.add_argument("--out", required=True, help="output MP4 path")
    p.add_argument("--yaw", type=float, default=0.0)
    p.add_argument("--pitch", type=float, default=0.0)
    p.add_argument("--h-fov", type=float, default=90.0)
    p.add_argument("--v-fov", type=float, default=55.0)
    args = p.parse_args(argv)
    try:
        rep = flatten_sequence(
            Path(args.frames), Path(args.out),
            yaw_deg=args.yaw, pitch_deg=args.pitch, h_fov_deg=args.h_fov, v_fov_deg=args.v_fov,
        )
    except Vr360FlattenError as exc:
        print(f"[vr360] FAIL: {exc}", file=sys.stderr)
        return 2
    print(f"[vr360] {rep}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
