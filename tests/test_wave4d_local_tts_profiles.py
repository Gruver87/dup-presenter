"""Wave 4D tests: local OpenAI-compatible TTS adapter (``local:``), loudness and SFX profiles.

The local adapter is tested against a real loopback HTTP server that speaks the OpenAI
``/v1/audio/speech`` protocol (stub audio, no model). Live TTS quality is verified separately.
"""

from __future__ import annotations

import inspect
import io
import json
import os
import socket
import sys
import threading
import unittest
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import audio_profiles  # noqa: E402
import build_deck  # noqa: E402
import media_qa  # noqa: E402
import tts_adapters  # noqa: E402
from audio_profiles import AudioProfileError  # noqa: E402
from tts_adapters import TTSAdapterError  # noqa: E402


def _wav_bytes(samples: np.ndarray, sr: int) -> bytes:
    pcm = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)
    return buf.getvalue()


class _StubHandler(BaseHTTPRequestHandler):
    mode = "wav"  # wav | error | not_wav
    captured: list[dict] = []

    def log_message(self, fmt, *args):  # silence test output
        return

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        type(self).captured.append({"path": self.path, "headers": dict(self.headers), "body": body})
        if self.path != "/v1/audio/speech":
            self.send_response(404)
            self.end_headers()
            return
        if type(self).mode == "error":
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b"internal secret-looking body")
            return
        if type(self).mode == "not_wav":
            payload = b"<html>not audio</html>"
        else:
            payload = _wav_bytes(np.sin(np.linspace(0, 40 * np.pi, 24000 // 2)).astype(np.float32) * 0.3, 24000)
        self.send_response(200)
        self.send_header("Content-Type", "audio/wav")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class LocalTTSAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self) -> None:
        _StubHandler.mode = "wav"
        _StubHandler.captured = []
        self._env = mock.patch.dict(
            os.environ,
            {
                "DUP_LOCAL_TTS_URL": f"http://127.0.0.1:{self.port}/v1/audio/speech",
                "DUP_LOCAL_TTS_MODEL": "kokoro-test",
                "OPENAI_API_KEY": "sk-should-never-be-sent",
            },
            clear=False,
        )
        self._env.start()
        self.addCleanup(self._env.stop)

    # --- speaker id parsing -------------------------------------------------
    def test_parse_local_speaker(self) -> None:
        self.assertEqual(tts_adapters.parse_speaker("local:af_bella"), ("local", "af_bella"))
        self.assertTrue(tts_adapters.is_adapter_speaker("local:af_bella"))

    def test_local_voice_must_be_safe_token(self) -> None:
        for bad in ("local:", "local:../etc", "local:a b", "local:" + "x" * 65):
            with self.subTest(speaker=bad), self.assertRaises(TTSAdapterError):
                tts_adapters.parse_speaker(bad)

    def test_local_is_not_cloud_so_privacy_lock_allows_it(self) -> None:
        self.assertFalse(tts_adapters.is_cloud_speaker("local:af_bella"))
        self.assertTrue(tts_adapters.is_cloud_speaker("openai:alloy"))

    # --- loopback enforcement ---------------------------------------------
    def test_loopback_urls_accepted(self) -> None:
        for url in (
            "http://127.0.0.1:8880/v1/audio/speech",
            "http://localhost:8880/v1/audio/speech",
            "http://[::1]:8880/v1/audio/speech",
        ):
            with self.subTest(url=url), mock.patch.dict(os.environ, {"DUP_LOCAL_TTS_URL": url}):
                resolved, host = tts_adapters.resolve_local_url()
                self.assertEqual(resolved, url)
                self.assertIn(host, tts_adapters.LOCAL_HOSTS)

    def test_non_loopback_urls_refused(self) -> None:
        for url in (
            "http://192.168.1.5:8880/v1/audio/speech",
            "https://api.openai.com/v1/audio/speech",
            "http://example.com/v1/audio/speech",
            "http://0.0.0.0:8880/v1/audio/speech",
        ):
            with self.subTest(url=url), mock.patch.dict(os.environ, {"DUP_LOCAL_TTS_URL": url}):
                with self.assertRaises(TTSAdapterError):
                    tts_adapters.resolve_local_url()

    def test_non_http_scheme_and_credentials_refused(self) -> None:
        for url in (
            "ftp://127.0.0.1/v1/audio/speech",
            "http://user:pass@127.0.0.1:8880/v1/audio/speech",
            "http://127.0.0.1:8880/v1/audio/speech?key=abc",
        ):
            with self.subTest(url=url), mock.patch.dict(os.environ, {"DUP_LOCAL_TTS_URL": url}):
                with self.assertRaises(TTSAdapterError):
                    tts_adapters.resolve_local_url()

    # --- synthesis over the real loopback protocol -------------------------
    def test_synth_local_returns_resampled_mono_audio(self) -> None:
        audio = tts_adapters.synth_local("af_bella", "Hello from a local server.", 48000, "100%")
        self.assertEqual(audio.dtype, np.float32)
        self.assertEqual(audio.ndim, 1)
        # 24000 Hz stub audio, half a second long, resampled to 48000 Hz -> about one second.
        self.assertAlmostEqual(audio.shape[0] / 48000.0, 0.5, delta=0.02)
        self.assertTrue(np.isfinite(audio).all())

    def test_request_is_openai_shaped_and_sends_no_key(self) -> None:
        tts_adapters.synth_local("af_bella", "Hello.", 48000, "95%")
        self.assertEqual(len(_StubHandler.captured), 1)
        req = _StubHandler.captured[0]
        self.assertEqual(req["path"], "/v1/audio/speech")
        self.assertEqual(req["body"]["model"], "kokoro-test")
        self.assertEqual(req["body"]["voice"], "af_bella")
        self.assertEqual(req["body"]["response_format"], "wav")
        self.assertAlmostEqual(req["body"]["speed"], 0.95)
        headers = {k.lower(): v for k, v in req["headers"].items()}
        self.assertNotIn("authorization", headers)
        self.assertNotIn("sk-should-never-be-sent", json.dumps(headers))

    def test_build_deck_routes_local_speaker_through_adapter(self) -> None:
        synth = build_deck.VoiceSynth("100%")
        audio, events = synth.synth_with_timings("local:af_bella", "Routing check.")
        self.assertEqual(events, [])
        self.assertGreater(audio.shape[0], 0)
        self.assertEqual(len(_StubHandler.captured), 1)

    def test_server_error_fails_closed_without_body_echo(self) -> None:
        _StubHandler.mode = "error"
        with self.assertRaises(TTSAdapterError) as ctx:
            tts_adapters.synth_local("af_bella", "x", 48000, "100%")
        self.assertIn("HTTP 500", str(ctx.exception))
        self.assertNotIn("secret-looking body", str(ctx.exception))

    def test_non_wav_payload_refused(self) -> None:
        _StubHandler.mode = "not_wav"
        with self.assertRaises(TTSAdapterError) as ctx:
            tts_adapters.synth_local("af_bella", "x", 48000, "100%")
        self.assertIn("did not return a WAV", str(ctx.exception))

    def test_unreachable_server_fails_closed(self) -> None:
        dead = f"http://127.0.0.1:{_free_port()}/v1/audio/speech"
        with mock.patch.dict(os.environ, {"DUP_LOCAL_TTS_URL": dead}):
            with self.assertRaises(TTSAdapterError) as ctx:
                tts_adapters.synth_local("af_bella", "x", 48000, "100%")
        self.assertIn("local TTS server", str(ctx.exception))

    def test_empty_text_refused_before_network(self) -> None:
        with self.assertRaises(TTSAdapterError):
            tts_adapters.synth_local("af_bella", "   ", 48000, "100%")
        self.assertEqual(_StubHandler.captured, [])


class LoudnessProfileTests(unittest.TestCase):
    def test_default_is_broadcast_minus_16(self) -> None:
        profile = audio_profiles.resolve_loudness_profile({})
        self.assertEqual((profile.id, profile.target_lufs, profile.true_peak_dbtp), ("broadcast", -16.0, -1.5))

    def test_streaming_profile(self) -> None:
        profile = audio_profiles.resolve_loudness_profile({"loudness_profile": "streaming"})
        self.assertEqual((profile.target_lufs, profile.true_peak_dbtp), (-14.0, -1.0))

    def test_unknown_loudness_profile_refused(self) -> None:
        for bad in ("cinema", "", 16):
            with self.subTest(value=bad):
                with self.assertRaises(AudioProfileError):
                    audio_profiles.resolve_loudness_profile({"loudness_profile": bad})

    def test_tolerance_window_follows_target(self) -> None:
        self.assertTrue(audio_profiles.loudness_within_target(-16.0, -16.0))
        self.assertTrue(audio_profiles.loudness_within_target(-13.5, -16.0))
        self.assertFalse(audio_profiles.loudness_within_target(-13.4, -16.0))
        self.assertFalse(audio_profiles.loudness_within_target(-18.6, -16.0))
        self.assertTrue(audio_profiles.loudness_within_target(-11.5, -14.0))
        self.assertTrue(audio_profiles.loudness_within_target(-16.5, -14.0))
        self.assertFalse(audio_profiles.loudness_within_target(-16.6, -14.0))

    def test_media_qa_takes_profile_target(self) -> None:
        param = inspect.signature(media_qa.run_media_qa).parameters["target_lufs"]
        self.assertEqual(param.default, -16.0)


class SfxProfileTests(unittest.TestCase):
    def test_default_standard_keeps_volume(self) -> None:
        self.assertEqual(audio_profiles.effective_sfx_volume({}, 0.22), 0.22)

    def test_subtle_and_punchy_scale(self) -> None:
        self.assertAlmostEqual(audio_profiles.effective_sfx_volume({"profile": "subtle"}, 0.22), 0.132)
        self.assertAlmostEqual(audio_profiles.effective_sfx_volume({"profile": "punchy"}, 0.22), 0.308)

    def test_result_above_schema_bound_refused_not_clamped(self) -> None:
        with self.assertRaises(AudioProfileError):
            audio_profiles.effective_sfx_volume({"profile": "punchy"}, 0.4)

    def test_unknown_sfx_profile_refused(self) -> None:
        with self.assertRaises(AudioProfileError):
            audio_profiles.resolve_sfx_profile({"profile": "loud"})


class DeckValidationProfileTests(unittest.TestCase):
    def _deck(self) -> dict:
        path = ROOT / "decks" / "dup-protocol-cosmos-en.json"
        deck = json.loads(path.read_text(encoding="utf-8"))
        return deck

    def test_local_voice_deck_validates(self) -> None:
        deck = self._deck()
        deck["voice"] = {**(deck.get("voice") or {}), "speaker": "local:af_bella", "lang": "en"}
        build_deck.validate_deck(deck, check_assets=False)

    def test_streaming_and_punchy_validate(self) -> None:
        deck = self._deck()
        deck["audio"] = {**(deck.get("audio") or {}), "loudness_profile": "streaming"}
        deck["sfx"] = {**(deck.get("sfx") or {}), "profile": "punchy", "volume": 0.2}
        build_deck.validate_deck(deck, check_assets=False)

    def test_bad_profiles_fail_closed_in_validation(self) -> None:
        for patch in (
            {"audio": {"loudness_profile": "cinema"}},
            {"sfx": {"profile": "loud"}},
            {"sfx": {"profile": "punchy", "volume": 0.45}},
        ):
            with self.subTest(patch=patch):
                deck = self._deck()
                deck.update(patch)
                with self.assertRaises(build_deck.DeckValidationError):
                    build_deck.validate_deck(deck, check_assets=False)


if __name__ == "__main__":
    unittest.main()
