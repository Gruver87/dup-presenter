"""Build scripts/colab_worker.ipynb from scripts/gpu_worker_server.py (the server code is embedded verbatim).

Run after editing the worker:  python scripts/build_colab_notebook.py
tests/test_worker_mesh.py fails when the notebook and the server file drift apart.
"""

from __future__ import annotations

import json
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
SERVER = SCRIPTS / "gpu_worker_server.py"
NOTEBOOK = SCRIPTS / "colab_worker.ipynb"

INTRO = """# DUP Presenter — бесплатный GPU-воркер (Google Colab, T4)

Этот ноутбук поднимает маленький сервер на видеокарте Colab. Монтажная студия (вкладка 07) отправляет на него тяжёлые задачи,
которые ноутбук с встроенной графикой Intel считает долго или не может посчитать вообще:

| Задача | Что делает | Модель |
|---|---|---|
| Убрать фон | вырезает объект, PNG с прозрачностью | rembg isnet-general-use |
| Увеличить ×2 / ×4 | детальное увеличение | Real-ESRGAN x4plus |
| Фото → 3D | 3D-модель .glb из одной картинки | TripoSR (TRELLIS — если установлен отдельно) |
| Оживить фото | ролик ~2 с из картинки по описанию движения камеры | LTX-Video (без HF-токена) |
| Картинка по тексту | кадр 16:9 / 9:16 / 1:1 по описанию (лучше по-английски) | FLUX.1-schnell с HF_TOKEN, иначе SDXL-Turbo, 4 шага |

**Как запустить:** Среда выполнения → Сменить среду выполнения → **T4 GPU**, потом «Выполнить всё».
В конце появятся две строки — `WORKER_URL` и `WORKER_TOKEN`. Вставь их в 07 → «☁ GPU-воркер» → «Подключить».

**Честно о бесплатном Colab:**
- сессия живёт ограниченное время и обрывается при простое — после этого ссылка перестаёт работать, нужно запустить заново (будет новый токен);
- правила Colab ограничивают использование бесплатного тарифа как веб-сервиса; держи воркер только пока монтируешь;
- «Оживить фото» (LTX-Video) работает без HF-токена; проверено на RTX 4090 (25 кадров — 33 с), на T4 скорость не проверялась.
- «Картинка по тексту»: FLUX.1-schnell — закрытый (gated) репозиторий, нужен `HF_TOKEN` (Colab → 🔑 Secrets) с доступом
  к public gated repos и принятой лицензией на huggingface.co; без токена воркер сам берёт SDXL-Turbo
  (около 7 ГБ весов при первом запуске; лицензия — Stability AI Community License).
"""

INSTALL = """#@title 1. Проверка GPU и установка (3–8 минут)
INSTALL_3D = True  #@param {type:"boolean"}
INSTALL_VIDEO = True  #@param {type:"boolean"}
INSTALL_TEXT_TO_IMAGE = True  #@param {type:"boolean"}
import subprocess, sys
print(subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.used", "--format=csv"], capture_output=True, text=True).stdout or "GPU не найден — включи T4 GPU в настройках среды")
pkgs = ["fastapi", "uvicorn", "rembg[gpu]", "spandrel", "trimesh"]
if INSTALL_VIDEO or INSTALL_TEXT_TO_IMAGE:
    pkgs += ["diffusers>=0.32", "transformers", "accelerate", "sentencepiece", "protobuf", "imageio[ffmpeg]"]
subprocess.run([sys.executable, "-m", "pip", "install", "-q", *pkgs], check=True)
if INSTALL_3D:
    subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/VAST-AI-Research/TripoSR.git", "/content/TripoSR"], check=False)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--no-build-isolation", "omegaconf", "einops", "huggingface_hub", "imageio[ffmpeg]",
                    "pybind11", "scikit-build-core", "git+https://github.com/tatsy/torchmcubes.git"], check=True)
print("Установка закончена")
"""

START = """#@title 3. Запуск воркера и публичной ссылки
import os, re, secrets, subprocess, sys, time, urllib.request
os.chdir("/content")
try:
    from google.colab import userdata
    os.environ.setdefault("HF_TOKEN", userdata.get("HF_TOKEN") or "")
except Exception as exc:
    print(f"HF_TOKEN не взят из секретов Colab ({type(exc).__name__}) — модели качаются анонимно")
TOKEN = secrets.token_urlsafe(32)
env = {**os.environ, "WORKER_TOKEN": TOKEN, "TRIPOSR_DIR": "/content/TripoSR"}
server = subprocess.Popen([sys.executable, "-m", "uvicorn", "gpu_worker_server:app", "--host", "127.0.0.1", "--port", "8000"],
                          env=env, stdout=open("/content/worker.log", "w"), stderr=subprocess.STDOUT)
for _ in range(60):
    try:
        urllib.request.urlopen("http://127.0.0.1:8000/health/live", timeout=1)
        break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("Сервер не поднялся — смотри /content/worker.log")
if not os.path.exists("/content/cloudflared"):
    urllib.request.urlretrieve("https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64", "/content/cloudflared")
    os.chmod("/content/cloudflared", 0o755)
tunnel = subprocess.Popen(["/content/cloudflared", "tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:8000"],
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
url = ""
for line in tunnel.stdout:
    m = re.search(r"https://[a-z0-9-]+\\.trycloudflare\\.com", line)
    if m:
        url = m.group(0)
        break
print("=" * 70)
print("WORKER_URL:  ", url)
print("WORKER_TOKEN:", TOKEN)
print("=" * 70)
print("Скопируй обе строки в 07 → «☁ GPU-воркер». Не публикуй токен: с ним любой может пользоваться твоим воркером.")
"""

KEEP = """#@title 4. Журнал воркера (запускай, если что-то не так)
print(open("/content/worker.log").read()[-4000:])
"""


def _cell(kind: str, src: str) -> dict:
    cell = {"cell_type": kind, "metadata": {}, "source": src.splitlines(keepends=True)}
    if kind == "code":
        cell.update(execution_count=None, outputs=[])
    return cell


def build() -> dict:
    server = SERVER.read_text(encoding="utf-8")
    cells = [
        _cell("markdown", INTRO),
        _cell("code", INSTALL),
        _cell("markdown", "**2. Код воркера** — собирается из `scripts/gpu_worker_server.py`, не меняй руками."),
        _cell("code", "%%writefile /content/gpu_worker_server.py\n" + server),
        _cell("code", START),
        _cell("code", KEEP),
    ]
    return {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {"accelerator": "GPU", "colab": {"provenance": [], "gpuType": "T4"},
                     "kernelspec": {"name": "python3", "display_name": "Python 3"}, "language_info": {"name": "python"}},
        "cells": cells,
    }


def main() -> int:
    NOTEBOOK.write_text(json.dumps(build(), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {NOTEBOOK}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
