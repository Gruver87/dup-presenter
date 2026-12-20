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
# Runpod proxy (Cloudflare error 1010) refuses urllib's default Python-urllib User-Agent with HTTP 403.
USER_AGENT = "DUP-Presenter (GPU worker client)"
READY_TIMEOUT = 3.0
TASKS = ("remove-bg", "upscale", "image-to-3d", "gen-video", "gen-2d")
TASK_TIMEOUT = {"remove-bg": 180, "upscale": 300, "image-to-3d": 900, "gen-video": 1800, "gen-2d": 900}
ROUTES = ("auto", "local", "worker")
SPACE_HOST = "black-forest-labs-flux-1-schnell.hf.space"
SPACE_TOKEN_FLAG = "DUP_SPACE_USE_HF_TOKEN"
SPACE_MODEL = "FLUX.1-schnell"
SPACE_TIMEOUT = 240
SPACE_MAX_BYTES = 30 * 1024 * 1024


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
    req = urllib.request.Request(full, data=data, method=method,
                                 headers={"Authorization": f"Bearer {tok}", "User-Agent": USER_AGENT})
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
    out = {k: body[k] for k in ("gpu", "vram_free_mb", "vram_total_mb", "tasks", "models", "done", "failed", "busy_sec") if k in body}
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
        return raw, {"-".join(p.capitalize() for p in str(k).split("-")): v for k, v in headers.items()}
    body = _json(raw)
    msg = str(body.get("error") or body.get("reason") or f"ответ {status}")
    if status in (503, 429):
        raise SoftRefuse("BUSY", f"Воркер занят: {msg}")
    if status == 401:
        raise SoftRefuse("UNAUTHORIZED", "Токен воркера не подошёл — подключи воркер заново")
    raise SoftRefuse(f"HTTP_{status}", f"Воркер не справился: {msg}")


def _space_result(lines: Any, event_id: str) -> dict[str, Any]:
    """Read a Gradio queue/data stream (protocol sse_v3) until our event completes or the stream fails."""
    for raw in lines:
        line = (raw.decode("utf-8", errors="replace") if isinstance(raw, bytes) else str(raw)).strip()
        if not line.startswith("data:"):
            continue
        msg = _json(line[5:].strip().encode("utf-8"))
        kind = msg.get("msg")
        if kind == "unexpected_error":
            return {"success": False, "error": str(msg.get("message") or "неожиданная ошибка Space")}
        if kind == "process_completed" and msg.get("event_id") in (None, event_id):
            out = msg.get("output") if isinstance(msg.get("output"), dict) else {}
            if msg.get("success") and isinstance(out.get("data"), list):
                return {"success": True, "data": out["data"]}
            return {"success": False, "error": str(out.get("error") or "")}
    return {"success": False, "error": "поток ответа оборвался"}


def _space_auth() -> dict[str, str]:
    """Authorization for the Space queue only when the user opted in (DUP_SPACE_USE_HF_TOKEN=1) and has a token."""
    if os.environ.get(SPACE_TOKEN_FLAG, "").strip() != "1":
        return {}
    for name in ("HF_TOKEN", "HUGGINGFACE_HUB_TOKEN", "HUGGINGFACE_TOKEN"):
        tok = os.environ.get(name, "").strip()
        if tok:
            return {"Authorization": f"Bearer {tok}"}
    return {}


def _space_fn_index(api_name: str) -> int:
    req = urllib.request.Request(f"https://{SPACE_HOST}/config", headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        cfg = _json(resp.read())
    for dep in cfg.get("dependencies") or []:
        if isinstance(dep, dict) and dep.get("api_name") == api_name and isinstance(dep.get("id"), int):
            return dep["id"]
    raise SoftRefuse("SPACE_CHANGED", f"В Hugging Face Space {SPACE_MODEL} больше нет функции «{api_name}» — Space изменился")


def space_gen_2d(prompt: str, width: int, height: int, seed: int, steps: int = 4) -> bytes:
    """Text to picture on the official FLUX.1-schnell Hugging Face Space (free shared ZeroGPU queue, no account).

    Goes through urllib, so the console egress guard and the "Интернет" toggle still apply. Any failure —
    queue full, daily free GPU quota spent, Space asleep or changed — is a SoftRefuse, never a fake image.
    """
    import secrets

    from secret_guard import SecretLeakError

    base = f"https://{SPACE_HOST}/gradio_api"
    session = secrets.token_hex(8)
    auth = _space_auth()
    try:
        body = json.dumps({"data": [prompt, int(seed), False, int(width), int(height), int(steps)], "event_data": None,
                           "fn_index": _space_fn_index("infer"), "trigger_id": None, "session_hash": session}).encode("utf-8")
        req = urllib.request.Request(f"{base}/queue/join", data=body, method="POST",
                                     headers={"Content-Type": "application/json", "User-Agent": USER_AGENT, **auth})
        with urllib.request.urlopen(req, timeout=30) as resp:
            event_id = str(_json(resp.read()).get("event_id") or "")
        if not event_id:
            raise SoftRefuse("SPACE_FAILED", "Hugging Face Space не принял задачу (нет event_id)")
        data_req = urllib.request.Request(f"{base}/queue/data?session_hash={session}",
                                          headers={"User-Agent": USER_AGENT, **auth})
        with urllib.request.urlopen(data_req, timeout=SPACE_TIMEOUT) as resp:
            res = _space_result(resp, event_id)
        if not res["success"]:
            why = res["error"] or "Space не объяснил причину"
            hint = "" if auth or "quota" not in why.lower() else (
                " · Можно считать на квоте своего аккаунта Hugging Face: задай HF_TOKEN и DUP_SPACE_USE_HF_TOKEN=1, перезапусти консоль")
            raise SoftRefuse("SPACE_REFUSED", f"Hugging Face Space {SPACE_MODEL} отказал: {why[:400]}{hint}")
        try:
            url = str(res["data"][0].get("url") or "")
        except (IndexError, AttributeError, TypeError) as exc:
            raise SoftRefuse("SPACE_FAILED", "Hugging Face Space вернул ответ в незнакомом формате") from exc
        p = urllib.parse.urlparse(url)
        if p.scheme != "https" or (p.hostname or "").lower() != SPACE_HOST:
            raise SoftRefuse("SPACE_FAILED", "Hugging Face Space вернул ссылку на чужой сайт — не скачиваю")
        img_req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(img_req, timeout=60) as resp:
            img = resp.read(SPACE_MAX_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise SoftRefuse(f"SPACE_HTTP_{exc.code}", f"Hugging Face Space ответил {exc.code}: {exc.reason}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SoftRefuse("SPACE_UNREACHABLE", f"Hugging Face Space не отвечает: {getattr(exc, 'reason', exc)}") from exc
    except SecretLeakError as exc:
        raise SoftRefuse("EGRESS_BLOCKED", f"Защита интернета не пустила запрос: {exc}") from exc
    if not img or len(img) > SPACE_MAX_BYTES:
        raise SoftRefuse("SPACE_FAILED", "Hugging Face Space вернул пустой или слишком большой файл")
    return img
