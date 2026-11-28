"""Console entry points for DUP Presenter (used by pip / uvx installs).

The wheel is a launcher only: it does not bundle ``scripts/``, ``decks/``, ``public/`` or the
Remotion toolchain. It locates a dup-presenter checkout and dispatches to ``mcp_server.main``,
``console_server.main``, or ``build_deck.main``.

Lookup order: ``DUP_PRESENTER_HOME`` (if set, it must point to a checkout; it never falls through),
then the checkout containing this package (editable / in-tree installs), then ``./scripts``.
Fail-closed when no checkout is found.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _scripts_dir() -> Path:
    env_home = os.environ.get("DUP_PRESENTER_HOME", "").strip()
    if env_home:
        cand = Path(env_home).expanduser().resolve() / "scripts"
        if (cand / "mcp_server.py").is_file():
            return cand
        raise SystemExit(
            f"dup-presenter: DUP_PRESENTER_HOME={env_home!r} is not a dup-presenter checkout "
            f"(missing {cand / 'mcp_server.py'})."
        )
    for cand in (Path(__file__).resolve().parent.parent / "scripts", Path.cwd() / "scripts"):
        if (cand / "mcp_server.py").is_file():
            return cand
    raise SystemExit(
        "dup-presenter: scripts/ directory not found. The package is a launcher and does not bundle "
        "scripts/; clone https://github.com/Gruver87/dup-presenter and set DUP_PRESENTER_HOME to the checkout."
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
