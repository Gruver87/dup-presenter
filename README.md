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

**English** | [Русский](README.ru.md)

**Declarative 3D video engine for developers: JSON/Markdown to TTS voice, karaoke captions, Remotion 4 + Three.js slide render, and −16 LUFS audio, without manual editing.**

## What it does

- Builds a presentation from `decks/<slug>.json` (or Markdown to a deck).
- Generates voice (Edge / Silero / Kokoro), word-level captions, and music with ducking.
- Renders Remotion 4 in 16:9, 9:16, and 1:1, with themes and 30 slide templates.
- Masters audio to **−16 LUFS**, runs the Media QA Gate, and writes a Publish Pack (`srt`/`vtt`/chapters/metadata).

## Quick start

```powershell
.\scripts\first_run.ps1
python scripts/console_server.py --open
# http://127.0.0.1:8790
# Windows: START_STUDIO.bat
```

The console opens in Simple Wizard. The ready-example button loads `decks/ru-quickstart.json`. **Pro / Engineer** opens the full studio. `ready=false` is normal and is not a PASS.

### Short cycle: brief to stills to draft to master

Commands match `scripts/draft_from_prompt.py` and `scripts/build_deck.py`:

```powershell
# 1) Draft a deck from a prompt (offline template, no LLM)
python scripts/draft_from_prompt.py "SaaS launch in 90 seconds" --lang en --mode template --write --overwrite
# → decks/<slug>.json + deck_doctor estimates

# 2) Fast still preview (needs Node / Remotion)
python scripts/build_deck.py decks/<slug>.json --preview-stills --offline-only
# → out/<slug>_stills/

# 3) Fast draft MP4 (0.5×, does not replace the master)
python scripts/build_deck.py decks/<slug>.json --render --draft --offline-only
# → out/<slug>_draft.mp4

# 4) Final 1080p master
python scripts/build_deck.py decks/<slug>.json --render --offline-only --overwrite
# → out/<slug>.mp4
```

Demo path after `first_run`:

```powershell
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render --offline-only --overwrite
# → out/studio-universal-demo-v2.mp4
```

New here: [`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md) · UI: [`docs/CONSOLE.md`](docs/CONSOLE.md).

### Hardware and run modes

Local MP4 needs **Node.js 22**, **Python 3.12+**, and **FFmpeg** on `PATH` ([`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md)). The default path is **this computer**. Paid API keys are optional. Pass `--offline-only` to keep TTS and stock on disk.

| Mode | What runs | Flags that already exist |
|------|-----------|--------------------------|
| First look | Stills, then a 0.5× draft that does not replace the master | `--preview-stills`, `--render --draft` |
| Laptop / iGPU | Same Remotion path; worker count is capped from free RAM and from the absence of a discrete GPU | `--concurrency auto` (CLI default). Use `--concurrency 1` if the machine swaps |
| Local master | Full 1080p Remotion render on the host | `--render --offline-only --overwrite` |
| Docker `full` | Node + Chromium inside the image, still local | [`docs/ONE_CLICK.md`](docs/ONE_CLICK.md) |

`--hw-accel auto` uses Intel Quick Sync for the ffmpeg pass when a one-frame test succeeds; otherwise libx264. Network TTS, stock, and paid vendors are optional and stay behind console power modes. This repository has no hosted cloud MP4 renderer.

Windows portable `.exe` is a launcher. It does **not** contain Chromium, Node.js, or Remotion; those stay on the host (or Docker `full`). Doctor probes host Node / FFmpeg / `node_modules`. Details: [`docs/ONE_CLICK.md`](docs/ONE_CLICK.md) § E.

### Install

| Method | Command / artifact |
|--------|-------------------|
| PyPI / uv | `pip install dup-presenter` · `uvx dup-presenter` (MCP) · `dup-presenter-console` |
| Docker | `ghcr.io/gruver87/dup-presenter` (`lite` / `full`) — [`docs/ONE_CLICK.md`](docs/ONE_CLICK.md) |
| Windows portable | `.\scripts\build_zip.ps1` → `dist/dup-presenter-*-win-portable.zip` (small `.exe`, **no** Chromium inside) — [`docs/ONE_CLICK.md`](docs/ONE_CLICK.md) § E |

## MCP (Cursor / Claude)

Default `--profile core` (**18** tools). The first screen lists the **main render/QA path (10)**:

| Tool | Purpose |
|------|--------|
| `list_decks` | Find a deck |
| `draft_from_prompt` | Draft from a brief |
| `deck_doctor` | Technical check |
| `critique_deck` | Creative review |
| `preview_stills` | Stills before a full render |
| `render_deck` | Build the MP4 |
| `render_status` | Render status |
| `run_media_qa` | Media QA Gate |
| `build_publish_pack` | Publish text and metadata |
| `make_short_cutdown` | Short cut from a long deck |

Full catalog: **49 tools** / **49** full (`--profile full`). Matrix: [`docs/MCP_TOOL_MAP.md`](docs/MCP_TOOL_MAP.md).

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

Or: `uvx dup-presenter` / `pip install dup-presenter` → `dup-presenter` MCP entry.

## Demos (click a preview to open the MP4)

Full catalog and SaaS decks: [`docs/SHOWCASE.md`](docs/SHOWCASE.md).

### DUP Labs Universe — Director's Cut

| Russian | English |
|---|---|
| [![Universe RU](docs/media/dup-labs-universe-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-labs-universe-director-cut/dup-labs-universe-director-cut.mp4) | [![Universe EN](docs/media/dup-labs-universe-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/tag/media-dup-labs-universe-director-cut-en) |

<details>
<summary>More demos (4 videos)</summary>

### DUP Protocol Cosmos

| Russian | English |
|---|---|
| [![Protocol Cosmos RU](docs/media/dup-protocol-cosmos-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-protocol-cosmos/dup-protocol-cosmos.mp4) | [![Protocol Cosmos EN](docs/media/dup-protocol-cosmos-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-protocol-cosmos/dup-protocol-cosmos-en.mp4) |

### DUP ProofPack cinema

| Russian | English |
|---|---|
| [![ProofPack RU](docs/media/dup-proofpack-cinema-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-proofpack-cinema/dup-proofpack-cinema-ru.mp4) | [![ProofPack EN](docs/media/dup-proofpack-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-proofpack-cinema/dup-proofpack-cinema-en.mp4) |

### DUP BlackBox cinema

[![BlackBox EN](docs/media/dup-blackbox-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-blackbox-cinema/dup-blackbox-cinema-en.mp4)

### DUP Agent Roomba cinema

| Russian | English |
|---|---|
| [![Roomba RU](docs/media/dup-agent-roomba-cinema-ru-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-agent-roomba-cinema/dup-agent-roomba-cinema-ru.mp4) | [![Roomba EN](docs/media/dup-agent-roomba-cinema-en-thumb.jpg)](https://github.com/Gruver87/dup-presenter/releases/download/media-dup-agent-roomba-cinema/dup-agent-roomba-cinema-en.mp4) |

</details>

Local smoke: `python scripts/build_deck.py decks/studio-universal-demo-v2.json` (without `--render`, schema only).

## Console

| Russian | English |
|---------|---------|
| ![07 · editing studio: MP4 export with ProofPack seal (RU)](docs/console/console-ru.png) | ![07 · editing studio: MP4 export with ProofPack seal (EN)](docs/console/console-en.png) |

## Pipeline

```text
deck JSON/MD → validate → TTS + captions → Remotion render → loudnorm −16 LUFS → Media QA → publish pack
```

Architecture: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) · schema: [`docs/DECK_SCHEMA.md`](docs/DECK_SCHEMA.md).

## Documentation

- [`docs/TEMPLATES.md`](docs/TEMPLATES.md) — 30 templates and themes
- [`docs/EXTRAS.md`](docs/EXTRAS.md) — Idea Engine, Thumbnail Studio, Video Pack
- [`docs/CONSOLE.md`](docs/CONSOLE.md) — web console
- [`docs/GETTING_STARTED.md`](docs/GETTING_STARTED.md) — first steps
- [`docs/ONE_CLICK.md`](docs/ONE_CLICK.md) — Docker / one-click

Local unit tests that use the UI recorder: `python -m playwright install --with-deps chromium` (same as CI). Without that, one Playwright test can fail with “Executable doesn't exist”. That is the environment, not an engine regression.

## License

- **`dup-presenter` code:** MIT ([`LICENSE`](LICENSE)).
- **Remotion:** free for individual developers and teams of **up to 3 people**; larger teams need a commercial Remotion license ([terms](https://www.remotion.dev/docs/license/pricing)).
- Silero (MIT), Kokoro (Apache-2.0), faster-whisper (MIT); Edge TTS is a Microsoft online service.
- Disclaimer: [`DISCLAIMER.md`](DISCLAIMER.md).
