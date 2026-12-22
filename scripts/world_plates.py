"""Local Cycles world plates. The renderer uses a plate only when the PNG exists."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLATE_DIR = ROOT / "public" / "visual" / "worlds"
MIN_PLATE_BYTES = 40_000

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


def plate_relpath(world: str, aspect: str) -> str:
    kind = "portrait" if aspect == "9:16" else "landscape"
    return f"visual/worlds/{world}_{kind}.png"


def plate_path(world: str, aspect: str) -> Path:
    return ROOT / "public" / plate_relpath(world, aspect)


def plate_ready(world: str, aspect: str) -> bool:
    path = plate_path(world, aspect)
    return path.is_file() and path.stat().st_size >= MIN_PLATE_BYTES


def attach_world_plate(resolved: dict) -> dict:
    """Set world_plate when the Cycles PNG for this theme and aspect is on disk."""
    theme = str(resolved.get("theme") or "neon_cyber")
    aspect = str(resolved.get("aspect") or "16:9")
    world = THEME_WORLD.get(theme)
    if world and world in PLATED_WORLDS and plate_ready(world, aspect):
        resolved["world_plate"] = plate_relpath(world, aspect)
        resolved["world_plate_kind"] = "cycles_still"
    else:
        resolved.pop("world_plate", None)
        resolved.pop("world_plate_kind", None)
    return resolved
