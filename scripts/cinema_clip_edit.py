"""Cinema_clip trim / split helpers for console timeline (no JSON hand-edit).

Invariants:
- Only ``cinema_clip`` slides with a single ``cinema.src`` (not multi-shot) are edited.
- ``start_sec`` / ``end_sec`` stay consistent (end > start >= 0).
- Split inserts a new slide after the source; ids stay unique.
- Never invent media paths; never silent no-op on wrong type.
"""

from __future__ import annotations

import copy
import re
from typing import Any

from slide_edit import SlideEditError, get_slide, slide_ids

_SID_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


class CinemaClipEditError(SlideEditError):
    """Fail-closed cinema_clip timeline edit error."""


def _index_of(deck: dict[str, Any], slide_id: str) -> int:
    return int(get_slide(deck, slide_id)["index"])


def _cinema_single_src(slide: dict[str, Any]) -> dict[str, Any]:
    if str(slide.get("type") or "") != "cinema_clip":
        raise CinemaClipEditError(f"slide {slide.get('id')!r} is not cinema_clip")
    cinema = slide.get("cinema")
    if not isinstance(cinema, dict):
        raise CinemaClipEditError(f"slide {slide.get('id')!r} missing cinema object")
    if cinema.get("shots"):
        raise CinemaClipEditError(
            f"slide {slide.get('id')!r} uses cinema.shots; trim/split only supports single cinema.src"
        )
    src = cinema.get("src")
    if not isinstance(src, str) or not src.strip():
        raise CinemaClipEditError(f"slide {slide.get('id')!r} has no cinema.src")
    return cinema


def _bounds(cinema: dict[str, Any]) -> tuple[float, float | None]:
    start = float(cinema.get("start_sec") or 0.0)
    if start < 0:
        raise CinemaClipEditError("start_sec must be >= 0")
    end_raw = cinema.get("end_sec")
    end = float(end_raw) if end_raw is not None else None
    if end is not None and end <= start:
        raise CinemaClipEditError(f"end_sec ({end}) must be > start_sec ({start})")
    return start, end


def trim_cinema_clip(
    deck: dict[str, Any],
    slide_id: str,
    *,
    start_sec: float,
    end_sec: float | None = None,
) -> dict[str, Any]:
    """Set ``cinema.start_sec`` / ``cinema.end_sec`` on one cinema_clip slide."""
    start = float(start_sec)
    if start < 0:
        raise CinemaClipEditError("start_sec must be >= 0")
    out = copy.deepcopy(deck)
    idx = _index_of(out, slide_id)
    slide = out["slides"][idx]
    cinema = _cinema_single_src(slide)
    if end_sec is None:
        cinema["start_sec"] = round(start, 3)
        cinema.pop("end_sec", None)
    else:
        end = float(end_sec)
        if end <= start:
            raise CinemaClipEditError(f"end_sec ({end}) must be > start_sec ({start})")
        cinema["start_sec"] = round(start, 3)
        cinema["end_sec"] = round(end, 3)
    if end_sec is not None:
        span = float(end_sec) - start
        if span > 0.2:
            slide["min_duration_sec"] = round(span, 3)
    return out


def _next_split_id(existing: list[str], base: str) -> str:
    root = re.sub(r"[^a-z0-9_]", "", base.lower())[:20] or "clip"
    for i in range(2, 200):
        cand = f"{root}_p{i}"
        if cand not in existing and _SID_RE.match(cand):
            return cand
    raise CinemaClipEditError("cannot allocate unique slide id for split")


def split_cinema_clip(
    deck: dict[str, Any],
    slide_id: str,
    *,
    at_sec: float,
) -> dict[str, Any]:
    """Split one cinema_clip at ``at_sec`` into two slides sharing the same ``src``.

    Left keeps [start, at); right is [at, end). Absolute timeline seconds on the media.
    """
    cut = float(at_sec)
    if cut <= 0:
        raise CinemaClipEditError("at_sec must be > 0")
    out = copy.deepcopy(deck)
    idx = _index_of(out, slide_id)
    slide = out["slides"][idx]
    cinema = _cinema_single_src(slide)
    start, end = _bounds(cinema)
    if cut <= start:
        raise CinemaClipEditError(f"at_sec ({cut}) must be > current start_sec ({start})")
    if end is not None and cut >= end:
        raise CinemaClipEditError(f"at_sec ({cut}) must be < current end_sec ({end})")

    left = copy.deepcopy(slide)
    right = copy.deepcopy(slide)
    new_id = _next_split_id(slide_ids(out), str(slide.get("id") or "clip"))
    right["id"] = new_id
    right["title"] = f"{slide.get('title') or new_id} (part 2)"

    left_cinema = left["cinema"]
    right_cinema = right["cinema"]
    left_cinema["start_sec"] = round(start, 3)
    left_cinema["end_sec"] = round(cut, 3)
    right_cinema["start_sec"] = round(cut, 3)
    if end is not None:
        right_cinema["end_sec"] = round(end, 3)
    else:
        right_cinema.pop("end_sec", None)

    left_span = cut - start
    right_span = (end - cut) if end is not None else max(1.0, float(slide.get("min_duration_sec") or 5) / 2)
    left["min_duration_sec"] = round(max(0.5, left_span), 3)
    right["min_duration_sec"] = round(max(0.5, right_span), 3)

    if right.get("voice_text") and not str(right.get("voice_text")).endswith(" (cont.)"):
        right["voice_text"] = f"{right['voice_text']} (cont.)"

    out["slides"][idx] = left
    out["slides"].insert(idx + 1, right)
    return out
