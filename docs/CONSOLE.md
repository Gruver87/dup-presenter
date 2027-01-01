# DUP Presenter console — how to use

**Local studio console.**  
`python scripts/console_server.py --port 8790` → http://127.0.0.1:8790/

Windows one-click: double-click `START_STUDIO.bat`.
Docker: `.\scripts\docker_console.ps1` → http://127.0.0.1:8787/

`powershell -NoProfile -File scripts/doctor_env.ps1` checks the local planner model, Node/Remotion 4, FFmpeg, TTS, and Playwright Chromium. The Simple Wizard shows the same five nodes and stays `ready=false`.

The console opens in **Simple Wizard** on every load: idea and director → visual storyboard → CPU video build and Media QA. The top status bar stays visible in both modes. The three buttons **Этот компьютер / Интернет бесплатно / Платно после цены** set the same state as the sidebar internet switch: local turns the internet off, the other two turn it on, and paid services stay closed until the price window. Choose **Pro / Engineer** to open the full studio. The Wizard uses `dup-presenter` when that model is installed; otherwise it uses an installed local chat model such as `qwen2.5:7b`. If no local model answers, it builds an offline template and keeps that reason on the storyboard step. Repeating the same topic opens the saved deck. **Открыть готовый пример** loads `decks/ru-quickstart.json`. The build step shows elapsed seconds from the job clock. **Сделать новую раскадровку** writes a new slug. A blank or single-colour draft is refused before the master MP4. If the build stops, the wizard shows the error text and the draft preview. Rendering stays local CPU for integrated-graphics PCs.

| Русский | English |
|---------|---------|
| ![07 · монтажная студия: экспорт MP4 с печатью ProofPack (RU)](console/console-ru.png) | ![07 · editing studio: MP4 export with ProofPack seal (EN)](console/console-en.png) |

| 02 · Редактор (RU) | 02 · Editor (EN) |
|--------------------|------------------|
| ![редактор RU](console/console-editor-ru.png) | ![editor EN](console/console-editor-en.png) |

Screenshots: `docs/console/console-{ru,en}.png` + `console-editor-{ru,en}.png` from live `:8790` (0.1.48). They show the older chrome. Current load opens **Simple Wizard**.

## Order

1. **Simple Wizard** — write a topic, pick aspect, speaker, and one of four director archetypes; review the varied slide storyboard; build and download the MP4.
2. **Pro / Engineer** — opens the full studio. **Выбрать папку… / Browse folder…** — native Windows folder dialog fills a real path
   (browser cannot invent `D:\`). On POSIX paste the path by hand.
3. **01 · Новый ролик** — slug / slides / voice / provider → build. The product panel on this tab lists formats, caption clearance, plate files, and vendor packs from `/api/product/status`. `ready` stays false.
4. **02 · Редактор** — deck edits, draft render, AI revision. Format may be 16:9, 9:16, or 1:1.
5. **03 · Склейка** / **04 · Лог** / **05 · 3D Studio** as needed.
6. **08 · Справка** — first 10 minutes + Scratch map (`decks/` · `out/` · `work/`).
7. Chrome: RU/EN/ES/PT/DE, dark/light/system, regular/compact, world clocks.
   Studio field labels stay mostly RU/EN; ES/PT/DE cover shell chrome.

Media QA `hard_fails=0` is an integrity check. A master whose interior frames are all one colour fails `picture_present`. `POST /api/qa` writes `out/<slug>_qa.json` from the resolved deck of that same slug.
Host must be `127.0.0.1` / `localhost`; POSTs refuse foreign Origin / cross-site.
Frame embedding denied (`X-Frame-Options: DENY`).

Stays in CLI / MCP (not duplicated as shell chrome): full cinema oneshot flags,
MCP tool map, farm, privacy-lock egress approve, Media QA matrix.
