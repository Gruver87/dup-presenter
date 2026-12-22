"""Theme catalog, TypeScript palettes, and light/dark mode stay in lockstep."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from director_presets import DIRECTOR_PRESETS  # noqa: E402
from theme_catalog import THEME_CATALOG, THEME_IDS  # noqa: E402

THEMES_TS = (ROOT / "src" / "themes.ts").read_text(encoding="utf-8")


def _ts_ids() -> list[str]:
    block = re.search(r"export type ThemeId =([\s\S]*?);", THEMES_TS)
    if not block:
        raise AssertionError("ThemeId union not found")
    return re.findall(r'"([a-z0-9_]+)"', block.group(1))


def _ts_mode(theme_id: str) -> str:
    m = re.search(rf'\n  {theme_id}: \{{[\s\S]*?\n    mode: "(dark|light)",', THEMES_TS)
    if not m:
        raise AssertionError(f"mode missing for {theme_id}")
    return m.group(1)


class ThemeParityTests(unittest.TestCase):
    def test_python_and_typescript_ids_match(self) -> None:
        self.assertEqual(list(THEME_IDS), _ts_ids())

    def test_catalog_mode_matches_typescript(self) -> None:
        for row in THEME_CATALOG:
            with self.subTest(theme=row["id"]):
                self.assertEqual(row["mode"], _ts_mode(row["id"]))

    def test_director_presets_use_known_themes(self) -> None:
        for preset_id, preset in DIRECTOR_PRESETS.items():
            with self.subTest(preset=preset_id):
                self.assertIn(preset["theme"], THEME_IDS)


if __name__ == "__main__":
    unittest.main()
