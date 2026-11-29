"""Console entry points for DUP Presenter (used by ``pip`` / ``uvx`` installs).

Entry points (see ``pyproject.toml``):
  dup-presenter           MCP stdio server (default for ``uvx dup-presenter`` and MCP registry clients)
  dup-presenter-mcp       same MCP server, explicit name
  dup-presenter-console   local 127.0.0.1 studio console
  dup-presenter-build     deck build CLI (``build_deck.py``)

Where the code runs from (first match wins):
  1. ``DUP_PRESENTER_HOME`` set: must be a dup-presenter git checkout. A wrong path is refused,
     it never falls back to another location.
  2. This package lives inside a checkout (editable / in-tree install): that checkout is used.
  3. Otherwise (a plain wheel install): the runtime bundle shipped inside the wheel is copied to a
     per-user home (``%LOCALAPPDATA%/dup-presenter/home`` on Windows, ``$XDG_DATA_HOME`` or
     ``~/.local/share`` elsewhere) and run from there, so the tools can write ``out/``, ``work/``
     and deck edits. Code is refreshed when the installed version changes. Decks and config are
     copied only when missing, so user edits and deleted decks survive upgrades within a version.

The current directory is never searched for code: running ``uvx`` in an untrusted folder must not
import that folder's ``scripts/``.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

from dup_presenter import __version__

ENV_HOME = "DUP_PRESENTER_HOME"
VERSION_MARKER = ".bundle_version"
# Code: replaced whenever the installed version changes.
CODE_DIRS = ("scripts", "skills")
CODE_FILES = ("docs/DECK_SCHEMA.md",)
# User data: copied only when missing, and only on a version change (so deleted decks stay deleted).
DATA_DIRS = ("decks", "config")
# Created empty; media (narration, music, renders) is produced at runtime.
WRITABLE_DIRS = ("out", "work", "public")


def _bundle_dir() -> Path:
    return Path(__file__).resolve().parent / "_bundle"


def _user_home() -> Path:
    if os.name == "nt":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "dup-presenter" / "home"


def _is_checkout(path: Path) -> bool:
    return (path / "scripts" / "mcp_server.py").is_file()


def _sync_bundle(home: Path) -> Path:
    """Make ``home`` a runnable copy of the wheel bundle; return its ``scripts/`` directory."""
    bundle = _bundle_dir()
    if not (bundle / "scripts" / "mcp_server.py").is_file():
        raise SystemExit(
            "dup-presenter: this installation has no runtime bundle (broken wheel). Reinstall the package, "
            "or set DUP_PRESENTER_HOME to a git checkout of https://github.com/Gruver87/dup-presenter."
        )
    home.mkdir(parents=True, exist_ok=True)
    marker = home / VERSION_MARKER
    current = marker.read_text(encoding="utf-8").strip() if marker.is_file() else ""
    if current != __version__ or not _is_checkout(home):
        for rel in CODE_DIRS:
            target = home / rel
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(bundle / rel, target)
        for rel in CODE_FILES:
            (home / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(bundle / rel, home / rel)
        for rel in DATA_DIRS:
            for src in sorted((bundle / rel).rglob("*")):
                if not src.is_file():
                    continue
                dst = home / rel / src.relative_to(bundle / rel)
                if not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
        marker.write_text(__version__ + "\n", encoding="utf-8")
    for rel in WRITABLE_DIRS:
        (home / rel).mkdir(parents=True, exist_ok=True)
    return home / "scripts"


def _scripts_dir() -> Path:
    env_home = os.environ.get(ENV_HOME, "").strip()
    if env_home:
        home = Path(env_home).expanduser().resolve()
        if _is_checkout(home):
            return home / "scripts"
        raise SystemExit(
            f"dup-presenter: {ENV_HOME}={env_home!r} is not a dup-presenter checkout "
            f"(missing {home / 'scripts' / 'mcp_server.py'})."
        )
    in_tree = Path(__file__).resolve().parent.parent
    if (in_tree / "pyproject.toml").is_file() and _is_checkout(in_tree):
        return in_tree / "scripts"
    return _sync_bundle(_user_home())


def _ensure_scripts_on_path() -> None:
    sdir = str(_scripts_dir())
    if sdir not in sys.path:
        sys.path.insert(0, sdir)


def run_mcp() -> int:
    """Entry point for ``dup-presenter`` and ``dup-presenter-mcp`` (MCP stdio server)."""
    _ensure_scripts_on_path()
    import mcp_server

    return int(mcp_server.main() or 0)


def run_console() -> int:
    """Entry point for ``dup-presenter-console`` (local 127.0.0.1 studio)."""
    _ensure_scripts_on_path()
    import console_server

    return int(console_server.main() or 0)


def run_build() -> int:
    """Entry point for ``dup-presenter-build`` (deck build CLI)."""
    _ensure_scripts_on_path()
    import build_deck

    return int(build_deck.main() or 0)
