"""DUP Presenter — local web console (127.0.0.1 only).

Thin HTTP entrypoint. Responsibilities are split across:
  - ``console_assets.py``       whitelisted static assets (HTML, JS, Remotion Player bundle, local Three.js)
  - ``console_system.py``       decks, videos, timeline/waveform, Ollama/system status, JobRunner
  - ``console_get_routes.py``   GET dispatcher; handlers in ``console_get_<group>.py``
                                (system, deck, qa, media, art, timeline, files)
  - ``console_post_routes.py``  POST dispatcher; handlers in ``console_routes_<group>.py``

Security:
  - binds strictly to 127.0.0.1 (never 0.0.0.0);
  - no wildcard CORS;
  - slug is validated with a strict regex (no path traversal);
  - API keys are never returned or logged.

Usage:
    python scripts/console_server.py --port 8790
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
DECKS_DIR = ROOT / "decks"
OUT_DIR = ROOT / "out"
WORK_DIR = ROOT / "work"
STARTED_TS = int(time.time())


def _console_version() -> str:
    try:
        pkg = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))
        return str(pkg.get("version") or "unknown")
    except (OSError, ValueError):
        return "unknown"


def _git_head_short() -> str:
    try:
        proc = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        return proc.stdout.strip() if proc.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


CONSOLE_VERSION = _console_version()
CONSOLE_GIT_HEAD = _git_head_short()

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from env_registry import check_environment, format_report  # noqa: E402

if __name__ == "__main__":
    _startup_env = check_environment()
    if _startup_env["issues"]:
        print(format_report(_startup_env), file=sys.stderr, flush=True)

from asset_store import PUBLIC_DIR as ASSETS_PUBLIC_DIR  # noqa: E402, F401
from cloud_llm import cloud_llm_config  # noqa: E402
from console_assets import StaticAsset, resolve_static_asset  # noqa: E402
from console_get_routes import dispatch_get  # noqa: E402
from console_post_routes import dispatch_post  # noqa: E402
from console_system import (  # noqa: E402, F401
    JobRunner,
    SLUG_RE,
    VOICE_CATALOG,
    _load_user_env_into_os,
    _valid_slug,
    bootstrap_environment,
    build_timeline,
    ensure_ollama_running,
    list_decks,
    list_videos,
    provider_info,
    read_deck_detail,
    system_status,
)
from edge_engine import EDGE_HOST  # noqa: E402
import power_mode  # noqa: E402
import worker_mesh  # noqa: E402
from secret_guard import (  # noqa: E402
    EgressApprovalRequired,
    SecretLeakError,
    active_approval,
    grant_egress_approval,
    install_egress_guard,
    list_egress_approvals,
    redact_secrets,
    reset_egress_approvals,
    revoke_egress_approval,
    set_approval_renewer,
)

install_egress_guard()

# Internet follows the power mode: «local» = OFF; «free_cloud» / «paid_confirm» = ON (online LLM when reachable,
# auto-fallback to local Ollama). Paid media hosts are never in the managed list — see power_mode.
INTERNET_ENABLED: bool = power_mode.internet_allowed()
_INTERNET_PROBE_CACHE: dict[str, Any] = {"ts": 0.0, "online": False}


def _internet_managed_hosts() -> list[str]:
    _load_user_env_into_os()
    hosts: list[str] = []
    cloud = cloud_llm_config()
    if cloud:
        h = (urlparse(cloud[1]).hostname or "").lower()
        if h and h not in hosts:
            hosts.append(h)
    if os.environ.get("SERPER_API_KEY", "").strip():
        hosts.append("google.serper.dev")
    if os.environ.get("BRAVE_API_KEY", "").strip():
        hosts.append("api.search.brave.com")
    if os.environ.get("RUNWAYML_API_SECRET", "").strip():
        hosts.append("api.dev.runwayml.com")
    if os.environ.get("TRIPO_API_KEY", "").strip():
        hosts.append("openapi.tripo3d.ai")
        hosts.append("cdn.tripo3d.ai")
    if os.environ.get("FAL_KEY", "").strip():
        hosts.append("queue.fal.run")
        hosts.append("fal.run")
        hosts.append("v3.fal.media")
        hosts.append("fal.media")
    if os.environ.get("OPENAI_API_KEY", "").strip():
        hosts.append("api.openai.com")
        openai_host = (urlparse(os.environ.get("OPENAI_BASE_URL", "").strip()).hostname or "").lower()
        if openai_host and openai_host not in hosts:
            hosts.append(openai_host)
    if os.environ.get("DASHSCOPE_API_KEY", "").strip():
        for dash_host in ("dashscope.aliyuncs.com", "dashscope-intl.aliyuncs.com"):
            if dash_host not in hosts:
                hosts.append(dash_host)
        dash_base = (urlparse(os.environ.get("DASHSCOPE_BASE_URL", "").strip()).hostname or "").lower()
        if dash_base and dash_base not in hosts:
            hosts.append(dash_base)
    # Free image edit / T2I (always useful when Internet ON)
    hosts.append("image.pollinations.ai")
    hosts.append("gen.pollinations.ai")
    hosts.append("api-inference.huggingface.co")
    hosts.append("huggingface.co")
    hosts.append(worker_mesh.SPACE_HOST)  # free FLUX.1-schnell Space: fallback for 07 «Картинка по тексту»
    if os.environ.get("HF_TOKEN", "").strip() or os.environ.get("HUGGINGFACE_HUB_TOKEN", "").strip():
        hosts.append("api-inference.huggingface.co")
    if os.environ.get("HEYGEN_API_KEY", "").strip():
        hosts.append("api.heygen.com")
    if os.environ.get("ELEVENLABS_API_KEY", "").strip():
        hosts.append("api.elevenlabs.io")
    hosts.append(EDGE_HOST)  # Edge TTS needs no key, but the voice text leaves the computer
    worker = worker_mesh.worker_host()
    if worker and worker not in {"127.0.0.1", "localhost"}:
        hosts.append(worker)
    return [h for h in hosts if not power_mode.is_paid_host(h)]


def revoke_paid_approvals() -> int:
    """Drop every live grant for a paid media host (left over from the CLI or an earlier confirmed run)."""
    n = 0
    for rec in list_egress_approvals():
        if power_mode.is_paid_host(str(rec.get("host") or "")) and revoke_egress_approval(str(rec.get("id") or "")):
            n += 1
    return n


def open_paid_window(confirmed: dict[str, Any]) -> list[str]:
    """Grant the hosts of one confirmed paid quote for its short window. Returns grant ids."""
    ids: list[str] = []
    for host in confirmed.get("hosts") or []:
        try:
            rec = grant_egress_approval(
                host, ttl_min=int(confirmed.get("window_min") or 15), uses=200, confirm_text=f"APPROVE {host}",
            )
        except (EgressApprovalRequired, SecretLeakError):
            continue
        ids.append(str(rec.get("id") or ""))
    return ids


def close_paid_window(token_info: dict[str, Any] | None) -> None:
    for gid in (token_info or {}).get("approval_ids") or []:
        revoke_egress_approval(str(gid))


def apply_power_mode(mode: str) -> dict[str, Any]:
    """Persist the mode, flip internet accordingly and re-lock paid hosts."""
    global INTERNET_ENABLED
    mode = power_mode.set_mode(mode)
    INTERNET_ENABLED = power_mode.internet_allowed(mode)
    errors = _sync_internet_approvals(INTERNET_ENABLED)
    revoke_paid_approvals()
    payload = power_mode.status()
    payload["internet_state"] = _internet_status_payload(force_probe=True)
    if errors:
        payload["sync_errors"] = errors
    return payload


def _sync_internet_approvals(enabled: bool, *, min_remaining_sec: int = 0) -> list[str]:
    """Toggle ON: grant dashboard-managed hosts. Toggle OFF: remove every grant. Returns error lines.

    min_remaining_sec > 0 replaces a live grant that would expire sooner (used before background jobs,
    which run in a separate process and cannot renew on demand).
    """
    errors: list[str] = []
    if enabled:
        now = int(time.time())
        for h in _internet_managed_hosts():
            try:
                live = active_approval(h)
                if live and min_remaining_sec > 0 and int(live.get("expires_ts") or 0) - now < min_remaining_sec:
                    revoke_egress_approval(str(live.get("id") or ""))
                grant_egress_approval(h, ttl_min=60, uses=500, confirm_text=f"APPROVE {h}")
            except SecretLeakError as exc:
                errors.append(f"{h}: {redact_secrets(str(exc))}")
        return errors
    try:
        reset_egress_approvals()
    except SecretLeakError as exc:
        errors.append(f"revoke: {redact_secrets(str(exc))}")
    return errors


def _renew_internet_approval(host: str) -> bool:
    """On-demand grant used by the egress guard: only while the toggle is ON and only for managed hosts."""
    if not INTERNET_ENABLED:
        return False
    if power_mode.is_paid_host(host):
        return False
    if host not in _internet_managed_hosts():
        return False
    grant_egress_approval(host, ttl_min=60, uses=500, confirm_text=f"APPROVE {host}")
    return True


def _probe_internet_online(force: bool = False) -> bool:
    """Quick TCP reachability check (zero data/keys sent), cached 15s."""
    now = time.time()
    if not force and (now - float(_INTERNET_PROBE_CACHE["ts"])) < 15.0:
        return bool(_INTERNET_PROBE_CACHE["online"])
    cloud = cloud_llm_config()
    probe_host = (urlparse(cloud[1]).hostname or "1.1.1.1") if cloud else "1.1.1.1"
    online = False
    try:
        with socket.create_connection((probe_host, 443), timeout=1.5):
            online = True
    except OSError:
        online = False
    _INTERNET_PROBE_CACHE["ts"] = now
    _INTERNET_PROBE_CACHE["online"] = online
    return online


def _internet_status_payload(force_probe: bool = False) -> dict[str, Any]:
    _load_user_env_into_os()
    cloud = cloud_llm_config()
    online = _probe_internet_online(force=force_probe) if INTERNET_ENABLED else False
    if not INTERNET_ENABLED:
        eff = "offline_manual"
    elif online and cloud:
        eff = "online"
    elif online:
        eff = "online_no_key"
    else:
        eff = "offline_no_net"
    return {
        "ok": True,
        "enabled": INTERNET_ENABLED,
        "online": online,
        "effective_mode": eff,
        "cloud_configured": cloud is not None,
        "cloud_model": cloud[2] if cloud else None,
        "cloud_host": (urlparse(cloud[1]).hostname or "") if cloud else None,
    }


def _on_job_before_start() -> list[str]:
    if INTERNET_ENABLED:
        return _sync_internet_approvals(True, min_remaining_sec=15 * 60)
    return []


JOBS = JobRunner(on_before_start=_on_job_before_start)


class ConsoleHandler(BaseHTTPRequestHandler):
    server_version = "DUPPresenterConsole/0.1"

    def log_message(self, fmt: str, *args: Any) -> None:
        pass

    def _json(self, code: int, payload: dict[str, Any]) -> None:
        safe_payload = redact_secrets(payload)
        if "ready" not in safe_payload:
            safe_payload = {**safe_payload, "ready": False}
        raw = json.dumps(safe_payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def _send_asset(self, asset: StaticAsset) -> None:
        """Serve a resolved static asset (see console_assets.py) or answer its error as JSON."""
        if asset.path is None:
            self._json(asset.status, {"ok": False, "error": asset.error, "ready": False})
            return
        data = asset.path.read_bytes()
        self.send_response(asset.status)
        self.send_header("Content-Type", asset.content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", asset.cache_control)
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def _refuse(self, code: int, payload: dict[str, Any]) -> None:
        """Refuse a request after draining its body.

        Answering 403 with an unread request body and closing the socket makes Windows send a TCP reset,
        so the client can lose the 403 and see ConnectionAbortedError. Draining first avoids that race.
        The drain is bounded by the same 2 MB cap used by _read_json.
        """
        n = int(self.headers.get("Content-Length") or 0)
        if 0 < n <= 2_000_000:
            self.rfile.read(n)
        self.close_connection = True
        self._json(code, payload)

    def _guard_local_request(self, *, state_changing: bool) -> bool:
        """Refuse DNS-rebinding (foreign Host) and cross-site POSTs from other browser tabs.

        Browsers attach Origin / Sec-Fetch-Site to cross-site requests; a "simple" text/plain POST
        needs no CORS preflight, so without this check any web page could trigger renders,
        deck overwrites or TikTok uploads on 127.0.0.1. Non-browser clients send no Origin.
        """
        port = self.server.server_address[1]
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in allowed:
            self._refuse(403, {"ok": False, "error": "Forbidden: console accepts only 127.0.0.1 / localhost Host"})
            return False
        if state_changing:
            origin = (self.headers.get("Origin") or "").strip().lower()
            if origin and origin.removeprefix("http://") not in allowed:
                self._refuse(403, {"ok": False, "error": "Forbidden: cross-origin request refused"})
                return False
            fetch_site = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
            if fetch_site and fetch_site not in {"same-origin", "none"}:
                self._refuse(403, {"ok": False, "error": "Forbidden: cross-site request refused"})
                return False
        return True

    def _read_json(self) -> dict[str, Any]:
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 2_000_000:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def _serve_video(self, slug: str) -> None:
        try:
            slug = _valid_slug(slug)
        except ValueError:
            self._json(400, {"ok": False, "error": "Invalid slug"})
            return
        mp4 = OUT_DIR / f"{slug}.mp4"
        if not mp4.is_file():
            self._json(404, {"ok": False, "error": "MP4 not found"})
            return
        size = mp4.stat().st_size
        rng = self.headers.get("Range")
        start, end = 0, size - 1
        status = 200
        if rng and rng.startswith("bytes="):
            part = rng[6:].split(",")[0].strip()
            s_str, _, e_str = part.partition("-")
            if s_str:
                start = int(s_str)
            if e_str:
                end = min(int(e_str), size - 1)
            if start > end or start >= size:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with mp4.open("rb") as fh:
            fh.seek(start)
            left = length
            while left > 0:
                chunk = fh.read(min(262_144, left))
                if not chunk:
                    break
                self.wfile.write(chunk)
                left -= len(chunk)

    def do_GET(self) -> None:  # noqa: N802
        if not self._guard_local_request(state_changing=False):
            return
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        asset = resolve_static_asset(path)
        if asset is not None:
            self._send_asset(asset)
            return

        dispatch_get(self, parsed, qs, sys.modules[__name__])

    def do_POST(self) -> None:  # noqa: N802
        if not self._guard_local_request(state_changing=True):
            return
        try:
            declared = max(0, int(self.headers.get("Content-Length") or 0))
        except ValueError:
            declared = 0
        raw_rfile = self.rfile
        body = _BoundedBody(raw_rfile, declared)
        self.rfile = body
        try:
            dispatch_post(self, sys.modules[__name__])
        finally:
            self.rfile = raw_rfile
            self._drain_unread(body)

    def _drain_unread(self, body: "_BoundedBody") -> None:
        """Read what a route left unread, so closing the socket does not reset the connection.

        A route that answers 400/413 before reading the upload leaves the body in the socket; on
        Windows the close then sends a TCP reset and the client loses the answer. Bodies above
        DRAIN_CAP_BYTES are not read: the connection is closed instead.
        """
        if body.remaining <= 0:
            return
        self.close_connection = True
        if body.remaining > DRAIN_CAP_BYTES:
            return
        try:
            while body.remaining > 0 and body.read(min(body.remaining, 64 * 1024)):
                continue
        except OSError as exc:
            print(f"[console] could not drain request body: {type(exc).__name__}", file=sys.stderr)


DRAIN_CAP_BYTES = 8 * 1024 * 1024


class _BoundedBody:
    """Request body reader limited to Content-Length that counts what is still unread."""

    def __init__(self, raw: Any, length: int) -> None:
        self._raw = raw
        self.remaining = length

    def read(self, n: int | None = -1) -> bytes:
        if n is None or n < 0 or n > self.remaining:
            n = self.remaining
        if n <= 0:
            return b""
        data = self._raw.read(n)
        self.remaining -= len(data)
        return data

    def __getattr__(self, name: str) -> Any:
        return getattr(self._raw, name)


class _DupConsoleServer(ThreadingHTTPServer):
    """Console server: a client closing the socket mid-response (browser video seek, tab close,
    WinError 10054) is a normal event and must not print a traceback. Every other error is still reported."""

    _CLIENT_GONE = (ConnectionResetError, ConnectionAbortedError, BrokenPipeError)

    def handle_error(self, request: Any, client_address: Any) -> None:
        if isinstance(sys.exc_info()[1], self._CLIENT_GONE):
            return
        super().handle_error(request, client_address)


def _probe_existing_console(port: int) -> dict[str, Any] | None:
    """Query 127.0.0.1:<port>/api/health (fallback /api/live). Returns JSON dict only for DUP Presenter Console."""
    for ep in ("/api/health", "/api/live"):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{ep}", method="GET")
        try:
            with urllib.request.urlopen(req, timeout=1.5) as resp:
                if resp.status != 200:
                    continue
                data = json.loads(resp.read().decode("utf-8"))
                if isinstance(data, dict) and data.get("product") == "DUP Presenter Console":
                    return data
        except (OSError, ValueError, urllib.error.URLError):
            continue
    return None


def _replace_existing_console(port: int) -> None:
    """Stop an already-running DUP Presenter Console on `port`. Refuses to kill any unrelated process."""
    info = _probe_existing_console(port)
    if info is None:
        return
    pid = info.get("pid")
    if not isinstance(pid, int) or pid <= 0 or pid == os.getpid():
        raise RuntimeError(
            f"port {port} is served by an older DUP Presenter Console that does not report its PID; "
            "stop it manually before restarting."
        )
    print(
        f"[console] replacing existing DUP Presenter Console pid={pid} "
        f"(version={info.get('version', '?')}, head={info.get('git_head', '?')}) on 127.0.0.1:{port}"
    )
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    else:
        os.kill(pid, signal.SIGTERM)
    deadline = time.time() + 5.0
    while time.time() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return
        time.sleep(0.15)
    raise RuntimeError(f"port 127.0.0.1:{port} did not free within 5s after stopping pid={pid}")


def resolve_console_bind(bind: str, *, allow_lan: bool) -> str:
    """Return bind address. Default loopback; 0.0.0.0 only with explicit --allow-lan (Docker)."""
    host = str(bind or "127.0.0.1").strip().lower()
    if host in {"127.0.0.1", "localhost"}:
        return "127.0.0.1"
    if host in {"0.0.0.0", "::"}:
        if not allow_lan:
            raise ValueError(
                "bind 0.0.0.0/:: requires --allow-lan (Docker/console-publish only); "
                "default remains 127.0.0.1"
            )
        return "0.0.0.0" if host == "0.0.0.0" else "::"
    raise ValueError("bind must be 127.0.0.1 or 0.0.0.0 (with --allow-lan)")


def main() -> int:
    parser = argparse.ArgumentParser(description="DUP Presenter local web console")
    parser.add_argument("--port", type=int, default=8790)
    parser.add_argument(
        "--bind",
        default=os.environ.get("DUP_CONSOLE_BIND", "127.0.0.1"),
        help="Listen address (default 127.0.0.1; 0.0.0.0 only with --allow-lan / DUP_CONSOLE_ALLOW_LAN=1)",
    )
    parser.add_argument(
        "--allow-lan",
        action="store_true",
        default=str(os.environ.get("DUP_CONSOLE_ALLOW_LAN", "")).strip().lower() in {"1", "true", "yes"},
        help="Permit --bind 0.0.0.0 for Docker port-publish; Host guard still localhost/127.0.0.1 only",
    )
    parser.add_argument("--open", action="store_true", help="Open browser on start")
    parser.add_argument("--no-auto-ollama", action="store_true", help="Do not auto-start Ollama on startup")
    parser.add_argument(
        "--replace-existing",
        action="store_true",
        help="If another DUP Presenter Console is already listening on --port, stop it first (refuses foreign processes)",
    )
    args = parser.parse_args()

    try:
        bind_host = resolve_console_bind(str(args.bind), allow_lan=bool(args.allow_lan))
    except ValueError as exc:
        print(f"[console] ERROR: {exc}", file=sys.stderr)
        return 2

    if args.replace_existing:
        try:
            _replace_existing_console(args.port)
        except RuntimeError as exc:
            print(f"[console] ERROR: {exc}", file=sys.stderr)
            return 2

    st = bootstrap_environment(start_ollama=not args.no_auto_ollama)
    print(
        f"[bootstrap] cloud={'OK:' + st['cloud_model'] if st['cloud_configured'] else 'off'} | "
        f"ollama={'ONLINE:' + ','.join(st['ollama_models']) if st['ollama_online'] else 'offline'} | "
        f"tts_ru={'OK' if st['silero_ru_ready'] else 'auto'} | tts_en={'OK' if st['silero_en_ready'] else 'auto'} | "
        f"ffmpeg={'OK' if st['ffmpeg_ready'] else 'MISSING'} | remotion={'OK' if st['remotion_ready'] else 'MISSING'}"
    )
    server = _DupConsoleServer((bind_host, args.port), ConsoleHandler)
    # Operators always open via loopback URL even when container binds 0.0.0.0.
    url = f"http://127.0.0.1:{args.port}"
    print(f"[console] DUP Presenter Console listening on {bind_host}:{args.port} (open {url})")
    if bind_host != "127.0.0.1":
        print(
            "[console] honesty: --allow-lan binds all interfaces inside the process/container; "
            "map only localhost ports on the host; Host/Origin guard still refuses foreign sites"
        )
    if args.open:
        webbrowser.open(url)
    set_approval_renewer(_renew_internet_approval)
    for err in _sync_internet_approvals(INTERNET_ENABLED):
        print(f"[console] internet approval: {err}")
    dropped = revoke_paid_approvals()
    print(f"[console] power mode: {power_mode.get_mode()} | paid hosts locked (revoked {dropped} leftover grant(s))")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[console] stopped")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
