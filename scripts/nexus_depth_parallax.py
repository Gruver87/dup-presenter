#!/usr/bin/env python3
"""Bake a 2.5D parallax MP4 from a Nexus plate + Blender depth (ffmpeg displace).

Honest claim: depth-driven pixel shift + optional mild zoom — not diffusion I2V.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

from ken_burns import zoom_filter

ROOT = Path(__file__).resolve().parents[1]


def log(msg: str) -> None:
    print(f"[nexus-parallax] {msg}", flush=True)


def find_ffmpeg() -> str:
    which = shutil.which("ffmpeg")
    if which:
        return which
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # noqa: BLE001
        raise SystemExit(f"FAIL: ffmpeg not found ({exc})") from exc


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--plate",
        default=str(ROOT / "public" / "uploads" / "art_nexus_cn.png"),
    )
    p.add_argument(
        "--depth",
        default=str(ROOT / "public" / "uploads" / "nexus_depth.png"),
        help="Path to grayscale depth PNG, or 'auto' to estimate locally via Depth Anything V2 ONNX",
    )
    p.add_argument(
        "--auto-depth",
        action="store_true",
        help="Estimate depth map locally via Depth Anything V2 Small (ONNX) instead of reading --depth",
    )
    p.add_argument(
        "--depth-model",
        default=None,
        help="Optional path to a local Depth Anything V2 ONNX file (used with --auto-depth)",
    )
    p.add_argument(
        "--out",
        default=str(ROOT / "public" / "uploads" / "clip_nexus_cn_parallax.mp4"),
    )
    p.add_argument("--seconds", type=float, default=5.0)
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--amp-x", type=float, default=14.0, help="max X displace px scale")
    p.add_argument("--amp-y", type=float, default=9.0, help="max Y displace px scale")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    plate = Path(args.plate)
    depth = Path(args.depth)
    out = Path(args.out)
    if not plate.is_absolute():
        plate = (ROOT / plate).resolve()
    else:
        plate = plate.resolve()
    if not depth.is_absolute():
        depth = (ROOT / depth).resolve()
    else:
        depth = depth.resolve()
    if not out.is_absolute():
        out = (ROOT / out).resolve()
    else:
        out = out.resolve()
    if not plate.is_file():
        raise SystemExit(f"FAIL: missing plate {plate}")
    use_auto_depth = bool(args.auto_depth) or str(args.depth).strip().lower() == "auto"
    if use_auto_depth:
        import depth_map

        depth = out.with_name(f"{out.stem}_depth.png")
        model_path = Path(args.depth_model) if args.depth_model else None
        log(f"estimating depth locally -> {depth.name}")
        try:
            depth_map.estimate_depth(plate, depth, model_path=model_path)
        except depth_map.DepthMapError as exc:
            raise SystemExit(f"FAIL: auto-depth failed ({exc})") from exc
    elif not depth.is_file():
        raise SystemExit(f"FAIL: missing depth {depth}")
    if args.seconds <= 0:
        raise SystemExit("FAIL: --seconds must be > 0")

    ff = find_ffmpeg()
    out.parent.mkdir(parents=True, exist_ok=True)
    # 128 = no move; brighter depth (near) shifts more. Mild push-in after displace, one output frame per
    # displaced frame (zoompan d=N froze the parallax on the first frame). T is seconds in geq.
    ax = float(args.amp_x)
    ay = float(args.amp_y)
    period = max(args.seconds, 0.1)
    prep = "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080"
    fc = (
        f"[0:v]{prep},format=rgb24,setsar=1[src];"
        f"[1:v]{prep},format=gray,setsar=1,split=2[d1][d2];"
        f"[d1]geq=lum='128+{ax}*sin(2*PI*T/{period})*(lum(X,Y)/255)':cb=128:cr=128[mx];"
        f"[d2]geq=lum='128+{ay}*cos(2*PI*T/{period})*(lum(X,Y)/255)':cb=128:cr=128[my];"
        f"[src][mx][my]displace=edge=mirror,fps={args.fps},"
        + zoom_filter("min(1+0.00055*(in+1)\\,1.08)")
        + ",format=yuv420p[v]"
    )
    cmd = [
        ff,
        "-y",
        "-loop",
        "1",
        "-i",
        str(plate),
        "-loop",
        "1",
        "-i",
        str(depth),
        "-filter_complex",
        fc,
        "-map",
        "[v]",
        "-t",
        str(args.seconds),
        "-r",
        str(args.fps),
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-crf",
        "18",
        "-preset",
        "medium",
        "-an",
        "-movflags",
        "+faststart",
        str(out),
    ]
    log(f"bake {plate.name} + {depth.name} -> {out.name} ({args.seconds}s)")
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "")[-800:]
        raise SystemExit(f"FAIL: ffmpeg exit {proc.returncode}: {err}")
    if not out.is_file() or out.stat().st_size < 1000:
        raise SystemExit(f"FAIL: empty output {out}")
    shown = out.relative_to(ROOT).as_posix() if out.is_relative_to(ROOT) else str(out)
    log(f"OK {shown} ({out.stat().st_size} B)")
    print(shown)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
