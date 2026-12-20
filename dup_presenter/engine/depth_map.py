"""Local CPU depth-map estimation via Depth Anything V2 Small (ONNX, Apache-2.0).

Produces an 8-bit grayscale PNG (brighter = nearer) sized to the input image,
matching ``scripts/nexus_depth_parallax.py`` without PyTorch or CUDA.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

DEFAULT_REPO_ID = "onnx-community/depth-anything-v2-small"
DEFAULT_FILENAME = "onnx/model.onnx"
INPUT_SIZE = 518

_MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32).reshape(3, 1, 1)
_STD = np.array([0.229, 0.224, 0.225], dtype=np.float32).reshape(3, 1, 1)

_SESSION_CACHE: dict[str, Any] = {}


class DepthMapError(RuntimeError):
    """Raised when depth estimation cannot run (missing runtime, model, or image)."""


def resolve_model_path(
    model_path: Path | None = None,
    *,
    repo_id: str = DEFAULT_REPO_ID,
    filename: str = DEFAULT_FILENAME,
    cache_dir: Path | None = None,
    allow_download: bool = True,
) -> Path:
    """Return a local ONNX model path, downloading from Hugging Face only if allowed."""
    if model_path is not None:
        p = Path(model_path)
        if not p.is_file():
            raise DepthMapError(f"Depth ONNX model not found: {p}")
        return p

    try:
        from huggingface_hub import hf_hub_download
    except Exception as exc:  # noqa: BLE001
        raise DepthMapError(f"huggingface_hub is required to resolve {repo_id}: {exc}") from exc

    kwargs: dict[str, Any] = {"repo_id": repo_id, "filename": filename}
    if cache_dir is not None:
        kwargs["cache_dir"] = str(cache_dir)

    try:
        local = hf_hub_download(**kwargs, local_files_only=True)
        return Path(local)
    except Exception:  # noqa: BLE001
        if not allow_download:
            raise DepthMapError(
                f"Depth model {repo_id}/{filename} is not cached locally and downloads are disabled."
            ) from None

    try:
        downloaded = hf_hub_download(**kwargs, local_files_only=False)
        return Path(downloaded)
    except Exception as exc:  # noqa: BLE001
        raise DepthMapError(f"Failed to download depth model {repo_id}/{filename}: {exc}") from exc


def preprocess_rgb(img: Image.Image, size: int = INPUT_SIZE) -> np.ndarray:
    """Resize RGB image to (1, 3, size, size) float32 with ImageNet normalization."""
    rgb = img.convert("RGB").resize((size, size), Image.Resampling.BICUBIC)
    arr = np.asarray(rgb, dtype=np.float32) / 255.0
    chw = np.transpose(arr, (2, 0, 1))
    norm = (chw - _MEAN) / _STD
    return np.ascontiguousarray(norm[None, :, :, :], dtype=np.float32)


def postprocess_depth(raw: np.ndarray, out_size: tuple[int, int]) -> Image.Image:
    """Normalize raw model output to 8-bit grayscale PIL image (brighter = nearer)."""
    arr = np.asarray(raw, dtype=np.float32)
    while arr.ndim > 2:
        arr = arr[0]
    if arr.ndim != 2:
        raise DepthMapError(f"Unexpected depth output shape: {raw.shape}")
    lo = float(np.nanmin(arr))
    hi = float(np.nanmax(arr))
    if not np.isfinite(lo) or not np.isfinite(hi) or (hi - lo) < 1e-6:
        gray = np.zeros(arr.shape, dtype=np.uint8)
    else:
        scaled = (arr - lo) / (hi - lo)
        gray = np.clip(np.round(scaled * 255.0), 0, 255).astype(np.uint8)
    return Image.fromarray(gray, mode="L").resize(out_size, Image.Resampling.BICUBIC)


def _get_session(model_file: Path) -> Any:
    key = str(model_file.resolve())
    sess = _SESSION_CACHE.get(key)
    if sess is not None:
        return sess
    try:
        import onnxruntime as ort
    except Exception as exc:  # noqa: BLE001
        raise DepthMapError(f"onnxruntime is required for local depth estimation: {exc}") from exc
    sess = ort.InferenceSession(key, providers=["CPUExecutionProvider"])
    _SESSION_CACHE[key] = sess
    return sess


def estimate_depth(
    image_path: Path,
    out_path: Path,
    *,
    model_path: Path | None = None,
    cache_dir: Path | None = None,
    allow_download: bool = True,
) -> Path:
    """Estimate a grayscale depth map PNG for ``image_path`` and write it to ``out_path``."""
    src = Path(image_path)
    dst = Path(out_path)
    if not src.is_file():
        raise DepthMapError(f"Input image not found: {src}")

    model_file = resolve_model_path(model_path, cache_dir=cache_dir, allow_download=allow_download)
    sess = _get_session(model_file)
    input_name = sess.get_inputs()[0].name

    with Image.open(src) as img:
        orig_size = img.size
        tensor = preprocess_rgb(img)

    outputs = sess.run(None, {input_name: tensor})
    if not outputs:
        raise DepthMapError("Depth model returned no outputs")

    depth_img = postprocess_depth(outputs[0], orig_size)
    dst.parent.mkdir(parents=True, exist_ok=True)
    depth_img.save(dst, format="PNG")
    return dst
