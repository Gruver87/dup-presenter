"""Shared state for the console POST route modules.

Every route handler receives the shared ConsoleCtx explicitly (paths + the user-env
loader) instead of reading mutable globals from console_post_routes, so tests can point
decks/out/work at temporary directories by patching fields on CTX.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from console_system import _load_user_env_into_os  # noqa: E402


@dataclass
class ConsoleCtx:
    """Filesystem roots and environment hooks shared by all console POST handlers."""

    root: Path
    scripts: Path
    decks_dir: Path
    out_dir: Path
    work_dir: Path
    load_user_env_into_os: Callable[[], None] = _load_user_env_into_os


_ROOT = _SCRIPTS_DIR.parent
CTX = ConsoleCtx(
    root=_ROOT,
    scripts=_SCRIPTS_DIR,
    decks_dir=_ROOT / "decks",
    out_dir=_ROOT / "out",
    work_dir=_ROOT / "work",
)


def _paid_required(h: Any, srv: Any, action: str, *, qty: float = 1) -> None:
    mode = srv.power_mode.get_mode()
    if mode == "paid_confirm":
        msg = "Это платная операция — подтверди цену в окне оплаты."
    else:
        msg = (f"Это платная операция, а сейчас режим «{srv.power_mode.MODE_LABELS[mode]}» — платное заблокировано. "
               "Переключи режим на «Платно с подтверждением», если бесплатное не справилось.")
    h._json(402, {"ok": False, "paid_required": True, "action": action, "qty": qty, "mode": mode, "error": msg})


def _sync_internet_logged(srv: Any) -> None:
    """Refresh the «Интернет» egress grants before a networked job; failures are logged, not hidden.

    Not fail-closed here on purpose: the egress guard still refuses any host without a live grant.
    """
    try:
        errors = srv._sync_internet_approvals(srv.INTERNET_ENABLED)
    except Exception as exc:  # noqa: BLE001 - any grant-store failure must reach the log
        errors = [f"{type(exc).__name__}: {exc}"]
    for line in errors or []:
        print(f"[internet] approval sync: {line}", file=sys.stderr)
