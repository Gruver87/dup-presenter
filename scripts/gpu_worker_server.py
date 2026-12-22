"""DUP Presenter GPU worker: a small FastAPI server for a free Colab/Kaggle T4 (or any CUDA box).

Contract used by the montage studio (scripts/worker_mesh.py):
  GET  /health/live            -> 200 while the process is up (no auth)
  GET  /health/ready           -> 200 {"status": "READY", ...} only when a GPU is usable and idle-capable,
                                  503 {"status": "NOT_READY" | "BUSY", "reason": ...} otherwise
  POST /task/remove-bg         raw image bytes -> PNG with alpha (rembg, isnet-general-use)
  POST /task/upscale?scale=2|4 raw image bytes -> PNG (Real-ESRGAN x4plus via spandrel)
  POST /task/image-to-3d?model=auto|trellis|triposr  raw image bytes -> GLB (TRELLIS MIT when installed, else TripoSR)
  POST /task/gen-video?model=ltx|svd&profile=draft|cinema&frames=49&fps=24&prompt=...  raw image bytes -> MP4
                                  draft: LTX 768x512 or SVD 1024x576. profile=cinema is refused: neither model is native 1920x1080.
  POST /task/gen-2d?model=auto|flux|sdxl&aspect=16:9&seed=0&steps=4  JSON {"prompt": "..."} -> PNG (auto: FLUX.1-schnell if HF_TOKEN set, else SDXL-Turbo)
Every route except /health/live requires "Authorization: Bearer <WORKER_TOKEN>".
Task responses carry "X-Worker-Model" with the model that actually produced the result.
One GPU task at a time: a second request gets 503 BUSY instead of queueing on a 15 GB card.

Run: WORKER_TOKEN=... uvicorn gpu_worker_server:app --host 127.0.0.1 --port 8000
WORKER_ALLOW_CPU=1 lets /health/ready report READY without CUDA (local tests only — tasks will be slow).
"""

from __future__ import annotations

import hmac
import io
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool

MAX_BODY = 30 * 1024 * 1024
TOKEN = os.environ.get("WORKER_TOKEN", "")
ALLOW_CPU = os.environ.get("WORKER_ALLOW_CPU", "") == "1"
TRIPOSR_DIR = Path(os.environ.get("TRIPOSR_DIR", "/content/TripoSR"))
WEIGHTS_DIR = Path(os.environ.get("WORKER_WEIGHTS", str(Path(tempfile.gettempdir()) / "dup_worker_weights")))
ESRGAN_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.1.0/RealESRGAN_x4plus.pth"

app = FastAPI(title="DUP GPU worker", version="1")
_GPU_LOCK = threading.Lock()
_MODELS: dict[str, Any] = {}
_STATE: dict[str, Any] = {"task": "", "since": 0.0, "done": 0, "failed": 0, "started": time.time(), "model": ""}
_TRELLIS_PROBE: dict[str, str] = {}


class TaskError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def _authorized(request: Request) -> bool:
    if not TOKEN:
        return False
    got = request.headers.get("authorization", "")
    return hmac.compare_digest(got.encode(), f"Bearer {TOKEN}".encode())


def _gpu_info() -> dict[str, Any]:
    try:
        import torch
    except ImportError:
        return {"cuda": False, "reason": "torch не установлен"}
    if not torch.cuda.is_available():
        return {"cuda": False, "reason": "CUDA недоступна (в Colab: Среда выполнения → Сменить среду → T4 GPU)"}
    free, total = torch.cuda.mem_get_info()
    return {"cuda": True, "gpu": torch.cuda.get_device_name(0), "vram_free_mb": free // 2**20, "vram_total_mb": total // 2**20}


def _device() -> str:
    try:
        import torch
    except ImportError:
        return "cpu"
    return "cuda" if torch.cuda.is_available() else "cpu"


def _trellis_status() -> str:
    """'ok' only when TRELLIS really imports: the package alone is not enough (kaolin, open3d/libEGL, attention backend)."""
    if "status" in _TRELLIS_PROBE:
        return _TRELLIS_PROBE["status"]
    import importlib.util as iu

    if not iu.find_spec("trellis"):
        status = "пакет trellis не установлен"
    elif not (iu.find_spec("flash_attn") or iu.find_spec("xformers")):
        status = "для TRELLIS нужен flash_attn или xformers (разреженное внимание)"
    else:
        # TRELLIS only accepts ATTN_BACKEND/SPARSE_ATTN_BACKEND in ("xformers", "flash_attn") and
        # silently defaults to flash_attn otherwise; a bogus preset (e.g. SPARSE_ATTN_BACKEND=spconv
        # in the pod env) would then select flash_attn even when only xformers is installed and crash
        # the model load with a masked ImportError. Normalize both vars before importing trellis.
        has_flash = iu.find_spec("flash_attn") is not None
        has_xformers = iu.find_spec("xformers") is not None

        def _pick_attn(value: str) -> str:
            value = (value or "").strip().lower()
            if value == "flash_attn" and not has_flash and has_xformers:
                return "xformers"
            if value == "xformers" and not has_xformers and has_flash:
                return "flash_attn"
            if value in ("xformers", "flash_attn"):
                return value
            return "flash_attn" if has_flash else "xformers"

        os.environ["ATTN_BACKEND"] = _pick_attn(os.environ.get("ATTN_BACKEND", ""))
        os.environ["SPARSE_ATTN_BACKEND"] = _pick_attn(os.environ.get("SPARSE_ATTN_BACKEND", ""))
        os.environ.setdefault("SPCONV_ALGO", "native")
        try:
            import trellis.pipelines  # noqa: F401
            from trellis.utils import postprocessing_utils  # noqa: F401

            status = "ok"
        except Exception as exc:
            status = f"trellis не импортируется: {type(exc).__name__}: {exc}"[:300]
    _TRELLIS_PROBE["status"] = status
    return status


def _tasks_available() -> dict[str, str]:
    import importlib.util as iu

    has_3d = (TRIPOSR_DIR / "tsr").is_dir() or (iu.find_spec("trellis") is not None and _trellis_status() == "ok")
    out = {
        "remove-bg": "ok" if iu.find_spec("rembg") else "нет пакета rembg",
        "upscale": "ok" if iu.find_spec("spandrel") else "нет пакета spandrel",
        "image-to-3d": "ok" if has_3d else f"нет рабочего TRELLIS и TripoSR в {TRIPOSR_DIR}",
        "gen-video": "ok" if iu.find_spec("diffusers") else "нет пакета diffusers",
        "gen-2d": "ok" if iu.find_spec("diffusers") else "нет пакета diffusers",
    }
    return out


def _models_status() -> dict[str, Any]:
    """Report which default models are active on this worker and why TRELLIS/FLUX may fall back."""
    has_hf = bool((os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip())
    trellis_st = _trellis_status()
    triposr_ok = (TRIPOSR_DIR / "tsr").is_dir()
    img3d = "TRELLIS-image-large" if trellis_st == "ok" else ("TripoSR" if triposr_ok else "none")
    out: dict[str, Any] = {
        "gen_2d": "FLUX.1-schnell" if has_hf else "SDXL-Turbo",
        "flux_token_present": has_hf,
        "gen_video": "LTX-Video",
        "gen_video_profile": "draft",
        "gen_video_cinema": "refused: LTX 768x512 and SVD 1024x576 are not native 1920x1080",
        "image_to_3d": img3d,
    }
    if trellis_st != "ok":
        out["trellis_reason"] = trellis_st
    return out


@app.get("/health/live")
def live() -> dict[str, Any]:
    return {"status": "LIVE"}


@app.get("/health/ready")
def ready(request: Request) -> JSONResponse:
    if not _authorized(request):
        return JSONResponse({"status": "UNAUTHORIZED"}, status_code=401)
    gpu = _gpu_info()
    body = {**gpu, "tasks": _tasks_available(), "models": _models_status(), "done": _STATE["done"], "failed": _STATE["failed"],
            "uptime_sec": int(time.time() - _STATE["started"])}
    if not gpu["cuda"] and not ALLOW_CPU:
        return JSONResponse({**body, "status": "NOT_READY", "reason": gpu["reason"]}, status_code=503)
    if _GPU_LOCK.locked():
        return JSONResponse({**body, "status": "BUSY", "reason": f"занят задачей {_STATE['task']}",
                             "busy_sec": int(time.time() - _STATE["since"])}, status_code=503)
    if gpu.get("cuda") and gpu["vram_free_mb"] < 1500:
        return JSONResponse({**body, "status": "NOT_READY", "reason": "мало свободной видеопамяти"}, status_code=503)
    return JSONResponse({**body, "status": "READY"})


def _open_image(raw: bytes, mode: str = "RGB") -> Any:
    from PIL import Image

    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception as exc:
        raise TaskError(400, f"картинка не читается: {exc}") from exc
    if img.width * img.height > 40_000_000:
        raise TaskError(400, "картинка больше 40 Мп")
    return img.convert(mode)


def _png(img: Any) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _rembg_session() -> Any:
    if "rembg" not in _MODELS:
        from rembg import new_session

        _MODELS["rembg"] = new_session("isnet-general-use")
    return _MODELS["rembg"]


def task_remove_bg(raw: bytes, params: dict[str, str]) -> tuple[bytes, str]:
    from rembg import remove

    img = _open_image(raw, "RGBA")
    return _png(remove(img, session=_rembg_session())), "image/png"


def _esrgan() -> Any:
    if "esrgan" not in _MODELS:
        import urllib.request

        from spandrel import ModelLoader

        WEIGHTS_DIR.mkdir(parents=True, exist_ok=True)
        path = WEIGHTS_DIR / "RealESRGAN_x4plus.pth"
        if not path.is_file():
            urllib.request.urlretrieve(ESRGAN_URL, path)
        model = ModelLoader().load_from_file(str(path)).to(_device()).eval()
        if _device() == "cuda" and model.supports_half:
            model = model.half()
        _MODELS["esrgan"] = model
    return _MODELS["esrgan"]


def task_upscale(raw: bytes, params: dict[str, str]) -> tuple[bytes, str]:
    import numpy as np
    import torch
    from PIL import Image

    scale = 4 if params.get("scale") == "4" else 2
    img = _open_image(raw)
    if max(img.size) * scale > 8192:
        raise TaskError(400, f"после ×{scale} выйдет больше 8192 px по стороне")
    model = _esrgan()
    arr = np.asarray(img, dtype=np.float32) / 255.0
    x = torch.from_numpy(arr).permute(2, 0, 1).unsqueeze(0).to(_device())
    if next(model.model.parameters()).dtype == torch.float16:
        x = x.half()
    tile, pad = 384, 16
    _, _, h, w = x.shape
    out = torch.zeros((1, 3, h * 4, w * 4), dtype=x.dtype, device=x.device)
    with torch.no_grad():
        for y0 in range(0, h, tile):
            for x0 in range(0, w, tile):
                ya, xa = max(0, y0 - pad), max(0, x0 - pad)
                yb, xb = min(h, y0 + tile + pad), min(w, x0 + tile + pad)
                res = model(x[:, :, ya:yb, xa:xb])
                ty, tx = (y0 - ya) * 4, (x0 - xa) * 4
                th, tw = (min(h, y0 + tile) - y0) * 4, (min(w, x0 + tile) - x0) * 4
                out[:, :, y0 * 4:y0 * 4 + th, x0 * 4:x0 * 4 + tw] = res[:, :, ty:ty + th, tx:tx + tw]
    res_img = Image.fromarray((out[0].float().clamp(0, 1).permute(1, 2, 0).cpu().numpy() * 255.0).round().astype("uint8"))
    if scale == 2:
        res_img = res_img.resize((img.width * 2, img.height * 2), Image.LANCZOS)
    return _png(res_img), "image/png"


def _trellis() -> Any:
    if "trellis" not in _MODELS:
        status = _trellis_status()
        if status != "ok":
            raise TaskError(501, f"TRELLIS недоступен: {status}")
        from trellis.pipelines import TrellisImageTo3DPipeline

        pipe = TrellisImageTo3DPipeline.from_pretrained("microsoft/TRELLIS-image-large")
        if _device() == "cuda":
            pipe.cuda()
        _MODELS["trellis"] = pipe
    return _MODELS["trellis"]


def _triposr_remap_key(key: str) -> str:
    """Map a TripoSR checkpoint key (transformers 4.35 CLIP layout) to the transformers >= 5 layout.

    transformers 5 renamed the CLIP vision encoder internals (encoder.layer.*.attention.attention.*
    -> layers.*.attention.*_proj, intermediate/output dense -> mlp fc1/fc2). The stabilityai/TripoSR
    checkpoint still ships the old names, so a strict load under transformers >= 5 fails with
    missing/unexpected state_dict keys; renaming the keys makes it load (verified live on a 4090 pod).
    Keys outside the vision encoder are returned unchanged.
    """
    key = key.replace(".model.encoder.layer.", ".model.layers.")
    key = key.replace(".attention.attention.query.", ".attention.q_proj.")
    key = key.replace(".attention.attention.key.", ".attention.k_proj.")
    key = key.replace(".attention.attention.value.", ".attention.v_proj.")
    key = key.replace(".attention.output.dense.", ".attention.o_proj.")
    key = key.replace(".intermediate.dense.", ".mlp.fc1.")
    key = key.replace(".output.dense.", ".mlp.fc2.")
    return key


def _load_triposr(TSR: Any) -> Any:
    """Load TripoSR, remapping checkpoint keys when the installed transformers renamed CLIP modules."""
    try:
        return TSR.from_pretrained("stabilityai/TripoSR", config_name="config.yaml", weight_name="model.ckpt")
    except RuntimeError as exc:
        if "state_dict" not in str(exc):
            raise
    # Fallback mirrors TSR.from_pretrained (tsr/system.py) with remapped checkpoint keys.
    import torch
    from huggingface_hub import hf_hub_download
    from omegaconf import OmegaConf

    cfg = OmegaConf.load(hf_hub_download("stabilityai/TripoSR", "config.yaml"))
    OmegaConf.resolve(cfg)
    model = TSR(cfg)
    ckpt = torch.load(hf_hub_download("stabilityai/TripoSR", "model.ckpt"), map_location="cpu")
    model.load_state_dict({_triposr_remap_key(k): v for k, v in ckpt.items()}, strict=True)
    return model


def _triposr() -> Any:
    if "triposr" not in _MODELS:
        import sys

        if not (TRIPOSR_DIR / "tsr").is_dir():
            raise TaskError(501, f"TripoSR не установлен в {TRIPOSR_DIR} — запусти ячейку установки 3D")
        sys.path.insert(0, str(TRIPOSR_DIR))
        from tsr.system import TSR

        model = _load_triposr(TSR)
        model.renderer.set_chunk_size(8192)
        _MODELS["triposr"] = model.to(_device())
    return _MODELS["triposr"]


def task_image_to_3d(raw: bytes, params: dict[str, str]) -> tuple[bytes, str]:
    backend = (params.get("model") or "auto").strip().lower()
    if backend not in ("auto", "trellis", "triposr"):
        raise TaskError(400, "model: auto, trellis или triposr")
    if backend == "auto":
        backend = "trellis" if _trellis_status() == "ok" else "triposr"

    if backend == "trellis":
        pipe = _trellis()
        from trellis.utils import postprocessing_utils

        _STATE["model"] = "TRELLIS-image-large"
        img = _open_image(raw, "RGB")
        seed = _int_param(params, "seed", 1, 0, 2**31 - 1)
        outputs = pipe.run(img, seed=seed)
        glb = postprocessing_utils.to_glb(
            outputs["gaussian"][0],
            outputs["mesh"][0],
            simplify=0.95,
            texture_size=1024,
        )
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "model.glb"
            glb.export(str(out))
            return out.read_bytes(), "model/gltf-binary"

    import numpy as np
    import torch
    from PIL import Image
    from rembg import remove

    model = _triposr()
    from tsr.utils import resize_foreground

    _STATE["model"] = "TripoSR"
    img = remove(_open_image(raw, "RGBA"), session=_rembg_session())
    img = resize_foreground(img, 0.85)
    arr = np.asarray(img).astype(np.float32) / 255.0
    arr = arr[:, :, :3] * arr[:, :, 3:4] + (1 - arr[:, :, 3:4]) * 0.5
    img = Image.fromarray((arr * 255.0).astype(np.uint8))
    resolution = _int_param(params, "resolution", 256, 128, 320)
    with torch.no_grad():
        codes = model([img], device=_device())
    mesh = model.extract_mesh(codes, True, resolution=resolution)[0]
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "model.glb"
        mesh.export(str(out))
        return out.read_bytes(), "model/gltf-binary"


def _svd() -> Any:
    if "svd" not in _MODELS:
        import torch
        from diffusers import StableVideoDiffusionPipeline

        pipe = StableVideoDiffusionPipeline.from_pretrained(
            "stabilityai/stable-video-diffusion-img2vid-xt", torch_dtype=torch.float16, variant="fp16")
        pipe.enable_model_cpu_offload()
        _MODELS["svd"] = pipe
    return _MODELS["svd"]


def _ltx_video() -> Any:
    if "ltx_video" not in _MODELS:
        import torch
        from diffusers import LTXImageToVideoPipeline

        cuda = _device() == "cuda"
        pipe = LTXImageToVideoPipeline.from_pretrained(
            "Lightricks/LTX-Video",
            torch_dtype=torch.bfloat16 if cuda else torch.float32,
        )
        if cuda:
            pipe.enable_model_cpu_offload()
        _MODELS["ltx_video"] = pipe
    return _MODELS["ltx_video"]


def task_gen_video(raw: bytes, params: dict[str, str]) -> tuple[bytes, str]:
    import torch
    from diffusers.utils import export_to_video

    if _tasks_available()["gen-video"] != "ok":
        raise TaskError(501, _tasks_available()["gen-video"])
    model = (params.get("model") or "ltx").strip().lower()
    if model not in ("ltx", "svd"):
        raise TaskError(400, "model: ltx или svd")
    profile = (params.get("profile") or "draft").strip().lower()
    if profile not in ("draft", "cinema"):
        raise TaskError(400, "profile: draft или cinema")
    if profile == "cinema":
        raise TaskError(
            409,
            "cinema refused: LTX 768x512 and SVD 1024x576 are not native 1920x1080; "
            "run scripts/cinema_preflight.py before any paid render",
        )

    img = _open_image(raw)
    seed = _int_param(params, "seed", 42, 0, 2**31 - 1)

    if model == "svd":
        if not (os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN")):
            raise TaskError(501, "для model=svd нужен HF_TOKEN и принятая лицензия stable-video-diffusion-img2vid-xt")
        frames_n = _int_param(params, "frames", 14, 8, 25)
        fps = _int_param(params, "fps", 7, 4, 12)
        w, h = (1024, 576) if img.width >= img.height else (576, 1024)
        img = img.resize((w, h))
        frames = _svd()(
            img,
            decode_chunk_size=2,
            num_frames=frames_n,
            motion_bucket_id=_int_param(params, "motion", 127, 1, 255),
            noise_aug_strength=0.02,
            generator=torch.manual_seed(seed),
        ).frames[0]
        _STATE["model"] = "SVD-XT"
    else:
        # LTX-Video decodes 8n+1 frames; other counts are silently truncated by the VAE.
        frames_n = (_int_param(params, "frames", 49, 9, 121) - 1) // 8 * 8 + 1
        fps = _int_param(params, "fps", 24, 8, 30)
        steps = _int_param(params, "steps", 30, 8, 50)
        prompt = " ".join(str(params.get("prompt") or "smooth cinematic camera motion, high detail").split())
        w, h = (768, 512) if img.width >= img.height else (512, 768)
        img = img.resize((w, h))
        frames = _ltx_video()(
            image=img,
            prompt=prompt,
            negative_prompt="worst quality, inconsistent motion, blurry, jittery, distorted",
            width=w,
            height=h,
            num_frames=frames_n,
            num_inference_steps=steps,
            generator=torch.Generator("cpu").manual_seed(seed),
        ).frames[0]
        _STATE["model"] = "LTX-Video"

    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "clip.mp4"
        export_to_video(frames, str(out), fps=fps)
        return out.read_bytes(), "video/mp4"


GEN2D_SIZES = {"16:9": (1024, 576), "9:16": (576, 1024), "1:1": (768, 768)}


def _int_param(params: dict[str, str], key: str, default: int, lo: int, hi: int) -> int:
    raw = params.get(key)
    if raw in (None, ""):
        return default
    try:
        val = int(raw)
    except ValueError as exc:
        raise TaskError(400, f"{key}: нужно целое число") from exc
    if not lo <= val <= hi:
        raise TaskError(400, f"{key}: от {lo} до {hi}")
    return val


def _flux_schnell() -> Any:
    if "flux_schnell" not in _MODELS:
        import torch
        from diffusers import FluxPipeline

        cuda = _device() == "cuda"
        pipe = FluxPipeline.from_pretrained(
            "black-forest-labs/FLUX.1-schnell",
            torch_dtype=torch.bfloat16 if cuda else torch.float32,
        )
        if cuda:
            pipe.enable_model_cpu_offload()
        _MODELS["flux_schnell"] = pipe
    return _MODELS["flux_schnell"]


def _sdxl_turbo() -> Any:
    if "sdxl_turbo" not in _MODELS:
        import torch
        from diffusers import AutoPipelineForText2Image

        cuda = _device() == "cuda"
        pipe = AutoPipelineForText2Image.from_pretrained(
            "stabilityai/sdxl-turbo", torch_dtype=torch.float16 if cuda else torch.float32, variant="fp16" if cuda else None)
        if cuda:
            pipe.enable_model_cpu_offload()
        _MODELS["sdxl_turbo"] = pipe
    return _MODELS["sdxl_turbo"]


def task_gen_2d(raw: bytes, params: dict[str, str]) -> tuple[bytes, str]:
    import json

    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise TaskError(400, 'тело запроса: JSON {"prompt": "..."}') from exc
    prompt = " ".join(str(body.get("prompt") or "").split()) if isinstance(body, dict) else ""
    if not 3 <= len(prompt) <= 1000:
        raise TaskError(400, "описание картинки: от 3 до 1000 символов")
    aspect = params.get("aspect") or "16:9"
    if aspect not in GEN2D_SIZES:
        raise TaskError(400, "aspect: 16:9, 9:16 или 1:1")
    model = (params.get("model") or (body.get("model") if isinstance(body, dict) else None) or "auto").strip().lower()
    if model not in ("auto", "flux", "sdxl"):
        raise TaskError(400, "model: auto, flux или sdxl")
    has_hf = bool((os.environ.get("HF_TOKEN") or os.environ.get("HUGGING_FACE_HUB_TOKEN") or "").strip())
    if model == "auto":
        model = "flux" if has_hf else "sdxl"
    elif model == "flux" and not has_hf:
        raise TaskError(501, "для FLUX.1-schnell нужен HF_TOKEN и принятая лицензия на huggingface.co/black-forest-labs/FLUX.1-schnell (или ?model=sdxl)")
    w, h = GEN2D_SIZES[aspect]
    steps = _int_param(params, "steps", 4, 1, 4)
    seed = _int_param(params, "seed", 0, 0, 2**31 - 1)
    import torch

    gen = torch.Generator("cpu").manual_seed(seed)
    if model == "sdxl":
        img = _sdxl_turbo()(prompt=prompt, width=w, height=h, num_inference_steps=steps, guidance_scale=0.0,
                            generator=gen).images[0]
        _STATE["model"] = "SDXL-Turbo"
    else:
        img = _flux_schnell()(prompt=prompt, width=w, height=h, num_inference_steps=steps, guidance_scale=0.0,
                              max_sequence_length=256, generator=gen).images[0]
        _STATE["model"] = "FLUX.1-schnell"
    return _png(img), "image/png"


TASKS = {"remove-bg": task_remove_bg, "upscale": task_upscale, "image-to-3d": task_image_to_3d, "gen-video": task_gen_video,
         "gen-2d": task_gen_2d}


@app.post("/task/{name}")
async def run_task(name: str, request: Request) -> Response:
    if not _authorized(request):
        return JSONResponse({"error": "неверный токен воркера"}, status_code=401)
    fn = TASKS.get(name)
    if fn is None:
        return JSONResponse({"error": f"нет задачи {name}"}, status_code=404)
    raw = await request.body()
    if not raw or len(raw) > MAX_BODY:
        return JSONResponse({"error": "пустой файл или больше 30 МБ"}, status_code=413)
    if not _GPU_LOCK.acquire(blocking=False):
        return JSONResponse({"status": "BUSY", "error": f"воркер занят задачей {_STATE['task']}"}, status_code=503)
    _STATE.update(task=name, since=time.time(), model="")
    try:
        data, ctype = await run_in_threadpool(fn, raw, dict(request.query_params))
        _STATE["done"] += 1
        headers = {"X-Worker-Seconds": f"{time.time() - _STATE['since']:.1f}"}
        if _STATE["model"]:
            headers["X-Worker-Model"] = str(_STATE["model"])
        if name == "gen-video":
            headers["X-Worker-Profile"] = "draft"
        return Response(content=data, media_type=ctype, headers=headers)
    except TaskError as exc:
        _STATE["failed"] += 1
        return JSONResponse({"error": str(exc)}, status_code=exc.status)
    except Exception as exc:
        _STATE["failed"] += 1
        return JSONResponse({"error": f"{type(exc).__name__}: {exc}"[:600]}, status_code=500)
    finally:
        _STATE["task"] = ""
        _GPU_LOCK.release()
        if _device() == "cuda":
            import torch

            torch.cuda.empty_cache()
