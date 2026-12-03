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

## Happy path (выбери один)

| Путь | Команда | Результат |
|------|---------|-----------|
| **A · Host** | `.\scripts\first_run.ps1` | deps + smoke `deck_doctor` |
| **A2 · Offline MP4** | `.\scripts\first_run.ps1 -SkipNpm -OfflineDemo` | демо MP4 **без cloud-ключей** |
| **B · Docker UI** | `.\scripts\docker_console.ps1` (pull `ghcr.io/gruver87/dup-presenter:full`) | консоль **http://127.0.0.1:8787** |
| **B2 · только MCP** | `docker run -i --rm ghcr.io/gruver87/dup-presenter:lite` | MCP stdio без клона |

Подробнее: [ONE_CLICK.md](ONE_CLICK.md). Без `.exe`; нужен Docker Desktop. Пакет GHCR должен быть public для анонимного pull.

### 1) One-click установка + smoke (путь A)

```powershell
.\scripts\first_run.ps1
```

Fail-closed: Node/Python → `npm ci` → `pip` → `deck_doctor` на `studio-universal-demo-v2`.

### 2) Консоль

Host (порт **8790**): `python scripts/console_server.py --open`  
Docker (порт **8787**): `.\scripts\docker_console.ps1`

Вкладка **06 · Справка** → **Открыть demo** → Deck Doctor → сборка. Cinema/Coverr — только с ключами + egress.

### 3) Рендер демо

Privacy Lock (рекомендуемый первый MP4):

```powershell
.\scripts\first_run.ps1 -SkipNpm -OfflineDemo
```

| Артефакт | Путь |
|----------|------|
| Master MP4 | `out/studio-universal-demo-v2.mp4` |
| Media QA | `out/studio-universal-demo-v2_qa.json` |

## Дальше

| Задача | Действие |
|--------|----------|
| Short 9:16 | `make_cutdown.py` → рендер `*-short.json` |
| SaaS / светлый корпоративный вид | Деки `saas-product-demo`, `saas-feature-launch`, `saas-changelog`, `saas-tutorial` — или пресет `saas_product` / brand kit `saas-clean` (консоль Edit). Вертикаль: `creator_clean`. Инвестор light: `tech_pitch` / `investor-clean`. |
| HQ | `--hq` |
| MCP / агент | [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md) |
| Ошибки | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) · [GLOSSARY.md](GLOSSARY.md) |

Это локальная студия, не SaaS. Лицензия Remotion и procurement — [FOR_COMPANIES.md](FOR_COMPANIES.md). Soak / mainnet claims для Presenter запрещены.

EN: [GETTING_STARTED.md](GETTING_STARTED.md).
