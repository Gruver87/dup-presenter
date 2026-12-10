"""TDQS hygiene + MCP tool-count drift gate."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import check_mcp_tdqs_hygiene as hygiene  # noqa: E402
import mcp_server as m  # noqa: E402


class TestMcpTdqsHygiene(unittest.TestCase):
    def test_exactly_41_tools(self) -> None:
        self.assertEqual(len(m.TOOLS), 45)

    def test_hygiene_passes(self) -> None:
        errs = hygiene.check_tools(list(m.TOOLS))
        self.assertEqual(errs, [], msg="\n".join(errs))

    def test_readme_claims_40(self) -> None:
        for name in ("README.md", "README.ru.md"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertTrue(re.search(r"45\s+tools|45\s+инструмент", text, flags=re.I))
            self.assertNotIn("Tools (34)", text)
            self.assertNotIn("Инструменты (34)", text)
            self.assertNotIn("Tools (35)", text)


if __name__ == "__main__":
    unittest.main()
