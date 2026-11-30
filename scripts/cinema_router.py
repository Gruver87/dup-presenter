"""Unified Multi-Provider AI Video/Image Router for DUP Presenter (fail-closed).

Routes image/video generation across:
- ``comfyui``: local loopback ComfyUI server (127.0.0.1:8188, $0, zero egress).
- ``runway``: Runway Dev API (via ``cinema_api`` with strict daily credit budget).
- ``kling`` / ``luma`` / ``veo``: cloud provider adapters sharing the same daily credit budget
  and fail-closed egress/key checks (refused immediately when API keys are not configured).
- ``auto``: prefers reachable local ``comfyui`` ($0, offline), else configured ``runway``.
  Never silently falls back from an explicitly requested provider to another.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from cinema_api import (
    CinemaApiError,
    budget_status,
    configured_provider as runway_configured,
    generate_image_runway,
    generate_video_runway,
)
from comfyui_adapter import ComfyUIError, probe_comfyui, queue_workflow

SUPPORTED_PROVIDERS = ("comfyui", "runway", "kling", "luma", "veo")

CLOUD_ADAPTER_SPECS: dict[str, dict[str, str]] = {
    "runway": {"env_var": "RUNWAYML_API_SECRET", "endpoint": "https://api.dev.runwayml.com/v1"},
    "kling": {"env_var": "KLING_API_KEY", "endpoint": "https://api.klingai.com/v1"},
    "luma": {"env_var": "LUMA_API_KEY", "endpoint": "https://api.lumalabs.ai/dream-machine/v1"},
    "veo": {"env_var": "VEO_API_KEY", "endpoint": "https://generativelanguage.googleapis.com/v1beta"},
}


class CinemaRouterError(RuntimeError):
    """Raised when AI media routing fails closed."""


def default_comfyui_t2i_workflow(
    prompt: str,
    *,
    width: int = 1280,
    height: int = 720,
    seed: int = 42,
    ckpt_name: str = "sd_xl_base_1.0.safetensors",
) -> dict[str, Any]:
    """Minimal deterministic ComfyUI API workflow graph for local text-to-image."""
    clean = " ".join(str(prompt or "").split()).strip()
    if not clean:
        raise CinemaRouterError("Prompt must be non-empty for ComfyUI workflow")
    return {
        "3": {
            "class_type": "KSampler",
            "inputs": {
                "seed": int(seed),
                "steps": 24,
                "cfg": 6.5,
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["4", 0],
                "positive": ["6", 0],
                "negative": ["7", 0],
                "latent_image": ["5", 0],
            },
        },
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt_name}},
        "5": {"class_type": "EmptyLatentImage", "inputs": {"width": int(width), "height": int(height), "batch_size": 1}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": clean, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "blurry, text, watermark, logo", "clip": ["4", 1]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "dup_presenter", "images": ["8", 0]}},
    }


def _comfy_is_online(comfy: dict[str, Any]) -> bool:
    return bool(comfy.get("available") or comfy.get("reachable"))


def router_status() -> dict[str, Any]:
    """Report honest readiness for every registered local and cloud AI media provider."""
    comfy = probe_comfyui()
    comfy_up = _comfy_is_online(comfy)
    providers: dict[str, dict[str, Any]] = {
        "comfyui": {
            "tier": "local",
            "configured": comfy_up,
            "reachable": comfy_up,
            "url": comfy.get("url"),
            "cost": "$0 (loopback)",
            "error": None if comfy_up else (comfy.get("reason") or comfy.get("error")),
        }
    }
    for name, spec in CLOUD_ADAPTER_SPECS.items():
        env_var = spec["env_var"]
        has_key = bool(os.environ.get(env_var, "").strip())
        providers[name] = {
            "tier": "cloud",
            "configured": has_key,
            "env_var": env_var,
            "endpoint": spec["endpoint"],
            "implemented": name == "runway",
        }
    active = "comfyui" if providers["comfyui"]["reachable"] else (runway_configured() or None)
    return {
        "ok": True,
        "default_provider": active,
        "providers": providers,
        "budget": budget_status(),
    }


def route_generate(
    provider: str,
    kind: str,
    *,
    prompt: str,
    out_path: Path,
    ratio: str = "1280:720",
    model: str = "",
    duration: int = 5,
    image_path: Path | None = None,
    workflow: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Dispatch media generation to the selected provider (fail-closed, zero silent fallback)."""
    prov = (provider or "auto").strip().lower()
    want_kind = (kind or "image").strip().lower()
    if want_kind not in {"image", "video"}:
        raise CinemaRouterError(f"Unsupported kind {kind!r}; expected 'image' or 'video'")

    if prov == "auto":
        comfy = probe_comfyui()
        if _comfy_is_online(comfy) and want_kind == "image":
            prov = "comfyui"
        elif runway_configured():
            prov = "runway"
        else:
            raise CinemaRouterError(
                "No AI media provider ready: local ComfyUI (127.0.0.1:8188) is offline and RUNWAYML_API_SECRET is not set"
            )

    if prov not in SUPPORTED_PROVIDERS:
        raise CinemaRouterError(f"Unknown AI provider {provider!r}; supported: {list(SUPPORTED_PROVIDERS)}")

    if prov == "comfyui":
        wf = workflow if isinstance(workflow, dict) and workflow else default_comfyui_t2i_workflow(prompt)
        try:
            res = queue_workflow(wf, out_dir=out_path.parent)
        except ComfyUIError as exc:
            raise CinemaRouterError(f"ComfyUI generation failed: {exc}") from exc
        return {"ok": True, "provider": "comfyui", "kind": want_kind, **res}

    if prov == "runway":
        try:
            if want_kind == "image":
                return generate_image_runway(
                    prompt, out_path=out_path, ratio=ratio, model=model or "gen4_image",
                )
            if image_path is None:
                raise CinemaRouterError("image_path is required for Runway video generation")
            return generate_video_runway(
                image_path, prompt, out_path=out_path, duration=duration, ratio=ratio, model=model or "gen4_turbo",
            )
        except CinemaApiError as exc:
            raise CinemaRouterError(str(exc)) from exc

    # Cloud adapters (kling / luma / veo): fail closed on missing key or unconfigured transport
    spec = CLOUD_ADAPTER_SPECS[prov]
    env_var = spec["env_var"]
    if not os.environ.get(env_var, "").strip():
        raise CinemaRouterError(
            f"Provider {prov!r} is not configured: set {env_var} in environment (daily budget guard applies)"
        )
    raise CinemaRouterError(
        f"Provider {prov!r} HTTP transport requires live vendor API verification before enabling egress to {spec['endpoint']}"
    )
