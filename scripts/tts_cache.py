"""Content-addressed per-slide TTS + word-alignment cache (fail-closed).

Keys every cached slide utterance on the exact inputs that determine its audio and
word timings: schema/DSP version, mode (single|podcast), language, speaker(s), base
rate, pacing spec, phrasing/SSML, spoken text (or dialogue turns), pronunciation table
digest, and ASR availability for English and Russian clips.

Cached captions and speech_windows are stored with offset_sec=0.0 and shifted by the
caller's `voice_delay_sec` on read, so reordering slides or changing transition frames
keeps cache hits valid.

Fail-closed guarantees:
- Any missing file, corrupt JSON, invalid WAV header, duration mismatch, or SHA-256
  mismatch is treated as a cache miss (logged explicitly, never returned).
- Writes are atomic (temp file + os.replace) so interrupted builds never leave partial
  entries behind.
"""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import importlib.util
import json
import os
import wave
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = ROOT / "work" / "tts_cache"
CACHE_SCHEMA_VERSION = "tts-cache-v1"


def pronunciation_digest(mapping: dict[str, str]) -> str:
    """Deterministic SHA-256 digest of the effective pronunciation dictionary."""
    raw = json.dumps(sorted(mapping.items()), ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def asr_state_tag(lang: str) -> str:
    """Tag describing local ASR availability for English and Russian word alignment."""
    if lang not in ("en", "ru"):
        return "none"
    has_fw = importlib.util.find_spec("faster_whisper") is not None
    if not has_fw:
        return "estimated"
    return "faster_whisper:base.en" if lang == "en" else "faster_whisper:small"


def _normalize_pacing(pacing_spec: Any) -> dict[str, Any] | None:
    if pacing_spec is None:
        return None
    if dataclasses.is_dataclass(pacing_spec):
        return dataclasses.asdict(pacing_spec)
    if isinstance(pacing_spec, dict):
        return dict(pacing_spec)
    return {"repr": repr(pacing_spec)}


def build_cache_key(
    *,
    mode: str,
    lang: str,
    speaker_a: str,
    speaker_b: str,
    base_rate: str,
    sample_rate: int,
    dsp_signature: str,
    pronunciation_sha: str,
    asr_tag: str,
    plain: str = "",
    voice_ssml: str | None = None,
    phrasing: bool = False,
    pacing_spec: Any = None,
    turns: list[tuple[str, str]] | None = None,
) -> str:
    """Compute a deterministic SHA-256 cache key for one slide's synthesized audio."""
    payload: dict[str, Any] = {
        "schema": CACHE_SCHEMA_VERSION,
        "mode": mode,
        "lang": lang,
        "speaker_a": speaker_a,
        "speaker_b": speaker_b if mode == "podcast" else "",
        "base_rate": str(base_rate),
        "sample_rate": int(sample_rate),
        "dsp": dsp_signature,
        "pronunciation_sha": pronunciation_sha,
        "asr": asr_tag,
    }
    if mode == "podcast":
        payload["turns"] = [[sp, txt] for sp, txt in (turns or [])]
    elif mode == "cinema_stage":
        # Must hash dialogue turns — otherwise script edits keep a stale WAV (Phase 1 hosts pack).
        payload["turns"] = [[sp, txt] for sp, txt in (turns or [])]
    else:
        payload["plain"] = plain
        payload["voice_ssml"] = voice_ssml or ""
        payload["phrasing"] = bool(phrasing)
        payload["pacing"] = _normalize_pacing(pacing_spec)
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def shift_captions(captions: list[dict[str, Any]], offset_sec: float) -> list[dict[str, Any]]:
    """Return a deep copy of captions shifted by `offset_sec` (rounded to 3 decimals)."""
    out: list[dict[str, Any]] = []
    for cue in captions:
        c = copy.deepcopy(cue)
        c["start_sec"] = round(float(c["start_sec"]) + offset_sec, 3)
        c["end_sec"] = round(float(c["end_sec"]) + offset_sec, 3)
        words = c.get("words")
        if isinstance(words, list):
            for w in words:
                w["start"] = round(float(w["start"]) + offset_sec, 3)
                w["end"] = round(float(w["end"]) + offset_sec, 3)
        out.append(c)
    return out


def shift_speech_windows(windows: list[list[float]], offset_sec: float) -> list[list[float]]:
    """Return a copy of `[start, end]` speech windows shifted by `offset_sec`."""
    return [
        [round(float(w[0]) + offset_sec, 3), round(float(w[1]) + offset_sec, 3)]
        for w in windows
    ]


def _wav_duration_and_sha(wav_path: Path, expected_sr: int) -> tuple[float, str] | None:
    """Validate WAV header (mono 16-bit at expected_sr) and return (duration_sec, sha256) or None."""
    if not wav_path.is_file():
        return None
    raw = wav_path.read_bytes()
    if len(raw) <= 44:
        return None
    try:
        with wave.open(str(wav_path), "rb") as wf:
            if wf.getnchannels() != 1 or wf.getsampwidth() != 2 or wf.getframerate() != expected_sr:
                return None
            nframes = wf.getnframes()
    except (wave.Error, OSError):
        return None
    if nframes <= 0:
        return None
    return nframes / float(expected_sr), hashlib.sha256(raw).hexdigest()


class SlideTTSCache:
    """Filesystem-backed content-addressed cache for slide TTS WAVs and metadata."""

    def __init__(self, cache_dir: Path | None = None, *, enabled: bool = True) -> None:
        self.cache_dir = Path(cache_dir) if cache_dir is not None else DEFAULT_CACHE_DIR
        self.enabled = bool(enabled)
        self.hits = 0
        self.misses = 0

    def _entry_paths(self, key: str) -> tuple[Path, Path]:
        sub = self.cache_dir / key[:2]
        return sub / f"{key}.wav", sub / f"{key}.json"

    def get(self, key: str, *, expected_sr: int) -> tuple[Path, dict[str, Any]] | None:
        """Return `(wav_path, meta)` on a verified cache hit, or `None` on miss/corruption."""
        if not self.enabled:
            self.misses += 1
            return None
        wav_path, meta_path = self._entry_paths(key)
        if not wav_path.is_file() or not meta_path.is_file():
            self.misses += 1
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            print(f"[tts-cache] corrupt meta for {key[:12]} -> regenerating")
            self.misses += 1
            return None
        if not isinstance(meta, dict) or meta.get("schema") != CACHE_SCHEMA_VERSION or meta.get("key") != key:
            print(f"[tts-cache] schema mismatch for {key[:12]} -> regenerating")
            self.misses += 1
            return None
        required = ("dur", "wav_sha256", "captions", "speech_windows", "slide_rate_used")
        if any(k not in meta for k in required):
            print(f"[tts-cache] incomplete meta for {key[:12]} -> regenerating")
            self.misses += 1
            return None
        wav_info = _wav_duration_and_sha(wav_path, expected_sr)
        if wav_info is None:
            print(f"[tts-cache] invalid wav for {key[:12]} -> regenerating")
            self.misses += 1
            return None
        wav_dur, wav_sha = wav_info
        if wav_sha != meta.get("wav_sha256") or abs(wav_dur - float(meta["dur"])) > 0.05:
            print(f"[tts-cache] wav digest/duration mismatch for {key[:12]} -> regenerating")
            self.misses += 1
            return None
        if not isinstance(meta["captions"], list) or not isinstance(meta["speech_windows"], list):
            print(f"[tts-cache] invalid captions/windows for {key[:12]} -> regenerating")
            self.misses += 1
            return None
        self.hits += 1
        return wav_path, meta

    def put(
        self,
        key: str,
        *,
        pcm_bytes: bytes,
        sample_rate: int,
        dur: float,
        captions_zero_offset: list[dict[str, Any]],
        speech_windows_zero_offset: list[list[float]],
        slide_rate_used: str,
        slide_wpm: float | None,
        extra_meta: dict[str, Any] | None = None,
    ) -> None:
        """Atomically persist synthesized PCM WAV and zero-offset metadata."""
        if not self.enabled:
            return
        wav_path, meta_path = self._entry_paths(key)
        wav_path.parent.mkdir(parents=True, exist_ok=True)
        pid = os.getpid()
        tmp_wav = wav_path.with_name(f"{key}.{pid}.tmp.wav")
        tmp_meta = meta_path.with_name(f"{key}.{pid}.tmp.json")
        try:
            with wave.open(str(tmp_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sample_rate)
                wf.writeframes(pcm_bytes)
            wav_sha = hashlib.sha256(tmp_wav.read_bytes()).hexdigest()
            meta = {
                "schema": CACHE_SCHEMA_VERSION,
                "key": key,
                "sample_rate": int(sample_rate),
                "dur": round(float(dur), 6),
                "wav_sha256": wav_sha,
                "slide_rate_used": slide_rate_used,
                "slide_wpm": slide_wpm,
                "captions": captions_zero_offset,
                "speech_windows": speech_windows_zero_offset,
            }
            if extra_meta:
                meta["extra"] = extra_meta
            tmp_meta.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp_wav, wav_path)
            os.replace(tmp_meta, meta_path)
        finally:
            tmp_wav.unlink(missing_ok=True)
            tmp_meta.unlink(missing_ok=True)
