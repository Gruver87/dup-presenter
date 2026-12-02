"""Fail-closed validation tests for the `universe_inside_3d` slide type."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from build_deck import DeckValidationError, validate_deck  # noqa: E402


def _minimal_valid_deck() -> dict:
    return {
        "slug": "test-u3d",
        "lang": "ru",
        "brand": "DUP LABS",
        "theme": "quantum_ledger",
        "aspect": "16:9",
        "slides": [
            {
                "id": "u0",
                "type": "universe_inside_3d",
                "tag": "PROLOGUE",
                "title": "Закон Fail-Closed",
                "voice_text": "Проверка объёмной сцены.",
                "universe3d": {
                    "scene": "u0_genesis_universe",
                    "badge": "360° INSIDE",
                    "shots": [
                        {"src": "cinema/u_00_genesis_pulse.mp4", "duration_sec": 12.0, "clip_duration_sec": 12.04}
                    ],
                    "gallery_frames": ["cinema/universe3d_frames/u0_0.jpg"],
                },
            }
        ],
    }


class TestUniverseInside3DValidation(unittest.TestCase):
    def test_valid_deck_passes_with_assets(self) -> None:
        validate_deck(_minimal_valid_deck(), check_assets=True)

    def test_unknown_scene_fails_closed(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["scene"] = "u99_nonexistent"
        with self.assertRaises(DeckValidationError):
            validate_deck(d, check_assets=False)

    def test_missing_shots_fails_closed(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["shots"] = []
        with self.assertRaises(DeckValidationError):
            validate_deck(d, check_assets=False)

    def test_path_traversal_fails_closed(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["shots"][0]["src"] = "../secret.mp4"
        with self.assertRaises(DeckValidationError):
            validate_deck(d, check_assets=False)

    def test_missing_asset_fails_closed(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["shots"][0]["src"] = "cinema/does_not_exist_999.mp4"
        with self.assertRaises(DeckValidationError):
            validate_deck(d, check_assets=True)

    def test_unknown_deck_floor_fails_closed(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["deck_floor"] = "obsidian_glass_typo"
        with self.assertRaises(DeckValidationError):
            validate_deck(d, check_assets=False)

    def test_glass_deck_accepted(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["deck_floor"] = "glass_deck"
        validate_deck(d, check_assets=False)

    def test_cinema_live_clip_sec_bounds(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["deck_floor"] = "cinema_live"
        d["slides"][0]["universe3d"]["deck_floor_clip_sec"] = 0.5
        with self.assertRaises(DeckValidationError):
            validate_deck(d, check_assets=False)

    def test_production_deck_validates_cleanly(self) -> None:
        deck_path = ROOT / "decks" / "dup-labs-universe-3d-inside.json"
        self.assertTrue(deck_path.is_file(), f"Missing deck: {deck_path}")
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        self.assertEqual(len(deck["slides"]), 12)
        validate_deck(copy.deepcopy(deck), check_assets=True)

    def test_export_blender_stage_supports_all_six_presets_dry_run(self) -> None:
        from blender_stage_export import export_blender_stage
        from blender_universe_scene import BLENDER_UNIVERSE_3D_SCENE_TEMPLATE

        # Generated Blender Python scene template must parse cleanly
        compile(BLENDER_UNIVERSE_3D_SCENE_TEMPLATE, "blender_universe_scene_template.py", "exec")

        deck_path = ROOT / "decks" / "dup-labs-universe-3d-inside.json"
        for sid in ("u0", "u1", "u3", "u6", "u8", "u10"):
            res = export_blender_stage(
                deck_path,
                slide_id=sid,
                engine="cycles",
                samples=24,
                still_frame=180,
                write=False,
            )
            self.assertTrue(res["ok"], f"dry-run failed for {sid}")
            self.assertEqual(res["slide_id"], sid)
            self.assertEqual(res["frame_range"], [180, 180])


if __name__ == "__main__":
    unittest.main()
