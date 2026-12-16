<p align="center">
  <a href="https://github.com/Gruver87/dup-presenter">
    <img src="https://raw.githubusercontent.com/Gruver87/Gruver87/main/assets/card-dup-presenter.png" alt="dup-presenter" width="880" />
  </a>
</p>

# DUP Presenter

[![CI](https://github.com/Gruver87/dup-presenter/actions/workflows/ci.yml/badge.svg)](https://github.com/Gruver87/dup-presenter/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/dup-presenter.svg)](https://pypi.org/project/dup-presenter/)
[![Glama](https://glama.ai/mcp/servers/Gruver87/dup-presenter/badges/card.svg)](https://glama.ai/mcp/servers/Gruver87/dup-presenter)
[![Serverdex](https://serverdex.io/brand/badge.svg)](https://serverdex.io/server/io-github-gruver87-dup-presenter?utm_source=badge)

**Декларативный 3D-видеодвижок для разработчиков: JSON/Markdown → озвучка TTS, караоке-субтитры, рендер 3D-слайдов (Remotion 4 + Three.js) и звук −16 LUFS без ручного монтажа.**

Russian guide: [`docs/GETTING_STARTED.ru.md`](docs/GETTING_STARTED.ru.md).

## Что делает

- Собирает презентацию из `decks/<slug>.json` (или Markdown → deck).
- Генерирует голос (Edge / Silero / Kokoro), word-level субтитры, музыку с ducking.
- Рендерит Remotion 4 (16:9 и 9:16), темы и 30 шаблонов слайдов.
- Мастерит аудио до **−16 LUFS**, гоняет Media QA Gate, кладёт Publish Pack (`srt`/`vtt`/chapters/metadata).

## Быстрый старт

```powershell
.\scripts\first_run.ps1
python scripts/console_server.py --open
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render
# → out/studio-universal-demo-v2.mp4
```

Новичкам: [`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md) · Docker: `ghcr.io/gruver87/dup-presenter` · UI: [`docs/CONSOLE.md`](docs/CONSOLE.md).

## Демо (клик по превью → MP4)

Полный каталог и SaaS-деки: [`docs/SHOWCASE.md`](docs/SHOWCASE.md).

### DUP Labs Universe — Director's Cut

| Русская | English |
|---|---|
| [![Universe RU](docs/media/dup-labs-universe-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-labs-universe-director-cut/dup-labs-universe-director-cut.mp4) | [![Universe EN](docs/media/dup-labs-universe-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut-en) |

<details>
<summary>More demos (4 videos)</summary>

### DUP Protocol Cosmos

| Русская | English |
|---|---|
| [![Protocol Cosmos RU](docs/media/dup-protocol-cosmos-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-protocol-cosmos/dup-protocol-cosmos.mp4) | [![Protocol Cosmos EN](docs/media/dup-protocol-cosmos-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-protocol-cosmos/dup-protocol-cosmos-en.mp4) |

### DUP ProofPack cinema

| Русская | English |
|---|---|
| [![ProofPack RU](docs/media/dup-proofpack-cinema-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-proofpack-cinema/dup-proofpack-cinema-ru.mp4) | [![ProofPack EN](docs/media/dup-proofpack-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-proofpack-cinema/dup-proofpack-cinema-en.mp4) |

### DUP BlackBox cinema

[![BlackBox EN](docs/media/dup-blackbox-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-blackbox-cinema/dup-blackbox-cinema-en.mp4)

### DUP Agent Roomba cinema

| Русская | English |
|---|---|
| [![Roomba RU](docs/media/dup-agent-roomba-cinema-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-agent-roomba-cinema/dup-agent-roomba-cinema-ru.mp4) | [![Roomba EN](docs/media/dup-agent-roomba-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-agent-roomba-cinema/dup-agent-roomba-cinema-en.mp4) |

</details>

Локальный smoke: `python scripts/build_deck.py decks/studio-universal-demo-v2.json` (без `--render` — только схема).

## Консоль

| Русский | English |
|---------|---------|
| ![пульт RU](docs/console/console-ru.png) | ![console EN](docs/console/console-en.png) |

## Pipeline

```text
deck JSON/MD → validate → TTS + captions → Remotion render → loudnorm −16 LUFS → Media QA → publish pack
```

Архитектура: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · схема: [`docs/DECK_SCHEMA.md`](docs/DECK_SCHEMA.md).

## MCP (Cursor / Claude)

По умолчанию `--profile core` (**18** инструментов). На первом экране — **основной путь рендера/QA (10)**:

| Tool | Зачем |
|------|--------|
| `list_decks` | Найти deck |
| `draft_from_prompt` | Черновик из брифа |
| `deck_doctor` | Техпроверка |
| `critique_deck` | Креативный разбор |
| `preview_stills` | Кадры до полного рендера |
| `render_deck` | Собрать MP4 |
| `render_status` | Статус рендера |
| `run_media_qa` | Media QA Gate |
| `build_publish_pack` | Текст/метаданные для публикации |
| `make_short_cutdown` | Short из длинного deck |

Полный каталог — **45 tools** / **45** full (`--profile full`). Матрица: [`docs/MCP_TOOL_MAP.md`](docs/MCP_TOOL_MAP.md).

```json
{
  "mcpServers": {
    "dup-presenter": {
      "command": "python",
      "args": ["scripts/mcp_server.py"]
    }
  }
}
```

Или: `uvx dup-presenter` / `pip install dup-presenter` → `dup-presenter` MCP entry.

## Документация

- [`docs/TEMPLATES.md`](docs/TEMPLATES.md) — 30 шаблонов + темы
- [`docs/EXTRAS.md`](docs/EXTRAS.md) — Idea Engine, Thumbnail Studio, Video Pack
- [`docs/CONSOLE.md`](docs/CONSOLE.md) — веб-консоль
- [`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md) — первые шаги
- [`docs/ONE_CLICK.md`](docs/ONE_CLICK.md) — Docker / one-click

Локальные unit-тесты с UI-recorder: `python -m playwright install --with-deps chromium` (как в CI). Без этого один Playwright-тест может упасть с «Executable doesn't exist» — это окружение, не регрессия движка.

## Лицензия

- **Код `dup-presenter`:** MIT ([`LICENSE`](LICENSE)).
- **Remotion:** бесплатно для индивидуальных разработчиков и команд **до 3 человек**; для более крупных команд нужна коммерческая лицензия Remotion ([условия](https://www.remotion.dev/docs/license/pricing)).
- Silero (MIT), Kokoro (Apache-2.0), faster-whisper (MIT); Edge TTS — онлайн-сервис Microsoft.
- Дисклеймер: [`DISCLAIMER.md`](DISCLAIMER.md).
