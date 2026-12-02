"""Unit tests for cinema_clip trim/split (console timeline helpers)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cinema_clip_edit as cce  # noqa: E402


def _deck() -> dict:
    return {
        "slug": "clip-edit-test",
        "lang": "en",
        "theme": "neon_cyber",
        "aspect": "16:9",
        "slides": [
            {
                "id": "shot1",
                "type": "cinema_clip",
                "title": "Master",
                "voice_text": "Continuous master clip for trim and split tests.",
                "min_duration_sec": 20,
                "cinema": {
                    "src": "cinema/demo/oneshot_master.mp4",
                    "loop": False,
                    "start_sec": 0,
                    "end_sec": 20,
                },
            },
            {
                "id": "outro",
                "type": "outro_3d",
                "title": "Outro",
                "voice_text": "Thanks for watching this short demo deck.",
                "url": "https://github.com/Gruver87/dup-presenter",
                "tagline": "uvx dup-presenter",
            },
        ],
    }


class TestCinemaClipEdit(unittest.TestCase):
    def test_trim_sets_bounds(self) -> None:
        out = cce.trim_cinema_clip(_deck(), "shot1", start_sec=2.5, end_sec=12.0)
        cin = out["slides"][0]["cinema"]
        self.assertEqual(cin["start_sec"], 2.5)
        self.assertEqual(cin["end_sec"], 12.0)
        self.assertEqual(out["slides"][0]["min_duration_sec"], 9.5)

    def test_trim_refuses_bad_range(self) -> None:
        with self.assertRaises(cce.CinemaClipEditError):
            cce.trim_cinema_clip(_deck(), "shot1", start_sec=10, end_sec=5)

    def test_trim_refuses_non_cinema(self) -> None:
        with self.assertRaises(cce.CinemaClipEditError):
            cce.trim_cinema_clip(_deck(), "outro", start_sec=0, end_sec=1)

    def test_split_two_slides(self) -> None:
        out = cce.split_cinema_clip(_deck(), "shot1", at_sec=8.0)
        self.assertEqual(len(out["slides"]), 3)
        left, right = out["slides"][0], out["slides"][1]
        self.assertEqual(left["cinema"]["end_sec"], 8.0)
        self.assertEqual(right["cinema"]["start_sec"], 8.0)
        self.assertEqual(right["cinema"]["end_sec"], 20.0)
        self.assertEqual(right["cinema"]["src"], left["cinema"]["src"])
        self.assertNotEqual(left["id"], right["id"])
        self.assertNotIn("voice_text", right)
        self.assertEqual(left["voice_text"], "Continuous master clip for trim and split tests.")

    def test_trim_and_split_refuse_nan(self) -> None:
        with self.assertRaises(cce.CinemaClipEditError):
            cce.trim_cinema_clip(_deck(), "shot1", start_sec=float("nan"), end_sec=5.0)
        with self.assertRaises(cce.CinemaClipEditError):
            cce.split_cinema_clip(_deck(), "shot1", at_sec=float("inf"))

    def test_split_rebases_sfx_and_ids(self) -> None:
        deck = _deck()
        deck["slides"][0]["sfx"] = [
            {"name": "whoosh", "at_sec": 1.0, "volume": 0.2},
            {"name": "impact", "at_sec": 12.0, "volume": 0.5},
        ]
        out = cce.split_cinema_clip(deck, "shot1", at_sec=8.0)
        left, right = out["slides"][0], out["slides"][1]
        self.assertEqual([s["name"] for s in left.get("sfx") or []], ["whoosh"])
        self.assertEqual([s["name"] for s in right.get("sfx") or []], ["impact"])
        again = cce.split_cinema_clip(out, right["id"], at_sec=14.0)
        ids = [s["id"] for s in again["slides"] if s["type"] == "cinema_clip"]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertTrue(all("_p2_p2" not in i for i in ids))

    def test_split_refuses_outside_bounds(self) -> None:
        with self.assertRaises(cce.CinemaClipEditError):
            cce.split_cinema_clip(_deck(), "shot1", at_sec=25.0)

    def test_split_refuses_shots_array(self) -> None:
        deck = _deck()
        deck["slides"][0]["cinema"] = {
            "shots": [{"src": "cinema/a.mp4"}, {"src": "cinema/b.mp4"}],
            "loop": False,
        }
        with self.assertRaises(cce.CinemaClipEditError) as ctx:
            cce.split_cinema_clip(deck, "shot1", at_sec=5)
        self.assertIn("shots", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
