"""Fail-closed first-frame identity gate for image-to-video.

A clip whose first frame does not resemble the source still is refuse,
even if the container is a valid MP4. Thresholds are conservative on purpose:
a crushed frame must not pass.

Usage:
    python scripts/clip_identity_gate.py --still still.png --frame frame0.png
    python scripts/clip_identity_gate.py --still still.png --clip clip.mp4
"""
from __future__ import annotations

import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

MAE_MAX = 28.0
SHARP_RATIO_MIN = 0.35


class IdentityGateError(RuntimeError):
    """Raised when the clip fails the identity gate."""


def _rgb(path: Path) -> np.ndarray:
    if not path.is_file():
        raise IdentityGateError(f"нет файла: {path}")
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=np.float32)


def _resize_like(src: np.ndarray, like: np.ndarray) -> np.ndarray:
    h, w = like.shape[:2]
    im = Image.fromarray(src.astype(np.uint8), mode="RGB")
    out = im.resize((w, h), Image.Resampling.LANCZOS)
    return np.asarray(out, dtype=np.float32)


def _sharpness(rgb: np.ndarray) -> float:
    gray = rgb.mean(axis=2)
    lap = (
        -4.0 * gray[1:-1, 1:-1]
        + gray[:-2, 1:-1]
        + gray[2:, 1:-1]
        + gray[1:-1, :-2]
        + gray[1:-1, 2:]
    )
    return float(lap.var())


def compare_arrays(still: np.ndarray, frame: np.ndarray) -> dict[str, Any]:
    still_r = _resize_like(still, frame)
    mae = float(np.mean(np.abs(still_r - frame)))
    still_sharp = _sharpness(still_r)
    frame_sharp = _sharpness(frame)
    # A flat still has Laplacian ~0; the ratio is undefined and must not refuse a matching frame.
    ratio = (frame_sharp / still_sharp) if still_sharp > 1e-6 else 1.0
    reasons: list[str] = []
    if mae > MAE_MAX:
        reasons.append(f"первый кадр не похож на стилл: MAE {mae:.1f} > {MAE_MAX:.0f}")
    if still_sharp > 1e-6 and ratio < SHARP_RATIO_MIN:
        reasons.append(
            f"резкость первого кадра {ratio:.2f} от стилла, порог {SHARP_RATIO_MIN:.2f}"
        )
    return {
        "ok": not reasons,
        "mae": round(mae, 3),
        "still_sharpness": round(still_sharp, 3),
        "frame_sharpness": round(frame_sharp, 3),
        "sharpness_ratio": round(ratio, 4),
        "reasons": reasons,
        "ready": False,
    }


def compare_images(still_path: Path, frame_path: Path) -> dict[str, Any]:
    report = compare_arrays(_rgb(still_path), _rgb(frame_path))
    report["still"] = str(still_path)
    report["frame"] = str(frame_path)
    return report


def _ffmpeg() -> str:
    from merge_videos import find_bin

    try:
        return find_bin("ffmpeg")
    except Exception as exc:  # noqa: BLE001 — find_bin raises a plain Exception subclass
        raise IdentityGateError(f"ffmpeg не найден: {exc}") from exc


def extract_first_frame(clip: Path, dest: Path) -> None:
    if not clip.is_file():
        raise IdentityGateError(f"нет клипа: {clip}")
    cmd = [
        _ffmpeg(), "-y", "-i", str(clip),
        "-frames:v", "1", str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not dest.is_file():
        err = (proc.stderr or proc.stdout or "ffmpeg failed")[-400:]
        raise IdentityGateError(f"не удалось снять первый кадр: {err}")


def gate_clip(still: Path, clip: Path) -> dict[str, Any]:
    with tempfile.TemporaryDirectory() as td:
        frame = Path(td) / "frame0.png"
        extract_first_frame(clip, frame)
        return compare_images(still, frame)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="First-frame identity gate")
    ap.add_argument("--still", type=Path, required=True)
    ap.add_argument("--frame", type=Path, default=None)
    ap.add_argument("--clip", type=Path, default=None)
    args = ap.parse_args(argv)
    try:
        if args.frame is None and args.clip is None:
            raise IdentityGateError("нужен --frame или --clip")
        if args.frame is not None:
            report = compare_images(args.still, args.frame)
        else:
            report = gate_clip(args.still, args.clip)
    except IdentityGateError as exc:
        print(json.dumps({"ok": False, "reasons": [str(exc)]}, ensure_ascii=False))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
