"""Runway-only hero refine: I2V on HD emblem crops → best frame → Blender displace bake.

Uses ONLY RUNWAYML_API_SECRET (fail-closed). Requires interactive egress grant:
  python scripts/egress_approve.py --host api.dev.runwayml.com --ttl-min 30 --uses 100

Usage:
  python scripts/hero_capture_runway.py --bake
  python scripts/hero_capture_runway.py --bake --ids dup-market-radar dup-lab
  python scripts/hero_capture_runway.py --validate
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from cinema_api import (  # noqa: E402
    CinemaApiError,
    cinema_api_status,
    configured_provider,
    generate_video_runway,
)
from hero_capture_catalog import CHAPTER_HEROES, CHAPTER_IDS  # noqa: E402
from hero_capture_local import (  # noqa: E402
    CAPTURE_DIR,
    MANIFEST,
    HeroCaptureError,
    prepare_crops,
    validate_glb_file,
)
from secret_guard import EgressApprovalRequired  # noqa: E402

WORK = ROOT / "work" / "hero_runway_refine"
BLENDER = Path(r"C:\Program Files\Blender Foundation\Blender 5.3\blender.exe")


def log(msg: str) -> None:
    print(f"[hero-runway] {msg}", flush=True)


def extract_best_frame(mp4: Path, dest_png: Path, *, frac: float = 0.55) -> None:
    import cv2  # noqa: PLC0415

    cap = cv2.VideoCapture(str(mp4))
    if not cap.isOpened():
        raise HeroCaptureError(f"cannot open refined video: {mp4}")
    n = float(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0)
    idx = int(max(0, min(n - 1, round(n * frac)))) if n > 0 else 0
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, bgr = cap.read()
    cap.release()
    if not ok:
        raise HeroCaptureError(f"frame extract failed {mp4.name} idx={idx}")
    h, w = bgr.shape[:2]
    side = min(h, w)
    cx, cy = w // 2, h // 2
    left = max(0, min(w - side, cx - side // 2))
    top = max(0, min(h - side, cy - side // 2))
    crop = bgr[top : top + side, left : left + side]
    crop = cv2.resize(crop, (1536, 1536), interpolation=cv2.INTER_LANCZOS4)
    dest_png.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(dest_png), crop, [cv2.IMWRITE_PNG_COMPRESSION, 3])
    log(f"frame {mp4.name}[{idx}] -> {dest_png.relative_to(ROOT)}")


def refine_one(emblem_id: str) -> Path:
    crop = CAPTURE_DIR / f"{emblem_id}_crop.png"
    if not crop.is_file():
        raise HeroCaptureError(f"missing crop {crop}; prepare_crops first")
    motion = str(CHAPTER_HEROES[emblem_id]["motion"])
    WORK.mkdir(parents=True, exist_ok=True)
    vid = WORK / f"{emblem_id}_refine.mp4"
    if vid.is_file() and vid.stat().st_size > 200_000:
        log(f"cache hit {vid.name}")
    else:
        log(f"Runway I2V {emblem_id} (gen4_turbo 5s)…")
        try:
            meta = generate_video_runway(
                crop,
                motion,
                out_path=vid,
                duration=5,
                ratio="960:960",
                model="gen4_turbo",
            )
        except EgressApprovalRequired as exc:
            raise HeroCaptureError(str(exc)) from exc
        except CinemaApiError as exc:
            raise HeroCaptureError(str(exc)) from exc
        log(f"  -> {meta.get('path')} bytes={meta.get('bytes')} credits={meta.get('credits')}")
    out_crop = CAPTURE_DIR / f"{emblem_id}_crop.png"
    extract_best_frame(vid, out_crop)
    return out_crop


def cmd_bake(ids: list[str]) -> None:
    if configured_provider() != "runway":
        raise HeroCaptureError("RUNWAYML_API_SECRET missing in this process")
    for eid in ids:
        if eid not in CHAPTER_HEROES:
            raise HeroCaptureError(f"unknown emblem {eid}")
    st = cinema_api_status()
    log(f"status provider={st.get('provider')} budget={st.get('budget')} ids={ids}")
    # Fresh HD crops for targets that lack refine cache (I2V input)
    need_crop = [
        eid
        for eid in ids
        if not ((WORK / f"{eid}_refine.mp4").is_file() and (WORK / f"{eid}_refine.mp4").stat().st_size > 200_000)
    ]
    if need_crop:
        prepare_crops(need_crop)
    for eid in ids:
        refine_one(eid)
    if not BLENDER.is_file():
        raise HeroCaptureError(f"Blender not found: {BLENDER}")
    bake_script = ROOT / "scripts" / "blender_film_displace_hero.py"
    cmd = [str(BLENDER), "-b", "-P", str(bake_script), "--"]
    for eid in ids:
        cmd.extend(["--id", eid])
    log(f"run: {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if proc.returncode != 0:
        raise HeroCaptureError(f"Blender bake failed exit={proc.returncode}")
    if MANIFEST.is_file():
        data = json.loads(MANIFEST.read_text(encoding="utf-8"))
        data["quality"] = "runway_film_medal_v1"
        data["local_only"] = False
        data["provider"] = "runway_gen4_turbo + blender_film_medal"
        data["connected_api"] = "RUNWAYML_API_SECRET"
        for e in data.get("emblems") or []:
            if isinstance(e, dict) and e.get("id") in ids:
                e["quality"] = "runway_film_medal_v1"
        MANIFEST.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    validate_after_runway(ids)


def validate_after_runway(ids: list[str] | None = None) -> None:
    targets = ids or list(CHAPTER_IDS)
    if not MANIFEST.is_file():
        raise HeroCaptureError(f"missing manifest: {MANIFEST}")
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    q = data.get("quality")
    if q not in {
        "runway_i2v_displace_v1",
        "runway_hd_displace_v1",
        "film_displace_v1",
        "runway_film_medal_v1",
    }:
        raise HeroCaptureError(f"unexpected quality: {q!r}")
    for eid in targets:
        path = CAPTURE_DIR / f"{eid}.glb"
        n = validate_glb_file(path)
        log(f"OK {eid}: {path.name} ({n} B)")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bake", action="store_true")
    ap.add_argument("--validate", action="store_true")
    ap.add_argument("--ids", nargs="+", help="Subset of chapter emblem ids")
    args = ap.parse_args()
    if not args.bake and not args.validate:
        args.bake = True
    ids = list(args.ids) if args.ids else list(CHAPTER_IDS)
    try:
        if args.bake:
            cmd_bake(ids)
        if args.validate and not args.bake:
            validate_after_runway(ids)
        log("PASS")
        return 0
    except HeroCaptureError as exc:
        print(f"[hero-runway] FAIL: {exc}", file=sys.stderr)
        print(
            "Need grant in THIS repo:\n"
            "  cd D:\\DUP_Projects\\dup-presenter\n"
            "  python scripts/egress_approve.py --host api.dev.runwayml.com --ttl-min 30 --uses 100\n"
            "  type exactly: APPROVE api.dev.runwayml.com",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
