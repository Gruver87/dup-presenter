"""Bake free cinema overlays for silicon wrap (no Runway/Kling).

Produces:
  - textures/laser_burn_mask.jpg  — soft lithography / motion-brush mask
  - textures/film_grain.png       — subtle 35mm-style grain (tileable)
  - textures/hdri_studio.hdr      — Poly Haven CC0 studio HDRI (if reachable)

Run: python scripts/bake_cinema_overlays.py
"""
from __future__ import annotations

import math
import random
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEX = ROOT / "public" / "cinema" / "silicon_inside" / "textures"
TEX.mkdir(parents=True, exist_ok=True)

HDRI_URL = "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/studio_small_09_1k.hdr"
UA = "dup-presenter-cinema/1.0 (+https://github.com/Gruver87/dup-presenter)"


def _pil():
    from PIL import Image, ImageDraw, ImageFilter, ImageEnhance

    return Image, ImageDraw, ImageFilter, ImageEnhance


def bake_burn_mask(path: Path) -> None:
    """Soft irregular burn / Motion-Brush style reveal mask (white = reveal)."""
    Image, ImageDraw, ImageFilter, _ = _pil()
    rng = random.Random(42)
    w = h = 1024
    img = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(img)
    # Soft radial cores like laser strike clusters
    for _ in range(48):
        cx, cy = rng.randrange(w), rng.randrange(h)
        r = rng.randint(40, 160)
        for k in range(6, 0, -1):
            rr = int(r * k / 6)
            v = int(255 * (k / 6) ** 1.4)
            draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=v)
    # Horizontal scan lines (fab raster)
    for y in range(0, h, 7):
        a = 18 + (y * 3) % 40
        draw.line([(0, y), (w, y)], fill=a, width=1)
    img = img.filter(ImageFilter.GaussianBlur(radius=14))
    # Boost midtones
    px = img.load()
    for y in range(h):
        for x in range(w):
            v = px[x, y]
            px[x, y] = min(255, int(40 + v * 1.15))
    img.convert("RGB").save(path, quality=92)
    print("burn_mask", path, path.stat().st_size)


def bake_film_grain(path: Path) -> None:
    """Tileable subtle grain overlay (multiply / soft-light in Remotion)."""
    Image, _, ImageFilter, ImageEnhance = _pil()
    rng = random.Random(7)
    w = h = 512
    img = Image.new("L", (w, h), 128)
    px = img.load()
    for y in range(h):
        for x in range(w):
            n = rng.gauss(128, 18)
            # Fine + coarse grain mix
            n += 8 * math.sin((x * 0.37 + y * 0.21))
            px[x, y] = max(0, min(255, int(n)))
    img = img.filter(ImageFilter.GaussianBlur(radius=0.6))
    rgb = Image.merge("RGB", (img, img, img))
    rgb = ImageEnhance.Contrast(rgb).enhance(1.15)
    rgb.putalpha(90)  # overall soft
    rgb.save(path)
    print("film_grain", path, path.stat().st_size)


def bake_scratch_maps() -> None:
    """Micro-scratch normal + roughness for epoxy/metal clearcoat (offline PIL)."""
    Image, ImageDraw, ImageFilter, _ = _pil()
    rng = random.Random(99)
    w = h = 1024
    # Height field of fine scratches
    height = Image.new("L", (w, h), 128)
    draw = ImageDraw.Draw(height)
    for _ in range(2200):
        x0, y0 = rng.randrange(w), rng.randrange(h)
        length = rng.randint(12, 90)
        ang = rng.random() * math.tau
        x1 = int(x0 + math.cos(ang) * length)
        y1 = int(y0 + math.sin(ang) * length)
        v = 128 + rng.randint(-40, 55)
        draw.line([(x0, y0), (x1, y1)], fill=max(0, min(255, v)), width=1)
    for _ in range(400):
        x0, y0 = rng.randrange(w), rng.randrange(h)
        draw.line([(x0, y0), (x0 + rng.randint(40, 160), y0 + rng.randint(-2, 2))], fill=170, width=1)
    height = height.filter(ImageFilter.GaussianBlur(0.4))
    # Normal from height
    px = height.load()
    normal = Image.new("RGB", (w, h))
    npx = normal.load()
    for y in range(h):
        for x in range(w):
            x0 = px[max(0, x - 1), y]
            x1 = px[min(w - 1, x + 1), y]
            y0 = px[x, max(0, y - 1)]
            y1 = px[x, min(h - 1, y + 1)]
            dx = (x0 - x1) / 255.0
            dy = (y0 - y1) / 255.0
            dz = 1.0
            inv = 1.0 / math.sqrt(dx * dx + dy * dy + dz * dz + 1e-8)
            npx[x, y] = (
                int((dx * inv * 0.5 + 0.5) * 255),
                int((dy * inv * 0.5 + 0.5) * 255),
                int((dz * inv * 0.5 + 0.5) * 255),
            )
    # Roughness: scratches = slightly glossier streaks on matte
    rough = Image.new("L", (w, h), 160)
    rh = rough.load()
    hp = height.load()
    for y in range(h):
        for x in range(w):
            d = abs(hp[x, y] - 128)
            rh[x, y] = max(40, min(220, 175 - d))
    npath = TEX / "micro_scratch_normal.jpg"
    rpath = TEX / "micro_scratch_rough.jpg"
    normal.save(npath, quality=93)
    rough.convert("RGB").save(rpath, quality=93)
    print("scratch", npath.name, rpath.name)


def fetch_hdri(path: Path) -> None:
    if path.is_file() and path.stat().st_size > 50_000:
        print("hdri cached", path)
        return
    print("GET", HDRI_URL)
    req = urllib.request.Request(HDRI_URL, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            data = resp.read()
        path.write_bytes(data)
        (TEX / "HDRI_SOURCE.txt").write_text(
            f"Poly Haven CC0\nstudio_small_09 1k\n{HDRI_URL}\n",
            encoding="utf-8",
        )
        print("hdri", path, len(data))
    except Exception as e:
        print("hdri skip:", e)


def main() -> None:
    bake_burn_mask(TEX / "laser_burn_mask.jpg")
    bake_film_grain(TEX / "film_grain.png")
    bake_scratch_maps()
    fetch_hdri(TEX / "hdri_studio.hdr")
    print("DONE cinema overlays ->", TEX)


if __name__ == "__main__":
    main()
