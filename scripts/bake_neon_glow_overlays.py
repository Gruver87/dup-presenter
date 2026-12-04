"""Bake stock-style neon glow overlays from Blender control/beauty plates (free, offline).

Matches the iStock/Magnific look the operator referenced:
  - emissive cyan/magenta PCB traces (bloom)
  - soft glass-stack depth panes
  - floating data nodes / bokeh sparks

Inputs (must exist):
  public/cinema/silicon_inside/control/edge.png
  public/cinema/silicon_inside/layers/L1_pcb.png  (optional boost)
  public/cinema/silicon_inside/layers/L4_beauty.png (size ref)

Outputs:
  public/cinema/silicon_inside/overlays/neon_traces_cyan.png
  public/cinema/silicon_inside/overlays/neon_traces_magenta.png
  public/cinema/silicon_inside/overlays/glass_stack.png
  public/cinema/silicon_inside/overlays/data_nodes.png
  public/cinema/silicon_inside/overlays/manifest.json

Usage:
  python scripts/bake_neon_glow_overlays.py
"""
from __future__ import annotations

import json
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SI = ROOT / "public" / "cinema" / "silicon_inside"
EDGE = SI / "control" / "edge.png"
PCB = SI / "layers" / "L1_pcb.png"
BEAUTY = SI / "layers" / "L4_beauty.png"
OUT = SI / "overlays"


class BakeError(RuntimeError):
    pass


def _pil():
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps

    return Image, ImageDraw, ImageEnhance, ImageFilter, ImageOps


def _load_edge_mask(size: tuple[int, int]):
    Image, _, ImageEnhance, ImageFilter, ImageOps = _pil()
    if not EDGE.is_file():
        raise BakeError(f"missing {EDGE} — run blender_silicon_control_passes.py first")
    edge = Image.open(EDGE).convert("L").resize(size, Image.Resampling.LANCZOS)
    # Boost thin traces
    edge = ImageOps.autocontrast(edge, cutoff=2)
    edge = ImageEnhance.Contrast(edge).enhance(2.2)
    # Optional PCB copper boost
    if PCB.is_file():
        pcb = Image.open(PCB).convert("RGB").resize(size, Image.Resampling.LANCZOS)
        # Copper-ish = high R relative to G/B on green PCB → pull bright traces
        px = pcb.load()
        w, h = size
        boost = Image.new("L", size, 0)
        bp = boost.load()
        for y in range(0, h, 2):  # stride for speed
            for x in range(0, w, 2):
                r, g, b = px[x, y]
                # bright metal / copper vs dark green
                score = max(0, int(r * 0.55 + g * 0.25 + b * 0.2) - 70)
                if score > 40:
                    bp[x, y] = min(255, score + 40)
                    if x + 1 < w:
                        bp[x + 1, y] = bp[x, y]
                    if y + 1 < h:
                        bp[x, y + 1] = bp[x, y]
        boost = boost.filter(ImageFilter.GaussianBlur(1.2))
        edge = ImageChops_lighter(edge, boost)
    return edge


def ImageChops_lighter(a, b):
    from PIL import ImageChops

    return ImageChops.lighter(a, b)


def bake_neon_traces(mask, size, *, rgb: tuple[int, int, int], path: Path, bloom: float = 6.0) -> None:
    Image, _, ImageEnhance, ImageFilter, _ = _pil()
    w, h = size
    # Hard core
    core = mask.point(lambda v: 255 if v > 48 else 0)
    soft = mask.filter(ImageFilter.GaussianBlur(radius=bloom))
    soft2 = mask.filter(ImageFilter.GaussianBlur(radius=bloom * 2.4))
    rgba = Image.new("RGBA", size, (0, 0, 0, 0))
    px = rgba.load()
    c, s, s2 = core.load(), soft.load(), soft2.load()
    r, g, b = rgb
    for y in range(h):
        for x in range(w):
            glow = min(255, int(s2[x, y] * 0.55 + s[x, y] * 0.85 + c[x, y] * 0.35))
            if glow < 8:
                continue
            a = min(230, int(glow * 0.95))
            # Hot core whiter
            if c[x, y] > 200:
                px[x, y] = (min(255, r + 80), min(255, g + 80), min(255, b + 60), a)
            else:
                px[x, y] = (r, g, b, a)
    rgba = ImageEnhance.Brightness(rgba).enhance(1.15)
    path.parent.mkdir(parents=True, exist_ok=True)
    rgba.save(path, optimize=True)
    print("neon", path.name, path.stat().st_size)


def bake_glass_stack(size, path: Path) -> None:
    """Translucent diagonal glass panes with faint PCB (Magnific glass-layer look)."""
    Image, ImageDraw, _, ImageFilter, _ = _pil()
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    # 5 panes along diagonal
    for i in range(5):
        t = i / 4.0
        cx = int(w * (0.25 + t * 0.45))
        cy = int(h * (0.22 + t * 0.48))
        half = int(min(w, h) * (0.18 - i * 0.012))
        # parallelogram-ish rounded rect
        box = [cx - half, cy - half, cx + half, cy + half]
        fill = (40 + i * 18, 90 + i * 25, 220, 28 + i * 8)
        outline = (120, 180, 255, 70)
        draw.rounded_rectangle(box, radius=18, fill=fill, outline=outline, width=2)
        # inner circuit hint
        for k in range(6):
            y = cy - half + 20 + k * (half // 3)
            draw.line([(cx - half + 16, y), (cx + half - 16, y)], fill=(180, 220, 255, 40), width=1)
    # light beam through stack
    for i in range(12):
        a = 18 - i
        draw.line(
            [(int(w * 0.15), int(h * 0.1)), (int(w * 0.85), int(h * 0.9))],
            fill=(200, 120, 255, max(4, a)),
            width=3 + i,
        )
    img = img.filter(ImageFilter.GaussianBlur(radius=1.5))
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)
    print("glass", path.name, path.stat().st_size)


def bake_data_nodes(size, path: Path, *, seed: int = 1339) -> None:
    """Floating neon nodes / bokeh sparks along a soft radial field."""
    Image, ImageDraw, _, ImageFilter, _ = _pil()
    rng = random.Random(seed)
    w, h = size
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx, cy = w // 2, int(h * 0.45)
    for _ in range(220):
        ang = rng.random() * math.tau
        rad = rng.uniform(0.05, 0.48) * min(w, h)
        x = int(cx + math.cos(ang) * rad)
        y = int(cy + math.sin(ang) * rad * 0.72)
        r = rng.randint(2, 9)
        col = rng.choice(
            [
                (90, 220, 255, rng.randint(90, 200)),
                (255, 140, 60, rng.randint(70, 160)),
                (200, 100, 255, rng.randint(80, 180)),
            ]
        )
        draw.ellipse([x - r, y - r, x + r, y + r], fill=col)
    # soft bloom sheet
    bloom = img.filter(ImageFilter.GaussianBlur(radius=6))
    out = Image.alpha_composite(bloom, img)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.save(path, optimize=True)
    print("nodes", path.name, path.stat().st_size)


def main() -> int:
    Image, *_ = _pil()
    if BEAUTY.is_file():
        size = Image.open(BEAUTY).size
    elif EDGE.is_file():
        size = Image.open(EDGE).size
    else:
        size = (1920, 1080)
    # Work at half-res for speed then upscale overlays (still sharp enough for screen blend)
    work = (max(960, size[0] // 2), max(540, size[1] // 2))
    mask = _load_edge_mask(work)
    OUT.mkdir(parents=True, exist_ok=True)
    cyan = OUT / "neon_traces_cyan.png"
    magenta = OUT / "neon_traces_magenta.png"
    glass = OUT / "glass_stack.png"
    nodes = OUT / "data_nodes.png"
    bake_neon_traces(mask, work, rgb=(40, 190, 255), path=cyan, bloom=5.0)
    bake_neon_traces(mask, work, rgb=(220, 60, 255), path=magenta, bloom=4.5)
    bake_glass_stack(work, glass)
    bake_data_nodes(work, nodes)
    # Upscale to full plate size for Remotion cover
    for p in (cyan, magenta, glass, nodes):
        im = Image.open(p).convert("RGBA")
        if im.size != size:
            im = im.resize(size, Image.Resampling.LANCZOS)
            im.save(p, optimize=True)
    manifest = {
        "schema": "dup-neon-glow-overlays/1",
        "size": list(size),
        "files": {
            "neon_traces_cyan": "cinema/silicon_inside/overlays/neon_traces_cyan.png",
            "neon_traces_magenta": "cinema/silicon_inside/overlays/neon_traces_magenta.png",
            "glass_stack": "cinema/silicon_inside/overlays/glass_stack.png",
            "data_nodes": "cinema/silicon_inside/overlays/data_nodes.png",
        },
        "use": "SiliconInside3D neon_mode screen/additive layers — stock cyber look without Wan/fal",
        "refs": "operator iStock/Magnific neon PCB + glass stack screenshots",
    }
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("DONE", OUT)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except BakeError as e:
        print("[ERROR]", e)
        raise SystemExit(2)
