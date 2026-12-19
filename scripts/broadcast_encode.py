"""Broadcast-safe H.264 encode pass (pipeline item 3).

Remotion's raw output is yuvj420p at a high bitrate. The 34 Mbps renders of the Russian Director's Cut
stuttered on playback; the fix was a re-encode to H.264 High@4.1, yuv420p, BT.709 tags, a capped maxrate,
a fixed GOP and 30 fps with faststart. That pass used to be a manual step. It now runs inside the
pipeline after every render, before loudness normalization and Media QA.

The video stream is re-encoded; the audio stream is copied as-is (loudness is handled afterwards).
Media QA then checks the hard limits (pixel format, bitrate ceiling, frame rate), so the pass is verified
on the output, not assumed.

Fail-closed: no libx264 encoder -> BroadcastEncodeError. No silent fallback to the unencoded file.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from audio_fx import AudioFXError, find_ffmpeg

GOP_FRAMES = 60
TIMELINE_FPS = 30
DEFAULT_CRF = 16
DEFAULT_PRESET = "slow"
DEFAULT_MAXRATE = "14M"  # 1080p master ceiling; media_qa VIDEO_MAX_BITRATE_BPS is 16 Mbps
DEFAULT_BUFSIZE = "28M"
DEFAULT_CAS_STRENGTH = 0.35  # Contrast Adaptive Sharpening: crisp edges without ringing halos
ALLOWED_PRESETS = frozenset({
    "ultrafast", "superfast", "veryfast", "faster", "fast",
    "medium", "slow", "slower", "veryslow",
})
# H.264 High@4.1 is the 1080p30 broadcast pin. 4K@30 needs High@5.1 (macroblock budget).
ALLOWED_H264_LEVELS = frozenset({"4.1", "5.1"})
DEFAULT_H264_LEVEL = "4.1"
UHD_H264_LEVEL = "5.1"


class BroadcastEncodeError(RuntimeError):
    """Raised when the broadcast encode cannot run or produces no output."""


def bt709_vui_args(encoder: str = "libx264") -> list[str]:
    """Container + bitstream BT.709 tags for a delivered master.

    With a ``-vf`` chain ffmpeg does not pass ``-color_primaries``/``-color_trc`` down to libx264 (probe showed
    ``unknown``), so the bitstream VUI is set explicitly: ``-x264-params`` for libx264, an ``h264_metadata``
    bitstream filter for h264_qsv.
    """
    tags = ["-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    if encoder == "h264_qsv":
        return tags + ["-bsf:v", "h264_metadata=video_full_range_flag=0:colour_primaries=1:"
                                 "transfer_characteristics=1:matrix_coefficients=1"]
    return tags + ["-x264-params", "colorprim=bt709:transfer=bt709:colormatrix=bt709:fullrange=off"]


def broadcast_video_args(
    *,
    crf: int,
    maxrate: str,
    bufsize: str,
    preset: str = DEFAULT_PRESET,
    sharpen_cas: float | None = None,
    target_width: int | None = None,
    target_height: int | None = None,
    deband: str | None = None,
    h264_level: str = DEFAULT_H264_LEVEL,
    encoder: str = "libx264",
) -> list[str]:
    """ffmpeg video arguments for the broadcast profile (single source of truth).

    Filter order is fixed: scale (Lanczos) -> deband -> cas. ``deband`` is a raw ffmpeg filter string
    (high quality uses ``deband=1thr=0.02:range=16``); it is applied only when given.
    ``h264_level`` must be ``4.1`` (1080p) or ``5.1`` (4K / UHD).
    ``encoder="h264_qsv"`` (Intel Quick Sync) keeps the same profile, level, GOP, maxrate/bufsize ceiling and
    BT.709 tags. It runs QVBR: ``-global_quality`` = ``crf`` (measured on a 24 s cinema_stage master: QVBR 16
    vs x264 CRF 16 gave PSNR 49.5 vs 49.4 dB at a similar size) under the same maxrate ceiling.
    h264_qsv does not write the colour VUI from ``-color_*``, so an ``h264_metadata`` bitstream filter sets it.
    """
    if encoder not in ("libx264", "h264_qsv"):
        raise BroadcastEncodeError(f"unsupported encoder {encoder!r}; allowed: libx264, h264_qsv")
    if preset not in ALLOWED_PRESETS:
        raise BroadcastEncodeError(f"unsupported x264 preset {preset!r}; allowed: {sorted(ALLOWED_PRESETS)}")
    level = str(h264_level or DEFAULT_H264_LEVEL).strip()
    if level not in ALLOWED_H264_LEVELS:
        raise BroadcastEncodeError(
            f"unsupported h264_level {h264_level!r}; allowed: {sorted(ALLOWED_H264_LEVELS)}"
        )
    vf_parts: list[str] = []
    if target_width is not None or target_height is not None:
        if not (isinstance(target_width, int) and isinstance(target_height, int) and target_width > 0 and target_height > 0):
            raise BroadcastEncodeError(f"target_width and target_height must both be positive ints, got {target_width}x{target_height}")
        vf_parts.append(f"scale={target_width}:{target_height}:flags=lanczos")
        # Fail-closed: refuse claiming 4K frame size under level 4.1.
        if max(target_width, target_height) > 1920 and level == "4.1":
            raise BroadcastEncodeError(
                f"h264_level 4.1 cannot carry {target_width}x{target_height}; use level 5.1 for UHD"
            )
    if deband is not None:
        if not isinstance(deband, str) or not deband.startswith("deband="):
            raise BroadcastEncodeError(f"deband must be an ffmpeg 'deband=...' filter string, got {deband!r}")
        vf_parts.append(deband)
    if sharpen_cas is not None:
        if not (0.0 <= float(sharpen_cas) <= 1.0):
            raise BroadcastEncodeError(f"sharpen_cas must be in [0.0, 1.0], got {sharpen_cas!r}")
        if float(sharpen_cas) > 0.0:
            vf_parts.append(f"cas={float(sharpen_cas):g}")
    if encoder == "h264_qsv":
        from hw_accel import qsv_level, qsv_preset, qsv_target_bitrate  # noqa: E402

        vf_parts.append("format=nv12")
        return [
            "-c:v", "h264_qsv", "-preset", qsv_preset(preset),
            "-profile:v", "high", "-level:v", qsv_level(level),
            "-global_quality", str(crf),
            "-b:v", qsv_target_bitrate(maxrate), "-maxrate", maxrate, "-bufsize", bufsize,
            "-g", str(GOP_FRAMES), "-r", str(TIMELINE_FPS),
            *bt709_vui_args("h264_qsv"),
            "-vf", ",".join(vf_parts),
        ]
    args = [
        "-c:v", "libx264", "-preset", preset,
        "-profile:v", "high", "-level:v", level,
        "-pix_fmt", "yuv420p",
        *bt709_vui_args("libx264"),
        "-crf", str(crf), "-maxrate", maxrate, "-bufsize", bufsize,
        "-g", str(GOP_FRAMES), "-r", str(TIMELINE_FPS),
    ]
    if vf_parts:
        args.extend(["-vf", ",".join(vf_parts)])
    return args


def _find_encoder_ffmpeg() -> Path:
    """Return an ffmpeg that has libx264. Prefers the imageio-ffmpeg full build, then the Remotion one."""
    candidates: list[Path] = []
    try:
        import imageio_ffmpeg  # type: ignore[import-not-found]

        candidates.append(Path(imageio_ffmpeg.get_ffmpeg_exe()))
    except (ImportError, RuntimeError, OSError):
        pass  # optional dependency; the candidate check below decides
    try:
        candidates.append(find_ffmpeg())
    except AudioFXError:
        pass
    for cand in candidates:
        if not cand.is_file():
            continue
        res = subprocess.run([str(cand), "-hide_banner", "-encoders"], capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        if "libx264" in (res.stdout + res.stderr):
            return cand
    raise BroadcastEncodeError("no ffmpeg with libx264 found; broadcast encode cannot run (fail-closed)")


def broadcast_encode(
    mp4_path: Path,
    *,
    crf: int = DEFAULT_CRF,
    maxrate: str = DEFAULT_MAXRATE,
    bufsize: str = DEFAULT_BUFSIZE,
    preset: str = DEFAULT_PRESET,
    sharpen_cas: float | None = DEFAULT_CAS_STRENGTH,
    target_width: int | None = None,
    target_height: int | None = None,
    deband: str | None = None,
    dst_path: Path | None = None,
    h264_level: str = DEFAULT_H264_LEVEL,
    hw_accel: str = "cpu",
) -> dict:
    """Re-encode the video stream of `mp4_path` to the broadcast profile. Audio is copied.

    Without `dst_path` the file is replaced in place. With `dst_path` the source is left untouched and the
    result is written to `dst_path` (used by high quality so the lossless intermediate is kept until the
    final file is verified). Requested cas/deband filters must exist in the encoder ffmpeg (fail-closed).
    ``hw_accel`` is ``cpu`` (libx264), ``qsv`` (Intel Quick Sync, fail-closed) or ``auto`` (Quick Sync when
    it passes the probe; a failed Quick Sync encode is retried once with libx264).
    """
    if not mp4_path.is_file():
        raise BroadcastEncodeError(f"MP4 not found for broadcast encode: {mp4_path}")
    if not (0 <= crf <= 51):
        raise BroadcastEncodeError(f"crf must be in 0..51, got {crf}")
    ffmpeg = _find_encoder_ffmpeg()
    needed: list[str] = []
    if sharpen_cas is not None and float(sharpen_cas) > 0.0:
        needed.append("cas")
    if deband is not None:
        needed.append("deband")
    if needed:
        from render_quality import ffmpeg_filter_names  # local import: render_quality has no heavy deps

        missing = [f for f in needed if f not in ffmpeg_filter_names(str(ffmpeg))]
        if missing:
            raise BroadcastEncodeError(f"ffmpeg at {ffmpeg} lacks filter(s) {missing} required by this encode (fail-closed)")
    from hw_accel import CPU_ENCODER, HwAccelError, resolve_video_encoder  # noqa: E402

    try:
        choice = resolve_video_encoder(hw_accel, str(ffmpeg))
    except HwAccelError as exc:
        raise BroadcastEncodeError(str(exc)) from exc
    target = dst_path if dst_path is not None else mp4_path
    before = mp4_path.stat().st_size
    tmp = target.with_name(target.stem + "_bcast_tmp.mp4")

    def _run(encoder: str) -> subprocess.CompletedProcess:
        cmd = [
            str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", "-i", str(mp4_path),
            *broadcast_video_args(
                crf=crf,
                maxrate=maxrate,
                bufsize=bufsize,
                preset=preset,
                sharpen_cas=sharpen_cas,
                target_width=target_width,
                target_height=target_height,
                deband=deband,
                h264_level=h264_level,
                encoder=encoder,
            ),
            "-c:a", "copy", "-movflags", "+faststart", str(tmp),
        ]
        return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")

    encoder = choice["encoder"]
    fallback_reason = None
    try:
        res = _run(encoder)
        failed = res.returncode != 0 or not tmp.is_file() or tmp.stat().st_size == 0
        if failed and encoder != CPU_ENCODER and choice["mode"] == "auto":
            fallback_reason = f"h264_qsv encode failed (exit={res.returncode}); retried with libx264"
            tmp.unlink(missing_ok=True)
            encoder = CPU_ENCODER
            res = _run(encoder)
            failed = res.returncode != 0 or not tmp.is_file() or tmp.stat().st_size == 0
        if failed:
            raise BroadcastEncodeError(
                f"broadcast encode failed ({encoder}, exit={res.returncode}): {res.stderr[-400:]}"
            )
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    after = target.stat().st_size
    return {
        "bytes_before": before,
        "bytes_after": after,
        "maxrate": maxrate,
        "crf": crf,
        "preset": preset,
        "h264_level": h264_level,
        "sharpen_cas": sharpen_cas,
        "deband": deband,
        "encoder": encoder,
        "encoder_reason": fallback_reason or choice["reason"],
        "output": str(target),
    }
