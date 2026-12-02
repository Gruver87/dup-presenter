"""Regenerate HQ gallery PNGs for universe_inside_3d from cinema HD masters.

Fail-closed: refuses missing sources; writes under public/cinema/universe3d_frames/hq/.
Does not invent frames — only extracts from on-disk chapter HD mp4 / stills.

Usage:
  python scripts/regen_universe3d_hq_frames.py
  python scripts/regen_universe3d_hq_frames.py --ids u0 u3
  python scripts/regen_universe3d_hq_frames.py --dry-run
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CINEMA = ROOT / "public" / "cinema"
FRAMES = CINEMA / "universe3d_frames"
HQ = FRAMES / "hq"
DECK = ROOT / "decks" / "dup-labs-universe-3d-inside.json"

# Chapter still slots used by the production deck gallery_frames (hq/*.png).
# Prefer extracting from chapter HD mp4 when present; else copy existing jpg still upscaled.
CHAPTER_SOURCES: dict[str, dict[str, object]] = {
    "u0": {"hd": None, "stills": ["u0_0.jpg", "u0_1.jpg"], "times_sec": [2.0, 8.0]},
    "u1": {"hd": "dup_01_protocol_hd.mp4", "stills": ["u1_0.jpg", "u1_1.jpg"], "times_sec": [3.0, 10.0]},
    "u2": {"hd": "dup_02_presenter_hd.mp4", "stills": ["u2_0.jpg", "u2_1.jpg"], "times_sec": [3.0, 10.0]},
    "u3": {"hd": "dup_03_market_radar_hd.mp4", "stills": ["u3_0.jpg", "u3_1.jpg"], "times_sec": [3.0, 10.0]},
    "u4": {"hd": "dup_04_trust_plane_hd.mp4", "stills": ["u4_0.jpg", "u4_1.jpg"], "times_sec": [3.0, 10.0]},
    "u5": {"hd": "dup_05_dup_lab_hd.mp4", "stills": ["u5_0.jpg", "u5_1.jpg"], "times_sec": [3.0, 10.0]},
    "u6": {"hd": "dup_06_policy_gate_hd.mp4", "stills": ["u6_0.jpg", "u6_1.jpg"], "times_sec": [3.0, 10.0]},
    "u7": {"hd": "dup_07_experimental_hd.mp4", "stills": ["u7_0.jpg", "u7_1.jpg"], "times_sec": [3.0, 10.0]},
    "u8": {"hd": "dup_08_evidence_graph_hd.mp4", "stills": ["u8_0.jpg", "u8_1.jpg"], "times_sec": [3.0, 10.0]},
    "u9": {"hd": None, "stills": ["u9_0.jpg", "u9_1.jpg"], "times_sec": [2.0, 8.0]},
    "u10": {"hd": None, "stills": ["u10_0.jpg"], "times_sec": [4.0]},
    "u11": {"hd": None, "stills": ["u11_0.jpg"], "times_sec": [4.0]},
}


class RegenError(RuntimeError):
    """Fail-closed HQ regen error."""


def log(msg: str) -> None:
    print(f"[regen-hq] {msg}", flush=True)


def find_ffmpeg() -> str:
    which = shutil.which("ffmpeg")
    if which:
        return which
    # imageio-ffmpeg fallback (Windows presenter toolchain)
    try:
        import imageio_ffmpeg  # type: ignore

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception as exc:  # noqa: BLE001
        raise RegenError(f"ffmpeg not found on PATH / imageio_ffmpeg: {exc}") from exc


def extract_frame(ffmpeg: str, src: Path, t_sec: float, dest: Path, *, scale: int = 1920) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-ss",
        f"{t_sec:.3f}",
        "-i",
        str(src),
        "-frames:v",
        "1",
        "-vf",
        f"scale={scale}:-2:flags=lanczos",
        "-q:v",
        "2",
        str(dest),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not dest.is_file() or dest.stat().st_size < 1024:
        err = (proc.stderr or proc.stdout or "")[-400:]
        raise RegenError(f"ffmpeg failed for {src.name}@{t_sec}: {err}")


def upscale_still(src: Path, dest: Path, *, width: int = 1920) -> None:
    try:
        from PIL import Image
    except ImportError as exc:
        raise RegenError("Pillow required to upscale stills") from exc
    im = Image.open(src).convert("RGB")
    if im.width < 640 or im.height < 360:
        raise RegenError(f"still too small: {src}")
    ratio = width / float(im.width)
    h = max(1, int(round(im.height * ratio)))
    out = im.resize((width, h), Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    out.save(dest, "PNG", optimize=True)


def regen_chapter(cid: str, *, ffmpeg: str, dry_run: bool) -> list[Path]:
    meta = CHAPTER_SOURCES.get(cid)
    if meta is None:
        raise RegenError(f"unknown chapter id: {cid}")
    stills = list(meta["stills"])  # type: ignore[arg-type]
    times = list(meta["times_sec"])  # type: ignore[arg-type]
    hd_name = meta.get("hd")
    written: list[Path] = []
    hd_path = CINEMA / str(hd_name) if hd_name else None
    use_hd = bool(hd_path and hd_path.is_file())
    for idx, still_name in enumerate(stills):
        out_name = still_name.replace(".jpg", ".png")
        dest = HQ / out_name
        if dry_run:
            log(f"dry-run {cid}: -> {dest.relative_to(ROOT)}")
            written.append(dest)
            continue
        if use_hd and idx < len(times):
            extract_frame(ffmpeg, hd_path, float(times[idx]), dest)  # type: ignore[arg-type]
            log(f"{cid}: HD extract {hd_path.name}@{times[idx]} -> {dest.name}")
        else:
            src = FRAMES / still_name
            if not src.is_file():
                raise RegenError(f"{cid}: missing still {src}")
            upscale_still(src, dest)
            log(f"{cid}: upscale {still_name} -> {dest.name}")
        written.append(dest)
    return written


def verify_deck_paths() -> None:
    if not DECK.is_file():
        raise RegenError(f"missing deck: {DECK}")
    deck = json.loads(DECK.read_text(encoding="utf-8"))
    missing: list[str] = []
    for slide in deck.get("slides") or []:
        u3 = slide.get("universe3d") or {}
        for rel in u3.get("gallery_frames") or []:
            p = ROOT / "public" / str(rel).replace("\\", "/")
            if not p.is_file():
                missing.append(str(rel))
    if missing:
        raise RegenError(f"deck gallery_frames missing on disk after regen: {missing[:8]}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Regen universe3d HQ gallery PNGs")
    ap.add_argument("--ids", nargs="+", help="Chapter ids (u0..u11)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-deck-check", action="store_true")
    args = ap.parse_args()
    ids = list(args.ids) if args.ids else list(CHAPTER_SOURCES.keys())
    try:
        ffmpeg = find_ffmpeg()
        log(f"ffmpeg={ffmpeg}")
        for cid in ids:
            regen_chapter(cid, ffmpeg=ffmpeg, dry_run=args.dry_run)
        if not args.dry_run and not args.skip_deck_check:
            verify_deck_paths()
            log("deck gallery_frames OK")
        log("DONE")
        return 0
    except RegenError as exc:
        log(f"FAIL: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
