#!/usr/bin/env python3
"""Real DeepSeek + Ollama Qwen audit of Presenter console dashboard (folder picker + UX)."""
from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "deliberation"
PROMPT = (OUT / "console-dashboard-audit-prompt.md").read_text(encoding="utf-8")
# Attach critical snippets
SNIPS = []
for rel in (
    "scripts/pick_folder.ps1",
    "scripts/console_static/console_app.js",
):
    p = ROOT / rel
    text = p.read_text(encoding="utf-8", errors="replace")
    if rel.endswith("console_app.js"):
        # pickBtn region only
        lines = text.splitlines()
        chunk = "\n".join(lines[390:430])
        SNIPS.append(f"### {rel} (pickBtn)\n```\n{chunk}\n```")
    else:
        SNIPS.append(f"### {rel}\n```\n{text}\n```")
USER = PROMPT + "\n\n## Code excerpts\n\n" + "\n\n".join(SNIPS)


def deepseek(prompt: str) -> str:
    key = os.environ.get("DUP_LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise SystemExit("DUP_LLM_API_KEY missing")
    body = json.dumps(
        {
            "model": "deepseek-chat",
            "temperature": 0.2,
            "messages": [
                {"role": "system", "content": "You are a senior UI/UX + Windows webview auditor. Output structured markdown."},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode()
    req = urllib.request.Request(
        "https://api.deepseek.com/v1/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode())
    return data["choices"][0]["message"]["content"]


def qwen(prompt: str) -> str:
    body = json.dumps(
        {
            "model": "qwen2.5:14b",
            "stream": False,
            "options": {"temperature": 0.2, "num_predict": 4096},
            "messages": [
                {"role": "system", "content": "You are a senior UI/UX + Windows webview auditor. Output structured markdown."},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode()
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/chat",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=900) as resp:
        data = json.loads(resp.read().decode())
    return data["message"]["content"]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    runners = OUT / "console-dashboard-RUNNERS.md"
    runners.write_text("", encoding="utf-8")

    print("DeepSeek…", flush=True)
    ds = deepseek(USER)
    (OUT / "console-dashboard-deepseek.md").write_text(ds, encoding="utf-8")
    runners.write_text("Runner: deepseek-chat @ api.deepseek.com — OK\n", encoding="utf-8")
    print(f"DeepSeek chars={len(ds)}", flush=True)

    print("Qwen Ollama…", flush=True)
    try:
        qw = qwen(USER)
        (OUT / "console-dashboard-qwen.md").write_text(qw, encoding="utf-8")
        with runners.open("a", encoding="utf-8") as f:
            f.write("Runner: Ollama qwen2.5:14b — OK\n")
        print(f"Qwen chars={len(qw)}", flush=True)
    except Exception as exc:  # noqa: BLE001
        with runners.open("a", encoding="utf-8") as f:
            f.write(f"Runner: Ollama qwen2.5:14b — FAIL {type(exc).__name__}\n")
        print(f"Qwen FAIL: {exc}", flush=True)
        raise


if __name__ == "__main__":
    main()
