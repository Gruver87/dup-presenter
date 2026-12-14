#!/usr/bin/env python3
"""Run DeepSeek + Ollama Qwen deliberation for Nexus free stack (no keys printed)."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRIEF = (ROOT / "docs/deliberation/nexus_free_stack_brief_2026-12-14.md").read_text(encoding="utf-8")
OUT_DS = ROOT / "docs/deliberation/deepseek_nexus_free_stack_2026-12-14.md"
OUT_QW = ROOT / "docs/deliberation/qwen_nexus_free_stack_2026-12-14.md"

SYSTEM = (
    "You are a senior technical auditor for DUP Presenter. Be concrete, cite repo URLs, "
    "estimate disk/RAM/time, reject ZeroGPU-quota traps and invented PASS/soak. Answer in Russian. "
    "Rank options for chrome-cage + purple neon director-cut plates on a laptop without discrete GPU."
)
USER = (
    "Прочитай brief и ответь на 5 вопросов в конце. Дай топ-5 с ранжированием, минимальный install path, "
    "depth+ControlNet да/нет, что отвергнуть, следующий эксперимент для art_restyler.\n\n"
    f"{BRIEF}"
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
                "temperature": 0.2,
                "messages": [
                    {"role": "system", "content": SYSTEM},
                    {"role": "user", "content": USER},
                ],
            },
            {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            timeout=240.0,
        )
    except Exception as exc:  # noqa: BLE001
        return "", f"FAIL: {type(exc).__name__}: {exc}"
    text = (((body.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
    runner = f"Runner: {model} @ {base}"
    return text, runner


def call_qwen_ollama() -> tuple[str, str]:
    model = "qwen2.5:14b"
    try:
        body = _post_json(
            "http://127.0.0.1:11434/api/generate",
            {"model": model, "prompt": f"{SYSTEM}\n\n{USER}", "stream": False},
            {"Content-Type": "application/json"},
            timeout=600.0,
        )
    except Exception as exc:  # noqa: BLE001
        return "", f"FAIL: {type(exc).__name__}: {exc}"
    text = (body.get("response") or "").strip()
    runner = f"Runner: Ollama {model} @ http://127.0.0.1:11434/api/generate"
    return text, runner


def main() -> int:
    ds_text, ds_runner = call_deepseek()
    qw_text, qw_runner = call_qwen_ollama()

    OUT_DS.write_text(
        f"# DeepSeek — Nexus free stack scan\n\n"
        f"**{ds_runner}**\n\n"
        f"Date: 2026-12-14. Not PASS / not soak.\n\n"
        f"---\n\n{ds_text or '_empty_'}\n",
        encoding="utf-8",
    )
    OUT_QW.write_text(
        f"# Qwen — Nexus free stack scan\n\n"
        f"**{qw_runner}**\n\n"
        f"Date: 2026-12-14. Not PASS / not soak.\n\n"
        f"---\n\n{qw_text or '_empty_'}\n",
        encoding="utf-8",
    )
    print(ds_runner)
    print("deepseek_chars", len(ds_text))
    print(qw_runner)
    print("qwen_chars", len(qw_text))
    print("wrote", OUT_DS.relative_to(ROOT).as_posix())
    print("wrote", OUT_QW.relative_to(ROOT).as_posix())
    if not ds_text or not qw_text:
        return 2
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130) from None
