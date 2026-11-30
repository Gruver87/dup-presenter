"""Tests for Stage B: Isochronous Auto-Dubbing (pacing, translate_deck, build_deck)."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck  # noqa: E402
import pacing  # noqa: E402
import translate_deck  # noqa: E402


class _ScalingStubSynther:
    """Deterministic stub whose synthesized audio duration is inversely proportional to rate%."""

    def __init__(self, base_sec: float = 10.0) -> None:
        self.base_sec = base_sec
        self.rate = "100%"
        self.calls: list[str] = []

    def synth_with_timings(self, speaker: str, plain: str, ssml: str | None = None):
        self.calls.append(self.rate)
        pct = pacing.rate_pct(self.rate)
        dur = self.base_sec * (100.0 / pct)
        n = max(1, int(round(dur * build_deck.SR)))
        return np.zeros(n, dtype=np.float32), []


class TestIsochronousMath(unittest.TestCase):
    def test_clamps_to_safe_092_112_bounds(self) -> None:
        # 13s measured vs 10s target -> needs 1.3x, must clamp to 1.12x (112%)
        self.assertEqual(pacing.isochronous_rate(100.0, 13.0, 10.0, base_pct=100.0), 112.0)
        # 7s measured vs 10s target -> needs 0.7x, must clamp to 0.92x (92%)
        self.assertEqual(pacing.isochronous_rate(100.0, 7.0, 10.0, base_pct=100.0), 92.0)
        # Within 3% tolerance -> None
        self.assertIsNone(pacing.isochronous_rate(100.0, 10.2, 10.0, base_pct=100.0))

    def test_refuses_invalid_inputs(self) -> None:
        with self.assertRaises(pacing.PacingError):
            pacing.isochronous_rate(100.0, 0.0, 10.0)
        with self.assertRaises(pacing.PacingError):
            pacing.isochronous_rate(100.0, 10.0, 10.0, min_factor=0.5, max_factor=1.5)


class TestIsochronousTranslateAndBuild(unittest.TestCase):
    def test_translate_deck_attaches_reference_timings_and_drop_sec(self) -> None:
        src_deck = {
            "slug": "demo-ru",
            "brand": "DUP Labs",
            "lang": "ru",
            "theme": "neon_cyber",
            "music": {"enabled": True, "volume": 0.12, "drop_sec": 18.5},
            "voice": {"engine": "edge_tts", "lang": "ru", "speaker": "dmitry", "fallback_speaker": "eugene"},
            "slides": [
                {"id": "s1", "type": "hero_3d", "title": "Введение", "voice_text": "Привет, это тест изохронного дубляжа."},
                {"id": "s2", "type": "outro_3d", "title": "Финал", "voice_text": "Спасибо за просмотр."},
            ],
        }
        ref_resolved = {
            "slides": [
                {"id": "s1", "duration_sec": 7.5},
                {"id": "s2", "duration_sec": 4.2},
            ]
        }
        fake_llm = json.dumps([
            {"id": "s1", "title": "Intro", "voice_text": "Hello, this is an isochronous dubbing test."},
            {"id": "s2", "title": "Outro", "voice_text": "Thanks for watching."},
        ])
        with mock.patch.object(translate_deck, "_call_llm", return_value=fake_llm):
            out = translate_deck.translate_deck(src_deck, "en", isochronous=True, reference_resolved=ref_resolved)

        self.assertEqual(out["slides"][0]["target_duration_sec"], 7.5)
        self.assertEqual(out["slides"][0]["min_duration_sec"], 7.5)
        self.assertEqual(out["slides"][1]["target_duration_sec"], 4.2)
        self.assertTrue(out["dubbing"]["isochronous"])
        self.assertEqual(out["dubbing"]["preserved_drop_sec"], 18.5)
        self.assertEqual(out["music"]["drop_sec"], 18.5)

    def test_paced_synth_converges_isochronously_within_bounds(self) -> None:
        stub = _ScalingStubSynther(base_sec=9.4)
        # target_duration_sec=10.0 -> target_speech = 8.7s; 9.4/8.7 = 1.0805 -> ~108%
        slide = {"id": "s1", "target_duration_sec": 10.0}
        raw, _, rate_used, _ = build_deck._paced_synth(
            stub, "am_michael", "One two three four five six seven eight", slide, None, "100%", "s1",
            dubbing={"isochronous": True, "min_rate_factor": 0.92, "max_rate_factor": 1.12},
        )
        self.assertEqual(rate_used, "108%")
        self.assertAlmostEqual(len(raw) / float(build_deck.SR), 8.7, delta=0.15)
        self.assertEqual(stub.rate, "100%")  # restored after slide

    def test_validation_rejects_bad_dubbing_and_target_duration(self) -> None:
        bad_deck = {
            "slug": "bad-dub",
            "brand": "DUP",
            "lang": "en",
            "dubbing": {"min_rate_factor": 0.5, "max_rate_factor": 2.0},
            "slides": [{"id": "s1", "type": "hero_3d", "title": "Hi", "voice_text": "Hello."}],
        }
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(bad_deck)

        bad_slide = {
            "slug": "bad-td",
            "brand": "DUP",
            "lang": "en",
            "slides": [{"id": "s1", "type": "hero_3d", "title": "Hi", "voice_text": "Hello.", "target_duration_sec": 999}],
        }
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(bad_slide)


if __name__ == "__main__":
    unittest.main()
