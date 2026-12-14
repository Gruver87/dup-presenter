#!/usr/bin/env python3
"""Pilot: Nexus depth + hero style via local ComfyUI (ControlNet Depth + IP-Adapter).

Requires ComfyUI at http://127.0.0.1:8188 with SD1.5 + depth CN + IP-Adapter weights.
Does not auto-overwrite art_nexus_cn.png (deck winner is chosen after A/B).
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from comfyui_adapter import ComfyUIError, probe_comfyui, queue_workflow, resolve_comfyui_url  # noqa: E402
from comfyui_bridge import upload_image  # noqa: E402

DEPTH_DEFAULT = ROOT / "public" / "uploads" / "nexus_depth.png"
DEPTH_MILD = ROOT / "public" / "uploads" / "nexus_depth_mild.png"
HERO_DEFAULT = ROOT / "public" / "uploads" / "art_nexus_hero.png"
HERO_SQ = ROOT / "public" / "uploads" / "art_nexus_hero_square.png"
OUT_DEFAULT = ROOT / "public" / "uploads" / "art_nexus_cn_pilot.png"
PROMPT = (
    "hyper-detailed polished chrome crescent cage with orbiting rings and cubic crystal pods, "
    "neon purple equatorial ring, white-hot cyan star core, gold gear reflections, "
    "dark cosmic void, 8k octane cinema, no text"
)
NEG = "blurry, text, watermark, logo, washed out, low quality, deformed, soft blob, melted geometry"

# Defaults match deck winner pilot #2
DEFAULT_CN = 0.92
DEFAULT_CN_END = 1.0
DEFAULT_IP = 0.42
DEFAULT_SEED = 91
DEFAULT_STEPS = 22
DEFAULT_CFG = 6.5


def log(msg: str) -> None:
    print(f"[nexus-pilot] {msg}", flush=True)


def ensure_square_hero(src: Path, dest: Path) -> Path:
    """Center-crop hero to square so CLIPVision does not side-crop the core."""
    from PIL import Image

    img = Image.open(src).convert("RGB")
    w, h = img.size
    side = min(w, h)
    left = (w - side) // 2
    top = (h - side) // 2
    cropped = img.crop((left, top, left + side, top + side))
    if side > 1024:
        cropped = cropped.resize((1024, 1024), Image.Resampling.LANCZOS)
    dest.parent.mkdir(parents=True, exist_ok=True)
    cropped.save(dest, format="PNG")
    log(f"square hero {w}x{h} -> {cropped.size[0]}x{cropped.size[1]} ({dest.name})")
    return dest


def mild_depth(src: Path, dest: Path) -> Path:
    """Percentile-stretch Blender depth without unsharp (keeps continuous Z)."""
    import numpy as np
    from PIL import Image

    arr = np.asarray(Image.open(src).convert("L"), dtype=np.float32)
    mask = arr > 2.0
    if not np.any(mask):
        raise SystemExit(f"FAIL: empty depth foreground in {src}")
    lo, hi = np.percentile(arr[mask], [5, 95])
    stretched = np.clip((arr - lo) / max(float(hi - lo), 1e-6), 0.0, 1.0)
    out = np.where(mask, stretched, 0.0)
    pil = Image.fromarray((out * 255.0).astype(np.uint8))
    dest.parent.mkdir(parents=True, exist_ok=True)
    pil.save(dest, format="PNG")
    log(f"depth mild {src.name} -> {dest.name} lo={lo:.1f} hi={hi:.1f}")
    return dest


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--depth", default=str(DEPTH_DEFAULT), help="Blender depth PNG")
    p.add_argument("--hero", default=str(HERO_DEFAULT), help="Style reference PNG")
    p.add_argument("--out", default=str(OUT_DEFAULT), help="Output plate PNG")
    p.add_argument(
        "--depth-mode",
        choices=("raw", "mild"),
        default="raw",
        help="raw=use depth as-is (winner #2); mild=percentile stretch",
    )
    p.add_argument("--cn", type=float, default=DEFAULT_CN, help="ControlNet strength")
    p.add_argument("--cn-end", type=float, default=DEFAULT_CN_END, help="CN end_percent")
    p.add_argument("--ip", type=float, default=DEFAULT_IP, help="IP-Adapter weight")
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--steps", type=int, default=DEFAULT_STEPS)
    p.add_argument("--cfg", type=float, default=DEFAULT_CFG)
    p.add_argument("--prefix", default="nexus_cn_pilot", help="Comfy SaveImage filename_prefix")
    p.add_argument("--timeout", type=float, default=1800.0, help="queue_workflow timeout seconds")
    p.add_argument("--dry-run", action="store_true", help="Validate inputs / probe Comfy; do not queue")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    depth = Path(args.depth)
    hero = Path(args.hero)
    out = Path(args.out)
    if not depth.is_absolute():
        depth = (ROOT / depth).resolve()
    else:
        depth = depth.resolve()
    if not hero.is_absolute():
        hero = (ROOT / hero).resolve()
    else:
        hero = hero.resolve()
    if not out.is_absolute():
        out = (ROOT / out).resolve()
    else:
        out = out.resolve()
    if not depth.is_file():
        raise SystemExit(f"FAIL: missing depth {depth}")
    if not hero.is_file():
        raise SystemExit(f"FAIL: missing hero {hero}")
    if args.steps < 1:
        raise SystemExit("FAIL: --steps must be >= 1")
    if not (0.0 <= args.cn <= 2.0):
        raise SystemExit("FAIL: --cn out of range")
    if not (0.0 <= args.ip <= 2.0):
        raise SystemExit("FAIL: --ip out of range")

    probe = probe_comfyui(None, timeout_sec=3.0)
    if not probe.get("available"):
        raise SystemExit(f"FAIL: ComfyUI down ({probe})")
    if args.dry_run:
        log(
            f"dry-run OK depth={depth.name} hero={hero.name} mode={args.depth_mode} "
            f"cn={args.cn} ip={args.ip} seed={args.seed} out={out.name}"
        )
        return 0

    url = resolve_comfyui_url(None)
    t0 = time.perf_counter()
    hero_sq = ensure_square_hero(hero, HERO_SQ)
    if args.depth_mode == "mild":
        depth_use = mild_depth(depth, DEPTH_MILD)
    else:
        depth_use = depth
    depth_name = upload_image(url, depth_use)
    hero_name = upload_image(url, hero_sq)
    log(
        f"uploaded depth={depth_name} hero={hero_name} mode={args.depth_mode} "
        f"cn={args.cn}/{args.cn_end} ip={args.ip} seed={args.seed}"
    )

    wf = {
        "1": {
            "class_type": "CheckpointLoaderSimple",
            "inputs": {"ckpt_name": "v1-5-pruned-emaonly.safetensors"},
        },
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": PROMPT, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEG, "clip": ["1", 1]}},
        "4": {
            "class_type": "EmptyLatentImage",
            "inputs": {"width": 768, "height": 768, "batch_size": 1},
        },
        "5": {"class_type": "LoadImage", "inputs": {"image": depth_name}},
        "6": {"class_type": "LoadImage", "inputs": {"image": hero_name}},
        "7": {
            "class_type": "ControlNetLoader",
            "inputs": {"control_net_name": "control_v11f1p_sd15_depth.pth"},
        },
        "8": {
            "class_type": "ControlNetApplyAdvanced",
            "inputs": {
                "positive": ["2", 0],
                "negative": ["3", 0],
                "control_net": ["7", 0],
                "image": ["5", 0],
                "strength": float(args.cn),
                "start_percent": 0.0,
                "end_percent": float(args.cn_end),
            },
        },
        "9": {
            "class_type": "IPAdapterModelLoader",
            "inputs": {"ipadapter_file": "ip-adapter_sd15.safetensors"},
        },
        "10": {
            "class_type": "CLIPVisionLoader",
            "inputs": {"clip_name": "CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"},
        },
        "11": {
            "class_type": "IPAdapterAdvanced",
            "inputs": {
                "model": ["1", 0],
                "ipadapter": ["9", 0],
                "image": ["6", 0],
                "weight": float(args.ip),
                "weight_type": "linear",
                "combine_embeds": "concat",
                "start_at": 0.0,
                "end_at": 1.0,
                "embeds_scaling": "V only",
                "clip_vision": ["10", 0],
            },
        },
        "12": {
            "class_type": "KSampler",
            "inputs": {
                "seed": int(args.seed),
                "steps": int(args.steps),
                "cfg": float(args.cfg),
                "sampler_name": "euler",
                "scheduler": "normal",
                "denoise": 1.0,
                "model": ["11", 0],
                "positive": ["8", 0],
                "negative": ["8", 1],
                "latent_image": ["4", 0],
            },
        },
        "13": {"class_type": "VAEDecode", "inputs": {"samples": ["12", 0], "vae": ["1", 2]}},
        "14": {
            "class_type": "SaveImage",
            "inputs": {"filename_prefix": str(args.prefix), "images": ["13", 0]},
        },
    }

    log(f"queue workflow (CPU — expect ~15–20 min @ 768² / {args.steps} steps)…")
    result = queue_workflow(
        wf,
        base_url=url,
        timeout_sec=float(args.timeout),
        dest_dir=ROOT / "public" / "uploads",
    )
    outs = result.get("outputs") or []
    if not outs:
        raise SystemExit("FAIL: no outputs")
    src = Path(str(outs[0]["file"]))
    if not src.is_absolute():
        src = ROOT / src
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(src.read_bytes())
    elapsed = time.perf_counter() - t0
    log(f"OK -> {out.relative_to(ROOT).as_posix()} ({out.stat().st_size} B) wall={elapsed:.1f}s")
    print(out.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ComfyUIError as exc:
        raise SystemExit(f"FAIL: {exc}") from exc
