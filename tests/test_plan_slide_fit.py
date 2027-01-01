"""Plan slide-count fit: an overlong model reply is trimmed, not failed blindly."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import plan_deck  # noqa: E402


def _slide(kind: str) -> dict:
    return {"type": kind, "title": kind}


class PlanSlideFitTests(unittest.TestCase):
    def test_thirteen_slides_trim_to_requested_twelve(self) -> None:
        slides = [_slide("hero_3d")] + [_slide("timeline")] * 11 + [_slide("outro_3d")]
        self.assertEqual(len(slides), 13)
        fitted = plan_deck.fit_plan_slide_count({"title": "T", "slides": slides}, slides_n=12)
        kept = fitted["slides"]
        self.assertEqual(len(kept), 12)
        self.assertEqual(kept[0]["type"], "hero_3d")
        self.assertEqual(kept[-1]["type"], "outro_3d")

    def test_short_plan_is_not_padded(self) -> None:
        slides = [_slide("hero_3d"), _slide("timeline"), _slide("outro_3d")]
        fitted = plan_deck.fit_plan_slide_count({"slides": slides}, slides_n=12)
        self.assertEqual(len(fitted["slides"]), 3)

    def test_russian_voice_is_normalized_before_validation(self) -> None:
        plan = {"slides": [{"type": "hero_3d", "voice_text": "GitHub and Python работают локально."}]}
        fitted = plan_deck.normalize_ru_plan_voice(plan)
        voice = fitted["slides"][0]["voice_text"]
        self.assertNotRegex(voice, r"[A-Za-z]")
        self.assertIn("гитхаб", voice.lower())

    def test_count_error_names_the_actual_length(self) -> None:
        facts = {"code": [], "images": [], "docs": []}
        plan = {"slides": [_slide("hero_3d")] * 13}
        errors = plan_deck.validate_plan(plan, facts, recordings=set())
        self.assertTrue(any("got 13" in err for err in errors))


if __name__ == "__main__":
    unittest.main()
