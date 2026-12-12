"""BlackBox sibling cinema decks — validate structure; own plates only."""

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
OWN_PLATES = (
    "cinema/dup_11_blackbox_hd.mp4",
    "cinema/dup_11_blackbox_b_hd.mp4",
)
FORBIDDEN_PREFIXES = (
    "cinema/dup_09_",
    "cinema/dup_10_",
)


class TestBlackBoxCinemaDecks(unittest.TestCase):
    def test_decks_validate_with_assets(self) -> None:
        for path in DECKS:
            with self.subTest(deck=path.name):
                deck = json.loads(path.read_text(encoding="utf-8"))
                self.assertTrue(str(deck.get("slug", "")).startswith("dup-blackbox-cinema-"))
                clip_srcs: list[str] = []
                for slide in deck.get("slides") or []:
                    if slide.get("type") != "cinema_clip":
                        continue
                    shots = ((slide.get("cinema") or {}).get("shots")) or []
                    for shot in shots:
                        src = str(shot.get("src") or "")
                        clip_srcs.append(src)
                        for bad in FORBIDDEN_PREFIXES:
                            self.assertFalse(
                                src.startswith(bad),
                                msg=f"borrowed sibling plate forbidden: {src}",
                            )
                self.assertTrue(clip_srcs, msg="HD plates exist — cinema_clip required")
                for plate in OWN_PLATES:
                    self.assertIn(plate, clip_srcs)
                build_deck.validate_deck(deck, check_assets=True)

    def test_credits_point_at_blackbox_repo(self) -> None:
        for path in DECKS:
            deck = json.loads(path.read_text(encoding="utf-8"))
            credits = "\n".join(deck.get("credits_lines") or [])
            self.assertIn("github.com/Gruver87/dup-blackbox", credits)
            self.assertNotIn("PASS", credits.replace("≠ PASS", "").replace("не PASS", ""))


if __name__ == "__main__":
    unittest.main()
