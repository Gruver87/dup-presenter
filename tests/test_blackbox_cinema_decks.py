"""BlackBox sibling cinema decks — validate structure; no borrowed plates."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import build_deck  # noqa: E402

DECKS = [
    ROOT / "decks" / "dup-blackbox-cinema-en.json",
    ROOT / "decks" / "dup-blackbox-cinema-ru.json",
]


class TestBlackBoxCinemaDecks(unittest.TestCase):
    def test_decks_validate_with_assets(self) -> None:
        for path in DECKS:
            with self.subTest(deck=path.name):
                deck = json.loads(path.read_text(encoding="utf-8"))
                self.assertTrue(str(deck.get("slug", "")).startswith("dup-blackbox-cinema-"))
                # No cinema_clip until product HD plates exist (fail-closed honesty).
                for slide in deck.get("slides") or []:
                    self.assertNotEqual(
                        slide.get("type"),
                        "cinema_clip",
                        msg="BlackBox cinema must not reference missing/borrowed plates",
                    )
                build_deck.validate_deck(deck, check_assets=True)

    def test_credits_point_at_blackbox_repo(self) -> None:
        for path in DECKS:
            deck = json.loads(path.read_text(encoding="utf-8"))
            credits = "\n".join(deck.get("credits_lines") or [])
            self.assertIn("github.com/Gruver87/dup-blackbox", credits)
            self.assertNotIn("PASS", credits.replace("≠ PASS", "").replace("не PASS", ""))


if __name__ == "__main__":
    unittest.main()
