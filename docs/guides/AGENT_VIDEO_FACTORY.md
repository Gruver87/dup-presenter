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
python scripts/agent_video_factory.py --use-sample-brief --profile pitch
python scripts/agent_video_factory.py --list-briefs
python scripts/agent_video_factory.py "Investor story" --profile pitch --brand-kit investor-clean --write
```

Dry-run is the default (`written: false`). `--write` creates `decks/<slug>.json`, applies the profile Brand Kit (`override_existing=false`), re-runs `deck_doctor`, and writes planner evidence to `out/factory/<slug>/plan.json` (not Media QA PASS). Use `--skip-brand-kit` to write the draft only.

## Profiles

| `--profile` | Genre | Default brand kit | Sample brief |
|-------------|-------|-------------------|--------------|
| `product` | `tech_explainer` | `dup-labs` | [`factory_briefs/product.md`](factory_briefs/product.md) |
| `pitch` | `investor_pitch` | `investor-clean` | [`factory_briefs/pitch.md`](factory_briefs/pitch.md) |
| `changelog` | `news_digest` | `dev-launch` | [`factory_briefs/changelog.md`](factory_briefs/changelog.md) |
| `short` | `short_60s` | `saas-clean` | [`factory_briefs/short.md`](factory_briefs/short.md) |
| `lesson` | `tutorial` | `dup-labs` | [`factory_briefs/lesson.md`](factory_briefs/lesson.md) |

Plan steps include `apply_brand_kit` after draft and before doctor/render. On `--write` that step is executed (status `done`) unless `--skip-brand-kit`.

## Honesty

- Factory **does not** render Remotion itself and **never** claims soak / Media QA PASS.
- Publish only when `run_media_qa` returns `ok: true` and `hard_fails == 0` for that file.
- LLM draft modes (`ollama` / `cloud` / `deepseek`) fail closed — no silent template substitution while claiming LLM authorship.
- Render toolchain still needs a git checkout + Node/Remotion or the Docker `full` image.

## Agent skill

See `skills/dup-presenter/rules/agent-video-factory.md` and the **Agent Video Factory** section in `skills/dup-presenter/SKILL.md`.

## MCP prompt

`prompts/get` → `create-product-video` now steers the same order (including `draft_from_prompt` when no deck is given).
