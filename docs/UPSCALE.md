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
2. `tools/realesrgan/realesrgan-ncnn-vulkan-20220424-windows/realesrgan-ncnn-vulkan.exe` (project-local);
3. `realesrgan-ncnn-vulkan` on `PATH`.

A binary without `models/realesrgan-x4plus.param` and `models/realesrgan-x4plus.bin` next to it is
refused with a reason. It is never run half-configured.

## Current state on the development machine (2026-11-30)

- Official release bundle: `realesrgan-ncnn-vulkan-20220424-windows.zip` from
  `xinntao/Real-ESRGAN` release `v0.2.5.0` (45 474 481 bytes, SHA-256
  `ABC02804E17982A3BE33675E4D471E91EA374E65B70167ABC09E31ACB412802D`), extracted into
  `tools/realesrgan/realesrgan-ncnn-vulkan-20220424-windows/`.
- Contains both `realesrgan-ncnn-vulkan.exe` and official pre-converted `models/realesrgan-x4plus.{param,bin}`
  (31.88 MB `.bin` + 0.11 MB `.param`), so no PyTorch/pnnx conversion is required.
- Verified live on Intel(R) Graphics via Vulkan (`-s 2 -n realesrgan-x4plus -m models`):
  `input.jpg` (220×220) → 440×440 in 5.93 s, exit 0.
