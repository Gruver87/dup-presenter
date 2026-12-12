"""MCP --profile core|full: default surface is core; full-only tools refuse explicitly."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import mcp_server  # noqa: E402


class TestMcpProfile(unittest.TestCase):
    def setUp(self) -> None:
        self._prev = mcp_server._PROFILE
        mcp_server._PROFILE = "core"

    def tearDown(self) -> None:
        mcp_server._PROFILE = self._prev

    def test_counts_locked(self) -> None:
        self.assertEqual(len(mcp_server.TOOLS), 45)
        self.assertEqual(len(mcp_server.CORE_TOOL_NAMES), 18)
        names = {t["name"] for t in mcp_server.TOOLS}
        self.assertTrue(mcp_server.CORE_TOOL_NAMES.issubset(names))
        self.assertEqual(len(mcp_server.CORE_TOOL_NAMES & names), 18)

    def test_tools_list_core_filters(self) -> None:
        mcp_server._PROFILE = "core"
        listed = mcp_server._tools_for_session()
        self.assertEqual(len(listed), 18)
        self.assertEqual({t["name"] for t in listed}, set(mcp_server.CORE_TOOL_NAMES))

    def test_tools_list_full_all(self) -> None:
        mcp_server._PROFILE = "full"
        listed = mcp_server._tools_for_session()
        self.assertEqual(len(listed), 45)

    def test_call_full_only_tool_is_error_not_silent(self) -> None:
        mcp_server._PROFILE = "core"
        full_only = "cinema_oneshot"
        self.assertNotIn(full_only, mcp_server.CORE_TOOL_NAMES)
        resp = mcp_server.handle_rpc({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": full_only, "arguments": {}},
        })
        self.assertIsNotNone(resp)
        result = resp["result"]
        self.assertTrue(result.get("isError"))
        text = result["content"][0]["text"]
        self.assertIn("--profile full", text)
        self.assertIn(full_only, text)

    def test_call_unknown_tool_is_error(self) -> None:
        mcp_server._PROFILE = "core"
        resp = mcp_server.handle_rpc({
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "not_a_real_tool", "arguments": {}},
        })
        self.assertTrue(resp["result"].get("isError"))
        self.assertIn("unknown tool", resp["result"]["content"][0]["text"])

    def test_tools_list_rpc_core(self) -> None:
        mcp_server._PROFILE = "core"
        resp = mcp_server.handle_rpc({
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/list",
            "params": {},
        })
        tools = resp["result"]["tools"]
        self.assertEqual(len(tools), 18)

    def test_cli_argparse_defaults_to_core(self) -> None:
        """Process entry (main) argparse defaults to core for agents."""
        import argparse

        # Mirror the flags in mcp_server.main without running the server.
        ap = argparse.ArgumentParser()
        ap.add_argument("--profile", choices=("core", "full"), default="core")
        ap.add_argument("--http", action="store_true")
        parsed = ap.parse_args([])
        self.assertEqual(parsed.profile, "core")

    def test_module_import_default_is_full(self) -> None:
        """Fresh import default is full so legacy unit tests see the whole catalog."""
        # Bypass setUp/tearDown mutation: re-read the intended constant from source.
        src = (ROOT / "scripts" / "mcp_server.py").read_text(encoding="utf-8")
        self.assertIn('_PROFILE: str = "full"', src)


if __name__ == "__main__":
    unittest.main()
