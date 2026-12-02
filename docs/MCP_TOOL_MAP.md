# MCP tool map (35 tools) — when / when-not

Authoritative count: `len(TOOLS)` in [`scripts/mcp_server.py`](../scripts/mcp_server.py) must equal **35**. Glama TDQS rewards explicit routing among siblings.

## Agent order (happy path)

1. `list_decks` → pick path  
2. Optional: `generate_ideas` → `idea_to_deck` **or** `import_markdown`  
3. `critique_deck` (creative) / `deck_doctor` (technical) / `audit_deck_claims` (facts vs repo)  
4. `auto_fix_deck` only for the three safe fixes  
5. `render_deck` → poll `render_status` → `run_media_qa` → `build_publish_pack`  
6. Optional: `make_short_cutdown`, `plan_video_pack` (preview only), `run_batch_factory` (matrix)

Paid cinema: `cinema_oneshot` (prefer MCP Tasks / console JobRunner 202).

## Groups

| Group | Tools | Use when | Do not confuse with |
|-------|-------|----------|---------------------|
| Discover | `list_decks`, `list_assets`, `list_brands`, `list_actors`, `list_music_catalog` | Inventory before edits | — |
| Ideate | `generate_ideas`, `idea_to_deck`, `import_markdown` | New deck from topic/MD | `critique_deck` on existing |
| Creative QA | `critique_deck`, `auto_fix_deck` | Structure/score/safe fixes | `deck_doctor`, `audit_deck_claims` |
| Technical QA | `deck_doctor`, `storyboard_status` | Pre-render / gate status | `critique_deck` |
| Facts | `audit_deck_claims` | Numbers/symbols vs `--repo` | doctor/critique |
| Plan (no writes) | `plan_video_pack` | Preview multi-format scope | `build_publish_pack`, `run_batch_factory` |
| Render | `render_deck`, `render_status`, `preview_stills`, `render_slide_clip`, `render_thumbnail` | Video/stills/cover | publish pack |
| QA media | `run_media_qa` | After MP4 exists | doctor |
| Publish text | `build_publish_pack` | After render → `out/` copy | plan / batch |
| Batch matrix | `run_batch_factory` | RU/EN + Short + otio under `work/batch/` | single `translate_deck` / plan |
| Slides CRUD | `get_slide`, `update_slide`, `insert_slide`, `remove_slide`, `move_slide` | Edit one deck | — |
| Locale | `translate_deck`, `pronunciation_dictionary` | One deck / TTS dict | batch factory |
| Cinema paid | `cinema_oneshot` | Cloud FLF/chain mini-blockbuster + budget | Remotion `render_deck` alone |
| Export | `export_otio`, `export_blender_stage`, `merge_videos` | NLE / Blender / concat | — |
| Brand | `apply_brand_kit` | Apply `config/brands` | — |
| Short | `make_short_cutdown` | One 9:16 deck JSON | batch shorts |

## Ambiguous trio (Glama coherence)

| Tool | Writes? | Output location | Typical next step |
|------|---------|-----------------|-------------------|
| `plan_video_pack` | No | Return JSON only | `render_deck` |
| `build_publish_pack` | Yes | `out/<slug>_*.md/json` | Upload / Release |
| `run_batch_factory` | Yes (if `dry_run=false`) | `work/batch/<slug>/` | Inspect manifest; optional renders |

## Resources / prompts

- Resources: `dup://catalog/themes`, `dup://catalog/templates`, `dup://catalog/actors`, `dup://docs/deck-schema`, `dup://decks/<file>`
- Prompts: `create-product-video`, `audit-and-fix`, `make-short`
- Skill: [`skills/dup-presenter/SKILL.md`](../skills/dup-presenter/SKILL.md)
