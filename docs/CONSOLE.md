# DUP Presenter console — how to use

**Local studio console.**  
`python scripts/console_server.py --port 8790` → http://127.0.0.1:8790/  
Docker: `.\scripts\docker_console.ps1` → http://127.0.0.1:8787/

| Русский | English |
|---------|---------|
| ![07 · монтажная студия: экспорт MP4 с печатью ProofPack (RU)](console/console-ru.png) | ![07 · editing studio: MP4 export with ProofPack seal (EN)](console/console-en.png) |

| 02 · Редактор (RU) | 02 · Editor (EN) |
|--------------------|------------------|
| ![редактор RU](console/console-editor-ru.png) | ![editor EN](console/console-editor-en.png) |

Screenshots: `docs/console/console-{ru,en}.png` + `console-editor-{ru,en}.png` from live `:8790` (0.1.48). UI chrome.

## Order

1. **Выбрать папку… / Browse folder…** — native Windows folder dialog fills a real path
   (browser cannot invent `D:\`). On POSIX paste the path by hand.
2. **01 · Новый ролик** — slug / slides / voice / provider → build. The product panel on this tab lists formats, caption clearance, plate files, and vendor packs from `/api/product/status`. `ready` stays false.
3. **02 · Редактор** — deck edits, draft render, AI revision. Format may be 16:9, 9:16, or 1:1.
4. **03 · Склейка** / **04 · Лог** / **05 · 3D Studio** as needed.
5. **06 · Справка** — first 10 minutes + Scratch map (`decks/` · `out/` · `work/`).
6. Chrome: RU/EN/ES/PT/DE, dark/light/system, regular/compact, world clocks.
   Studio field labels stay mostly RU/EN; ES/PT/DE cover shell chrome.

Media QA `hard_fails=0` is an integrity check.
Host must be `127.0.0.1` / `localhost`; POSTs refuse foreign Origin / cross-site.
Frame embedding denied (`X-Frame-Options: DENY`).

Stays in CLI / MCP (not duplicated as shell chrome): full cinema oneshot flags,
MCP tool map, farm, privacy-lock egress approve, Media QA matrix.
