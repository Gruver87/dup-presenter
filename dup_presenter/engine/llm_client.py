"""One OpenAI-compatible chat-completions call shared by every cloud LLM user in the project.

The request goes through ``urllib.request.urlopen`` looked up at call time, so the egress guard
(secret_guard) wraps it: its refusals (SecretLeakError and subclasses) pass through unchanged.
Everything else that can go wrong is raised as LLMError with a ``kind`` the caller maps to its own
error type. Error messages never contain the API key or the response body.

Configuration (which key, base URL and model) stays with the callers; see cloud_llm.py.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
KINDS = ("config", "http", "network", "invalid_json", "no_choices")


class LLMError(RuntimeError):
    """A chat-completions call failed. ``kind`` is one of KINDS; ``status`` is set for kind "http"."""

    def __init__(self, kind: str, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.kind = kind
        self.status = status


@dataclass(frozen=True)
class ChatResult:
    content: str
    finish_reason: str | None
    model: str
    raw: dict[str, Any] = field(repr=False)


def check_base_url(base_url: str) -> str:
    """Return the base URL without a trailing slash; the key may only travel over TLS (or to loopback)."""
    base = (base_url or "").strip().rstrip("/")
    parsed = urlparse(base)
    if parsed.scheme == "https" and parsed.hostname:
        return base
    if parsed.scheme == "http" and (parsed.hostname or "") in LOOPBACK_HOSTS:
        return base
    raise LLMError("config", "LLM base URL must start with https:// (plain http only for 127.0.0.1/localhost)")


def chat_completion(
    *,
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, Any]],
    timeout: float,
    temperature: float | None = None,
    max_tokens: int | None = None,
    json_object: bool = False,
    user_agent: str | None = None,
) -> ChatResult:
    """POST ``{base_url}/chat/completions`` and return the first choice."""
    if not api_key:
        raise LLMError("config", "LLM API key is not set")
    base = check_base_url(base_url)
    payload: dict[str, Any] = {"model": model, "messages": messages}
    if temperature is not None:
        payload["temperature"] = temperature
    if max_tokens is not None:
        payload["max_tokens"] = max_tokens
    if json_object:
        payload["response_format"] = {"type": "json_object"}
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    if user_agent:
        headers["User-Agent"] = user_agent
    req = urllib.request.Request(
        f"{base}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read()
    except urllib.error.HTTPError as exc:
        raise LLMError("http", f"HTTP {exc.code}", status=exc.code) from None
    except urllib.error.URLError as exc:
        raise LLMError("network", "unreachable: " + str(exc.reason).replace(api_key, "***")) from None
    except (TimeoutError, OSError) as exc:
        raise LLMError("network", f"network error ({type(exc).__name__})") from None
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except ValueError:
        raise LLMError("invalid_json", "response body is not JSON") from None
    choices = data.get("choices") if isinstance(data, dict) else None
    if not choices or not isinstance(choices, list) or not isinstance(choices[0], dict):
        raise LLMError("no_choices", "response has no choices")
    message = choices[0].get("message") or {}
    content = message.get("content") if isinstance(message, dict) else None
    return ChatResult(
        content=str(content or ""),
        finish_reason=choices[0].get("finish_reason"),
        model=str(data.get("model") or model),
        raw=data,
    )


def strip_code_fences(text: str) -> str:
    """Remove a single surrounding ```lang ... ``` fence that some models add around JSON."""
    t = (text or "").strip()
    if not t.startswith("```"):
        return t
    t = t.split("\n", 1)[1] if "\n" in t else ""
    t = t.rsplit("```", 1)[0].strip()
    if t.lower().startswith("json"):
        t = t[4:].strip()
    return t
