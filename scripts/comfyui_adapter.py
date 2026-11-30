"""Fail-closed local ComfyUI HTTP API adapter for DUP Presenter (zero egress, $0 local GPU).

Connects ONLY to a loopback ComfyUI instance (``127.0.0.1``, ``localhost``, or ``::1``;
configured via ``DUP_COMFYUI_URL``, default ``http://127.0.0.1:8188``). Any remote host
is refused so a cloud endpoint can never hide behind the local GPU adapter.

Supports:
  - ``probe_comfyui()``: checks ``GET /system_stats`` for Studio Status diagnostics.
  - ``queue_workflow(workflow, ...)``: submits a ComfyUI API workflow JSON to ``POST /prompt``,
    polls ``GET /history/<prompt_id>``, and downloads generated media into ``public/cinema/generated/``.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
GENERATED_DIR = ROOT / "public" / "cinema" / "generated"
DEFAULT_COMFYUI_URL = "http://127.0.0.1:8188"
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
MAX_ASSET_BYTES = 120 * 1024 * 1024


class ComfyUIError(RuntimeError):
    """Raised when ComfyUI configuration, submission, or download fails."""


def resolve_comfyui_url(base_url: str | None = None) -> str:
    """Validate and normalize the ComfyUI base URL; refuse non-loopback hosts."""
    raw = (base_url or os.environ.get("DUP_COMFYUI_URL") or DEFAULT_COMFYUI_URL).strip().rstrip("/")
    parsed = urllib.parse.urlsplit(raw)
    if parsed.scheme not in {"http", "https"}:
        raise ComfyUIError(f"Unsupported ComfyUI URL scheme: {raw!r}")
    host = (parsed.hostname or "").lower()
    if host not in LOOPBACK_HOSTS:
        raise ComfyUIError(
            f"Refusing non-loopback ComfyUI host {host!r}; local GPU adapter only allows {sorted(LOOPBACK_HOSTS)}"
        )
    return raw


def probe_comfyui(base_url: str | None = None, *, timeout_sec: float = 2.0) -> dict[str, Any]:
    """Check whether a local ComfyUI server is reachable (never raises on connection refused)."""
    try:
        url = resolve_comfyui_url(base_url)
    except ComfyUIError as exc:
        return {"available": False, "url": str(base_url or ""), "reason": str(exc)}
    req = urllib.request.Request(f"{url}/system_stats", headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        devices = [str(d.get("name") or d.get("type") or "gpu") for d in (payload.get("devices") or []) if isinstance(d, dict)]
        return {
            "available": True,
            "url": url,
            "devices": devices,
            "reason": "ready",
        }
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
        return {"available": False, "url": url, "reason": f"unreachable ({type(exc).__name__})"}


def _http_json(url: str, *, method: str = "GET", body: dict[str, Any] | None = None, timeout: float = 20.0) -> Any:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, OSError, TimeoutError, ValueError) as exc:
        raise ComfyUIError(f"ComfyUI {method} {url} failed: {exc}") from exc


def queue_workflow(
    workflow: dict[str, Any],
    *,
    base_url: str | None = None,
    client_id: str = "dup-presenter",
    timeout_sec: float = 180.0,
    poll_interval_sec: float = 1.5,
    dest_dir: Path = GENERATED_DIR,
) -> dict[str, Any]:
    """Submit a ComfyUI API workflow, wait for completion, and save output files locally."""
    if not isinstance(workflow, dict) or not workflow:
        raise ComfyUIError("ComfyUI workflow must be a non-empty JSON object")
    url = resolve_comfyui_url(base_url)
    queued = _http_json(f"{url}/prompt", method="POST", body={"prompt": workflow, "client_id": client_id})
    prompt_id = str((queued or {}).get("prompt_id") or "").strip()
    if not prompt_id:
        raise ComfyUIError(f"ComfyUI did not return a prompt_id: {queued}")

    deadline = time.monotonic() + max(5.0, float(timeout_sec))
    history_entry: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        hist = _http_json(f"{url}/history/{urllib.parse.quote(prompt_id)}")
        if isinstance(hist, dict) and prompt_id in hist:
            entry = hist[prompt_id]
            status = entry.get("status") or {}
            if status.get("status_str") == "error":
                raise ComfyUIError(f"ComfyUI workflow {prompt_id} failed: {status}")
            if entry.get("outputs"):
                history_entry = entry
                break
        time.sleep(max(0.2, float(poll_interval_sec)))

    if history_entry is None:
        raise ComfyUIError(f"ComfyUI workflow {prompt_id} timed out after {timeout_sec:.0f}s")

    dest_dir.mkdir(parents=True, exist_ok=True)
    saved: list[dict[str, Any]] = []
    for node_out in (history_entry.get("outputs") or {}).values():
        if not isinstance(node_out, dict):
            continue
        for bucket in ("images", "gifs", "videos"):
            for item in node_out.get(bucket) or []:
                if not isinstance(item, dict) or not item.get("filename"):
                    continue
                fname = Path(str(item["filename"])).name
                params = urllib.parse.urlencode({
                    "filename": fname,
                    "subfolder": str(item.get("subfolder") or ""),
                    "type": str(item.get("type") or "output"),
                })
                view_url = f"{url}/view?{params}"
                dst = dest_dir / f"comfy_{prompt_id[:8]}_{fname}"
                h = hashlib.sha256()
                total = 0
                with urllib.request.urlopen(view_url, timeout=30.0) as resp, dst.open("wb") as fh:
                    while True:
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > MAX_ASSET_BYTES:
                            raise ComfyUIError(f"ComfyUI asset exceeded {MAX_ASSET_BYTES} bytes")
                        h.update(chunk)
                        fh.write(chunk)
                rel = str(dst.relative_to(ROOT)).replace("\\", "/") if dst.is_relative_to(ROOT) else str(dst)
                saved.append({"file": rel, "bytes": total, "sha256": h.hexdigest()})

    if not saved:
        raise ComfyUIError(f"ComfyUI workflow {prompt_id} finished without media outputs")
    return {"ok": True, "prompt_id": prompt_id, "outputs": saved}
