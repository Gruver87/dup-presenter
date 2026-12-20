"""Modules moved to dup_presenter.engine stay importable under their old scripts/ names as the same object."""

from __future__ import annotations

import importlib
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import ModuleType
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import engine_bridge  # noqa: E402

ENGINE = ROOT / "dup_presenter" / "engine"
_ALIAS_RE = re.compile(r'^alias\(__name__, "([a-z0-9_]+)"\)$', re.M)


def _shims() -> dict[str, str]:
    out = {}
    for p in sorted((ROOT / "scripts").glob("*.py")):
        m = _ALIAS_RE.search(p.read_text(encoding="utf-8"))
        if m:
            out[p.stem] = m.group(1)
    return out


class EngineBridgeTests(unittest.TestCase):
    def test_every_engine_module_has_a_matching_alias(self) -> None:
        engine_mods = {p.stem for p in ENGINE.glob("*.py") if p.stem != "__init__"}
        shims = _shims()
        self.assertEqual(set(shims), engine_mods)
        for old, new in shims.items():
            self.assertEqual(old, new)

    def test_old_and_new_names_are_the_same_module(self) -> None:
        for name in _shims():
            with self.subTest(name=name):
                old = importlib.import_module(name)
                new = importlib.import_module(f"dup_presenter.engine.{name}")
                self.assertIs(old, new)
                self.assertEqual(Path(old.__file__).resolve(), (ENGINE / f"{name}.py").resolve())

    def test_engine_modules_do_not_depend_on_scripts_layout(self) -> None:
        for p in ENGINE.glob("*.py"):
            text = p.read_text(encoding="utf-8")
            code = re.sub(r'"""[\s\S]*?"""', "", text)
            with self.subTest(module=p.name):
                self.assertNotIn("sys.path.insert", code)
                self.assertNotIn("__file__", code)

    def test_refuses_dup_presenter_from_another_tree(self) -> None:
        other = ModuleType("dup_presenter")
        other.__file__ = str(Path(tempfile.gettempdir()) / "elsewhere" / "dup_presenter" / "__init__.py")
        with mock.patch.dict(sys.modules, {"dup_presenter": other}):
            with self.assertRaisesRegex(ImportError, "refusing to mix engine code"):
                engine_bridge._ensure_engine_source()

    def test_shim_runs_as_a_script(self) -> None:
        env = {k: v for k, v in os.environ.items() if not k.startswith("DUP_")}
        env["DUP_IDEA_TIMEOUT_SEC"] = "not-a-number"
        proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "env_registry.py")], cwd=tempfile.gettempdir(),
                              env=env, capture_output=True, text=True, timeout=60, check=False)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("[error] DUP_IDEA_TIMEOUT_SEC", proc.stdout)


if __name__ == "__main__":
    unittest.main()
