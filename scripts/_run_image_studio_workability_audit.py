#!/usr/bin/env python3
"""DeepSeek + Qwen: full Image Studio workability audit (real APIs only)."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "docs" / "deliberation"
PROMPT = """You are auditing DUP Presenter Console Image Studio (tab 06) for RELEASE readiness.

Shipped / claimed surface (verify completeness and gaps):
APIs: GET /api/art/gallery|styles|status; POST /api/art/upload|edit|compose|save|delete|upscale|restyle|stock-search|import-url
UI buttons: upload/drop, Изменить по описанию (provider auto|free|pollinations|hf|openai|fal),
Сделать чётче, Пересобрать стиль, Собрать в одну (Shift+click refs), Очистить рефы,
Сохранить, Удалить, Путь→буфер, stock search, gallery refresh.
Backend: edit_image_auto free-first; compose_images_fal = fal-ai/flux-pro/kontext/multi (2–4 refs);
Pollinations often HTTP 401 without POLLINATIONS_API_KEY; HF best-effort; Fal/OpenAI keys present on host.
Constraints: Internet sidebar fail-closed; offline_only; secret_guard; ready=false always; ComfyUI often OFF/no CUDA.
Data-URI/multipart only (remote cannot fetch 127.0.0.1).

Return markdown:
1) Matrix: feature → API → UI control → expected behavior → failure mode
2) CRITICAL gaps that would break operator workflow (missing wire, wrong copy, silent paid escalate, touch UX without Shift)
3) Must-fix before GitHub/PyPI release (concrete file-level asks)
4) Nice-to-have after release
5) What NOT to claim (no PASS/soak, no guaranteed identity, free not always free)
Be ruthless and specific. Russian OK for UX notes.
"""


def deepseek(prompt: str) -> str:
    key = os.environ["DUP_LLM_API_KEY"]
    body = json.dumps(
        {
            "model": "deepseek-chat",
            "temperature": 0.15,
            "messages": [
                {"role": "system", "content": "Release auditor. Markdown only. No PASS/soak."},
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
            "temperature": 0.15,
            "messages": [
                {"role": "system", "content": "Release auditor. Markdown only. No PASS/soak."},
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
            "options": {"temperature": 0.15, "num_predict": 4000},
            "messages": [
                {"role": "system", "content": "Release auditor. Markdown only. No PASS/soak."},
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
    (OUT / "image-studio-workability-deepseek.md").write_text(ds, encoding="utf-8")
    lines.append("Runner: deepseek-chat @ api.deepseek.com — OK")
    print(f"DeepSeek {len(ds)}", flush=True)

    print("Qwen Max DashScope…", flush=True)
    qw, reason = qwen_max(PROMPT)
    if qw:
        (OUT / "image-studio-workability-qwen-max.md").write_text(qw, encoding="utf-8")
        lines.append("Runner: DashScope qwen-max — OK")
        print(f"Qwen Max {len(qw)}", flush=True)
    else:
        lines.append(f"Runner: DashScope qwen-max — {reason} — not used; fallback Ollama")
        print(f"DashScope fail: {reason}; Ollama…", flush=True)
        ol = qwen_ollama(PROMPT)
        (OUT / "image-studio-workability-qwen-ollama.md").write_text(ol, encoding="utf-8")
        lines.append("Runner: Ollama qwen2.5:14b — OK (fallback)")
        print(f"Ollama {len(ol)}", flush=True)

    (OUT / "image-studio-workability-RUNNERS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("done", flush=True)


if __name__ == "__main__":
    main()
