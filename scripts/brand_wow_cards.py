#!/usr/bin/env python3
"""DUP Presenter — WOW brand cards via local ComfyUI (+ sharp typography overlay).

Default path is **local ComfyUI** (loopback, $0 egress) when reachable.
This is NOT Cursor GenerateImage and NOT a silent cloud call.

Usage:
  python scripts/brand_wow_cards.py --dry-run
  python scripts/brand_wow_cards.py --id dup-forkcast --offline-only
  python scripts/brand_wow_cards.py --all --offline-only
  python scripts/brand_wow_cards.py --from-image path.png --id dup-forkcast --layout-only
  python scripts/brand_wow_cards.py --provider pollinations --id dup-forkcast
      # WARN: network; refused under --offline-only

Honesty: output is a PNG still — never PASS / soak / audit.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

from comfyui_adapter import ComfyUIError, probe_comfyui, queue_workflow, resolve_comfyui_url  # noqa: E402
from comfyui_bridge import build_txt2img_workflow  # noqa: E402

CATALOG_PATH = ROOT / "data" / "brand_wow_catalog.json"
OUT_DIR = ROOT / "public" / "cinema" / "product_emblems"
UPLOADS = ROOT / "public" / "uploads"
DEFAULT_NEGATIVE = (
    "blurry, soft focus, washed out, text, letters, typography, watermark, logo, "
    "signature, ui dashboard, flat icon, low detail, jpeg artifacts"
)
COST_WARN = (
    "[brand-wow] COST NOTE: --provider pollinations uses the public network "
    "(not Cursor GenerateImage; may still hit rate limits / third-party terms). "
    "--provider comfyui is local GPU only (needs ComfyUI + checkpoint on loopback). "
    "Cursor GenerateImage / Grok Imagine are separate subscription burns — not this script."
)


class BrandWowError(RuntimeError):
    """Fail-closed brand card pipeline error."""


def log(msg: str) -> None:
    print(f"[brand-wow] {msg}", flush=True)


def load_catalog(path: Path = CATALOG_PATH) -> dict[str, Any]:
    if not path.is_file():
        raise BrandWowError(f"catalog missing: {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    products = data.get("products")
    if not isinstance(products, list) or not products:
        raise BrandWowError("catalog.products must be a non-empty list")
    return data


def product_by_id(catalog: dict[str, Any], pid: str) -> dict[str, Any]:
    for p in catalog["products"]:
        if isinstance(p, dict) and p.get("id") == pid:
            return p
    known = [str(p.get("id")) for p in catalog["products"] if isinstance(p, dict)]
    raise BrandWowError(f"unknown id {pid!r}; known: {known}")


def _font(path: str, size: int):
    from PIL import ImageFont

    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def composite_brand_card(
    hero: Path,
    *,
    title: str,
    tagline: str,
    accent: tuple[int, int, int],
    out: Path,
    size: tuple[int, int] = (1280, 720),
) -> Path:
    """Fit hero to 16:9 and burn crisp DUP LABS typography on the left third."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

    W, H = size
    im = Image.open(hero).convert("RGB")
    scale = max(W / im.width, H / im.height)
    nw, nh = int(im.width * scale), int(im.height * scale)
    im = im.resize((nw, nh), Image.Resampling.LANCZOS)
    left = (nw - W) // 2
    top = (nh - H) // 2
    im = im.crop((left, top, left + W, top + H))

    # Soft scrim so title stays readable over busy art
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for i in range(32):
        a = int(190 * (1 - i / 32))
        od.rectangle((0, 0, 540 + i * 8, H), fill=(0, 0, 0, a))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=16))
    im = Image.alpha_composite(im.convert("RGBA"), overlay)

    d = ImageDraw.Draw(im)
    f_brand = _font(r"C:\Windows\Fonts\segoeui.ttf", 22)
    f_title = _font(r"C:\Windows\Fonts\segoeuib.ttf", 64)
    f_tag = _font(r"C:\Windows\Fonts\segoeui.ttf", 26)
    muted = (190, 200, 215, 255)
    text = (245, 248, 255, 255)
    y0 = 110
    d.text((72, y0), "DUP LABS", font=f_brand, fill=muted)
    d.rectangle((72, y0 + 34, 72 + 88, y0 + 40), fill=(*accent, 255))
    # title glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.text((72, y0 + 56), title, font=f_title, fill=(*accent, 100))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=12))
    im = Image.alpha_composite(im, glow)
    d = ImageDraw.Draw(im)
    d.text((72, y0 + 56), title, font=f_title, fill=text)

    words = tagline.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        trial = (cur + " " + w).strip()
        if len(trial) > 44 and cur:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    if cur:
        lines.append(cur)
    ty = y0 + 150
    for line in lines[:3]:
        d.text((72, ty), line, font=f_tag, fill=muted)
        ty += 34

    out_im = ImageEnhance.Contrast(im.convert("RGB")).enhance(1.08)
    out.parent.mkdir(parents=True, exist_ok=True)
    out_im.save(out, "PNG", optimize=True)
    return out


def generate_comfyui(
    prompt: str,
    *,
    out_raw: Path,
    seed: int,
    ckpt: str,
    width: int,
    height: int,
    timeout: float,
    url: str | None,
) -> Path:
    probe = probe_comfyui(url, timeout_sec=2.0)
    if not probe.get("available"):
        raise BrandWowError(
            "ComfyUI unreachable at "
            f"{probe.get('url') or 'http://127.0.0.1:8188'} ({probe.get('reason')}). "
            "Start local ComfyUI on loopback, install a checkpoint (e.g. SDXL), "
            "then re-run. See https://github.com/comfyanonymous/ComfyUI"
        )
    base = resolve_comfyui_url(url)
    wf = build_txt2img_workflow(
        prompt=prompt,
        negative=DEFAULT_NEGATIVE,
        seed=seed,
        ckpt_name=ckpt,
        width=width,
        height=height,
    )
    result = queue_workflow(wf, base_url=base, timeout_sec=timeout, dest_dir=UPLOADS)
    outputs = result.get("outputs") or []
    if not outputs:
        raise BrandWowError("ComfyUI finished with no image outputs")
    src = Path(str(outputs[0]["file"]))
    if not src.is_absolute():
        src = ROOT / src
    out_raw.parent.mkdir(parents=True, exist_ok=True)
    out_raw.write_bytes(src.read_bytes())
    return out_raw


def generate_pollinations(
    prompt: str,
    *,
    out_raw: Path,
    width: int,
    height: int,
    seed: int,
) -> Path:
    q = urllib.parse.quote(prompt[:1200])
    url = (
        f"https://image.pollinations.ai/prompt/{q}"
        f"?width={width}&height={height}&seed={seed}&nologo=true&enhance=true"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "dup-presenter-brand-wow/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = resp.read()
    except Exception as exc:  # noqa: BLE001
        raise BrandWowError(f"pollinations failed: {exc}") from exc
    if len(data) < 1000:
        raise BrandWowError("pollinations returned tiny/empty body")
    out_raw.parent.mkdir(parents=True, exist_ok=True)
    out_raw.write_bytes(data)
    return out_raw


def run_one(
    product: dict[str, Any],
    *,
    provider: str,
    offline_only: bool,
    layout_only: bool,
    from_image: Path | None,
    seed: int,
    ckpt: str,
    timeout: float,
    comfy_url: str | None,
    out_dir: Path,
) -> dict[str, Any]:
    pid = str(product["id"])
    title = str(product["title"])
    tagline = str(product["tagline"])
    accent = tuple(int(x) for x in (product.get("accent") or [200, 200, 200]))
    if len(accent) != 3:
        raise BrandWowError(f"{pid}: accent must be RGB triple")
    prompt = str(product.get("hero_prompt") or "").strip()
    if not prompt and not layout_only and from_image is None:
        raise BrandWowError(f"{pid}: missing hero_prompt")

    card_out = out_dir / f"card-{pid}.png"
    raw_out = UPLOADS / f"brand_wow_raw_{pid}.png"

    if layout_only or from_image is not None:
        src = from_image
        if src is None:
            raise BrandWowError("--layout-only requires --from-image")
        if not src.is_file():
            raise BrandWowError(f"--from-image not found: {src}")
        composite_brand_card(src, title=title, tagline=tagline, accent=accent, out=card_out)
        return {
            "ok": True,
            "ready": False,
            "id": pid,
            "provider": "layout-only",
            "card": _rel_or_abs(card_out),
            "honesty": "Typography overlay only — not PASS.",
        }

    provider = provider.strip().lower()
    if offline_only and provider != "comfyui":
        raise BrandWowError(
            f"--offline-only refuses provider {provider!r}. Use --provider comfyui "
            "(local) or --layout-only --from-image …"
        )

    if provider == "comfyui":
        try:
            generate_comfyui(
                prompt,
                out_raw=raw_out,
                seed=seed,
                ckpt=ckpt,
                width=1280,
                height=768,
                timeout=timeout,
                url=comfy_url,
            )
        except ComfyUIError as exc:
            raise BrandWowError(str(exc)) from exc
    elif provider == "pollinations":
        log(COST_WARN)
        generate_pollinations(prompt, out_raw=raw_out, width=1280, height=768, seed=seed)
    else:
        raise BrandWowError(f"unknown provider {provider!r}; use comfyui|pollinations")

    composite_brand_card(raw_out, title=title, tagline=tagline, accent=accent, out=card_out)
    return {
        "ok": True,
        "ready": False,
        "id": pid,
        "provider": provider,
        "raw": _rel_or_abs(raw_out),
        "card": _rel_or_abs(card_out),
        "honesty": "WOW still via Presenter pipeline — not PASS / not Cursor GenerateImage.",
    }


def _rel_or_abs(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path.resolve())


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--id", default=None, help="Single product id (e.g. dup-forkcast)")
    p.add_argument("--all", action="store_true", help="Generate every catalog product")
    p.add_argument("--list", action="store_true", help="Print catalog ids and exit")
    p.add_argument("--dry-run", action="store_true", help="Probe ComfyUI + print plan; no gen")
    p.add_argument("--provider", choices=("comfyui", "pollinations"), default="comfyui")
    p.add_argument("--offline-only", action="store_true", help="Refuse network providers")
    p.add_argument("--layout-only", action="store_true", help="Only burn typography on --from-image")
    p.add_argument("--from-image", default=None, help="Existing hero still for layout")
    p.add_argument("--out-dir", default=str(OUT_DIR))
    p.add_argument("--ckpt", default="sd_xl_base_1.0.safetensors")
    p.add_argument("--seed", type=int, default=87)
    p.add_argument("--timeout", type=float, default=300.0)
    p.add_argument("--url", default=None, help="ComfyUI URL (loopback only)")
    p.add_argument("--json", action="store_true", help="Print JSON summary")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        catalog = load_catalog()
    except BrandWowError as exc:
        print(f"[brand-wow] FAIL: {exc}", file=sys.stderr)
        return 2

    if args.list:
        for p in catalog["products"]:
            print(f"{p['id']}\t{p['title']}")
        return 0

    if args.dry_run:
        probe = probe_comfyui(args.url)
        plan = {
            "ok": True,
            "ready": False,
            "provider_default": args.provider,
            "offline_only": bool(args.offline_only),
            "comfyui": probe,
            "products": len(catalog["products"]),
            "cost_note": COST_WARN,
            "honesty": "Dry-run only — no image generated, not PASS.",
        }
        print(json.dumps(plan, ensure_ascii=False, indent=2))
        return 0

    if not args.id and not args.all:
        print("[brand-wow] FAIL: pass --id <slug>, --all, --list, or --dry-run", file=sys.stderr)
        return 2

    if args.provider == "pollinations" and not args.offline_only and not args.layout_only:
        log(COST_WARN)

    ids = [str(p["id"]) for p in catalog["products"]] if args.all else [args.id]
    from_image = Path(args.from_image) if args.from_image else None
    if from_image and not from_image.is_absolute():
        from_image = (ROOT / from_image).resolve()
    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = (ROOT / out_dir).resolve()

    results: list[dict[str, Any]] = []
    try:
        for pid in ids:
            product = product_by_id(catalog, pid)
            log(f"start {pid} provider={args.provider}")
            results.append(
                run_one(
                    product,
                    provider=args.provider,
                    offline_only=bool(args.offline_only),
                    layout_only=bool(args.layout_only),
                    from_image=from_image,
                    seed=int(args.seed),
                    ckpt=args.ckpt,
                    timeout=float(args.timeout),
                    comfy_url=args.url,
                    out_dir=out_dir,
                )
            )
            log(f"ok {pid} -> {results[-1].get('card')}")
    except BrandWowError as exc:
        print(f"[brand-wow] FAIL: {exc}", file=sys.stderr)
        return 2

    summary = {
        "ok": True,
        "ready": False,
        "count": len(results),
        "results": results,
        "honesty": "Presenter brand-wow pipeline — not PASS.",
    }
    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        log(f"done count={len(results)} ready=false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
