"""Unit tests for image_studio_ops — any-task job resolver."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "image_studio_ops.py"


def _load():
    name = "image_studio_ops_under_test"
    if name in sys.modules:
        return sys.modules[name]
    scripts = str(ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class ImageStudioOpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load()

    def test_no_source_is_generate(self) -> None:
        self.assertEqual(
            self.mod.resolve_studio_job("космический корабль над городом"),
            "generate",
        )

    def test_source_default_is_edit(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "a.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            self.assertEqual(
                self.mod.resolve_studio_job("добавь красный плащ", source=src),
                "edit",
            )

    def test_generate_verb_ignores_leftover_png(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "console.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            self.assertEqual(
                self.mod.resolve_studio_job(
                    "нарисуй дракона в горах", source=src
                ),
                "generate",
            )

    def test_ui_redesign_words(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "console.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            self.assertEqual(
                self.mod.resolve_studio_job(
                    "редизайн дашборда в современный UI", source=src
                ),
                "ui_redesign",
            )

    def test_explicit_job_wins(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "a.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            self.assertEqual(
                self.mod.resolve_studio_job(
                    "что угодно", source=src, studio_job="generate"
                ),
                "generate",
            )

    def test_catalog(self) -> None:
        cat = self.mod.list_studio_catalog()
        self.assertTrue(cat["ok"])
        self.assertGreaterEqual(len(cat["operations"]), 5)
        self.assertGreaterEqual(len(cat["bridges"]), 3)

    def test_generate_brief_heli_english_no_people(self) -> None:
        brief = self.mod.build_any_generate_brief(
            "создай фантастический вертолет летящий на фоне в горах"
        )
        low = brief.lower()
        self.assertIn("helicopter", low)
        self.assertIn("mountain", low)
        self.assertIn("no people", low)
        self.assertIn("no face", low)
        self.assertIn("no portrait", low)


if __name__ == "__main__":
    unittest.main()
