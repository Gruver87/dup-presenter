"""MCP 2025-11-25 Tasks & Progress helpers (extracted from mcp_server.py).

Provides a thread-safe in-process task manager for ``tools/call`` requests carrying ``params.task``,
plus ``tasks/get``, ``tasks/list``, ``tasks/result``, and ``tasks/cancel`` lifecycle operations.
Fail-closed: unknown task IDs and invalid state transitions raise typed errors mapped to JSON-RPC -32602.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

TERMINAL_STATUSES = frozenset({"completed", "failed", "cancelled"})
DEFAULT_TTL_MS = 300_000
DEFAULT_POLL_INTERVAL_MS = 1000
MAX_STORED_TASKS = 128


class TaskNotFoundError(KeyError):
    """Requested taskId does not exist or has expired."""


class TaskStateError(ValueError):
    """Invalid lifecycle transition (e.g. cancelling a terminal task or reading an unfinished result)."""


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def valid_progress_token(meta: Any) -> str | int | float | None:
    """Extract a valid MCP progressToken (string or number, never bool) from params._meta."""
    if not isinstance(meta, dict):
        return None
    tok = meta.get("progressToken")
    if isinstance(tok, bool):
        return None
    if isinstance(tok, (int, float)):
        return tok
    if isinstance(tok, str) and tok.strip():
        return tok
    return None


def make_progress_notification(
    token: str | int | float,
    progress: float,
    *,
    total: float | None = 100,
    message: str | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {"progressToken": token, "progress": progress}
    if total is not None:
        params["total"] = total
    if message:
        params["message"] = message
    return {"jsonrpc": "2.0", "method": "notifications/progress", "params": params}


@dataclass
class _TaskRecord:
    task_id: str
    tool_name: str
    status: str = "working"
    status_message: str = "Running"
    created_at: str = field(default_factory=_utc_now_iso)
    last_updated_at: str = field(default_factory=_utc_now_iso)
    ttl_ms: int = DEFAULT_TTL_MS
    poll_interval_ms: int = DEFAULT_POLL_INTERVAL_MS
    expires_monotonic: float = field(default_factory=lambda: time.monotonic() + DEFAULT_TTL_MS / 1000.0)
    done_event: threading.Event = field(default_factory=threading.Event)
    result_payload: dict[str, Any] | None = None

    def to_wire(self) -> dict[str, Any]:
        return {
            "taskId": self.task_id,
            "status": self.status,
            "statusMessage": self.status_message,
            "createdAt": self.created_at,
            "lastUpdatedAt": self.last_updated_at,
            "ttl": self.ttl_ms,
            "pollInterval": self.poll_interval_ms,
        }


class TaskManager:
    """In-process MCP Tasks registry (fail-closed, bounded size, TTL eviction)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tasks: dict[str, _TaskRecord] = {}

    def _evict_locked(self) -> None:
        now = time.monotonic()
        expired = [tid for tid, rec in self._tasks.items() if rec.status in TERMINAL_STATUSES and rec.expires_monotonic <= now]
        for tid in expired:
            self._tasks.pop(tid, None)
        while len(self._tasks) >= MAX_STORED_TASKS:
            oldest = next(iter(self._tasks))
            self._tasks.pop(oldest, None)

    def create(
        self,
        tool_name: str,
        runner: Callable[[], dict[str, Any]],
        *,
        ttl_ms: int | None = None,
        progress_token: str | int | float | None = None,
        emit: Callable[[dict[str, Any]], None] | None = None,
    ) -> dict[str, Any]:
        ttl = DEFAULT_TTL_MS if ttl_ms is None else max(5_000, min(int(ttl_ms), 3_600_000))
        task_id = uuid.uuid4().hex[:16]
        rec = _TaskRecord(
            task_id=task_id,
            tool_name=tool_name,
            status="working",
            status_message=f"Running {tool_name}",
            ttl_ms=ttl,
            expires_monotonic=time.monotonic() + ttl / 1000.0,
        )
        with self._lock:
            self._evict_locked()
            self._tasks[task_id] = rec

        def _worker() -> None:
            if progress_token is not None and emit is not None:
                emit(make_progress_notification(progress_token, 0, total=100, message=f"Starting {tool_name}"))
            try:
                payload = runner()
                is_err = bool(payload.get("isError"))
            except Exception as exc:
                payload = {
                    "content": [{"type": "text", "text": f"Error: {type(exc).__name__}: {exc}"}],
                    "isError": True,
                }
                is_err = True
            with self._lock:
                if rec.status == "cancelled":
                    rec.done_event.set()
                    return
                rec.result_payload = payload
                rec.status = "failed" if is_err else "completed"
                rec.status_message = f"Failed {tool_name}" if is_err else f"Completed {tool_name}"
                rec.last_updated_at = _utc_now_iso()
                rec.expires_monotonic = time.monotonic() + rec.ttl_ms / 1000.0
                wire = rec.to_wire()
                rec.done_event.set()
            if progress_token is not None and emit is not None:
                emit(make_progress_notification(progress_token, 100, total=100, message=wire["statusMessage"]))
            if emit is not None:
                emit({"jsonrpc": "2.0", "method": "notifications/tasks/status", "params": wire})

        threading.Thread(target=_worker, daemon=True).start()
        return {"task": rec.to_wire()}

    def get(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            self._evict_locked()
            rec = self._tasks.get(task_id)
            if rec is None:
                raise TaskNotFoundError(f"Unknown taskId: {task_id!r}")
            return rec.to_wire()

    def list_tasks(self) -> list[dict[str, Any]]:
        with self._lock:
            self._evict_locked()
            return [rec.to_wire() for rec in self._tasks.values()]

    def result(self, task_id: str, *, wait_sec: float = 5.0) -> dict[str, Any]:
        with self._lock:
            rec = self._tasks.get(task_id)
            if rec is None:
                raise TaskNotFoundError(f"Unknown taskId: {task_id!r}")
            ev = rec.done_event
        ev.wait(timeout=max(0.0, wait_sec))
        with self._lock:
            rec = self._tasks.get(task_id)
            if rec is None:
                raise TaskNotFoundError(f"Unknown taskId: {task_id!r}")
            if rec.status == "cancelled":
                raise TaskStateError(f"Task {task_id!r} was cancelled")
            if rec.status not in TERMINAL_STATUSES or rec.result_payload is None:
                raise TaskStateError(f"Task {task_id!r} is still {rec.status}")
            return rec.result_payload

    def cancel(self, task_id: str) -> dict[str, Any]:
        with self._lock:
            rec = self._tasks.get(task_id)
            if rec is None:
                raise TaskNotFoundError(f"Unknown taskId: {task_id!r}")
            if rec.status in TERMINAL_STATUSES:
                raise TaskStateError(f"Cannot cancel task {task_id!r}: already {rec.status}")
            rec.status = "cancelled"
            rec.status_message = "Cancelled by client"
            rec.last_updated_at = _utc_now_iso()
            rec.done_event.set()
            return rec.to_wire()

    def clear(self) -> None:
        """Reset in-memory tasks (used by tests)."""
        with self._lock:
            self._tasks.clear()
