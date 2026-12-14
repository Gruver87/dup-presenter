# DeepSeek — Nexus free stack scan

**Runner: deepseek-chat @ https://api.deepseek.com/v1**

Date: 2026-12-14. Not PASS / not soak.

---

# Аудит brief: Nexus director-cut plates на ноутбуке без dGPU

Сразу фиксирую: **PASS/soak не заявляю**, Imagine-качество без GPU не обещаю, ZeroGPU Spaces как основной путь не рекомендую. Ниже — конкретика с оценками диска/RAM/времени и явными отказами.

---

## Q1. Топ-5 с ранжированием (no dGPU, chrome cage + purple neon)

**#1 — ComfyUI + Depth ControlNet (SDXL/FLUX-dev-fp8→GGUF) + IP-Adapter, локально на CPU**
- Репо: https://github.com/comfyanonymous/ComfyUI, ControlNet: https://github.com/lllyasviel/ControlNet-v1-1-nightly (для SDXL — `xinsir/controlnet-depth-sdxl-1.0` на HF), IP-Adapter: https://github.com/cubiq/ComfyUI_IPAdapter_plus
- Почему #1: единственный путь, который **жёстко лочит силуэт клетки** через depth из Blender и переносит chrome/neon-стиль с hero-плейта через IP-Adapter. Полностью offline, без квот.
- Цена: SDXL+ControlNet+IP-Adapter ≈ 12–15 GB диска, RAM 16 GB минимум (24 GB комфортно), **3–8 мин/кадр** на CPU (SDXL, 1024², 25 шагов). FLUX-dev GGUF Q4 — 8–10 мин/кадр, 24 GB RAM.
- Риск: медленно, но предсказуемо. Это baseline.

**#2 — `rupeshs/fastsdcpu` (OpenVINO, FLUX.1-schnell / Klein int4)**
- https://github.com/rupeshs/fastsdcpu
- Почему #2: заявленный int4 image-editing на CPU ~8–9 GB RAM, минуты на кадр — единственный кандидат на «интерактивный» цикл правок без GPU. Но: **лицензия FLUX.1 [dev] non-commercial** (Klein — проверять карточку на HF отдельно), качество chrome/neon на int4 **не подтверждено** — это гипотеза, не факт.
- Цена: ~10–14 GB диска (модель+OV-кэш), 16 GB RAM, первый запуск 15–40 мин (конвертация/компиляция), далее 2–5 мин/кадр.
- Вердикт: **пилот, не продакшн**, пока не увидим один кадр своими глазами.

**#3 — `openvino-dev-samples/comfyui_openvino` (ComfyUI на Intel CPU/iGPU/NPU)**
- https://github.com/openvino-dev-samples/comfyui_openvino
- Почему #3: даёт **тот же depth+ControlNet workflow**, что #1, но с OpenVINO-ускорением на Intel iGPU/NPU. Если у ноутбука Intel Iris Xe / Core Ultra — реальный буст 2–4×.
- Цена: +2–4 GB к #1, warm-up компиляция 5–15 мин на первый прогон, дальше кэш. Workflow-совместимость с обычными ControlNet-нодами — **проверять**, часть нод не портирована.
- Вердикт: апгрейд #1, если железо Intel. Не отдельный путь.

**#4 — `leejet/stable-diffusion.cpp` (SD/Wan GGUF, CPU)**
- https://github.com/leejet/stable-diffusion.cpp
- Почему #4: единственный **реалистично-CPU** путь к I2V (Wan 2.1/2.2 GGUF Q4). Но: часы на клип, 32+ GB RAM для видео-моделей, качество на Q4 — лотерея.
- Цена: 15–25 GB диска, 32 GB RAM (16 GB — только очень короткие клипы, риск OOM), **1–4 ч/клип**.
- Вердикт: **только после** того, как статичные плейты залочены. Не первый шаг.

**#5 — Presenter-local ffmpeg Ken Burns + 2.5D parallax из Blender depth**
- Уже есть, offline, ноль квот. Не «AI», но **гарантированный** director-cut motion: depth-карта из Blender → ffmpeg `zoompan` + `displace` для параллакса.
- Цена: 0 GB доп., секунды рендера.
- Вердикт: страховка. Если #1–#3 не дают нужного chrome — этот путь даёт **shipable** результат сегодня.

---

## Q2. Минимальный install path для #1 (ComfyUI + SDXL Depth ControlNet + IP-Adapter)

**Диск (итого ~14 GB):**
- ComfyUI + venv: ~1.5 GB
- `sd_xl_base_1.0.safetensors`: 6.9 GB
- `controlnet-depth-sdxl-1.0` (xinsir): ~2.5 GB
- IP-Adapter SDXL + CLIP-ViT-H: ~2.7 GB
- Depth-препроцессор (DepthAnything / MiDaS): ~0.4 GB

**RAM:** 16 GB минимум (SDXL 1024² на CPU пикует ~12–14 GB). 24 GB — без свопа. **8 GB — не пойдёт**, будет OOM.

**Wall-clock:**
- Установка (git clone, pip, скачивание весов): **40–90 мин** на нормальном канале.
- Первый кадр (cold, компиляция нод): **8–15 мин**.
- Последующие кадры (1024², 25 шагов, depth-CN weight 0.7): **3–6 мин/кадр** на 8-ядерном CPU.

**Минимальные шаги:**
1. `git clone https://github.com/comfyanonymous/ComfyUI && cd ComfyUI && python -m venv venv && pip install -r requirements.txt`
2. Скачать веса в `models/checkpoints`, `models/controlnet`, `models/ipadapter`, `models/clip_vision`.
3. `git clone https://github.com/cubiq/ComfyUI_IPAdapter_plus` в `custom_nodes/`.
4. Depth из Blender: `Compositor → Z-pass → normalize → PNG` (или `Depth Anything` нода в Comfy).
5. Workflow: `Load Image (depth) → ControlNetApplyAdvanced (depth, 0.6–0.8) → KSampler (SDXL, 25 steps, CFG 6) → IP-Adapter (hero plate, weight 0.5–0.7)`.

---

## Q3. Depth + ControlNet из Blender — до I2V?

**Да, безусловно, и это не обсуждается.** Аргументы:

1. **I2V не создаёт структуру — он её размывает.** Если входной кадр не лочит chrome-cage, Wan/LTX размажет его в mush. Depth-CN — единственный способ получить **геометрически верный** кадр до того, как отдать его в I2V.
2. **Стоимость ошибки.** Depth-CN кадр — 3–6 мин CPU. I2V клип — 1–4 ч CPU (или квота на GPU). Отлаживать композицию на I2V — сжигать часы/квоты впустую.
3. **Blender уже есть** — Z-pass бесплатен, depth-карта из вашей GLB-сцены даёт **точный** силуэт клетки, чего не даст MiDaS с фото.
4. **IP-Adapter на depth-кадре** переносит chrome/neon с hero-плейта — это и есть «composition lock + style transfer», ровно паттерн из uselamina.ai.

Порядок: **Blender depth → SDXL+CN+IP-Adapter → (только если нужно движение) I2V**. Не наоборот.

---

## Q4. Что отвергнуть

**ZeroGPU / квотные ловушки (не как primary):**
- HF Spaces ZeroGPU (LTX, любой Space) — уже сожгли, квота one-shot, не воспроизводимо.
- Pollinations — 402 в проде, не SLA.
- Любой «free tier» с rate-limit < 50 запросов/день — не для итераций.

**Требует CUDA / dGPU — не для этого ноутбука:**
- `Lightricks/LTX-Video`, `LTX-2` — CUDA-only, Mac MPS-форки нестабильны, CPU нереалистичен.
- `lllyasviel/FramePack` — CUDA/low-VRAM, CPU не практичен.
- `Tech-Multiverse/4k-ai-video-workflows` — требует NVIDIA 8 GB, на ноутбуке без dGPU **не запустится**.
- `openvinotoolkit/openvino.genai` `image2image.py` — официальный, но **конвертация моделей** — отдельный проект на дни; для одной задачи оверкилл.

**Vaporware / не подтверждено:**
- Заявления «FLUX Klein int4 = Imagine quality» — **не подтверждено**, проверять одним кадром, не строить план на этом.
- «Mac-only» туториалы и форки — мимо, если ноутбук не Mac.

**Не отвергать, но понизить:** `stable-diffusion.cpp` Wan GGUF — оставить как эксперимент **после** статики, не как путь к первому плейту.

---

## Q5. Следующий конкретный эксперимент для `art_restyler`

**Один прогон, один кадр, измеримые критерии.**

1. **Ветка `provider=comfyui_local`** в `scripts/art_restyler.py`:
   - Вход: `blender_depth.png` (Z-pass из текущего GLB) + `hero_purple_ring.png` (лучший Pollinations-плейт).
   - Workflow: SDXL + `xinsir/controlnet-depth-sdxl-1.0` (weight 0.7) + IP-Adapter (weight 0.6, hero plate).
   - Выход: `out/nexus_plate_v1.png`, 1024×1024, seed фиксирован.

2. **Метрики (без PASS/soak):**
   - Визуально: силуэт клетки совпадает с depth (overlay diff), chrome-материал читается, purple neon ring на месте, cyan star core не потерян.
   - Время: залогировать wall-clock первого и второго кадра.
   - RAM peak: `psutil` в скрипте.

3. **A/B:** тот же seed, depth-CN weight 0.5 vs 0.8 — два кадра, сравнить по overlay diff. Это даст **число**, а не мнение.

4. **Fallback:** если SDXL-CN не даёт chrome — прогнать тот же depth через `fastsdcpu` FLUX int4 (ветка `provider=fastsdcpu`), сравнить. Если и там нет — **ship** ffmpeg Ken Burns из #5 и не блокировать релиз.

5. **Docs-only артефакт:** `docs/nexus_plate_pipeline.md` с командами установки, путями весов, workflow JSON и логом первого прогона (время/RAM/seed). Это то, что можно показать без «PASS».

**Не делать в этом эксперименте:** I2V, ZeroGPU, заявления о качестве, soak-тесты.
