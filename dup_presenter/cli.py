"""Console entry points for DUP Presenter (used by pip / uvx installs).

Locates the repository ``scripts/`` directory (or ``DUP_PRESENTER_HOME`` when invoked from outside
a checkout) and dispatches to ``mcp_server.main``, ``console_server.main``, or ``build_deck.main``.
Fail-closed when ``scripts/`` cannot be found.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _scripts_dir() -> Path:
    candidates: list[Path] = []
    env_home = os.environ.get("DUP_PRESENTER_HOME", "").strip()
    if env_home:
        candidates.append(Path(env_home) / "scripts")
    candidates.append(Path(__file__).resolve().parent.parent / "scripts")
    candidates.append(Path.cwd() / "scripts")
    for cand in candidates:
        if (cand / "mcp_server.py").is_file():
            return cand
    raise SystemExit(
        "dup-presenter: scripts/ directory not found. Run from a dup-presenter checkout or set DUP_PRESENTER_HOME."
    )


def _ensure_scripts_on_path() -> None:
    sdir = str(_scripts_dir())
    if sdir not in sys.path:
        sys.path.insert(0, sdir)


def run_mcp() -> int:
    """Entry point for ``dup-presenter-mcp`` (MCP stdio server)."""
    _ensure_scripts_on_path()
    import mcp_server

    return int(mcp_server.main() or 0)


def run_console() -> int:
    """Entry point for ``dup-presenter-console`` (local 127.0.0.1 studio)."""
    _ensure_scripts_on_path()
    import console_server

    return int(console_server.main() or 0)


def run_build() -> int:
    """Entry point for ``dup-presenter`` (deck build CLI)."""
    _ensure_scripts_on_path()
    import build_deck

    return int(build_deck.main() or 0)
