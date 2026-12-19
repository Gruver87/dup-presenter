#!/usr/bin/env python3
"""Phase 3A — 2-Stage Cinema Color Pipeline (Shot Matching + 3D .cube LUT + zscale BT.709).

Replaces browser CSS ``contrast()/saturate()`` filters on cinema masters with a real
two-stage FFmpeg color pipeline aligned with ASWF / ACES / Rec.709 practice:
  - Stage 1 (Technical Shot Match): measures per-shot luma percentiles (p5/p50/p95) and RGB
    medians across sampled frames, then computes bounded primary correction (``eq`` +
    ``colorbalance``) so shots from different sources share a neutral working exposure/WB.
  - Stage 2 (Creative Look & Legalization): applies ONE unified 17x17x17 3D ``.cube`` LUT
    (``lut3d=interp=tetrahedral``) + optional subtle organic grain + ``zscale`` BT.709 matrix
    conversion + explicit ``setparams`` BT.709 color tags.

SHA-256 content-keyed cache under ``work/color_cache/`` prevents redundant re-grading.

CLI:
    python scripts/color_pipeline.py --ensure-luts
    python scripts/color_pipeline.py --input clip.mp4 --lut dup_obsidian_cyan --out graded.mp4
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

SCRIPTS_DIR = Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from broadcast_encode import _find_encoder_ffmpeg, bt709_vui_args  # noqa: E402

ROOT = SCRIPTS_DIR.parent
LUTS_DIR = ROOT / "assets" / "luts"
COLOR_CACHE_DIR = ROOT / "work" / "color_cache"
LUT_SIZE = 17
SCHEMA_VERSION = "dup-color-pipeline/2"  # /2: BT.709 written into the H.264 VUI, not only the container

BUILTIN_LUTS: tuple[str, ...] = (
    "dup_obsidian_cyan",
    "dup_kodak_2383",
    "dup_neutral_filmic",
)


class ColorPipelineError(RuntimeError):
    """Raised when LUT generation, shot measurement, or color grading fails closed."""


def _filmic_scurve(x: np.ndarray, strength: float = 0.22) -> np.ndarray:
    """Smooth monotone filmic S-curve preserving black toe and soft highlight roll-off."""
    xc = np.clip(x, 0.0, 1.0)
    # Smoothstep blend toward gentle S-curve; strictly monotone for strength in [0, 0.45]
    s = xc * xc * (3.0 - 2.0 * xc)
    return np.clip(xc * (1.0 - strength) + s * strength, 0.0, 1.0)


def _eval_lut_rgb(look: str, r: np.ndarray, g: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Deterministic analytical 3D color transform for built-in cinema LUTs."""
    if look == "dup_neutral_filmic":
        ro = _filmic_scurve(r, 0.18)
        go = _filmic_scurve(g, 0.18)
        bo = _filmic_scurve(b, 0.18)
        return ro, go, bo

    if look == "dup_obsidian_cyan":
        # Deep clean shadows with subtle cyan/teal split + crisp neutral-warm highlights
        ro = _filmic_scurve(r, 0.28)
        go = _filmic_scurve(g, 0.25)
        bo = _filmic_scurve(b, 0.24)
        luma = 0.2126 * ro + 0.7152 * go + 0.0722 * bo
        shadow_w = np.clip(1.0 - luma * 2.1, 0.0, 1.0) ** 1.6
        hi_w = np.clip((luma - 0.55) / 0.45, 0.0, 1.0) ** 1.4
        # Gentle teal shadow cool-shift, warm clean speculars, slight chroma richness
        ro = ro - 0.022 * shadow_w + 0.018 * hi_w
        go = go + 0.008 * shadow_w + 0.008 * hi_w
        bo = bo + 0.032 * shadow_w - 0.010 * hi_w
        # Modest saturation boost (+10%) around luma
        l2 = 0.2126 * ro + 0.7152 * go + 0.0722 * bo
        ro = np.clip(l2 + (ro - l2) * 1.10, 0.0, 1.0)
        go = np.clip(l2 + (go - l2) * 1.10, 0.0, 1.0)
        bo = np.clip(l2 + (bo - l2) * 1.10, 0.0, 1.0)
        return ro, go, bo

    if look == "dup_kodak_2383":
        # Classic print-film split: cool teal-blue shadows, warm golden highlights, richer reds
        ro = _filmic_scurve(r, 0.30)
        go = _filmic_scurve(g, 0.28)
        bo = _filmic_scurve(b, 0.30)
        luma = 0.2126 * ro + 0.7152 * go + 0.0722 * bo
        shadow_w = np.clip(1.0 - luma * 2.2, 0.0, 1.0) ** 1.5
        hi_w = np.clip((luma - 0.45) / 0.55, 0.0, 1.0) ** 1.3
        ro = ro - 0.018 * shadow_w + 0.032 * hi_w
        go = go + 0.004 * shadow_w + 0.014 * hi_w
        bo = bo + 0.026 * shadow_w - 0.026 * hi_w
        l2 = 0.2126 * ro + 0.7152 * go + 0.0722 * bo
        ro = np.clip(l2 + (ro - l2) * 1.08, 0.0, 1.0)
        go = np.clip(l2 + (go - l2) * 1.05, 0.0, 1.0)
        bo = np.clip(l2 + (bo - l2) * 1.06, 0.0, 1.0)
        return ro, go, bo

    raise ColorPipelineError(f"Unknown built-in LUT look {look!r}; allowed: {list(BUILTIN_LUTS)}")


def generate_cube_lut(look: str, out_path: Path, *, size: int = LUT_SIZE) -> Path:
    """Write a valid Adobe 3D ``.cube`` LUT file (RGB order: R fastest, then G, then B)."""
    if not (9 <= size <= 65):
        raise ColorPipelineError(f"LUT size must be in 9..65, got {size}")
    grid = np.linspace(0.0, 1.0, size, dtype=np.float64)
    # Adobe .cube ordering: B outer, G middle, R inner (fastest)
    b_arr, g_arr, r_arr = np.meshgrid(grid, grid, grid, indexing="ij")
    ro, go, bo = _eval_lut_rgb(look, r_arr.ravel(), g_arr.ravel(), b_arr.ravel())

    lines = [
        f'TITLE "{look}"',
        f"LUT_3D_SIZE {size}",
        "DOMAIN_MIN 0.0 0.0 0.0",
        "DOMAIN_MAX 1.0 1.0 1.0",
    ]
    for rv, gv, bv in zip(ro, go, bo):
        lines.append(f"{rv:.6f} {gv:.6f} {bv:.6f}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".tmp.cube")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(out_path)
    return out_path


def ensure_builtin_luts(luts_dir: Path = LUTS_DIR) -> dict[str, Path]:
    """Ensure all built-in 3D ``.cube`` LUTs exist on disk and return ``{name: Path}``."""
    out: dict[str, Path] = {}
    for name in BUILTIN_LUTS:
        p = luts_dir / f"{name}.cube"
        if not p.is_file() or p.stat().st_size < 1024:
            generate_cube_lut(name, p)
        out[name] = p
    return out


def resolve_lut_path(lut_ref: str | Path, *, luts_dir: Path = LUTS_DIR) -> Path:
    """Resolve a built-in LUT name or explicit ``.cube`` file path (fail-closed)."""
    if isinstance(lut_ref, Path):
        p = lut_ref
    else:
        raw = str(lut_ref or "").strip()
        if not raw:
            raise ColorPipelineError("LUT reference must be non-empty")
        if raw in BUILTIN_LUTS:
            return ensure_builtin_luts(luts_dir)[raw]
        p = Path(raw)
        if not p.is_absolute() and (luts_dir / raw).is_file():
            p = luts_dir / raw
    if not p.is_file() or p.suffix.lower() != ".cube":
        raise ColorPipelineError(f"3D LUT .cube file not found or invalid: {p}")
    return p


def measure_shot_color(
    video_path: Path | str,
    *,
    sample_count: int = 5,
    start_sec: float | None = None,
    end_sec: float | None = None,
) -> dict[str, float]:
    """Measure shot exposure & RGB white-balance statistics across sampled frames."""
    path = Path(video_path)
    if not path.is_file():
        raise ColorPipelineError(f"Video file not found: {path}")
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise ColorPipelineError(f"OpenCV cannot open video: {path}")
    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        dur = (n_frames / fps) if (fps > 0 and n_frames > 0) else 2.0
        t0 = max(0.0, float(start_sec)) if start_sec is not None else 0.0
        t1 = min(dur, float(end_sec)) if end_sec is not None else dur
        if t1 <= t0:
            t0, t1 = 0.0, dur

        n = max(1, int(sample_count))
        ts_list = [t0 + (t1 - t0) * ((i + 0.5) / n) for i in range(n)]
        r_meds, g_meds, b_meds, y_p5s, y_p50s, y_p95s = [], [], [], [], [], []
        for ts in ts_list:
            cap.set(cv2.CAP_PROP_POS_MSEC, ts * 1000.0)
            ok, bgr = cap.read()
            if not ok or bgr is None or bgr.size == 0:
                continue
            small = cv2.resize(bgr, (240, 135), interpolation=cv2.INTER_AREA)
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
            luma = 0.2126 * rgb[:, :, 0] + 0.7152 * rgb[:, :, 1] + 0.0722 * rgb[:, :, 2]
            r_meds.append(float(np.mean(rgb[:, :, 0])))
            g_meds.append(float(np.mean(rgb[:, :, 1])))
            b_meds.append(float(np.mean(rgb[:, :, 2])))
            p5, p50, p95 = [float(v) for v in np.percentile(luma, [5, 50, 95])]
            y_p5s.append(p5)
            y_p50s.append(p50)
            y_p95s.append(p95)
        if not y_p50s:
            raise ColorPipelineError(f"Decoded zero readable frames for color measurement: {path}")
        return {
            "r_mean": round(float(np.median(r_meds)), 4),
            "g_mean": round(float(np.median(g_meds)), 4),
            "b_mean": round(float(np.median(b_meds)), 4),
            "luma_p5": round(float(np.median(y_p5s)), 4),
            "luma_p50": round(float(np.median(y_p50s)), 4),
            "luma_p95": round(float(np.median(y_p95s)), 4),
        }
    finally:
        cap.release()


def compute_shot_match_params(
    stats: dict[str, float],
    *,
    target_luma_p50: float = 0.26,
    max_gamma_delta: float = 0.22,
    max_wb_shift: float = 0.14,
) -> dict[str, float]:
    """Compute bounded Stage-1 primary correction (gamma + white balance) to normalize a shot.

    Clamped strictly so dark obsidian/night shots are harmonized without ever lifting blacks
    into washed-out grey.
    """
    p50 = max(0.03, min(0.95, float(stats["luma_p50"])))
    tgt = max(0.08, min(0.65, float(target_luma_p50)))

    # Solve p50^(1/gamma) ~= tgt -> gamma = ln(p50)/ln(tgt), softly damped & clamped
    raw_gamma = math.log(p50) / math.log(tgt)
    gamma = max(1.0 - max_gamma_delta, min(1.0 + max_gamma_delta, 1.0 + (raw_gamma - 1.0) * 0.55))

    # Subtle neutral white balance on midtones toward average channel mean (50% damped)
    rm = float(stats["r_mean"])
    gm = float(stats["g_mean"])
    bm = float(stats["b_mean"])
    avg = max(1e-4, (rm + gm + bm) / 3.0)
    rm_shift = max(-max_wb_shift, min(max_wb_shift, ((avg - rm) / avg) * 0.35))
    gm_shift = max(-max_wb_shift, min(max_wb_shift, ((avg - gm) / avg) * 0.35))
    bm_shift = max(-max_wb_shift, min(max_wb_shift, ((avg - bm) / avg) * 0.35))

    return {
        "gamma": round(gamma, 4),
        "rm": round(rm_shift, 4),
        "gm": round(gm_shift, 4),
        "bm": round(bm_shift, 4),
    }


def _escape_ffmpeg_filter_path(path: Path) -> str:
    """Escape a filesystem path cleanly for FFmpeg filter options (including Windows drive colons)."""
    s = path.resolve().as_posix()
    return s.replace("\\", "/").replace(":", r"\:").replace("'", r"\'")


def build_color_filter_chain(
    *,
    match_params: dict[str, float] | None = None,
    lut_path: Path | None = None,
    grain_strength: int = 3,
    target_width: int | None = None,
    target_height: int | None = None,
) -> str:
    """Build deterministic 2-stage FFmpeg video filtergraph: Match -> 3D LUT -> Grain -> zscale BT.709."""
    if not (0 <= int(grain_strength) <= 20):
        raise ColorPipelineError(f"grain_strength must be in 0..20, got {grain_strength}")
    parts: list[str] = []

    if target_width is not None and target_height is not None:
        parts.append(
            f"scale={int(target_width)}:{int(target_height)}:flags=lanczos:force_original_aspect_ratio=increase,"
            f"crop={int(target_width)}:{int(target_height)}"
        )

    # Stage 1: Technical shot-to-shot primary correction
    if match_params:
        gamma = float(match_params.get("gamma", 1.0))
        if abs(gamma - 1.0) > 1e-3:
            parts.append(f"eq=gamma={gamma:.4f}")
        rm = float(match_params.get("rm", 0.0))
        gm = float(match_params.get("gm", 0.0))
        bm = float(match_params.get("bm", 0.0))
        if max(abs(rm), abs(gm), abs(bm)) > 1e-3:
            parts.append(f"colorbalance=rm={rm:.4f}:gm={gm:.4f}:bm={bm:.4f}")

    # Stage 2: Creative 3D LUT in RGB space (tetrahedral interpolation) + BT.709 legalize.
    if lut_path is not None:
        esc = _escape_ffmpeg_filter_path(lut_path)
        parts.append("format=rgb24")
        parts.append(f"lut3d=file='{esc}':interp=tetrahedral")

    parts.append("zscale=matrix=709:range=limited:filter=lanczos")
    parts.append("format=yuv420p")
    # Film grain MUST run after the BT.709 YUV legalize. ``noise`` (allf=t+u) placed before ``zscale``
    # produces horizontal green line banding across the whole frame (verified on the director cut:
    # row-green-excess std 37.9 with grain-before-zscale vs 3.7 with grain-after; see
    # work/lines_check/isolate_grade.py). Do not move it back upstream.
    if int(grain_strength) > 0:
        parts.append(f"noise=alls={int(grain_strength)}:allf=t+u")
    parts.append("setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv")
    return ",".join(parts)


def _probe_video_wh(path: Path) -> tuple[int, int]:
    """Best-effort width/height for level selection; (0, 0) if probe fails."""
    try:
        from audio_fx import find_ffprobe

        ffprobe = find_ffprobe()
        res = subprocess.run(
            [
                str(ffprobe), "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of", "json", str(path),
            ],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        if res.returncode != 0:
            return 0, 0
        data = json.loads(res.stdout or "{}")
        streams = data.get("streams") or []
        if not streams:
            return 0, 0
        return int(streams[0].get("width") or 0), int(streams[0].get("height") or 0)
    except Exception:  # noqa: BLE001 — probe is advisory for level pick
        return 0, 0


def grade_video_file(
    src_path: Path | str,
    dst_path: Path | str | None = None,
    *,
    lut: str | Path = "dup_obsidian_cyan",
    auto_match: bool = True,
    target_luma_p50: float = 0.26,
    grain_strength: int = 3,
    crf: int = 16,
    preset: str = "medium",
    use_cache: bool = True,
    cache_dir: Path = COLOR_CACHE_DIR,
    timeout_sec: float = 300.0,
    maxrate: str | None = None,
    bufsize: str | None = None,
    h264_level: str | None = None,
) -> dict[str, Any]:
    """Run the 2-stage cinema color pipeline on ``src_path`` and write a BT.709 graded MP4.

    ``timeout_sec`` bounds the single FFmpeg encode; full-length masters need a larger budget on CPU.
    ``h264_level`` defaults from source resolution (4.1 ≤1080p, 5.1 for UHD).
    """
    src = Path(src_path)
    if not src.is_file():
        raise ColorPipelineError(f"Source video not found: {src}")
    lut_file = resolve_lut_path(lut)
    ffmpeg = _find_encoder_ffmpeg()

    before = measure_shot_color(src)
    match_params = compute_shot_match_params(before, target_luma_p50=target_luma_p50) if auto_match else None
    vf = build_color_filter_chain(
        match_params=match_params,
        lut_path=lut_file,
        grain_strength=grain_strength,
    )

    src_w, src_h = _probe_video_wh(src)
    level = str(h264_level or ("5.1" if max(src_w, src_h) > 1920 else "4.1")).strip()
    if level not in {"4.1", "5.1"}:
        raise ColorPipelineError(f"unsupported h264_level {h264_level!r}; allowed: 4.1, 5.1")

    hasher = hashlib.sha256()
    with src.open("rb") as fh:
        while True:
            chunk = fh.read(1024 * 1024)
            if not chunk:
                break
            hasher.update(chunk)
    src_sha = hasher.hexdigest()
    lut_sha = hashlib.sha256(lut_file.read_bytes()).hexdigest()[:12]
    cache_key = hashlib.sha256(
        f"{SCHEMA_VERSION}|{src_sha}|{lut_sha}|{vf}|crf={crf}|{preset}|L{level}".encode("utf-8")
    ).hexdigest()[:16]

    out = Path(dst_path) if dst_path is not None else (cache_dir / f"{src.stem}_{cache_key}.mp4")
    out.parent.mkdir(parents=True, exist_ok=True)
    cached_hit = False

    if use_cache and out.is_file() and out.stat().st_size > 1024:
        cached_hit = True
    else:
        tmp = out.with_name(f".{out.stem}.tmp.mp4")
        cmd = [
            str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(src),
            "-vf", vf,
            "-c:v", "libx264", "-preset", str(preset), "-crf", str(int(crf)),
            "-profile:v", "high", "-level:v", level,
            *(["-maxrate", str(maxrate)] if maxrate else []),
            *(["-bufsize", str(bufsize)] if bufsize else []),
            "-pix_fmt", "yuv420p",
            *bt709_vui_args("libx264"),
            "-c:a", "copy",
            "-movflags", "+faststart",
            str(tmp),
        ]
        res = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=float(timeout_sec)
        )
        if res.returncode != 0 or not tmp.is_file():
            if tmp.is_file():
                tmp.unlink(missing_ok=True)
            raise ColorPipelineError(f"FFmpeg color grade failed ({res.returncode}): {res.stderr[-400:]}")
        tmp.replace(out)

    after = measure_shot_color(out)
    return {
        "schema": SCHEMA_VERSION,
        "src": str(src),
        "out": str(out),
        "lut": str(lut_file),
        "cached": cached_hit,
        "match_params": match_params,
        "filter_chain": vf,
        "before": before,
        "after": after,
    }


GRADE_MASTER_MAXRATE = "14M"
GRADE_MASTER_BUFSIZE = "28M"
GRADE_MASTER_MAXRATE_UHD = "45M"
GRADE_MASTER_BUFSIZE_UHD = "90M"


def grade_master_in_place(
    mp4_path: Path | str,
    *,
    lut: str | Path = "dup_obsidian_cyan",
    grain_strength: int = 2,
    crf: int = 16,
    timeout_sec: float = 1800.0,
) -> dict[str, Any]:
    """Apply the Stage-2 cinema grade to a finished master MP4, replacing it atomically.

    Used as the optional ``build_deck --cinema-grade`` post step (after the Remotion render and
    before loudness normalization). Audio is stream-copied; the video is re-encoded once at BT.709.
    Fail-closed: any FFmpeg failure raises and leaves the original master untouched.
    UHD masters (>1920 on either side) use High@5.1 and the 45M/90M ceiling.
    """
    path = Path(mp4_path)
    if not path.is_file():
        raise ColorPipelineError(f"Master MP4 not found: {path}")
    src_w, src_h = _probe_video_wh(path)
    is_uhd = max(src_w, src_h) > 1920
    maxrate = GRADE_MASTER_MAXRATE_UHD if is_uhd else GRADE_MASTER_MAXRATE
    bufsize = GRADE_MASTER_BUFSIZE_UHD if is_uhd else GRADE_MASTER_BUFSIZE
    level = "5.1" if is_uhd else "4.1"
    tmp_out = path.with_name(f".{path.stem}.cinema_grade.tmp.mp4")
    try:
        rep = grade_video_file(
            path,
            tmp_out,
            lut=lut,
            auto_match=True,
            grain_strength=grain_strength,
            crf=crf,
            use_cache=False,
            timeout_sec=timeout_sec,
            # Match broadcast ceilings so grade cannot break Media QA bitrate gates.
            maxrate=maxrate,
            bufsize=bufsize,
            h264_level=level,
        )
        os.replace(tmp_out, path)
    finally:
        if tmp_out.exists():
            tmp_out.unlink(missing_ok=True)
    rep["master"] = str(path)
    return rep


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DUP Presenter Phase 3A 2-Stage Cinema Color Pipeline")
    parser.add_argument("--ensure-luts", action="store_true", help="Generate built-in 3D .cube LUTs in assets/luts/")
    parser.add_argument("--input", default="", help="Input MP4 video to grade")
    parser.add_argument("--out", default="", help="Output MP4 path")
    parser.add_argument("--lut", default="dup_obsidian_cyan", help="Built-in LUT name or path to .cube file")
    parser.add_argument("--no-match", action="store_true", help="Disable Stage-1 auto shot matching")
    parser.add_argument("--grain", type=int, default=3, help="Film grain strength 0..20 (default 3)")
    parser.add_argument("--json", action="store_true", help="Print JSON result")
    args = parser.parse_args(argv)

    try:
        if args.ensure_luts:
            luts = ensure_builtin_luts()
            out = {k: str(v) for k, v in luts.items()}
            print(json.dumps(out, indent=2) if args.json else f"[color] ensured LUTs: {list(out.keys())}")
            return 0
        if args.input:
            rep = grade_video_file(
                Path(args.input),
                Path(args.out) if args.out else None,
                lut=args.lut,
                auto_match=not args.no_match,
                grain_strength=args.grain,
            )
            print(json.dumps(rep, indent=2) if args.json else f"[color] graded -> {rep['out']} (lut={args.lut})")
            return 0
        parser.error("Provide --ensure-luts or --input")
    except (ColorPipelineError, OSError, ValueError) as exc:
        print(f"[color] FAIL: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
