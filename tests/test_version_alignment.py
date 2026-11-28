"""One version for the product: package.json, MCP serverInfo and the newest CHANGELOG release heading must agree."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import mcp_server  # noqa: E402


class TestVersionAlignment(unittest.TestCase):
    def test_mcp_server_info_matches_package_json(self) -> None:
        pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        self.assertEqual(mcp_server.SERVER_INFO["version"], pkg["version"])

    def test_changelog_names_the_target_release(self) -> None:
        """Unreleased work must name the release it will ship as (older 1.x sections are history)."""
        pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"Target release: v{pkg['version']}", changelog)


if __name__ == "__main__":
    unittest.main()
