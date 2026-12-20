"""DUP Presenter engine modules, moved here from the flat ``scripts/`` directory step by step.

A moved module keeps its old import name: ``scripts/<name>.py`` becomes a two-line alias
(see ``scripts/engine_bridge.py``) that puts this package's module object into ``sys.modules``
under the old name. ``import <name>`` and ``import dup_presenter.engine.<name>`` then return the
same object, so exception classes, module state and ``mock.patch("<name>.attr")`` stay shared.

A module may move only when every project module it imports has already moved, and it must not
derive repository paths from ``__file__`` (its depth changes). Moved modules import each other as
``from dup_presenter.engine import <name>``.
"""
