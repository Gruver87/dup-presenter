"""Optional talking-avatar adapters (HeyGen). Fail-closed, never a default path.

Opt-in only: callers must pass ``provider="heygen"`` explicitly. Never selected by
``auto`` cinema routing. Requires:
  - ``HEYGEN_API_KEY`` bound to ``api.heygen.com`` (secret_guard allow-list)
  - Interactive egress approval for that host
  - Cinema daily credit budget reservation (shared ledger)

Privacy Lock / ``offline_only`` must refuse before calling ``generate_avatar_clip``.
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

from cinema_api import CinemaApiError, _with_budget, budget_status
from secret_guard import (
    EgressApprovalRequired,
    assert_no_secrets_in_text,
    ensure_egress_approval,
    install_egress_guard,
    redact_secrets,
    signed_media_download_scope,
)

install_egress_guard()

HEYGEN_HOST = "api.heygen.com"
# v1/v2 sunset (2026-10-31). Live path is v3 Create Video + poll.
HEYGEN_BASE = f"https://{HEYGEN_HOST}/v3"
HEYGEN_ENV = "HEYGEN_API_KEY"
SUPPORTED_AVATAR_PROVIDERS = frozenset({"heygen"})
AVATAR_CREDITS_PER_SEC = 15
DEFAULT_POLL_TIMEOUT_SEC = 300.0
DEFAULT_POLL_INTERVAL_SEC = 4.0
MAX_SCRIPT_CHARS = 2000


class AvatarAdapterError(RuntimeError):
    """Fail-closed avatar adapter error."""


def avatar_status() -> dict[str, Any]:
    """Honest configuration status — never implies avatar is the default VO path."""
    keyed = bool(os.environ.get(HEYGEN_ENV, "").strip())
    return {
        "ok": True,
        "default": False,
        "honesty": "avatar adapters are opt-in only; cinema_stage VRM remains the offline default",
        "providers": {
            "heygen": {
                "configured": keyed,
                "env_var": HEYGEN_ENV,
                "host": HEYGEN_HOST,
                "credits_per_sec": AVATAR_CREDITS_PER_SEC,
            }
        },
        "budget": budget_status(),
    }


def estimate_avatar_credits(duration_sec: int) -> int:
    dur = int(duration_sec)
    if dur < 1 or dur > 120:
        raise AvatarAdapterError(f"duration_sec must be 1..120, got {duration_sec}")
    return AVATAR_CREDITS_PER_SEC * dur


def max_avatar_duration_for_budget(*, reserve_headroom: int = 0) -> int:
    """Largest duration_sec that fits remaining cinema daily credits (fail-closed honesty)."""
    st = budget_status()
    rem = st.get("remaining_credits")
    if rem is None:
        return 120
    available = max(0, int(rem) - int(reserve_headroom))
    if available < AVATAR_CREDITS_PER_SEC:
        return 0
    return min(120, available // AVATAR_CREDITS_PER_SEC)


def list_heygen_avatars(*, limit: int = 20) -> list[dict[str, Any]]:
    """GET /v3/avatars — requires key + egress grant. Returns redacted look summaries (full ids)."""
    api_key = _require_heygen_key()
    if ensure_egress_approval(HEYGEN_HOST) is None:
        raise AvatarAdapterError(
            f"egress APPROVE required for {HEYGEN_HOST}: "
            f"python scripts/egress_approve.py --host {HEYGEN_HOST}"
        )
    headers = {
        "X-Api-Key": api_key,
        "Accept": "application/json",
        "User-Agent": "DUP-Presenter/1.4",
    }
    parsed = _http_json("GET", f"{HEYGEN_BASE}/avatars", headers=headers)
    raw = parsed.get("data")
    if not isinstance(raw, list):
        raise AvatarAdapterError("HeyGen /v3/avatars returned unexpected shape")
    out: list[dict[str, Any]] = []
    for item in raw[: max(1, min(int(limit), 100))]:
        if not isinstance(item, dict):
            continue
        aid = str(item.get("id") or item.get("avatar_id") or "").strip()
        if not aid:
            continue
        out.append(
            {
                "avatar_id": aid,
                "name": str(item.get("name") or ""),
                "gender": str(item.get("gender") or ""),
                "default_voice_id": str(item.get("default_voice_id") or ""),
                "looks_count": item.get("looks_count"),
            }
        )
    return out


def _require_heygen_key() -> str:
    key = os.environ.get(HEYGEN_ENV, "").strip()
    if not key:
        raise AvatarAdapterError(f"{HEYGEN_ENV} is not set; refuse silent avatar fallback")
    return key


def _http_json(
    method: str,
    url: str,
    *,
    headers: dict[str, str],
    payload: dict[str, Any] | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    data = None
    hdrs = dict(headers)
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method.upper())
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")[:400]
        raise AvatarAdapterError(f"HTTP {exc.code} from {url}: {redact_secrets(body)}") from exc
    except EgressApprovalRequired:
        raise
    except OSError as exc:
        raise AvatarAdapterError(f"network error calling {url}: {exc}") from exc
    try:
        parsed = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise AvatarAdapterError(f"non-JSON response from {url}") from exc
    if not isinstance(parsed, dict):
        raise AvatarAdapterError(f"unexpected JSON shape from {url}")
    return parsed


def _download_https(url: str, out_path: Path) -> None:
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if not url.startswith("https://") or not host:
        raise AvatarAdapterError("avatar download URL must be https")
    req = urllib.request.Request(url, headers={"User-Agent": "DUP-Presenter/1.4"}, method="GET")
    try:
        # CDN hosts (CloudFront etc.) are outside the API allow-list; same scoped
        # exemption as Runway/cinema_api media pulls (GET, no auth header, no body).
        with signed_media_download_scope():
            with urllib.request.urlopen(req, timeout=120.0) as resp:
                data = resp.read()
    except EgressApprovalRequired:
        raise
    except OSError as exc:
        raise AvatarAdapterError(f"download failed: {exc}") from exc
    if len(data) < 10_000:
        raise AvatarAdapterError("downloaded avatar media too small")
    out_path.write_bytes(data)


def generate_avatar_clip(
    *,
    provider: str,
    script: str,
    avatar_id: str,
    out_path: Path,
    duration_sec: int = 10,
    voice_id: str = "",
    offline_only: bool = False,
    poll_timeout_sec: float = DEFAULT_POLL_TIMEOUT_SEC,
) -> dict[str, Any]:
    """Generate a talking-head MP4. Opt-in provider required; no synthetic fallback."""
    if offline_only:
        raise AvatarAdapterError("offline_only / Privacy Lock forbids avatar cloud egress")
    prov = str(provider or "").strip().lower()
    if prov not in SUPPORTED_AVATAR_PROVIDERS:
        raise AvatarAdapterError(
            f"unsupported avatar provider {provider!r}; supported: {sorted(SUPPORTED_AVATAR_PROVIDERS)}"
        )
    text = " ".join(str(script or "").split()).strip()
    if len(text) < 8:
        raise AvatarAdapterError("script must be at least 8 characters")
    if len(text) > MAX_SCRIPT_CHARS:
        raise AvatarAdapterError(f"script exceeds {MAX_SCRIPT_CHARS} characters")
    assert_no_secrets_in_text(text, context="avatar.script")
    aid = str(avatar_id or "").strip()
    if not (4 <= len(aid) <= 64):
        raise AvatarAdapterError("avatar_id length out of range")

    cost = estimate_avatar_credits(duration_sec)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if prov != "heygen":
        raise AvatarAdapterError(f"provider {prov!r} not implemented")

    api_key = _require_heygen_key()
    # Advisory pre-check (urllib egress guard still enforces). Receipt records whether a grant existed.
    approval = ensure_egress_approval(HEYGEN_HOST)
    if approval is None:
        raise AvatarAdapterError(
            f"egress APPROVE required for {HEYGEN_HOST}: "
            f"python scripts/egress_approve.py --host {HEYGEN_HOST}"
        )

    headers = {
        "X-Api-Key": api_key,
        "Accept": "application/json",
        "User-Agent": "DUP-Presenter/1.4",
    }
    # POST /v3/videos type=avatar (v2 /video/generate retired 2026-10-31).
    payload: dict[str, Any] = {
        "type": "avatar",
        "avatar_id": aid,
        "script": text,
        "aspect_ratio": "16:9",
        "resolution": "1080p",
    }
    if voice_id.strip():
        payload["voice_id"] = voice_id.strip()

    def _run() -> dict[str, Any]:
        created = _http_json("POST", f"{HEYGEN_BASE}/videos", headers=headers, payload=payload)
        data = created.get("data") if isinstance(created.get("data"), dict) else created
        video_id = str(data.get("video_id") or data.get("id") or "").strip()
        if not video_id:
            raise AvatarAdapterError(f"HeyGen did not return video_id: {redact_secrets(str(created)[:300])}")

        deadline = time.monotonic() + max(5.0, float(poll_timeout_sec))
        media_url = ""
        qid = urllib.parse.quote(video_id, safe="")
        while time.monotonic() < deadline:
            st = _http_json("GET", f"{HEYGEN_BASE}/videos/{qid}", headers=headers)
            body = st.get("data") if isinstance(st.get("data"), dict) else st
            status = str(body.get("status") or body.get("state") or "").lower()
            if status in {"completed", "done", "success"}:
                media_url = str(body.get("video_url") or body.get("url") or "").strip()
                break
            if status in {"failed", "error", "canceled", "cancelled"}:
                err = body.get("error") or body.get("failure_message") or status
                raise AvatarAdapterError(f"HeyGen video {video_id} failed: {err}")
            time.sleep(DEFAULT_POLL_INTERVAL_SEC)
        else:
            raise AvatarAdapterError(f"HeyGen video {video_id} timed out after {poll_timeout_sec:.0f}s")

        if not media_url.startswith("https://"):
            raise AvatarAdapterError("HeyGen completed without an HTTPS video_url")
        _download_https(media_url, out_path)
        if not out_path.is_file() or out_path.stat().st_size < 10_000:
            raise AvatarAdapterError(f"avatar output missing or too small: {out_path}")
        return {
            "ok": True,
            "provider": "heygen",
            "api": "v3",
            "avatar_id": aid,
            "video_id": video_id,
            "out_path": str(out_path),
            "credits": cost,
            "credits_are_estimates": True,
            "egress_approval_recorded": True,
            "ai_disclosure": "AI-generated talking avatar (HeyGen BYO); C2PA not embedded",
            "c2pa": "not_embedded",
            "default": False,
        }

    try:
        return _with_budget(cost, {"provider": "heygen", "kind": "avatar", "avatar_id": aid}, _run)
    except CinemaApiError as exc:
        raise AvatarAdapterError(str(exc)) from exc
