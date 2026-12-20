"""GET API route dispatcher for the local DUP Presenter console.

Route handlers live in console_get_<group>.py modules and receive the shared
ConsoleCtx (see console_context.py); this module only assembles the route tables
and picks the handler. Exact paths are looked up first, then the file-serving
patterns in console_get_files.PATTERN_ROUTES.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Callable

SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from console_context import CTX  # noqa: E402
from console_get_art import ROUTES as _ART  # noqa: E402
from console_get_deck import ROUTES as _DECK  # noqa: E402
from console_get_files import PATTERN_ROUTES  # noqa: E402
from console_get_media import ROUTES as _MEDIA  # noqa: E402
from console_get_qa import ROUTES as _QA  # noqa: E402
from console_get_system import ROUTES as _SYSTEM  # noqa: E402
from console_get_timeline import ROUTES as _TIMELINE  # noqa: E402

__all__ = ["dispatch_get"]


def _merge(*tables: dict[str, Callable]) -> dict[str, Callable]:
    merged: dict[str, Callable] = {}
    for table in tables:
        dup = merged.keys() & table.keys()
        if dup:
            raise RuntimeError(f"duplicate GET routes: {sorted(dup)}")
        merged.update(table)
    return merged


_EXACT_GET_ROUTES: dict[str, Callable[[Any, Any, Any, dict, Any], None]] = _merge(
    _SYSTEM, _DECK, _QA, _MEDIA, _ART, _TIMELINE
)


def dispatch_get(h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """Handle all non-static GET API routes for ConsoleHandler."""
    path = parsed.path
    handler = _EXACT_GET_ROUTES.get(path)
    if handler is not None:
        handler(CTX, h, parsed, qs, srv)
        return
    for matches, pattern_handler in PATTERN_ROUTES:
        if matches(path):
            pattern_handler(CTX, h, parsed, qs, srv)
            return
    h._json(404, {"ok": False, "error": "Not found"})
