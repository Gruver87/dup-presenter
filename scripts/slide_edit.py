"""Slide-level edits for deck JSON files (backing the MCP slide tools).

Invariants:
- Every edit returns a NEW deck dict; the input is never mutated.
- Every resulting deck passes `build_deck.validate_deck` (with asset checks) before it is
  returned or written. A deck that fails validation is refused, never saved.
- Slide ids stay unique and are never renamed by `update_slide`.
- The deck `slug` is never changed by a slide edit.
- Writes are atomic (temp file in the same directory + `os.replace`) and only target a
  `*.json` file directly inside the decks directory.
- `write=False` is the default at the MCP layer: callers get a preview unless they opt in.
"""

from __future__ import annotations

import copy
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from build_deck import DeckValidationError, validate_deck

_DECK_FILE_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,80}\.json")


class SlideEditError(ValueError):
    """Raised when a slide edit is refused. The message is safe to show to the caller."""


def resolve_deck_file(decks_dir: Path, deck: str) -> Path:
    """Map a deck argument (`decks/x.json`, `x.json`) to a file inside `decks_dir`.

    Refuses anything that is not a plain `<name>.json` directly inside `decks_dir`,
    which blocks path traversal and writes outside the decks folder.
    """
    raw = str(deck or "").strip().replace("\\", "/")
    name = raw.rsplit("/", 1)[-1] if raw else ""
    if raw and "/" in raw and raw.rsplit("/", 1)[0] not in ("decks", ""):
        raise SlideEditError(f"deck must live in decks/: {deck!r}")
    if not _DECK_FILE_RE.fullmatch(name):
        raise SlideEditError(f"invalid deck file name {deck!r}; expected <name>.json inside decks/")
    path = (decks_dir / name).resolve()
    if path.parent != decks_dir.resolve():
        raise SlideEditError(f"deck path escapes decks/: {deck!r}")
    if not path.is_file():
        raise SlideEditError(f"deck not found: decks/{name}")
    return path


def load_deck_file(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SlideEditError(f"cannot read deck {path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise SlideEditError(f"deck {path.name} is not a JSON object")
    return data


def slide_ids(deck: dict[str, Any]) -> list[str]:
    return [str(s.get("id", "")) for s in (deck.get("slides") or [])]


def _find_index(deck: dict[str, Any], slide_id: str) -> int:
    sid = str(slide_id or "").strip()
    if not sid:
        raise SlideEditError("slide_id is required")
    for idx, slide in enumerate(deck.get("slides") or []):
        if str(slide.get("id", "")) == sid:
            return idx
    raise SlideEditError(f"slide id {sid!r} not found; known ids: {slide_ids(deck)}")


def _checked(deck: dict[str, Any]) -> dict[str, Any]:
    """Validate the resulting deck with asset checks. Fail closed on any problem."""
    try:
        validate_deck(deck, check_assets=True)
    except DeckValidationError as exc:
        raise SlideEditError(f"edit refused, resulting deck is invalid: {exc}") from exc
    return deck


def get_slide(deck: dict[str, Any], slide_id: str) -> dict[str, Any]:
    idx = _find_index(deck, slide_id)
    return {"index": idx, "slide": copy.deepcopy(deck["slides"][idx]), "slide_count": len(deck["slides"])}


def update_slide(deck: dict[str, Any], slide_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    """Shallow-merge `patch` into one slide. A `null` value removes that key.

    The slide `id` cannot be changed here (use remove_slide + insert_slide), so references
    from other tooling to the id stay valid.
    """
    if not isinstance(patch, dict) or not patch:
        raise SlideEditError("patch must be a non-empty object")
    if "id" in patch:
        raise SlideEditError("patch cannot change the slide id; use remove_slide and insert_slide")
    out = copy.deepcopy(deck)
    idx = _find_index(out, slide_id)
    slide = out["slides"][idx]
    for key, value in patch.items():
        if value is None:
            slide.pop(key, None)
        else:
            slide[key] = copy.deepcopy(value)
    return _checked(out)


def insert_slide(deck: dict[str, Any], slide: dict[str, Any], after_id: str = "") -> dict[str, Any]:
    """Insert a new slide after `after_id`; an empty `after_id` inserts it first."""
    if not isinstance(slide, dict) or not str(slide.get("id", "")).strip():
        raise SlideEditError("slide must be an object with a non-empty id")
    out = copy.deepcopy(deck)
    if str(slide["id"]) in slide_ids(out):
        raise SlideEditError(f"slide id {slide['id']!r} already exists")
    position = 0 if not str(after_id or "").strip() else _find_index(out, after_id) + 1
    out["slides"].insert(position, copy.deepcopy(slide))
    return _checked(out)


def remove_slide(deck: dict[str, Any], slide_id: str) -> dict[str, Any]:
    out = copy.deepcopy(deck)
    idx = _find_index(out, slide_id)
    if len(out["slides"]) <= 1:
        raise SlideEditError("refusing to remove the last slide; a deck needs at least one slide")
    del out["slides"][idx]
    return _checked(out)


def move_slide(deck: dict[str, Any], slide_id: str, to_index: int) -> dict[str, Any]:
    """Move a slide to 0-based position `to_index` in the final order."""
    out = copy.deepcopy(deck)
    idx = _find_index(out, slide_id)
    n = len(out["slides"])
    if not isinstance(to_index, int) or isinstance(to_index, bool) or not (0 <= to_index < n):
        raise SlideEditError(f"to_index must be an integer in 0..{n - 1}")
    slide = out["slides"].pop(idx)
    out["slides"].insert(to_index, slide)
    return _checked(out)


def write_deck_atomic(path: Path, deck: dict[str, Any]) -> None:
    """Persist an already-validated deck atomically. Caller must validate first."""
    text = json.dumps(deck, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
