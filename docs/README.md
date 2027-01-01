# DUP Presenter — documentation hub

Canonical repo: [`Gruver87/dup-presenter`](https://github.com/Gruver87/dup-presenter) · software tag **v0.1.69** · MCP **49** tools · [Glama](https://glama.ai/mcp/servers/Gruver87/dup-presenter). The console opens in **Simple Wizard**; `START_STUDIO.bat` starts it on Windows.

## Pick your corridor

| Audience | Start here |
|----------|------------|
| **Operator (newbie)** | [GETTING_STARTED.md](GETTING_STARTED.md) ([RU](GETTING_STARTED.ru.md)) · [HELP_GALLERY.md](HELP_GALLERY.md) · [CONSOLE.md](CONSOLE.md) · [ONE_CLICK.md](ONE_CLICK.md) · [CINEMA_STAGE_HOSTS.md](CINEMA_STAGE_HOSTS.md) · [TROUBLESHOOTING.md](TROUBLESHOOTING.md) · [GLOSSARY.md](GLOSSARY.md) · console tab **06 · Help** |
| **Agent (MCP)** | [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md) · [HELP_GALLERY.md](HELP_GALLERY.md) · [prompts/](prompts/README.md) (mood packs) · root README MCP section · Skill `skills/dup-presenter/SKILL.md` · [`llms.txt`](../llms.txt) · optional [PROOFPACK_BRIDGE.md](PROOFPACK_BRIDGE.md) (sibling MCP — no merge) |
| **Recruiter** | [FOR_RECRUITERS.md](FOR_RECRUITERS.md) |
| **Company / procurement** | [FOR_COMPANIES.md](FOR_COMPANIES.md) · [SECURITY.md](../SECURITY.md) |

## Feature guides (post-0.1.31)

| Guide | Topic |
|-------|-------|
| [guides/AGENT_VIDEO_FACTORY.md](guides/AGENT_VIDEO_FACTORY.md) | Agent Video Factory — brief → doctor → render → Media QA |
| [prompts/README.md](prompts/README.md) · [prompts/CATALOG.md](prompts/CATALOG.md) | Mood packs (fantasy/dacha/… → theme + factory; no fake decks) |
| [guides/CINEMA_ONESHOT.md](guides/CINEMA_ONESHOT.md) | Cinema Oneshot — async, budget, planner |
| [guides/MEDIA_CATALOG.md](guides/MEDIA_CATALOG.md) | Coverr / B-roll / media catalog |
| [guides/WARP_AUDIO.md](guides/WARP_AUDIO.md) | Transcript `warp_audio` (ffmpeg atempo) |
| [`config/shot_recipes/index.json`](../config/shot_recipes/index.json) | Shot recipe cards (existing slide types) |
| VO trim / contact-sheet | `python scripts/voice_trim.py` · `python scripts/contact_sheet_review.py` |
| Derive-from-repo / SFX lock | `analyze_project.py` → `claim_audit.py --derive` · `sfx_library.py verify` |
| [CYCLES_OPTIX.md](CYCLES_OPTIX.md) | Blender Cycles OptiX honesty |

## Reference

| Doc | Role |
|-----|------|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Hybrid Python + Remotion layout |
| [DECK_SCHEMA.md](DECK_SCHEMA.md) · [`schemas/deck.v1.schema.json`](../schemas/deck.v1.schema.json) | Deck JSON contract + machine schema v1 |
| [HELP_GALLERY.md](HELP_GALLERY.md) | Auto gallery: types / themes / presets / MCP core·full / honesty |
| Render lock / provenance | `python scripts/render_lock.py verify --mp4 out/<slug>.mp4` · `python scripts/provenance_ledger.py` |
| [NLE_PREVIEW.md](NLE_PREVIEW.md) | Bounded scene NLE (not CapCut) |
| Readability / MCP contract | `python scripts/readability_qa.py decks/x.json` · `python scripts/mcp_contract.py audit` |
| [VISUAL_CONTRACT.md](VISUAL_CONTRACT.md) | Cinema asset rules |
| [CINEMA_AZ_PIPELINE.md](CINEMA_AZ_PIPELINE.md) | A→Z plate provenance + offline rebuild (Imagine opt-in) |
| [PLATE_CONTRACT.md](PLATE_CONTRACT.md) | cinema_cosmos living-MP4 rule + Comfy VACE honesty |
| [SKELETON_CINEMA_STACK.md](SKELETON_CINEMA_STACK.md) | Blender L0–L4 → Remotion / optional Comfy·fal |
| [REMOTION_AGENT_SKILLS.md](REMOTION_AGENT_SKILLS.md) | Remotion Agent Skills ops |
| [PLATFORM_GAP_AUDIT.md](PLATFORM_GAP_AUDIT.md) | Honest gaps vs SaaS editors |
| [UPSCALE.md](UPSCALE.md) | RealESRGAN ops |
| Root [README.md](../README.md) / [README.ru.md](../README.ru.md) | Product overview + demos |
| [CHANGELOG.md](../CHANGELOG.md) | Versioned releases |

## How we write docs

**[DOCS_DISCIPLINE.md](DOCS_DISCIPLINE.md)** — памятка: коридоры аудиторий, sync tool count / Glama TDQS, beginner DX, honesty, checklist перед merge. Cursor rule: `.cursor/rules/docs-discipline.mdc`.

## Honesty

Glama scores: quote only a public scan you can point at. Demo MP4s live in GitHub Releases, not git LFS.
