"""Auto-upscale sub-1080p slide media (video & image) before a master render.

Invariants:
- Original source files are never modified.
- Videos: Lanczos only (``scale=...:flags=lanczos``), no pre-sharpening. The master pipeline applies CAS once.
- Images: delegated to ``upscale_images.upscale_image`` (realesrgan when available, else Lanczos; method logged).
- Cache: ``work/upscale_cache/`` keyed by the SHA-256 of the full source file. The published copy used by
  Remotion lives in ``public/_upscaled/`` (gitignored) and is copied from the cache, never regenerated twice.
- Assets already >= target_w x target_h are returned untouched (zero re-encoding).
- Fail-closed: missing files, unreadable dimensions, or ffmpeg failures raise MediaUpscaleError.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any

from audio_fx import find_ffprobe
from broadcast_encode import _find_encoder_ffmpeg
from upscale_images import (
    DEFAULT_CACHE_DIR,
    IMAGE_EXTS,
    ImageUpscaleError,
    sha256_file,
    upscale_image,
)

VIDEO_EXTS = frozenset({".mp4", ".webm", ".mov"})
UPSCALED_REL_DIR = "_upscaled"


class MediaUpscaleError(RuntimeError):
    """Raised when probing or upscaling a slide media asset fails."""


def probe_media_dimensions(path: Path) -> tuple[int, int]:
    """Return ``(width, height)`` of a video or image file via ffprobe. Fail-closed."""
    if not path.is_file():
        raise MediaUpscaleError(f"media file not found: {path}")
    ffprobe = find_ffprobe()
    cmd = [
        str(ffprobe), "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height",
        "-of", "json",
        str(path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if res.returncode != 0:
        raise MediaUpscaleError(f"ffprobe failed on {path} (exit={res.returncode}): {res.stderr[-300:]}")
    try:
        payload = json.loads(res.stdout or "{}")
        streams = payload.get("streams") or []
        w = int(streams[0]["width"])
        h = int(streams[0]["height"])
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise MediaUpscaleError(f"could not read video/image dimensions for {path}: {res.stdout[:200]}") from exc
    if w <= 0 or h <= 0:
        raise MediaUpscaleError(f"invalid dimensions {w}x{h} for {path}")
    return w, h


def _publish(cached: Path, public_dir: Path, src_stem: str, target_w: int, target_h: int, digest: str,
             method_tag: str) -> str:
    """Copy a cached result into ``public/_upscaled/`` and return its public-relative path."""
    out_dir = public_dir / UPSCALED_REL_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    name = f"{src_stem}_{target_w}x{target_h}_{digest[:14]}_{method_tag}{cached.suffix}"
    dst = out_dir / name
    if not (dst.is_file() and dst.stat().st_size == cached.stat().st_size):
        shutil.copyfile(cached, dst)
    return f"{UPSCALED_REL_DIR}/{name}"


def _method_tag(method: str) -> str:
    return "realesrgan" if method.startswith("realesrgan") else "lanczos"


def video_upscale_vf(target_w: int, target_h: int) -> str:
    """Video filter for a sub-target upscale: Lanczos cover + center crop. No sharpening (CAS runs once, at the end)."""
    return f"scale={target_w}:{target_h}:flags=lanczos:force_original_aspect_ratio=increase,crop={target_w}:{target_h}"


def _upscale_video(src: Path, *, target_w: int, target_h: int, cache_dir: Path, crf: int, preset: str) -> tuple[Path, bool, str]:
    digest = sha256_file(src)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / f"{digest}_{target_w}x{target_h}_lanczos.mp4"
    if cached.is_file() and cached.stat().st_size > 0:
        return cached, True, digest
    ffmpeg = _find_encoder_ffmpeg()
    vf = video_upscale_vf(target_w, target_h)
    # High@4.1 is legal for <=1080p; native UHD targets need High@5.1 (macroblock budget).
    h264_level = "5.1" if max(int(target_w), int(target_h)) > 1920 else "4.1"
    tmp = cached.with_name(cached.stem + "_tmp.mp4")
    cmd = [
        str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src),
        "-vf", vf,
        "-c:v", "libx264", "-preset", preset,
        "-profile:v", "high", "-level:v", h264_level,
        "-pix_fmt", "yuv420p",
        "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-g", "30", "-crf", str(crf),
        "-c:a", "copy", "-movflags", "+faststart",
        str(tmp),
    ]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if res.returncode != 0 or not tmp.is_file() or tmp.stat().st_size == 0:
            raise MediaUpscaleError(f"video upscale failed for {src.name} (exit={res.returncode}): {res.stderr[-400:]}")
        os.replace(tmp, cached)
    finally:
        tmp.unlink(missing_ok=True)
    return cached, False, digest


def upscale_media_if_needed(
    src_rel: str,
    *,
    public_dir: Path,
    target_w: int = 1920,
    target_h: int = 1080,
    crf: int = 15,
    preset: str = "slow",
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> tuple[str, dict[str, Any] | None]:
    """Return ``(resolved_rel, info_or_None)``.

    If ``public_dir / src_rel`` is smaller than ``target_w x target_h``, upscale it (video: Lanczos;
    image: realesrgan or Lanczos) and return the published public-relative path plus metadata.
    Otherwise return ``(src_rel, None)`` untouched.
    """
    src_path = (public_dir / src_rel).resolve()
    if not src_path.is_file():
        raise MediaUpscaleError(f"slide media not found: {src_path}")
    ext = src_path.suffix.lower()
    if ext not in VIDEO_EXTS and ext not in IMAGE_EXTS:
        return src_rel, None

    w, h = probe_media_dimensions(src_path)
    if w >= target_w and h >= target_h:
        return src_rel, None

    try:
        if ext in VIDEO_EXTS:
            cached, was_cached, digest = _upscale_video(
                src_path, target_w=target_w, target_h=target_h, cache_dir=cache_dir, crf=crf, preset=preset,
            )
            method = "lanczos"
            fallback_reason = None
        else:
            result = upscale_image(src_path, target_w=target_w, target_h=target_h, cache_dir=cache_dir)
            cached, was_cached, digest, method = result.path, result.cached, result.sha256, result.method
            fallback_reason = result.fallback_reason
    except ImageUpscaleError as exc:
        raise MediaUpscaleError(f"upscale failed for {src_rel}: {exc}") from exc

    tag = _method_tag(method)
    rel = _publish(cached, public_dir, src_path.stem, target_w, target_h, digest, tag)
    return rel, {
        "src": src_rel,
        "upscaled_src": rel,
        "from": f"{w}x{h}",
        "to": f"{target_w}x{target_h}",
        "cached": was_cached,
        "method": method,
        "sha256": digest,
        "fallback_reason": fallback_reason,
    }


def upscale_deck_weak_sources(
    deck: dict[str, Any],
    *,
    public_dir: Path,
    target_w: int = 1920,
    target_h: int = 1080,
    crf: int = 15,
    preset: str = "slow",
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> list[dict[str, Any]]:
    """Inspect every slide media asset in ``deck`` and upscale sub-target sources in place."""
    actions: list[dict[str, Any]] = []

    def _apply(holder: dict[str, Any], key: str, slide: dict[str, Any]) -> None:
        rel = holder[key]
        new_rel, info = upscale_media_if_needed(
            rel, public_dir=public_dir, target_w=target_w, target_h=target_h,
            crf=crf, preset=preset, cache_dir=cache_dir,
        )
        if info is not None:
            holder[key] = new_rel
            info["slide_id"] = slide.get("id")
            actions.append(info)

    for slide in deck.get("slides") or []:
        if not isinstance(slide, dict):
            continue
        # 1) cinema_clip shots (multi-shot or single-shot)
        cc = slide.get("cinema")
        if isinstance(cc, dict):
            if isinstance(cc.get("shots"), list):
                for sh in cc["shots"]:
                    if isinstance(sh, dict) and isinstance(sh.get("src"), str) and sh["src"]:
                        _apply(sh, "src", slide)
            elif isinstance(cc.get("src"), str) and cc["src"]:
                _apply(cc, "src", slide)
        # 2) image slide / slide.image path
        if isinstance(slide.get("image"), str) and slide["image"] and (public_dir / slide["image"]).is_file():
            _apply(slide, "image", slide)
    return actions
