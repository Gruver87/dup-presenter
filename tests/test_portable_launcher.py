"""Smoke tests for scripts/portable_launcher.py (no PyInstaller required)."""

from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "portable_launcher.py"


def _load():
    name = "portable_launcher_under_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class PortableLauncherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load()

    def test_help_exits_zero(self) -> None:
        self.assertEqual(self.mod.cmd_help(), 0)

    def test_host_doctor_shape(self) -> None:
        rep = self.mod.host_doctor()
        self.assertIn("ready", rep)
        self.assertFalse(rep["ready"])
        self.assertIn("node", rep)
        self.assertIn("ffmpeg", rep)
        self.assertIn("honesty", rep)

    def test_mcp_selftest(self) -> None:
        # In-process mcp_server.main(--selftest); mcp_server restores _PROFILE after selftest.
        code = self.mod.main(["mcp", "--selftest"])
        self.assertEqual(code, 0)
        scripts = str(ROOT / "scripts")
        if scripts not in sys.path:
            sys.path.insert(0, scripts)
        import mcp_server

        self.assertEqual(mcp_server._PROFILE, "full")


if __name__ == "__main__":
    unittest.main()
