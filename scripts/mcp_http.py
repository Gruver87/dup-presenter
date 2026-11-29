"""MCP 2025-11-25 Streamable HTTP transport for DUP Presenter (zero external deps, fail-closed).

Implements the Streamable HTTP transport specification on top of Python's stdlib
``ThreadingHTTPServer``:
  - ``POST /mcp``: JSON-RPC 2.0 request/notification handling; issues ``Mcp-Session-Id`` on
    ``initialize``, returns ``202 Accepted`` for notifications, and responds with either
    ``application/json`` or ``text/event-stream`` (SSE) based on the client's ``Accept`` header.
  - ``DELETE /mcp``: terminates an active session by ``Mcp-Session-Id`` (subsequent calls with
    the terminated ID fail closed with ``404 Not Found``).
  - ``GET /mcp``: optional SSE check when ``Accept: text/event-stream`` is provided (otherwise
    ``405 Method Not Allowed``).
  - ``GET /health``: honest readiness & protocol version probe.

Security invariants (fail-closed):
  - Default bind is strictly loopback (``127.0.0.1``). Binding to a non-loopback interface
    is refused unless an explicit Bearer token (``--bearer-token`` or ``DUP_MCP_HTTP_TOKEN``)
    is configured.
  - DNS Rebinding protection: if an ``Origin`` header is present, only loopback origins
    (``localhost``, ``127.0.0.1``, ``::1``) or explicitly allow-listed origins are accepted;
    foreign origins receive ``403 Forbidden``. ``Access-Control-Allow-Origin: *`` is never sent.
  - Request body size is hard-capped at 4 MiB (``413 Payload Too Large``).
"""

from __future__ import annotations

import hmac
import json
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable
from urllib.parse import urlparse

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
MAX_HTTP_BODY_BYTES = 4 * 1024 * 1024  # 4 MiB
MAX_SESSIONS = 256
PROTOCOL_VERSION = "2025-11-25"


class McpHttpSecurityError(ValueError):
    """Raised fail-closed when HTTP server configuration violates security invariants."""


def is_loopback_host(host: str) -> bool:
    h = str(host or "").strip().lower().strip("[]")
    return h in LOOPBACK_HOSTS


def is_allowed_origin(origin: str, extra_origins: tuple[str, ...] = ()) -> bool:
    """Validate HTTP Origin header against loopback + explicit allow-list (never wildcard)."""
    if not origin:
        return True
    raw = origin.strip()
    if raw in extra_origins:
        return True
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        return False
    host = (parsed.hostname or "").lower()
    return host in LOOPBACK_HOSTS


class McpSessionStore:
    """Thread-safe bounded store of active MCP Streamable HTTP sessions."""

    def __init__(self, max_sessions: int = MAX_SESSIONS) -> None:
        self._lock = threading.Lock()
        self._sessions: dict[str, dict[str, Any]] = {}
        self._max_sessions = max(1, int(max_sessions))

    def create(self, protocol_version: str = PROTOCOL_VERSION) -> str:
        sid = secrets.token_hex(24)
        now = time.time()
        with self._lock:
            if len(self._sessions) >= self._max_sessions:
                oldest = min(self._sessions.items(), key=lambda kv: kv[1]["last_seen"])[0]
                self._sessions.pop(oldest, None)
            self._sessions[sid] = {
                "created_at": now,
                "last_seen": now,
                "protocol_version": protocol_version,
            }
        return sid

    def touch(self, sid: str) -> dict[str, Any] | None:
        with self._lock:
            info = self._sessions.get(sid)
            if info is not None:
                info["last_seen"] = time.time()
                return dict(info)
        return None

    def delete(self, sid: str) -> bool:
        with self._lock:
            return self._sessions.pop(sid, None) is not None

    def count(self) -> int:
        with self._lock:
            return len(self._sessions)


def create_mcp_http_server(
    *,
    handle_rpc_fn: Callable[[dict[str, Any]], dict[str, Any] | None],
    server_info: dict[str, Any],
    tools_count: int,
    host: str = "127.0.0.1",
    port: int = 8795,
    bearer_token: str | None = None,
    allowed_origins: tuple[str, ...] = (),
) -> ThreadingHTTPServer:
    """Build a configured ``ThreadingHTTPServer`` for MCP 2025-11-25 Streamable HTTP.

    Refuses non-loopback ``host`` unless ``bearer_token`` (or ``DUP_MCP_HTTP_TOKEN``) is set.
    """
    resolved_token = (
        bearer_token.strip()
        if isinstance(bearer_token, str) and bearer_token.strip()
        else os.environ.get("DUP_MCP_HTTP_TOKEN", "").strip()
    )
    if not is_loopback_host(host) and not resolved_token:
        raise McpHttpSecurityError(
            f"Refusing to bind MCP Streamable HTTP to non-loopback host {host!r} without a bearer token "
            "(pass --bearer-token or set DUP_MCP_HTTP_TOKEN)."
        )

    sessions = McpSessionStore()
    extra_origins = tuple(o.strip() for o in allowed_origins if str(o).strip())
    rpc_lock = threading.Lock()

    class McpStreamableHandler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return  # keep stdout/stderr clean for automated tooling

        def _send_json(
            self,
            status: int,
            payload: dict[str, Any] | None,
            *,
            extra_headers: dict[str, str] | None = None,
            origin: str = "",
        ) -> None:
            body = b"" if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            if payload is not None:
                self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("MCP-Protocol-Version", PROTOCOL_VERSION)
            if origin and is_allowed_origin(origin, extra_origins):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _send_sse(
            self,
            events: list[dict[str, Any]],
            *,
            extra_headers: dict[str, str] | None = None,
            origin: str = "",
        ) -> None:
            chunks = [
                f"event: message\ndata: {json.dumps(ev, ensure_ascii=False)}\n\n".encode("utf-8")
                for ev in events
            ]
            body = b"".join(chunks)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("MCP-Protocol-Version", PROTOCOL_VERSION)
            if origin and is_allowed_origin(origin, extra_origins):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if body:
                self.wfile.write(body)

        def _check_origin(self) -> tuple[bool, str]:
            origin = (self.headers.get("Origin") or "").strip()
            if origin and not is_allowed_origin(origin, extra_origins):
                self._send_json(403, {"error": f"Origin not allowed: {origin}"})
                return False, origin
            return True, origin

        def _check_auth(self, origin: str) -> bool:
            if not resolved_token:
                return True
            auth = (self.headers.get("Authorization") or "").strip()
            if not auth.startswith("Bearer "):
                self._send_json(
                    401,
                    {"error": "Missing Bearer token"},
                    extra_headers={"WWW-Authenticate": 'Bearer realm="dup-presenter-mcp"'},
                    origin=origin,
                )
                return False
            supplied = auth[len("Bearer ") :].strip()
            if not hmac.compare_digest(supplied, resolved_token):
                self._send_json(
                    401,
                    {"error": "Invalid Bearer token"},
                    extra_headers={"WWW-Authenticate": 'Bearer realm="dup-presenter-mcp"'},
                    origin=origin,
                )
                return False
            return True

        def do_OPTIONS(self) -> None:  # noqa: N802
            ok, origin = self._check_origin()
            if not ok:
                return
            self._send_json(
                204,
                None,
                extra_headers={
                    "Access-Control-Allow-Methods": "GET, POST, DELETE, OPTIONS",
                    "Access-Control-Allow-Headers": "Content-Type, Accept, Authorization, Mcp-Session-Id, MCP-Protocol-Version",
                    "Access-Control-Expose-Headers": "Mcp-Session-Id, MCP-Protocol-Version",
                },
                origin=origin,
            )

        def do_GET(self) -> None:  # noqa: N802
            ok, origin = self._check_origin()
            if not ok:
                return
            path = urlparse(self.path).path
            if path == "/health":
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "transport": "streamable-http",
                        "protocolVersion": PROTOCOL_VERSION,
                        "server": server_info,
                        "active_sessions": sessions.count(),
                        "tools_count": tools_count,
                        "auth_required": bool(resolved_token),
                    },
                    origin=origin,
                )
                return
            if path == "/mcp":
                if not self._check_auth(origin):
                    return
                accept = (self.headers.get("Accept") or "").lower()
                if "text/event-stream" not in accept:
                    self._send_json(
                        405,
                        {"error": "GET /mcp requires Accept: text/event-stream"},
                        extra_headers={"Allow": "POST, DELETE, OPTIONS"},
                        origin=origin,
                    )
                    return
                sid = (self.headers.get("Mcp-Session-Id") or "").strip()
                if sid and sessions.touch(sid) is None:
                    self._send_json(404, {"error": "Unknown or terminated Mcp-Session-Id"}, origin=origin)
                    return
                # Minimal immediate SSE probe frame (avoids holding worker threads forever in stdlib server)
                body = b": dup-presenter-mcp streamable-http ready\n\n"
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("MCP-Protocol-Version", PROTOCOL_VERSION)
                if sid:
                    self.send_header("Mcp-Session-Id", sid)
                self.end_headers()
                self.wfile.write(body)
                return
            self._send_json(404, {"error": f"Not found: {path}"}, origin=origin)

        def do_DELETE(self) -> None:  # noqa: N802
            ok, origin = self._check_origin()
            if not ok:
                return
            if not self._check_auth(origin):
                return
            path = urlparse(self.path).path
            if path != "/mcp":
                self._send_json(404, {"error": f"Not found: {path}"}, origin=origin)
                return
            sid = (self.headers.get("Mcp-Session-Id") or "").strip()
            if not sid:
                self._send_json(400, {"error": "Missing Mcp-Session-Id header"}, origin=origin)
                return
            if not sessions.delete(sid):
                self._send_json(404, {"error": "Unknown or already terminated Mcp-Session-Id"}, origin=origin)
                return
            self._send_json(200, {"ok": True, "terminated": True, "sessionId": sid}, origin=origin)

        def do_POST(self) -> None:  # noqa: N802
            ok, origin = self._check_origin()
            if not ok:
                return
            if not self._check_auth(origin):
                return
            path = urlparse(self.path).path
            if path != "/mcp":
                self._send_json(404, {"error": f"Not found: {path}"}, origin=origin)
                return

            ctype = (self.headers.get("Content-Type") or "").lower()
            if "application/json" not in ctype:
                self._send_json(415, {"error": "Content-Type must be application/json"}, origin=origin)
                return

            try:
                clen = int(self.headers.get("Content-Length") or "0")
            except ValueError:
                self._send_json(400, {"error": "Invalid Content-Length"}, origin=origin)
                return
            if clen <= 0:
                self._send_json(400, {"error": "Empty request body"}, origin=origin)
                return
            if clen > MAX_HTTP_BODY_BYTES:
                self._send_json(413, {"error": f"Request body exceeds {MAX_HTTP_BODY_BYTES} bytes"}, origin=origin)
                return

            raw = self.rfile.read(clen)
            try:
                req = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                self._send_json(
                    400,
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}},
                    origin=origin,
                )
                return

            if not isinstance(req, dict):
                self._send_json(
                    400,
                    {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request: expected JSON object"}},
                    origin=origin,
                )
                return

            method = str(req.get("method") or "")
            sid = (self.headers.get("Mcp-Session-Id") or "").strip()
            extra_headers: dict[str, str] = {}

            if method == "initialize":
                with rpc_lock:
                    resp = handle_rpc_fn(req)
                proto = PROTOCOL_VERSION
                if isinstance(resp, dict) and isinstance(resp.get("result"), dict):
                    proto = str(resp["result"].get("protocolVersion") or PROTOCOL_VERSION)
                new_sid = sessions.create(protocol_version=proto)
                extra_headers["Mcp-Session-Id"] = new_sid
                extra_headers["Access-Control-Expose-Headers"] = "Mcp-Session-Id, MCP-Protocol-Version"
            else:
                if sid and sessions.touch(sid) is None:
                    self._send_json(404, {"error": "Unknown or terminated Mcp-Session-Id"}, origin=origin)
                    return
                if sid:
                    extra_headers["Mcp-Session-Id"] = sid
                with rpc_lock:
                    resp = handle_rpc_fn(req)

            # JSON-RPC notifications return 202 Accepted with empty body per MCP 2025-11-25
            if resp is None:
                self._send_json(202, None, extra_headers=extra_headers, origin=origin)
                return

            accept = (self.headers.get("Accept") or "").lower()
            wants_sse = "text/event-stream" in accept and "application/json" not in accept
            if wants_sse:
                self._send_sse([resp], extra_headers=extra_headers, origin=origin)
            else:
                self._send_json(200, resp, extra_headers=extra_headers, origin=origin)

    server = ThreadingHTTPServer((host, int(port)), McpStreamableHandler)
    server.daemon_threads = True
    return server


def serve_mcp_http(
    *,
    handle_rpc_fn: Callable[[dict[str, Any]], dict[str, Any] | None],
    server_info: dict[str, Any],
    tools_count: int,
    host: str = "127.0.0.1",
    port: int = 8795,
    bearer_token: str | None = None,
    allowed_origins: tuple[str, ...] = (),
) -> int:
    """Start the blocking MCP 2025-11-25 Streamable HTTP server."""
    srv = create_mcp_http_server(
        handle_rpc_fn=handle_rpc_fn,
        server_info=server_info,
        tools_count=tools_count,
        host=host,
        port=port,
        bearer_token=bearer_token,
        allowed_origins=allowed_origins,
    )
    addr, bound_port = srv.server_address[:2]
    print(
        f"[dup-presenter-mcp] Streamable HTTP (MCP {PROTOCOL_VERSION}) listening on "
        f"http://{addr}:{bound_port}/mcp (health: http://{addr}:{bound_port}/health)",
        flush=True,
    )
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0
