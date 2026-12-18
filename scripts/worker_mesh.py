"""Where a heavy studio task runs: this computer (intel_local) or the user's GPU worker (free_net).

Patterns taken from dup-protocol (ADR 0014): a worker counts as available only when GET /health/ready
answers 200 within 3 s; 503 / timeout / refusal is a *soft refuse* — the caller falls back to the local
path (or reports clearly why the task needs a GPU), the pipeline never crashes on a missing worker.

Secrets: the worker token lives in Windows Credential Manager (DUP_WORKER_TOKEN) and is bound to the
worker host only, sent in the Authorization header. Requests go through the console egress guard, so
the dashboard "Интернет" toggle still decides whether anything may leave the computer.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONFIG_FILE = ROOT / "work" / "studio_workers.json"
TOKEN_ENV = "DUP_WORKER_TOKEN"
URL_ENV = "DUP_WORKER_URL"
READY_TIMEOUT = 3.0
TASKS = ("remove-bg", "upscale", "image-to-3d", "gen-video")
TASK_TIMEOUT = {"remove-bg": 180, "upscale": 300, "image-to-3d": 900, "gen-video": 1800}
ROUTES = ("auto", "local", "worker")


class SoftRefuse(Exception):
    """Worker unavailable or refused: not a crash. `code` is machine-readable, the message is for people."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _credstore() -> Any:
    import credstore

    return credstore


def worker_url() -> str:
    url = os.environ.get(URL_ENV, "").strip()
    if url:
        return url
    try:
        url = str(json.loads(CONFIG_FILE.read_text(encoding="utf-8")).get("url") or "")
    except (OSError, ValueError):
        return ""
    if url:
        os.environ[URL_ENV] = url
    return url


def worker_host() -> str:
    return (urllib.parse.urlparse(worker_url()).hostname or "").lower()


def _token() -> str:
    tok = os.environ.get(TOKEN_ENV, "")
    if tok:
        return tok
    try:
        tok = _credstore().get_secret(TOKEN_ENV) or ""
    except Exception:
        return ""
    if tok:
        os.environ[TOKEN_ENV] = tok
    return tok


def validate_url(raw: str) -> str:
    url = str(raw or "").strip().rstrip("/")
    p = urllib.parse.urlparse(url)
    host = (p.hostname or "").lower()
    local = host in {"127.0.0.1", "localhost"}
    if p.scheme not in ({"http", "https"} if local else {"https"}) or not host:
        raise ValueError("Адрес воркера должен начинаться с https:// (ссылка из Colab: …trycloudflare.com или …gradio.live)")
    if p.username or p.password or p.query or p.fragment or (p.path not in {"", "/"}):
        raise ValueError("Вставь только адрес воркера, без пути и параметров")
    if not local:
        from secret_guard import OutboundThreatError, _check_host_safety

        try:
            _check_host_safety(p, strict=False)
        except OutboundThreatError as exc:
            raise ValueError(str(exc)) from exc
    return url


def configure(url: str, token: str) -> dict[str, Any]:
    url = validate_url(url)
    token = str(token or "").strip()
    if len(token) < 16:
        raise ValueError("Токен воркера короче 16 символов — скопируй строку WORKER_TOKEN из Colab целиком")
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps({"url": url, "updated": time.strftime("%Y-%m-%dT%H:%M:%S")}), encoding="utf-8")
    os.environ[URL_ENV] = url
    os.environ[TOKEN_ENV] = token
    try:
        _credstore().set_secret(TOKEN_ENV, token)
        stored = True
    except Exception:
        stored = False
    return {"url": url, "token_saved": stored, "ready": probe_ready()}


def disconnect() -> dict[str, Any]:
    CONFIG_FILE.unlink(missing_ok=True)
    os.environ.pop(URL_ENV, None)
    os.environ.pop(TOKEN_ENV, None)
    try:
        _credstore().delete_secret(TOKEN_ENV)
    except Exception:
        return {"disconnected": True, "token_removed": False}
    return {"disconnected": True, "token_removed": True}


def _request(method: str, path: str, *, data: bytes | None = None, timeout: float = READY_TIMEOUT,
             params: dict[str, Any] | None = None, ctype: str = "application/octet-stream") -> tuple[int, bytes, dict[str, str]]:
    url = worker_url()
    if not url:
        raise SoftRefuse("DISCONNECTED", "GPU-воркер не подключён")
    tok = _token()
    if not tok:
        raise SoftRefuse("NO_TOKEN", "Нет токена воркера — подключи воркер заново")
    full = url + path + ("?" + urllib.parse.urlencode(params) if params else "")
    req = urllib.request.Request(full, data=data, method=method, headers={"Authorization": f"Bearer {tok}"})
    if data is not None:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(), dict(resp.headers.items())
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read(), dict(exc.headers.items()) if exc.headers else {}
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise SoftRefuse("UNREACHABLE", f"Воркер не отвечает: {reason}") from exc
    except Exception as exc:
        from secret_guard import SecretLeakError

        if isinstance(exc, SecretLeakError):
            raise SoftRefuse("EGRESS_BLOCKED", f"Защита интернета не пустила запрос: {exc}") from exc
        raise


def _json(raw: bytes) -> dict[str, Any]:
    try:
        val = json.loads(raw.decode("utf-8", errors="replace") or "{}")
    except ValueError:
        return {}
    return val if isinstance(val, dict) else {}


def probe_ready() -> dict[str, Any]:
    """GET /health/ready with a 3 s budget. Never raises."""
    if not worker_url():
        return {"state": "DISCONNECTED", "reason": "не подключён"}
    t0 = time.time()
    try:
        status, raw, _ = _request("GET", "/health/ready")
    except SoftRefuse as exc:
        return {"state": exc.code, "reason": str(exc), "url": worker_url()}
    body = _json(raw)
    out = {k: body[k] for k in ("gpu", "vram_free_mb", "vram_total_mb", "tasks", "done", "failed", "busy_sec") if k in body}
    out.update(url=worker_url(), latency_ms=int((time.time() - t0) * 1000))
    if status == 200 and body.get("status") == "READY":
        return {**out, "state": "READY"}
    if status == 401:
        return {**out, "state": "UNAUTHORIZED", "reason": "токен не подошёл — в Colab мог перезапуститься воркер с новым токеном"}
    return {**out, "state": str(body.get("status") or f"HTTP_{status}"), "reason": str(body.get("reason") or body.get("error") or f"ответ {status}")}


def choose(task: str, route: str) -> dict[str, Any]:
    """Decide where `task` runs. route: auto | local | worker. Returns {"where": "worker"|"local", "reason", "ready"}."""
    route = route if route in ROUTES else "auto"
    if route == "local":
        return {"where": "local", "reason": "выбран этот компьютер"}
    import power_mode

    if power_mode.get_mode() == "local":
        if route == "worker":
            raise SoftRefuse("LOCAL_MODE", "Включён режим «Локально» — в сеть ничего не уходит. Переключи на «Бесплатно», чтобы считать на GPU-воркере")
        return {"where": "local", "reason": "режим «Локально» — считаю на этом компьютере"}
    ready = probe_ready()
    task_state = str((ready.get("tasks") or {}).get(task) or "")
    if ready["state"] == "READY" and task_state == "ok":
        return {"where": "worker", "reason": f"GPU-воркер готов ({ready.get('gpu') or 'GPU'})", "ready": ready}
    why = ready.get("reason") or task_state or ready["state"]
    if ready["state"] == "READY" and task_state != "ok":
        why = f"на воркере задача недоступна: {task_state or 'нет данных'}"
    if route == "worker":
        raise SoftRefuse(ready["state"] if ready["state"] != "READY" else "TASK_UNAVAILABLE", f"GPU-воркер не готов: {why}")
    return {"where": "local", "reason": f"GPU-воркер не готов ({why}) — считаю на этом компьютере", "ready": ready}


def run_task(task: str, payload: bytes, params: dict[str, Any] | None = None, ctype: str = "application/octet-stream") -> tuple[bytes, dict[str, str]]:
    if task not in TASKS:
        raise ValueError(f"нет задачи {task}")
    status, raw, headers = _request("POST", f"/task/{task}", data=payload, timeout=TASK_TIMEOUT[task], params=params, ctype=ctype)
    if status == 200:
        return raw, headers
    body = _json(raw)
    msg = str(body.get("error") or body.get("reason") or f"ответ {status}")
    if status in (503, 429):
        raise SoftRefuse("BUSY", f"Воркер занят: {msg}")
    if status == 401:
        raise SoftRefuse("UNAUTHORIZED", "Токен воркера не подошёл — подключи воркер заново")
    raise SoftRefuse(f"HTTP_{status}", f"Воркер не справился: {msg}")
