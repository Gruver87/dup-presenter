"""Bake photoreal fab layers: laser-etched die, burn mask atlas, metal grid overlay (PIL)."""
from __future__ import annotations

import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public" / "cinema" / "silicon_inside" / "textures"
OUT.mkdir(parents=True, exist_ok=True)


def bake_laser_die(path: Path, seed: int = 42) -> None:
    from PIL import Image, ImageDraw, ImageFilter

    rng = random.Random(seed)
    w = h = 2048
    img = Image.new("RGB", (w, h), (28, 22, 48))
    draw = ImageDraw.Draw(img)

    # Base crystalline noise
    for _ in range(220000):
        x, y = rng.randrange(w), rng.randrange(h)
        v = 20 + rng.randrange(55)
        draw.point((x, y), fill=(v, max(0, v - 12), min(255, v + 40)))

    # Macro blocks (SRAM / logic / I-O)
    regions = [
        (60, 60, 900, 700),
        (960, 60, 1980, 520),
        (60, 760, 980, 1980),
        (1040, 580, 1980, 1980),
    ]
    for r in regions:
        draw.rectangle(r, outline=(170, 150, 220), width=3)
        for _ in range(900):
            x = rng.randrange(r[0] + 8, r[2] - 8)
            y = rng.randrange(r[1] + 8, r[3] - 8)
            ww, hh = rng.randrange(2, 16), rng.randrange(1, 10)
            c = 70 + rng.randrange(70)
            draw.rectangle([x, y, x + ww, y + hh], fill=(c, c - 15, min(255, c + 55)))

    # Laser point-strike grid (photolithography dots)
    for gy in range(40, h - 40, 7):
        for gx in range(40, w - 40, 7):
            if rng.random() < 0.18:
                continue
            glow = 140 + rng.randrange(80)
            draw.ellipse([gx - 1, gy - 1, gx + 2, gy + 2], fill=(glow, glow // 2, 40))

    # Bond pads ring
    for i in range(64):
        t = i / 64
        if i < 16:
            x, y = 40 + i * 120, 24
        elif i < 32:
            x, y = w - 56, 40 + (i - 16) * 120
        elif i < 48:
            x, y = w - 40 - (i - 32) * 120, h - 48
        else:
            x, y = 24, h - 40 - (i - 48) * 120
        draw.rectangle([x, y, x + 40, y + 26], fill=(220, 180, 60))
        draw.rectangle([x + 2, y + 2, x + 38, y + 24], outline=(255, 230, 140))

    # Laser scan burn lanes
    for y in range(120, h - 120, 48):
        if rng.random() < 0.25:
            continue
        for x in range(80, w - 80, 3):
            if rng.random() < 0.35:
                draw.point((x, y + rng.randrange(-2, 3)), fill=(255, 160, 40))

    img = img.filter(ImageFilter.SMOOTH_MORE)
    img.save(path, quality=95)
    print("baked", path)


def bake_laser_burn_mask(path: Path, seed: int = 9) -> None:
    """Alpha-ish RGB mask: bright = etched by laser strikes."""
    from PIL import Image, ImageDraw, ImageFilter

    rng = random.Random(seed)
    w = h = 1024
    img = Image.new("RGB", (w, h), (0, 0, 0))
    draw = ImageDraw.Draw(img)
    # progressive spiral of strikes
    cx, cy = w // 2, h // 2
    for i in range(1800):
        a = i * 0.35
        rad = 8 + i * 0.22
        x = int(cx + math.cos(a) * rad)
        y = int(cy + math.sin(a) * rad * 0.85)
        if 4 <= x < w - 4 and 4 <= y < h - 4:
            r = 1 + (i % 3)
            draw.ellipse([x - r, y - r, x + r, y + r], fill=(255, 200, 80))
    for _ in range(400):
        x, y = rng.randrange(w), rng.randrange(h)
        draw.ellipse([x - 1, y - 1, x + 1, y + 1], fill=(180, 120, 40))
    img = img.filter(ImageFilter.GaussianBlur(0.8))
    img.save(path, quality=92)
    print("baked", path)


def bake_ic_photo_top(path: Path, label: str = "DUP-LASER", seed: int = 3) -> None:
    from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

    rng = random.Random(seed)
    w = h = 2048
    # Dark epoxy
    img = Image.new("RGB", (w, h), (12, 12, 14))
    draw = ImageDraw.Draw(img)
    for _ in range(180000):
        x, y = rng.randrange(w), rng.randrange(h)
        c = 8 + rng.randrange(22)
        draw.point((x, y), fill=(c, c, c + 1))

    # Bevel
    draw.rectangle([30, 30, w - 30, h - 30], outline=(70, 70, 74), width=10)
    draw.rectangle([70, 70, w - 70, h - 70], outline=(40, 40, 44), width=3)
    # Pin-1
    draw.ellipse([110, 110, 190, 190], fill=(220, 220, 225))
    # Mold compound micro texture lines
    for y in range(220, h - 220, 6):
        shade = 16 + (y % 18)
        draw.line([(120, y), (w - 120, y)], fill=(shade, shade, shade + 2), width=1)

    try:
        font = ImageFont.truetype("arial.ttf", 96)
        font2 = ImageFont.truetype("arial.ttf", 52)
    except Exception:
        font = ImageFont.load_default()
        font2 = font
    draw.text((260, 280), label, fill=(200, 200, 205), font=font)
    draw.text((260, 400), "PHOTOLITHO · 7nm CLASS", fill=(130, 130, 136), font=font2)
    draw.text((260, 480), f"WAFER LOT {rng.randrange(100000,999999)}", fill=(110, 110, 116), font=font2)

    # Laser etched barcode
    bx, by = 260, 600
    for i in range(48):
        ww = 3 + (i * 7) % 5
        draw.rectangle([bx + i * 10, by, bx + i * 10 + ww, by + 90], fill=(180, 180, 185))

    # Heat slug window with die peek
    draw.rectangle([520, 900, 1520, 1700], outline=(90, 90, 96), width=4)
    for y in range(920, 1680, 5):
        for x in range(540, 1500, 5):
            if rng.random() < 0.55:
                c = 40 + rng.randrange(50)
                draw.point((x, y), fill=(c, max(0, c - 20), min(255, c + 60)))

    img = ImageEnhance.Contrast(img).enhance(1.15)
    img = img.filter(ImageFilter.UnsharpMask(radius=1.2, percent=120, threshold=2))
    img.save(path, quality=95)
    print("baked", path)


def bake_normal(src: Path, dest: Path) -> None:
    from PIL import Image

    im = Image.open(src).convert("L").resize((1024, 1024))
    px = im.load()
    out = Image.new("RGB", im.size)
    op = out.load()
    w, h = im.size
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
            op[x, y] = (
                int((dx * inv * 0.5 + 0.5) * 255),
                int((dy * inv * 0.5 + 0.5) * 255),
                int((dz * inv * 0.5 + 0.5) * 255),
            )
    out.save(dest, quality=92)
    print("baked", dest)


def main() -> None:
    bake_laser_die(OUT / "silicon_die_laser.jpg")
    bake_laser_burn_mask(OUT / "laser_burn_mask.jpg")
    bake_ic_photo_top(OUT / "ic_photo_top.jpg", label="DUP-LASER")
    bake_ic_photo_top(OUT / "ic_photo_top_b.jpg", label="REMOTION-FAB", seed=17)
    bake_normal(OUT / "silicon_die_laser.jpg", OUT / "silicon_die_laser_n.jpg")
    bake_normal(OUT / "ic_photo_top.jpg", OUT / "ic_photo_top_n.jpg")
    print("DONE laser fab layers ->", OUT)


if __name__ == "__main__":
    main()
