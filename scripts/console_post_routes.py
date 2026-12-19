"""POST API route dispatcher for the local DUP Presenter console.

Route handlers live in console_routes_<group>.py modules and receive the shared
ConsoleCtx (see console_context.py); this module only assembles the route tables
and picks the handler. Raw-body uploads are matched before the JSON body is read.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from console_context import CTX, _paid_required, _sync_internet_logged  # noqa: E402
from console_routes_uploads import ROUTES_RAW as _UPLOADS_RAW, _post_assets_upload_binary, _post_import_office_binary  # noqa: E402
from console_routes_art import ROUTES_RAW as _ART_RAW, ROUTES_JSON as _ART_JSON  # noqa: E402
from console_routes_cinema import ROUTES_JSON as _CINEMA_JSON  # noqa: E402
from console_routes_deck import ROUTES_JSON as _DECK_JSON  # noqa: E402
from console_routes_studio3d import ROUTES_RAW as _STUDIO3D_RAW, ROUTES_JSON as _STUDIO3D_JSON  # noqa: E402
from console_routes_ops import ROUTES_JSON as _OPS_JSON  # noqa: E402
from console_timeline_routes import handle_timeline_post as _handle_timeline_post  # noqa: E402

# Back-compat path constants (the live values are the CTX fields passed to handlers).
DECKS_DIR = CTX.decks_dir
OUT_DIR = CTX.out_dir
WORK_DIR = CTX.work_dir

__all__ = ["CTX", "_paid_required", "_sync_internet_logged", "dispatch_post"]

_RAW_POST_ROUTES: dict[str, Callable[[Any, Any, Any], None]] = {**_UPLOADS_RAW, **_ART_RAW, **_STUDIO3D_RAW}
_JSON_POST_ROUTES: dict[str, Callable[[Any, Any, str, dict], None]] = {**_ART_JSON, **_CINEMA_JSON, **_DECK_JSON, **_STUDIO3D_JSON, **_OPS_JSON}


def _post_timeline(h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/tl/ (prefix)."""
    _handle_timeline_post(h, path, body)
    return


def dispatch_post(h: Any, srv: Any) -> None:
    """Handle all POST API routes for ConsoleHandler."""
    parsed = urlparse(h.path)
    path = parsed.path

    if path == "/api/import-office" and "application/json" not in (h.headers.get("Content-Type") or "").lower():
        _post_import_office_binary(CTX, h, srv, parsed)
        return
    if path == "/api/assets/upload" and "application/json" not in (h.headers.get("Content-Type") or "").lower():
        _post_assets_upload_binary(CTX, h, srv, parsed)
        return
    raw_handler = _RAW_POST_ROUTES.get(path)
    if raw_handler is not None:
        raw_handler(CTX, h, srv, parsed)
        return

    try:
        body = h._read_json()
    except json.JSONDecodeError as exc:
        h._json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
        return

    handler = _JSON_POST_ROUTES.get(path)
    if handler is not None:
        handler(CTX, h, srv, path, body)
        return
    if path.startswith("/api/tl/"):
        _post_timeline(h, srv, path, body)
        return
    h._json(404, {"ok": False, "error": "Not found"})
