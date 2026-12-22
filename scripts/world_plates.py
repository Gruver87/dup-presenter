"""Local world plates. A photo or Cycles still is used only when the file is on disk."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLATE_DIR = ROOT / "public" / "visual" / "worlds"
PHOTO_DIR = ROOT / "public" / "visual" / "photos"
MIN_PLATE_BYTES = 40_000
PHOTO_SUFFIXES = (".jpg", ".jpeg", ".png", ".webp")

# Same pin as src/composition/illustratedBackdrop.tsx SIGNATURE_WORLD.
THEME_WORLD: dict[str, str] = {
    "neon_cyber": "night_city",
    "cyber_magenta": "magenta_lane",
    "deep_ocean": "deep_tide",
    "sunset_orange": "dune_dusk",
    "aurora_purple": "pine_ridge",
    "cosmic_radar": "observatory",
    "quantum_ledger": "ledger_hall",
    "terminal_green": "blueprint",
    "mono_graphite": "graphite_room",
    "neural_desk": "neural_loft",
    "paper_warm": "paper_atelier",
    "corporate_blue": "glass_atrium",
    "minimal_light": "morning_terrace",
    "obsidian_gold": "gold_hall",
    "glacier_signal": "ice_field",
    "ember_ink": "ember_room",
    "matcha_noir": "matcha_court",
    "porcelain_ink": "porcelain_hall",
    "sage_studio": "sage_court",
}

# Only worlds whose inspected Cycles still is used as a slide plate.
# Other scenes in build_world_plates.py stay unattached until a still is accepted.
PLATED_WORLDS: tuple[str, ...] = ("gold_hall",)


def plate_kind(aspect: str) -> str:
    if aspect == "9:16":
        return "portrait"
    if aspect == "1:1":
        return "square"
    return "landscape"


def plate_relpath(world: str, aspect: str) -> str:
    return f"visual/worlds/{world}_{plate_kind(aspect)}.png"


def plate_path(world: str, aspect: str) -> Path:
    return ROOT / "public" / plate_relpath(world, aspect)


def plate_ready(world: str, aspect: str) -> bool:
    path = plate_path(world, aspect)
    if path.is_file() and path.stat().st_size >= MIN_PLATE_BYTES:
        return True
    # A square deck may cover-crop the accepted landscape Cycles still.
    if aspect == "1:1":
        landscape = plate_path(world, "16:9")
        return landscape.is_file() and landscape.stat().st_size >= MIN_PLATE_BYTES
    return False


def cycles_relpath(world: str, aspect: str) -> str | None:
    path = plate_path(world, aspect)
    if path.is_file() and path.stat().st_size >= MIN_PLATE_BYTES:
        return plate_relpath(world, aspect)
    if aspect == "1:1":
        landscape = plate_path(world, "16:9")
        if landscape.is_file() and landscape.stat().st_size >= MIN_PLATE_BYTES:
            return plate_relpath(world, "16:9")
    return None


def photo_path(world: str, aspect: str) -> Path | None:
    kind = plate_kind(aspect)
    for suffix in PHOTO_SUFFIXES:
        candidate = PHOTO_DIR / f"{world}_{kind}{suffix}"
        if candidate.is_file() and candidate.stat().st_size >= MIN_PLATE_BYTES:
            return candidate
    return None


def photo_relpath(world: str, aspect: str) -> str | None:
    path = photo_path(world, aspect)
    if path is None:
        return None
    return f"visual/photos/{path.name}"


def attach_world_plate(resolved: dict) -> dict:
    """Set world_plate when a local photo or accepted Cycles PNG is on disk.

    A photograph is used only when the operator placed that file. A Cycles still
    stays labeled as a path-traced plate, not as a photograph. Missing files keep
    the illustrated world.
    """
    theme = str(resolved.get("theme") or "neon_cyber")
    aspect = str(resolved.get("aspect") or "16:9")
    world = THEME_WORLD.get(theme)
    resolved.pop("world_plate", None)
    resolved.pop("world_plate_kind", None)
    if not world:
        return resolved
    photo = photo_relpath(world, aspect)
    if photo:
        resolved["world_plate"] = photo
        resolved["world_plate_kind"] = "photo"
        return resolved
    if world in PLATED_WORLDS:
        cycles = cycles_relpath(world, aspect)
        if cycles:
            resolved["world_plate"] = cycles
            resolved["world_plate_kind"] = "cycles_still"
    return resolved


def plate_status() -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for theme, world in THEME_WORLD.items():
        rows.append(
            {
                "theme": theme,
                "world": world,
                "photo_landscape": photo_relpath(world, "16:9"),
                "photo_portrait": photo_relpath(world, "9:16"),
                "photo_square": photo_relpath(world, "1:1"),
                "cycles_landscape": cycles_relpath(world, "16:9") if world in PLATED_WORLDS else None,
                "cycles_portrait": cycles_relpath(world, "9:16") if world in PLATED_WORLDS else None,
            }
        )
    return rows
