"""Real DeepSeek + Qwen Max deliberation: nostalgia cinematic gap vs Presenter.

Writes docs/deliberation/*.md. Never prints API keys.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "deliberation"
OUT.mkdir(parents=True, exist_ok=True)

BRIEF = """# BRIEF — DUP Presenter gap for «nostalgia courtyard mini-cinema»

## Target product (operator want)
Vertical or cinematic short (~30–60s) in late-90s / early-2000s post-Soviet courtyard aesthetic:
- Real-looking panel housing, birch trees, swings, asphalt cracks, brick school, warm window lights
- Characters / people inhabiting the space (not abstract Remotion cubes)
- Warm golden-hour / film look, Russian male VO, karaoke captions, ducked ambient music
- Prefer free / CPU where possible; operator rejected abstract Remotion-only and rejected unpaid Imagine without ask

## What Presenter already has (facts on disk — do not invent)
- Remotion-only pipeline: JSON `slides[]` → TTS → Remotion → loudnorm −16 LUFS → Media QA (fail-closed)
- ~30 ALLOWED_TYPES including `cinema_clip`, `cinema_stage` (stylized VRM hosts), `broll_cinematic`, `hero_3d`, `outro_3d`
- Themes include `paper_warm` / `sunset_orange` (warm) — NOT required to use cosmic `aurora_purple` / `quantum_ledger`
- Free visual path: Wikimedia/Openverse/NASA via `visual_sourcing` / `--real-media` (Pexels/Pixabay need keys; not set in this env)
- Paid path: `cinema_oneshot` + cinema_router (Fal/Runway/Kling/…) with budget + egress APPROVE
- Stylized characters: `cinema_stage` nova/atlas VRM — explicitly NOT photoreal HeyGen-class by default
- Explicit NON-GOALS: HyperFrames dual renderer; global `deck.camera` city FPV; inventing slide types
- Grok Imagine / GenerateVideo: opt-in only (burns subscription)
- Proven attempt «Наш двор»: (1) Remotion paper_warm templates — rejected as wrong look; (2) free Commons stills + Ken Burns — real buildings-ish but not continuous cinema / not directed characters — also deleted by operator

## Honest limits already observed
- Stock stills ≠ continuous take, ≠ consistent character identity across shots
- No courtyard GLB/city mesh on disk for FPV
- Edge TTS needs egress; offline falls back to Silero eugene
- Openverse often returns small/wrong-aspect assets; Commons UA required; 9:16 needs crop
- cinema_stage hosts look like studio presenters, not kids on swings in a yard

## Your task
1. Fully analyze what is missing in Presenter to ship the target product honestly.
2. Separate: (A) missing product features in repo, (B) missing assets/content, (C) missing paid/cloud capability, (D) non-goals that must stay refused.
3. Propose a minimal build path ranked by cost: free/CPU first, then optional paid.
4. Do NOT claim PASS/soak/mainnet. Do NOT invent slide types already forbidden.
5. Answer in Russian. Structure with clear headings and a final «чего не хватает» bullet list.
"""


def _chat(url: str, key: str, model: str, system: str, user: str, *, timeout: int = 180) -> tuple[str, str]:
    body = {
        "model": model,
        "temperature": 0.2,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    req = urllib.request.Request(
        url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err = exc.read().decode("utf-8", errors="replace")[:500]
        return "", f"HTTP {exc.code}: {err}"
    except Exception as exc:  # noqa: BLE001
        return "", f"{type(exc).__name__}: {exc}"
    try:
        text = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        return "", f"bad payload: {exc} keys={list(payload)[:8]}"
    return str(text), "ok"


def call_deepseek() -> tuple[str, str, str]:
    key = (os.environ.get("DUP_LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    if not key:
        return "", "deepseek-chat", "FAIL: no DUP_LLM_API_KEY/DEEPSEEK_API_KEY"
    base = (os.environ.get("DUP_LLM_BASE_URL") or "https://api.deepseek.com/v1").strip()
    model = (os.environ.get("DUP_LLM_MODEL") or "deepseek-chat").strip()
    text, status = _chat(
        base,
        key,
        model,
        "You are a senior product/engineering auditor for DUP Presenter. Be concrete and fail-closed.",
        BRIEF,
    )
    runner = f"Runner: {model} @ {base.replace('https://', '').replace('http://', '').split('/')[0]}"
    return text, runner, status


def call_qwen_max() -> tuple[str, str, str]:
    key = (os.environ.get("DASHSCOPE_API_KEY") or "").strip()
    if not key:
        return "", "qwen-max", "FAIL: no DASHSCOPE_API_KEY"
    base = (
        os.environ.get("DASHSCOPE_BASE_URL")
        or os.environ.get("OPENAI_BASE_URL")
        or "https://token-plan.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1"
    ).strip()
    model = (os.environ.get("DASHSCOPE_MODEL") or os.environ.get("OPENAI_MODEL") or "qwen4-max").strip()
    text, status = _chat(
        base,
        key,
        model,
        "Ты старший аудитор продукта DUP Presenter. Отвечай конкретно, fail-closed, без PASS/soak.",
        BRIEF,
        timeout=240,
    )
    host = base.replace("https://", "").replace("http://", "").split("/")[0]
    runner = f"Runner: {model} @ {host}"
    if status.startswith("HTTP 401"):
        return "", runner, "DashScope 401 — not used (do not swap to Grok)"
    return text, runner, status


def main() -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    ds_text, ds_runner, ds_status = call_deepseek()
    qw_text, qw_runner, qw_status = call_qwen_max()

    ds_path = OUT / f"deepseek_nostalgia_cinema_gap_{stamp}.md"
    qw_path = OUT / f"qwen_max_nostalgia_cinema_gap_{stamp}.md"
    triple = OUT / f"triple_nostalgia_cinema_gap_{stamp}.md"

    ds_body = f"# DeepSeek — nostalgia cinema gap\n\n**{ds_runner}**\n\nStatus: `{ds_status}`\n\n---\n\n"
    ds_body += ds_text if ds_text else f"(no content)\n\n`{ds_status}`\n"
    ds_path.write_text(ds_body, encoding="utf-8")

    qw_body = f"# Qwen Max — nostalgia cinema gap\n\n**{qw_runner}**\n\nStatus: `{qw_status}`\n\n---\n\n"
    qw_body += qw_text if qw_text else f"(no content)\n\n`{qw_status}`\n"
    qw_path.write_text(qw_body, encoding="utf-8")

    # Principal synthesis only if both returned text
    both_ok = bool(ds_text) and bool(qw_text)
    synth = []
    synth.append(f"# Triple deliberation — nostalgia courtyard cinema gap ({stamp})\n")
    synth.append(f"- DeepSeek: `{ds_status}` · {ds_runner}\n")
    synth.append(f"- Qwen Max: `{qw_status}` · {qw_runner}\n")
    synth.append("- Principal: Composer synthesis after real model outputs on disk\n\n")
    synth.append("## Brief\n\nSee operator target + Presenter facts in the prompt stored implicitly via model replies below.\n\n")
    synth.append(f"## DeepSeek full reply\n\n→ [`{ds_path.name}`]({ds_path.name})\n\n")
    synth.append(f"## Qwen Max full reply\n\n→ [`{qw_path.name}`]({qw_path.name})\n\n")
    if both_ok:
        synth.append("## Principal synthesis (after both runners)\n\n")
        synth.append(
            "Свести пересечения двух аудитов в короткий список «чего не хватает» "
            "в ответе оператору в чате; здесь — указатели на полные ответы.\n\n"
        )
        synth.append("Honesty: Media QA / CI ≠ soak. Stock Ken Burns ≠ continuous character cinema.\n")
    else:
        synth.append("## Principal synthesis\n\nBlocked: one or both real runners failed — no invented agreement.\n")
    triple.write_text("".join(synth), encoding="utf-8")

    print(f"deepseek: {ds_status}")
    print(f"qwen: {qw_status}")
    print(f"wrote {ds_path}")
    print(f"wrote {qw_path}")
    print(f"wrote {triple}")
    return 0 if both_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
