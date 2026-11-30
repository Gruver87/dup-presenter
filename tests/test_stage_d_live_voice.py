"""Tests for Stage D: Live Voice Audio Track (voice_to_deck slicing + build_deck live branch + console upload)."""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck  # noqa: E402
import voice_to_deck  # noqa: E402


def _write_tone_wav(path: Path, seconds: float = 4.0, sr: int = 24000) -> None:
    t = np.linspace(0.0, seconds, int(seconds * sr), endpoint=False, dtype=np.float32)
    sig = (0.35 * np.sin(2.0 * np.pi * 220.0 * t)).astype(np.float32)
    pcm = (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)


class TestStageDLiveVoice(unittest.TestCase):
    def test_build_live_voice_deck_slices_audio_and_attaches_words(self) -> None:
        with TemporaryDirectory() as td:
            base = Path(td)
            src = base / "raw.wav"
            _write_tone_wav(src, seconds=6.0)

            def fake_transcriber(_audio: Path, **_kw: object) -> dict:
                return {
                    "ok": True,
                    "lang": "en",
                    "segments": [
                        {
                            "start": 0.0,
                            "end": 2.5,
                            "text": "Hello live voice studio.",
                            "words": [
                                {"word": "Hello", "start": 0.1, "end": 0.6},
                                {"word": "live", "start": 0.7, "end": 1.1},
                                {"word": "voice", "start": 1.2, "end": 1.7},
                                {"word": "studio.", "start": 1.8, "end": 2.4},
                            ],
                        },
                        {
                            "start": 2.6,
                            "end": 5.5,
                            "text": "Second chapter with real words.",
                            "words": [
                                {"word": "Second", "start": 2.7, "end": 3.2},
                                {"word": "chapter", "start": 3.3, "end": 4.0},
                            ],
                        },
                    ],
                }

            res = voice_to_deck.build_live_voice_deck(
                src,
                slug="live-demo",
                title="Live Studio",
                lang="en",
                trim=False,
                decks_dir=base / "decks",
                public_dir=base / "public",
                work_dir=base / "work",
                transcriber=fake_transcriber,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["live_audio"])
            deck = json.loads((base / "decks" / "live-demo.json").read_text(encoding="utf-8"))
            s1 = deck["slides"][0]
            self.assertEqual(s1["voice_audio"], "voice_live/live-demo/s01.wav")
            self.assertTrue((base / "public" / s1["voice_audio"]).is_file())
            self.assertGreaterEqual(len(s1["voice_words"]), 4)
            self.assertEqual(s1["voice_words"][0]["w"], "Hello")

    def test_synthesize_deck_uses_live_voice_without_calling_tts(self) -> None:
        with TemporaryDirectory() as td:
            base = Path(td)
            pub = base / "public"
            vdir = pub / "voice"
            vdir.mkdir(parents=True)
            live_wav = pub / "voice_live" / "live-synth" / "s01.wav"
            _write_tone_wav(live_wav, seconds=2.2)

            deck = {
                "slug": "live-synth",
                "brand": "DUP Labs",
                "lang": "en",
                "theme": "neon_cyber",
                "transition": {"style": "none", "frames": 0},
                "slides": [
                    {
                        "id": "s01",
                        "type": "hero_3d",
                        "title": "Live Voice",
                        "voice_text": "Hello live studio",
                        "voice_audio": "voice_live/live-synth/s01.wav",
                        "voice_words": [
                            {"w": "Hello", "start": 0.1, "end": 0.6},
                            {"w": "live", "start": 0.7, "end": 1.2},
                            {"w": "studio", "start": 1.3, "end": 2.0},
                        ],
                    }
                ],
            }

            with mock.patch.object(build_deck, "PUBLIC_DIR", pub), \
                 mock.patch.object(build_deck, "VOICE_DIR", vdir), \
                 mock.patch.object(build_deck.VoiceSynth, "synth_with_timings", side_effect=AssertionError("TTS must not be called for live voice")):
                resolved = build_deck.synthesize_deck(deck, offline_only=True, use_tts_cache=False)

            rs = resolved["slides"][0]
            self.assertEqual(rs["voice_rate_used"], "live")
            self.assertTrue((vdir / "live-synth_s01.wav").is_file())
            self.assertEqual(rs["captions"][0]["words"][0]["w"], "Hello")

    def test_voice_audio_validation_fails_closed(self) -> None:
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck({
                "slug": "bad-va",
                "brand": "DUP",
                "lang": "en",
                "slides": [{"id": "s1", "type": "hero_3d", "title": "X", "voice_audio": "../secret.wav"}],
            })
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck({
                "slug": "bad-ext",
                "brand": "DUP",
                "lang": "en",
                "slides": [{"id": "s1", "type": "hero_3d", "title": "X", "voice_audio": "voice_live/x/a.exe"}],
            })


class TestVoiceUploadRoute(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import console_server
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_upload_rejects_bad_slug_and_bad_extension(self) -> None:
        for qs in [
            "slug=..%2Fbad&filename=voice.wav",
            "slug=good-slug&filename=malware.exe",
        ]:
            req = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/api/voice-to-deck/upload?{qs}",
                data=b"1234",
                headers={"Content-Type": "application/octet-stream"},
                method="POST",
            )
            try:
                urllib.request.urlopen(req, timeout=10)
                self.fail("expected 400")
            except urllib.error.HTTPError as exc:
                self.assertEqual(exc.code, 400)


if __name__ == "__main__":
    unittest.main()
