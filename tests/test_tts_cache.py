"""Unit & integration tests for the content-addressed per-slide TTS cache (scripts/tts_cache.py)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck  # noqa: E402
from tts_cache import (  # noqa: E402
    SlideTTSCache,
    build_cache_key,
    pronunciation_digest,
    shift_captions,
    shift_speech_windows,
)


def _dummy_pcm(sec: float = 1.2, sr: int = 48000) -> bytes:
    n = int(sec * sr)
    t = np.linspace(0, sec, n, endpoint=False, dtype=np.float32)
    sig = 0.25 * np.sin(2.0 * np.pi * 220.0 * t)
    return (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()


class TestTTSCacheUnit(unittest.TestCase):
    def test_key_changes_on_any_semantic_input(self) -> None:
        base = dict(
            mode="single",
            lang="ru",
            speaker_a="dmitry",
            speaker_b="",
            base_rate="95%",
            sample_rate=48000,
            dsp_signature="hp=70.0:rms=-18.0:pk=-1.0",
            pronunciation_sha=pronunciation_digest({"DUP": "ДАП"}),
            asr_tag="none",
            plain="Привет мир",
            voice_ssml=None,
            phrasing=False,
            pacing_spec=None,
        )
        k0 = build_cache_key(**base)
        self.assertEqual(k0, build_cache_key(**base))
        mutations = [
            {"plain": "Привет мир!"},
            {"speaker_a": "svetlana"},
            {"base_rate": "90%"},
            {"pronunciation_sha": pronunciation_digest({"DUP": "ДЮП"})},
            {"asr_tag": "faster_whisper:base.en"},
            {"phrasing": True},
            {"voice_ssml": "<speak>Привет</speak>"},
            {"pacing_spec": {"target_wpm": 140}},
            {"dsp_signature": "hp=80.0:rms=-18.0:pk=-1.0"},
        ]
        for mut in mutations:
            kw = {**base, **mut}
            self.assertNotEqual(k0, build_cache_key(**kw), f"key did not change for {mut}")

    def test_cinema_stage_turns_affect_cache_key(self) -> None:
        """Dialogue edits must bust the WAV cache (hosts pack honesty)."""
        common = dict(
            mode="cinema_stage",
            lang="en",
            speaker_a="af_bella",
            speaker_b="af_bella,am_michael",
            base_rate="100%",
            sample_rate=48000,
            dsp_signature="v1:fps=30",
            pronunciation_sha="en",
            asr_tag="estimated",
        )
        k_old = build_cache_key(
            **common,
            turns=[("af_bella:nova-host", "Welcome old line.")],
        )
        k_new = build_cache_key(
            **common,
            turns=[("af_bella:nova-host", "Welcome stylized hosts — not photoreal.")],
        )
        self.assertNotEqual(k_old, k_new)
        k_same = build_cache_key(
            **common,
            turns=[("af_bella:nova-host", "Welcome stylized hosts — not photoreal.")],
        )
        self.assertEqual(k_new, k_same)

    def test_put_get_and_shift_offsets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = SlideTTSCache(Path(tmp))
            key = build_cache_key(
                mode="single",
                lang="en",
                speaker_a="am_michael",
                speaker_b="",
                base_rate="100%",
                sample_rate=48000,
                dsp_signature="v1",
                pronunciation_sha="en",
                asr_tag="estimated",
                plain="Hello world.",
            )
            pcm = _dummy_pcm(1.5, 48000)
            caps0 = [
                {
                    "start_sec": 0.0,
                    "end_sec": 1.5,
                    "text": "Hello world.",
                    "words": [
                        {"w": "Hello", "start": 0.0, "end": 0.7},
                        {"w": "world.", "start": 0.7, "end": 1.5},
                    ],
                }
            ]
            wins0 = [[0.05, 1.45]]
            cache.put(
                key,
                pcm_bytes=pcm,
                sample_rate=48000,
                dur=1.5,
                captions_zero_offset=caps0,
                speech_windows_zero_offset=wins0,
                slide_rate_used="100%",
                slide_wpm=None,
            )
            hit = cache.get(key, expected_sr=48000)
            self.assertIsNotNone(hit)
            assert hit is not None
            wav_path, meta = hit
            self.assertTrue(wav_path.is_file())
            self.assertEqual(cache.hits, 1)
            shifted_caps = shift_captions(meta["captions"], 0.22)
            self.assertAlmostEqual(shifted_caps[0]["start_sec"], 0.22, places=3)
            self.assertAlmostEqual(shifted_caps[0]["words"][1]["end"], 1.72, places=3)
            shifted_wins = shift_speech_windows(meta["speech_windows"], 0.22)
            self.assertEqual(shifted_wins, [[0.27, 1.67]])

    def test_fail_closed_on_corrupt_entries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cache = SlideTTSCache(Path(tmp))
            key = "a" * 64
            cache.put(
                key,
                pcm_bytes=_dummy_pcm(1.0, 48000),
                sample_rate=48000,
                dur=1.0,
                captions_zero_offset=[],
                speech_windows_zero_offset=[],
                slide_rate_used="95%",
                slide_wpm=None,
            )
            wav_path, meta_path = cache._entry_paths(key)
            # Tamper WAV bytes -> SHA mismatch must reject
            wav_path.write_bytes(wav_path.read_bytes()[:-4] + b"\x00\x01\x02\x03")
            self.assertIsNone(cache.get(key, expected_sr=48000))
            # Tamper JSON -> corrupt meta must reject
            meta_path.write_text("{broken json", encoding="utf-8")
            self.assertIsNone(cache.get(key, expected_sr=48000))
            # Disabled cache always misses
            disabled = SlideTTSCache(Path(tmp), enabled=False)
            self.assertIsNone(disabled.get(key, expected_sr=48000))

    def test_build_deck_reuses_unchanged_slide_and_regenerates_changed_slide(self) -> None:
        calls: list[str] = []

        def fake_synth(self, speaker: str, plain: str, ssml: str | None = None):
            calls.append(plain)
            n = int(1.5 * build_deck.SR)
            t = np.linspace(0, 1.5, n, endpoint=False, dtype=np.float32)
            return (0.2 * np.sin(2.0 * np.pi * 240.0 * t)).astype(np.float32), []

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            voice_dir = tmp_path / "voice"
            resolved_json = tmp_path / "deck_resolved.json"
            cache_dir = tmp_path / "tts_cache"
            deck = {
                "slug": "cache-demo",
                "title": "Cache Demo",
                "lang": "en",
                "voice": {"speaker": "am_michael", "rate": "100%"},
                "transition": {"style": "fade", "frames": 12},
                "sfx": {"enabled": False},
                "slides": [
                    {"id": "s1", "type": "hero_3d", "title": "First", "voice_text": "First slide narration text."},
                    {"id": "s2", "type": "outro_3d", "title": "Second", "voice_text": "Second slide narration text."},
                ],
            }
            with (
                mock.patch.object(build_deck, "VOICE_DIR", voice_dir),
                mock.patch.object(build_deck, "RESOLVED_JSON", resolved_json),
                mock.patch.object(build_deck, "write_subtitles"),
                mock.patch.object(build_deck, "attach_stock_media", return_value=[]),
                mock.patch.object(build_deck, "attach_music"),
                mock.patch.object(build_deck, "_word_events_for_clip", return_value=[]),
                mock.patch.object(build_deck.VoiceSynth, "synth_with_timings", fake_synth),
            ):
                r1 = build_deck._synthesize_deck_with(
                    deck, "am_michael", "af_bella", "am_michael",
                    use_tts_cache=True, tts_cache_dir=cache_dir,
                )
                self.assertEqual(len(calls), 2)
                # Edit only slide 2
                deck2 = json.loads(json.dumps(deck))
                deck2["slides"][1]["voice_text"] = "Updated second slide narration text."
                r2 = build_deck._synthesize_deck_with(
                    deck2, "am_michael", "af_bella", "am_michael",
                    use_tts_cache=True, tts_cache_dir=cache_dir,
                )
                self.assertEqual(len(calls), 3)
                self.assertEqual(calls[2], "Updated second slide narration text.")
                self.assertEqual(r1["slides"][0]["captions"], r2["slides"][0]["captions"])
                self.assertTrue((voice_dir / "cache-demo_s1.wav").is_file())
                self.assertTrue((voice_dir / "cache-demo_s2.wav").is_file())


if __name__ == "__main__":
    unittest.main()
