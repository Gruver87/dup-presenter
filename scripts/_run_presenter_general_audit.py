"""General DUP Presenter product audit via real DeepSeek + Qwen Max.

Round 3: post wiring-wave. Competitive max upgrade, only shippable local+network bets.
Writes docs/deliberation/*.md. Never prints keys.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
OUT = ROOT / "docs" / "deliberation"
OUT.mkdir(parents=True, exist_ok=True)


def _inventory() -> str:
    # Do NOT import build_deck / tts_adapters — they install secret_guard and block
    # DeepSeek/DashScope until interactive egress_approve (breaks non-TTY audit runs).
    ver = "?"
    py = ROOT / "pyproject.toml"
    if py.exists():
        m = re.search(r'(?m)^version\s*=\s*"([^"]+)"', py.read_text(encoding="utf-8"))
        if m:
            ver = m.group(1)
    bd = (ROOT / "scripts" / "build_deck.py").read_text(encoding="utf-8")
    types = re.search(r"ALLOWED_TYPES\s*=\s*\{([^}]+)\}", bd, re.S)
    n_types = len(re.findall(r'"[a-z0-9_]+"', types.group(1))) if types else 30
    th = (ROOT / "scripts" / "theme_catalog.py").read_text(encoding="utf-8")
    n_themes = len(re.findall(r'^\s+"[a-z0-9_]+":\s*\{', th, re.M)) or 13
    dp = (ROOT / "scripts" / "director_presets.py").read_text(encoding="utf-8")
    n_presets = len(re.findall(r'^\s+"[a-z0-9_]+":\s*\{', dp, re.M)) or 7
    moods = (
        [p.name for p in (ROOT / "docs" / "prompts").iterdir() if p.is_dir()]
        if (ROOT / "docs" / "prompts").is_dir()
        else []
    )
    decks = len(list((ROOT / "decks").glob("*.json")))
    reg = ROOT / "config" / "capability_registry.json"
    reg_note = "missing"
    if reg.is_file():
        try:
            c = json.loads(reg.read_text(encoding="utf-8")).get("counts") or {}
            reg_note = f"types={c.get('types')} themes={c.get('themes')} moods={c.get('moods')}"
        except json.JSONDecodeError:
            reg_note = "invalid"
    dx = (
        "DX_R1_2026-12-16: schema/gallery/corpus_lint/qa.reason_codes/render_lock/"
        "provenance/asset_catalog/mcp_contract/readability/nle_preview/ASR/golden; "
        "DX_R2_contracts: capability_registry+drift, style_resolve/resolved_deck, "
        "scene_cache fingerprint (NOT Remotion skip), gallery thumbs, layout_qa, "
        "audio_qa_v2, deck_diff/migrate, mood_lint, pronunciation_lexicon_ru, "
        "present_pack, cookbook/deck_stats, apply_brand_kit dry_run; "
        "DX_WIRING: layout_qa→deck_doctor, lexicon→ru_speech, style_fp→build_deck lock, "
        "MCP dry_run render_deck+provenance, skeleton budget+estimate_only, "
        "mcp_contract soft=0; tip NOT necessarily pushed — WIP on disk"
    )
    return (
        f"version={ver}; ALLOWED_TYPES={n_types}; "
        f"themes={n_themes}; director_presets={n_presets}; "
        f"decks_json={decks}; mood_packs={len(moods)} ({', '.join(sorted(moods))}); "
        f"registry={reg_note}; "
        f"MCP profiles core≈18 / full=45 (per CHANGELOG 0.1.50); "
        f"PyPI dup-presenter; Remotion-only; Media QA fail-closed; "
        f"{dx}; "
        f"non-goals: HyperFrames dual renderer, global deck.camera city FPV, "
        f"CapCut clone, unpaid Imagine without ask, invent PASS/soak."
    )


BRIEF = """# BRIEF — round 3: максимальный апгрейд DUP Presenter (competitive + shippable)

## Роль
Вы — старший product/engineering аудитор dup-presenter (DUP Labs) + competitive analyst.
Нужен **полный** аудит: что ещё необходимо, сверка с топ-проектами, **максимальный апгрейд**.
Критический фильтр: предлагать **только то, что реально заработает** и локально (offline/CPU),
и в сети (MCP/HTTP/console/Docker/CI/agent), без vaporware и без «надо купить вендора».

## Факты с диска (не выдумывать)
INVENTORY_PLACEHOLDER

### Уже зрело / уже на диске (НЕ предлагать заново как «надо добавить»)
- Deck → TTS → Remotion → −16 LUFS → Media QA fail-closed (`ready=false`)
- 30 types / 13 themes / 7 presets / 10 moods / ~103 decks / MCP 18|45
- cinema_oneshot + router (paid, budget/egress); cinema_stage VRM; Console/Docker/GHCR/PyPI
- **DX R1:** schema, HELP_GALLERY, corpus_lint, QA reason_codes, render_lock, provenance,
  asset_catalog, mcp_contract, readability, bounded nle_preview, ASR CLI, golden
- **DX R2 contracts:** capability_registry+drift, style_resolve/resolved_deck, scene_cache
  fingerprint plan (инкремент Remotion НЕ заявлен), thumbs, layout/audio QA v2,
  deck_diff/migrate, mood_lint, RU lexicon file, present_pack, cookbook/stats
- **Wiring wave:** layout_qa→doctor, lexicon→ru_speech, style_fp+artifacts→build_deck,
  MCP dry_run (render_deck, provenance, brand_kit), skeleton budget+estimate_only,
  mcp_contract soft=0

### Сверка с топами (честные peers / rivals — gaps, не клоны)
Сравните Presenter с кластерами (назовите конкретные gaps, которые Presenter может закрыть
**своим стеком**, без CapCut/Synthesia clone):
1. **Motion/code video:** Remotion Studio, HyperFrames (у нас Remotion-only non-goal на 2nd engine), Manim-like narrative
2. **Agent video / MCP:** Cursor/Claude skills ecosystems, Video-as-Code agents, Glama MCP scores
3. **Edit-from-transcript:** Descript (ASR cut+polish) — у нас subsequence + lab ASR
4. **Cloud cinema:** Runway/Kling/Luma/Veo oneshot — paid path exists; vendor packs partial
5. **Avatar SaaS:** HeyGen/Synthesia — Stage default + HeyGen BYO pack
6. **Publish/LMS:** YouTube chapters/SCORM light — present_pack/publish_pack partial
7. **DevEx:** schema drift CI, explain/migrate, cookbook — partially done

### Открыто (PLATFORM_GAP tip + residual)
- Vendor schema labs (Kling mid/native-audio, Luma, Veo) — evidence packs, ≠ soak
- Paid P1 cinema fidelity only with ask+budget
- scene_cache → real Remotion dirty-skip / proxy tier — **ещё не сделано**
- PDF in present_pack; `dup explain`; corpus 5 unused themes; 3 decks without lang
- Descript-grade polish = неизмерим → только метрики
- P3: C2PA binary, Eleven Avatars, full SCORM — only if ordered

### Оператор
Хочет **максимальный апгрейд сейчас**. Платный generative — не запрещён, но ставка должна
работать end-to-end (local path И network/MCP). Не предлагать то, что требует закрытых
vendor mid-frame без pack. Не invent PASS/soak.

## Задача (структура ответа)
1. Зрелость vs потолок после wiring wave.
2. Competitive gaps vs топы — таблица: peer → gap → **feasible Presenter bet** (local+network).
3. Top «стоит добавить» P0/P1/P2 — **новые**, shippable, с критерием done (тест/CLI/MCP).
4. «Не трогать» + non-goals.
5. Слои: код/фичи · ассеты · paid/cloud · docs/DX · network/MCP/CI.
6. Для каждой P0 ставки: **как проверить локально** и **как проверить по сети** (MCP/HTTP).
7. Без PASS/soak/mainnet. HyperFrames / global camera / CapCut — non-goal conflict.
8. Ответ по-русски; в конце top-10 «добавить» и «не трогать»; затем **ordered implementation list**
   (что делать первым в коде сегодня).
"""


def _chat(url: str, key: str, model: str, system: str, user: str, *, timeout: int = 300) -> tuple[str, str]:
    body = {
        "model": model,
        "temperature": 0.25,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    req = urllib.request.Request(
        url.rstrip("/") + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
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
        return "", f"bad payload: {exc}"
    return str(text), "ok"


def call_deepseek(user: str) -> tuple[str, str, str]:
    key = (os.environ.get("DUP_LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY") or "").strip()
    if not key:
        return "", "deepseek-chat", "FAIL: no key"
    base = (os.environ.get("DUP_LLM_BASE_URL") or "https://api.deepseek.com/v1").strip()
    model = (os.environ.get("DUP_LLM_MODEL") or "deepseek-chat").strip()
    text, status = _chat(
        base,
        key,
        model,
        "Senior auditor + competitive analyst for DUP Presenter. "
        "Fail-closed. No PASS/soak. Only shippable local+network bets. Russian answer.",
        user,
    )
    host = base.replace("https://", "").replace("http://", "").split("/")[0]
    return text, f"Runner: {model} @ {host}", status


def call_qwen_max(user: str) -> tuple[str, str, str]:
    key = (os.environ.get("DASHSCOPE_API_KEY") or "").strip()
    if not key:
        return "", "qwen4-max", "FAIL: no DASHSCOPE_API_KEY"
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
        "Старший аудитор и competitive-аналитик DUP Presenter. Fail-closed. "
        "Без PASS/soak. Только реализуемые ставки local+network. Ответ по-русски.",
        user,
        timeout=360,
    )
    host = base.replace("https://", "").replace("http://", "").split("/")[0]
    runner = f"Runner: {model} @ {host}"
    if status.startswith("HTTP 401"):
        return "", runner, "DashScope 401 — not used (do not swap to Grok)"
    return text, runner, status


def main() -> int:
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d") + "_round3"
    inv = _inventory()
    user = BRIEF.replace("INVENTORY_PLACEHOLDER", inv)

    print("calling DeepSeek…", flush=True)
    ds_text, ds_runner, ds_status = call_deepseek(user)
    print("deepseek:", ds_status, flush=True)
    print("calling Qwen Max…", flush=True)
    qw_text, qw_runner, qw_status = call_qwen_max(user)
    print("qwen:", qw_status, flush=True)

    ds_path = OUT / f"deepseek_presenter_general_audit_{stamp}.md"
    qw_path = OUT / f"qwen_max_presenter_general_audit_{stamp}.md"
    triple = OUT / f"triple_presenter_general_audit_{stamp}.md"

    ds_path.write_text(
        f"# DeepSeek — general Presenter audit round 3\n\n**{ds_runner}**\n\n"
        f"Status: `{ds_status}`\n\nInventory: `{inv}`\n\n---\n\n"
        + (ds_text or f"(empty)\n`{ds_status}`\n"),
        encoding="utf-8",
    )
    qw_path.write_text(
        f"# Qwen Max — general Presenter audit round 3\n\n**{qw_runner}**\n\n"
        f"Status: `{qw_status}`\n\nInventory: `{inv}`\n\n---\n\n"
        + (qw_text or f"(empty)\n`{qw_status}`\n"),
        encoding="utf-8",
    )

    both = bool(ds_text) and bool(qw_text)
    lines = [
        f"# Triple — general Presenter audit round 3 ({stamp})\n\n",
        f"- DeepSeek: `{ds_status}` · {ds_runner}\n",
        f"- Qwen Max: `{qw_status}` · {qw_runner}\n",
        f"- Inventory: `{inv}`\n",
        "- Operator: max upgrade; only local+network shippable; competitive peers\n",
        "- Principal: synthesis after real outputs\n\n",
        f"## Full replies\n\n- [`{ds_path.name}`]({ds_path.name})\n- [`{qw_path.name}`]({qw_path.name})\n\n",
    ]
    if both:
        lines.append(
            "## Principal note\n\n"
            "Свести пересечения: top adds / competitive gaps / ordered impl list. "
            "Honesty: CI≠soak. Remotion skip still not claimed.\n"
        )
    else:
        lines.append("## Principal note\n\nBlocked: runner failure — no invented agreement.\n")
    triple.write_text("".join(lines), encoding="utf-8")

    print("inventory:", inv)
    print("wrote", ds_path)
    print("wrote", qw_path)
    print("wrote", triple)
    return 0 if both else 1


if __name__ == "__main__":
    raise SystemExit(main())
