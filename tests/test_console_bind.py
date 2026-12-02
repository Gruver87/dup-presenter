"""Console bind address: loopback default; 0.0.0.0 only with allow_lan."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import console_server as cs  # noqa: E402


class TestConsoleBind(unittest.TestCase):
    def test_default_loopback(self) -> None:
        self.assertEqual(cs.resolve_console_bind("127.0.0.1", allow_lan=False), "127.0.0.1")
        self.assertEqual(cs.resolve_console_bind("localhost", allow_lan=False), "127.0.0.1")

    def test_all_interfaces_requires_allow_lan(self) -> None:
        with self.assertRaises(ValueError):
            cs.resolve_console_bind("0.0.0.0", allow_lan=False)
        self.assertEqual(cs.resolve_console_bind("0.0.0.0", allow_lan=True), "0.0.0.0")

    def test_rejects_foreign_bind(self) -> None:
        with self.assertRaises(ValueError):
            cs.resolve_console_bind("192.168.1.10", allow_lan=True)


if __name__ == "__main__":
    unittest.main()
