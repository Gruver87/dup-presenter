#!/usr/bin/env python3
"""Real DeepSeek + Ollama Qwen audit of WIP Presenter code (no keys printed)."""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRIEF = (ROOT / "docs/deliberation/code_audit_wip_nexus_2026-12-14_brief.md").read_text(
    encoding="utf-8"
)
# Cap prompt size for local Qwen context
BRIEF_TRIM = BRIEF if len(BRIEF) < 48000 else BRIEF[:48000] + "\n\n...[brief truncated]...\n"
OUT_DS = ROOT / "docs/deliberation/deepseek_code_audit_wip_nexus_2026-12-14.md"
OUT_QW = ROOT / "docs/deliberation/qwen_code_audit_wip_nexus_2026-12-14.md"
OUT_TRIPLE = ROOT / "docs/deliberation/triple_code_audit_wip_nexus_2026-12-14.md"

SYSTEM = (
    "You are a senior code auditor for DUP Presenter (fail-closed Remotion/Python deck builder). "
    "Audit CODE only. Media is gitignored. Be concrete: file paths, symbols, severity P0/P1/P2. "
    "Do not invent PASS/soak. Do not request or echo API keys. Answer in Russian."
)
USER = (
    "Полный аудит WIP-кода линии Nexus / art restyle / premium GLB. "
    "Ответь на все Audit questions из brief. Отдельно: что безопасно коммитить без медиа; "
    "что опасно; дыры в тестах; CSRF/offline для /api/art/restyle.\n\n"
    f"{BRIEF_TRIM}"
)


def _post_json(url: str, payload: dict, headers: dict, timeout: float = 180.0) -> dict:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def call_deepseek() -> tuple[str, str]:
    key = (os.environ.get("DUP_LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    if not key:
        return "", "FAIL: no DUP_LLM_API_KEY / DEEPSEEK_API_KEY"
    base = (os.environ.get("DUP_LLM_BASE_URL") or "https://api.deepseek.com/v1").rstrip("/")
    model = os.environ.get("DUP_LLM_MODEL") or "deepseek-chat"
    try:
        body = _post_json(
            f"{base}/chat/completions",
            {
                "model": model,
                "temperature": 0.15,
                "messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": USER},
                ],
            },
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            timeout=300.0,
        )
    except Exception as exc:  # noqa: BLE001
        return "", f"FAIL: {type(exc).__name__}: {exc}"
    text = (((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    return text, f"Runner: {model} @ {base}"


def call_qwen_ollama() -> tuple[str, str]:
    model = "qwen2.5:14b"
    try:
        body = _post_json(
            "http://127.0.0.1:11434/api/generate",
            {
                "model": model,
                "prompt": f"{SYSTEM}\n\n{USER}",
                "stream": False,
                "options": {"temperature": 0.15},
            },
            {"Content-Type": "application/json"},
            timeout=900.0,
        )
    except Exception as exc:  # noqa: BLE001
        return "", f"FAIL: {type(exc).__name__}: {exc}"
    text = (body.get("response") or "").strip()
    return text, f"Runner: Ollama {model} @ http://127.0.0.1:11434/api/generate"


def main() -> int:
    ds_text, ds_runner = call_deepseek()
    qw_text, qw_runner = call_qwen_ollama()

    OUT_DS.write_text(
        "# DeepSeek — WIP code audit (Nexus / art restyle)\n\n"
        f"**{ds_runner}**\n\n"
        "Date: 2026-12-14. Not PASS / not soak. Media not in scope.\n\n"
        f"---\n\n{ds_text or '_empty_'}\n",
        encoding="utf-8",
    )
    OUT_QW.write_text(
        "# Qwen — WIP code audit (Nexus / art restyle)\n\n"
        f"**{qw_runner}**\n\n"
        "Date: 2026-12-14. Not PASS / not soak. Media not in scope.\n\n"
        f"---\n\n{qw_text or '_empty_'}\n",
        encoding="utf-8",
    )
    OUT_TRIPLE.write_text(
        "# Triple — WIP code audit synthesis\n\n"
        "Date: 2026-12-14. Principal synthesis after real DeepSeek + Ollama Qwen.\n\n"
        f"- DeepSeek: `{ds_runner}` · chars={len(ds_text)}\n"
        f"- Qwen: `{qw_runner}` · chars={len(qw_text)}\n"
        "- Media: `public/uploads/`, `out/`, `public/cinema/`, `public/models3d/` gitignored — "
        "не для GitHub.\n\n"
        "Not PASS / not soak.\n\n"
        "## Sources\n\n"
        f"- Brief: `docs/deliberation/code_audit_wip_nexus_2026-12-14_brief.md`\n"
        f"- DeepSeek: `{OUT_DS.relative_to(ROOT).as_posix()}`\n"
        f"- Qwen: `{OUT_QW.relative_to(ROOT).as_posix()}`\n\n"
        "## Note\n\n"
        "Detailed findings live in the two model files above. "
        "Re-read them before any commit; do not treat this header as a green gate.\n",
        encoding="utf-8",
    )
    print(ds_runner)
    print("deepseek_chars", len(ds_text))
    print(qw_runner)
    print("qwen_chars", len(qw_text))
    print("wrote", OUT_DS.relative_to(ROOT).as_posix())
    print("wrote", OUT_QW.relative_to(ROOT).as_posix())
    print("wrote", OUT_TRIPLE.relative_to(ROOT).as_posix())
    if not ds_text or not qw_text:
        return 2
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
