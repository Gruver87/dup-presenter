# Getting started — first 10 minutes (Windows-first)

Goal: clone → install → open console → render the demo deck → see an MP4 in `out/`.

No Remotion experience required. Full CLI catalog stays in the root [README](../README.md); this page is the short path only.

## Prerequisites

| Tool | Version | Notes |
|------|---------|--------|
| Git | any recent | Clone [`Gruver87/dup-presenter`](https://github.com/Gruver87/dup-presenter) |
| Node.js | **22** LTS | Remotion render toolchain |
| Python | **3.12+** | Studio CLI, console, MCP |
| FFmpeg | on `PATH` | Loudnorm / Media QA (imageio-ffmpeg covers many paths; system ffmpeg preferred for QA) |

Optional: Edge / Kokoro / Silero TTS pins via `requirements-tts.txt` (pass `-WithTts` to first-run).

## Runtime vs doctor vs Media QA (read this once)

Beta testers often mix these up. They are **three different gates**:

| Gate | Question it answers | Typical command | Fail means |
|------|---------------------|-----------------|------------|
| **Runtime / host** | Is Node, Python, npm deps, FFmpeg installed so tools can start? | `.\scripts\first_run.ps1` (install half) | Fix the missing tool version / re-run install — **not** a bad slide |
| **`deck_doctor`** | Is **this deck** ready to render (schema, screens, music file on disk, cinema coverage)? | `python scripts/deck_doctor.py decks/<slug>.json` · console **Deck Doctor** | Fix **deck assets / JSON** — runtime can be fine and doctor still red |
| **Media QA** | Did the **finished MP4** pass loudness / streams / blackdetect / bitrate? | runs after `--render` → `out/<slug>_qa.json` | Fix render/audio settings — doctor may have been green |

`deck_doctor` is **not** “is Remotion installed?” and **not** creative critique. Green doctor ⇒ safe to start render; it does **not** claim the MP4 will pass Media QA.

### Missing soundtrack vs missing runtime

Stock decks (including `studio-universal-demo-v2`) may reference a file under `assets/music/`. If that file is absent, **doctor fails closed** (exit non-zero, no near-green MP4). That is a **deck asset** miss, not “Windows runtime broken.”

Ways forward:

1. Prefer **`decks/windows-quickstart.json`** (music off — clean clone friendly) via `-OfflineDemo` below, or the Russian twin **`decks/ru-quickstart.json`** (Silero Eugene, music off, karaoke), or  
2. Disable deck music in JSON (`music.enabled: false`) and use local narration only, or  
3. Place the expected track under `assets/music/` and re-run doctor (needed for `studio-universal-demo-v2`).

If Node/Python themselves are missing, errors appear **before** doctor meaningfully talks about slides — install via path A first.

## Happy path (pick one)

| Path | Command | Result |
|------|---------|--------|
| **A · Host install** | `.\scripts\first_run.ps1` | deps + `deck_doctor` on `windows-quickstart` |
| **A2 · Offline MP4** | `.\scripts\first_run.ps1 -SkipNpm -OfflineDemo` | `out/windows-quickstart.mp4`, **no cloud keys**, **no stock music file** |
| **B · Docker console** | `.\scripts\docker_console.ps1` (pulls `ghcr.io/gruver87/dup-presenter:full`) | UI at **http://127.0.0.1:8787** |
| **B2 · MCP only** | `docker run -i --rm ghcr.io/gruver87/dup-presenter:lite` | MCP stdio, no clone |

Details: [ONE_CLICK.md](ONE_CLICK.md). No `.exe`; needs Docker Desktop. GHCR package must be public for anonymous pull.

### 1) One-click install + smoke (path A)

```powershell
.\scripts\first_run.ps1
```

Fail-closed: Node 22 + Python → `npm ci` → `pip install -r requirements.txt` → `deck_doctor` on `windows-quickstart` (music off). Cinema demo is soft-checked; it needs `assets/music/` on disk because those tracks are gitignored.

### 2) Open the local console

Host (default port **8790**):

```powershell
python scripts/console_server.py --open
# Windows: double-click START_STUDIO.bat
```

Docker (port **8787**): `.\scripts\docker_console.ps1` — binds published as `127.0.0.1:8787` only.

| Русский | English |
|---------|---------|
| ![07 · монтажная студия: экспорт MP4 с печатью ProofPack (RU)](console/console-ru.png) | ![07 · editing studio: MP4 export with ProofPack seal (EN)](console/console-en.png) |

| 02 · Editor (RU) | 02 · Editor (EN) |
|------------------|------------------|
| ![editor RU](console/console-editor-ru.png) | ![editor EN](console/console-editor-en.png) |

[CONSOLE.md](CONSOLE.md). The console opens in **Simple Wizard**. **Открыть готовый пример** loads `ru-quickstart`. **Pro / Engineer** opens the full studio, where `windows-quickstart` → Deck Doctor → render still works. Cinema Oneshot / Coverr need keys + egress — see [guides/CINEMA_ONESHOT.md](guides/CINEMA_ONESHOT.md).

### 3) Render the Windows quickstart (recommended first MP4)

Privacy Lock — no cloud keys, no stock soundtrack file:

```powershell
.\scripts\first_run.ps1 -SkipNpm -OfflineDemo
# same as:
python scripts/build_deck.py decks/windows-quickstart.json --offline-only --render
```

| Artifact | Path |
|----------|------|
| Master MP4 | `out/windows-quickstart.mp4` |
| Media QA | `out/windows-quickstart_qa.json` |
| Captions / chapters / publish text | `out/windows-quickstart.*` |

### 4) Cinema second step (after quickstart)

`studio-universal-demo-v2` expects a local soundtrack. Tracks under `assets/music/` are **gitignored** — a clean clone will fail `deck_doctor` on that deck until you add the file. That is a deck-asset miss, not a broken Windows runtime.

1. Read the filename from the deck (`music.file` — currently `atlasaudio-epic-emotional-640150.mp3`).
2. Place a matching file at `assets/music/<that-filename>` (Pixabay / catalog CC track is fine; do not commit binaries).
3. Confirm doctor, then render offline:

```powershell
python scripts/deck_doctor.py decks/studio-universal-demo-v2.json
python scripts/build_deck.py decks/studio-universal-demo-v2.json --offline-only --render
```

| Artifact | Path |
|----------|------|
| Master MP4 | `out/studio-universal-demo-v2.mp4` |
| Media QA | `out/studio-universal-demo-v2_qa.json` |

Still stuck on doctor vs runtime? Re-read the table above, then [TROUBLESHOOTING.md](TROUBLESHOOTING.md).

## What next

| Want | Do |
|------|----|
| **Cinema Stage hosts** (stylized 3D, not HeyGen) | [CINEMA_STAGE_HOSTS.md](CINEMA_STAGE_HOSTS.md) · `python scripts/starter_actors.py` then render `decks/cinema-stage-demo.json` |
| **VRM / RPM import** (local Stage) | [AVATAR_VRM_IMPORT.md](AVATAR_VRM_IMPORT.md) · `python scripts/import_rpm_actor.py <file.vrm>` |
| **HeyGen BYO** (opt-in photoreal) | [AVATAR_HEYGEN.md](AVATAR_HEYGEN.md) · key + egress APPROVE + `heygen_phase2_lab.py` · MCP `avatar_lab_status` |
| Vertical Short | `python scripts/make_cutdown.py decks/studio-universal-demo-v2.json` then render the `*-short.json` |
| SaaS / light corporate look | Decks: `saas-product-demo`, `saas-feature-launch`, `saas-changelog`, `saas-tutorial` — or apply preset `saas_product` / brand kit `saas-clean` (console Edit). Vertical: `creator_clean`. Investor light: `tech_pitch` / `investor-clean`. |
| HQ master | add `--hq` to `build_deck.py --render` |
| Agent / MCP | [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md) · root README MCP section · Skill `skills/dup-presenter/` |
| Stuck | [TROUBLESHOOTING.md](TROUBLESHOOTING.md) · [GLOSSARY.md](GLOSSARY.md) |
| Recruiter / company | [FOR_RECRUITERS.md](FOR_RECRUITERS.md) · [FOR_COMPANIES.md](FOR_COMPANIES.md) |

## Honest limits

- This is a **local** studio, not a hosted SaaS.  
- Remotion has its **own** commercial license for some use cases — see [FOR_COMPANIES.md](FOR_COMPANIES.md).  
- Do not treat demo marketing decks as L1 / mainnet evidence. Soak / mainnet language is out of scope for Presenter.

Русская версия: [GETTING_STARTED.ru.md](GETTING_STARTED.ru.md).
