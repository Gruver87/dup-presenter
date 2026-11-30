"""Upscale weak (<1080p) still images for slides, with an honest method log and a SHA-256 cache.

Method selection (per call, recorded in the result):
1. ``realesrgan-ncnn-vulkan -s 2`` if the binary is available (``DUP_REALESRGAN_BIN`` or on PATH). It runs on
   Vulkan (Intel iGPU). It is started with an argument list and ``shell=False``; the 2x output is then
   Lanczos-resized to the target frame.
2. Otherwise, or if realesrgan fails, Lanczos via FFmpeg. The reason is returned in ``fallback_reason``, so the
   log always says which method ran. Nothing is reported as AI-upscaled when it was not.

Cache: ``work/upscale_cache/<sha256>_<w>x<h>_<method>.png``. The key is the SHA-256 of the full source file, the
target size and the method, so a changed source or a newly installed realesrgan never reuses a stale result.

Per-asset CAS sharpening is intentionally not applied here. The master pipeline applies one CAS pass at the end;
sharpening upscaled assets as well would sharpen them twice.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from broadcast_encode import _find_encoder_ffmpeg

REALESRGAN_BIN = "realesrgan-ncnn-vulkan"
REALESRGAN_ENV = "DUP_REALESRGAN_BIN"
# Project-local install (see docs/UPSCALE.md). Searched after the env var and before PATH.
REALESRGAN_LOCAL_BIN = (
    Path(__file__).resolve().parent.parent
    / "tools" / "realesrgan" / "realesrgan-ncnn-vulkan-20220424-windows" / "realesrgan-ncnn-vulkan.exe"
)
# Photo/screenshot model. The binary default (realesr-animevideov3) is for anime video and is not used here.
REALESRGAN_MODEL = "realesrgan-x4plus"
REALESRGAN_SCALE = 2
REALESRGAN_TIMEOUT_SEC = 900
FFMPEG_TIMEOUT_SEC = 600
IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = ROOT / "work" / "upscale_cache"


class ImageUpscaleError(RuntimeError):
    """Raised when an image cannot be read, upscaled by any method, or cached."""


@dataclass(frozen=True)
class UpscaleResult:
    path: Path
    method: str
    sha256: str
    cached: bool
    fallback_reason: str | None


def sha256_file(path: Path) -> str:
    """SHA-256 of the full file content (streamed)."""
    if not path.is_file():
        raise ImageUpscaleError(f"source file not found: {path}")
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _model_files_present(binary: Path) -> tuple[bool, Path]:
    """The ncnn binary needs ``<model>.param`` and ``<model>.bin`` in a ``models`` folder next to it."""
    model_dir = binary.parent / "models"
    ok = (model_dir / f"{REALESRGAN_MODEL}.param").is_file() and (model_dir / f"{REALESRGAN_MODEL}.bin").is_file()
    return ok, model_dir


def find_realesrgan() -> tuple[Path | None, str | None]:
    """Return ``(binary, None)`` when realesrgan is usable (binary and model files), else ``(None, reason)``.

    A binary without its model files is refused here, so the run never starts and the reason is logged.
    """
    env_value = os.environ.get(REALESRGAN_ENV, "").strip()
    if env_value:
        candidate = Path(env_value)
        if not candidate.is_file():
            return None, f"{REALESRGAN_ENV} is set but the file does not exist: {env_value}"
    elif REALESRGAN_LOCAL_BIN.is_file():
        candidate = REALESRGAN_LOCAL_BIN
    else:
        found = shutil.which(REALESRGAN_BIN)
        if not found:
            return None, f"{REALESRGAN_BIN} not found (set {REALESRGAN_ENV}, install to tools/realesrgan, or put it on PATH)"
        candidate = Path(found)
    ok, model_dir = _model_files_present(candidate)
    if not ok:
        return None, (f"{candidate.name} found but model files are missing: expected "
                      f"{model_dir / (REALESRGAN_MODEL + '.param')} and .bin")
    return candidate, None


def _lanczos_args(ffmpeg: str, src: Path, dst: Path, target_w: int, target_h: int) -> list[str]:
    vf = f"scale={target_w}:{target_h}:flags=lanczos:force_original_aspect_ratio=increase,crop={target_w}:{target_h}"
    return [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(src), "-vf", vf, "-frames:v", "1", str(dst)]


def _run_checked(cmd: list[str], *, timeout: int, label: str) -> None:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=timeout, shell=False)
    except subprocess.TimeoutExpired as exc:
        raise ImageUpscaleError(f"{label} timed out after {timeout}s") from exc
    if res.returncode != 0:
        raise ImageUpscaleError(f"{label} failed (exit={res.returncode}): {(res.stderr or '')[-300:]}")


def _write_atomic_from(tmp: Path, dst: Path) -> None:
    if not tmp.is_file() or tmp.stat().st_size == 0:
        raise ImageUpscaleError(f"no output produced for {dst.name}")
    os.replace(tmp, dst)


def _upscale_realesrgan(binary: Path, src: Path, dst: Path, target_w: int, target_h: int, ffmpeg: str) -> None:
    raw = dst.with_name(dst.stem + "_x2_tmp.png")
    try:
        _run_checked(
            [str(binary), "-i", str(src), "-o", str(raw), "-s", str(REALESRGAN_SCALE),
             "-n", REALESRGAN_MODEL, "-m", str(binary.parent / "models")],
            timeout=REALESRGAN_TIMEOUT_SEC,
            label="realesrgan-ncnn-vulkan",
        )
        tmp = dst.with_name(dst.stem + "_tmp.png")
        try:
            _run_checked(_lanczos_args(ffmpeg, raw, tmp, target_w, target_h), timeout=FFMPEG_TIMEOUT_SEC,
                         label="lanczos resize after realesrgan")
            _write_atomic_from(tmp, dst)
        finally:
            tmp.unlink(missing_ok=True)
    finally:
        raw.unlink(missing_ok=True)


def _upscale_lanczos(src: Path, dst: Path, target_w: int, target_h: int, ffmpeg: str) -> None:
    tmp = dst.with_name(dst.stem + "_tmp.png")
    try:
        _run_checked(_lanczos_args(ffmpeg, src, tmp, target_w, target_h), timeout=FFMPEG_TIMEOUT_SEC,
                     label="lanczos upscale")
        _write_atomic_from(tmp, dst)
    finally:
        tmp.unlink(missing_ok=True)


def upscale_image(
    src: Path,
    *,
    target_w: int,
    target_h: int,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> UpscaleResult:
    """Upscale one image to ``target_w x target_h`` (cover + center crop). Fail-closed on bad input."""
    if not (isinstance(target_w, int) and isinstance(target_h, int) and target_w > 0 and target_h > 0):
        raise ImageUpscaleError(f"target must be positive ints, got {target_w}x{target_h}")
    if src.suffix.lower() not in IMAGE_EXTS:
        raise ImageUpscaleError(f"not an image extension: {src.name}")
    digest = sha256_file(src)
    cache_dir.mkdir(parents=True, exist_ok=True)
    ffmpeg = str(_find_encoder_ffmpeg())

    binary, missing_reason = find_realesrgan()
    fallback_reason: str | None = None
    if binary is not None:
        ai_path = cache_dir / f"{digest}_{target_w}x{target_h}_realesrgan-x{REALESRGAN_SCALE}.png"
        if ai_path.is_file() and ai_path.stat().st_size > 0:
            return UpscaleResult(ai_path, f"realesrgan-ncnn-vulkan -s {REALESRGAN_SCALE} + lanczos", digest, True, None)
        try:
            _upscale_realesrgan(binary, src, ai_path, target_w, target_h, ffmpeg)
            return UpscaleResult(ai_path, f"realesrgan-ncnn-vulkan -s {REALESRGAN_SCALE} + lanczos", digest, False, None)
        except ImageUpscaleError as exc:
            fallback_reason = f"realesrgan failed, used lanczos: {exc}"
    else:
        fallback_reason = f"realesrgan unavailable, used lanczos: {missing_reason}"

    lz_path = cache_dir / f"{digest}_{target_w}x{target_h}_lanczos.png"
    if lz_path.is_file() and lz_path.stat().st_size > 0:
        return UpscaleResult(lz_path, "lanczos", digest, True, fallback_reason)
    _upscale_lanczos(src, lz_path, target_w, target_h, ffmpeg)
    return UpscaleResult(lz_path, "lanczos", digest, False, fallback_reason)
