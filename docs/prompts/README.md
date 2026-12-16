# Mood prompts for agents (Presenter-native)

This is **not** a pile of 500 prompts. It is **10 mood packs** that map to real Presenter levers: `theme`, `director_preset`, `ALLOWED_TYPES`, Idea Engine genres, and Agent Video Factory.

## How to use

1. Pick a mood in [`CATALOG.md`](CATALOG.md).
2. Read `PROMPT.md` in that folder (then `STYLE.md`, `STORY.md`, `QUALITY.md`).
3. Build a **valid** deck via factory / MCP — do **not** invent slide types.

## Agent command

> Take prompts from `docs/prompts/<mood>/` and assemble a video for that mood.

## What the agent must do

1. Read `CATALOG.md` → choose mood.
2. Read `docs/prompts/<mood>/PROMPT.md` (+ STYLE / STORY / QUALITY).
3. Draft with MCP `draft_from_prompt` or CLI:

```powershell
python scripts/agent_video_factory.py "<brief from STORY>" --profile <factory profile from STYLE> --write
```

Or: `draft_from_prompt` with Idea Engine `genre` from STYLE.

4. `deck_doctor` → optional `preview_stills` → `render_deck` → `run_media_qa`.
5. Creative checklist = QUALITY.md **before** render; hard gate = Media QA **after** (`hard_fails=0` for that file).

Guide: [`docs/guides/AGENT_VIDEO_FACTORY.md`](../guides/AGENT_VIDEO_FACTORY.md) · schema: [`docs/DECK_SCHEMA.md`](../DECK_SCHEMA.md).

## What NOT to do

- Do **not** create `decks/<mood>.json` stubs with fake `scenes[]`, `hyperframes`, or `kinetic_typography` — those are not Presenter.
- Do **not** invent `ALLOWED_TYPES` or GPU-only particle pipelines.
- Do **not** treat QUALITY.md as Media QA PASS.
- Do **not** confuse **mood** (this folder) with Idea Engine **genre** (`investor_pitch`, `short_60s`, …) — both are listed in each STYLE.
- Do **not** add a HyperFrames / dual-engine hybrid (`--hybrid`, per-scene ffmpeg concat). Presenter is Remotion-only; see Explicit non-goals in [`PLATFORM_GAP_AUDIT.md`](../PLATFORM_GAP_AUDIT.md).

## Layout

```
docs/prompts/
  README.md
  CATALOG.md
  <mood>/PROMPT.md
  <mood>/STYLE.md
  <mood>/STORY.md
  <mood>/QUALITY.md
```

No fictional decks here. A validated example deck may appear later under `decks/` only after `build_deck` accepts it.
