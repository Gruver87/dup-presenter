#!/usr/bin/env python3
"""Local ComfyUI bridge: depth/canny or img2img polish of a 3D preview still.

Fail-closed to loopback only (reuses comfyui_adapter).

Usage:
  python scripts/comfyui_bridge.py --image out/preview/s1.png \\
      --prompt "premium cyber crystal nexus, dark chrome, sapphire glass, neon core" \\
      --slug nexus --url http://127.0.0.1:8188

Writes public/uploads/comfy_<slug>.png for broll_cinematic slides.
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from comfyui_adapter import (  # noqa: E402
    ComfyUIError,
    probe_comfyui,
    queue_workflow,
    resolve_comfyui_url,
)

UPLOADS = ROOT / "public" / "uploads"


def log(msg: str) -> None:
    print(f"[comfyui-bridge] {msg}", flush=True)


def fail(msg: str) -> None:
    raise SystemExit(f"[comfyui-bridge] FAIL: {msg}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--image", required=True, help="Reference still (e.g. from --preview-stills)")
    p.add_argument("--prompt", required=True, help="Positive prompt for art polish")
    p.add_argument("--slug", default="crystal", help="Output basename: public/uploads/comfy_<slug>.png")
    p.add_argument("--url", default=None, help="ComfyUI base URL (default DUP_COMFYUI_URL or 127.0.0.1:8188)")
    p.add_argument("--denoise", type=float, default=0.55, help="img2img denoise 0..1 (default 0.55)")
    p.add_argument("--seed", type=int, default=87)
    p.add_argument("--ckpt", default="sd_xl_base_1.0.safetensors")
    p.add_argument("--timeout", type=float, default=300.0)
    p.add_argument("--negative", default="blurry, washed out, white bloom, text, watermark, logo")
    return p.parse_args(argv)


def resolve_image(raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        path = (ROOT / path).resolve()
    return path


def _http_object_info(url: str, timeout: float = 5.0) -> dict[str, Any]:
    req = urllib.request.Request(f"{url}/object_info", headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data if isinstance(data, dict) else {}


def upload_image(url: str, image_path: Path, timeout: float = 30.0) -> str:
    """POST multipart to ComfyUI /upload/image; returns server-side filename."""
    boundary = "----DupPresenterComfyBoundary7MA4YWxk"
    filename = image_path.name
    ctype = mimetypes.guess_type(filename)[0] or "application/octet-stream"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{filename}"\r\n'
        f"Content-Type: {ctype}\r\n\r\n"
    ).encode("utf-8") + image_path.read_bytes() + (
        f"\r\n--{boundary}\r\n"
        f'Content-Disposition: form-data; name="overwrite"\r\n\r\n'
        f"true\r\n"
        f"--{boundary}--\r\n"
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{url}/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
        raise ComfyUIError(f"ComfyUI upload failed: {exc}") from exc
    name = str((payload or {}).get("name") or "").strip()
    if not name:
        raise ComfyUIError(f"ComfyUI upload returned no name: {payload}")
    return name


def build_txt2img_workflow(
    *,
    prompt: str,
    negative: str,
    seed: int,
    ckpt_name: str,
    width: int = 1280,
    height: int = 768,
    steps: int = 28,
    cfg: float = 6.0,
) -> dict[str, Any]:
    """Minimal API-format txt2img workflow for WOW brand stills (no reference image)."""
    clean = " ".join(str(prompt or "").split()).strip()
    if not clean:
        raise ComfyUIError("Prompt must be non-empty")
    # Latent sizes must be multiples of 8
    width = max(64, int(width) // 8 * 8)
    height = max(64, int(height) // 8 * 8)
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt_name}},
        "5": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": clean, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["4", 1]}},
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "seed": int(seed),
                "steps": int(steps),
                "cfg": float(cfg),
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["5", 0],
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {
            "class_type": "SaveImage",
            "inputs": {"filename_prefix": "dup_brand_wow", "images": ["8", 0]},
        },
    }


def build_img2img_workflow(
    *,
    image_name: str,
    prompt: str,
    negative: str,
    denoise: float,
    seed: int,
    ckpt_name: str,
    use_controlnet: bool,
    control_type: str,
) -> dict[str, Any]:
    """Minimal API-format workflow. ControlNet path when nodes exist on the server."""
    clean = " ".join(str(prompt or "").split()).strip()
    if not clean:
        raise ComfyUIError("Prompt must be non-empty")
    denoise = max(0.05, min(0.95, float(denoise)))

    wf: dict[str, Any] = {
        "1": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt_name}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": clean, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["4", 1]}},
        "10": {"class_type": "VAEEncode", "inputs": {"pixels": ["1", 0], "vae": ["4", 2]}},
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "seed": int(seed),
                "steps": 22,
                "cfg": 5.5,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": denoise,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["10", 0],
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "dup_crystal", "images": ["8", 0]}},
    }

    if use_controlnet:
        # Best-effort ControlNet Depth/Canny — requires matching models on the server.
        preprocessor = "DepthAnythingPreprocessor" if control_type == "depth" else "CannyEdgePreprocessor"
        model_name = (
            "control_v11f1p_sd15_depth.pth" if control_type == "depth" else "control_v11p_sd15_canny.pth"
        )
        wf["20"] = {"class_type": preprocessor, "inputs": {"image": ["1", 0]}}
        wf["21"] = {
            "class_type": "ControlNetLoader",
            "inputs": {"control_net_name": model_name},
        }
        wf["22"] = {
            "class_type": "ControlNetApplyAdvanced",
            "inputs": {
                "positive": ["6", 0],
                "negative": ["7", 0],
                "control_net": ["21", 0],
                "image": ["20", 0],
                "strength": 0.75,
                "start_percent": 0.0,
                "end_percent": 0.85,
            },
        }
        wf["3"]["inputs"]["positive"] = ["22", 0]
        wf["3"]["inputs"]["negative"] = ["22", 1]
        log(f"ControlNet path enabled ({control_type})")
    else:
        log(f"img2img path (denoise={denoise})")
    return wf


def _controlnet_available(info: dict[str, Any]) -> tuple[bool, str]:
    keys = set(info.keys())
    if "ControlNetLoader" in keys and (
        "DepthAnythingPreprocessor" in keys or "CannyEdgePreprocessor" in keys
    ):
        if "DepthAnythingPreprocessor" in keys:
            return True, "depth"
        return True, "canny"
    return False, ""


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    image = resolve_image(args.image)
    if not image.is_file():
        fail(f"image not found: {image}")
    if image.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
        fail(f"unsupported image type {image.suffix}")

    probe = probe_comfyui(args.url, timeout_sec=2.0)
    if not probe.get("available"):
        fail(
            "ComfyUI unreachable at "
            f"{probe.get('url') or args.url or 'http://127.0.0.1:8188'} "
            f"({probe.get('reason')}). "
            "Start a local ComfyUI on loopback (http://127.0.0.1:8188). "
            "Laptop without NVIDIA: use CPU / OpenVINO builds or a small FLUX/SD checkpoint; "
            "see https://github.com/comfyanonymous/ComfyUI"
        )

    try:
        url = resolve_comfyui_url(args.url)
    except ComfyUIError as exc:
        fail(str(exc))

    try:
        info = _http_object_info(url)
    except Exception as exc:  # noqa: BLE001
        fail(f"ComfyUI /object_info failed: {exc}")

    use_cn, cn_type = _controlnet_available(info)
    try:
        uploaded = upload_image(url, image)
        workflow = build_img2img_workflow(
            image_name=uploaded,
            prompt=args.prompt,
            negative=args.negative,
            denoise=args.denoise,
            seed=args.seed,
            ckpt_name=args.ckpt,
            use_controlnet=use_cn,
            control_type=cn_type or "depth",
        )
        result = queue_workflow(
            workflow,
            base_url=url,
            timeout_sec=float(args.timeout),
            dest_dir=UPLOADS,
        )
    except ComfyUIError as exc:
        fail(str(exc))

    outputs = result.get("outputs") or []
    if not outputs:
        fail("ComfyUI finished with no outputs")
    src = Path(str(outputs[0]["file"]))
    if not src.is_absolute():
        src = ROOT / src
    slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in args.slug.strip()) or "crystal"
    dest = UPLOADS / f"comfy_{slug}.png"
    UPLOADS.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(src.read_bytes())
    rel = dest.relative_to(ROOT).as_posix()
    log(f"OK -> {rel} (prompt_id={result.get('prompt_id')})")
    print(rel)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
