"""Hybrid FFmpeg/Remotion Cinema Fast-Path with SHA-256 Per-Shot Cache (Phase 4).

Why this module exists:
  Rendering every frame of a multi-shot cinema film through headless Chromium (Remotion)
  re-encodes unchanged 1080p clips on every edit. Instead, this fast-path:
    1. Renders & color-grades each shot ONCE via FFmpeg (`scale/crop` -> Phase 3 Stage-1
       shot match -> Stage-2 3D `.cube` LUT + grain + `zscale` BT.709) and caches the
       normalized segment in `work/shot_cache/<sha20>.mp4` keyed by SHA-256 of:
       `(src_sha256, window, WxH@fps, lut_sha256, match_params, grain_strength)`.
    2. Editing 1 shot in an N-shot film re-encodes ONLY that shot (`cache_hits == N - 1`).
    3. Assembles hard cuts via instant FFmpeg stream-copy `concat` (or `xfade` on explicit
       act breaks), optionally composites a transparent Remotion HUD/title overlay plate
       (`overlay=format=auto:eof_action=pass`), muxes the 4-stem J/L-cut audio track with
       optional two-pass `-16 LUFS` loudness normalization, and verifies the final MP4 with
       `media_qa.run_media_qa`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any

from color_pipeline import (
    build_color_filter_chain,
    compute_shot_match_params,
    measure_shot_color,
    resolve_lut_path,
)
from media_qa import (
    _find_video_qa_ffmpeg,
    _probe_streams,
    measure_audio_mix_defects,
    run_media_qa,
)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SHOT_CACHE_DIR = ROOT / "work" / "shot_cache"
ASSEMBLER_SCHEMA_VERSION = "cinema_shot_v1"

ALLOWED_TRANSITIONS: frozenset[str] = frozenset(
    {"hard", "fade", "dissolve", "fadeblack", "fadewhite"}
)


class CinemaAssemblerError(RuntimeError):
    """Raised when hybrid FFmpeg cinema assembly fails closed."""


def _file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _shot_cache_key(
    *,
    src_sha256: str,
    start_sec: float,
    duration_sec: float,
    width: int,
    height: int,
    fps: int,
    lut_sha256: str,
    match_params: dict[str, float],
    grain_strength: float,
) -> str:
    payload = {
        "v": ASSEMBLER_SCHEMA_VERSION,
        "src_sha256": src_sha256,
        "start_sec": round(float(start_sec), 4),
        "duration_sec": round(float(duration_sec), 4),
        "width": int(width),
        "height": int(height),
        "fps": int(fps),
        "lut_sha256": lut_sha256,
        "match_params": {k: round(float(v), 5) for k, v in sorted(match_params.items())},
        "grain_strength": round(float(grain_strength), 4),
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _run_ffmpeg(cmd: list[str], *, context: str, timeout: float = 300.0) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        tail = (proc.stderr or "").strip()[-700:]
        raise CinemaAssemblerError(f"FFmpeg {context} failed (exit {proc.returncode}): {tail}")
    return proc


def _measure_loudnorm_pass1(
    ffmpeg: str,
    audio_path: Path,
    *,
    target_i: float = -16.0,
    target_tp: float = -1.5,
    target_lra: float = 11.0,
) -> dict[str, float]:
    cmd = [
        ffmpeg,
        "-hide_banner",
        "-i", str(audio_path),
        "-af", f"loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json",
        "-f", "null",
        "-",
    ]
    proc = _run_ffmpeg(cmd, context="loudnorm pass 1", timeout=120.0)
    matches = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr or "", flags=re.DOTALL)
    if not matches:
        raise CinemaAssemblerError("FFmpeg loudnorm pass 1 did not emit JSON measurement block")
    data = json.loads(matches[-1])
    out: dict[str, float] = {}
    for key in ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset"):
        try:
            val = float(data[key])
        except (KeyError, TypeError, ValueError) as exc:
            raise CinemaAssemblerError(f"Invalid loudnorm measurement {key!r}: {data.get(key)!r}") from exc
        if not (-120.0 <= val <= 40.0):
            raise CinemaAssemblerError(f"Out-of-range loudnorm measurement {key}={val}")
        out[key] = val
    return out


def render_or_fetch_cached_shot(
    src_path: Path,
    *,
    start_sec: float,
    duration_sec: float,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    lut: str | Path | None = "dup_obsidian_cyan",
    match_params: dict[str, float] | None = None,
    grain_strength: float = 1.5,
    cache_dir: Path = DEFAULT_SHOT_CACHE_DIR,
) -> dict[str, Any]:
    """Render a normalized, color-graded shot segment or return its SHA-256 cached MP4."""
    src = Path(src_path)
    if not src.is_file():
        raise CinemaAssemblerError(f"Shot source file not found: {src}")
    if start_sec < 0.0:
        raise CinemaAssemblerError(f"start_sec must be >= 0, got {start_sec}")
    if duration_sec <= 0.05:
        raise CinemaAssemblerError(f"duration_sec must be > 0.05s, got {duration_sec}")

    lut_path = resolve_lut_path(lut) if lut else None
    lut_sha = _file_sha256(lut_path) if lut_path is not None else ""
    src_sha = _file_sha256(src)
    mp = dict(match_params or {})

    key = _shot_cache_key(
        src_sha256=src_sha,
        start_sec=start_sec,
        duration_sec=duration_sec,
        width=width,
        height=height,
        fps=fps,
        lut_sha256=lut_sha,
        match_params=mp,
        grain_strength=grain_strength,
    )
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_mp4 = cache_dir / f"{key[:20]}.mp4"
    meta_json = cache_dir / f"{key[:20]}.json"

    if cached_mp4.is_file() and cached_mp4.stat().st_size > 0:
        return {
            "path": str(cached_mp4),
            "cache_key": key,
            "cache_hit": True,
            "duration_sec": round(float(duration_sec), 4),
        }

    ffmpeg = _find_video_qa_ffmpeg()
    color_vf = build_color_filter_chain(
        lut_path=lut_path,
        match_params=mp,
        grain_strength=int(round(grain_strength)),
        target_width=int(width),
        target_height=int(height),
    )
    vf = f"{color_vf},fps={int(fps)},setsar=1"
    tmp_mp4 = cached_mp4.with_suffix(".tmp.mp4")

    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-ss", f"{float(start_sec):.4f}",
        "-t", f"{float(duration_sec):.4f}",
        "-i", str(src),
        "-vf", vf,
        "-an",
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "16",
        "-g", str(int(fps)),
        "-pix_fmt", "yuv420p",
        "-colorspace", "bt709",
        "-color_primaries", "bt709",
        "-color_trc", "bt709",
        "-color_range", "tv",
        "-video_track_timescale", str(int(fps) * 1000),
        "-movflags", "+faststart",
        str(tmp_mp4),
    ]
    _run_ffmpeg(cmd, context=f"shot render {src.name}", timeout=240.0)
    os.replace(tmp_mp4, cached_mp4)
    meta_json.write_text(
        json.dumps(
            {
                "cache_key": key,
                "src": str(src),
                "src_sha256": src_sha,
                "start_sec": start_sec,
                "duration_sec": duration_sec,
                "width": width,
                "height": height,
                "fps": fps,
                "lut": str(lut_path) if lut_path else None,
                "match_params": mp,
                "grain_strength": grain_strength,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return {
        "path": str(cached_mp4),
        "cache_key": key,
        "cache_hit": False,
        "duration_sec": round(float(duration_sec), 4),
    }


DEFAULT_TARGET_LUMA_P50 = 0.26  # fixed film-independent Stage-1 target (see assemble_cinema_film docstring)


def assemble_cinema_film(
    shots: list[dict[str, Any]],
    *,
    out_path: Path,
    width: int = 1920,
    height: int = 1080,
    fps: int = 30,
    lut: str | Path | None = "dup_obsidian_cyan",
    match_shots: bool = True,
    grain_strength: float = 1.5,
    overlay_plate: Path | None = None,
    audio_path: Path | None = None,
    normalize_lufs: float | None = -16.0,
    cache_dir: Path = DEFAULT_SHOT_CACHE_DIR,
    run_qa: bool = True,
) -> dict[str, Any]:
    """Assemble a multi-shot cinema MP4 via SHA-256 per-shot cache + optional Remotion HUD overlay.

    Each shot dict supports:
      - ``id`` (optional str)
      - ``src`` (required path to video clip)
      - ``start_sec`` (float, default 0.0)
      - ``duration_sec`` (float, required > 0.05)
      - ``transition`` (str, default ``"hard"``; or ``"fade"|"dissolve"|"fadeblack"|"fadewhite"``)
      - ``transition_sec`` (float, default 0.4 when transition != "hard")
      - ``lut`` (optional override LUT name or `.cube` path)
      - ``grain_strength`` (optional float override)
    """
    t0 = time.monotonic()
    if not shots:
        raise CinemaAssemblerError("shots list must be non-empty")
    if overlay_plate is not None and not Path(overlay_plate).is_file():
        raise CinemaAssemblerError(f"overlay_plate not found: {overlay_plate}")
    if audio_path is not None and not Path(audio_path).is_file():
        raise CinemaAssemblerError(f"audio_path not found: {audio_path}")

    # Validate shot specs up front (fail-closed before any FFmpeg work)
    normalized_shots: list[dict[str, Any]] = []
    for idx, raw in enumerate(shots):
        src = Path(raw.get("src", ""))
        if not src.is_file():
            raise CinemaAssemblerError(f"shots[{idx}] source not found: {src}")
        start_sec = float(raw.get("start_sec", 0.0))
        dur_sec = float(raw.get("duration_sec", 0.0))
        if start_sec < 0.0 or dur_sec <= 0.05:
            raise CinemaAssemblerError(f"shots[{idx}] invalid window start={start_sec}, duration={dur_sec}")
        trans = str(raw.get("transition", "hard") or "hard").strip().lower()
        if trans not in ALLOWED_TRANSITIONS:
            raise CinemaAssemblerError(
                f"shots[{idx}] unsupported transition {trans!r}; allowed: {sorted(ALLOWED_TRANSITIONS)}"
            )
        trans_sec = float(raw.get("transition_sec", 0.4 if trans != "hard" else 0.0))
        if trans != "hard" and not (0.05 <= trans_sec < dur_sec):
            raise CinemaAssemblerError(
                f"shots[{idx}] transition_sec={trans_sec} must be in [0.05, {dur_sec})"
            )
        normalized_shots.append(
            {
                "id": str(raw.get("id") or f"shot_{idx:02d}"),
                "src": src,
                "start_sec": start_sec,
                "duration_sec": dur_sec,
                "transition": trans,
                "transition_sec": trans_sec if trans != "hard" else 0.0,
                "lut": raw.get("lut", lut),
                "grain_strength": float(raw.get("grain_strength", grain_strength)),
            }
        )

    # Stage 1: measure color stats across shots so every shot matches a unified baseline
    match_params_by_idx: list[dict[str, float]] = [{} for _ in normalized_shots]
    if match_shots:
        stats_list = [
            measure_shot_color(
                s["src"],
                start_sec=s["start_sec"],
                end_sec=s["start_sec"] + s["duration_sec"],
            )
            for s in normalized_shots
        ]
        # The target is a FIXED constant, not a median over the film. A film-relative target would make
        # every shot's match_params depend on every other shot, so editing one shot would invalidate the
        # whole SHA-256 cache. With a fixed target each shot's params depend only on its own pixels.
        match_params_by_idx = [
            compute_shot_match_params(st, target_luma_p50=DEFAULT_TARGET_LUMA_P50) for st in stats_list
        ]

    # Render or fetch each normalized shot segment from SHA-256 cache
    cached_segments: list[dict[str, Any]] = []
    cache_hits = 0
    cache_misses = 0
    for idx, spec in enumerate(normalized_shots):
        seg = render_or_fetch_cached_shot(
            spec["src"],
            start_sec=spec["start_sec"],
            duration_sec=spec["duration_sec"],
            width=width,
            height=height,
            fps=fps,
            lut=spec["lut"],
            match_params=match_params_by_idx[idx],
            grain_strength=spec["grain_strength"],
            cache_dir=cache_dir,
        )
        seg["id"] = spec["id"]
        seg["transition"] = spec["transition"]
        seg["transition_sec"] = spec["transition_sec"]
        if seg["cache_hit"]:
            cache_hits += 1
        else:
            cache_misses += 1
        cached_segments.append(seg)

    ffmpeg = _find_video_qa_ffmpeg()
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out.with_suffix(".tmp.mp4")

    has_xfade = any(s["transition"] != "hard" for s in cached_segments[1:])
    has_overlay = overlay_plate is not None

    # Optional two-pass loudnorm audio filter
    audio_filter: str | None = None
    if audio_path is not None and normalize_lufs is not None:
        # Fail-closed: a failed or non-finite pass-1 measurement raises and aborts the build.
        # No silent single-pass fallback (that would paint an unmeasured mix as broadcast-compliant).
        m = _measure_loudnorm_pass1(ffmpeg, Path(audio_path), target_i=float(normalize_lufs))
        audio_filter = (
            f"loudnorm=I={float(normalize_lufs)}:TP=-1.5:LRA=11:"
            f"measured_I={m['input_i']:.2f}:measured_TP={m['input_tp']:.2f}:"
            f"measured_LRA={m['input_lra']:.2f}:measured_thresh={m['input_thresh']:.2f}:"
            f"offset={m['target_offset']:.2f}:linear=true"
        )

    if not has_xfade and not has_overlay:
        # Pure hard-cut fast-path: stream-copy cached H.264 segments via concat demuxer (near-instant!)
        concat_list = out.parent / f".concat_{os.getpid()}_{int(time.time() * 1000)}.txt"
        try:
            lines = []
            for seg in cached_segments:
                esc = str(Path(seg["path"]).resolve()).replace("\\", "/").replace("'", "'\\''")
                lines.append(f"file '{esc}'")
            concat_list.write_text("\n".join(lines) + "\n", encoding="utf-8")

            cmd: list[str] = [
                ffmpeg,
                "-y",
                "-hide_banner",
                "-f", "concat",
                "-safe", "0",
                "-i", str(concat_list),
            ]
            if audio_path is not None:
                cmd += ["-i", str(audio_path), "-map", "0:v:0", "-map", "1:a:0"]
                if audio_filter:
                    cmd += ["-af", audio_filter]
                cmd += ["-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"]
            else:
                cmd += ["-c:v", "copy", "-an"]
            cmd += [
                "-colorspace", "bt709",
                "-color_primaries", "bt709",
                "-color_trc", "bt709",
                "-color_range", "tv",
                "-movflags", "+faststart",
                str(tmp_out),
            ]
            _run_ffmpeg(cmd, context="hard-cut concat assembly", timeout=180.0)
        finally:
            if concat_list.exists():
                concat_list.unlink(missing_ok=True)
    else:
        # Filtergraph path for act-break xfade and/or transparent Remotion HUD/title overlay plate
        cmd = [ffmpeg, "-y", "-hide_banner"]
        for seg in cached_segments:
            cmd += ["-i", str(seg["path"])]
        ov_idx: int | None = None
        if has_overlay:
            ov_idx = len(cached_segments)
            ov_path = Path(overlay_plate)  # type: ignore[arg-type]
            if ov_path.suffix.lower() in {".png", ".webp"}:
                cmd += ["-loop", "1", "-i", str(ov_path)]
            else:
                cmd += ["-i", str(ov_path)]
        aud_idx: int | None = None
        if audio_path is not None:
            aud_idx = len(cached_segments) + (1 if has_overlay else 0)
            cmd += ["-i", str(audio_path)]

        fc_parts: list[str] = []
        n = len(cached_segments)
        if not has_xfade:
            inputs = "".join(f"[{i}:v]" for i in range(n))
            fc_parts.append(f"{inputs}concat=n={n}:v=1:a=0[v_base]")
            base_label = "[v_base]"
        else:
            prev_label = "[0:v]"
            elapsed = float(cached_segments[0]["duration_sec"])
            for i in range(1, n):
                seg = cached_segments[i]
                tr = seg["transition"] if seg["transition"] != "hard" else "fade"
                td = float(seg["transition_sec"]) if seg["transition"] != "hard" else 0.04
                offset = max(0.0, elapsed - td)
                out_lbl = f"[vx{i}]"
                fc_parts.append(
                    f"{prev_label}[{i}:v]xfade=transition={tr}:duration={td:.3f}:offset={offset:.3f}{out_lbl}"
                )
                prev_label = out_lbl
                elapsed = offset + float(seg["duration_sec"])
            base_label = prev_label

        if has_overlay and ov_idx is not None:
            fc_parts.append(f"[{ov_idx}:v]scale={int(width)}:{int(height)},format=rgba[v_ov]")
            fc_parts.append(
                f"{base_label}[v_ov]overlay=0:0:shortest=1:eof_action=pass:format=auto,"
                f"format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[v_out]"
            )
            final_v = "[v_out]"
        else:
            fc_parts.append(
                f"{base_label}format=yuv420p,"
                f"setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[v_out]"
            )
            final_v = "[v_out]"

        cmd += ["-filter_complex", ";".join(fc_parts), "-map", final_v]
        if aud_idx is not None:
            cmd += ["-map", f"{aud_idx}:a:0"]
            if audio_filter:
                cmd += ["-af", audio_filter]
            cmd += ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-shortest"]
        else:
            cmd += ["-an"]

        cmd += [
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "18",
            "-pix_fmt", "yuv420p",
            "-colorspace", "bt709",
            "-color_primaries", "bt709",
            "-color_trc", "bt709",
            "-color_range", "tv",
            "-movflags", "+faststart",
            str(tmp_out),
        ]
        _run_ffmpeg(cmd, context="xfade/overlay assembly", timeout=300.0)

    os.replace(tmp_out, out)

    expected_total_sec = sum(float(s["duration_sec"]) for s in cached_segments)
    if has_xfade:
        expected_total_sec -= sum(
            float(s["transition_sec"]) if s["transition"] != "hard" else 0.04
            for s in cached_segments[1:]
        )

    qa_report: dict[str, Any] | None = None
    if run_qa:
        if audio_path is not None:
            qa_report = run_media_qa(
                out,
                resolved={
                    "width": int(width),
                    "height": int(height),
                    "total_seconds": round(max(0.1, expected_total_sec), 3),
                },
                expect_loudnorm=normalize_lufs is not None,
                target_lufs=float(normalize_lufs if normalize_lufs is not None else -16.0),
            )
            qa_report["mix_defects"] = measure_audio_mix_defects(out)
        else:
            probe = _probe_streams(out)
            v_stream = next(
                (s for s in (probe.get("streams") or []) if s.get("codec_type") == "video"),
                {},
            )
            got_w = int(v_stream.get("width") or 0)
            got_h = int(v_stream.get("height") or 0)
            qa_report = {
                "ok": (got_w, got_h) == (int(width), int(height))
                and v_stream.get("pix_fmt") == "yuv420p"
                and v_stream.get("color_space") == "bt709",
                "video_only": True,
                "width": got_w,
                "height": got_h,
                "pix_fmt": v_stream.get("pix_fmt"),
                "color_space": v_stream.get("color_space"),
                "duration_sec": float((probe.get("format") or {}).get("duration") or 0.0),
            }

    return {
        "ok": True,
        "out_path": str(out),
        "shot_count": len(cached_segments),
        "cache_hits": cache_hits,
        "cache_misses": cache_misses,
        "mode": "concat_copy" if (not has_xfade and not has_overlay) else "filtergraph_composite",
        "elapsed_sec": round(time.monotonic() - t0, 3),
        "shots": cached_segments,
        "qa": qa_report,
    }


def _main() -> int:
    parser = argparse.ArgumentParser(description="Hybrid FFmpeg Cinema Fast-Path Assembler (SHA-256 cached)")
    parser.add_argument("--manifest", required=True, help="JSON file with {shots, lut, overlay_plate, audio_path, ...}")
    parser.add_argument("--out", required=True, help="Output MP4 path")
    parser.add_argument("--cache-dir", default=str(DEFAULT_SHOT_CACHE_DIR), help="Per-shot SHA-256 cache directory")
    parser.add_argument("--no-qa", action="store_true", help="Skip media_qa verification")
    args = parser.parse_args()

    spec = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    report = assemble_cinema_film(
        spec["shots"],
        out_path=Path(args.out),
        width=int(spec.get("width", 1920)),
        height=int(spec.get("height", 1080)),
        fps=int(spec.get("fps", 30)),
        lut=spec.get("lut", "dup_obsidian_cyan"),
        match_shots=bool(spec.get("match_shots", True)),
        grain_strength=float(spec.get("grain_strength", 1.5)),
        overlay_plate=Path(spec["overlay_plate"]) if spec.get("overlay_plate") else None,
        audio_path=Path(spec["audio_path"]) if spec.get("audio_path") else None,
        normalize_lufs=spec.get("normalize_lufs", -16.0),
        cache_dir=Path(args.cache_dir),
        run_qa=not args.no_qa,
    )
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(_main())
