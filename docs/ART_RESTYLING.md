# Art Restyling — сырой 3D → кино-пластина (без GPU)

Конвейер для ноутбука без дискретной видеокарты: базовый still из Sculta / Three.js
(`--preview-stills`) → `scripts/art_restyler.py` → слайд `broll_cinematic` или `cinema_clip`.

Fail-closed: при `--offline-only` сетевые провайдеры (`pollinations`, `hf_space`)
отклоняются явно. Подмена «красивой» картинкой не делается.

## 1. Базовый 3D-кадр

Собери композицию в Presenter / Sculta и сохрани still, например:

```text
out/preview/r1.png
```

Кадр задаёт композицию и смысл слайда; рестайлер добавляет микродетали.

## 2. Рестайл в кино-арт (PNG)

### Pollinations (бесплатно, без API-ключа)

```powershell
python scripts/art_restyler.py --mode image --style neon_nexus --provider pollinations --out public/uploads/nexus_art.png
```

Пресеты: `cyber_clockwork` | `crystal_lotus` | `neon_nexus` | `dashboard_neon` |
`product_card_wow` | `ui_glass` | `dark_saas` (или свой `--prompt`).

Консоль: вкладка **06 · Image Studio** — drag-drop upload (`/api/art/upload`),
before/after, stock search (`/api/art/stock-search`) при **Интернет: ON**,
allowlisted URL import (`/api/art/import-url`). Offline по умолчанию fail-closed.

Если egress-guard блокирует хост:

```powershell
python scripts/egress_approve.py --host image.pollinations.ai
```

### Hugging Face Space (Img2Img / ControlNet)

Опционально: `python -m pip install gradio_client`

Проверенные публичные Spaces (могут уходить в очередь / ZeroGPU quota):

- Img2Img: `nishanth-saka/stable-diffusion-img2img` (`api_name=/generate`)
- I2V: `Lightricks/ltx-video-distilled` (`api_name=/image_to_video`)

```powershell
python scripts/art_restyler.py --mode image --style cyber_clockwork --provider hf_space --input out/dup-github-constellation-reveal_stills/r1.png --space nishanth-saka/stable-diffusion-img2img --out public/uploads/art_clock.png
```

При исчерпании ZeroGPU / недоступности Space — явный отказ (не stub).

### ComfyUI локально (CPU / OpenVINO)

Нужен запущенный ComfyUI и `--input`:

```powershell
python scripts/art_restyler.py --mode image --style crystal_lotus --provider comfyui --input out/preview/r1.png --slug lotus --offline-only
```

## 3. Вставка в деку

Практичный порядок (проверено на Nexus reveal):

1. **Структура first** — procedural GLB (`build_github_constellation_glb.py`) + `material_preset: liquid_chrome`
   (имена нод `iris_*` / `reactor_*` / `gimbal_*` обязаны матчиться классификатором; underscore-safe).
2. **HQ still** — `blender_crystal_render.py` (Cycles CPU) → `public/uploads/nexus_blender_hq.png`.
3. **A — plate** — Pollinations или HF img2img от Blender still → `broll_cinematic`.
4. **C — LTX I2V → `cinema_clip`** — `Lightricks/ltx-video-distilled` (ZeroGPU quota бывает исчерпана).
5. **B / «как в director-cut»** — исторические пластины `public/cinema/*_hd.mp4` собирались через
   **Grok Imagine (opt-in)**; бесплатные SD Spaces пока не дают тот же хром/неон. Без явного
   «жги Imagine» агент не вызывает GenerateVideo.

### Основной бесплатный путь (Nexus) — без ZeroGPU

**Primary:** Blender Cycles beauty с реального GLB → ffmpeg Ken Burns / 2.5D parallax.  
Comfy Depth+IP — архив (пилот #2 лучший neural, слабее настоящей геометрии).

Полные команды: [`docs/NEXUS_PLATE_PIPELINE.md`](NEXUS_PLATE_PIPELINE.md).

| Шаг | Артефакт |
|-----|----------|
| Beauty | `blender_crystal_render.py … --samples 128` → `art_nexus_beauty.png` |
| Motion | `clip_nexus_beauty_kb.mp4` · `clip_nexus_beauty_parallax.mp4` |
| Deck | `r1cn` / `r1cn_kb` / `r1cn_px` |

Выше только GPU / Imagine (opt-in).

### Бесплатный потолок (честно)

Ещё можно без оплаты: локальный upscale/unsharp hero-plate; Remotion bloom/`liquid_chrome`;
Blender Cycles CPU; Pollinations (часто 402 quota); HF ZeroGPU (суточный лимит);
ComfyUI на CPU если поднят; LTX I2V после сброса квоты.

Упирается стена: микрохром / «director-cut» как на старых `*_hd.mp4` — нужен Imagine
или сильный локальный Comfy/FLUX, не ещё один SD1.x Space.

### Быстрый путь (локальный Ken Burns)

```json
{
  "type": "broll_cinematic",
  "broll": { "image": "uploads/art_r1_nexus.png" }
}
```

### Киношный путь (живой клип)

```powershell
python scripts/art_restyler.py --mode video --provider hf_space --input public/uploads/art_r1_nexus.png --space Lightricks/ltx-video-distilled --slug nexus
```

Если Space перегружен / ZeroGPU quota — fail-closed; оставь `broll_cinematic`.

## 4. Консоль (3D Studio)

Вкладка **05 · 3D Studio** → блок **Art Restyle**: стиль, провайдер, slug, опциональный
input/space → кнопка **Сгенерировать art PNG** (`POST /api/art/restyle`).

Fail-closed defaults: `offline_only=true`, provider `comfyui`; cloud
(`pollinations` / `hf_space`) только при явном снятии offline. Paths:
read `public/uploads|out|public/models3d|public/cinema`; write
`public/uploads|out` only. Host/Origin/Sec-Fetch-Site guard на POST.

## 5. Зависимости

- Базовые: уже в `requirements.txt` (urllib / Pillow не обязательны для pollinations download).
- `gradio_client` — **опционально**; без пакета `hf_space` возвращает понятный отказ.
