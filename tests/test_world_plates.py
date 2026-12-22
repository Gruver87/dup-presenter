"""Cycles world plates attach only when the PNG is actually on disk."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import world_plates  # noqa: E402


class WorldPlateTests(unittest.TestCase):
    def test_missing_plate_is_not_attached(self) -> None:
        resolved = {"theme": "obsidian_gold", "aspect": "16:9", "world_plate": "stale.png"}
        with tempfile.TemporaryDirectory() as tmp:
            original = world_plates.ROOT
            world_plates.ROOT = Path(tmp)
            try:
                world_plates.attach_world_plate(resolved)
            finally:
                world_plates.ROOT = original
        self.assertNotIn("world_plate", resolved)
        self.assertNotIn("world_plate_kind", resolved)

    def test_ready_plate_is_attached(self) -> None:
        resolved = {"theme": "obsidian_gold", "aspect": "16:9"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plate = root / "public" / "visual" / "worlds" / "gold_hall_landscape.png"
            plate.parent.mkdir(parents=True)
            plate.write_bytes(b"\x89PNG" + b"0" * world_plates.MIN_PLATE_BYTES)
            original = world_plates.ROOT
            world_plates.ROOT = root
            try:
                world_plates.attach_world_plate(resolved)
            finally:
                world_plates.ROOT = original
        self.assertEqual(resolved["world_plate"], "visual/worlds/gold_hall_landscape.png")
        self.assertEqual(resolved["world_plate_kind"], "cycles_still")

    def test_unaccepted_world_is_not_attached(self) -> None:
        resolved = {"theme": "porcelain_ink", "aspect": "16:9"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            plate = root / "public" / "visual" / "worlds" / "porcelain_hall_landscape.png"
            plate.parent.mkdir(parents=True)
            plate.write_bytes(b"\x89PNG" + b"0" * world_plates.MIN_PLATE_BYTES)
            original = world_plates.ROOT
            world_plates.ROOT = root
            try:
                world_plates.attach_world_plate(resolved)
            finally:
                world_plates.ROOT = original
        self.assertNotIn("world_plate", resolved)

    def test_photo_beats_cycles_and_stays_labeled_photo(self) -> None:
        resolved = {"theme": "obsidian_gold", "aspect": "16:9"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            photo = root / "public" / "visual" / "photos" / "gold_hall_landscape.jpg"
            photo.parent.mkdir(parents=True)
            photo.write_bytes(b"\xff\xd8" + b"0" * world_plates.MIN_PLATE_BYTES)
            plate = root / "public" / "visual" / "worlds" / "gold_hall_landscape.png"
            plate.parent.mkdir(parents=True)
            plate.write_bytes(b"\x89PNG" + b"0" * world_plates.MIN_PLATE_BYTES)
            original_root = world_plates.ROOT
            original_photo = world_plates.PHOTO_DIR
            world_plates.ROOT = root
            world_plates.PHOTO_DIR = root / "public" / "visual" / "photos"
            try:
                world_plates.attach_world_plate(resolved)
            finally:
                world_plates.ROOT = original_root
                world_plates.PHOTO_DIR = original_photo
        self.assertEqual(resolved["world_plate"], "visual/photos/gold_hall_landscape.jpg")
        self.assertEqual(resolved["world_plate_kind"], "photo")

    def test_missing_photo_does_not_invent_one(self) -> None:
        resolved = {"theme": "glacier_signal", "aspect": "9:16"}
        with tempfile.TemporaryDirectory() as tmp:
            original_root = world_plates.ROOT
            original_photo = world_plates.PHOTO_DIR
            world_plates.ROOT = Path(tmp)
            world_plates.PHOTO_DIR = Path(tmp) / "public" / "visual" / "photos"
            try:
                world_plates.attach_world_plate(resolved)
            finally:
                world_plates.ROOT = original_root
                world_plates.PHOTO_DIR = original_photo
        self.assertNotIn("world_plate", resolved)

    def test_theme_map_matches_backdrop(self) -> None:
        backdrop = (ROOT / "src" / "composition" / "illustratedBackdrop.tsx").read_text(encoding="utf-8")
        for theme, world in world_plates.THEME_WORLD.items():
            self.assertIn(f'{theme}: "{world}"', backdrop)
        self.assertIn("DECK.world_plate", backdrop)


if __name__ == "__main__":
    unittest.main()
