"""Local Voice-to-Deck pipeline for DUP Presenter (Descript-style, 100% offline, fail-closed).

Takes a live voice / podcast recording (WAV, MP3, M4A, FLAC):
  1. ``trim_silence()`` removes long dead-air pauses via FFmpeg ``silenceremove``.
  2. ``transcribe_voice()`` extracts word-level timestamps using local ``faster-whisper``
     (fail-closed with install instructions if ``faster-whisper`` is not installed).
  3. ``segments_to_deck()`` converts timed segments into a valid DUP Presenter deck JSON
     with diverse slide types (zero consecutive duplicates) and matched ``min_duration_sec``.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import re
import subprocess
from pathlib import Path
from typing import Any

from audio_fx import AudioFXError, find_ffmpeg

ROOT = Path(__file__).resolve().parent.parent
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,63}$")


class VoiceToDeckError(RuntimeError):
    """Raised when live-voice processing or transcription cannot complete."""


def probe_faster_whisper() -> dict[str, Any]:
    """Report whether local ``faster-whisper`` is importable without loading model weights."""
    avail = importlib.util.find_spec("faster_whisper") is not None
    return {
        "available": avail,
        "reason": "ready" if avail else "pip install faster-whisper",
    }


def trim_silence(
    src_audio: Path,
    dst_audio: Path,
    *,
    noise_db: int = -38,
    min_silence_sec: float = 0.65,
) -> dict[str, Any]:
    """Remove long silent pauses from a live voice recording via FFmpeg (fail-closed)."""
    if not src_audio.is_file():
        raise VoiceToDeckError(f"Input audio not found: {src_audio}")
    try:
        ffmpeg = str(find_ffmpeg())
    except AudioFXError as exc:
        raise VoiceToDeckError(f"ffmpeg not found: {exc}") from exc
    dst_audio.parent.mkdir(parents=True, exist_ok=True)
    af = (
        f"silenceremove=start_periods=1:start_duration=0.1:start_threshold={int(noise_db)}dB:"
        f"stop_periods=-1:stop_duration={float(min_silence_sec):.2f}:stop_threshold={int(noise_db)}dB"
    )
    cmd = [ffmpeg, "-y", "-v", "error", "-i", str(src_audio), "-af", af, "-ar", "24000", "-ac", "1", str(dst_audio)]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if res.returncode != 0 or not dst_audio.is_file() or dst_audio.stat().st_size == 0:
        raise VoiceToDeckError(f"ffmpeg silence trim failed: {res.stderr.strip()[:240]}")
    return {"ok": True, "src": str(src_audio), "dst": str(dst_audio), "bytes": dst_audio.stat().st_size}


def transcribe_voice(
    audio_path: Path,
    *,
    model_size: str = "small",
    lang: str | None = None,
) -> dict[str, Any]:
    """Transcribe local audio with word-level timestamps using ``faster-whisper`` (fail-closed)."""
    if not audio_path.is_file():
        raise VoiceToDeckError(f"Audio file not found: {audio_path}")
    try:
        from faster_whisper import WhisperModel  # type: ignore[import-not-found]
    except ImportError as exc:
        raise VoiceToDeckError(
            "Missing optional dependency 'faster-whisper'. Install locally with: pip install faster-whisper"
        ) from exc

    model = WhisperModel(model_size, device="auto", compute_type="int8")
    raw_segments, info = model.transcribe(str(audio_path), language=lang, word_timestamps=True)
    segments: list[dict[str, Any]] = []
    for seg in raw_segments:
        text = (seg.text or "").strip()
        if not text:
            continue
        words = [
            {"word": (w.word or "").strip(), "start": round(float(w.start), 3), "end": round(float(w.end), 3)}
            for w in (getattr(seg, "words", None) or [])
            if (w.word or "").strip()
        ]
        segments.append({
            "start": round(float(seg.start), 3),
            "end": round(float(seg.end), 3),
            "text": text,
            "words": words,
        })
    if not segments:
        raise VoiceToDeckError(f"No speech segments detected in {audio_path}")
    detected_lang = str(getattr(info, "language", "") or lang or "ru")[:2]
    return {"ok": True, "lang": detected_lang, "segments": segments}


def segments_to_deck(
    segments: list[dict[str, Any]],
    *,
    slug: str,
    title: str,
    lang: str = "ru",
    theme: str = "neon_cyber",
    max_slides: int = 10,
) -> dict[str, Any]:
    """Convert timed speech segments into a DUP Presenter deck JSON with diverse slide types."""
    clean_slug = (slug or "").strip().lower()
    if not SLUG_RE.match(clean_slug):
        raise VoiceToDeckError(f"Invalid slug {slug!r}; expected lowercase [a-z0-9_-]")
    if not segments:
        raise VoiceToDeckError("Cannot build a deck from empty segments")

    # Group consecutive segments into balanced slide chunks (target ~12-18s per slide).
    chunks: list[dict[str, Any]] = []
    cur_texts: list[str] = []
    cur_start: float | None = None
    cur_end = 0.0
    for seg in segments:
        txt = str(seg.get("text") or "").strip()
        if not txt:
            continue
        s = float(seg.get("start") or 0.0)
        e = float(seg.get("end") or s + 3.0)
        if cur_start is None:
            cur_start = s
        cur_texts.append(txt)
        cur_end = max(cur_end, e)
        if (cur_end - cur_start) >= 12.0 and len(chunks) < max(1, max_slides - 2):
            chunks.append({"start": cur_start, "end": cur_end, "text": " ".join(cur_texts)})
            cur_texts = []
            cur_start = None
            cur_end = 0.0
    if cur_texts and cur_start is not None:
        chunks.append({"start": cur_start, "end": cur_end, "text": " ".join(cur_texts)})

    if not chunks:
        raise VoiceToDeckError("No non-empty text in segments")

    body_cycle = ("quote", "kpi", "timeline")
    slides: list[dict[str, Any]] = []
    for idx, ch in enumerate(chunks):
        dur = max(3, int(round(max(2.0, ch["end"] - ch["start"]))))
        text = ch["text"]
        headline = text.split(".")[0][:72].strip() or title
        sid = f"s{idx + 1:02d}"
        if idx == 0:
            slides.append({
                "id": sid,
                "type": "hero_3d",
                "title": title,
                "subtitle": headline,
                "voice_text": text,
                "min_duration_sec": dur,
                "transition": "light-leak",
            })
        elif idx == len(chunks) - 1 and len(chunks) > 1:
            slides.append({
                "id": sid,
                "type": "outro_3d",
                "title": title,
                "subtitle": headline,
                "voice_text": text,
                "min_duration_sec": dur,
            })
        else:
            st = body_cycle[(idx - 1) % len(body_cycle)]
            slide: dict[str, Any] = {
                "id": sid,
                "type": st,
                "title": headline,
                "voice_text": text,
                "min_duration_sec": dur,
                "transition": "whip-pan" if idx % 2 == 1 else "zoom-blur",
            }
            if st == "quote":
                slide["quote"] = text[:160]
                slide["author"] = title
            elif st == "kpi":
                slide["kpis"] = [
                    {"value": f"{dur}s", "label": "Segment Duration"},
                    {"value": f"{idx + 1}/{len(chunks)}", "label": "Chapter"},
                ]
            elif st == "timeline":
                slide["events"] = [
                    {"time": f"{int(ch['start'])}s", "title": headline[:44], "detail": text[:80]},
                    {"time": f"{int(ch['end'])}s", "title": "Next Beat", "detail": "Synced live audio"},
                ]
            slides.append(slide)

    return {
        "slug": clean_slug,
        "brand": title,
        "lang": lang if lang in {"ru", "en"} else "ru",
        "theme": theme,
        "aspect": "16:9",
        "caption_style": "karaoke",
        "transition": {"style": "light-leak", "frames": 12},
        "slides": slides,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Convert a live voice recording into a DUP Presenter deck JSON")
    ap.add_argument("audio", type=Path, help="Path to WAV/MP3/M4A voice recording")
    ap.add_argument("--slug", required=True, help="Output deck slug")
    ap.add_argument("--title", default="Live Voice Deck", help="Deck title")
    ap.add_argument("--lang", default=None, help="Language code (ru/en); auto-detected if omitted")
    ap.add_argument("--model", default="small", help="faster-whisper model size (tiny/base/small/medium)")
    ap.add_argument("--trim-silence", action="store_true", help="Trim dead-air pauses with FFmpeg before transcription")
    ap.add_argument("--out", type=Path, default=None, help="Destination deck JSON (default decks/<slug>.json)")
    args = ap.parse_args(argv)

    audio_in = args.audio
    if args.trim_silence:
        trimmed = ROOT / "work" / args.slug / "trimmed_voice.wav"
        trim_silence(audio_in, trimmed)
        audio_in = trimmed
    tr = transcribe_voice(audio_in, model_size=args.model, lang=args.lang)
    deck = segments_to_deck(tr["segments"], slug=args.slug, title=args.title, lang=tr["lang"])
    out_path = args.out or (ROOT / "decks" / f"{args.slug}.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[voice_to_deck] OK -> {out_path} ({len(deck['slides'])} slides)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
