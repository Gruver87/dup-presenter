#!/usr/bin/env python3
"""DeepSeek + Qwen Max (DashScope) audit for Presenter Image Studio upgrade."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "deliberation"
PROMPT = """You advise DUP Presenter console upgrade: Image Studio (not video-only).

Goal: user uploads existing dashboard screenshot OR picks stock from internet (when Internet ON),
restyles to brand look (ComfyUI local / Pollinations cloud), preview before/after, save to public/uploads,
optionally feed into deck as broll_cinematic plate. Fail-closed when Internet OFF (no silent cloud).

Existing pieces: /api/art/restyle (comfyui|pollinations|hf_space), /api/broll/search (pexels|pixabay),
Internet sidebar toggle, art_restyler STYLE_PRESETS, Origin/Host guard.

Return markdown:
1) Top-project patterns (Canva/Figma/Midjourney-lite UX) mapped to Presenter
2) Minimal P0 API+UI checklist to ship this week
3) Security: URL import allowlist, size limits, offline_only
4) What NOT to promise (full Photoshop)
Keep concrete. No PASS claims.
"""


def deepseek(prompt: str) -> str:
    key = os.environ["DUP_LLM_API_KEY"]
    body = json.dumps(
        {
            "model": "deepseek-chat",
            "temperature": 0.25,
            "messages": [
                {"role": "system", "content": "Senior product+security engineer. Markdown only."},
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
        return json.loads(resp.read().decode())["choices"][0]["message"]["content"]


def qwen_max(prompt: str) -> tuple[str, str]:
    """Try DashScope qwen-max; on 401 return ('', reason)."""
    key = os.environ.get("DASHSCOPE_API_KEY") or ""
    if not key:
        return "", "DASHSCOPE_API_KEY missing"
    body = json.dumps(
        {
            "model": "qwen-max",
            "temperature": 0.25,
            "messages": [
                {"role": "system", "content": "Senior product+security engineer. Markdown only."},
                {"role": "user", "content": prompt},
            ],
        }
    ).encode()
    req = urllib.request.Request(
        "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        data=body,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return json.loads(resp.read().decode())["choices"][0]["message"]["content"], "ok"
    except urllib.error.HTTPError as exc:
        return "", f"DashScope HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return "", f"DashScope network: {type(exc).__name__}: {exc}"


def qwen_ollama(prompt: str) -> str:
    body = json.dumps(
        {
            "model": "qwen2.5:14b",
            "stream": False,
            "options": {"temperature": 0.25, "num_predict": 3500},
            "messages": [
                {"role": "system", "content": "Senior product+security engineer. Markdown only."},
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
        return json.loads(resp.read().decode())["message"]["content"]


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    lines = []
    print("DeepSeek…", flush=True)
    ds = deepseek(PROMPT)
    (OUT / "image-studio-deepseek.md").write_text(ds, encoding="utf-8")
    lines.append("Runner: deepseek-chat @ api.deepseek.com — OK")
    print(f"DeepSeek {len(ds)}", flush=True)

    print("Qwen Max DashScope…", flush=True)
    qw, reason = qwen_max(PROMPT)
    if qw:
        (OUT / "image-studio-qwen-max.md").write_text(qw, encoding="utf-8")
        lines.append("Runner: DashScope qwen-max — OK")
        print(f"Qwen Max {len(qw)}", flush=True)
    else:
        lines.append(f"Runner: DashScope qwen-max — {reason} — not used; fallback Ollama")
        print(f"DashScope fail: {reason}; Ollama…", flush=True)
        ol = qwen_ollama(PROMPT)
        (OUT / "image-studio-qwen-ollama.md").write_text(ol, encoding="utf-8")
        lines.append("Runner: Ollama qwen2.5:14b — OK (fallback)")
        print(f"Ollama {len(ol)}", flush=True)

    (OUT / "image-studio-RUNNERS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
