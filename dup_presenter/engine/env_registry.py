"""Registry of every environment variable DUP Presenter reads, with a fail-closed checker.

Each entry records what the code does with the value, so the check reports what will really happen:
  - ``refuse``: the code raises on a bad value (the feature stops with an error);
  - ``ignore``: the code silently falls back to its default (the setting has no effect).

Reports carry names, set/unset state and the problem only. Values are never included, not even
for non-secret settings, so a report can be pasted into a chat or issue as is.

Stdlib only: ``console_server`` runs the check before importing modules that parse env at import
time (``idea_engine`` reads ``DUP_IDEA_TIMEOUT_SEC`` on import).

CLI: ``python scripts/env_registry.py [--json] [--all]``; exit code 1 when any error is found.
"""

from __future__ import annotations

import difflib
import ipaddress
import json
import os
import re
import sys
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

KINDS = ("secret", "url", "number", "int", "credits", "flag", "choice", "csv_choice", "domains", "host",
         "file", "dir", "path", "path_list", "text", "system")


@dataclass(frozen=True)
class EnvVar:
    name: str
    kind: str
    group: str
    purpose: str
    on_invalid: str = "refuse"
    choices: tuple[str, ...] = ()
    lo: float | None = None
    hi: float | None = None
    flag_on: frozenset[str] = field(default_factory=frozenset)
    flag_off: frozenset[str] = field(default_factory=frozenset)
    flag_other: str = "off"
    case_insensitive: bool = True


def _secret(name: str, group: str, purpose: str) -> EnvVar:
    return EnvVar(name, "secret", group, purpose)


def _flag(name: str, group: str, purpose: str, on: set[str], off: set[str], other: str = "off",
          case_insensitive: bool = True) -> EnvVar:
    return EnvVar(name, "flag", group, purpose, on_invalid="ignore", flag_on=frozenset(on), flag_off=frozenset(off),
                  flag_other=other, case_insensitive=case_insensitive)


_TRUTHY = {"1", "true", "yes"}
_FALSY = {"0", "false", "no"}

REGISTRY: tuple[EnvVar, ...] = (
    # LLM
    _secret("DUP_LLM_API_KEY", "llm", "Cloud LLM key (OpenAI-compatible endpoint, DeepSeek by default)"),
    _secret("DEEPSEEK_API_KEY", "llm", "DeepSeek key (fallback name for DUP_LLM_API_KEY)"),
    _secret("OPENAI_API_KEY", "llm", "OpenAI key: LLM fallback, OpenAI TTS and image providers"),
    _secret("LLM_API_KEY", "llm", "Key for translate_deck cloud mode"),
    _secret("DASHSCOPE_API_KEY", "llm", "Alibaba DashScope (Qwen) key, bound to DashScope hosts by the egress guard"),
    EnvVar("DUP_LLM_BASE_URL", "url", "llm", "OpenAI-compatible base URL (https; http only for loopback)"),
    EnvVar("DEEPSEEK_BASE_URL", "url", "llm", "DeepSeek base URL (fallback name for DUP_LLM_BASE_URL)"),
    EnvVar("DUP_LLM_MODEL", "text", "llm", "Cloud model id"),
    EnvVar("DEEPSEEK_MODEL", "text", "llm", "DeepSeek model id (fallback name for DUP_LLM_MODEL)"),
    EnvVar("OLLAMA_HOST", "url", "llm", "Local Ollama base URL (default http://127.0.0.1:11434)"),
    EnvVar("OLLAMA_MODEL", "text", "llm", "Ollama model for translate_deck"),
    EnvVar("DUP_IDEA_MODEL", "text", "llm", "Ollama model for the Idea Engine (default dup-presenter)"),
    EnvVar("OPENAI_BASE_URL", "url", "llm", "OpenAI-compatible base URL for OPENAI_API_KEY (Qwen token-plan or api.openai.com)"),
    EnvVar("OPENAI_MODEL", "text", "llm", "Model id for the OPENAI_API_KEY endpoint"),
    EnvVar("DASHSCOPE_BASE_URL", "url", "llm", "Optional DashScope-compatible base URL override"),
    EnvVar("DASHSCOPE_MODEL", "text", "llm", "Optional DashScope model id"),
    EnvVar("DUP_IDEA_TIMEOUT_SEC", "number", "llm", "Idea Engine LLM timeout, seconds (1..3600, default 300)", lo=1, hi=3600),
    EnvVar("MULTI_AGENT_MODELS", "csv_choice", "llm", "Comma list of providers for --multi-agent",
           choices=("deepseek", "openai", "ollama")),
    EnvVar("MULTI_AGENT_JUDGE", "choice", "llm", "Judge provider for --multi-agent", choices=("deepseek", "openai", "ollama")),
    # Research and search
    _secret("SERPER_API_KEY", "search", "Serper web search key"),
    _secret("BRAVE_API_KEY", "search", "Brave web search key"),
    _secret("GH_TOKEN", "search", "GitHub token for the research agent (fallback name GITHUB_TOKEN)"),
    _secret("GITHUB_TOKEN", "search", "GitHub token for the research agent"),
    _secret("SMITHSONIAN_API_KEY", "search", "Smithsonian Open Access key (archive search)"),
    # Stock media
    _secret("PEXELS_API_KEY", "media", "Pexels stock key"),
    _secret("PIXABAY_API_KEY", "media", "Pixabay stock key"),
    _secret("COVERR_API_KEY", "media", "Coverr stock video key"),
    _secret("UNSPLASH_API_KEY", "media", "Unsplash stock key"),
    _secret("FREESOUND_API_KEY", "media", "Freesound music/SFX key"),
    # Image, 3D, video and avatar providers
    _secret("FAL_KEY", "providers", "fal.ai key (image edit, compose, video)"),
    _secret("POLLINATIONS_API_KEY", "providers", "Pollinations key"),
    _secret("POLLINATIONS_KEY", "providers", "Pollinations key (alternate name)"),
    _secret("HF_TOKEN", "providers", "Hugging Face token"),
    _secret("HUGGINGFACE_HUB_TOKEN", "providers", "Hugging Face token (alternate name)"),
    _secret("HUGGINGFACE_TOKEN", "providers", "Hugging Face token (alternate name)"),
    _secret("HUGGING_FACE_HUB_TOKEN", "providers", "Hugging Face token read by the GPU worker"),
    _secret("TRIPO_API_KEY", "providers", "Tripo image-to-3D key"),
    _secret("RUNWAYML_API_SECRET", "providers", "Runway video key"),
    _secret("KLING_API_KEY", "providers", "Kling video key"),
    _secret("LUMA_API_KEY", "providers", "Luma video key"),
    _secret("VEO_API_KEY", "providers", "Veo video key"),
    _secret("HEYGEN_API_KEY", "providers", "HeyGen avatar key"),
    EnvVar("HEYGEN_AVATAR_ID", "text", "providers", "HeyGen avatar id for the phase-2 lab"),
    EnvVar("HEYGEN_VOICE_ID", "text", "providers", "HeyGen voice id for the phase-2 lab"),
    EnvVar("DUP_CINEMA_DAILY_CREDITS", "credits", "providers",
           "Daily paid-cinema credit cap: integer >= 0, -1 or 'unlimited' (default 150)"),
    # Voice
    _secret("ELEVENLABS_API_KEY", "voice", "ElevenLabs TTS/SFX key"),
    EnvVar("DUP_ELEVENLABS_MODEL", "text", "voice", "ElevenLabs model id"),
    EnvVar("DUP_OPENAI_TTS_MODEL", "text", "voice", "OpenAI TTS model id"),
    EnvVar("DUP_LOCAL_TTS_URL", "url", "voice", "Local OpenAI-compatible TTS server URL"),
    EnvVar("DUP_LOCAL_TTS_MODEL", "text", "voice", "Model name for the local TTS server"),
    EnvVar("DUP_QWEN3_MODEL_DIR", "dir", "voice", "Local Qwen3-TTS weights directory"),
    _flag("DUP_NO_TTS_CACHE", "voice", "Disable the TTS cache", on={"1", "true", "yes"}, off=set(), case_insensitive=False),
    # Render
    EnvVar("DUP_HW_ACCEL", "choice", "render", "Video encoder: auto, qsv (Intel QuickSync) or cpu", on_invalid="ignore",
           choices=("auto", "qsv", "cpu")),
    EnvVar("DUP_REMOTION_GL", "choice", "render", "Remotion GL backend override",
           choices=("angle", "egl", "swangle", "swiftshader", "vulkan", "angle-egl"), case_insensitive=False),
    EnvVar("DUP_REMOTION_CONCURRENCY", "int", "render", "Remotion render concurrency override (>= 1)", on_invalid="ignore", lo=1),
    _flag("DUP_REMOTION_CACHE", "render", "Remotion bundler cache; 0 disables (the render farm sets it)",
          on=set(), off={"0"}, other="on", case_insensitive=False),
    EnvVar("DUP_BLENDER_BIN", "file", "render", "Blender executable"),
    EnvVar("DUP_REALESRGAN_BIN", "file", "render", "realesrgan-ncnn-vulkan executable"),
    EnvVar("DUP_COMFYUI_URL", "url", "render", "ComfyUI base URL (default http://127.0.0.1:8188)"),
    EnvVar("DUP_RENDER_FARM_DB", "path", "render", "Render farm SQLite path"),
    # Console, MCP and workspace
    EnvVar("DUP_CONSOLE_BIND", "host", "console", "Console bind address (default 127.0.0.1)"),
    _flag("DUP_CONSOLE_ALLOW_LAN", "console", "Allow a non-loopback console bind", on=_TRUTHY, off=_FALSY),
    _secret("DUP_MCP_HTTP_TOKEN", "console", "Bearer token required for a non-loopback MCP HTTP bind"),
    EnvVar("DUP_PRESENTER_HOME", "dir", "console", "dup-presenter git checkout used by the CLI"),
    EnvVar("DUP_WORKSPACE_ROOTS", "path_list", "console", "Extra workspace roots (os.pathsep-separated)"),
    EnvVar("DUP_PROJECT_BROWSE_ROOTS", "path_list", "console", "Project browse roots (os.pathsep-separated)"),
    # Egress guard
    EnvVar("DUP_ALLOWED_DOMAINS", "domains", "egress", "Extra hosts allowed for keyed/data requests (comma list)"),
    _flag("DUP_OPEN_READ", "egress", "Anonymous read-only browsing (default on; 0 = allow-list only)",
          on=_TRUTHY, off={"0", "false", "False", "no"}, other="on", case_insensitive=False),
    _flag("DUP_SPACE_USE_HF_TOKEN", "egress", "Send HF_TOKEN to the official Space queue (exactly 1 enables)",
          on={"1"}, off={"0"}, case_insensitive=False),
    # GPU worker
    EnvVar("DUP_WORKER_URL", "url", "worker", "Remote GPU worker URL (its host is the only target for DUP_WORKER_TOKEN)"),
    _secret("DUP_WORKER_TOKEN", "worker", "Token for the remote GPU worker"),
    _secret("WORKER_TOKEN", "worker", "Token the GPU worker server requires"),
    _flag("WORKER_ALLOW_CPU", "worker", "Let the GPU worker report ready without CUDA (exactly 1 enables)",
          on={"1"}, off={"0"}, case_insensitive=False),
    EnvVar("WORKER_WEIGHTS", "path", "worker", "GPU worker weights cache directory"),
    EnvVar("TRIPOSR_DIR", "path", "worker", "TripoSR checkout on the GPU worker"),
    EnvVar("ATTN_BACKEND", "text", "worker", "TRELLIS dense attention backend on the GPU worker (default flash_attn or xformers)"),
    EnvVar("SPARSE_ATTN_BACKEND", "text", "worker", "TRELLIS sparse attention backend on the GPU worker (flash_attn or xformers)"),
    EnvVar("SPCONV_ALGO", "text", "worker", "TRELLIS spconv algorithm on the GPU worker (default native)"),
    # TikTok
    _secret("TIKTOK_CLIENT_KEY", "tiktok", "TikTok app client key"),
    _secret("TIKTOK_CLIENT_SECRET", "tiktok", "TikTok app client secret"),
    _secret("TIKTOK_ACCESS_TOKEN", "tiktok", "TikTok OAuth access token"),
    _secret("TIKTOK_REFRESH_TOKEN", "tiktok", "TikTok OAuth refresh token"),
    EnvVar("TIKTOK_PRIVACY_LEVEL", "choice", "tiktok", "TikTok post privacy (default SELF_ONLY)",
           choices=("SELF_ONLY", "MUTUAL_FOLLOW_FRIENDS", "FOLLOWER_OF_CREATOR", "PUBLIC_TO_EVERYONE"), case_insensitive=False),
    # OS-provided
    EnvVar("LOCALAPPDATA", "system", "system", "Windows per-user data directory"),
    EnvVar("XDG_DATA_HOME", "system", "system", "XDG data directory (Linux/macOS)"),
    EnvVar("PYTHONIOENCODING", "system", "system", "Python stdio encoding"),
    EnvVar("PLAYWRIGHT_BROWSERS_PATH", "dir", "system", "Playwright browser cache used by the console env doctor", on_invalid="ignore"),
    EnvVar("LD_LIBRARY_PATH", "path_list", "system", "Linux library search path used by the Colab trainer to expose CUDA libs", on_invalid="ignore"),
)

BY_NAME: dict[str, EnvVar] = {v.name: v for v in REGISTRY}

_PLACEHOLDER_RE = re.compile(r"^(?:<.*>|your[_\- ].*|x{3,}|\*{3,}|changeme|replace[_\- ]?me|todo|none|null|test_placeholder_not_a_key)$", re.I)
_DOMAIN_RE = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _issue(var: EnvVar, problem: str, severity: str | None = None) -> dict[str, str]:
    sev = severity or ("error" if var.on_invalid == "refuse" else "warning")
    effect = "the feature will stop with an error" if sev == "error" else "the code ignores it and uses its default"
    return {"name": var.name, "group": var.group, "severity": sev, "problem": problem, "effect": effect}


def _norm(var: EnvVar, value: str) -> str:
    return value.lower() if var.case_insensitive else value


def _check_url(var: EnvVar, raw: str) -> str | None:
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return "not an http(s) URL with a host"
    if parsed.scheme == "http" and parsed.hostname.lower() not in _LOOPBACK_HOSTS and var.group == "llm" and var.name != "OLLAMA_HOST":
        return "plain http is refused for a non-loopback LLM endpoint; use https"
    return None


def _check_value(var: EnvVar, raw: str) -> list[dict[str, str]]:
    value = raw.strip()
    kind = var.kind
    if kind == "system":
        return []
    if kind == "secret":
        out = []
        if value != raw:
            out.append(_issue(var, "leading or trailing whitespace", "warning"))
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            out.append(_issue(var, "value is wrapped in quotes; the quotes become part of the key", "error"))
        elif re.search(r"\s", value):
            out.append(_issue(var, "whitespace inside the value", "error"))
        if _PLACEHOLDER_RE.match(value.strip("\"'")):
            out.append(_issue(var, "looks like a placeholder, not a real key", "error"))
        return out
    if kind == "url":
        problem = _check_url(var, value)
        return [_issue(var, problem)] if problem else []
    if kind in {"number", "int"}:
        try:
            num = float(value) if kind == "number" else int(value)
        except ValueError:
            return [_issue(var, f"not {'a number' if kind == 'number' else 'an integer'}")]
        if (var.lo is not None and num < var.lo) or (var.hi is not None and num > var.hi):
            bounds = f"[{var.lo:g}, {var.hi:g}]" if var.hi is not None else f">= {var.lo:g}"
            return [_issue(var, f"out of range {bounds}")]
        return []
    if kind == "credits":
        if value.lower() in {"unlimited", "none", "inf"}:
            return []
        try:
            num = int(value)
        except ValueError:
            return [_issue(var, "must be an integer, -1 or 'unlimited'")]
        return [_issue(var, "negative values other than -1 are refused")] if num < -1 else []
    if kind == "flag":
        probe = _norm(var, value)
        if probe in var.flag_on or probe in var.flag_off:
            return []
        accepted = sorted(var.flag_on | var.flag_off)
        return [_issue(var, f"unrecognised flag value; accepted: {accepted}; this value is treated as {var.flag_other}", "warning")]
    if kind == "choice":
        allowed = {_norm(var, c) for c in var.choices}
        return [] if _norm(var, value) in allowed else [_issue(var, f"not one of {list(var.choices)}")]
    if kind == "csv_choice":
        items = [p.strip().lower() for p in value.split(",") if p.strip()]
        bad = [p for p in items if p not in var.choices]
        if not items:
            return [_issue(var, "empty list")]
        return [_issue(var, f"unknown item(s) {bad}; allowed: {list(var.choices)}")] if bad else []
    if kind == "domains":
        items = [d.strip().lower().rstrip(".") for d in value.split(",") if d.strip()]
        bad = [d for d in items if not _DOMAIN_RE.match(d)]
        return [_issue(var, f"{len(bad)} entr(y/ies) are not bare host names (no scheme, path or port)", "warning")] if bad else []
    if kind == "host":
        if value.lower() == "localhost":
            return []
        try:
            ipaddress.ip_address(value)
        except ValueError:
            return [_issue(var, "not an IP address or 'localhost'")]
        return []
    if kind == "file":
        return [] if Path(value).expanduser().is_file() else [_issue(var, "file does not exist")]
    if kind == "dir":
        return [] if Path(value).expanduser().is_dir() else [_issue(var, "directory does not exist")]
    if kind == "path_list":
        missing = [p for p in value.split(os.pathsep) if p.strip() and not Path(p.strip()).expanduser().is_dir()]
        return [_issue(var, f"{len(missing)} listed director(y/ies) do not exist", "warning")] if missing else []
    return []


def _cross_checks(env: Mapping[str, str]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    bind = (env.get("DUP_CONSOLE_BIND") or "").strip()
    lan = (env.get("DUP_CONSOLE_ALLOW_LAN") or "").strip().lower() in _TRUTHY
    if bind and bind.lower() not in _LOOPBACK_HOSTS and not lan:
        out.append(_issue(BY_NAME["DUP_CONSOLE_BIND"], "non-loopback bind without DUP_CONSOLE_ALLOW_LAN=1 (or --allow-lan)"))
    if (env.get("DUP_SPACE_USE_HF_TOKEN") or "").strip() == "1" and not any(
        (env.get(n) or "").strip() for n in ("HF_TOKEN", "HUGGINGFACE_HUB_TOKEN")
    ):
        out.append(_issue(BY_NAME["DUP_SPACE_USE_HF_TOKEN"], "enabled but no HF_TOKEN is set", "warning"))
    if (env.get("DUP_WORKER_TOKEN") or "").strip() and not (env.get("DUP_WORKER_URL") or "").strip():
        out.append(_issue(BY_NAME["DUP_WORKER_TOKEN"], "token set without DUP_WORKER_URL; it is never sent anywhere", "warning"))
    return out


def _unknown_names(env: Mapping[str, str]) -> list[dict[str, str]]:
    out = []
    for name in sorted(env):
        if name.startswith("DUP_") and name not in BY_NAME:
            close = difflib.get_close_matches(name, list(BY_NAME), n=1, cutoff=0.8)
            hint = f"; did you mean {close[0]}?" if close else ""
            out.append({"name": name, "group": "unknown", "severity": "warning",
                        "problem": f"not a DUP Presenter setting{hint}", "effect": "nothing reads it"})
    return out


def check_environment(env: Mapping[str, str] | None = None) -> dict:
    """Validate every set variable. The report holds names, states and problems — never values."""
    env = os.environ if env is None else env
    issues: list[dict[str, str]] = []
    entries = []
    for var in REGISTRY:
        raw = env.get(var.name)
        is_set = raw is not None and raw.strip() != ""
        entries.append({"name": var.name, "group": var.group, "kind": var.kind, "set": is_set, "purpose": var.purpose})
        if is_set:
            issues.extend(_check_value(var, raw))
    issues.extend(_cross_checks(env))
    issues.extend(_unknown_names(env))
    errors = sum(1 for i in issues if i["severity"] == "error")
    return {
        "ok": errors == 0,
        "errors": errors,
        "warnings": len(issues) - errors,
        "registered": len(REGISTRY),
        "set": sum(1 for e in entries if e["set"]),
        "issues": issues,
        "vars": entries,
        "note": "Names and states only; values are never reported.",
    }


def format_report(report: dict, show_all: bool = False) -> str:
    lines = [f"env check: {report['set']}/{report['registered']} registered variables set, "
             f"{report['errors']} error(s), {report['warnings']} warning(s)"]
    for i in report["issues"]:
        lines.append(f"  [{i['severity']}] {i['name']}: {i['problem']} -> {i['effect']}")
    if show_all:
        group = None
        for e in report["vars"]:
            if e["group"] != group:
                group = e["group"]
                lines.append(f"  -- {group}")
            lines.append(f"    {'set  ' if e['set'] else 'unset'} {e['name']:28} {e['purpose']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    report = check_environment()
    if "--json" in args:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report, show_all="--all" in args))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
