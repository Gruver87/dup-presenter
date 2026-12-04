"""Download CC0 ambientCG plastics/metals + bake procedural IC/PCB maps (offline-usable)."""
from __future__ import annotations

import io
import json
import math
import random
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public" / "cinema" / "silicon_inside" / "textures"
OUT.mkdir(parents=True, exist_ok=True)

ZIPS = {
    "plastic_epoxy": "https://ambientcg.com/get?file=Plastic013A_1K-JPG.zip",
    "metal_lid": "https://ambientcg.com/get?file=Metal027_1K-JPG.zip",
    "painted_metal": "https://ambientcg.com/get?file=PaintedMetal004_1K-JPG.zip",
}


def download_zip(name: str, url: str) -> None:
    dest = OUT / name
    dest.mkdir(parents=True, exist_ok=True)
    print("GET", name)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "dup-presenter-texture-fetch/1.0 (+https://github.com/Gruver87/dup-presenter)",
            "Accept": "*/*",
        },
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = resp.read()
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            raw = Path(info.filename).name
            lower = raw.lower()
            # Keep color/normal/roughness/metalness
            keep = any(
                k in lower
                for k in ("color", "col", "diff", "albedo", "normalgl", "normal", "rough", "metal", "ao")
            )
            if not keep or not lower.endswith((".jpg", ".jpeg", ".png")):
                continue
            target = dest / raw
            target.write_bytes(zf.read(info))
            print(" ", target.name, target.stat().st_size)
    (dest / "SOURCE.txt").write_text(f"ambientCG CC0\n{url}\n", encoding="utf-8")


def _pil():
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    return Image, ImageDraw, ImageFilter, ImageFont


def bake_ic_top(path: Path, seed: int = 7, label: str = "DUP-PRESENT") -> None:
    """Photoreal-ish epoxy package top (laser etch + mold texture + pin-1)."""
    Image, ImageDraw, ImageFilter, ImageFont = _pil()
    rng = random.Random(seed)
    w = h = 1536
    base = 16 + (seed % 5)
    img = Image.new("RGB", (w, h), (base, base, base + 2))
    draw = ImageDraw.Draw(img)
    # Mold compound grain + slight mottling
    for _ in range(90000):
        x, y = rng.randrange(w), rng.randrange(h)
        c = base - 4 + rng.randrange(18)
        draw.point((x, y), fill=(c, c, min(255, c + 3)))
    # Soft vignette / package crown
    for r in range(40, 0, -1):
        a = 8
        draw.rectangle([r, r, w - r, h - r], outline=(base + a + r // 4, base + a, base + a))
    # Bevel / mold parting line
    draw.rectangle([28, 28, w - 28, h - 28], outline=(48, 48, 52), width=8)
    draw.rectangle([56, 56, w - 56, h - 56], outline=(30, 30, 34), width=3)
    # Pin-1 dimple
    draw.ellipse([78, 78, 148, 148], fill=(200, 200, 205), outline=(90, 90, 95))
    draw.ellipse([92, 92, 134, 134], fill=(28, 28, 32))
    # Laser marking (slightly burned into epoxy)
    try:
        font = ImageFont.truetype("arial.ttf", 72)
        font2 = ImageFont.truetype("arial.ttf", 42)
        font3 = ImageFont.truetype("arial.ttf", 28)
    except Exception:
        font = ImageFont.load_default()
        font2 = font
        font3 = font
    draw.text((170, 210), label, fill=(175, 178, 182), font=font)
    draw.text((172, 212), label, fill=(95, 95, 100), font=font)
    draw.text((170, 300), "SILICON INSIDE", fill=(130, 132, 138), font=font2)
    draw.text((170, 360), f"LOT {rng.randrange(100000, 999999)}  WW{rng.randrange(1,52):02d}", fill=(110, 112, 118), font=font3)
    draw.text((170, 400), "MALAYSIA  Pb-FREE", fill=(100, 102, 108), font=font3)
    # Heat slug / exposed pad window
    draw.rectangle([360, 520, 1180, 1180], outline=(70, 72, 78), width=4)
    for y in range(540, 1160, 5):
        shade = 22 + (y % 14)
        draw.line([(380, y), (1160, y)], fill=(shade, shade + 1, shade + 3), width=2)
    # Micro scratches
    for _ in range(40):
        x0, y0 = rng.randrange(w), rng.randrange(h)
        draw.line([(x0, y0), (x0 + rng.randrange(20, 120), y0 + rng.randrange(-4, 4))], fill=(40, 40, 44), width=1)
    img = img.filter(ImageFilter.GaussianBlur(0.55))
    img.save(path, quality=94)
    if path.name == "ic_top_marking.jpg":
        img.save(path.parent / "ic_photo_top.jpg", quality=94)
    if path.name == "ic_top_marking_b.jpg":
        img.save(path.parent / "ic_photo_top_b.jpg", quality=94)
    print("baked", path)


def bake_die(path: Path, seed: int = 11) -> None:
    """Dense silicon die photomask look — blocks, SRAM arrays, gold pads."""
    Image, ImageDraw, ImageFilter, _Font = _pil()
    rng = random.Random(seed)
    w = h = 1536
    img = Image.new("RGB", (w, h), (38, 32, 55))
    draw = ImageDraw.Draw(img)
    # Fine active-area stipple
    for y in range(0, h, 8):
        for x in range(0, w, 8):
            if rng.random() < 0.42:
                c = 45 + rng.randrange(55)
                draw.rectangle([x, y, x + 7, y + 7], fill=(c, max(0, c - 12), min(255, c + 40)))
    # Macro blocks (CPU / cache / IO)
    blocks = [
        (60, 60, 520, 420),
        (560, 60, 1180, 340),
        (1220, 60, 1480, 520),
        (60, 460, 700, 1100),
        (740, 380, 1480, 900),
        (60, 1140, 700, 1480),
        (740, 940, 1480, 1480),
    ]
    for b in blocks:
        draw.rectangle(b, outline=(195, 185, 230), width=2)
        for _ in range(90):
            x = rng.randrange(b[0] + 8, b[2] - 8)
            y = rng.randrange(b[1] + 8, b[3] - 8)
            draw.rectangle(
                [x, y, x + rng.randrange(3, 22), y + rng.randrange(2, 12)],
                fill=(70 + rng.randrange(40), 55 + rng.randrange(30), 110 + rng.randrange(50)),
            )
        # SRAM-like stripe
        if rng.random() < 0.7:
            for yy in range(b[1] + 20, b[3] - 20, 4):
                draw.line([(b[0] + 16, yy), (b[2] - 16, yy)], fill=(55, 48, 90), width=1)
    # Bond pads gold ring
    for i in range(72):
        if i < 18:
            x, y = 40 + i * 80, 18
        elif i < 36:
            x, y = w - 70, 40 + (i - 18) * 80
        elif i < 54:
            x, y = 40 + (i - 36) * 80, h - 50
        else:
            x, y = 18, 40 + (i - 54) * 80
        draw.rectangle([x, y, x + 36, y + 24], fill=(212, 175, 55))
        draw.rectangle([x + 2, y + 2, x + 34, y + 22], outline=(255, 230, 140))
    # Center laser-etched logo plate
    draw.rectangle([620, 640, 920, 880], fill=(28, 24, 40), outline=(160, 150, 200), width=2)
    img = img.filter(ImageFilter.SMOOTH_MORE)
    img.save(path, quality=94)
    img.save(path.parent / "silicon_die_laser.jpg", quality=94)
    print("baked", path)


def bake_pcb(path: Path, seed: int = 3) -> None:
    Image, ImageDraw, ImageFilter, _Font = _pil()
    rng = random.Random(seed)
    w = h = 2048
    img = Image.new("RGB", (w, h), (11, 55, 32))
    draw = ImageDraw.Draw(img)
    # solder mask grain
    for _ in range(80000):
        x, y = rng.randrange(w), rng.randrange(h)
        g = 8 + rng.randrange(18)
        draw.point((x, y), fill=(11 + g // 3, 45 + g, 28 + g // 2))
    # copper traces
    for _ in range(180):
        x0, y0 = rng.randrange(w), rng.randrange(h)
        x1 = min(w - 1, max(0, x0 + rng.randrange(-400, 400)))
        y1 = y0 if rng.random() < 0.55 else min(h - 1, max(0, y0 + rng.randrange(-400, 400)))
        draw.line([(x0, y0), (x1, y1)], fill=(184, 115, 51), width=rng.choice([3, 4, 5, 7]))
        if rng.random() < 0.4:
            draw.line([(x1, y1), (x1, min(h - 1, max(0, y1 + rng.randrange(-300, 300))))], fill=(184, 115, 51), width=4)
    # vias
    for _ in range(400):
        x, y = rng.randrange(20, w - 20), rng.randrange(20, h - 20)
        r = rng.choice([3, 4, 5, 6])
        draw.ellipse([x - r, y - r, x + r, y + r], fill=(212, 175, 55), outline=(120, 90, 30))
    # silkscreen
    for _ in range(40):
        x, y = rng.randrange(50, w - 200), rng.randrange(50, h - 40)
        draw.rectangle([x, y, x + rng.randrange(60, 160), y + 2], fill=(230, 230, 220))
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    img.save(path, quality=92)
    print("baked", path)


def bake_normal_from_luma(src: Path, dest: Path) -> None:
    Image, _D, ImageFilter, _F = _pil()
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
            inv = 1.0 / math.sqrt(dx * dx + dy * dy + dz * dz)
            op[x, y] = (
                int((dx * inv * 0.5 + 0.5) * 255),
                int((dy * inv * 0.5 + 0.5) * 255),
                int((dz * inv * 0.5 + 0.5) * 255),
            )
    out.save(dest, quality=92)
    print("baked", dest)


def main() -> None:
    import shutil

    for name, url in ZIPS.items():
        try:
            download_zip(name, url)
        except Exception as exc:
            print(f"skip ambientCG {name}: {type(exc).__name__}: {exc}")
    # Local CC0/project metals as backup epoxy/metal looks
    metal_src = ROOT / "public" / "cinema" / "pbr" / "metal_plate"
    metal_dst = OUT / "metal_plate"
    metal_dst.mkdir(parents=True, exist_ok=True)
    if metal_src.is_dir():
        for f in metal_src.glob("*.jpg"):
            shutil.copy2(f, metal_dst / f.name)
            print("copied", f.name)
    sap = ROOT / "public" / "cinema" / "world3026" / "textures" / "sapphire_circuit.jpg"
    if sap.is_file():
        shutil.copy2(sap, OUT / "sapphire_circuit.jpg")
    bake_ic_top(OUT / "ic_top_marking.jpg", label="DUP-PREST")
    bake_ic_top(OUT / "ic_top_marking_b.jpg", seed=19, label="REMOTION-4")
    bake_die(OUT / "silicon_die.jpg")
    bake_pcb(OUT / "pcb_green_traces.jpg")
    bake_normal_from_luma(OUT / "ic_top_marking.jpg", OUT / "ic_top_normal.jpg")
    bake_normal_from_luma(OUT / "pcb_green_traces.jpg", OUT / "pcb_normal.jpg")
    meta = {
        "license": "ambientCG CC0 when present; procedural IC/PCB maps + local project PBR for DUP Presenter",
        "files": sorted(str(p.relative_to(OUT)).replace("\\", "/") for p in OUT.rglob("*") if p.is_file()),
    }
    (OUT / "manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print("DONE", OUT)


if __name__ == "__main__":
    main()
