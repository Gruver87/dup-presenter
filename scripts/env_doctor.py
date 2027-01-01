#!/usr/bin/env python3
"""Fail-closed laptop readiness check for DUP Presenter.

Required nodes:
  ollama_model, node_remotion, ffmpeg, tts, playwright
Optional:
  faster_whisper

Exit 0 only when every required node is OK. Prints install commands for MISSING nodes.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
REQUIRED = ("ollama_model", "node_remotion", "ffmpeg", "tts", "playwright")
PLANNER_PREFERENCE = ("dup-presenter", "qwen2.5:7b", "qwen2.5:14b", "qwen2.5")


def _run(cmd: list[str], timeout: float = 20.0) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


def _node(node_id: str, title: str, ok: bool, detail: str, fix: str) -> dict[str, Any]:
    return {
        "id": node_id,
        "title": title,
        "status": "OK" if ok else "MISSING",
        "ok": ok,
        "detail": detail,
        "fix": "" if ok else fix,
    }


def _ollama_models() -> tuple[bool, list[str], str]:
    try:
        with urllib.request.urlopen(f"{OLLAMA_HOST}/api/tags", timeout=3) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        return False, [], f"Ollama API недоступна: {exc}"
    names = [str(item.get("name") or "") for item in payload.get("models") or []]
    return True, names, "online"


def _model_base(name: str) -> str:
    text = str(name or "").strip()
    if text.endswith(":latest"):
        return text[: -len(":latest")]
    return text


def _is_chat_model(name: str) -> bool:
    base = _model_base(name).lower()
    if not base:
        return False
    blocked = ("embed", "nomic", "bge-", "minilm")
    return not any(token in base for token in blocked)


def pick_local_planner(names: list[str] | None = None) -> dict[str, Any]:
    """Choose a local chat model that is actually installed. Template is the last honest fallback."""
    if names is None:
        online, names, detail = _ollama_models()
    else:
        online, detail = True, "online"
    usable = [name for name in names if _is_chat_model(name)]
    if not online:
        return {
            "ok": False,
            "mode": "template",
            "model": "",
            "note": f"Ollama не отвечает ({detail}). План будет собран офлайн-шаблоном.",
        }
    for preferred in PLANNER_PREFERENCE:
        for name in usable:
            base = _model_base(name)
            if base == preferred or base.startswith(preferred + ":") or name == preferred:
                note = (
                    "План пишет локальная модель dup-presenter."
                    if preferred == "dup-presenter"
                    else f"Модели dup-presenter нет. План пишет установленная локальная модель {name}."
                )
                return {"ok": True, "mode": "ollama", "model": name, "note": note}
    if usable:
        name = usable[0]
        return {
            "ok": True,
            "mode": "ollama",
            "model": name,
            "note": f"План пишет установленная локальная модель {name}.",
        }
    return {
        "ok": False,
        "mode": "template",
        "model": "",
        "note": "В Ollama нет подходящей текстовой модели. План будет собран офлайн-шаблоном.",
    }


def check_ollama_model() -> dict[str, Any]:
    online, names, detail = _ollama_models()
    planner = pick_local_planner()
    gguf_hits = [
        path
        for path in (
            ROOT / "models" / "dup-presenter-7b.gguf",
            ROOT / "models" / "unsloth.Q4_K_M.gguf",
            ROOT / "dup-presenter-7b.gguf",
            Path.home() / "Downloads" / "dup-presenter-7b.gguf",
            Path.home() / "Downloads" / "unsloth.Q4_K_M.gguf",
        )
        if path.is_file() and path.stat().st_size > 0
    ]
    if planner["ok"]:
        return _node("ollama_model", "Ollama · локальный план", True, planner["note"], "")
    if not online:
        return _node(
            "ollama_model",
            "Ollama · локальный план",
            False,
            detail,
            "Запустите Ollama, затем снова нажмите «Проверить среду».",
        )
    if gguf_hits:
        return _node(
            "ollama_model",
            "Ollama · локальный план",
            False,
            f"GGUF найден: {gguf_hits[0].name}, модель в Ollama не зарегистрирована",
            "powershell -NoProfile -File scripts/install_local_model.ps1",
        )
    return _node(
        "ollama_model",
        "Ollama · локальный план",
        False,
        planner["note"],
        "Установите локальную модель: ollama pull qwen2.5:7b",
    )


def check_node_remotion() -> dict[str, Any]:
    node = shutil.which("node")
    npm = shutil.which("npm")
    remotion_pkg = ROOT / "node_modules" / "@remotion" / "cli" / "package.json"
    three_pkg = ROOT / "node_modules" / "three" / "package.json"
    if not node or not npm:
        return _node(
            "node_remotion",
            "Node.js + Remotion 4",
            False,
            "node или npm не найдены в PATH",
            "Установите Node.js 22 LTS, затем в корне проекта: npm install",
        )
    node_v = _run([node, "-v"]).stdout.strip()
    npm_v = _run([npm, "-v"]).stdout.strip()
    if not remotion_pkg.is_file() or not three_pkg.is_file():
        return _node(
            "node_remotion",
            "Node.js + Remotion 4",
            False,
            f"node {node_v}, npm {npm_v}, зависимости Remotion/Three не установлены",
            "npm install",
        )
    version = json.loads(remotion_pkg.read_text(encoding="utf-8")).get("version", "")
    ok = str(version).startswith("4.")
    return _node(
        "node_remotion",
        "Node.js + Remotion 4",
        ok,
        f"node {node_v}, npm {npm_v}, @remotion/cli {version}",
        "npm install",
    )


def check_ffmpeg() -> dict[str, Any]:
    exe = shutil.which("ffmpeg")
    if not exe:
        return _node(
            "ffmpeg",
            "FFmpeg (−16 LUFS)",
            False,
            "ffmpeg не найден в PATH",
            "winget install --id Gyan.FFmpeg -e",
        )
    proc = _run([exe, "-version"])
    first = (proc.stdout or proc.stderr).splitlines()[:1]
    ok = proc.returncode == 0 and bool(first)
    return _node(
        "ffmpeg",
        "FFmpeg (−16 LUFS)",
        ok,
        first[0] if first else "ffmpeg не ответил",
        "winget install --id Gyan.FFmpeg -e",
    )


def _silero_smoke() -> tuple[bool, str]:
    model = ROOT / "models" / "silero" / "v5_ru.pt"
    if not model.is_file():
        return False, "нет models/silero/v5_ru.pt"
    try:
        import numpy as np
        import torch

        loaded = torch.package.PackageImporter(str(model)).load_pickle("tts_models", "model")
        audio = loaded.apply_tts(text="Проверка.", speaker="eugene", sample_rate=48000)
        samples = audio.detach().cpu().numpy()
        peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    except Exception as exc:
        return False, f"Silero не синтезировал речь: {exc}"
    if peak <= 0.0:
        return False, "Silero вернул тишину"
    return True, f"Silero RU smoke peak={peak:.3f}"


def _kokoro_smoke() -> tuple[bool, str]:
    try:
        import numpy as np
        from tts_engines import KokoroEngine

        audio = KokoroEngine().synth("Presenter check.", "am_michael", "95%", 48000)
        peak = float(np.max(np.abs(np.asarray(audio)))) if len(audio) else 0.0
    except Exception as exc:
        return False, f"Kokoro не синтезировал речь: {exc}"
    if peak <= 0.0:
        return False, "Kokoro вернул тишину"
    return True, f"Kokoro smoke peak={peak:.3f}"


def _edge_smoke() -> tuple[bool, str]:
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        return False, "пакет edge-tts не установлен"
    script = (
        "import asyncio, edge_tts, os, tempfile\n"
        "async def main():\n"
        "    fd, path = tempfile.mkstemp(suffix='.mp3')\n"
        "    os.close(fd)\n"
        "    try:\n"
        "        await edge_tts.Communicate('Check', 'en-US-GuyNeural').save(path)\n"
        "        print(os.path.getsize(path))\n"
        "    finally:\n"
        "        os.remove(path)\n"
        "asyncio.run(main())\n"
    )
    try:
        proc = _run([sys.executable, "-c", script], timeout=12)
    except subprocess.TimeoutExpired:
        return False, "Edge TTS не ответил за 12 с"
    if proc.returncode != 0:
        return False, "Edge TTS сейчас недоступен: нет ответа от голосового сервиса"
    try:
        size = int((proc.stdout or "0").strip().splitlines()[-1])
    except ValueError:
        return False, "Edge TTS не вернул размер файла"
    if size < 200:
        return False, f"Edge TTS вернул слишком короткий файл: {size} байт"
    return True, f"Edge TTS smoke {size} байт"


def check_tts(*, smoke: bool) -> dict[str, Any]:
    if not smoke:
        silero = (ROOT / "models" / "silero" / "v5_ru.pt").is_file()
        kokoro = (ROOT / "models" / "kokoro" / "kokoro-v1.0.onnx").is_file()
        edge = False
        try:
            import edge_tts  # noqa: F401

            edge = True
        except ImportError:
            edge = False
        ok = silero or kokoro or edge
        return _node(
            "tts",
            "TTS (Edge / Silero / Kokoro)",
            ok,
            f"файлы: Silero RU={'да' if silero else 'нет'}, Kokoro={'да' if kokoro else 'нет'}, edge-tts={'да' if edge else 'нет'}",
            "python -m pip install -r requirements-tts.txt",
        )
    silero_ok, silero_detail = _silero_smoke()
    kokoro_ok, kokoro_detail = _kokoro_smoke()
    edge_ok, edge_detail = _edge_smoke()
    ok = silero_ok or kokoro_ok or edge_ok
    detail = "; ".join((silero_detail, kokoro_detail, edge_detail))
    return _node(
        "tts",
        "TTS (Edge / Silero / Kokoro)",
        ok,
        detail,
        "python -m pip install -r requirements-tts.txt",
    )


def _playwright_chrome() -> Path | None:
    roots = []
    env_root = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    if env_root:
        roots.append(Path(env_root))
    roots.append(Path.home() / "AppData" / "Local" / "ms-playwright")
    for root in roots:
        if not root.is_dir():
            continue
        matches = sorted(root.glob("chromium-*/chrome-win64/chrome.exe"))
        if matches:
            return matches[-1]
    return None


def check_playwright(*, smoke: bool) -> dict[str, Any]:
    try:
        import playwright  # noqa: F401
    except ImportError:
        return _node(
            "playwright",
            "Playwright Chromium",
            False,
            "пакет playwright не установлен",
            "python -m pip install playwright==1.58.0; python -m playwright install chromium",
        )
    chrome = _playwright_chrome()
    if chrome is None or not chrome.is_file():
        return _node(
            "playwright",
            "Playwright Chromium",
            False,
            "Chromium для Playwright не найден",
            "python -m playwright install chromium",
        )
    if not smoke:
        return _node("playwright", "Playwright Chromium", True, str(chrome), "")
    env = os.environ.copy()
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(chrome.parents[2])
    script = (
        "from playwright.sync_api import sync_playwright\n"
        "with sync_playwright() as p:\n"
        "    browser = p.chromium.launch(headless=True)\n"
        "    page = browser.new_page()\n"
        "    page.set_content('<p>ok</p>')\n"
        "    print(page.inner_text('p'))\n"
        "    browser.close()\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
        check=False,
        env=env,
    )
    ok = proc.returncode == 0 and "ok" in (proc.stdout or "")
    detail = str(chrome) if ok else ((proc.stderr or proc.stdout).strip().splitlines() or ["запуск Chromium не удался"])[-1]
    return _node(
        "playwright",
        "Playwright Chromium",
        ok,
        detail,
        "python -m playwright install chromium",
    )


def check_whisper() -> dict[str, Any]:
    try:
        import faster_whisper  # noqa: F401

        ok = True
        detail = "пакет faster-whisper установлен"
    except ImportError:
        ok = False
        detail = "пакет faster-whisper не установлен"
    return {
        "id": "faster_whisper",
        "title": "Faster-Whisper (CPU, необязательно)",
        "status": "OK" if ok else "MISSING",
        "ok": ok,
        "optional": True,
        "detail": detail,
        "fix": "" if ok else "python -m pip install -r requirements-tts.txt",
    }


def collect_report(*, smoke: bool = True) -> dict[str, Any]:
    nodes = [
        check_ollama_model(),
        check_node_remotion(),
        check_ffmpeg(),
        check_tts(smoke=smoke),
        check_playwright(smoke=smoke),
        check_whisper(),
    ]
    required_ok = all(node["ok"] for node in nodes if node["id"] in REQUIRED)
    return {
        "ok": required_ok,
        "ready": False,
        "honesty": "ready остаётся false: это проверка среды, не Media QA готового ролика",
        "nodes": nodes,
    }


def format_report(report: dict[str, Any]) -> str:
    lines = ["DUP Presenter env doctor"]
    for node in report["nodes"]:
        mark = "OK" if node["ok"] else "MISSING"
        optional = " optional" if node.get("optional") else ""
        lines.append(f"[{mark}] {node['title']}{optional}: {node['detail']}")
        if node.get("fix"):
            lines.append(f"       fix: {node['fix']}")
    lines.append("READY_FOR_LOCAL_MODEL" if report["ok"] else "NOT_READY")
    lines.append(report["honesty"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check DUP Presenter laptop dependencies")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--quick", action="store_true", help="Skip TTS and Chromium launch smokes")
    args = parser.parse_args(argv)
    report = collect_report(smoke=not args.quick)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(format_report(report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
