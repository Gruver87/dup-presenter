"""Tests for MCP 2025-11-25 Streamable HTTP transport (scripts/mcp_http.py)."""

from __future__ import annotations

import http.client
import json
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import mcp_http  # noqa: E402
import mcp_server  # noqa: E402


def _http_req(
    port: int,
    method: str,
    path: str,
    *,
    body: bytes | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        hdrs = {k.lower(): v for k, v in resp.getheaders()}
        return resp.status, hdrs, data
    finally:
        conn.close()


class TestMcpStreamableHttp(unittest.TestCase):
    def test_refuses_non_loopback_without_bearer_token(self) -> None:
        with self.assertRaises(mcp_http.McpHttpSecurityError):
            mcp_http.create_mcp_http_server(
                handle_rpc_fn=mcp_server.handle_rpc,
                server_info=mcp_server.SERVER_INFO,
                tools_count=len(mcp_server.TOOLS),
                host="0.0.0.0",
                port=0,
                bearer_token=None,
            )

    def test_full_streamable_http_lifecycle_json_sse_origin_and_delete(self) -> None:
        srv = mcp_http.create_mcp_http_server(
            handle_rpc_fn=mcp_server.handle_rpc,
            server_info=mcp_server.SERVER_INFO,
            tools_count=len(mcp_server.TOOLS),
            host="127.0.0.1",
            port=0,
        )
        port = int(srv.server_address[1])
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            # 1. GET /health
            st, hdrs, raw = _http_req(port, "GET", "/health")
            self.assertEqual(st, 200)
            health = json.loads(raw.decode("utf-8"))
            self.assertTrue(health["ok"])
            self.assertEqual(health["transport"], "streamable-http")
            self.assertEqual(health["protocolVersion"], "2025-11-25")
            self.assertEqual(health["tools_count"], len(mcp_server.TOOLS))

            # 2. Foreign Origin refused (DNS rebinding protection; never wildcard '*')
            st, hdrs, _ = _http_req(
                port,
                "POST",
                "/mcp",
                body=b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}',
                headers={"Content-Type": "application/json", "Origin": "https://evil.example.com"},
            )
            self.assertEqual(st, 403)
            self.assertNotIn("access-control-allow-origin", hdrs)

            # 3. POST /mcp initialize -> issues Mcp-Session-Id
            init_body = json.dumps({
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}},
            }).encode("utf-8")
            st, hdrs, raw = _http_req(
                port,
                "POST",
                "/mcp",
                body=init_body,
                headers={"Content-Type": "application/json", "Origin": "http://127.0.0.1:8790"},
            )
            self.assertEqual(st, 200)
            sid = hdrs.get("mcp-session-id", "")
            self.assertTrue(len(sid) >= 32)
            self.assertEqual(hdrs.get("mcp-protocol-version"), "2025-11-25")
            self.assertEqual(hdrs.get("access-control-allow-origin"), "http://127.0.0.1:8790")
            init_resp = json.loads(raw.decode("utf-8"))
            self.assertEqual(init_resp["result"]["serverInfo"]["version"], mcp_server.SERVER_INFO["version"])

            # 4. Notification -> 202 Accepted with empty body
            notif_body = json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode("utf-8")
            st, _, raw = _http_req(
                port,
                "POST",
                "/mcp",
                body=notif_body,
                headers={"Content-Type": "application/json", "Mcp-Session-Id": sid},
            )
            self.assertEqual(st, 202)
            self.assertEqual(raw, b"")

            # 5. tools/list as JSON
            list_body = json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}).encode("utf-8")
            st, hdrs, raw = _http_req(
                port,
                "POST",
                "/mcp",
                body=list_body,
                headers={"Content-Type": "application/json", "Accept": "application/json", "Mcp-Session-Id": sid},
            )
            self.assertEqual(st, 200)
            tools = json.loads(raw.decode("utf-8"))["result"]["tools"]
            names = [x["name"] for x in tools]
            self.assertIn("run_batch_factory", names)

            # 6. tools/list as SSE (Accept: text/event-stream)
            st, hdrs, raw = _http_req(
                port,
                "POST",
                "/mcp",
                body=list_body,
                headers={"Content-Type": "application/json", "Accept": "text/event-stream", "Mcp-Session-Id": sid},
            )
            self.assertEqual(st, 200)
            self.assertIn("text/event-stream", hdrs.get("content-type", ""))
            text_sse = raw.decode("utf-8")
            self.assertIn("event: message\n", text_sse)
            self.assertIn("data: ", text_sse)

            # 7. DELETE /mcp terminates session; subsequent call with same sid -> 404
            st, _, _ = _http_req(port, "DELETE", "/mcp", headers={"Mcp-Session-Id": sid})
            self.assertEqual(st, 200)
            st, _, _ = _http_req(
                port,
                "POST",
                "/mcp",
                body=list_body,
                headers={"Content-Type": "application/json", "Mcp-Session-Id": sid},
            )
            self.assertEqual(st, 404)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_bearer_token_enforcement(self) -> None:
        srv = mcp_http.create_mcp_http_server(
            handle_rpc_fn=mcp_server.handle_rpc,
            server_info=mcp_server.SERVER_INFO,
            tools_count=len(mcp_server.TOOLS),
            host="127.0.0.1",
            port=0,
            bearer_token="top-secret-mcp-token",
        )
        port = int(srv.server_address[1])
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            body = b'{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}'
            # Missing token -> 401
            st, _, _ = _http_req(port, "POST", "/mcp", body=body, headers={"Content-Type": "application/json"})
            self.assertEqual(st, 401)
            # Wrong token -> 401
            st, _, _ = _http_req(
                port,
                "POST",
                "/mcp",
                body=body,
                headers={"Content-Type": "application/json", "Authorization": "Bearer wrong-token"},
            )
            self.assertEqual(st, 401)
            # Valid token -> 200
            st, _, raw = _http_req(
                port,
                "POST",
                "/mcp",
                body=body,
                headers={"Content-Type": "application/json", "Authorization": "Bearer top-secret-mcp-token"},
            )
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(raw.decode("utf-8"))["result"], {})
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
