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
python scripts/agent_video_factory.py --use-sample-brief --profile product --write --pptx
python scripts/agent_video_factory.py --use-sample-brief --profile product --write --preview-stills
python scripts/agent_video_factory.py --use-sample-brief --profile product --write --render-draft
python scripts/agent_video_factory.py --render-status <slug>
python scripts/agent_video_factory.py --media-qa <slug>
```

## Who runs which step

| Steps | Who | When |
|-------|-----|------|
| 1–3 `draft_from_prompt` → `apply_brand_kit` → `deck_doctor` | **Factory CLI** | On `--write` (doctor also estimated on dry-run) |
| optional `export_pptx` | **Factory CLI** | `--write --pptx` |
| optional `preview_stills` (slide `s1` only) | **Factory CLI** | `--write --preview-stills` (needs Node + `npm ci`) |
| optional draft `render_deck` (background) | **Factory CLI** | `--write --render-draft` → poll `--render-status` (`started≠PASS`) |
| `run_media_qa` on draft MP4 | **Factory CLI** | `--media-qa <slug>` after finished draft — exit 0 **only** on real `ok` + `hard_fails=0` |
| master render | **Agent / MCP** | After draft QA review; needs Remotion / Docker `full` |
| `build_publish_pack` | **Agent / MCP** | Only after Media QA PASS |

Dry-run is the default (`written: false`). `--write` creates `decks/<slug>.json`, applies the profile Brand Kit (`override_existing=false`), re-runs `deck_doctor`, and writes planner evidence to `out/factory/<slug>/plan.json` (not Media QA PASS). Use `--skip-brand-kit` to write the draft only.

The JSON result exposes `factory_ran`, `agent_next`, and `agent_cli` (exact local commands) so agents do not confuse planner status with a finished MP4.

## Profiles

| `--profile` | Genre | Default brand kit | Sample brief |
|-------------|-------|-------------------|--------------|
| `product` | `tech_explainer` | `dup-labs` | [`factory_briefs/product.md`](factory_briefs/product.md) |
| `pitch` | `investor_pitch` | `investor-clean` | [`factory_briefs/pitch.md`](factory_briefs/pitch.md) |
| `changelog` | `news_digest` | `dev-launch` | [`factory_briefs/changelog.md`](factory_briefs/changelog.md) |
| `short` | `short_60s` | `saas-clean` | [`factory_briefs/short.md`](factory_briefs/short.md) |
| `lesson` | `tutorial` | `dup-labs` | [`factory_briefs/lesson.md`](factory_briefs/lesson.md) |

Mood / look packs (not Idea Engine genres): [`docs/prompts/CATALOG.md`](../prompts/CATALOG.md) — read `PROMPT.md` then run this factory with the profile listed in that mood’s `STYLE.md`.

## Honesty

- Factory **does not** Remotion-render and **never** claims soak / Media QA PASS.
- Publish only when `run_media_qa` returns `ok: true` and `hard_fails == 0` for that file.
- LLM draft modes (`ollama` / `cloud` / `deepseek`) fail closed — no silent template substitution while claiming LLM authorship.
- Render toolchain still needs a git checkout + Node/Remotion or the Docker `full` image.

## Agent skill

See `skills/dup-presenter/rules/agent-video-factory.md` and the **Agent Video Factory** section in `skills/dup-presenter/SKILL.md`.

## MCP prompt

`prompts/get` → `create-product-video` now steers the same order (including `draft_from_prompt` when no deck is given).
