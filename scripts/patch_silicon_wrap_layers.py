"""Attach Blender layer-pass wrap stack to every silicon_inside_3d slide."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECK = ROOT / "decks" / "dup-presenter-silicon-inside.json"

LAYERS = [
    {"file": "cinema/silicon_inside/layers/L0_skeleton.png", "at": 0.00, "label": "SKELETON"},
    {"file": "cinema/silicon_inside/layers/L1_pcb.png", "at": 0.18, "label": "PCB"},
    {"file": "cinema/silicon_inside/layers/L2_metal.png", "at": 0.36, "label": "METAL"},
    {"file": "cinema/silicon_inside/layers/L3_chips.png", "at": 0.55, "label": "CHIPS"},
    {"file": "cinema/silicon_inside/layers/L4_beauty.png", "at": 0.74, "label": "BEAUTY"},
]


def main() -> None:
    deck = json.loads(DECK.read_text(encoding="utf-8"))
    n = 0
    for s in deck.get("slides") or []:
        if s.get("type") != "silicon_inside_3d":
            continue
        silicon = s.setdefault("silicon", {})
        silicon["wrap_layers"] = LAYERS
        silicon["wrap_mask"] = "cinema/silicon_inside/textures/laser_burn_mask.jpg"
        silicon["hud_title"] = "CINEMA WRAP · RUNWAY/KLING OFFLINE"
        n += 1
    DECK.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"patched {n} slides with {len(LAYERS)} wrap layers -> {DECK}")


if __name__ == "__main__":
    main()
