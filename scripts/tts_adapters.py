"""Optional TTS adapters: OpenAI, ElevenLabs (cloud) and Qwen3-TTS (local GPU). Fail-closed.

Speaker ids select the adapter, so a deck never needs an extra engine flag:
  - ``openai:<voice>``        OpenAI /v1/audio/speech (key: OPENAI_API_KEY, model: DUP_OPENAI_TTS_MODEL)
  - ``elevenlabs:<voice_id>`` ElevenLabs text-to-speech (key: ELEVENLABS_API_KEY, model: DUP_ELEVENLABS_MODEL)
  - ``qwen3:<name>``          Qwen3-TTS local weights (DUP_QWEN3_MODEL_DIR, requires CUDA torch)

Rules enforced here:
  - Cloud adapters send text to a third party, so every request needs a human-granted egress approval
    for the provider host (``scripts/egress_approve.py``). The urllib egress guard enforces this too.
  - Secrets come only from environment variables and are bound to their provider host in secret_guard.
  - TLS verification is the urllib default and is never disabled.
  - A failed adapter raises ``TTSAdapterError``. There is no silent switch to another voice.
  - The deck pipeline refuses cloud speakers under Privacy Lock (offline_only) before any call.
"""

from __future__ import annotations

import io
import json
import os
import re
import urllib.error
import urllib.request
import wave
from pathlib import Path

import numpy as np

from secret_guard import (
    EgressApprovalRequired,
    SecretLeakError,
    assert_no_secrets_in_text,
    ensure_egress_approval,
    install_egress_guard,
    redact_secrets,
)
from tts_engines import TTSEngineError, _resample_to, rate_to_speed

# Guard every urllib request made by this module (idempotent; no-op if already installed).
install_egress_guard()

OPENAI_HOST = "api.openai.com"
OPENAI_URL = f"https://{OPENAI_HOST}/v1/audio/speech"
OPENAI_VOICES: frozenset[str] = frozenset(
    {"alloy", "ash", "ballad", "coral", "echo", "fable", "nova", "onyx", "sage", "shimmer", "verse"}
)
OPENAI_DEFAULT_MODEL = "gpt-4o-mini-tts"

ELEVEN_HOST = "api.elevenlabs.io"
ELEVEN_URL_TEMPLATE = f"https://{ELEVEN_HOST}/v1/text-to-speech/{{voice_id}}?output_format=pcm_24000"
ELEVEN_NATIVE_SR = 24000
ELEVEN_DEFAULT_MODEL = "eleven_multilingual_v2"
ELEVEN_SPEED_RANGE = (0.7, 1.2)  # ElevenLabs voice_settings.speed bounds; out-of-range rates are refused

QWEN3_PREFIX = "qwen3:"
CLOUD_PROVIDERS: frozenset[str] = frozenset({"openai", "elevenlabs"})
ADAPTER_PROVIDERS: frozenset[str] = CLOUD_PROVIDERS | frozenset({"qwen3"})

TIMEOUT_SEC = 60.0
MAX_RESPONSE_BYTES = 32 * 1024 * 1024
MAX_INPUT_CHARS = 4000
_ELEVEN_VOICE_RE = re.compile(r"^[A-Za-z0-9]{8,40}$")
_VOICE_NAME_RE = re.compile(r"^[a-z_]{1,32}$")


class TTSAdapterError(TTSEngineError):
    """A TTS adapter is not configured, not approved, or returned unusable audio."""


def parse_speaker(speaker: str) -> tuple[str, str]:
    """Split ``provider:voice`` and validate both parts. Raises TTSAdapterError."""
    raw = str(speaker or "")
    provider, sep, voice = raw.partition(":")
    if not sep or provider not in ADAPTER_PROVIDERS:
        raise TTSAdapterError(f"not an adapter speaker id: {raw!r}")
    if provider == "elevenlabs":
        if not _ELEVEN_VOICE_RE.match(voice):
            raise TTSAdapterError("elevenlabs voice id must be 8..40 alphanumeric characters")
    elif provider == "openai":
        if voice not in OPENAI_VOICES:
            raise TTSAdapterError(f"unknown OpenAI voice {voice!r}; allowed: {sorted(OPENAI_VOICES)}")
    elif not _VOICE_NAME_RE.match(voice):
        raise TTSAdapterError("qwen3 speaker name must be lowercase letters or underscores")
    return provider, voice


def is_adapter_speaker(speaker: str) -> bool:
    """True when the speaker id selects one of the optional adapters (cloud or local)."""
    return str(speaker or "").partition(":")[0] in ADAPTER_PROVIDERS and ":" in str(speaker or "")


def is_cloud_speaker(speaker: str) -> bool:
    """True when the speaker sends text to a third-party cloud host."""
    return str(speaker or "").partition(":")[0] in CLOUD_PROVIDERS and ":" in str(speaker or "")


def _speed(rate: str) -> float:
    """Deck rate ('95%') -> speed in 0.5..1.5, raised as TTSAdapterError so callers see one error type."""
    try:
        return rate_to_speed(rate)
    except TTSEngineError as exc:
        raise TTSAdapterError(str(exc)) from exc


def _check_text(text: str) -> str:
    clean = " ".join(str(text or "").split())
    if not clean:
        raise TTSAdapterError("empty text for TTS adapter")
    if len(clean) > MAX_INPUT_CHARS:
        raise TTSAdapterError(f"text is {len(clean)} characters; adapter limit is {MAX_INPUT_CHARS}")
    try:
        assert_no_secrets_in_text(clean, context="cloud TTS text")
    except SecretLeakError as exc:
        raise TTSAdapterError(f"cloud TTS blocked: {redact_secrets(str(exc))}") from exc
    return clean


def _require_approval(host: str) -> None:
    try:
        ok = ensure_egress_approval(host) is not None
    except EgressApprovalRequired:
        ok = False
    if not ok:
        raise TTSAdapterError(
            f"no egress approval for {host!r}; grant one with: python scripts/egress_approve.py --host {host}"
        )


def _post_json(url: str, host: str, headers: dict[str, str], body: dict) -> bytes:
    """POST JSON through the guarded urllib opener. Response bodies are never echoed into errors."""
    _require_approval(host)
    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as resp:
            status = getattr(resp, "status", 200)
            data = resp.read(MAX_RESPONSE_BYTES + 1)
    except EgressApprovalRequired as exc:
        raise TTSAdapterError(redact_secrets(str(exc))) from exc
    except SecretLeakError as exc:
        raise TTSAdapterError(f"egress blocked for {host!r}: {redact_secrets(str(exc))}") from exc
    except urllib.error.HTTPError as exc:
        raise TTSAdapterError(f"{host} returned HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TTSAdapterError(f"{host} unreachable: {type(exc).__name__}") from exc
    if status != 200:
        raise TTSAdapterError(f"{host} returned HTTP {status}")
    if len(data) > MAX_RESPONSE_BYTES:
        raise TTSAdapterError(f"{host} response exceeds {MAX_RESPONSE_BYTES} bytes")
    return data


def _wav_to_mono(data: bytes, sr: int) -> np.ndarray:
    try:
        with wave.open(io.BytesIO(data), "rb") as wf:
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            rate = wf.getframerate()
            frames = wf.readframes(wf.getnframes())
    except (wave.Error, EOFError) as exc:
        raise TTSAdapterError("OpenAI did not return a WAV payload") from exc
    if sampwidth != 2:
        raise TTSAdapterError(f"unsupported WAV sample width {sampwidth} bytes (expected 16-bit)")
    samples = np.frombuffer(frames, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return _finish(samples, rate, sr, "OpenAI")


def _finish(samples: np.ndarray, src_sr: int, sr: int, provider: str) -> np.ndarray:
    if samples.size == 0 or not np.isfinite(samples).all():
        raise TTSAdapterError(f"{provider} produced invalid audio")
    return _resample_to(samples.reshape(-1), src_sr, sr)


def synth_openai(voice: str, text: str, sr: int, rate: str) -> np.ndarray:
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise TTSAdapterError("OPENAI_API_KEY is not set")
    model = os.environ.get("DUP_OPENAI_TTS_MODEL", "").strip() or OPENAI_DEFAULT_MODEL
    body = {
        "model": model,
        "voice": voice,
        "input": _check_text(text),
        "response_format": "wav",
        "speed": _speed(rate),
    }
    data = _post_json(OPENAI_URL, OPENAI_HOST, {"Authorization": f"Bearer {api_key}"}, body)
    return _wav_to_mono(data, sr)


def synth_elevenlabs(voice_id: str, text: str, sr: int, rate: str) -> np.ndarray:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise TTSAdapterError("ELEVENLABS_API_KEY is not set")
    speed = _speed(rate)
    lo, hi = ELEVEN_SPEED_RANGE
    if not lo <= speed <= hi:
        raise TTSAdapterError(f"ElevenLabs supports rate {lo:.0%}..{hi:.0%}; got {rate!r}")
    model = os.environ.get("DUP_ELEVENLABS_MODEL", "").strip() or ELEVEN_DEFAULT_MODEL
    body = {
        "text": _check_text(text),
        "model_id": model,
        "voice_settings": {"speed": speed},
    }
    url = ELEVEN_URL_TEMPLATE.format(voice_id=voice_id)
    data = _post_json(url, ELEVEN_HOST, {"xi-api-key": api_key, "Accept": "audio/pcm"}, body)
    if len(data) == 0 or len(data) % 2:
        raise TTSAdapterError("ElevenLabs returned an invalid PCM payload")
    samples = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
    return _finish(samples, ELEVEN_NATIVE_SR, sr, "ElevenLabs")


_QWEN3_CACHE: dict[str, object] = {}


def qwen3_preflight() -> Path:
    """Refuse Qwen3-TTS unless local weights, torch+CUDA and qwen_tts are all present. Never downloads."""
    model_dir = os.environ.get("DUP_QWEN3_MODEL_DIR", "").strip()
    if not model_dir:
        raise TTSAdapterError("qwen3: DUP_QWEN3_MODEL_DIR is not set (local Qwen3-TTS weights directory)")
    mdir = Path(model_dir)
    if not mdir.is_dir():
        raise TTSAdapterError(f"qwen3: DUP_QWEN3_MODEL_DIR is not a directory: {model_dir}")
    try:
        import torch
    except ImportError as exc:
        raise TTSAdapterError("qwen3: torch is not installed (GPU build required)") from exc
    if not torch.cuda.is_available():
        raise TTSAdapterError("qwen3: CUDA GPU is not available; the Qwen3-TTS adapter is GPU-only")
    try:
        import qwen_tts  # noqa: F401
    except ImportError as exc:
        raise TTSAdapterError("qwen3: qwen-tts package is not installed (pip install qwen-tts)") from exc
    return mdir


def _load_qwen3(model_dir: Path):
    key = str(model_dir.resolve())
    cached = _QWEN3_CACHE.get(key)
    if cached is not None:
        return cached
    import torch
    from qwen_tts import Qwen3TTSModel

    dtype = getattr(torch, "bfloat16", None)
    kwargs: dict[str, object] = {"device_map": "cuda:0", "local_files_only": True}
    if dtype is not None:
        kwargs["dtype"] = dtype
    try:
        model = Qwen3TTSModel.from_pretrained(str(model_dir), **kwargs)
    except Exception as exc:
        raise TTSAdapterError(f"qwen3: failed to load local weights from {model_dir}: {type(exc).__name__}: {exc}") from exc
    _QWEN3_CACHE[key] = model
    return model


def synth_qwen3(name: str, text: str, sr: int, rate: str) -> np.ndarray:
    """Synthesize one utterance with local Qwen3-TTS on CUDA GPU. Fail-closed; never downloads or falls back."""
    clean = " ".join(str(text or "").split())
    if not clean:
        raise TTSAdapterError("qwen3: empty text")
    _speed(rate)  # validate deck rate range
    model_dir = qwen3_preflight()
    model = _load_qwen3(model_dir)
    try:
        wavs, got_sr = model.generate_custom_voice(text=clean, speaker=name)
    except Exception as exc:
        raise TTSAdapterError(f"qwen3: synthesis failed for speaker {name!r}: {type(exc).__name__}: {exc}") from exc
    if not wavs or int(got_sr) <= 0:
        raise TTSAdapterError("qwen3: model returned empty audio or invalid sample rate")
    first = wavs[0] if isinstance(wavs, (list, tuple)) else wavs
    samples = np.asarray(first, dtype=np.float32).reshape(-1)
    return _finish(samples, int(got_sr), sr, "Qwen3")


def synth_adapter_speaker(speaker: str, text: str, sr: int, rate: str = "100%") -> np.ndarray:
    """Synthesize one utterance with an adapter speaker. Returns mono float32 at ``sr``. Raises TTSAdapterError."""
    provider, voice = parse_speaker(speaker)
    if provider == "openai":
        return synth_openai(voice, text, sr, rate)
    if provider == "elevenlabs":
        return synth_elevenlabs(voice, text, sr, rate)
    return synth_qwen3(voice, text, sr, rate)
