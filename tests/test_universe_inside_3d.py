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

PUBLIC = ROOT / "public"
# Minimal stubs so check_assets=True works on clean CI (cinema/ is gitignored).
_FIXTURE_SHOT = PUBLIC / "cinema" / "u_00_genesis_pulse.mp4"
_FIXTURE_FRAME = PUBLIC / "cinema" / "universe3d_frames" / "u0_0.jpg"
_FIXTURE_SKYBOX = PUBLIC / "cinema" / "universe3d_skybox_360.jpg"
_JPEG_1X1 = (
    b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
    b"\xff\xdb\x00C\x00\x08\x06\x06\x07\x06\x05\x08\x07\x07\x07\t\t"
    b"\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14\x1d\x1a"
    b"\x1f\x1e\x1d\x1a\x1c\x1c $.\' \",#\x1c\x1c(7),01444\x1f\'9=82<.342"
    b"\xff\xc0\x00\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00"
    b"\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00"
    b"\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b"
    b"\xff\xc4\x00\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04"
    b"\x04\x00\x00\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06\x13Qa\x07"
    b"\"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1\xf0$3br\x82\t\n\x16\x17"
    b"\x18\x19\x1a%&\'()*456789:CDEFGHIJSTUVWXYZcdefghijstuvwxyz\x83\x84"
    b"\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95\x96\x97\x98\x99\x9a\xa2\xa3"
    b"\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2"
    b"\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda"
    b"\xe1\xe2\xe3\xe4\xe5\xe6\xe7\xe8\xe9\xea\xf1\xf2\xf3\xf4\xf5\xf6\xf7"
    b"\xf8\xf9\xfa\xff\xda\x00\x08\x01\x01\x00\x00?\x00\xaa\xff\xd9"
)


def _cinema_pack_present() -> bool:
    return _FIXTURE_SKYBOX.is_file() and _FIXTURE_SKYBOX.stat().st_size > 2048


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
                        {
                            "src": "cinema/u_00_genesis_pulse.mp4",
                            "duration_sec": 12.0,
                            "clip_duration_sec": 12.04,
                        }
                    ],
                    "gallery_frames": ["cinema/universe3d_frames/u0_0.jpg"],
                },
            }
        ],
    }


class TestUniverseInside3DValidation(unittest.TestCase):
    _created: list[Path]

    @classmethod
    def setUpClass(cls) -> None:
        cls._created = []
        # Tiny placeholders only when the real cinema pack is absent (CI).
        if not _cinema_pack_present():
            for path, payload in (
                (_FIXTURE_SHOT, b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"),
                (_FIXTURE_FRAME, _JPEG_1X1),
                (_FIXTURE_SKYBOX, _JPEG_1X1),
            ):
                path.parent.mkdir(parents=True, exist_ok=True)
                if not path.is_file():
                    path.write_bytes(payload)
                    cls._created.append(path)

    @classmethod
    def tearDownClass(cls) -> None:
        for path in reversed(cls._created):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass

    def test_type_is_registered(self) -> None:
        from deck_constants import ALLOWED_TYPES

        self.assertIn("universe_inside_3d", ALLOWED_TYPES)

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

    def test_material_preset_cyber_crystal_accepted(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["material_preset"] = "cyber_crystal"
        validate_deck(d, check_assets=False)

    def test_material_preset_unknown_refused(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["material_preset"] = "soap_bubble"
        with self.assertRaises(DeckValidationError):
            validate_deck(d, check_assets=False)

    def test_cinema_live_clip_sec_bounds(self) -> None:
        d = _minimal_valid_deck()
        d["slides"][0]["universe3d"]["deck_floor"] = "cinema_live"
        d["slides"][0]["universe3d"]["deck_floor_clip_sec"] = 0.5
        with self.assertRaises(DeckValidationError):
            validate_deck(d, check_assets=False)

    def test_production_deck_schema_validates(self) -> None:
        deck_path = ROOT / "decks" / "dup-labs-universe-3d-inside.json"
        self.assertTrue(deck_path.is_file(), f"Missing deck: {deck_path}")
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        self.assertEqual(len(deck["slides"]), 12)
        # Schema/paths without requiring the gitignored cinema pack on CI.
        validate_deck(copy.deepcopy(deck), check_assets=False)
        floors = {
            (s.get("universe3d") or {}).get("deck_floor")
            for s in deck["slides"]
            if s.get("type") == "universe_inside_3d"
        }
        self.assertIn("glass_deck", floors)

    @unittest.skipUnless(
        _cinema_pack_present(),
        "local cinema pack required (public/cinema gitignored)",
    )
    def test_production_deck_validates_with_assets(self) -> None:
        deck_path = ROOT / "decks" / "dup-labs-universe-3d-inside.json"
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        validate_deck(copy.deepcopy(deck), check_assets=True)

    @unittest.skipUnless(
        _cinema_pack_present(),
        "local cinema pack required for blender export dry-run",
    )
    def test_export_blender_stage_supports_all_six_presets_dry_run(self) -> None:
        from blender_stage_export import export_blender_stage
        from blender_universe_scene import BLENDER_UNIVERSE_3D_SCENE_TEMPLATE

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

    def test_blender_universe_template_compiles(self) -> None:
        from blender_universe_scene import BLENDER_UNIVERSE_3D_SCENE_TEMPLATE

        compile(BLENDER_UNIVERSE_3D_SCENE_TEMPLATE, "blender_universe_scene_template.py", "exec")


if __name__ == "__main__":
    unittest.main()
