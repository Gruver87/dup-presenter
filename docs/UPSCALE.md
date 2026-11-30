# Image upscaling (`scripts/upscale_images.py`)

Slide images smaller than 1080p can be upscaled before a render. Only still images go through this path;
video uses Lanczos only (`scripts/media_upscale.py`).

## Order of methods

1. **Real-ESRGAN (ncnn, Vulkan)** when the binary and its model files are both present. It runs with
   `-n realesrgan-x4plus` (photo/screenshot model) and `-m <binary folder>/models`, with `-s 2`. The
   argument list is passed without a shell.
2. **Lanczos via FFmpeg** otherwise. The reason is recorded in `fallback_reason` and in the log, so the
   output never claims an AI method it did not use.

Results are cached by the SHA-256 of the source bytes in `work/upscale_cache/` (`work/` is git-ignored).

## Where the binary is looked up

1. `DUP_REALESRGAN_BIN` (must point to an existing file; a wrong path is refused, not ignored);
2. `tools/realesrgan/realesrgan-ncnn-vulkan-v0.2.0-windows/realesrgan-ncnn-vulkan.exe` (project-local);
3. `realesrgan-ncnn-vulkan` on `PATH`.

A binary without `models/realesrgan-x4plus.param` and `models/realesrgan-x4plus.bin` next to it is
refused with a reason. It is never run half-configured.

## Current state on the development machine (2026-11-30)

- Binary: `realesrgan-ncnn-vulkan-v0.2.0-windows.zip` from the official release, SHA-256
  `1BBBDB12D470AF80B035C773682E144C6C2F6ECE9210832A289AF0A48CE3FA9A`, 2 159 606 bytes, extracted into
  `tools/realesrgan/`. The binary starts and prints its usage.
- **Models: not installed.** The v0.2.0 and v0.1.3.2 Windows archives do not contain `models/`, and the
  upstream repository has no model files at its tags. Until a model pair is provided, every run uses the
  Lanczos fallback, and that is what the logs show.

## Open decision

Model files have to come from a source that is checked before use (hash, licence). Options:
third-party PyPI packages that bundle ncnn models, or converting the official PyTorch weights with pnnx.
Neither has been done. Nothing is downloaded from an unverified source.
