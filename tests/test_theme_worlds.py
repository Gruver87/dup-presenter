"""Every catalog theme must keep one illustrated world, including on later slides."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKDROP = (ROOT / "src" / "composition" / "illustratedBackdrop.tsx").read_text(encoding="utf-8")

import sys

sys.path.insert(0, str(ROOT / "scripts"))
from theme_catalog import THEME_IDS  # noqa: E402


class ThemeWorldTests(unittest.TestCase):
    def test_every_theme_has_a_pinned_world(self) -> None:
        block = re.search(r"const SIGNATURE_WORLD: Record<string, WorldId> = \{([\s\S]*?)\};", BACKDROP)
        self.assertIsNotNone(block)
        pinned = dict(re.findall(r"([a-z0-9_]+):\s*\"([a-z0-9_]+)\"", block.group(1)))
        self.assertEqual(sorted(pinned), sorted(THEME_IDS))
        self.assertEqual(len(set(pinned.values())), len(THEME_IDS))

    def test_portrait_renderer_covers_pinned_worlds(self) -> None:
        block = re.search(r"const SIGNATURE_WORLD: Record<string, WorldId> = \{([\s\S]*?)\};", BACKDROP)
        self.assertIsNotNone(block)
        worlds = set(re.findall(r":\s*\"([a-z0-9_]+)\"", block.group(1)))
        for world in worlds:
            with self.subTest(world=world):
                self.assertIn(f'world === "{world}"', BACKDROP)


if __name__ == "__main__":
    unittest.main()
