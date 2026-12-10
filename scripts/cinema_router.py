"""Unified Multi-Provider AI Video/Image Router for DUP Presenter (fail-closed).

Routes image/video generation across:
- ``comfyui``: local loopback ComfyUI server (127.0.0.1:8188, $0, zero egress).
- ``runway``: Runway Dev API (via ``cinema_api`` with strict daily credit budget).
- ``fal``: Fal.ai Queue API (native 1080p I2V + First-Last Frame models: Kling 2.1 Pro,
  Wan I2V, Veo 3) sharing the daily credit budget and secret egress guard.
- ``kling`` / ``luma`` / ``veo``: direct native 1080p cloud I2V + First-Last Frame adapters
  sharing the same daily credit budget and fail-closed key/egress checks.
- ``auto``: prefers reachable local ``comfyui`` ($0, offline) for images, else configured
  ``runway`` or ``fal``. Never silently falls back from an explicitly requested provider.

Also enforces two production discipline policies:
- **80/20 Previs-First Planner** (`plan_previs_then_hero`): drafts all shots at 720p first
  and refuses bulk 1080p hero generation unless explicit ``approved_shot_ids`` are supplied.
- **CPU Blender Guard** (`validate_local_blender_job`): restricts local CPU-only Blender jobs
  to hero stills, <=60f logo stings, or Workbench/EEVEE camera guides for cloud I2V control.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from cinema_api import (
    BudgetKeepReservation,
    CinemaApiError,
    _download_file,
    _encode_image_data_uri,
    _with_budget,
    budget_status,
    configured_provider as runway_configured,
    generate_image_runway,
    generate_video_runway,
)
from vendor_schema import is_verified_live, vendor_schema_status  # noqa: E402
from comfyui_adapter import ComfyUIError, probe_comfyui, queue_workflow
from secret_guard import (
    SecretLeakError,
    assert_no_secrets_in_text,
    install_egress_guard,
    redact_secrets,
)

install_egress_guard()

ROOT = Path(__file__).resolve().parent.parent
SUPPORTED_PROVIDERS = ("comfyui", "runway", "fal", "kling", "luma", "veo")

CLOUD_ADAPTER_SPECS: dict[str, dict[str, Any]] = {
    "runway": {
        "env_var": "RUNWAYML_API_SECRET",
        "endpoint": "https://api.dev.runwayml.com/v1",
        "supports_1080p": False,
        "supports_first_last_frame": False,
        "supports_mid_keyframes": False,
        "supports_native_audio": False,
        "max_take_sec": 10,
        "default_video_model": "gen4_turbo",
    },
    "fal": {
        "env_var": "FAL_KEY",
        "endpoint": "https://queue.fal.run",
        "supports_1080p": True,
        # FLF = fal-ai/wan/v2.7/image-to-video + end_image_url (NOT fal-ai/wan-i2v).
        # Advertised only when docs/evidence/vendor_schema/fal_previs_tail_frame.json is verified_live.
        "supports_first_last_frame": True,
        "supports_mid_keyframes": False,
        "supports_native_audio": False,
        "max_take_sec": 15,
        "default_video_model": "fal-ai/kling-video/v2.1/pro/image-to-video",
        # wan-i2v retired on fal (HTTP 404 Application not found) — use Wan 2.7 I2V for previs.
        "previs_video_model": "fal-ai/wan/v2.7/image-to-video",
        "flf_video_model": "fal-ai/wan/v2.7/image-to-video",
        "flf_evidence_feature": "fal_previs_tail_frame",
    },
    "kling": {
        "env_var": "KLING_API_KEY",
        "endpoint": "https://api.klingai.com/v1",
        "supports_1080p": True,
        "supports_first_last_frame": True,
        # Mid-keyframes: image2video payload today only sends image + optional image_tail.
        # Do NOT advertise supports_mid_keyframes until a lab wires a verified mid field
        # (pack kling_mid_keyframes) — otherwise oneshot would report mid_keyframes>0 while
        # the vendor never received mids (dishonest green).
        "supports_mid_keyframes": False,
        "supports_native_audio": True,
        "max_take_sec": 30,
        "default_video_model": "kling-v2-1",
        "native_audio_evidence_feature": "kling_native_audio",
        "mid_evidence_feature": "kling_mid_keyframes",
    },
    "luma": {
        "env_var": "LUMA_API_KEY",
        "endpoint": "https://api.lumalabs.ai/dream-machine/v1",
        "supports_1080p": True,
        "supports_first_last_frame": True,
        "supports_mid_keyframes": True,
        "supports_native_audio": False,
        "max_take_sec": 20,
        "default_video_model": "ray-2",
        "mid_evidence_feature": "luma_mid_keyframes",
    },
    "veo": {
        "env_var": "VEO_API_KEY",
        "endpoint": "https://generativelanguage.googleapis.com/v1beta",
        "supports_1080p": True,
        "supports_first_last_frame": True,
        "supports_mid_keyframes": False,
        "supports_native_audio": True,
        "max_take_sec": 8,
        "default_video_model": "veo-3.0-generate-preview",
        "flf_evidence_feature": "veo_last_frame",
        "download_evidence_feature": "veo_download_auth",
    },
}

# Conservative per-second credit estimates (1 credit = $0.01) for daily budget reservation.
PROVIDER_CREDITS_PER_SEC: dict[str, dict[str, int]] = {
    "runway": {"previs": 5, "hero": 5},
    "fal": {"previs": 4, "hero": 10},
    "kling": {"previs": 5, "hero": 10},
    "luma": {"previs": 6, "hero": 12},
    "veo": {"previs": 12, "hero": 20},
}

DEFAULT_HTTP_TIMEOUT_SEC = 30.0
DEFAULT_POLL_TIMEOUT_SEC = 300.0
DEFAULT_POLL_INTERVAL_SEC = 4.0

ALLOWED_BLENDER_ROLES: frozenset[str] = frozenset({"hero_still", "logo_sting", "camera_guide"})
FAST_CAMERA_GUIDE_ENGINES: frozenset[str] = frozenset(
    {"BLENDER_WORKBENCH", "BLENDER_EEVEE_NEXT", "BLENDER_EEVEE"}
)


class CinemaRouterError(RuntimeError):
    """Raised when AI media routing or policy guard fails closed."""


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


def _provider_has_key(provider: str) -> bool:
    spec = CLOUD_ADAPTER_SPECS.get(provider)
    if not spec:
        return False
    return bool(os.environ.get(str(spec["env_var"]), "").strip())


def _require_provider_key(provider: str) -> str:
    spec = CLOUD_ADAPTER_SPECS[provider]
    env_var = str(spec["env_var"])
    key = os.environ.get(env_var, "").strip().strip("\ufeff")
    if not key:
        # Windows Credential Manager (DUP-Presenter/<NAME>) — same path as console_system.
        try:
            from credstore import CredStoreError, get_secret

            key = (get_secret(env_var) or "").strip().strip("\ufeff")
            if key:
                os.environ[env_var] = key
        except CredStoreError:
            key = ""
    # Operators sometimes paste "Key …" / "Bearer …" into the env var.
    for prefix in ("Key ", "KEY ", "Bearer ", "BEARER "):
        if key.startswith(prefix):
            key = key[len(prefix) :].strip()
    if not key:
        raise CinemaRouterError(
            f"Provider {provider!r} is not configured: set {env_var} in environment "
            f"or Windows Credential Manager DUP-Presenter/{env_var} (daily budget guard applies)"
        )
    # HTTP Authorization header values must be latin-1; non-ASCII → urllib UnicodeEncodeError.
    if not key.isascii():
        raise CinemaRouterError(
            f"{env_var} contains non-ASCII characters (cannot build Authorization header). "
            f"Re-set a clean API key in the Windows User environment (no Cyrillic quotes/spaces/BOM)."
        )
    return key


def _http_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    payload: dict[str, Any] | None = None,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SEC,
) -> dict[str, Any]:
    if not str(url).startswith("https://"):
        raise CinemaRouterError(f"Refusing non-HTTPS cloud endpoint: {url!r}")
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = redact_secrets(exc.read().decode("utf-8", errors="replace")[:300])
        raise CinemaRouterError(f"Cloud API HTTP {exc.code}: {detail}") from exc
    except SecretLeakError:
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise CinemaRouterError(f"Cloud API request failed: {redact_secrets(str(exc))}") from exc
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CinemaRouterError(f"Cloud API returned invalid JSON: {exc}") from exc
    if not isinstance(parsed, dict):
        raise CinemaRouterError("Cloud API returned non-object JSON payload")
    return parsed


def _estimate_video_credits(provider: str, duration: int, *, tier: str = "hero") -> int:
    rates = PROVIDER_CREDITS_PER_SEC.get(provider)
    if not rates:
        raise CinemaRouterError(f"No credit schedule registered for provider {provider!r}")
    per_sec = int(rates.get(tier, rates["hero"]))
    return max(1, int(duration)) * per_sec


def _extract_media_url(obj: Any) -> str | None:
    """Recursively find an HTTPS media URL in common cloud I2V JSON responses."""
    if isinstance(obj, str) and obj.startswith("https://"):
        return obj
    if isinstance(obj, dict):
        for key in ("url", "video_url", "uri", "mp4_url"):
            val = obj.get(key)
            if isinstance(val, str) and val.startswith("https://"):
                return val
        for key in ("video", "assets", "output", "outputs", "videos", "data", "response", "generatedVideos"):
            if key in obj:
                found = _extract_media_url(obj[key])
                if found:
                    return found
    if isinstance(obj, list):
        for item in obj:
            found = _extract_media_url(item)
            if found:
                return found
    return None


def _generate_video_fal(
    *,
    prompt: str,
    out_path: Path,
    image_path: Path,
    end_image_path: Path | None,
    duration: int,
    ratio: str,
    model: str,
    tier: str,
    mid_image_paths: list[Path] | None = None,
    poll_timeout_sec: float = DEFAULT_POLL_TIMEOUT_SEC,
    poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC,
    schema_lab: bool = False,
) -> dict[str, Any]:
    api_key = _require_provider_key("fal")
    assert_no_secrets_in_text(prompt, context="fal.prompt")
    if mid_image_paths:
        raise CinemaRouterError(
            "Fal adapter does not support mid-keyframes in this repo; use provider=luma "
            "or omit mid_image_paths (start+end FLF only)"
        )
    fal_spec = CLOUD_ADAPTER_SPECS["fal"]
    flf_verified = is_verified_live("fal_previs_tail_frame")
    flf_requested = end_image_path is not None
    # schema_lab=True is only for vendor_schema_lab_fal_tail (chicken/egg: first live FLF).
    if flf_requested and not flf_verified and not schema_lab:
        raise CinemaRouterError(
            "Fal FLF (end_image_url on fal-ai/wan/v2.7/image-to-video) is unverified_schema until "
            "docs/evidence/vendor_schema/fal_previs_tail_frame.json has verified_live=true; "
            "omit end_image_path or use luma/kling/veo "
            "(or scripts/vendor_schema_lab_fal_tail.py --live)"
        )
    # Tier selects start-only models; FLF forces wan/v2.7 (public schema: end_image_url — not wan-i2v).
    if flf_requested:
        endpoint_model = str(model or fal_spec["flf_video_model"]).strip().lstrip("/")
        resolution = "720p" if tier == "previs" else "1080p"
    else:
        tier_default = str(fal_spec["previs_video_model"]) if tier == "previs" else str(fal_spec["default_video_model"])
        endpoint_model = (model or tier_default).strip().lstrip("/")
        resolution = "720p" if tier == "previs" else "1080p"
    if not endpoint_model.startswith("fal-ai/"):
        raise CinemaRouterError(f"Unsupported Fal model path {endpoint_model!r}; expected 'fal-ai/...'")
    if flf_requested and "wan-i2v" in endpoint_model and "v2.7" not in endpoint_model:
        raise CinemaRouterError(
            f"Fal FLF refuses model {endpoint_model!r}: fal-ai/wan-i2v has no end/tail frame field; "
            f"use {fal_spec['flf_video_model']!r} with end_image_url"
        )
    url = f"https://queue.fal.run/{endpoint_model}"
    # Wan 2.7 DurationEnum is int seconds; legacy wan-i2v used string — retired.
    use_int_duration = "wan/v2." in endpoint_model or flf_requested or endpoint_model.endswith("/image-to-video")
    duration_val: int | str = int(duration) if use_int_duration else str(int(duration))
    payload: dict[str, Any] = {
        "prompt": prompt,
        "image_url": _encode_image_data_uri(image_path),
        "duration": duration_val,
        "resolution": resolution,
    }
    # wan/v2.7 uses image aspect; older kling fal paths may still want aspect_ratio
    if "kling" in endpoint_model and not flf_requested:
        payload["aspect_ratio"] = "16:9" if ratio in ("1920:1080", "1280:720", "16:9") else ratio
    if end_image_path is not None:
        payload["end_image_url"] = _encode_image_data_uri(end_image_path)

    headers = {
        "Authorization": f"Key {api_key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "DUP-Presenter/1.4",
    }
    cost = _estimate_video_credits("fal", duration, tier=tier)

    def _run() -> dict[str, Any]:
        queued = _http_json("POST", url, headers=headers, payload=payload)
        status_url = str(queued.get("status_url") or "")
        response_url = str(queued.get("response_url") or "")
        if not status_url.startswith("https://queue.fal.run/") or not response_url.startswith("https://queue.fal.run/"):
            raise CinemaRouterError(f"Fal queue returned untrusted polling URLs: {queued}")
        task_id = str(queued.get("request_id") or queued.get("id") or "")
        deadline = time.monotonic() + max(5.0, float(poll_timeout_sec))
        while time.monotonic() < deadline:
            st = _http_json("GET", status_url, headers=headers)
            state = str(st.get("status") or "").upper()
            if state == "COMPLETED":
                final = _http_json("GET", response_url, headers=headers)
                media_url = _extract_media_url(final)
                if not media_url:
                    raise CinemaRouterError("Fal response completed without an HTTPS video URL")
                _download_file(media_url, out_path)
                return {
                    "ok": True,
                    "provider": "fal",
                    "kind": "video",
                    "model": endpoint_model,
                    "tier": tier,
                    "first_last_frame": bool(flf_requested),
                    "schema_verified_live": True if (flf_requested and (flf_verified or schema_lab)) else (
                        flf_verified if flf_requested else None
                    ),
                    "schema_lab": bool(schema_lab) if flf_requested else False,
                    "mid_keyframes": 0,
                    "task_id": task_id,
                    "out_path": str(out_path),
                    "credits": cost,
                    "native_audio_claimed": False,
                }
            if state in {"FAILED", "CANCELLED", "CANCELED"}:
                raise CinemaRouterError(f"Fal task failed: {st.get('error') or state}")
            time.sleep(poll_interval_sec)
        raise BudgetKeepReservation(
            f"Fal task timed out after {poll_timeout_sec:.0f}s (reservation kept — task may still bill)",
            task_id=task_id,
            provider="fal",
        )

    return _with_budget(cost, {"provider": "fal", "model": endpoint_model, "duration": duration, "tier": tier}, _run)


def _generate_video_cloud_direct(
    provider: str,
    *,
    prompt: str,
    out_path: Path,
    image_path: Path,
    end_image_path: Path | None,
    duration: int,
    ratio: str,
    model: str,
    tier: str,
    mid_image_paths: list[Path] | None = None,
    poll_timeout_sec: float = DEFAULT_POLL_TIMEOUT_SEC,
    poll_interval_sec: float = DEFAULT_POLL_INTERVAL_SEC,
) -> dict[str, Any]:
    """Direct native 1080p I2V + First-Last Frame (+ Luma mid-keyframes) for kling / luma / veo."""
    api_key = _require_provider_key(provider)
    assert_no_secrets_in_text(prompt, context=f"{provider}.prompt")
    spec = CLOUD_ADAPTER_SPECS[provider]
    base = str(spec["endpoint"]).rstrip("/")
    use_model = (model or str(spec["default_video_model"])).strip()
    cost = _estimate_video_credits(provider, duration, tier=tier)
    resolution = "1080p" if (tier == "hero" or ratio == "1920:1080") else "720p"
    mids = [Path(p) for p in (mid_image_paths or []) if p is not None]
    for mp in mids:
        if not mp.is_file():
            raise CinemaRouterError(f"mid keyframe missing: {mp}")
    if mids and not spec.get("supports_mid_keyframes"):
        if provider == "kling":
            raise CinemaRouterError(
                "provider 'kling' mid-keyframes are not wired on image2video (only image + "
                "image_tail today). Refuse silent mid drop — omit mid_image_paths, use "
                "provider=luma when mid pack is live, or wait for kling_mid_keyframes lab + wiring"
            )
        raise CinemaRouterError(
            f"provider {provider!r} does not support mid-keyframes in this adapter; use luma "
            f"or omit mid_image_paths"
        )
    mid_feature = str(spec.get("mid_evidence_feature") or "")
    if mids and mid_feature and not is_verified_live(mid_feature):
        raise CinemaRouterError(
            f"provider {provider!r} mid-keyframes require verified_live evidence "
            f"({mid_feature}); omit mid_image_paths or write the evidence pack"
        )
    flf_feature = str(spec.get("flf_evidence_feature") or "")
    if end_image_path is not None and flf_feature and not is_verified_live(flf_feature):
        raise CinemaRouterError(
            f"provider {provider!r} FLF/last-frame requires verified_live evidence "
            f"({flf_feature}); omit end_image_path or write the evidence pack"
        )
    max_take = int(spec.get("max_take_sec") or 10)
    if int(duration) > max_take:
        raise CinemaRouterError(
            f"provider {provider!r} max take is {max_take}s, got duration={duration}"
        )

    if provider == "kling":
        submit_url = f"{base}/videos/image2video"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        payload: dict[str, Any] = {
            "model_name": use_model,
            "mode": "pro" if resolution == "1080p" else "std",
            "duration": str(int(duration)),
            "prompt": prompt,
            "image": _encode_image_data_uri(image_path),
        }
        if end_image_path is not None:
            payload["image_tail"] = _encode_image_data_uri(end_image_path)
    elif provider == "luma":
        submit_url = f"{base}/generations"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        # Ordered keyframes: frame0=start, frame1..N=mids, last=end (FLF + optional mids).
        keyframes: dict[str, Any] = {"frame0": {"type": "image", "url": _encode_image_data_uri(image_path)}}
        idx = 1
        for mid in mids[:14]:  # leave room for end frame under ~16-keyframe budgets
            keyframes[f"frame{idx}"] = {"type": "image", "url": _encode_image_data_uri(mid)}
            idx += 1
        if end_image_path is not None:
            keyframes[f"frame{idx}"] = {"type": "image", "url": _encode_image_data_uri(end_image_path)}
        payload = {
            "model": use_model,
            "prompt": prompt,
            "resolution": resolution,
            "duration": f"{int(duration)}s",
            "aspect_ratio": "16:9",
            "keyframes": keyframes,
        }
    elif provider == "veo":
        submit_url = f"{base}/models/{use_model}:predictLongRunning"
        headers = {
            "x-goog-api-key": api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        instance: dict[str, Any] = {
            "prompt": prompt,
            "image": {"bytesBase64Encoded": _encode_image_data_uri(image_path).split(",", 1)[-1]},
        }
        if end_image_path is not None:
            instance["lastFrame"] = {"bytesBase64Encoded": _encode_image_data_uri(end_image_path).split(",", 1)[-1]}
        payload = {
            "instances": [instance],
            "parameters": {"aspectRatio": "16:9", "resolution": resolution, "durationSeconds": int(duration)},
        }
    else:
        raise CinemaRouterError(f"Unsupported direct cloud provider: {provider!r}")

    def _run() -> dict[str, Any]:
        created = _http_json("POST", submit_url, headers=headers, payload=payload)
        task_id = (
            created.get("id")
            or created.get("name")
            or (created.get("data") or {}).get("task_id")
            or ""
        )
        if not task_id:
            raise CinemaRouterError(f"{provider} did not return a task/operation id")
        if provider == "kling":
            poll_url = f"{base}/videos/image2video/{task_id}"
        elif provider == "luma":
            poll_url = f"{base}/generations/{task_id}"
        else:
            poll_url = f"{base}/{str(task_id).lstrip('/')}"

        deadline = time.monotonic() + max(5.0, float(poll_timeout_sec))
        while time.monotonic() < deadline:
            st = _http_json("GET", poll_url, headers=headers)
            state_raw = (
                st.get("state")
                or st.get("status")
                or (st.get("data") or {}).get("task_status")
                or ("SUCCEEDED" if st.get("done") is True else "PENDING")
            )
            state = str(state_raw).upper()
            if state in {"SUCCEEDED", "COMPLETED", "SUCCESS"}:
                media_url = _extract_media_url(st)
                if not media_url:
                    raise CinemaRouterError(f"{provider} task {task_id} succeeded without an HTTPS video URL")
                _download_file(media_url, out_path)
                native_claimed = bool(spec.get("supports_native_audio"))
                audio_feat = str(spec.get("native_audio_evidence_feature") or "")
                if native_claimed and audio_feat and not is_verified_live(audio_feat):
                    native_claimed = False
                return {
                    "ok": True,
                    "provider": provider,
                    "kind": "video",
                    "model": use_model,
                    "tier": tier,
                    "resolution": resolution,
                    "first_last_frame": end_image_path is not None,
                    "mid_keyframes": len(mids),
                    "schema_verified_live": {
                        "flf": (not flf_feature) or is_verified_live(flf_feature),
                        "mid": (not mids) or (not mid_feature) or is_verified_live(mid_feature),
                        "native_audio": (not audio_feat) or is_verified_live(audio_feat),
                    },
                    "task_id": str(task_id),
                    "out_path": str(out_path),
                    "credits": cost,
                    "native_audio_claimed": native_claimed,
                }
            if state in {"FAILED", "CANCELLED", "CANCELED", "ERROR"} or st.get("error"):
                raise CinemaRouterError(f"{provider} task {task_id} failed: {st.get('error') or st.get('failure_reason') or state}")
            time.sleep(poll_interval_sec)
        raise BudgetKeepReservation(
            f"{provider} task {task_id} timed out after {poll_timeout_sec:.0f}s "
            f"(reservation kept — task may still bill)",
            task_id=str(task_id),
            provider=provider,
        )

    return _with_budget(
        cost,
        {"provider": provider, "model": use_model, "duration": duration, "tier": tier, "resolution": resolution},
        _run,
    )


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
            "supports_1080p": True,
            "supports_first_last_frame": False,
            "error": None if comfy_up else (comfy.get("reason") or comfy.get("error")),
        }
    }
    schema = vendor_schema_status()
    for name, spec in CLOUD_ADAPTER_SPECS.items():
        env_var = str(spec["env_var"])
        has_key = bool(os.environ.get(env_var, "").strip())
        flf_feat = str(spec.get("flf_evidence_feature") or "")
        mid_feat = str(spec.get("mid_evidence_feature") or "")
        audio_feat = str(spec.get("native_audio_evidence_feature") or "")
        flf_ok = (not flf_feat) or is_verified_live(flf_feat)
        mid_ok = (not mid_feat) or is_verified_live(mid_feat)
        audio_ok = (not audio_feat) or is_verified_live(audio_feat)
        providers[name] = {
            "tier": "cloud",
            "configured": has_key,
            "env_var": env_var,
            "endpoint": spec["endpoint"],
            "supports_1080p": bool(spec.get("supports_1080p")),
            "supports_first_last_frame": bool(spec.get("supports_first_last_frame")) and flf_ok,
            "supports_mid_keyframes": bool(spec.get("supports_mid_keyframes")) and mid_ok,
            "supports_native_audio": bool(spec.get("supports_native_audio")) and audio_ok,
            "max_take_sec": int(spec.get("max_take_sec") or 10),
            "default_video_model": spec.get("default_video_model"),
            "implemented": True,
            "schema_verified_live": {
                "flf": flf_ok,
                "mid": mid_ok,
                "native_audio": audio_ok,
            },
            "honesty": (
                None
                if (flf_ok and mid_ok and audio_ok)
                else "some capabilities gated until docs/evidence/vendor_schema/* verified_live=true"
            ),
        }
    active: str | None = None
    if providers["comfyui"]["reachable"]:
        active = "comfyui"
    elif runway_configured():
        active = "runway"
    else:
        for cand in ("fal", "kling", "luma", "veo"):
            if providers[cand]["configured"]:
                active = cand
                break
    return {
        "ok": True,
        "default_provider": active,
        "providers": providers,
        "budget": budget_status(),
        "vendor_schema": schema,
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
    end_image_path: Path | None = None,
    mid_image_paths: list[Path] | None = None,
    tier: str = "previs",
    workflow: dict[str, Any] | None = None,
    schema_lab: bool = False,
) -> dict[str, Any]:
    """Dispatch media generation to the selected provider (fail-closed, zero silent fallback).

    ``schema_lab=True`` allows one Fal FLF call before ``verified_live`` (lab script only).
    """
    prov = (provider or "auto").strip().lower()
    want_kind = (kind or "image").strip().lower()
    if want_kind not in {"image", "video"}:
        raise CinemaRouterError(f"Unsupported kind {kind!r}; expected 'image' or 'video'")
    use_tier = (tier or "previs").strip().lower()
    if use_tier not in {"previs", "hero"}:
        raise CinemaRouterError(f"Unsupported tier {tier!r}; expected 'previs' or 'hero'")

    if prov == "auto":
        comfy = probe_comfyui()
        if _comfy_is_online(comfy) and want_kind == "image":
            prov = "comfyui"
        elif want_kind == "video" and use_tier == "hero":
            for cand in ("fal", "kling", "luma", "veo", "runway"):
                if _provider_has_key(cand):
                    prov = cand
                    break
            else:
                raise CinemaRouterError(
                    "No 1080p hero video provider ready: set FAL_KEY, KLING_API_KEY, LUMA_API_KEY, VEO_API_KEY, or RUNWAYML_API_SECRET"
                )
        elif runway_configured():
            prov = "runway"
        elif want_kind == "video" and _provider_has_key("fal"):
            prov = "fal"
        else:
            raise CinemaRouterError(
                "No AI media provider ready: local ComfyUI (127.0.0.1:8188) is offline and no cloud video/image API key is configured"
            )

    if prov not in SUPPORTED_PROVIDERS:
        raise CinemaRouterError(f"Unknown AI provider {provider!r}; supported: {list(SUPPORTED_PROVIDERS)}")

    if prov == "comfyui":
        if want_kind != "image":
            raise CinemaRouterError(
                "comfyui in cinema_router is text-to-image only; refuse kind='video' "
                "(no silent still→video mislabel)"
            )
        wf = workflow if isinstance(workflow, dict) and workflow else default_comfyui_t2i_workflow(prompt)
        try:
            res = queue_workflow(wf, dest_dir=out_path.parent)
        except ComfyUIError as exc:
            raise CinemaRouterError(f"ComfyUI generation failed: {exc}") from exc
        outputs = res.get("outputs") if isinstance(res, dict) else None
        if not isinstance(outputs, list) or not outputs:
            raise CinemaRouterError("ComfyUI finished without outputs")
        first = outputs[0]
        src_rel = str((first or {}).get("file") or "").strip()
        if not src_rel:
            raise CinemaRouterError("ComfyUI output missing file path")
        src = Path(src_rel)
        if not src.is_absolute():
            src = ROOT / src_rel
        if not src.is_file():
            raise CinemaRouterError(f"ComfyUI output missing on disk: {src}")
        out_path = Path(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        if src.resolve() != out_path.resolve():
            import shutil

            shutil.copy2(src, out_path)
        return {
            "ok": True,
            "provider": "comfyui",
            "kind": "image",
            "path": str(out_path),
            "prompt_id": res.get("prompt_id"),
            "outputs": outputs,
        }

    if prov == "runway":
        try:
            if want_kind == "image":
                return generate_image_runway(
                    prompt, out_path=out_path, ratio=ratio, model=model or "gen4_image",
                )
            if image_path is None:
                raise CinemaRouterError("image_path is required for Runway video generation")
            if end_image_path is not None:
                raise CinemaRouterError("Runway gen4_turbo does not support First-Last Frame end_image_path; use fal/kling/luma/veo")
            return generate_video_runway(
                image_path, prompt, out_path=out_path, duration=duration, ratio=ratio, model=model or "gen4_turbo",
            )
        except CinemaApiError as exc:
            raise CinemaRouterError(str(exc)) from exc

    # Native 1080p + First-Last Frame cloud video adapters (fal / kling / luma / veo)
    if want_kind != "video":
        raise CinemaRouterError(f"Provider {prov!r} in cinema_router is configured for video I2V; use comfyui/runway for still images")
    _require_provider_key(prov)
    if image_path is None:
        raise CinemaRouterError(f"image_path is required for {prov!r} image-to-video generation")
    try:
        if prov == "fal":
            return _generate_video_fal(
                prompt=prompt,
                out_path=out_path,
                image_path=image_path,
                end_image_path=end_image_path,
                duration=duration,
                ratio=ratio,
                model=model,
                tier=use_tier,
                mid_image_paths=mid_image_paths,
                schema_lab=bool(schema_lab),
            )
        return _generate_video_cloud_direct(
            prov,
            prompt=prompt,
            out_path=out_path,
            image_path=image_path,
            end_image_path=end_image_path,
            duration=duration,
            ratio=ratio,
            model=model,
            tier=use_tier,
            mid_image_paths=mid_image_paths,
        )
    except CinemaApiError as exc:
        raise CinemaRouterError(str(exc)) from exc


# ---------------------------------------------------------------------------
# 80/20 Previs-First Planner (720p drafts -> triage -> 1080p hero upgrade)
# ---------------------------------------------------------------------------

def plan_previs_then_hero(
    shots: list[dict[str, Any]],
    *,
    tier: str = "previs",
    approved_shot_ids: list[str] | set[str] | None = None,
    provider: str = "fal",
    max_budget_credits: int | None = None,
) -> dict[str, Any]:
    """Build a fail-closed 80/20 Previs-First or Hero 1080p generation plan.

    Invariants:
    - ``tier='previs'`` plans fast 720p drafts for every shot to validate camera motion
      and pacing before spending hero budget.
    - ``tier='hero'`` upgrades ONLY shots explicitly present in ``approved_shot_ids``
      (survivors after shot triage & editorial cut), refusing bulk unapproved 1080p spend.
    - Enforces ``max_budget_credits`` fail-closed before a single API call is issued.
    """
    use_tier = str(tier or "previs").strip().lower()
    if use_tier not in {"previs", "hero"}:
        raise CinemaRouterError(f"Invalid tier {tier!r}; expected 'previs' or 'hero'")
    prov = str(provider or "fal").strip().lower()
    if prov not in PROVIDER_CREDITS_PER_SEC:
        raise CinemaRouterError(f"Unsupported video provider {provider!r} for previs/hero planning")
    if not shots:
        raise CinemaRouterError("shots list must be non-empty")

    spec = CLOUD_ADAPTER_SPECS[prov]
    if use_tier == "hero" and not spec.get("supports_1080p"):
        raise CinemaRouterError(
            f"Provider {prov!r} does not support native 1080p hero tier; use fal, kling, luma, or veo"
        )

    approved_set: set[str] | None = None
    if use_tier == "hero":
        if not approved_shot_ids:
            raise CinemaRouterError(
                "Hero 1080p tier requires non-empty approved_shot_ids (run 720p previs + shot triage first)"
            )
        approved_set = {str(x).strip() for x in approved_shot_ids if str(x).strip()}
        if not approved_set:
            raise CinemaRouterError("approved_shot_ids contains no valid shot IDs")

    planned: list[dict[str, Any]] = []
    skipped: list[str] = []
    total_credits = 0

    for idx, shot in enumerate(shots):
        shot_id = str(shot.get("id") or f"shot_{idx:02d}").strip()
        if approved_set is not None and shot_id not in approved_set:
            skipped.append(shot_id)
            continue
        duration = max(3, min(10, int(round(float(shot.get("duration_sec", 5))))))
        has_end_frame = bool(shot.get("end_image_path"))
        if has_end_frame and not spec.get("supports_first_last_frame"):
            raise CinemaRouterError(f"Shot {shot_id!r} requests end_image_path but {prov!r} lacks First-Last Frame support")
        credits = _estimate_video_credits(prov, duration, tier=use_tier)
        total_credits += credits
        model_name = (
            str(spec.get("previs_video_model") or spec["default_video_model"])
            if use_tier == "previs"
            else str(spec["default_video_model"])
        )
        planned.append(
            {
                "id": shot_id,
                "provider": prov,
                "tier": use_tier,
                "resolution": "1920x1080" if use_tier == "hero" else "1280x720",
                "ratio": "1920:1080" if use_tier == "hero" else "1280:720",
                "model": model_name,
                "duration_sec": duration,
                "first_last_frame": has_end_frame,
                "estimated_credits": credits,
                "estimated_usd": round(credits * 0.01, 2),
            }
        )

    if not planned:
        raise CinemaRouterError("No shots matched approved_shot_ids; refusing empty hero plan")

    if max_budget_credits is not None and total_credits > int(max_budget_credits):
        raise CinemaRouterError(
            f"Planned {use_tier} cost ({total_credits} credits = ${total_credits * 0.01:.2f}) "
            f"exceeds max_budget_credits={int(max_budget_credits)}"
        )

    return {
        "ok": True,
        "tier": use_tier,
        "provider": prov,
        "planned_count": len(planned),
        "skipped_count": len(skipped),
        "skipped_shot_ids": skipped,
        "total_credits": total_credits,
        "total_usd": round(total_credits * 0.01, 2),
        "shots": planned,
    }


# ---------------------------------------------------------------------------
# Local CPU Blender Role Policy (spritz camera-guide / hero-still discipline)
# ---------------------------------------------------------------------------

def validate_local_blender_job(
    *,
    role: str,
    frames: int,
    engine: str = "CYCLES",
    has_cuda_gpu: bool = False,
    allow_slow_cpu_cycles: bool = False,
) -> dict[str, Any]:
    """Fail-closed guard preventing slow multi-hundred-frame CPU Cycles cinema renders.

    Allowed local roles on CPU-only machines:
      - ``hero_still``: single high-quality 3D keyframe (`frames == 1`) used as I2V anchor.
      - ``logo_sting``: short brand sting (`1 <= frames <= 60`).
      - ``camera_guide``: fast Workbench/EEVEE camera-motion guide (`1 <= frames <= 240`)
        for cloud I2V camera control (`spritz` pattern).
    """
    clean_role = str(role or "").strip().lower()
    if clean_role not in ALLOWED_BLENDER_ROLES:
        raise CinemaRouterError(
            f"Unsupported local Blender role {role!r}; allowed: {sorted(ALLOWED_BLENDER_ROLES)}"
        )
    frame_count = int(frames)
    if frame_count < 1:
        raise CinemaRouterError(f"Blender frame count must be >= 1, got {frame_count}")
    eng = str(engine or "CYCLES").strip().upper()

    if clean_role == "hero_still" and frame_count != 1:
        raise CinemaRouterError(f"hero_still role requires frames=1, got {frame_count}")
    if clean_role == "logo_sting" and frame_count > 60:
        raise CinemaRouterError(
            f"logo_sting role is capped at 60 frames on local workstation (got {frame_count})"
        )
    if clean_role == "camera_guide":
        if frame_count > 240:
            raise CinemaRouterError(f"camera_guide is capped at 240 frames (got {frame_count})")
        if eng not in FAST_CAMERA_GUIDE_ENGINES and not has_cuda_gpu and not allow_slow_cpu_cycles:
            raise CinemaRouterError(
                f"camera_guide on CPU-only hardware must use {sorted(FAST_CAMERA_GUIDE_ENGINES)}, not {eng!r}"
            )
    if eng == "CYCLES" and frame_count > 60 and not has_cuda_gpu and not allow_slow_cpu_cycles:
        raise CinemaRouterError(
            f"Refusing {frame_count}-frame CPU Cycles render without GPU; export hero_still or Workbench camera_guide for cloud I2V"
        )
    return {
        "ok": True,
        "role": clean_role,
        "frames": frame_count,
        "engine": eng,
        "gpu_accelerated": bool(has_cuda_gpu),
    }
