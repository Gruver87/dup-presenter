"""TTS adapters (OpenAI / ElevenLabs / Qwen3): fail-closed rules with mocked HTTP only. No network, no keys."""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import types
import unittest
import urllib.error
import wave
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_deck  # noqa: E402
import tts_adapters  # noqa: E402
from tts_adapters import TTSAdapterError  # noqa: E402

FAKE_SECRET = "sk-" + "a" * 32  # shaped like an OpenAI key; must never reach a request body


def _wav_bytes(sr: int = 24000, seconds: float = 0.1, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    n = int(sr * seconds)
    samples = (np.sin(np.linspace(0, 40, n * channels)) * 8000).astype("<i2").tobytes()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples)
    return buf.getvalue()


def _fake_response(data: bytes, status: int = 200) -> mock.MagicMock:
    resp = mock.MagicMock()
    resp.status = status
    resp.read.return_value = data
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class SpeakerIdTests(unittest.TestCase):
    def test_valid_adapter_ids_parse(self) -> None:
        self.assertEqual(tts_adapters.parse_speaker("openai:alloy"), ("openai", "alloy"))
        self.assertEqual(tts_adapters.parse_speaker("elevenlabs:21m00Tcm4TlvDq8ikWAM"), ("elevenlabs", "21m00Tcm4TlvDq8ikWAM"))
        self.assertEqual(tts_adapters.parse_speaker("qwen3:default"), ("qwen3", "default"))

    def test_invalid_adapter_ids_refused(self) -> None:
        for bad in ("openai:nope", "elevenlabs:../../x", "elevenlabs:short", "qwen3:Bad Name", "azure:alloy", "alloy"):
            with self.subTest(bad=bad), self.assertRaises(TTSAdapterError):
                tts_adapters.parse_speaker(bad)

    def test_cloud_vs_local_classification(self) -> None:
        self.assertTrue(tts_adapters.is_cloud_speaker("openai:alloy"))
        self.assertTrue(tts_adapters.is_cloud_speaker("elevenlabs:21m00Tcm4TlvDq8ikWAM"))
        self.assertFalse(tts_adapters.is_cloud_speaker("qwen3:default"))
        self.assertFalse(tts_adapters.is_cloud_speaker("eugene"))
        self.assertFalse(tts_adapters.is_adapter_speaker("eugene"))


class OpenAITests(unittest.TestCase):
    def test_missing_key_refuses_before_network(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch("urllib.request.urlopen") as up:
            with self.assertRaises(TTSAdapterError):
                tts_adapters.synth_openai("alloy", "hello", 48000, "100%")
        up.assert_not_called()

    def test_no_egress_approval_refuses_before_network(self) -> None:
        env = {"OPENAI_API_KEY": "test-key-not-real-000000000000"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tts_adapters, "ensure_egress_approval", return_value=None), \
                mock.patch("urllib.request.urlopen") as up:
            with self.assertRaises(TTSAdapterError) as ctx:
                tts_adapters.synth_openai("alloy", "hello", 48000, "100%")
        self.assertIn("egress_approve.py", str(ctx.exception))
        up.assert_not_called()

    def test_success_sends_bearer_and_returns_resampled_mono(self) -> None:
        env = {"OPENAI_API_KEY": "test-key-not-real-000000000000"}
        resp = _fake_response(_wav_bytes(sr=24000, seconds=0.5))
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tts_adapters, "ensure_egress_approval", return_value={"id": "t"}), \
                mock.patch("urllib.request.urlopen", return_value=resp) as up:
            audio = tts_adapters.synth_openai("alloy", "Hello world.", 48000, "100%")
        self.assertEqual(audio.dtype, np.float32)
        self.assertAlmostEqual(audio.size / 48000, 0.5, delta=0.02)
        req = up.call_args.args[0]
        self.assertEqual(req.full_url, tts_adapters.OPENAI_URL)
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(req.get_header("Authorization"), "Bearer test-key-not-real-000000000000")
        body = json.loads(req.data.decode("utf-8"))
        self.assertEqual(body["voice"], "alloy")
        self.assertEqual(body["response_format"], "wav")
        self.assertEqual(body["model"], tts_adapters.OPENAI_DEFAULT_MODEL)
        self.assertNotIn("test-key-not-real", json.dumps(body))

    def test_secret_shaped_text_is_never_sent(self) -> None:
        env = {"OPENAI_API_KEY": "test-key-not-real-000000000000"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tts_adapters, "ensure_egress_approval", return_value={"id": "t"}), \
                mock.patch("urllib.request.urlopen") as up:
            with self.assertRaises(TTSAdapterError):
                tts_adapters.synth_openai("alloy", f"use key {FAKE_SECRET} now", 48000, "100%")
        up.assert_not_called()

    def test_non_wav_payload_refused(self) -> None:
        env = {"OPENAI_API_KEY": "test-key-not-real-000000000000"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tts_adapters, "ensure_egress_approval", return_value={"id": "t"}), \
                mock.patch("urllib.request.urlopen", return_value=_fake_response(b"<html>oops</html>")):
            with self.assertRaises(TTSAdapterError) as ctx:
                tts_adapters.synth_openai("alloy", "hello", 48000, "100%")
        self.assertIn("WAV", str(ctx.exception))

    def test_http_error_does_not_echo_response_body(self) -> None:
        env = {"OPENAI_API_KEY": "test-key-not-real-000000000000"}
        err = urllib.error.HTTPError(tts_adapters.OPENAI_URL, 401, "Unauthorized", {}, io.BytesIO(b"leak-me-body"))
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tts_adapters, "ensure_egress_approval", return_value={"id": "t"}), \
                mock.patch("urllib.request.urlopen", side_effect=err):
            with self.assertRaises(TTSAdapterError) as ctx:
                tts_adapters.synth_openai("alloy", "hello", 48000, "100%")
        self.assertIn("401", str(ctx.exception))
        self.assertNotIn("leak-me-body", str(ctx.exception))

    def test_rate_out_of_range_refused(self) -> None:
        env = {"OPENAI_API_KEY": "test-key-not-real-000000000000"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tts_adapters, "ensure_egress_approval", return_value={"id": "t"}), \
                mock.patch("urllib.request.urlopen") as up:
            with self.assertRaises(TTSAdapterError):
                tts_adapters.synth_openai("alloy", "hello", 48000, "300%")
        up.assert_not_called()


class ElevenLabsTests(unittest.TestCase):
    VOICE = "21m00Tcm4TlvDq8ikWAM"

    def test_pcm_success_uses_xi_api_key_header(self) -> None:
        pcm = (np.sin(np.linspace(0, 20, 2400)) * 6000).astype("<i2").tobytes()
        env = {"ELEVENLABS_API_KEY": "test-eleven-not-real-0000"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tts_adapters, "ensure_egress_approval", return_value={"id": "t"}), \
                mock.patch("urllib.request.urlopen", return_value=_fake_response(pcm)) as up:
            audio = tts_adapters.synth_elevenlabs(self.VOICE, "Hello.", 48000, "100%")
        self.assertAlmostEqual(audio.size / 48000, 2400 / 24000, delta=0.02)
        req = up.call_args.args[0]
        self.assertIn(f"/v1/text-to-speech/{self.VOICE}", req.full_url)
        self.assertTrue(req.full_url.startswith("https://"))
        self.assertEqual(req.get_header("Xi-api-key"), "test-eleven-not-real-0000")
        self.assertNotIn("test-eleven-not-real", req.data.decode("utf-8"))

    def test_speed_outside_provider_range_refused_before_network(self) -> None:
        env = {"ELEVENLABS_API_KEY": "test-eleven-not-real-0000"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tts_adapters, "ensure_egress_approval", return_value={"id": "t"}), \
                mock.patch("urllib.request.urlopen") as up:
            with self.assertRaises(TTSAdapterError):
                tts_adapters.synth_elevenlabs(self.VOICE, "Hello.", 48000, "150%")
        up.assert_not_called()

    def test_odd_length_pcm_refused(self) -> None:
        env = {"ELEVENLABS_API_KEY": "test-eleven-not-real-0000"}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(tts_adapters, "ensure_egress_approval", return_value={"id": "t"}), \
                mock.patch("urllib.request.urlopen", return_value=_fake_response(b"\x00\x01\x02")):
            with self.assertRaises(TTSAdapterError):
                tts_adapters.synth_elevenlabs(self.VOICE, "Hello.", 48000, "100%")


class Qwen3Tests(unittest.TestCase):
    def test_unset_model_dir_refused(self) -> None:
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(TTSAdapterError) as ctx:
                tts_adapters.synth_qwen3("default", "hi", 48000, "100%")
        self.assertIn("DUP_QWEN3_MODEL_DIR", str(ctx.exception))

    def test_no_cuda_refused(self) -> None:
        fake_torch = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: False))
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"DUP_QWEN3_MODEL_DIR": tmp}, clear=True), \
                mock.patch.dict(sys.modules, {"torch": fake_torch}):
            with self.assertRaises(TTSAdapterError) as ctx:
                tts_adapters.synth_qwen3("default", "hi", 48000, "100%")
        self.assertIn("CUDA", str(ctx.exception))

    def test_missing_qwen_tts_package_refused(self) -> None:
        fake_torch = types.SimpleNamespace(cuda=types.SimpleNamespace(is_available=lambda: True))
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"DUP_QWEN3_MODEL_DIR": tmp}, clear=True), \
                mock.patch.dict(sys.modules, {"torch": fake_torch, "qwen_tts": None}):
            with self.assertRaises(TTSAdapterError) as ctx:
                tts_adapters.synth_qwen3("default", "hi", 48000, "100%")
        self.assertIn("qwen-tts", str(ctx.exception))

    def test_mocked_gpu_synthesis_resamples_and_uses_local_files_only(self) -> None:
        fake_torch = types.SimpleNamespace(
            bfloat16="bf16",
            cuda=types.SimpleNamespace(is_available=lambda: True),
        )
        load_calls: list[tuple[str, dict]] = []

        class FakeModel:
            def generate_custom_voice(self, *, text: str, speaker: str):
                assert text == "Hello Qwen"
                assert speaker == "ryan"
                return [np.sin(np.linspace(0, 10, 2400)).astype(np.float32)], 24000

        class FakeCls:
            @staticmethod
            def from_pretrained(path: str, **kwargs):
                load_calls.append((path, kwargs))
                return FakeModel()

        fake_qwen = types.SimpleNamespace(Qwen3TTSModel=FakeCls)
        tts_adapters._QWEN3_CACHE.clear()
        try:
            with tempfile.TemporaryDirectory() as tmp, \
                    mock.patch.dict(os.environ, {"DUP_QWEN3_MODEL_DIR": tmp}, clear=True), \
                    mock.patch.dict(sys.modules, {"torch": fake_torch, "qwen_tts": fake_qwen}):
                audio = tts_adapters.synth_qwen3("ryan", "Hello   Qwen", 48000, "100%")
                audio2 = tts_adapters.synth_qwen3("ryan", "Hello Qwen", 48000, "100%")
            self.assertEqual(audio.dtype, np.float32)
            self.assertAlmostEqual(audio.size / 48000, 0.1, delta=0.01)
            self.assertEqual(audio2.size, audio.size)
            self.assertEqual(len(load_calls), 1, "model should be cached per DUP_QWEN3_MODEL_DIR")
            self.assertEqual(load_calls[0][1].get("device_map"), "cuda:0")
            self.assertTrue(load_calls[0][1].get("local_files_only"))
        finally:
            tts_adapters._QWEN3_CACHE.clear()


class DeckIntegrationTests(unittest.TestCase):
    def _deck(self, speaker: str) -> dict:
        source = ROOT / "decks" / "studio-universal-demo-v2.json"
        deck = json.loads(source.read_text(encoding="utf-8"))
        deck["voice"] = {**(deck.get("voice") or {}), "speaker": speaker, "lang": "en"}
        return deck

    def test_validate_accepts_well_formed_adapter_speaker(self) -> None:
        deck = self._deck("openai:alloy")
        build_deck.validate_deck(deck, check_assets=False)

    def test_validate_rejects_unknown_adapter_voice(self) -> None:
        deck = self._deck("openai:not_a_voice")
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(deck, check_assets=False)

    def test_privacy_lock_refuses_cloud_voice_before_any_call(self) -> None:
        deck = self._deck("elevenlabs:21m00Tcm4TlvDq8ikWAM")
        with mock.patch("urllib.request.urlopen") as up:
            with self.assertRaises(build_deck.DeckValidationError) as ctx:
                build_deck.synthesize_deck(deck, offline_only=True, use_tts_cache=False)
        self.assertIn("Privacy Lock", str(ctx.exception))
        up.assert_not_called()

    def test_adapter_speaker_not_routed_to_silero_or_edge(self) -> None:
        """A cloud speaker must reach the adapter, never the offline Silero/Kokoro/Edge branches."""
        synth = build_deck.VoiceSynth.__new__(build_deck.VoiceSynth)
        synth.rate = "100%"
        with mock.patch.object(build_deck, "synth_adapter_speaker", return_value=np.zeros(10, np.float32)) as adapter:
            audio, bounds = build_deck.VoiceSynth.synth_with_timings(synth, "openai:alloy", "hello")
        adapter.assert_called_once()
        self.assertEqual(bounds, [])
        self.assertEqual(audio.size, 10)

    def test_adapter_speaker_refuses_ssml(self) -> None:
        synth = build_deck.VoiceSynth.__new__(build_deck.VoiceSynth)
        synth.rate = "100%"
        with self.assertRaises(TTSAdapterError):
            build_deck.VoiceSynth.synth_with_timings(synth, "openai:alloy", "hello", "<speak>hi</speak>")


if __name__ == "__main__":
    unittest.main()
