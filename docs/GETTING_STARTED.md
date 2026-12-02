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

## Three steps

### 1) One-click install + smoke

From the repo root:

```powershell
.\scripts\first_run.ps1
```

What it does (fail-closed):

1. Checks Node + Python  
2. `npm ci`  
3. `pip install -r requirements.txt`  
4. Runs `deck_doctor` on `decks/studio-universal-demo-v2.json`  

Details / Docker: [ONE_CLICK.md](ONE_CLICK.md).

### 2) Open the local console

```powershell
python scripts/console_server.py --open
```

Binds **127.0.0.1 only**. In the console:

- Tab **06 · Help / Справка** — First 10 minutes checklist, docs links, media catalog status, Privacy Lock notes.
- Tab **02 · Editor** → open `studio-universal-demo-v2` (or use **Открыть demo** on the Help tab).
- Studio tools strip: **Deck Doctor** / **Claim Audit** before render; **Translate** / **Brand kit** default dry-run (check **write** to save).
- Media Hub → **B-roll / Coverr / local pack** → search → **Вставить в слайд**; **Статус каталога** (`/api/media/catalog`).
- Cinema Oneshot is async (HTTP 202 → Live Log); UI exposes `plan_source` / `plan_script` / Privacy Lock `offline_only` — see [guides/CINEMA_ONESHOT.md](guides/CINEMA_ONESHOT.md).

### 3) Render the demo (~1 minute of video)

```powershell
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render
```

When it finishes, look in:

| Artifact | Path |
|----------|------|
| Master MP4 | `out/studio-universal-demo-v2.mp4` |
| Media QA | `out/studio-universal-demo-v2_qa.json` |
| Captions / chapters / publish text | `out/studio-universal-demo-v2.*` (`.srt` / `.vtt` / `_chapters.txt` / …) |

Offline Privacy Lock (no network TTS / stock):

```powershell
python scripts/build_deck.py decks/studio-universal-demo-v2.json --offline-only --render
```

## What next

| Want | Do |
|------|----|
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
