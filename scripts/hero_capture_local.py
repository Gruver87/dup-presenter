"""Orchestrate local Film-Displace hero capture.

Prefer Runway HD chapter films already on disk for skin crops; Blender displace bake.
No Tripo/Fal. New Runway API calls live in hero_capture_runway.py.

Usage:
  python scripts/hero_capture_local.py --bake
  python scripts/hero_capture_local.py --validate
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from hero_capture_catalog import (  # noqa: E402
    CHAPTER_HEROES,
    CHAPTER_IDS,
    frame_path,
    hd_path,
)

CAPTURE_DIR = ROOT / "public" / "cinema" / "product_emblems" / "capture"
MANIFEST = CAPTURE_DIR / "capture_manifest.json"
BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")
BAKE_SCRIPT = ROOT / "scripts" / "blender_film_displace_hero.py"

REQUIRED_IDS = CHAPTER_IDS
MIN_GLB_BYTES = 8_192
MAX_GLB_BYTES = 50 * 1024 * 1024


class HeroCaptureError(RuntimeError):
    """Fail-closed capture / validate error."""


def log(msg: str) -> None:
    print(f"[hero-capture] {msg}", flush=True)


def _square_crop_bgr(frame_bgr, *, cx_frac: float = 0.52, cy_frac: float = 0.48, size: int = 1536):
    import cv2  # noqa: PLC0415

    h, w = frame_bgr.shape[:2]
    side = min(h, w)
    cx = int(w * cx_frac)
    cy = int(h * cy_frac)
    left = max(0, min(w - side, cx - side // 2))
    top = max(0, min(h - side, cy - side // 2))
    crop = frame_bgr[top : top + side, left : left + side]
    return cv2.resize(crop, (size, size), interpolation=cv2.INTER_LANCZOS4)


def prepare_crops(ids: tuple[str, ...] | list[str] | None = None) -> None:
    """Center-square emblem crops before Blender bake.

    Source priority:
      1) Runway HD chapter mp4 already on disk
      2) universe3d still frames
    """
    try:
        import cv2
    except ImportError as exc:  # noqa: BLE001
        raise HeroCaptureError("opencv-python required for HD frame extract") from exc
    try:
        from PIL import Image
    except ImportError as exc:  # noqa: BLE001
        raise HeroCaptureError("Pillow required: pip install pillow") from exc

    CAPTURE_DIR.mkdir(parents=True, exist_ok=True)
    targets = list(ids) if ids else list(CHAPTER_IDS)
    for emblem_id in targets:
        if emblem_id not in CHAPTER_HEROES:
            raise HeroCaptureError(f"unknown emblem {emblem_id}")
        dest = CAPTURE_DIR / f"{emblem_id}_crop.png"
        hd = hd_path(emblem_id)
        still = frame_path(emblem_id)
        if hd.is_file():
            cap = cv2.VideoCapture(str(hd))
            if not cap.isOpened():
                raise HeroCaptureError(f"cannot open HD film: {hd}")
            n = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
            idx = int(max(0, min(n - 1, round(n * 0.42)))) if n > 0 else 0
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, bgr = cap.read()
            cap.release()
            if not ok:
                raise HeroCaptureError(f"HD frame read failed: {hd.name} idx={idx}")
            crop = _square_crop_bgr(bgr)
            cv2.imwrite(str(dest), crop, [cv2.IMWRITE_PNG_COMPRESSION, 3])
            log(f"crop {emblem_id} from Runway HD {hd.name} frame={idx} -> {dest.name}")
            continue

        if not still.is_file():
            raise HeroCaptureError(f"missing frame: {still}")
        im = Image.open(still).convert("RGB")
        w, h = im.size
        side = min(w, h)
        cx = int(w * 0.55)
        cy = int(h * 0.48)
        left = max(0, min(w - side, cx - side // 2))
        top = max(0, min(h - side, cy - side // 2))
        crop = im.crop((left, top, left + side, top + side)).resize((1536, 1536), Image.Resampling.LANCZOS)
        crop.save(dest, quality=95)
        log(f"crop {emblem_id} from still {still.name} -> {dest.name}")


def validate_glb_file(path: Path) -> int:
    if not path.is_file():
        raise HeroCaptureError(f"missing capture GLB: {path}")
    raw = path.read_bytes()
    if len(raw) < MIN_GLB_BYTES:
        raise HeroCaptureError(f"GLB too small ({len(raw)} B): {path.name}")
    if len(raw) > MAX_GLB_BYTES:
        raise HeroCaptureError(f"GLB too large ({len(raw)} B): {path.name}")
    if raw[:4] != b"glTF":
        raise HeroCaptureError(f"bad GLB magic (not glTF): {path.name}")
    return len(raw)


def run_bake(ids: list[str] | None = None) -> None:
    if not BLENDER.is_file():
        raise HeroCaptureError(f"Blender not found: {BLENDER}")
    if not BAKE_SCRIPT.is_file():
        raise HeroCaptureError(f"bake script missing: {BAKE_SCRIPT}")
    prepare_crops(ids)
    if ids:
        cmd = [str(BLENDER), "-b", "-P", str(BAKE_SCRIPT), "--"]
        for eid in ids:
            cmd.extend(["--id", eid])
    else:
        cmd = [str(BLENDER), "-b", "-P", str(BAKE_SCRIPT), "--", "--all"]
    log(f"run: {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if proc.returncode != 0:
        raise HeroCaptureError(f"Blender bake failed exit={proc.returncode}")


def validate_manifest(ids: tuple[str, ...] | list[str] | None = None) -> dict:
    if not MANIFEST.is_file():
        raise HeroCaptureError(f"missing manifest: {MANIFEST}")
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    q = data.get("quality")
    if q not in {
        "film_displace_v1",
        "runway_hd_displace_v1",
        "runway_i2v_displace_v1",
        "runway_film_medal_v1",
    }:
        raise HeroCaptureError(f"unexpected manifest quality: {q!r}")
    by_id = {e["id"]: e for e in data.get("emblems") or [] if isinstance(e, dict) and e.get("id")}
    targets = list(ids) if ids else list(CHAPTER_IDS)
    for emblem_id in targets:
        if emblem_id not in by_id:
            raise HeroCaptureError(f"manifest missing required id {emblem_id}")
        glb_path = ROOT / "public" / Path(*str(by_id[emblem_id]["glb"]).split("/"))
        size = validate_glb_file(glb_path)
        log(f"OK {emblem_id}: {glb_path.name} ({size} B)")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="Local film-displace hero capture")
    parser.add_argument("--bake", action="store_true", help="Run Blender displace bake")
    parser.add_argument("--validate", action="store_true", help="Validate capture GLBs + manifest")
    parser.add_argument("--ids", nargs="+", help="Subset of emblem ids")
    args = parser.parse_args()
    if not args.bake and not args.validate:
        args.bake = True
        args.validate = True
    try:
        if args.bake:
            run_bake(args.ids)
        if args.validate or args.bake:
            validate_manifest(args.ids)
        log("PASS")
        return 0
    except HeroCaptureError as exc:
        print(f"[hero-capture] FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
