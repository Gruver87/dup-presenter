"""course_pack — multi-deck lesson manifest."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import course_pack as cp  # noqa: E402


def _deck(slug: str, n_slides: int = 3) -> dict:
    slides = []
    for i in range(1, n_slides):
        slides.append(
            {
                "id": f"s{i}",
                "type": "hero_3d" if i == 1 else "kpi",
                "tag": f"S{i}",
                "title": f"Title {i}",
                "subtitle": f"Sub {i}",
                "voice_text": f"Narration for slide {i}.",
                "pills": [{"name": "QA", "color": "#2563eb"}],
                "cube_faces": ["A", "B", "C", "D", "E", "F"],
                "kpis": [{"value": "1", "label": "unit"}] if i > 1 else None,
            }
        )
    slides.append(
        {
            "id": "outro",
            "type": "outro_3d",
            "tag": "END",
            "title": "Thanks",
            "subtitle": "Bye",
            "voice_text": "Thank you.",
            "url": "github.com/Gruver87/dup-presenter",
            "tagline": "Built with DUP Presenter",
            "badges": [{"name": "DUP", "color": "#00f0ff"}],
            "cube_faces": ["A", "B", "C", "D", "E", "F"],
        }
    )
    # Clean None kpis on hero
    for s in slides:
        if s.get("kpis") is None:
            s.pop("kpis", None)
    return {
        "slug": slug,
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
        "slides": slides,
    }


class CoursePackTests(unittest.TestCase):
    def test_manifest_from_decks(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            decks_dir = root / "decks"
            decks_dir.mkdir()
            d1 = _deck("course-a")
            d2 = _deck("course-b")
            (decks_dir / "course-a.json").write_text(json.dumps(d1), encoding="utf-8")
            (decks_dir / "course-b.json").write_text(json.dumps(d2), encoding="utf-8")
            out_courses = root / "out" / "courses"
            with mock.patch.object(cp, "ROOT", root), mock.patch.object(cp, "DECKS_DIR", decks_dir), mock.patch.object(
                cp, "OUT_COURSES", out_courses
            ):
                res = cp.build_course_pack(
                    "demo-course",
                    ["course-a", "course-b"],
                    title="Demo Course",
                    write_lesson_decks=False,
                    overwrite=True,
                )
            self.assertTrue(res["ok"])
            self.assertEqual(res["lesson_count"], 2)
            man = out_courses / "demo-course" / "course_manifest.json"
            self.assertTrue(man.is_file())
            payload = json.loads(man.read_text(encoding="utf-8"))
            self.assertEqual(payload["course_id"], "demo-course")


if __name__ == "__main__":
    unittest.main()
