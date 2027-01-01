# Быстрый старт — первые 10 минут (Windows)

Цель: клон → установка → консоль → рендер демо-деки → MP4 в `out/`.

Опыт Remotion не нужен. Полный каталог CLI — в корневом [README.ru.md](../README.ru.md); здесь только короткий путь.

## Требования

| Инструмент | Версия | Заметки |
|------------|--------|---------|
| Git | актуальный | Клон [`Gruver87/dup-presenter`](https://github.com/Gruver87/dup-presenter) |
| Node.js | **22** LTS | Тулчейн Remotion |
| Python | **3.12+** | CLI, консоль, MCP |
| FFmpeg | в `PATH` | Loudnorm / Media QA |

Опционально: TTS-пины (`requirements-tts.txt`) — флаг `-WithTts` у first-run.

## Runtime vs doctor vs Media QA (прочитай один раз)

В бете часто путают три разных проверки:

| Проверка | На какой вопрос отвечает | Типичная команда | Красный = |
|----------|--------------------------|------------------|-----------|
| **Runtime / хост** | Стоят ли Node, Python, npm-deps, FFmpeg, чтобы инструменты вообще стартовали? | `.\scripts\first_run.ps1` (часть установки) | Доустанови инструмент / повтори install — **не** «сломан слайд» |
| **`deck_doctor`** | Готова ли **эта колода** к рендеру (схема, скрины, файл музыки на диске, cinema coverage)? | `python scripts/deck_doctor.py decks/<slug>.json` · консоль **Deck Doctor** | Чини **ассеты / JSON колоды** — runtime может быть зелёным, а doctor красным |
| **Media QA** | Прошёл ли **готовый MP4** по громкости / потокам / blackdetect / bitrate? | после `--render` → `out/<slug>_qa.json` | Чини рендер/звук — doctor мог быть зелёным |

`deck_doctor` — это **не** «установлен ли Remotion?» и **не** креативная критика. Зелёный doctor ⇒ можно стартовать render; это **не** обещание, что MP4 пройдёт Media QA.

### Нет саундтрека vs нет runtime

Сток-деки (в т.ч. `studio-universal-demo-v2`) могут ссылаться на файл в `assets/music/`. Если файла нет, **doctor падает fail-closed** (ненулевой exit, без «почти зелёного» MP4). Это пропуск **ассета колоды**, а не «сломался Windows runtime».

Что делать:

1. Предпочесть **`decks/windows-quickstart.json`** (музыка выкл.) через `-OfflineDemo` ниже, или русский близнец **`decks/ru-quickstart.json`** (Silero Eugene, музыка выкл., karaoke), или  
2. Выключить музыку в JSON (`music.enabled: false`) и сделать первый win на локальной narration, или  
3. Положить трек в `assets/music/` и снова doctor (нужно для `studio-universal-demo-v2`).

Если нет самого Node/Python, ошибка будет **до** осмысленного doctor по слайдам — сначала путь A.

## Happy path (выбери один)

| Путь | Команда | Результат |
|------|---------|-----------|
| **A · Host** | `.\scripts\first_run.ps1` | deps + smoke `deck_doctor` на `windows-quickstart` |
| **A2 · Offline MP4** | `.\scripts\first_run.ps1 -SkipNpm -OfflineDemo` | `out/windows-quickstart.mp4` **без cloud-ключей и без stock-трека** |
| **B · Docker UI** | `.\scripts\docker_console.ps1` (pull `ghcr.io/gruver87/dup-presenter:full`) | консоль **http://127.0.0.1:8787** |
| **B2 · только MCP** | `docker run -i --rm ghcr.io/gruver87/dup-presenter:lite` | MCP stdio без клона |

Подробнее: [ONE_CLICK.md](ONE_CLICK.md). Без `.exe`; нужен Docker Desktop. Пакет GHCR должен быть public для анонимного pull.

### 1) One-click установка + smoke (путь A)

```powershell
.\scripts\first_run.ps1
```

Fail-closed: Node/Python → `npm ci` → `pip` → `deck_doctor` на `windows-quickstart` (музыка выкл.). Cinema-демо soft-check; ему нужен `assets/music/` (треки в gitignore).

### 2) Консоль

Host (порт **8790**): `python scripts/console_server.py --open`  
Windows: двойной щелчок по `START_STUDIO.bat`  
Docker (порт **8787**): `.\scripts\docker_console.ps1`

| Русский | English |
|---------|---------|
| ![07 · монтажная студия: экспорт MP4 с печатью ProofPack (RU)](console/console-ru.png) | ![07 · editing studio: MP4 export with ProofPack seal (EN)](console/console-en.png) |

| 02 · Редактор (RU) | 02 · Editor (EN) |
|--------------------|------------------|
| ![редактор RU](console/console-editor-ru.png) | ![editor EN](console/console-editor-en.png) |

[CONSOLE.md](CONSOLE.md). Консоль открывается в **простом мастере**. **Открыть готовый пример** загружает `ru-quickstart`. **Pro / Engineer** открывает полную студию, где путь `windows-quickstart` → Deck Doctor → сборка остаётся. Cinema/Coverr — только с ключами + egress.

### 3) Рендер Windows quickstart (рекомендуемый первый MP4)

Privacy Lock — без cloud-ключей и без stock-саундтрека:

```powershell
.\scripts\first_run.ps1 -SkipNpm -OfflineDemo
# то же:
python scripts/build_deck.py decks/windows-quickstart.json --offline-only --render
```

| Артефакт | Путь |
|----------|------|
| Master MP4 | `out/windows-quickstart.mp4` |
| Media QA | `out/windows-quickstart_qa.json` |

### 4) Cinema — второй шаг (после quickstart)

`studio-universal-demo-v2` ждёт локальный саундтрек. Файлы в `assets/music/` в **gitignore** — чистый клон упадёт на `deck_doctor` по этой колоде, пока не положишь трек. Это пропуск ассета колоды, не «сломался Windows runtime».

1. Возьми имя файла из деки (`music.file` — сейчас `atlasaudio-epic-emotional-640150.mp3`).
2. Положи совпадающий файл в `assets/music/<это-имя>` (Pixabay / catalog CC ок; бинарники в git не коммитить).
3. Doctor, затем offline-рендер:

```powershell
python scripts/deck_doctor.py decks/studio-universal-demo-v2.json
python scripts/build_deck.py decks/studio-universal-demo-v2.json --offline-only --render
```

| Артефакт | Путь |
|----------|------|
| Master MP4 | `out/studio-universal-demo-v2.mp4` |
| Media QA | `out/studio-universal-demo-v2_qa.json` |

### Cinema Stage (стилизованные 3D-хосты)

Это **не** фотореал HeyGen/Synthesia. Локальные Nova/Atlas + lip-sync на WAV:

```powershell
python scripts/starter_actors.py
python scripts/build_deck.py decks/cinema-stage-demo.json --offline-only --render --overwrite
```

Полностью (EN): [CINEMA_STAGE_HOSTS.md](CINEMA_STAGE_HOSTS.md).

## Дальше

| Задача | Действие |
|--------|----------|
| Cinema Stage hosts | [CINEMA_STAGE_HOSTS.md](CINEMA_STAGE_HOSTS.md) · `starter_actors.py` → `cinema-stage-demo` |
| Short 9:16 | `make_cutdown.py` → рендер `*-short.json` |
| SaaS / светлый корпоративный вид | Деки `saas-product-demo`, `saas-feature-launch`, `saas-changelog`, `saas-tutorial` — или пресет `saas_product` / brand kit `saas-clean` (консоль Edit). Вертикаль: `creator_clean`. Инвестор light: `tech_pitch` / `investor-clean`. |
| HQ | `--hq` |
| MCP / агент | [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md) |
| Ошибки | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) · [GLOSSARY.md](GLOSSARY.md) |

Это локальная студия, не SaaS. Лицензия Remotion и procurement — [FOR_COMPANIES.md](FOR_COMPANIES.md). Soak / mainnet claims для Presenter запрещены.

EN: [GETTING_STARTED.md](GETTING_STARTED.md).
