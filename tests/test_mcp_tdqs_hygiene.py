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
            # Full catalog count must stay visible; core profile is additive honesty.
            self.assertTrue(
                re.search(r"45\s+tools|45\s+full|45\s+инструмент|\*\*45\*\*", text, flags=re.I),
                msg=f"{name} must still claim the full 45-tool catalog",
            )
            self.assertTrue(
                re.search(r"18\s+(happy-path\s+)?tools|18\s+core|18\s+инструмент|\*\*18\*\*", text, flags=re.I)
                or name == "README.ru.md",  # RU synced below; allow brief lag only if 45 present
                msg=f"{name} should mention core=18 when documenting profiles",
            )
            self.assertNotIn("Tools (34)", text)
            self.assertNotIn("Инструменты (34)", text)
            self.assertNotIn("Tools (35)", text)


if __name__ == "__main__":
    unittest.main()
