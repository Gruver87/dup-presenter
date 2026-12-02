"""Transcript-edit → retime slide captions / word timings (Descript-like, offline).

Given an existing caption cue list (with optional word timings) and an edited
plain-text transcript, redistribute timings across the new words while preserving
the original overall ``[start, end]`` span of each cue (or the whole slide).

Fail-closed:
- Empty edited text refused
- Non-positive original span refused
- Does not invent media; does not call cloud
"""

from __future__ import annotations

import copy
import re
from pathlib import Path
from typing import Any

_WORD_RE = re.compile(r"\S+")


class TranscriptRetimeError(ValueError):
    """Fail-closed transcript retime error."""


def _tokenize(text: str) -> list[str]:
    return _WORD_RE.findall(str(text or "").strip())


def retime_words(
    original_words: list[dict[str, Any]],
    edited_text: str,
    *,
    start_sec: float | None = None,
    end_sec: float | None = None,
) -> list[dict[str, Any]]:
    """Map ``edited_text`` onto the time span of ``original_words`` (or explicit bounds).

    Each output item is ``{"w": token, "start": float, "end": float}``.
    """
    tokens = _tokenize(edited_text)
    if not tokens:
        raise TranscriptRetimeError("edited transcript is empty")

    if original_words:
        try:
            t0 = float(original_words[0].get("start", original_words[0].get("start_sec", 0)))
            t1 = float(original_words[-1].get("end", original_words[-1].get("end_sec", t0)))
        except (TypeError, ValueError, IndexError, KeyError) as exc:
            raise TranscriptRetimeError(f"unreadable original word timings: {exc}") from exc
    else:
        if start_sec is None or end_sec is None:
            raise TranscriptRetimeError("without original_words, start_sec and end_sec are required")
        t0, t1 = float(start_sec), float(end_sec)

    if start_sec is not None:
        t0 = float(start_sec)
    if end_sec is not None:
        t1 = float(end_sec)
    if t1 <= t0:
        raise TranscriptRetimeError(f"invalid span start={t0} end={t1}")

    span = t1 - t0
    n = len(tokens)
    # Equal-weight distribution (industrial v1; no cloud alignment).
    out: list[dict[str, Any]] = []
    for i, tok in enumerate(tokens):
        s = t0 + span * (i / n)
        e = t0 + span * ((i + 1) / n)
        out.append({"w": tok, "start": round(s, 3), "end": round(max(e, s + 0.04), 3)})
    # Snap last end to t1 for exact cover
    out[-1]["end"] = round(t1, 3)
    return out


def retime_captions(
    captions: list[dict[str, Any]],
    edited_text: str,
) -> list[dict[str, Any]]:
    """Retime a slide's caption cue list from a single edited transcript string.

    Uses the first cue's start and last cue's end as the global span, then rebuilds
    one cue (or keeps cue count if ``|`` separators are used in edited_text).
    """
    if not captions:
        raise TranscriptRetimeError("captions list is empty")
    try:
        t0 = float(captions[0]["start_sec"])
        t1 = float(captions[-1]["end_sec"])
    except (KeyError, TypeError, ValueError) as exc:
        raise TranscriptRetimeError(f"captions missing start_sec/end_sec: {exc}") from exc
    if t1 <= t0:
        raise TranscriptRetimeError("captions span must be positive")

    # Optional multi-cue split: "line one | line two"
    parts = [p.strip() for p in str(edited_text).split("|") if p.strip()]
    if not parts:
        raise TranscriptRetimeError("edited transcript is empty")

    if len(parts) == 1:
        words = retime_words([], parts[0], start_sec=t0, end_sec=t1)
        return [
            {
                "start_sec": t0,
                "end_sec": t1,
                "text": parts[0],
                "words": [{"w": w["w"], "start": w["start"], "end": w["end"]} for w in words],
            }
        ]

    span = t1 - t0
    # Weight by token count
    weights = [max(1, len(_tokenize(p))) for p in parts]
    total_w = sum(weights)
    out: list[dict[str, Any]] = []
    cursor = t0
    for i, (part, w) in enumerate(zip(parts, weights)):
        frag = span * (w / total_w)
        end = t1 if i == len(parts) - 1 else cursor + frag
        words = retime_words([], part, start_sec=cursor, end_sec=end)
        out.append(
            {
                "start_sec": round(cursor, 3),
                "end_sec": round(end, 3),
                "text": part,
                "words": [{"w": x["w"], "start": x["start"], "end": x["end"]} for x in words],
            }
        )
        cursor = end
    return out


def apply_retime_to_slide(slide: dict[str, Any], edited_text: str) -> dict[str, Any]:
    """Return a deep-copied slide with retimed ``captions`` and updated ``voice_text``."""
    out = copy.deepcopy(slide)
    caps = out.get("captions")
    if not isinstance(caps, list) or not caps:
        # Fall back to min_duration_sec window from 0
        dur = float(out.get("min_duration_sec") or 0)
        if dur <= 0:
            raise TranscriptRetimeError("slide has no captions and no min_duration_sec for retime")
        words = retime_words([], edited_text, start_sec=0.0, end_sec=dur)
        out["captions"] = [
            {
                "start_sec": 0.0,
                "end_sec": round(dur, 3),
                "text": " ".join(t["w"] for t in words),
                "words": words,
            }
        ]
    else:
        out["captions"] = retime_captions(caps, edited_text)
    plain = " ".join(c.get("text", "") for c in out["captions"]).strip()
    out["voice_text"] = plain
    if "voice_ssml" in out:
        out.pop("voice_ssml", None)
    return out


def _atempo_chain(rate: float) -> str:
    """Single-stage ffmpeg atempo (must be within 0.5..2.0)."""
    remaining = float(rate)
    if remaining < 0.5 or remaining > 2.0:
        raise TranscriptRetimeError(
            f"audio warp rate {remaining:.3f} outside 0.5..2.0; refuse extreme rubber-band"
        )
    return f"atempo={remaining:.6f}"


def warp_voice_audio(
    src: Path,
    dest: Path,
    *,
    source_duration_sec: float,
    target_duration_sec: float,
) -> dict[str, Any]:
    """Time-stretch ``src`` audio to ``target_duration_sec`` via ffmpeg atempo (no pitch claim).

    Fail-closed if ffmpeg missing, durations invalid, or rate outside 0.5..2.0.
    """
    import subprocess

    src_p = Path(src)
    dest_p = Path(dest)
    if not src_p.is_file():
        raise TranscriptRetimeError(f"voice_audio missing: {src_p}")
    try:
        src_dur = float(source_duration_sec)
        tgt_dur = float(target_duration_sec)
    except (TypeError, ValueError) as exc:
        raise TranscriptRetimeError(f"durations must be float: {exc}") from exc
    if src_dur <= 0.05 or tgt_dur <= 0.05:
        raise TranscriptRetimeError(f"durations too small: src={src_dur} tgt={tgt_dur}")
    rate = src_dur / tgt_dur  # >1 = speed up to fit shorter target
    filt = _atempo_chain(rate)

    from audio_fx import find_ffmpeg

    ffmpeg = find_ffmpeg()
    dest_p.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest_p.with_suffix(dest_p.suffix + ".part")
    cmd = [
        str(ffmpeg),
        "-y",
        "-i",
        str(src_p),
        "-filter:a",
        filt,
        "-vn",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        str(tmp),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0 or not tmp.is_file() or tmp.stat().st_size < 256:
        tmp.unlink(missing_ok=True)
        tail = (r.stderr or r.stdout or "")[-400:]
        raise TranscriptRetimeError(f"ffmpeg atempo failed (exit {r.returncode}): {tail}")
    tmp.replace(dest_p)
    return {
        "ok": True,
        "src": str(src_p),
        "dest": str(dest_p),
        "source_duration_sec": round(src_dur, 3),
        "target_duration_sec": round(tgt_dur, 3),
        "atempo_rate": round(rate, 4),
        "filter": filt,
        "honesty": "ffmpeg atempo time-stretch; not Descript-grade phonetic alignment",
    }


def apply_retime_with_audio(
    slide: dict[str, Any],
    edited_text: str,
    *,
    public_root: Path,
    warp_audio: bool = False,
) -> tuple[dict[str, Any], list[str]]:
    """Retime captions; optionally warp ``voice_audio`` to the new caption span.

    Returns (slide, warnings). When ``warp_audio`` is false, keeps prior honesty warning.
    """
    warnings: list[str] = []
    out = apply_retime_to_slide(slide, edited_text)
    caps = out.get("captions") or []
    if not caps:
        return out, warnings
    new_span = float(caps[-1]["end_sec"]) - float(caps[0]["start_sec"])
    va = str(out.get("voice_audio") or "").strip()
    if not va:
        return out, warnings
    if not warp_audio:
        warnings.append(
            "voice_audio present: retime updates voice_text/captions only; pass warp_audio=true for atempo"
        )
        return out, warnings

    src = Path(public_root) / va.replace("\\", "/")
    old_caps = slide.get("captions") or []
    if old_caps:
        try:
            old_span = float(old_caps[-1]["end_sec"]) - float(old_caps[0]["start_sec"])
        except (TypeError, ValueError, KeyError):
            old_span = new_span
    else:
        old_span = float(slide.get("min_duration_sec") or new_span)

    dest = src.with_name(src.stem + "_retimed" + src.suffix)
    info = warp_voice_audio(src, dest, source_duration_sec=old_span, target_duration_sec=new_span)
    try:
        rel = dest.relative_to(Path(public_root)).as_posix()
    except ValueError:
        rel = dest.as_posix()
    out["voice_audio"] = rel
    out["voice_audio_retime"] = info
    warnings.append(info["honesty"])
    return out, warnings
