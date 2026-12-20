"""Keep old ``scripts/`` import names working for modules moved into ``dup_presenter.engine``.

The engine is taken from the same tree as this ``scripts/`` directory: in a git checkout that is
``<repo>/dup_presenter``; in the installed bundle (no ``dup_presenter`` next to ``scripts/``) it is
the installed package. A ``dup_presenter`` already imported from another location is refused, so a
checkout never runs engine code from a different installed version.
"""

from __future__ import annotations

import importlib
import runpy
import sys
from pathlib import Path
from types import ModuleType

_TREE_ROOT = Path(__file__).resolve().parent.parent
_TREE_PACKAGE = _TREE_ROOT / "dup_presenter"


def _ensure_engine_source() -> None:
    if not (_TREE_PACKAGE / "engine" / "__init__.py").is_file():
        return
    loaded = sys.modules.get("dup_presenter")
    if loaded is not None:
        origin = Path(getattr(loaded, "__file__", "") or "").resolve().parent
        if origin != _TREE_PACKAGE.resolve():
            raise ImportError(
                f"dup_presenter is already imported from {origin}, but these scripts belong to {_TREE_ROOT}; "
                "refusing to mix engine code from two trees"
            )
        return
    root = str(_TREE_ROOT)
    if root not in sys.path:
        sys.path.insert(0, root)


def alias(old_name: str, module: str) -> ModuleType:
    """Bind ``old_name`` to ``dup_presenter.engine.<module>``; run its ``__main__`` block when executed as a script."""
    _ensure_engine_source()
    target = f"dup_presenter.engine.{module}"
    if old_name == "__main__":
        runpy.run_module(target, run_name="__main__", alter_sys=True)
        raise SystemExit(0)
    impl = importlib.import_module(target)
    sys.modules[old_name] = impl
    return impl
