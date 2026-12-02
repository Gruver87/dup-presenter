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

## Три шага

### 1) One-click установка + smoke

Из корня репозитория:

```powershell
.\scripts\first_run.ps1
```

Fail-closed: Node/Python → `npm ci` → `pip install -r requirements.txt` → `deck_doctor` на `decks/studio-universal-demo-v2.json`.

Подробнее / Docker: [ONE_CLICK.md](ONE_CLICK.md).

### 2) Локальная консоль

```powershell
python scripts/console_server.py --open
```

Только **127.0.0.1**.

### 3) Рендер демо (~1 минута видео)

```powershell
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render
```

Результат:

| Артефакт | Путь |
|----------|------|
| Master MP4 | `out/studio-universal-demo-v2.mp4` |
| Media QA | `out/studio-universal-demo-v2_qa.json` |
| Субтитры / главы / publish | `out/studio-universal-demo-v2.*` |

Privacy Lock:

```powershell
python scripts/build_deck.py decks/studio-universal-demo-v2.json --offline-only --render
```

## Дальше

| Задача | Действие |
|--------|----------|
| Short 9:16 | `make_cutdown.py` → рендер `*-short.json` |
| HQ | `--hq` |
| MCP / агент | [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md) |
| Ошибки | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) · [GLOSSARY.md](GLOSSARY.md) |

Это локальная студия, не SaaS. Лицензия Remotion и procurement — [FOR_COMPANIES.md](FOR_COMPANIES.md). Soak / mainnet claims для Presenter запрещены.

EN: [GETTING_STARTED.md](GETTING_STARTED.md).
