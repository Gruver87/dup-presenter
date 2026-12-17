#!/usr/bin/env python3
"""DeepSeek + Qwen audit: free-first Image Studio edit stack (real APIs only)."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "deliberation"
PROMPT = """You advise DUP Presenter Image Studio: instruction EDIT of an existing local PNG
(change background, add sword in hands, keep same character) — NOT text-to-image from scratch.

Constraints on this PC:
- ComfyUI OFF / no CUDA
- FAL_KEY present (paid Kontext works but user wants FREE paths first)
- OPENAI_API_KEY present
- Pollinations free GET T2I ignores input image today (bug we must fix)
- Internet sidebar ON/OFF fail-closed
- localhost console :8790 serves public/uploads/ (remote APIs cannot fetch 127.0.0.1)

Return markdown:
1) Free / freemium edit backends that accept local file upload OR data-URI (ranked)
2) Concrete API shapes: Pollinations multipart edits, OpenAI images/edits, HF Space img2img, Fal Kontext
3) UX: Save / Delete gallery, provider picker auto|free|paid, Russian instruction field
4) Security: uploads allowlist, delete path traversal, offline_only
5) What NOT to promise
No PASS/soak claims. Prefer free-first chain with honest paid fallback.
"""


def deepseek(prompt: str) -> str:
    key = os.environ["DUP_LLM_API_KEY"]
    body = json.dumps(
        {
            "model": "deepseek-chat",
            "temperature": 0.2,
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
    key = os.environ.get("DASHSCOPE_API_KEY") or ""
    if not key:
        return "", "DASHSCOPE_API_KEY missing"
    body = json.dumps(
        {
            "model": "qwen-max",
            "temperature": 0.2,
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
            "options": {"temperature": 0.2, "num_predict": 3500},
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
    lines: list[str] = []
    print("DeepSeek…", flush=True)
    ds = deepseek(PROMPT)
    (OUT / "image-edit-free-deepseek.md").write_text(ds, encoding="utf-8")
    lines.append("Runner: deepseek-chat @ api.deepseek.com — OK")
    print(f"DeepSeek {len(ds)}", flush=True)

    print("Qwen Max DashScope…", flush=True)
    qw, reason = qwen_max(PROMPT)
    if qw:
        (OUT / "image-edit-free-qwen-max.md").write_text(qw, encoding="utf-8")
        lines.append("Runner: DashScope qwen-max — OK")
        print(f"Qwen Max {len(qw)}", flush=True)
    else:
        lines.append(f"Runner: DashScope qwen-max — {reason} — not used; fallback Ollama")
        print(f"DashScope fail: {reason}; Ollama…", flush=True)
        ol = qwen_ollama(PROMPT)
        (OUT / "image-edit-free-qwen-ollama.md").write_text(ol, encoding="utf-8")
        lines.append("Runner: Ollama qwen2.5:14b — OK (fallback)")
        print(f"Ollama {len(ol)}", flush=True)

    (OUT / "image-edit-free-RUNNERS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("done", flush=True)


if __name__ == "__main__":
    main()
