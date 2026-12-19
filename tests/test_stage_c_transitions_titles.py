"""Tests for Stage C: glitch-cut transition, Lower Thirds, before_after slide, minimal & highlight captions."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck  # noqa: E402
from deck_constants import ALLOWED_CAPTION_STYLES, ALLOWED_TRANSITIONS, ALLOWED_TYPES  # noqa: E402


class TestStageCValidation(unittest.TestCase):
    def test_glitch_cut_transition_and_caption_styles_allowed(self) -> None:
        self.assertIn("glitch-cut", ALLOWED_TRANSITIONS)
        self.assertEqual(build_deck.CINEMATIC_TRANSITION_SFX["glitch-cut"], "impact")
        self.assertTrue({"box", "karaoke", "bold", "minimal", "highlight"}.issubset(ALLOWED_CAPTION_STYLES))
        self.assertIn("before_after", ALLOWED_TYPES)

    def test_before_after_and_lower_third_validate_cleanly(self) -> None:
        deck = {
            "slug": "stage-c-ok",
            "brand": "DUP Labs",
            "lang": "en",
            "caption_style": "highlight",
            "transition": {"style": "glitch-cut", "frames": 10},
            "slides": [
                {
                    "id": "s1",
                    "type": "before_after",
                    "title": "Render Quality",
                    "voice_text": "Compare standard and high quality output.",
                    "transition": "glitch-cut",
                    "lower_third": {"name": "Uladzimir Dabranski", "role": "DUP Labs", "badge": "FOUNDER", "duration_sec": 4.5},
                    "before_after": {
                        "before_label": "Standard",
                        "after_label": "High (--hq)",
                        "before_points": ["14 Mbps", "Single pass"],
                        "after_points": ["22 Mbps", "+7.16% sharper"],
                        "verdict": "Broadcast H.264 PASS",
                    },
                }
            ],
        }
        build_deck.validate_deck(deck)

    def test_before_after_and_lower_third_fail_closed(self) -> None:
        base = {"slug": "bad-c", "brand": "DUP", "lang": "en", "slides": []}
        # Missing before_after payload
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck({
                **base,
                "slides": [{"id": "s1", "type": "before_after", "title": "X", "voice_text": "Hi."}],
            })
        # Traversal in before_image
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck({
                **base,
                "slides": [{
                    "id": "s1",
                    "type": "before_after",
                    "title": "X",
                    "voice_text": "Hi.",
                    "before_after": {"before_label": "A", "after_label": "B", "before_image": "../etc/passwd", "after_image": "a.png"},
                }],
            })
        # Empty lower_third.name
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck({
                **base,
                "slides": [{
                    "id": "s1",
                    "type": "hero_3d",
                    "title": "X",
                    "voice_text": "Hi.",
                    "lower_third": {"name": "   "},
                }],
            })
        # Out of range lower_third.duration_sec
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck({
                **base,
                "slides": [{
                    "id": "s1",
                    "type": "hero_3d",
                    "title": "X",
                    "voice_text": "Hi.",
                    "lower_third": {"name": "Alice", "duration_sec": 99},
                }],
            })


if __name__ == "__main__":
    unittest.main()
