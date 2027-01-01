"""Fail-closed Media QA Gate for DUP Presenter rendered MP4s.

Checks every rendered video before declaring success:
1. Video stream exists, resolution and fps match deck_resolved.json, duration within tolerance.
2. Audio stream exists, valid sample rate and non-zero bitrate.
3. Integrated loudness (LUFS) and True Peak (dBTP) within broadcast bounds (no clipping).
4. No unexpected long dead-air silence (> 4.5s) in the middle of the video.
5. No black frames inside the film (blackdetect; a fade-in at t=0 is allowed). Hard gate.
6. The film must contain a picture: sampled interior frames cannot all be one flat colour. Hard gate.
7. Pixel format yuv420p, video bitrate <= 16 Mbps, frame rate 30 fps. Hard gates.
8. Frozen picture > 6s (freezedetect) is a soft warning, since static end cards can hold.

Usage:
    python scripts/media_qa.py out/radar-pro.mp4 --resolved src/generated/deck_resolved.json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from audio_fx import AudioFXError, find_ffmpeg, find_ffprobe
from audio_profiles import loudness_within_target

ROOT = Path(__file__).resolve().parent.parent


class MediaQAError(RuntimeError):
    """Raised when a rendered MP4 fails a hard QA gate check."""


def _probe_streams(mp4_path: Path) -> dict:
    ffprobe = find_ffprobe()
    res = subprocess.run(
        [
            str(ffprobe),
            "-v", "error",
            "-show_format",
            "-show_streams",
            "-print_format", "json",
            str(mp4_path),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        raise MediaQAError(f"ffprobe failed (exit={res.returncode}): {res.stderr[:400]}")
    return json.loads(res.stdout)


def _parse_silence_spans(stderr: str, duration_sec: float) -> list[dict]:
    """Parse silencedetect spans.

    Ignore short 1.5s head/tail fade margins for *interior* dead air, but keep
    near-full-file silence (start near 0 and end near EOF) so music-only / muted
    tracks cannot paint clean (H02).
    """
    silences: list[dict] = []
    cur_start: float | None = None
    dur = max(0.0, float(duration_sec))
    for line in stderr.splitlines():
        ms = re.search(r"silence_start:\s*([0-9.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
        me = re.search(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", line)
        if me and cur_start is not None:
            end_t = float(me.group(1))
            dur_t = float(me.group(2))
            interior = cur_start > 1.5 and end_t < max(0.0, dur - 1.5)
            # Whole-track (or nearly) silence — never drop.
            full_cover = (
                cur_start <= 1.5
                and end_t >= max(0.0, dur - 1.5)
                and dur_t >= max(2.0, dur * 0.5)
            )
            if interior or full_cover:
                silences.append(
                    {"start": round(cur_start, 2), "end": round(end_t, 2), "dur": round(dur_t, 2)}
                )
            cur_start = None
    return silences


def _measure_audio_qa(mp4_path: Path, duration_sec: float) -> dict:
    ffmpeg = find_ffmpeg()
    af = "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json,silencedetect=noise=-45dB:d=2.0"
    res = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-nostats", "-i", str(mp4_path), "-vn", "-af", af, "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        raise MediaQAError(f"ffmpeg audio QA failed (exit={res.returncode}): {res.stderr[-400:]}")

    stderr = res.stderr
    m = re.search(r"\{\s*\"input_i\"[\s\S]*?\}", stderr)
    loud = json.loads(m.group(0)) if m else {}
    silences = _parse_silence_spans(stderr, duration_sec)

    # Speech-band silence: music beds must not mask missing narration (H01).
    # Never paint max_speech_band_silence_sec=0.0 when the detector failed.
    speech_filter_primary = "highpass=f=250,lowpass=f=3500,silencedetect=noise=-40dB:d=2.0"
    speech_filter_fallback = "silencedetect=noise=-40dB:d=2.0"
    speech_silences: list[dict] = []
    speech_detector = "failed"
    speech_err = ""
    for label, af_speech in (
        ("ok", speech_filter_primary),
        ("fallback_fullband", speech_filter_fallback),
    ):
        sp = subprocess.run(
            [
                str(ffmpeg),
                "-hide_banner",
                "-nostats",
                "-i",
                str(mp4_path),
                "-vn",
                "-af",
                af_speech,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if sp.returncode == 0:
            speech_silences = _parse_silence_spans(sp.stderr, duration_sec)
            speech_detector = label
            speech_err = ""
            break
        speech_err = (sp.stderr or "")[-400:]

    def _flt(val: object) -> float | None:
        try:
            f = float(str(val))
            return None if f != f else round(f, 2)
        except Exception:
            return None

    max_speech: float | None
    if speech_detector == "failed":
        max_speech = None
    else:
        max_speech = max((s["dur"] for s in speech_silences), default=0.0)

    return {
        "integrated_lufs": _flt(loud.get("input_i")),
        "true_peak_dbtp": _flt(loud.get("input_tp")),
        "lra": _flt(loud.get("input_lra")),
        "interior_silences": silences,
        "max_interior_silence_sec": max((s["dur"] for s in silences), default=0.0),
        "speech_band_silences": speech_silences,
        "max_speech_band_silence_sec": max_speech,
        "speech_band_detector": speech_detector,
        "speech_band_error": speech_err,
    }


def _resolved_has_voice(resolved: dict | None) -> bool:
    if not isinstance(resolved, dict):
        return False
    for slide in resolved.get("slides") or []:
        if not isinstance(slide, dict):
            continue
        if str(slide.get("voice_text") or "").strip():
            return True
        if str(slide.get("voice_ssml") or "").strip():
            return True
        turns = ((slide.get("cinema_stage") or {}) if isinstance(slide.get("cinema_stage"), dict) else {}).get("turns")
        if isinstance(turns, list) and any(
            isinstance(t, dict) and str(t.get("text") or "").strip() for t in turns
        ):
            return True
    return False


def _resolved_has_motion_slides(resolved: dict | None) -> bool:
    if not isinstance(resolved, dict):
        return False
    for slide in resolved.get("slides") or []:
        if isinstance(slide, dict) and str(slide.get("type") or "") in _MOTION_SLIDE_TYPES:
            return True
    return False


BLACK_MAX_SEC = 0.6          # any black span longer than this (except the opening frame) fails the gate
BLACK_OPENING_TOL_SEC = 0.1  # a black span that starts at t=0 and ends this early is a legitimate fade-in
FREEZE_WARN_SEC = 6.0        # a frozen picture longer than this is a soft warning (static end cards may hold)
FREEZE_HARD_MOTION_SEC = 3.0  # freeze inside motion slide types is a hard defect (dead WebGL/GLB)
LUFS_TOLERANCE_DRAFT = 2.5
LUFS_TOLERANCE_FINAL = 1.0
# Slide types that must keep moving — a long freeze here is not an "end card".
_MOTION_SLIDE_TYPES = frozenset(
    {
        "model_3d",
        "brain_graph_3d",
        "silicon_inside_3d",
        "universe_inside_3d",
        "cinema_clip",
        "heart_3d",
        "mesh_network",
        "protocol_cosmos",
        "ledger_layers",
        "tx_journey",
        "cinema_stage",
    }
)
VIDEO_MAX_BITRATE_BPS = 16_000_000  # broadcast 1080p standard ceiling; the 34 Mbps renders that stuttered are rejected
VIDEO_MAX_BITRATE_HQ_BPS = 24_000_000  # high-quality (--hq / render.quality="high") 1080p master ceiling
VIDEO_MAX_BITRATE_UHD_BPS = 50_000_000  # uhd / 4K master ceiling
_QUALITY_BITRATE_CEILINGS: dict[str, int] = {
    "standard": VIDEO_MAX_BITRATE_BPS,
    "high": VIDEO_MAX_BITRATE_HQ_BPS,
    "uhd": VIDEO_MAX_BITRATE_UHD_BPS,
}


def video_bitrate_ceiling_bps(quality: str = "standard") -> int:
    """Return the fail-closed video bitrate ceiling in bps for ``quality`` (``standard`` | ``high`` | ``uhd``)."""
    q = str(quality).strip().lower()
    if q not in _QUALITY_BITRATE_CEILINGS:
        raise MediaQAError(
            f"unknown render quality for Media QA: {quality!r} (expected 'standard', 'high', or 'uhd')"
        )
    return _QUALITY_BITRATE_CEILINGS[q]


_VIDEO_QA_FILTERS = ("blackdetect", "freezedetect")


def _find_video_qa_ffmpeg() -> Path:
    """Return an ffmpeg that provides blackdetect and freezedetect. Fail closed if none does.

    The Remotion compositor ffmpeg is a stripped build without these filters, so it cannot be used
    for video QA. We look for a full build (imageio-ffmpeg ships one) and verify the filters exist.
    """
    candidates: list[Path] = []
    try:
        import imageio_ffmpeg  # type: ignore[import-not-found]

        candidates.append(Path(imageio_ffmpeg.get_ffmpeg_exe()))
    except (ImportError, RuntimeError, OSError):
        pass  # optional dependency; absence is handled by the candidate check below
    try:
        candidates.append(find_ffmpeg())
    except AudioFXError:
        pass

    for cand in candidates:
        if not cand.is_file():
            continue
        res = subprocess.run([str(cand), "-hide_banner", "-filters"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        listing = res.stdout + res.stderr
        if all(re.search(rf"\b{name}\b", listing) for name in _VIDEO_QA_FILTERS):
            return cand
    raise MediaQAError(
        "no ffmpeg with blackdetect+freezedetect found (install imageio-ffmpeg); video QA cannot run, failing closed"
    )


def _measure_video_qa(mp4_path: Path, duration_sec: float) -> dict:
    """Detect black and frozen video spans with ffmpeg (blackdetect / freezedetect)."""
    ffmpeg = _find_video_qa_ffmpeg()
    vf = "blackdetect=d=0.3:pic_th=0.98,freezedetect=n=0.001:d=2.0"
    res = subprocess.run(
        [str(ffmpeg), "-hide_banner", "-nostats", "-i", str(mp4_path), "-an", "-vf", vf, "-c:v", "rawvideo", "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if res.returncode != 0:
        raise MediaQAError(f"ffmpeg video QA failed (exit={res.returncode}): {res.stderr[-400:]}")

    blacks: list[dict] = []
    for m in re.finditer(r"black_start:([0-9.]+)\s+black_end:([0-9.]+)\s+black_duration:([0-9.]+)", res.stderr):
        blacks.append({"start": round(float(m.group(1)), 2), "end": round(float(m.group(2)), 2), "dur": round(float(m.group(3)), 2)})

    freezes: list[dict] = []
    cur_start: float | None = None
    for line in res.stderr.splitlines():
        ms = re.search(r"freeze_start:\s*([0-9.]+)", line)
        if ms:
            cur_start = float(ms.group(1))
        md = re.search(r"freeze_duration:\s*([0-9.]+)", line)
        if md and cur_start is not None:
            freezes.append({"start": round(cur_start, 2), "dur": round(float(md.group(1)), 2)})
            cur_start = None

    # Black at the very start is an acceptable fade-in; any other black span longer than BLACK_MAX_SEC is a defect.
    def _is_opening_fade(b: dict) -> bool:
        return b["start"] <= 0.0 and b["end"] <= BLACK_OPENING_TOL_SEC

    bad_black = [b for b in blacks if not _is_opening_fade(b) and b["dur"] > BLACK_MAX_SEC]
    max_freeze = max((f["dur"] for f in freezes), default=0.0)
    picture = _measure_picture_presence(ffmpeg, mp4_path, duration_sec)
    return {
        "black_spans": blacks,
        "black_defects": bad_black,
        "freeze_spans": freezes,
        "max_freeze_sec": round(max_freeze, 2),
        "duration_sec": round(duration_sec, 2),
        "picture": picture,
    }


FLAT_FRAME_SPAN = 3  # per-channel max-min at or below this is a flat colour after encode
PICTURE_SAMPLE_FRACTIONS = (0.18, 0.50, 0.82)


def _frame_channel_span(ffmpeg: Path, mp4_path: Path, t_sec: float) -> int:
    """Return the largest per-channel span of one decoded frame. Fail closed if the frame cannot be read."""
    width, height = 64, 36
    res = subprocess.run(
        [
            str(ffmpeg), "-hide_banner", "-loglevel", "error",
            "-ss", f"{max(0.0, t_sec):.3f}", "-i", str(mp4_path),
            "-frames:v", "1", "-vf", f"scale={width}:{height}",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        capture_output=True,
        check=False,
    )
    expected = width * height * 3
    if res.returncode != 0 or len(res.stdout) < expected:
        detail = (res.stderr or b"").decode("utf-8", "replace").strip()[-240:]
        raise MediaQAError(f"не удалось снять кадр для проверки картинки на {t_sec:.2f} с: {detail or 'пустой кадр'}")
    raw = res.stdout[:expected]
    span = 0
    for channel in range(3):
        values = raw[channel::3]
        span = max(span, max(values) - min(values))
    return span


def _measure_picture_presence(ffmpeg: Path, mp4_path: Path, duration_sec: float) -> dict:
    """Sample interior frames and report whether any of them contains a non-flat picture."""
    if duration_sec <= 0:
        raise MediaQAError("длительность ролика неизвестна, проверку картинки выполнить нельзя")
    samples: list[dict] = []
    for fraction in PICTURE_SAMPLE_FRACTIONS:
        t_sec = min(max(0.4, duration_sec * fraction), max(0.0, duration_sec - 0.05))
        span = _frame_channel_span(ffmpeg, mp4_path, t_sec)
        samples.append({"t_sec": round(t_sec, 2), "span": span, "flat": span <= FLAT_FRAME_SPAN})
    flat_count = sum(1 for sample in samples if sample["flat"])
    return {
        "samples": samples,
        "flat_frames": flat_count,
        "picture_present": flat_count < len(samples),
    }


def file_sha256(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    """Streamed SHA-256 of a file. Broadcast MP4s are often over 1 GB, so the file is never read whole."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(chunk_size), b""):
            digest.update(chunk)
    return digest.hexdigest()


def qa_report_path(mp4_path: Path) -> Path:
    """Where build_deck writes the QA report for an MP4: ``<stem>_qa.json`` next to it."""
    return mp4_path.with_name(f"{mp4_path.stem}_qa.json")


def qa_binding_error(mp4_path: Path) -> str | None:
    """Return why the QA report does not vouch for this exact MP4, or None when it does.

    The report vouches for a file only when it records the file's byte size and SHA-256, both match the
    file on disk, it has no hard failures, and it includes a passing picture_present check. A missing or
    unreadable report, a report written before hashes or the picture gate, and a report for an earlier
    version of the file are all refused.
    """
    if not mp4_path.is_file():
        return f"MP4 not found: {mp4_path}"
    qa_path = qa_report_path(mp4_path)
    if not qa_path.is_file():
        return f"no media QA report {qa_path.name}; run media QA on this file first"
    try:
        qa = json.loads(qa_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return f"media QA report {qa_path.name} is unreadable: {exc}"
    if not isinstance(qa, dict):
        return f"media QA report {qa_path.name} is not a JSON object"
    recorded_sha = str(qa.get("sha256") or "")
    if not recorded_sha:
        return f"media QA report {qa_path.name} has no sha256 (written before file binding); re-run media QA"
    size = mp4_path.stat().st_size
    if qa.get("bytes") != size:
        return f"media QA report {qa_path.name} describes {qa.get('bytes')} bytes, file has {size}; re-run media QA"
    if recorded_sha != file_sha256(mp4_path):
        return f"media QA report {qa_path.name} is for a different file (sha256 mismatch); re-run media QA"
    if not qa.get("ok") or int(qa.get("hard_fails") or 0) != 0:
        return f"media QA failed for {mp4_path.name} (hard_fails={qa.get('hard_fails')})"
    checks = qa.get("checks")
    picture = None
    if isinstance(checks, list):
        for item in checks:
            if isinstance(item, dict) and item.get("name") == "picture_present":
                picture = item
                break
    if picture is None:
        return (
            f"media QA report {qa_path.name} has no picture_present check; "
            "re-run media QA"
        )
    if not picture.get("ok"):
        return f"media QA report {qa_path.name} has no picture (picture_present failed); re-run media QA"
    return None


def run_media_qa(
    mp4_path: Path,
    resolved: dict | None = None,
    expect_loudnorm: bool = True,
    max_silence_sec: float = 4.5,
    expected_scale: float = 1.0,
    draft: bool = False,
    target_lufs: float = -16.0,
    quality: str | None = None,
    expected_fps: float = 30.0,
) -> dict:
    """Run fail-closed Media QA checks on a rendered MP4. Returns structured QA report.

    ``target_lufs`` is the loudness profile target (default -16.0 = broadcast).
    Draft tolerance is +/- 2.5 LU; final (``draft=False``) uses +/- 1.0 LU.
    ``quality`` selects the dynamic video bitrate ceiling
    (``standard`` = 16 Mbps, ``high`` = 24 Mbps, ``uhd`` = 50 Mbps).
    When omitted, falls back to ``resolved["render"]["quality"]`` if present, else ``"standard"``.
    If the frame is larger than 1920 on either side and quality was omitted, quality is inferred as ``uhd``.
    """
    quality_explicit = quality is not None or (
        isinstance(resolved, dict)
        and isinstance(resolved.get("render"), dict)
        and resolved["render"].get("quality") is not None
    )
    if quality is None:
        raw_render = (resolved or {}).get("render") if isinstance(resolved, dict) else None
        quality = (raw_render.get("quality") if isinstance(raw_render, dict) else None) or "standard"
    eff_quality = str(quality).strip().lower()
    if not mp4_path.is_file():
        raise MediaQAError(f"MP4 file not found: {mp4_path}")
    if expected_scale <= 0.0 or expected_scale > 2.0:
        raise MediaQAError(f"expected_scale must be in (0, 2.0], got {expected_scale}")
    size_bytes = mp4_path.stat().st_size
    if size_bytes < 10_000:
        raise MediaQAError(f"MP4 file is suspiciously small ({size_bytes} bytes)")

    probe = _probe_streams(mp4_path)
    streams = probe.get("streams") or []
    fmt = probe.get("format") or {}
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    checks: list[dict] = []

    def add(name: str, ok: bool, detail: str, severity: str = "hard") -> None:
        checks.append({"name": name, "ok": ok, "severity": severity, "detail": detail})

    add("video_stream", v_stream is not None, f"codec={v_stream.get('codec_name') if v_stream else 'MISSING'}")
    add("audio_stream", a_stream is not None, f"codec={a_stream.get('codec_name') if a_stream else 'MISSING'}")

    duration_sec = float(fmt.get("duration") or 0.0)
    width = int(v_stream.get("width") or 0) if v_stream else 0
    height = int(v_stream.get("height") or 0) if v_stream else 0
    sample_rate = int(a_stream.get("sample_rate") or 0) if a_stream else 0
    # Infer UHD ceiling when the operator did not pass quality but the frame is clearly 4K.
    if (not quality_explicit) and max(width, height) > 1920:
        eff_quality = "uhd"
    max_bitrate_bps = video_bitrate_ceiling_bps(eff_quality)

    add("duration_positive", duration_sec >= 1.5, f"{duration_sec:.2f}s")
    add("audio_sample_rate", sample_rate >= 44100, f"{sample_rate} Hz")

    if resolved:
        exp_w = int(round(int(resolved.get("width") or 1920) * expected_scale))
        exp_h = int(round(int(resolved.get("height") or 1080) * expected_scale))
        exp_dur = float(resolved.get("total_seconds") or 0.0)
        add("resolution_match", (width, height) == (exp_w, exp_h), f"got {width}x{height}, expected {exp_w}x{exp_h}")
        if exp_dur > 0:
            diff = abs(duration_sec - exp_dur)
            add("duration_match", diff <= 1.2, f"got {duration_sec:.2f}s, expected {exp_dur:.2f}s (diff={diff:.2f}s)")
    # Honesty: a 4K master must be claimed as quality=uhd (High@5.1 path), not silent 1080p profile.
    if max(width, height) > 1920 and eff_quality != "uhd":
        add(
            "uhd_quality_claim",
            False,
            f"frame {width}x{height} requires quality=uhd (got {eff_quality!r})",
        )
    # Soft check: UHD should be tagged High@5.1 (ffprobe level may be missing on some builds).
    if max(width, height) > 1920 and v_stream is not None:
        level_raw = str(v_stream.get("level") or "")
        # ffprobe reports H.264 level as int*10 (51) or string "5.1".
        level_ok = level_raw in {"51", "5.1", "152"} or "5.1" in level_raw
        add(
            "uhd_h264_level",
            level_ok or not level_raw,
            f"level={level_raw or 'unknown'} (expect High@5.1 for UHD)",
            severity="soft" if not level_raw else "hard",
        )

    audio_qa = _measure_audio_qa(mp4_path, duration_sec) if a_stream else {}
    lufs = audio_qa.get("integrated_lufs")
    tp = audio_qa.get("true_peak_dbtp")
    max_sil = float(audio_qa.get("max_interior_silence_sec", 0.0))
    raw_speech = audio_qa.get("max_speech_band_silence_sec")
    max_speech_sil = float(raw_speech) if raw_speech is not None else None
    speech_detector = str(audio_qa.get("speech_band_detector") or "unknown")
    lufs_tol = LUFS_TOLERANCE_DRAFT if draft else LUFS_TOLERANCE_FINAL

    if lufs is not None:
        if expect_loudnorm:
            add(
                "loudness_broadcast",
                loudness_within_target(lufs, target_lufs, tolerance=lufs_tol),
                f"{lufs} LUFS (target {target_lufs} +/- {lufs_tol}"
                f"{'; draft' if draft else '; final'})",
            )
        else:
            add("loudness_audible", -28.0 <= lufs <= -8.0, f"{lufs} LUFS")
    else:
        add("loudness_measured", False, "could not measure integrated LUFS")

    if tp is not None:
        # Final masters: keep True Peak at or below -1.0 dBTP (broadcast headroom).
        tp_limit = -0.2 if draft else -1.0
        add("no_clipping", tp <= tp_limit, f"True Peak {tp} dBTP (limit <= {tp_limit})")
    else:
        add("no_clipping", False, "could not measure True Peak")

    add(
        "no_long_dead_air",
        max_sil <= max_silence_sec,
        f"max interior silence {max_sil:.2f}s (limit <= {max_silence_sec}s)",
    )
    if _resolved_has_voice(resolved):
        if speech_detector == "failed" or max_speech_sil is None:
            add(
                "no_long_speech_band_dead_air",
                False,
                "speech-band silence detector failed — refuse to paint clean dead-air "
                f"(detector={speech_detector})",
            )
        else:
            add(
                "no_long_speech_band_dead_air",
                max_speech_sil <= max_silence_sec,
                f"max speech-band silence {max_speech_sil:.2f}s (limit <= {max_silence_sec}s; "
                f"detector={speech_detector}; music beds must not mask missing narration)",
            )

    # Video-level gates: black frames, frozen picture, pixel format, bitrate, frame rate.
    video_qa = _measure_video_qa(mp4_path, duration_sec) if v_stream else {}
    bad_black = video_qa.get("black_defects", [])
    add(
        "no_black_frames",
        not bad_black,
        "no black span > %.1fs inside the film" % BLACK_MAX_SEC
        + ("" if not bad_black else f"; found {bad_black}"),
    )

    if v_stream:
        picture = video_qa.get("picture") or {}
        add(
            "picture_present",
            bool(picture.get("picture_present")),
            "interior frames contain a picture"
            if picture.get("picture_present")
            else f"все проверенные кадры однотонные, картинки слайда нет: {picture.get('samples')}",
        )

    max_freeze = float(video_qa.get("max_freeze_sec", 0.0))
    add(
        "no_long_freeze",
        max_freeze <= FREEZE_WARN_SEC,
        f"max frozen picture {max_freeze:.2f}s (warn > {FREEZE_WARN_SEC}s; static end cards may hold)",
        severity="soft",
    )
    if _resolved_has_motion_slides(resolved):
        add(
            "no_motion_slide_freeze",
            max_freeze <= FREEZE_HARD_MOTION_SEC,
            f"max freeze {max_freeze:.2f}s with motion slide types present "
            f"(hard > {FREEZE_HARD_MOTION_SEC}s — dead WebGL/GLB is not an end card)",
        )

    if v_stream:
        pix_fmt = str(v_stream.get("pix_fmt") or "")
        add("pixel_format_yuv420p", pix_fmt == "yuv420p", f"pix_fmt={pix_fmt or 'MISSING'} (broadcast-safe requires yuv420p)")
        colour = {k: str(v_stream.get(k) or "unknown") for k in ("color_space", "color_primaries", "color_transfer")}
        add(
            "color_tags_bt709",
            all(v == "bt709" for v in colour.values()),
            "colour tags " + ", ".join(f"{k.split('_', 1)[1]}={v}" for k, v in colour.items())
            + " (untagged HD may be shown with the wrong matrix)",
            severity="soft",
        )

        try:
            bitrate = int(v_stream.get("bit_rate") or fmt.get("bit_rate") or 0)
        except (TypeError, ValueError):
            bitrate = 0
        add(
            "video_bitrate_ceiling",
            0 < bitrate <= max_bitrate_bps,
            f"video bitrate {bitrate / 1e6:.2f} Mbps (ceiling {max_bitrate_bps / 1e6:.0f} Mbps, quality={eff_quality})",
        )

        fr = str(v_stream.get("r_frame_rate") or "0/1")
        try:
            num, den = fr.split("/")
            fps_val = float(num) / float(den) if float(den) else 0.0
        except (ValueError, ZeroDivisionError):
            fps_val = 0.0
        add("frame_rate_30" if expected_fps == 30.0 else "frame_rate_match", abs(fps_val - expected_fps) < 0.01,
            f"r_frame_rate={fr} (expected {expected_fps:g} fps)")

    hard_fails = [c for c in checks if not c["ok"] and c["severity"] == "hard"]
    soft_fails = [c for c in checks if not c["ok"] and c["severity"] == "soft"]
    # Stable reason codes for QA-report v1 (machine consumers / honesty packs).
    reason_codes = [f"QA_{str(c['name']).upper()}" for c in hard_fails]
    warning_codes = [f"QA_{str(c['name']).upper()}" for c in soft_fails]
    report = {
        "schema": "dup-presenter.qa.v1",
        "ok": len(hard_fails) == 0,
        "draft": bool(draft),
        "render_quality": eff_quality,
        "video_max_bitrate_bps": max_bitrate_bps,
        "expected_scale": expected_scale,
        "lufs_tolerance": lufs_tol,
        "mp4": mp4_path.name,
        "bytes": size_bytes,
        "sha256": file_sha256(mp4_path),
        "width": width,
        "height": height,
        "duration_sec": round(duration_sec, 3),
        "audio_sample_rate": sample_rate,
        "audio": audio_qa,
        "video": video_qa,
        "checks": checks,
        "hard_fails": len(hard_fails),
        "reason_codes": reason_codes,
        "warning_codes": warning_codes,
        "waiver_policy": "hard_fails cannot be waived to green; soft warnings need explicit operator ack",
        "ready": False,
        "note": (
            "hard_fails=0 is Media QA integrity only — , not authentic."
        ),
    }
    if isinstance(resolved, dict):
        if resolved.get("slug"):
            report["slug"] = resolved.get("slug")
        if resolved.get("source_deck_sha256"):
            report["source_deck_sha256"] = resolved.get("source_deck_sha256")
        if resolved.get("theme"):
            report["theme"] = resolved.get("theme")
    return report


def validate_multi_angle_stills(
    stills_dir: Path | str,
    required_angles: tuple[str, ...] = ("wide", "eye_level", "closeup"),
    min_bytes: int = 8192,
) -> dict:
    """Fail-closed Multi-Angle Visual Self-Check gate (blender-mcp pattern).

    Verifies that pre-render verification PNG stills from multiple angles exist on disk,
    carry valid PNG magic bytes, and exceed ``min_bytes`` before committing to a long master render.
    """
    base = Path(stills_dir)
    if not base.is_dir():
        raise MediaQAError(f"Multi-angle stills directory missing: {base}")
    found: dict[str, dict] = {}
    missing: list[str] = []
    for angle in required_angles:
        matches = sorted(base.glob(f"*{angle}*.png"))
        if not matches:
            missing.append(angle)
            continue
        p = matches[0]
        raw = p.read_bytes()
        if len(raw) < min_bytes or not raw.startswith(b"\x89PNG\r\n\x1a\n"):
            raise MediaQAError(f"Invalid or corrupt verification still for angle '{angle}': {p} ({len(raw)} bytes)")
        found[angle] = {"path": str(p), "bytes": len(raw)}
    if missing:
        raise MediaQAError(
            f"Multi-angle visual self-check incomplete in {base}: missing required angles {missing} "
            f"(required: {list(required_angles)})"
        )
    return {"ok": True, "stills_dir": str(base), "angles": found}


def measure_audio_mix_defects(
    media_path: Path | str,
    *,
    sr: int = 48000,
    click_sigma: float = 12.0,
    hiss_hf_ratio_threshold: float = 0.65,
    max_voice_jump_db: float = 9.0,
) -> dict:
    """Measure cinema mix defects (edit clicks, hiss windows, voice level jumps — OpenDubStage QC).

    Decodes audio via full ffmpeg (``imageio-ffmpeg`` preferred) to 48 kHz mono float32 and returns:
      - ``click_count``: abrupt impulse discontinuities (``|d2x|`` spike far above local RMS)
      - ``hiss_window_count``: 0.5s quiet windows dominated by >6 kHz broadband hiss
      - ``max_voice_jump_db``: largest 1.0s active-window RMS jump (flags mismatched narrator takes)
      - ``ok``: True when ``click_count == 0``, ``hiss_window_count == 0``, and ``max_voice_jump_db <= limit``.
    """
    import numpy as np

    path = Path(media_path)
    if not path.is_file():
        raise MediaQAError(f"Audio/media file not found for mix defect QC: {path}")
    ffmpeg = _find_video_qa_ffmpeg()
    cmd = [
        str(ffmpeg), "-hide_banner", "-loglevel", "error",
        "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "f32le", "pipe:1",
    ]
    res = subprocess.run(cmd, capture_output=True, timeout=60)
    if res.returncode != 0:
        err = res.stderr.decode("utf-8", errors="replace")[-300:]
        raise MediaQAError(f"ffmpeg decode failed in measure_audio_mix_defects: {err}")
    y = np.frombuffer(res.stdout, dtype=np.float32).astype(np.float64)
    if y.size < sr // 4:
        raise MediaQAError(f"Audio too short for mix defect QC ({y.size} samples): {path}")

    # 1. Click / pop impulse detector via second-difference spikes spaced >= 10ms apart
    d2 = np.abs(np.diff(y, n=2))
    # Robust noise floor estimate using MAD (never blown up by the clicks themselves)
    mad = float(np.median(d2)) * 1.4826 + 1e-6
    local_rms = float(np.sqrt(np.mean(y * y))) + 1e-6
    click_thr = max(click_sigma * mad, 0.25 * local_rms, 0.18)
    raw_idx = np.flatnonzero(d2 > click_thr)
    clicks: list[float] = []
    min_gap = int(0.01 * sr)
    last_i = -min_gap * 2
    for idx in raw_idx:
        if int(idx) - last_i >= min_gap:
            clicks.append(round(float(idx) / float(sr), 4))
            last_i = int(idx)

    # 2. Hiss window detector: 0.5s windows with quiet-to-moderate RMS (-52..-18 dBFS) where >6 kHz dominates
    win_n = int(0.5 * sr)
    n_wins = max(1, y.size // win_n)
    freqs = np.fft.rfftfreq(win_n, d=1.0 / float(sr))
    hf_mask = freqs >= 6000.0
    hiss_windows: list[float] = []
    for w_idx in range(n_wins):
        seg = y[w_idx * win_n : (w_idx + 1) * win_n]
        rms = float(np.sqrt(np.mean(seg * seg)))
        if rms < 0.0025 or rms > 0.18:
            continue
        spec = np.abs(np.fft.rfft(seg * np.hanning(win_n))) ** 2
        tot = float(np.sum(spec)) + 1e-12
        hf_ratio = float(np.sum(spec[hf_mask])) / tot
        if hf_ratio >= hiss_hf_ratio_threshold:
            hiss_windows.append(round(w_idx * 0.5, 2))

    # 3. Active-window level jump detector (1.0s windows above -32 dBFS)
    sec_n = sr
    n_secs = y.size // sec_n
    active_dbs: list[float] = []
    for s_idx in range(n_secs):
        seg = y[s_idx * sec_n : (s_idx + 1) * sec_n]
        rms = float(np.sqrt(np.mean(seg * seg)))
        if rms >= 0.025:  # ~ -32 dBFS active speech/program
            active_dbs.append(20.0 * float(np.log10(rms)))
    max_jump = 0.0
    for i in range(1, len(active_dbs)):
        max_jump = max(max_jump, abs(active_dbs[i] - active_dbs[i - 1]))

    ok = (len(clicks) == 0) and (len(hiss_windows) == 0) and (max_jump <= max_voice_jump_db)
    return {
        "ok": ok,
        "click_count": len(clicks),
        "click_times": clicks[:20],
        "hiss_window_count": len(hiss_windows),
        "hiss_times": hiss_windows[:20],
        "max_voice_jump_db": round(max_jump, 2),
        "voice_jump_limit_db": max_voice_jump_db,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="DUP Presenter Media QA Gate")
    parser.add_argument("mp4", help="Path to rendered MP4 file")
    parser.add_argument("--resolved", default="", help="Optional path to deck_resolved.json for exact dimension/duration checks")
    parser.add_argument("--no-loudnorm-bounds", action="store_true", help="Relax LUFS bounds if loudnorm was skipped")
    parser.add_argument(
        "--quality",
        choices=("standard", "high", "uhd"),
        default=None,
        help="Render quality profile for dynamic bitrate ceiling (standard=16 Mbps, high=24 Mbps, uhd=50 Mbps)",
    )
    parser.add_argument("--out", default="", help="Optional path to write QA JSON report")
    args = parser.parse_args()

    mp4 = Path(args.mp4)
    if not mp4.is_absolute():
        mp4 = ROOT / mp4
    resolved = None
    if args.resolved:
        rp = Path(args.resolved)
        if not rp.is_absolute():
            rp = ROOT / rp
        if rp.is_file():
            loaded = json.loads(rp.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("resolved"), dict) and "slides" not in loaded:
                resolved = loaded["resolved"]
            elif isinstance(loaded, dict):
                resolved = loaded
            else:
                print(f"[QA FAIL] --resolved must be a JSON object: {rp}", file=sys.stderr)
                return 1

    try:
        report = run_media_qa(mp4, resolved=resolved, expect_loudnorm=not args.no_loudnorm_bounds, quality=args.quality)
    except (MediaQAError, AudioFXError) as exc:
        print(f"[QA FAIL] {exc}", file=sys.stderr)
        return 1

    if args.out:
        out_p = Path(args.out)
        if not out_p.is_absolute():
            out_p = ROOT / out_p
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
