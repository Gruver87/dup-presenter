"""PPTX twin export (deck → editable Office file)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from export_pptx import PptxExportError, deck_to_pptx, export_deck_pptx  # noqa: E402
from office_deck import deck_from_pptx  # noqa: E402


def _tiny_deck() -> dict:
    return {
        "slug": "pptx-twin-demo",
        "lang": "en",
        "brand": "DUP LABS",
        "theme": "corporate_blue",
        "aspect": "16:9",
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "voice": {
            "engine": "kokoro_v1",
            "lang": "en",
            "speaker": "am_michael",
            "rate": "96%",
            "ambient_volume": 0.08,
            "mode": "single",
        },
        "slides": [
            {
                "id": "s1",
                "type": "hero_3d",
                "tag": "INTRO",
                "title": "Product Launch",
                "subtitle": "Ship with review",
                "voice_text": "Welcome to the product launch overview.",
                "pills": [{"name": "QA", "color": "#2563eb"}],
                "cube_faces": ["DUP", "SHIP", "QA", "MP4", "PPTX", "LIVE"],
            },
            {
                "id": "s2",
                "type": "kpi",
                "tag": "METRICS",
                "title": "Signals",
                "subtitle": "Measured on disk",
                "voice_text": "Here are the core metrics.",
                "kpis": [{"value": "16", "label": "LUFS target"}, {"value": "1080p", "label": "Master"}],
            },
            {
                "id": "outro",
                "type": "outro_3d",
                "tag": "END",
                "title": "Thanks",
                "subtitle": "Questions welcome",
                "voice_text": "Thank you for watching.",
            },
        ],
    }


class ExportPptxTests(unittest.TestCase):
    def test_roundtrip_text(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            pptx = Path(td) / "twin.pptx"
            res = deck_to_pptx(_tiny_deck(), pptx)
            self.assertTrue(res["ok"])
            self.assertTrue(pptx.is_file())
            self.assertGreater(pptx.stat().st_size, 800)
            with zipfile.ZipFile(pptx) as z:
                names = z.namelist()
                self.assertIn("ppt/slides/slide1.xml", names)
                self.assertIn("ppt/notesSlides/notesSlide1.xml", names)
                notes = z.read("ppt/notesSlides/notesSlide1.xml").decode("utf-8")
                self.assertIn("Welcome to the product launch", notes)
            # Re-import must see titles (stdlib parser).
            imported = deck_from_pptx(pptx, slug="roundtrip")
            titles = [s.get("title") for s in imported["slides"] if s.get("type") == "hero_3d"]
            self.assertTrue(any(t and "Product Launch" in str(t) for t in titles))

    def test_refuse_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            deck_path = Path(td) / "pptx-twin-demo.json"
            deck_path.write_text(json.dumps(_tiny_deck()), encoding="utf-8")
            out = Path(td) / "out.pptx"
            export_deck_pptx(deck_path, out=out, overwrite=True)
            with self.assertRaises(PptxExportError):
                export_deck_pptx(deck_path, out=out, overwrite=False)


if __name__ == "__main__":
    unittest.main()
