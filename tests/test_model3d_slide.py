"""model_3d slide: validation rules and a minimal valid GLB fixture (no network, no real assets)."""

from __future__ import annotations

import copy
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_deck  # noqa: E402
from deck_constants import ALLOWED_TYPES  # noqa: E402

SOURCE_DECK = ROOT / "decks" / "studio-universal-demo-v2.json"


def make_glb_bytes() -> bytes:
    """A minimal valid GLB 2.0: one triangle, JSON chunk + BIN chunk."""
    positions = struct.pack("<9f", 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
        "accessors": [{"bufferView": 0, "componentType": 5126, "count": 3, "type": "VEC3",
                       "min": [0.0, 0.0, 0.0], "max": [1.0, 1.0, 0.0]}],
        "bufferViews": [{"buffer": 0, "byteOffset": 0, "byteLength": len(positions)}],
        "buffers": [{"byteLength": len(positions)}],
    }
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    bin_bytes = positions
    chunks = struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
    chunks += struct.pack("<I4s", len(bin_bytes), b"BIN\x00") + bin_bytes
    header = struct.pack("<4sII", b"glTF", 2, 12 + len(chunks))
    return header + chunks


def base_deck_with_model_slide(model3d: dict) -> dict:
    deck = json.loads(SOURCE_DECK.read_text(encoding="utf-8"))
    template = copy.deepcopy(deck["slides"][0])
    slide = {k: v for k, v in template.items() if k in ("id", "type", "tag", "title", "voice_text", "voice", "num")}
    slide.update({"id": "m3d1", "type": "model_3d", "model3d": model3d})
    slide.setdefault("voice", template.get("voice"))
    deck["slides"] = [slide]
    return deck


class Model3DValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.public = Path(self._tmp.name) / "public"
        (self.public / "models3d").mkdir(parents=True)
        self.good = self.public / "models3d" / "triangle.glb"
        self.good.write_bytes(make_glb_bytes())
        self._patch = mock.patch.object(build_deck, "PUBLIC_DIR", self.public)
        self._patch.start()

    def tearDown(self) -> None:
        self._patch.stop()
        self._tmp.cleanup()

    def _validate(self, model3d: dict, *, check_assets: bool = True) -> None:
        deck = base_deck_with_model_slide(model3d)
        build_deck.validate_deck(deck, check_assets=check_assets)

    def test_type_is_registered(self) -> None:
        self.assertIn("model_3d", ALLOWED_TYPES)

    def test_valid_model_passes(self) -> None:
        self._validate({"model": "models3d/triangle.glb", "scale": 1.5, "rotate_deg_per_sec": 30,
                        "headline": "Модель", "caption": "подпись"})

    def test_defaults_are_accepted(self) -> None:
        self._validate({"model": "models3d/triangle.glb"})

    def test_missing_model_object_is_refused(self) -> None:
        deck = base_deck_with_model_slide({"model": "models3d/triangle.glb"})
        del deck["slides"][0]["model3d"]
        with self.assertRaisesRegex(build_deck.DeckValidationError, "requires a model3d object"):
            build_deck.validate_deck(deck)

    def test_non_glb_extension_is_refused(self) -> None:
        with self.assertRaisesRegex(build_deck.DeckValidationError, "must be a .glb file"):
            self._validate({"model": "models3d/triangle.obj"}, check_assets=False)

    def test_missing_file_is_refused_when_checking_assets(self) -> None:
        with self.assertRaisesRegex(build_deck.DeckValidationError, "asset not found"):
            self._validate({"model": "models3d/absent.glb"})

    def test_missing_file_is_allowed_only_without_asset_check(self) -> None:
        self._validate({"model": "models3d/absent.glb"}, check_assets=False)

    def test_invalid_glb_magic_is_refused(self) -> None:
        (self.public / "models3d" / "fake.glb").write_bytes(b"NOPE" + b"\x00" * 64)
        with self.assertRaisesRegex(build_deck.DeckValidationError, "not a valid GLB"):
            self._validate({"model": "models3d/fake.glb"})

    def test_path_traversal_is_refused(self) -> None:
        for bad in ("../models3d/triangle.glb", "/abs/triangle.glb", "models3d\\..\\x.glb", "C:/x.glb"):
            with self.subTest(path=bad):
                with self.assertRaises(build_deck.DeckValidationError):
                    self._validate({"model": bad}, check_assets=False)

    def test_scale_bounds(self) -> None:
        for bad in (0.05, 5.5, "big", True):
            with self.subTest(scale=bad):
                with self.assertRaisesRegex(build_deck.DeckValidationError, "scale"):
                    self._validate({"model": "models3d/triangle.glb", "scale": bad})

    def test_rotation_bounds(self) -> None:
        with self.assertRaisesRegex(build_deck.DeckValidationError, "rotate_deg_per_sec"):
            self._validate({"model": "models3d/triangle.glb", "rotate_deg_per_sec": 720})

    def test_empty_text_fields_are_refused(self) -> None:
        with self.assertRaisesRegex(build_deck.DeckValidationError, "headline"):
            self._validate({"model": "models3d/triangle.glb", "headline": "   "})

    def test_material_preset_default_raw_accepted(self) -> None:
        self._validate({"model": "models3d/triangle.glb"})

    def test_material_preset_cyber_crystal_accepted(self) -> None:
        self._validate({"model": "models3d/triangle.glb", "material_preset": "cyber_crystal"})

    def test_material_preset_all_allowed(self) -> None:
        for preset in ("cyber_crystal", "liquid_chrome", "neon_glass", "raw"):
            with self.subTest(preset=preset):
                self._validate({"model": "models3d/triangle.glb", "material_preset": preset})

    def test_material_preset_unknown_refused(self) -> None:
        with self.assertRaisesRegex(build_deck.DeckValidationError, "material_preset"):
            self._validate({"model": "models3d/triangle.glb", "material_preset": "gold_foil"})


class GlbFixtureTests(unittest.TestCase):
    def test_fixture_has_glb_header_and_declared_length(self) -> None:
        data = make_glb_bytes()
        magic, version, length = struct.unpack("<4sII", data[:12])
        self.assertEqual(magic, b"glTF")
        self.assertEqual(version, 2)
        self.assertEqual(length, len(data))


if __name__ == "__main__":
    unittest.main()
