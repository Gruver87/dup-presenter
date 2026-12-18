"""Static asset routing for the local DUP Presenter console (split out of console_server.py).

Pure path resolution: no HTTP, no sockets. `resolve_static_asset` returns what to serve (or an error
status), and `console_server.ConsoleHandler` writes the bytes. Everything is a whitelist:

  /                              -> scripts/console_ui.html
  /static/console_app.js         -> scripts/console_static/console_app.js (console UI logic)
  /player/player.js              -> scripts/console_static/player.js (Remotion Player bundle, generated)
  /player/player.css             -> scripts/console_static/player.css (fonts/styles of the bundle, generated)
  /vendor/three/<path>.js        -> node_modules/three/<path>.js (local Three.js, no CDN)

Traversal (`..`), absolute paths and non-.js vendor files are refused. A missing generated bundle
returns 404 with the exact build command, so the UI can say what to run instead of showing a blank panel.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
ROOT = SCRIPTS.parent

UI_HTML = SCRIPTS / "console_ui.html"
CONSOLE_STATIC_DIR = SCRIPTS / "console_static"
CONSOLE_APP_JS = CONSOLE_STATIC_DIR / "console_app.js"
TIMELINE_APP_JS = CONSOLE_STATIC_DIR / "timeline_app.js"
TIMELINE_CSS = CONSOLE_STATIC_DIR / "timeline.css"
PLAYER_BUNDLE = CONSOLE_STATIC_DIR / "player.js"
PLAYER_CSS = CONSOLE_STATIC_DIR / "player.css"
THREE_ROOT = ROOT / "node_modules" / "three"

_JS = "application/javascript; charset=utf-8"
_CSS = "text/css; charset=utf-8"
EXTRA_STATIC: dict[str, tuple[str, str]] = {
    "/static/power_ui.js": ("power_ui.js", _JS),
    "/static/power_ui.css": ("power_ui.css", _CSS),
    "/static/timeline_i18n.js": ("timeline_i18n.js", _JS),
}

PLAYER_BUILD_HINT = "run: npm run build:player (creates scripts/console_static/player.js)"
THREE_HINT = "run: npm ci (creates node_modules/three)"


@dataclass(frozen=True)
class StaticAsset:
    """Either a file to serve (`path` set, `status` 200) or an error to return as JSON."""

    status: int
    content_type: str = ""
    path: Path | None = None
    error: str = ""
    cache_control: str = "no-store"


def _file_or_missing(path: Path, content_type: str, missing_error: str, cache: str) -> StaticAsset:
    if not path.is_file():
        return StaticAsset(status=404, error=missing_error)
    return StaticAsset(status=200, content_type=content_type, path=path, cache_control=cache)


def _resolve_vendor(path: str) -> StaticAsset:
    rel = path[len("/vendor/three/"):].lstrip("/")
    if not rel or not rel.endswith(".js") or ".." in rel.split("/"):
        return StaticAsset(status=400, error="invalid vendor path")
    target = (THREE_ROOT.resolve() / rel).resolve()
    try:
        target.relative_to(THREE_ROOT.resolve())
    except ValueError:
        return StaticAsset(status=403, error="forbidden vendor path")
    return _file_or_missing(
        target,
        "application/javascript; charset=utf-8",
        f"three asset not found: {rel} ({THREE_HINT})",
        "public, max-age=86400",
    )


def resolve_static_asset(path: str) -> StaticAsset | None:
    """Return the asset for a whitelisted static path, or None when `path` is not a static route."""
    if path in {"/", "/index.html"}:
        return _file_or_missing(UI_HTML, "text/html; charset=utf-8", "console_ui.html missing", "no-store")
    if path == "/static/console_app.js":
        return _file_or_missing(
            CONSOLE_APP_JS,
            "application/javascript; charset=utf-8",
            "console_app.js missing from scripts/console_static",
            "no-store",
        )
    if path == "/static/timeline_app.js":
        return _file_or_missing(
            TIMELINE_APP_JS,
            "application/javascript; charset=utf-8",
            "timeline_app.js missing from scripts/console_static",
            "no-store",
        )
    if path in EXTRA_STATIC:
        name, ctype = EXTRA_STATIC[path]
        return _file_or_missing(
            CONSOLE_STATIC_DIR / name, ctype, f"{name} missing from scripts/console_static", "no-store",
        )
    if path == "/static/timeline.css":
        return _file_or_missing(
            TIMELINE_CSS,
            "text/css; charset=utf-8",
            "timeline.css missing from scripts/console_static",
            "no-store",
        )
    if path == "/player/player.js":
        return _file_or_missing(
            PLAYER_BUNDLE,
            "application/javascript; charset=utf-8",
            f"player bundle missing ({PLAYER_BUILD_HINT})",
            "no-store",
        )
    if path == "/player/player.css":
        return _file_or_missing(
            PLAYER_CSS,
            "text/css; charset=utf-8",
            f"player stylesheet missing ({PLAYER_BUILD_HINT})",
            "no-store",
        )
    if path.startswith("/vendor/three/"):
        return _resolve_vendor(path)
    return None
