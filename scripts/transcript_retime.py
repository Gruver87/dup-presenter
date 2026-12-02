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
