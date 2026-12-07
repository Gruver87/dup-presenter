# Agent Video Factory

**Status:** overlay on existing Presenter MCP (44 tools). Not a new render engine.  
**Goal:** one fail-closed path from a short brief to a Media QA–gated MP4.

## What it is

A **planner + skill recipe** so agents (Cursor / Claude / Glama) do not wander across 44 tools. It reuses:

- `draft_from_prompt` — brief → deck + doctor estimates  
- `deck_doctor` / `preview_stills` / `render_deck` / `render_status` / `run_media_qa`  
- Windows Credential Manager (`credstore`) unchanged for API keys  

CLI entry:

```powershell
python scripts/agent_video_factory.py "SaaS launch in 90 seconds" --profile product
python scripts/agent_video_factory.py "Investor story" --profile pitch --write
```

Dry-run is the default (`written: false`). `--write` creates `decks/<slug>.json` only after you accept the plan.

## Profiles

| `--profile` | Maps to genre | Use for |
|-------------|---------------|---------|
| `product` | `tech_explainer` | Product / feature explainer |
| `pitch` | `investor_pitch` | Pitch deck video |
| `changelog` | `news_digest` | Release notes / digest |
| `short` | `short_60s` | Short-form ~60s |
| `lesson` | `tutorial` | Teaching / how-to |

## Honesty

- Factory **does not** render Remotion itself and **never** claims soak / Media QA PASS.
- Publish only when `run_media_qa` returns `ok: true` and `hard_fails == 0` for that file.
- LLM draft modes (`ollama` / `cloud` / `deepseek`) fail closed — no silent template substitution while claiming LLM authorship.
- Render toolchain still needs a git checkout + Node/Remotion or the Docker `full` image.

## Agent skill

See `skills/dup-presenter/rules/agent-video-factory.md` and the **Agent Video Factory** section in `skills/dup-presenter/SKILL.md`.

## MCP prompt

`prompts/get` → `create-product-video` now steers the same order (including `draft_from_prompt` when no deck is given).
