"""Deck, storyboard, resolved preview and sequence GET routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); console_get_routes.py assembles the route table.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from console_context import ConsoleCtx  # noqa: E402
from console_system import (  # noqa: E402
    _valid_slug,
    read_deck_detail,
)
from storyboard_gate import StoryboardGateError, storyboard_view  # noqa: E402
from sequence_studio import SequenceError, get_sequence, list_sequences  # noqa: E402


def _get_deck(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/deck"""
    slug = (qs.get("slug") or [""])[0]
    try:
        h._json(200, read_deck_detail(slug))
    except (ValueError, FileNotFoundError) as exc:
        h._json(404, {"ok": False, "error": str(exc)})


def _get_storyboard(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/storyboard"""
    slug = (qs.get("slug") or [""])[0]
    try:
        slug = _valid_slug(slug)
        view = storyboard_view(slug)
    except (ValueError, StoryboardGateError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, **view, "frames_base": f"/storyboard/{slug}/"})


def _get_preview_resolved(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/preview/resolved"""
    # Live preview source: per-slug resolved deck when ?slug= is given, else Studio fallback.
    slug_q = (qs.get("slug", [""])[0] or "").strip()
    if slug_q:
        if not (all(c.isalnum() or c in ("-", "_") for c in slug_q) and len(slug_q) <= 64):
            h._json(400, {"ok": False, "error": "Некорректное имя колоды для превью."})
            return
        resolved = ctx.root / "src" / "generated" / "resolved" / f"{slug_q}.json"
        if not resolved.is_file():
            h._json(404, {
                "ok": False,
                "error": f"Для колоды {slug_q} ещё нет превью. Сначала соберите черновик этой колоды.",
            })
            return
    else:
        resolved = ctx.root / "src" / "generated" / "deck_resolved.json"
        if not resolved.is_file():
            h._json(404, {
                "ok": False,
                "error": "no resolved deck yet: run python scripts/build_deck.py <deck> --skip-tts first",
            })
            return
    try:
        resolved_deck = json.loads(resolved.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        h._json(500, {"ok": False, "error": f"resolved deck unreadable: {type(exc).__name__}"})
        return
    h._json(200, {"ok": True, "deck": resolved_deck})


def _get_sequence(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /api/sequence"""
    slug = (qs.get("slug") or [""])[0].strip()
    try:
        seq = get_sequence(slug) if slug else None
    except SequenceError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "sequences": list_sequences(), "sequence": seq})


ROUTES: dict[str, Callable[[ConsoleCtx, Any, Any, dict, Any], None]] = {
    "/api/deck": _get_deck,
    "/api/storyboard": _get_storyboard,
    "/api/preview/resolved": _get_preview_resolved,
    "/api/sequence": _get_sequence,
}
