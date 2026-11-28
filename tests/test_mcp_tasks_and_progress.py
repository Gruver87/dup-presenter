"""Tests for MCP 2025-11-25 Tasks (tasks/get, tasks/list, tasks/result, tasks/cancel) and notifications/progress."""

from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import mcp_server  # noqa: E402


class TestMcpTasksAndProgress(unittest.TestCase):
    def setUp(self) -> None:
        self.emitted: list[dict] = []
        self._orig_sink = mcp_server._NOTIFY_SINK
        self._orig_proto = mcp_server._SESSION["protocol"]
        mcp_server._NOTIFY_SINK = self.emitted.append
        mcp_server.TASKS.clear()
        mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}})

    def tearDown(self) -> None:
        mcp_server._NOTIFY_SINK = self._orig_sink
        mcp_server._SESSION["protocol"] = self._orig_proto
        mcp_server.TASKS.clear()

    def test_initialize_declares_tasks_only_in_2025_11_25(self) -> None:
        r_new = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}})
        self.assertIn("tasks", r_new["result"]["capabilities"])
        r_old = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
        self.assertNotIn("tasks", r_old["result"]["capabilities"])

    def test_sync_tool_call_emits_progress_when_token_provided(self) -> None:
        resp = mcp_server.handle_rpc({
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {
                "name": "list_decks",
                "arguments": {},
                "_meta": {"progressToken": "tok-42"},
            },
        })
        self.assertFalse(resp["result"]["isError"])
        progress = [m for m in self.emitted if m.get("method") == "notifications/progress"]
        self.assertEqual(len(progress), 2)
        self.assertEqual(progress[0]["params"]["progressToken"], "tok-42")
        self.assertEqual(progress[0]["params"]["progress"], 0)
        self.assertEqual(progress[1]["params"]["progress"], 100)

    def test_sync_tool_call_no_progress_without_token_or_bool_token(self) -> None:
        mcp_server.handle_rpc({
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {"name": "list_decks", "arguments": {}, "_meta": {"progressToken": True}},
        })
        self.assertEqual(self.emitted, [])

    def test_task_lifecycle_create_get_list_result(self) -> None:
        created = mcp_server.handle_rpc({
            "jsonrpc": "2.0",
            "id": 20,
            "method": "tools/call",
            "params": {
                "name": "list_decks",
                "arguments": {},
                "task": {"ttl": 60000},
                "_meta": {"progressToken": 7},
            },
        })
        task = created["result"]["task"]
        tid = task["taskId"]
        self.assertEqual(task["ttl"], 60000)
        self.assertIn(task["status"], ("working", "completed"))

        res = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 21, "method": "tasks/result", "params": {"taskId": tid}})
        self.assertFalse(res["result"]["isError"])
        self.assertIn("structuredContent", res["result"])

        got = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 22, "method": "tasks/get", "params": {"taskId": tid}})
        self.assertEqual(got["result"]["status"], "completed")

        listed = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 23, "method": "tasks/list", "params": {}})
        self.assertTrue(any(t["taskId"] == tid for t in listed["result"]["tasks"]))

        methods = [m.get("method") for m in self.emitted]
        self.assertIn("notifications/progress", methods)
        self.assertIn("notifications/tasks/status", methods)

    def test_task_cancel_running_and_refuse_double_cancel(self) -> None:
        gate = threading.Event()

        def _slow(_name: str, _args: dict) -> dict:
            gate.wait(timeout=5.0)
            return {"ok": True}

        with mock.patch.object(mcp_server, "handle_tool_call", side_effect=_slow):
            created = mcp_server.handle_rpc({
                "jsonrpc": "2.0",
                "id": 30,
                "method": "tools/call",
                "params": {"name": "list_decks", "arguments": {}, "task": {}},
            })
            tid = created["result"]["task"]["taskId"]
            cancelled = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 31, "method": "tasks/cancel", "params": {"taskId": tid}})
            self.assertEqual(cancelled["result"]["status"], "cancelled")
            gate.set()

        # Re-cancelling a terminal task is refused (-32602).
        again = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 32, "method": "tasks/cancel", "params": {"taskId": tid}})
        self.assertEqual(again["error"]["code"], -32602)
        # Reading result of a cancelled task is refused (-32602).
        res = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 33, "method": "tasks/result", "params": {"taskId": tid}})
        self.assertEqual(res["error"]["code"], -32602)

    def test_unknown_task_and_old_protocol_refused(self) -> None:
        r1 = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 40, "method": "tasks/get", "params": {"taskId": "nope"}})
        self.assertEqual(r1["error"]["code"], -32602)

        mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 41, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}})
        r2 = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 42, "method": "tasks/list", "params": {}})
        self.assertEqual(r2["error"]["code"], -32602)


if __name__ == "__main__":
    unittest.main()
