[English](README.md) · **Русский**

<p align="center">
  <a href="https://github.com/Gruver87">
    <img src="https://raw.githubusercontent.com/Gruver87/Gruver87/main/assets/card-dup-presenter.png" alt="dup-presenter — Interactive 3D & Cinema Production Studio" width="880" />
  </a>
</p>

[Демо-видео](https://github.com/user-attachments/assets/d678db30-d5b6-45d5-a610-3ee616c30b0b)


# DUP Presenter

[![CI](https://github.com/Gruver87/dup-presenter/actions/workflows/ci.yml/badge.svg)](https://github.com/Gruver87/dup-presenter/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Gruver87/dup-presenter)](https://github.com/Gruver87/dup-presenter/releases/latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776ab.svg)](https://www.python.org/)
[![Node 22](https://img.shields.io/badge/Node-22-339933.svg)](package.json)
[![DUP Presenter MCP server – quality and maintenance score on Glama](https://glama.ai/mcp/servers/Gruver87/dup-presenter/badges/score.svg)](https://glama.ai/mcp/servers/Gruver87/dup-presenter)
[![DUP Presenter MCP server – card on Glama](https://glama.ai/mcp/servers/Gruver87/dup-presenter/badges/card.svg)](https://glama.ai/mcp/servers/Gruver87/dup-presenter)
[![DUP Presenter MCP on mcprush](https://mcprush.com/badge/dup-presenter-mcp/score.svg)](https://mcprush.com/to/dup-presenter-mcp?ref=badge)
[![DUP Presenter — listed on Serverdex](https://serverdex.io/brand/badge.svg)](https://serverdex.io/server/io-github-gruver87-dup-presenter?utm_source=badge)

**Declarative 3D Product Presentation Engine** by **DUP Labs** (JSON/Markdown deck → neural TTS + STFT de-esser + dynamic music ducking + word-level karaoke captions → Remotion 4 3D slides & cosmic themes → broadcast `−16 LUFS` 1080p/9:16 MP4 + fail-closed Media QA Gate + Publish Pack).

Создаёт воспроизводимые продуктовые 3D-презентации (16:9 и 9:16) с живым кодом, реальными скриншотами, записями UI, голографической 3D-архитектурой, KPI-метриками и проверкой фактов по исходникам репозитория — **без ручного видеомонтажа**.

### Первые 10 минут

Новичок? → **[docs/GETTING_STARTED.ru.md](docs/GETTING_STARTED.ru.md)** · [`first_run.ps1`](scripts/first_run.ps1) · Docker: `ghcr.io/gruver87/dup-presenter` / [`docker_console.ps1`](scripts/docker_console.ps1) → http://127.0.0.1:8787 · [docs hub](docs/README.md)

```powershell
.\scripts\first_run.ps1
python scripts/console_server.py --open
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render
# → out/studio-universal-demo-v2.mp4
```

---

## Демо-видео (GitHub Releases)

MP4-файлы не коммитятся в git (лимит 100 МБ) — готовые рендеры с субтитрами `.srt/.vtt`, главами и отчётами Media QA Gate публикуются в **GitHub Releases**:

### 1. DUP Labs Universe — Director's Cut (RU и EN, 1080p)

Вся экосистема DUP Labs в формате кинематографического ролика, собранного целиком в DUP Presenter. Каждая языковая версия — отдельный релиз с MP4, субтитрами `.srt/.vtt` и главами.

| Русская версия | Английская версия |
|---|---|
| [![DUP Labs Universe RU](docs/media/dup-labs-universe-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut) | [![DUP Labs Universe EN](docs/media/dup-labs-universe-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut-en) |

- Релизы: [**`media-dup-labs-universe-director-cut`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut) (RU) и [**`media-dup-labs-universe-director-cut-en`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut-en) (EN).
- Это маркетинговая витрина проектов DUP Labs. Её утверждения не заменяют доказательные пакеты в связанных репозиториях.

### 2. DUP Protocol Cosmos (`quantum_ledger` · RU & EN)

| Русская версия (`229.4 с`, `−16.0 LUFS`, Edge Neural `dmitry`) | English version (`245.5 s`, `−16.06 LUFS`, Kokoro `am_michael`) |
|---|---|
| [![DUP Protocol Cosmos RU](docs/media/dup-protocol-cosmos-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-protocol-cosmos) | [![DUP Protocol Cosmos EN](docs/media/dup-protocol-cosmos-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-protocol-cosmos) |

- Деки: [`decks/dup-protocol-cosmos.json`](decks/dup-protocol-cosmos.json) (RU) и [`decks/dup-protocol-cosmos-en.json`](decks/dup-protocol-cosmos-en.json) (EN), тема `quantum_ledger`, 10 сцен, флагманский слайд `protocol_cosmos`, `ledger_layers`, `tx_journey`, `mesh_network`.
- Релиз с MP4, `.srt/.vtt`, `_chapters.txt` и `_qa.json`: [**`media-dup-protocol-cosmos`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-protocol-cosmos).

### 3. DUP Market Radar Showcase v2 (`142 с`, `−16 LUFS`, Media QA `hard_fails=0`)

[![Смотреть демо: DUP Market Radar](docs/media/radar-showcase-v2-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-radar-showcase-v2/radar-showcase-v2.mp4)

- Дека: [`decks/radar-showcase-v2.json`](decks/radar-showcase-v2.json) · Релиз: [**`media-radar-showcase-v2`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-radar-showcase-v2).
- Пример презентации о продукте **DUP Market Radar** (отдельный репозиторий [`Gruver87/dup-market-radar`](https://github.com/Gruver87/dup-market-radar)), собранный DUP Presenter.

### 4. DUP ProofPack cinema (EN & RU, 1080p)

Fail-closed pitch про content-seal с живыми эмблем-плейтами (Grok Imagine HD + Remotion). Media QA `hard_fails=0`. Трейлер ≠ PASS / ≠ authentic / ≠ soak.

| Русский (`77.8 с`, `−16 LUFS`) | English (`100.8 с`, `−16.1 LUFS`) |
|---|---|
| [![ProofPack cinema RU](docs/media/dup-proofpack-cinema-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-proofpack-cinema) | [![ProofPack cinema EN](docs/media/dup-proofpack-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-proofpack-cinema) |

- Деки: [`decks/dup-proofpack-cinema-ru.json`](decks/dup-proofpack-cinema-ru.json) · [`decks/dup-proofpack-cinema-en.json`](decks/dup-proofpack-cinema-en.json)
- Релиз: [**`media-dup-proofpack-cinema`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-proofpack-cinema)
- Продукт: [`Gruver87/dup-proofpack`](https://github.com/Gruver87/dup-proofpack)

### 4c. DUP BlackBox cinema-деки (EN & RU) — JSON готов

Pitch локального MCP-самописца (хеш-цепь · карта дыр · seal). Свои Grok HD-пластины `dup_11_*` + карточка/эмблема + Tripo GLB. Media QA `hard_fails=0`. Seal ≠ PASS / ≠ soak / ≠ authentic.

[![BlackBox cinema EN](docs/media/dup-blackbox-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-blackbox-cinema)

English (`95.3 с`, loudnorm ≈ `−16 LUFS`). В этом media-теге только EN; RU-дека в репо, MP4 ещё не выложен. Трейлер ≠ PASS.

- Деки: [`decks/dup-blackbox-cinema-en.json`](decks/dup-blackbox-cinema-en.json) · [`decks/dup-blackbox-cinema-ru.json`](decks/dup-blackbox-cinema-ru.json)
- Brief: [`docs/guides/factory_briefs/blackbox.md`](docs/guides/factory_briefs/blackbox.md)
- Релиз: [**`media-dup-blackbox-cinema`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-blackbox-cinema)
- Продукт: [`Gruver87/dup-blackbox`](https://github.com/Gruver87/dup-blackbox)

### 5. DUP Agent Roomba cinema (EN & RU, 1080p)

Pitch локального AI-мусорщика (discover → dry-run → Корзина). Media QA `hard_fails=0`. Уборка ≠ оценка готовности.

| Русский (`79.8 с`, `−16 LUFS`) | English (`105.8 с`, `−16.2 LUFS`) |
|---|---|
| [![Roomba cinema RU](docs/media/dup-agent-roomba-cinema-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-agent-roomba-cinema) | [![Roomba cinema EN](docs/media/dup-agent-roomba-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-agent-roomba-cinema) |

- Деки: [`decks/dup-agent-roomba-cinema-ru.json`](decks/dup-agent-roomba-cinema-ru.json) · [`decks/dup-agent-roomba-cinema-en.json`](decks/dup-agent-roomba-cinema-en.json)
- Релиз: [**`media-dup-agent-roomba-cinema`**](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-agent-roomba-cinema)
- Продукт: [`Gruver87/dup-agent-roomba`](https://github.com/Gruver87/dup-agent-roomba)

### 6. SaaS / светлый корпоративный коридор (`corporate_blue`)

- Деки (без crypto/cosmos-claims):
  - [`decks/saas-product-demo.json`](decks/saas-product-demo.json) — product walkthrough
  - [`decks/saas-feature-launch.json`](decks/saas-feature-launch.json) — анонс фичи
  - [`decks/saas-changelog.json`](decks/saas-changelog.json) — weekly notes
  - [`decks/saas-tutorial.json`](decks/saas-tutorial.json) — how-to оператора
- Пресет `saas_product` (16:9) · brand kit `saas-clean` · вертикаль: `creator_clean` (9:16, `minimal_light`).
- Инвесторский светлый путь: `tech_pitch` / brand kit `investor-clean` (`minimal_light`).

---

## Архитектура пайплайна

```text
decks/<slug>.json  (или examples/*.md -> scripts/md_deck.py)
   │
   ▼  python scripts/build_deck.py decks/<slug>.json --render
1. Fail-closed валидация схемы + deck_doctor + опциональный Claim Audit (--audit-repo)
2. Озвучка RU (Edge TTS dmitry + офлайн Silero v5 eugene) / EN (Kokoro-82M v1.0 am_michael)
   + STFT де-эссер + детектор речи для динамического дакинга музыки
   + пословные тайминги субтитров (Edge WordBoundary RU / локальный faster-whisper ASR EN)
   + процедурные SFX (transition whoosh + UI pop)
3. Рендер в Remotion 4 (TransitionSeries fade/slide/wipe/whip-pan/light-leak/zoom-blur/flash-cut/glitch-cut + 12 тем + 30 шаблонов слайдов, включая `before_after`, `cinema_stage`, `universe_inside_3d`, `brain_graph_3d`, `silicon_inside_3d` и 2 специализированных 3D-шаблона радара)
4. Мастеринг звука в -16.0 LUFS / -1.5 dBTP (two-pass ffmpeg loudnorm, 48 kHz AAC 320 kbps)
5. Media QA Gate (ffprobe + LUFS + True Peak + dead-air check) -> out/<slug>_qa.json
6. Publish Pack: out/<slug>.srt/.vtt, _chapters.txt, _post_copy.md, _metadata.json, _thumb.png
```

Подробная схема и карта всех модулей: [**`docs/ARCHITECTURE.md`**](docs/ARCHITECTURE.md) · Полная схема де́ка: [**`docs/DECK_SCHEMA.md`**](docs/DECK_SCHEMA.md).

### 3D Cinema Stage hosts (аватар — Phase 1)

Shipped-путь «хостов» на экране: стилизованный multi-actor **`cinema_stage`** (Nova + Atlas, morph lip-sync, локальный TTS) — **не** фотореал HeyGen/Synthesia. Гайд: [**`docs/CINEMA_STAGE_HOSTS.md`**](docs/CINEMA_STAGE_HOSTS.md) · демо `decks/cinema-stage-demo.json`.

---

## Принцип «Максимум из бесплатного → Апгрейд поверх готового»

DUP Presenter спроектирован так, чтобы вы не сжигали платные токены впустую на черновиках, а тратили бюджет только на финальное усиление уже утверждённой сборки:

1. **Этап 1 — Выжимаем максимум из бесплатного (0 ₽\*):**
   - Собираем ролик целиком на открытых и локальных ресурсах: сценарий через локальную Ollama или Markdown, бесплатная нейроозвучка (Edge TTS онлайн либо полностью офлайн Silero / Kokoro), медиа из Wikimedia / NASA / Openverse, встроенные 3D-шаблоны и быстрое превью 3D-сцен `cinema_stage` в Three.js, пословные субтитры и студийный звук `−16 LUFS`.
   - На этом этапе структура де́ка, палитра темы, компоновка и склейки камеры уже детерминированно зафиксированы кодом.
2. **Этап 2 — Точечный апгрейд поверх готового (в 1 прогон):**
   - Когда структура и раскадровка полностью устраивают, вы не переделываете ролик с нуля, а накладываете улучшения поверх утверждённого каркаса: подключаете премиум-голоса (ElevenLabs, OpenAI), кастомные 3D-модели (Tripo3D / Fal.ai), фотореалистичный рендер 3D-сцен `cinema_stage` через headless Blender Cycles/EEVEE (`export_blender_stage`) или выгружаете таймлайн (`.otio`) в DaVinci Resolve / Premiere Pro.
   - Структура де́ка, геометрия, цвета темы и правила вёрстки сохраняются без потерь (при замене диктора длительности слайдов и пословные субтитры автоматически пересинхронизируются под новый голос без ручной правки).

*Бесплатно для физлиц и команд до 3 человек по условиям лицензии Remotion (см. раздел «Лицензии» ниже); Silero и Kokoro работают полностью офлайн, Edge TTS использует онлайн-сервис Microsoft.*

---

## 30 шаблонов слайдов (`type`)

Базовые шаблоны:

| Шаблон | Описание |
|--------|----------|
| `hero_3d` | Титульный слайд с градиентом, цветными бейджами и вращающимся 3D-кубом (`backfaceVisibility: hidden`) |
| `protocol_cosmos` | Центральный вращающийся криптореактор, 6 вогнутых 3D-станций с оптоволоконными лучами и красным `fail-closed` щитом |
| `ledger_layers` | 3D-стек слоёв архитектуры (3–6 слоёв) с пошаговым фокусом и локализованной плашкой `ГАРАНТИЯ:` / `GUARANTEE:` |
| `tx_journey` | Жизненный цикл транзакции: сворачивание дерева Меркла, `prev_hash`-связка блоков и печать `SEALED ✓` |
| `mesh_network` | 3D-топология 3–4 узлов сети с импульсами распространения блока, зондами согласованности и карточками восстановления |
| `versus_split` | Сравнение **A vs B** (две дутые вогнутые 3D-колонки, пульсирующий центр `VS` и плашка `VERDICT`) |
| `chart_story` | Анимированные графики (`bar`, `line`, `donut`) с пружинным ростом значений и подписями |
| `stat_burst` | Динамический слайд-хук для первых 3–5 секунд (гигантская парящая цифра/тезис + энергетическое кольцо) |
| `broll_cinematic` | Полноэкранный кинематографичный слайд с Ken Burns, виньетированием и карточками-тезисами |
| `cinema_clip` | Полноэкранное видео без рамок и схем: `cinema.src` (MP4 под `public/`, длина считается через `ffprobe`, зацикливание под озвучку) или стоковый фон по `background_query`. Файл отсутствует — сборка падает (fail-closed) |
| `code_split` | Split-screen: слева тезисы, справа 3D-окно реального кода с построчной анимацией |
| `screen_split` | Split-screen с реальными скриншотами и виртуальной камерой авто-зума (`focus: {x, y, zoom}`) |
| `ui_recording` | Живая запись сценария UI через Playwright (`scripts/record_ui.py`) с авто-подгонкой длительности через `ffprobe` |
| `arch_flow` | 3D-конвейер архитектуры с анимированными потоками пакетов |
| `kpi` | Ключевые метрики (1–4 карточки; в `quantum_ledger` — дутые вогнутые полочки и парящие цифры) |
| `timeline` | Пошаговый пайплайн / дорожная карта (2–6 шагов) |
| `terminal` | Анимированный вывод терминала |
| `quote` | Цитата в 3D-карточке (`title`, до 220 символов) с атрибуцией в `subtitle` |
| `outro_3d` | Финальный слайд со ссылкой на репозиторий, бейджами, теглайном и 3D-кубом |
| `model_3d` | Полноэкранная карусель локальной модели `.glb` (`model3d.model`, в `public/`); вращение детерминировано по кадрам, ошибка загрузки роняет рендер |
| `brain_graph_3d` | Нейрограф / knowledge constellation (Three.js, детерминированная раскладка) |
| `silicon_inside_3d` | Внутренности кремниевого кристалла / fab (Three.js + Remotion-детерминированная пыль) |

Дополнительно в `ALLOWED_TYPES` поддерживаются 2 специализированных 3D-шаблона (`radar_arena`, `radar_heart_3d`), 3 витринных шаблона (`bento_grid`, `device_showcase`, `animated_chart`), 1 шаблон сравнения **До / После** (`before_after` — анимированная шторка по паре кадров или карточкам метрик), 1 полноценный 3D-шаблон киностудии (`cinema_stage` — 1–3 `.glb`/`.vrm`-актёра, многоголосые диалоги, детерминированный `AnimationMixer.setTime`, 30 fps RU/EN ARKit/VRM виземы и эмоции, 3-точечный свет, HDRI-освещение, смена камер и опциональный headless-рендер в Blender Cycles/EEVEE через `export_blender_stage`) и флагманский полноэкранный 3D-пролёт `universe_inside_3d` (FPV-стиль / обзор 360°, синхронный Bullet Time для 3D и музыки, реальные CC0/NASA-текстуры, Tripo card-emblem GLB и трассировка Blender Cycles через `blender_universe_scene.py` + `blender_fpv_scene.py`) — всего **30** типов.

Любой слайд также поддерживает плашку спикера `lower_third`, кинематографический переход `transition` (`whip-pan`, `light-leak`, `zoom-blur`, `flash-cut`, `glitch-cut` с авто-SFX), живую аудиодорожку `voice_audio` + `voice_words` (из `scripts/voice_to_deck.py` в обход TTS) и изохронный дубляж `target_duration_sec` (`0.92x–1.12x` в `scripts/translate_deck.py`).

Любой слайд может задать `audio_viz: "bars"` (32 полосы спектра по собственной озвучке). Голос может быть необязательным адаптером: `openai:<voice>` или `elevenlabs:<voice_id>` (облако, ключ из env, разрешение egress на хост, запрещён под `--offline-only`) или `qwen3:<name>` (локальный GPU и локальные веса; реализован, но проверен только на mock-модели, не на реальном GPU), или `local:<voice>` (любой локальный OpenAI-совместимый сервер `/v1/audio/speech` на loopback, без ключа и без egress, разрешён под `--offline-only`). Целевая громкость `audio.loudness_profile` (`broadcast` -16 / `streaming` -14 LUFS) и усиление SFX `sfx.profile` (`subtle` / `standard` / `punchy`). См. [docs/DECK_SCHEMA.md](docs/DECK_SCHEMA.md).

## Новые инструменты студии (Idea Engine, Presets, Thumbnail Studio, Video Pack)

```powershell
# A) Встроенный Генератор Идей (7 жанров, офлайн-шаблоны / Ollama / Cloud / DeepSeek, 1 шаг -> черновик де́ка)
python scripts/idea_engine.py --topic "Python vs Rust в 2026" --genre versus_battle --lang ru --write-first
# LLM-режимы fail-closed: --mode ollama (локально), --mode cloud (OPENAI_API_KEY или DEEPSEEK_API_KEY),
# --mode deepseek (нужен DEEPSEEK_API_KEY; модель DEEPSEEK_MODEL, по умолчанию deepseek-chat).
# Ключи только из переменных окружения; при ошибке провайдера шаблоны НЕ подставляются.
python scripts/idea_engine.py --topic "Большой взрыв" --lang ru --mode deepseek --write-first
# Опционально --multi-agent: мульти-агентный консилиум (Сценарист + Режиссёр-критик +
# проверка консенсуса в Media QA / real-media). Нужен LLM-режим; с mode=template отказ.
python scripts/idea_engine.py --topic "L1 tip-safety" --mode ollama --multi-agent --write-first

# A2) Skeleton → Cinema FREE (Blender control + Ollama + Remotion; Comfy/Wan VACE optional)
# Карта: docs/SKELETON_CINEMA_STACK.md
python scripts/free_skeleton_cinema.py --skip-blender --llm ollama
python scripts/skeleton_cinema_director.py --from-plan --gen fal --tier previs  # optional paid

# B) Генератор кликабельных обложек 1280x720 (Thumbnail Studio)
python scripts/thumbnail_studio.py --deck decks/dup-protocol-cosmos.json --badge "0 FLOAT · 48H PASS" --out out/cover.png

# C) Мультиформатная сборка Video Pack (16:9 + 9:16 Short + перевод + обложка + сводный QA-манифест)
python scripts/video_pack.py decks/radar-pro.json --translate-to en --preset cinema_cosmos --plan-only
```

## Студия в веб-консоли (`python scripts/console_server.py --open`)

Honesty Console (только localhost). Chrome RU/EN/ES/PT/DE · тема · плотность · часы · Scratch.  
`ready=false`. Media QA `hard_fails=0` ≠ PASS. Гайд: [`docs/CONSOLE.md`](docs/CONSOLE.md)

| Русский | English |
|---------|---------|
| ![пульт RU](docs/console/console-ru.png) | ![console EN](docs/console/console-en.png) |

| 02 · Редактор (RU) | 02 · Editor (EN) |
|--------------------|------------------|
| ![редактор RU](docs/console/console-editor-ru.png) | ![editor EN](docs/console/console-editor-en.png) |

Все функции опциональны; CLI (`build_deck.py`, `idea_engine.py`, `publish_pack.py`) работает как раньше.

| Вкладка | Что умеет |
|---|---|
| 01 · Новый ролик | Сборка из папки / GitHub; Idea Engine с опциональным веб-поиском свежих фактов (только LLM-режимы Ollama / Cloud) |
| 02 · Редактор | Drag-and-Drop картинок и видео (до 100 МБ) из Windows, по https-ссылке или из поиска по Wikimedia / NASA / Openverse прямо на слайд; Инспектор ассетов с лицензией (CC BY / CC BY-SA автоматически попадают в `_post_copy.md`); Таймлайн с перестановкой слайдов и прослушиванием озвучки; раскадровка и согласование мастера |
| 03 · Склейка | Несколько MP4 в один с выравниванием формата и звука |
| 05 · 3D Studio | Image-to-3D (Tripo3D / Fal.ai) и просмотр `.glb` в Three.js-вьюпорте (вращение, зум, сетка) |

Ключи — **только переменные окружения пользователя Windows**, не файлы в репозитории. Без ключа функция отказывает явно (fail-closed), подмены нет:

| Переменная | Для чего |
|---|---|
| `SERPER_API_KEY` или `BRAVE_API_KEY` | Веб-поиск для Idea Engine (Serper приоритетнее) |
| `TRIPO_API_KEY` или `FAL_KEY` | Генерация 3D-модели из картинки |
| `DUP_LLM_API_KEY` / `DEEPSEEK_API_KEY` / `OPENAI_API_KEY` | Cloud LLM для плана и идей |

```powershell
[Environment]::SetEnvironmentVariable("SERPER_API_KEY", "<ключ>", "User")
# консоль подхватывает новый ключ из реестра без перезапуска (обновите страницу);
# для CLI-скриптов откройте НОВОЕ окно PowerShell
```

Консоль слушает только `127.0.0.1` и отклоняет запросы с чужим `Host` (DNS rebinding) и cross-site POST из других вкладок браузера.

## 12 визуальных тем (`theme`)

Единый источник правды: `src/themes.ts` ↔ `scripts/theme_catalog.py`.

- **Тёмные:** `quantum_ledger` (вогнутая космическая 3D-воронка, 22 пучка транзакций, дутые полочки и парящий текст), `neon_cyber` (по умолчанию), `cosmic_radar`, `terminal_green`, `deep_ocean`, `sunset_orange`, `cyber_magenta`, `aurora_purple`, `mono_graphite`.
- **Светлые:** `minimal_light`, `paper_warm`, `corporate_blue`.
- **Director presets (светлый коридор):** `saas_product` → `corporate_blue` · `tech_pitch` → `minimal_light` · `creator_clean` → 9:16 `minimal_light` (bold).

## Стили субтитров (`caption_style`)

- `box` (по умолчанию) — реплика целиком в аккуратной плашке.
- `karaoke` — пословная подсветка по ходу речи. Источники таймингов по приоритету:
  1. Русские голоса Edge TTS (`WordBoundary`) отдают точное время каждого слова из TTS.
  2. Английские голоса (Kokoro-82M, Silero EN) получают точные тайминги через локальное распознавание `faster-whisper` (`base.en`, CPU).
  3. Если ASR-пакет не установлен, слова оцениваются пропорционально длине, и в логе явно пишется `estimated` (честно, без подмены статуса).
- `bold` — крупный белый текст с тенью без плашки (для вертикальных 9:16 роликов).
- `minimal` — аккуратная полупрозрачная broadcast-строка с минимальным перекрытием кадра.
- `highlight` — стиль Shorts с неоновой плашкой на активном слове.

---

## Презентация из Markdown (без JSON)

```powershell
python scripts/md_deck.py examples/md-talk-demo.md --out decks/md-talk-demo.json
python scripts/build_deck.py decks/md-talk-demo.json --render
```

Поддерживаются типы `hero_3d`, `outro_3d`, `kpi`, `timeline`. Непонятная строка, неизвестный ключ или неподдерживаемый тип дают fail-closed отказ с номером строки, файл не создаётся.

---

## Быстрый старт

Новичкам: **[docs/GETTING_STARTED.ru.md](docs/GETTING_STARTED.ru.md)** · [ONE_CLICK.md](docs/ONE_CLICK.md) · [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

```powershell
.\scripts\first_run.ps1
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render

python scripts/build_deck.py decks/studio-universal-demo-v2.json --render --hq
python scripts/build_deck.py decks/radar-pro.json --only-slide s5 --render
python scripts/build_deck.py decks/radar-pro.json --preview-stills
python scripts/build_deck.py decks/radar-pro.json --offline-only --render

python scripts/claim_audit.py decks/radar-pro.json --repo C:\path\to\repo
python scripts/make_cutdown.py decks/radar-pro.json
python scripts/translate_deck.py decks/radar-pro.json --to en
python scripts/console_server.py --open
python scripts/mcp_server.py
```

## MCP-сервер (18 core по умолчанию / 45 full — stdio и `--http` Streamable HTTP, 4 ресурса каталога + по одному на каждую деку, 3 промпта)

`scripts/mcp_server.py` работает по JSON-RPC 2.0 через stdio (и Streamable HTTP 2025-11-25 через `--http --port 8795`). **По умолчанию `--profile core` открывает 18 инструментов happy-path**; `--profile full` — все **45**. Вызов full-only инструмента при `core` возвращает явный `isError` (не silent no-op). Согласует версию протокола MCP `2025-11-25` и по-прежнему принимает `2024-11-05`. Старт сервера использует только стандартную библиотеку Python (тяжёлые зависимости `numpy`/`scipy`/`pillow`/`httpx` подгружаются лениво с fail-closed подсказкой). В сессиях 2025-11-25 результаты инструментов содержат `structuredContent`, соответствующий `outputSchema` инструмента; текстовый вариант присутствует всегда для старых клиентов.

- Инструменты (**45**): `list_decks`, `list_assets`, `list_brands`, `apply_brand_kit`, `list_actors`, `list_music_catalog`, `get_slide`, `update_slide`, `insert_slide`, `remove_slide`, `move_slide`, `import_markdown`, `import_office`, `export_pptx`, `draft_from_prompt`, `course_pack`, `translate_deck`, `storyboard_status`, `generate_ideas`, `idea_to_deck`, `critique_deck`, `auto_fix_deck`, `plan_video_pack` (только план; не publish pack / не batch), `render_thumbnail`, `audit_deck_claims`, `make_short_cutdown`, `find_semantic_shorts`, `transcript_cut`, `screen_reframe`, `write_provenance_sidecar`, `avatar_lab_status`, `run_media_qa`, `pronunciation_dictionary`, `build_publish_pack` (после рендера → текст в `out/`), `cinema_oneshot` (платный cloud mini-blockbuster; предпочтительно MCP Tasks), `skeleton_cinema_direct` (директор скелет→кино / silicon plates), `merge_videos`, `export_otio`, `export_blender_stage`, `run_batch_factory` (матрица языков под `work/batch/`), `deck_doctor`, `render_deck`, `render_status`, `preview_stills`, `render_slide_clip`. Матрица when/when-not: [`docs/MCP_TOOL_MAP.md`](docs/MCP_TOOL_MAP.md).
- Ресурсы: `dup://catalog/themes`, `dup://catalog/templates`, `dup://catalog/actors`, `dup://docs/deck-schema`, `dup://decks/<файл>`.
- Промпты: `create-product-video`, `audit-and-fix`, `make-short`.
- Agent Skill: `skills/dup-presenter/SKILL.md` описывает пайплайн и правила для агентов.

Подключение в Cursor (`.cursor/mcp.json`) или Claude Desktop:

```json
{
  "mcpServers": {
    "dup-presenter": {
      "command": "python",
      "args": ["/absolute/path/to/dup-presenter/scripts/mcp_server.py"]
    }
  }
}
```

`uvx dup-presenter` (или `pip install dup-presenter`) запускает MCP-сервер из встроенной копии `scripts/`, `decks/`, `config/` и `skills/`, которая при первом запуске распаковывается в `%LOCALAPPDATA%/dup-presenter/home` (или `$XDG_DATA_HOME/dup-presenter/home`). Клон для MCP-инструментов без рендера не нужен (сервер регистрирует 45 инструментов). В пакете нет медиа из `public/`, `player.js` и Remotion: инструменты рендера (`render_deck` и др.) требуют Node.js и тулчейн Remotion, поэтому используйте git-клон (`DUP_PRESENTER_HOME=/путь/к/dup-presenter`; если это не клон, запуск отклоняется) или Docker-образ `full`. CLI сборки дек — `dup-presenter-build`; `dup-presenter-console` запускает консоль предпросмотра. В клоне `pip install .` даёт те же команды.

### Docker (готовые образы GHCR — предпочтительно)

Образы: **`ghcr.io/gruver87/dup-presenter`** (`lite`, `full`, `latest`=`full`). Публикуются на тегах версии через GitHub Actions. Для анонимного `docker pull` пакет должен быть **public**. Подробности: [docs/ONE_CLICK.md](docs/ONE_CLICK.md).

```bash
# MCP (stdio) — без git clone
docker run -i --rm ghcr.io/gruver87/dup-presenter:lite
docker run -i --rm ghcr.io/gruver87/dup-presenter:full

# Веб-консоль на loopback (нужен --entrypoint; тома опциональны)
docker run --rm -p 127.0.0.1:8787:8787 \
  -e DUP_CONSOLE_ALLOW_LAN=1 \
  --entrypoint python \
  ghcr.io/gruver87/dup-presenter:full \
  /app/scripts/console_server.py --port 8787 --bind 0.0.0.0 --allow-lan --no-auto-ollama
# → http://127.0.0.1:8787
```

Windows: `.\scripts\docker_console.ps1` (pull `:full`, compose profile `console`).

| Target | Состав | Для чего |
|---|---|---|
| `lite` | Python, ffmpeg, закреплённый `requirements.txt` | валидация, аудит, правки слайдов, Media QA, publish pack. Рендер отказывает честно. |
| `full` | `lite` + Node 22, Remotion, headless Chromium, TTS-пины | всё, включая озвучку, стиллы, рендер и console UI |

### Docker (сборка из Dockerfile — для контрибьюторов)

```bash
docker build --target lite -t dup-presenter:lite .
docker build --target full -t dup-presenter:full .
docker run -i --rm dup-presenter:lite
docker run -i --rm \
  -v "$PWD/assets:/app/assets:ro" \
  -v "$PWD/public:/app/public" \
  -v "$PWD/models:/app/models:ro" \
  -v "$PWD/out:/app/out" \
  dup-presenter:full
```

Монтирования для `full`: `public/` на запись (WAV в `public/voice/`). Веса Kokoro не в образе. Edge TTS требует HTTPS. Silero в образ не входит.

## Словарь произношения

Редактируется в `config/pronunciation.json` или через API веб-консоли `GET/POST /api/pronunciation`.

## Что не публикуется в Git

- `decks/dup-protocol.json`, `decks/dup-protocol-story.json`, `decks/dup-protocol-cosmos.json` и `decks/dup-protocol-cosmos-en.json` ссылаются на локальные скриншоты `public/screens/dup-protocol/` (в `.gitignore`). На чистом клоне `deck_doctor` вернёт `missing screen file`, а рендер не начнётся (fail-closed).
- `out/` (рендеры MP4 и отчёты), `work/`, `public/voice/`, `public/music/`, `public/ui_recordings/`, `public/uploads/` (загрузки из консоли), `public/models3d/` (3D-модели), `models/` и `secrets/` не коммитятся в git.

## Тесты и проверки

```powershell
npx tsc --noEmit
python -m py_compile scripts/*.py
python -m unittest discover -s tests -v

# Живая проверка веб-консоли в Chromium (нужна запущенная консоль на нужном порту)
python scripts/console_server.py --port 8790 --no-auto-ollama
python scripts/console_ui_check.py --url http://127.0.0.1:8790/

# Живая проверка 3D-вьюпорта: загрузка реального .glb (Three.js раздаётся локально через /vendor/three/, полностью офлайн)
python scripts/glb_viewer_check.py --url http://127.0.0.1:8790/

# 1-кадровый smoke-рендер Remotion (проверяет бандл Rspack, офлайн-шрифты, inputProps и рендер в Chromium)
python scripts/ci_render_smoke.py

# Аудит кнопок консоли: каждая видимая кнопка/чекбокс каждой вкладки нажимается один раз.
# POST/PUT/DELETE перехватываются и получают мок-ответ (ничего не публикуется и не пишется); отчёт: out/preview/click_audit.json
python scripts/console_click_audit.py --url http://127.0.0.1:8790/

# Резервная копия пользовательских данных вне git (decks, work/ с лицензиями, загрузки, 3D-модели; ключи не копируются)
powershell -ExecutionPolicy Bypass -File scripts\backup_user_data.ps1 -Destination "D:\DUP_backup"
```

Текущий статус CI: `npx tsc --noEmit`, `npx eslint src`, `py_compile`, `ruff --select F`, полный набор **Python unit/gate тестов** в `tests/` (включая живой Playwright-тест записи UI; тест записи в Credential Manager на Linux пропускается) и **1-кадровый smoke-рендер Remotion** (`scripts/ci_render_smoke.py`, он же падает, если во временной папке остался бандл Remotion) запускаются на каждом push/PR в [`.github/workflows/ci.yml`](.github/workflows/ci.yml). Python-зависимости для тестов закреплены в [`requirements-dev.txt`](requirements-dev.txt).

## Документация и экосистема DUP Labs

- **В этом репозитории:** [ARCHITECTURE.md](docs/ARCHITECTURE.md) · [DECK_SCHEMA.md](docs/DECK_SCHEMA.md) · [CHANGELOG.md](CHANGELOG.md) · [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CITATION.cff](CITATION.cff)
- **Смежные репозитории DUP Labs:**
  - [`Gruver87/dup-protocol`](https://github.com/Gruver87/dup-protocol) — промышленный L1 audit-pin (Python + Rust)
  - [`Gruver87/dup-protocol-experimental`](https://github.com/Gruver87/dup-protocol-experimental) — R&D-песочница DUP Protocol
  - [`Gruver87/dup-market-radar`](https://github.com/Gruver87/dup-market-radar) — DUP Market Radar
  - [`Gruver87`](https://github.com/Gruver87) — все проекты DUP Labs (портфолио в профиле со статусом CI и границами честности)

## Лицензии сторонних компонентов

- **Лицензия `dup-presenter`**: MIT (см. [`LICENSE`](LICENSE)). Это лицензия на код и шаблоны проекта, она не даёт прав на Remotion и другие сторонние компоненты.
- **Отказ от ответственности**: программа предоставляется «как есть». Ответственность за контент, права на визуалы, ключи и соблюдение правил платформ несёт пользователь. См. [`DISCLAIMER.md`](DISCLAIMER.md).
- **Remotion**: бесплатная лицензия для физлиц и команд до 3 человек ([remotion.dev/docs/license/pricing](https://www.remotion.dev/docs/license/pricing)). Перед коммерческим использованием проверьте условия Remotion.
- **Silero TTS v5** (MIT), **Kokoro-82M ONNX** (Apache-2.0), **faster-whisper** (MIT), **Edge TTS** (онлайн-сервис Microsoft).
