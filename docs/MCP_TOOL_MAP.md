# MCP tool map — profiles `core` (default) / `full`

Authoritative counts (locked by `tests/test_mcp_profile.py`):

| Profile | Flag | Tools |
|---------|------|-------|
| **core** (default) | `--profile core` | **18** — agent-facing surface |
| **full** | `--profile full` | **49** — complete catalog |

`len(TOOLS)` in [`scripts/mcp_server.py`](../scripts/mcp_server.py) must equal **49**. `len(CORE_TOOL_NAMES)` must equal **18**. Do not pad counts for Glama metrics. A `tools/call` for a full-only tool under `core` returns **isError** with an explicit «requires --profile full» message (never a silent no-op).

**Primary render/QA path (10)** — document these first for agents:  
`list_decks`, `draft_from_prompt`, `deck_doctor`, `critique_deck`, `preview_stills`, `render_deck`, `render_status`, `run_media_qa`, `build_publish_pack`, `make_short_cutdown`.

**Rest of core (8):** `get_slide`, `update_slide`, `import_markdown`, `audit_deck_claims`, `pronunciation_dictionary`, `render_thumbnail`, `storyboard_status`, `list_assets`.

**Full profile:** cinema, batch, OTIO, avatar lab, and other extras — see groups below.

## Agent order (happy path)

**Default for “make a video from a brief”:** [Agent Video Factory](guides/AGENT_VIDEO_FACTORY.md)  
(`scripts/agent_video_factory.py` or `draft_from_prompt` → doctor → stills → render → Media QA).

1. `list_decks` → pick path **or** Factory / `draft_from_prompt` from a brief  
2. Optional: `generate_ideas` → `idea_to_deck` **or** `import_markdown` / `import_office`  
3. `critique_deck` (creative) / `deck_doctor` (technical) / `audit_deck_claims` (facts vs repo)  
4. `auto_fix_deck` only for the three safe fixes  
5. `preview_stills` → `render_deck` → poll `render_status` → `run_media_qa` → `build_publish_pack` / optional `write_provenance_sidecar`  
6. Optional: `make_short_cutdown`, `find_semantic_shorts`, `plan_video_pack` (preview only), `run_batch_factory` (matrix)

Paid cinema: `cinema_oneshot` (prefer MCP Tasks / console JobRunner 202).  
Skeleton→Cinema director (plan / optional I2V): `skeleton_cinema_direct` — not a Remotion `render_deck`, not full `cinema_oneshot`.

## Groups

| Group | Tools | Use when | Do not confuse with |
|-------|-------|----------|---------------------|
| Discover | `list_decks`, `list_assets`, `list_brands`, `list_actors`, `list_music_catalog` | Inventory before edits | — |
| Ideate | `generate_ideas`, `idea_to_deck`, `import_markdown`, `import_office`, `draft_from_prompt` | New deck from topic/MD/PPTX/one-line | `critique_deck` on existing |
| Course | `course_pack` | Multi-deck / split-slide lesson manifest | SCORM pack / single `render_deck` |
| Creative QA | `critique_deck`, `auto_fix_deck` | Structure/score/safe fixes | `deck_doctor`, `audit_deck_claims` |
| Technical QA | `deck_doctor`, `storyboard_status` | Pre-render / gate status | `critique_deck` |
| Facts | `audit_deck_claims` | Numbers/symbols vs `--repo` | doctor/critique |
| Plan (no writes) | `plan_video_pack` | Preview multi-format scope | `build_publish_pack`, `run_batch_factory` |
| Render | `render_deck`, `render_status`, `preview_stills`, `render_slide_clip`, `render_thumbnail` | Video/stills/cover | publish pack |
| QA media | `run_media_qa` | After MP4 exists | doctor |
| Publish text | `build_publish_pack` | After render → `out/` copy | plan / batch |
| Batch matrix | `run_batch_factory` | RU/EN + Short + otio under `work/batch/` | single `translate_deck` / plan |
| Slides CRUD | `get_slide`, `update_slide`, `insert_slide`, `remove_slide`, `move_slide` | Edit one deck | — |
| Locale | `translate_deck`, `pronunciation_dictionary` | One deck / TTS dict (en/ru + de/es/fr/pt/zh) | batch factory |
| Cinema paid | `cinema_oneshot` | Cloud FLF/chain mini-blockbuster + budget | Remotion `render_deck` alone |
| Skeleton cinema | `skeleton_cinema_direct` | Ollama/DeepSeek art-direct from Blender L0–L4 (+ optional fal/runway gen) | `cinema_oneshot`, `render_deck` |
| Export | `export_otio`, `export_pptx`, `export_blender_stage`, `merge_videos` | NLE / PPTX twin / Blender / concat | — |
| Brand | `apply_brand_kit` | Apply `config/brands` (enforce lock when kit.enforce) | — |
| Short | `make_short_cutdown`, `find_semantic_shorts` | Short deck JSON / hybrid windows | energy-only reframe_viral |
| Edit media | `transcript_cut`, `screen_reframe` | Word-delete cut / UI saliency 9:16 | `make_short_cutdown` |
| Provenance | `write_provenance_sidecar` | JSON sidecar SHA-256 (not binary C2PA) | Media QA |
| Avatar BYO | `avatar_lab_status` | HeyGen readiness + last receipt + budget honesty (no key) | `heygen_phase2_lab.py` generate; cinema_stage hosts |
| Montage studio 07 status | `studio_health` | Power mode, this PC (QuickSync/rembg), GPU worker `/health/ready`, paid lock, result cache, recipe ids (no token) | `run_media_qa` (not a QA gate) |
| Montage studio 07 3D | `studio_image_to_3d` | One picture → GLB (TripoSR) on the GPU worker; refuses without READY worker (no local fallback) | `export_blender_stage` (deck slides) |
| Montage studio 07 recipes | `studio_run_recipe` | `photo_3d_orbit` / `cutout_over_bg` / `vertical_short` → clips or storyboard in the 07 project | `render_deck` (decks); final MP4 = 07 Export |
| Montage studio 07 node graph | `studio_run_graph` | `workflows/<name>.studio.json` or inline graph (input → remove-bg / upscale / outpaint / image-to-3d / gen-video / model-to-clip / smooth / tts → timeline), validated before any work | `studio_run_recipe` (fixed one-click chains); final MP4 = 07 Export |

## Ambiguous trio (Glama coherence)

| Tool | Writes? | Output location | Typical next step |
|------|---------|-----------------|-------------------|
| `plan_video_pack` | No | Return JSON only | `render_deck` |
| `build_publish_pack` | Yes | `out/<slug>_*.md/json` | Upload / Release |
| `run_batch_factory` | Yes (if `dry_run=false`) | `work/batch/<slug>/` | Inspect manifest; optional renders |

## Resources / prompts

- Resources: `dup://catalog/themes`, `dup://catalog/templates`, `dup://catalog/actors`, `dup://catalog/mcp-profiles`, `dup://catalog/mcp-contract`, `dup://catalog/help-gallery`, `dup://docs/deck-schema`, `dup://docs/help-gallery`, `dup://docs/nle-boundary`, `dup://schemas/deck.v1`, `dup://decks/<file>`
- Prompts: `create-product-video`, `audit-and-fix`, `make-short`
- Skill: [`skills/dup-presenter/SKILL.md`](../skills/dup-presenter/SKILL.md)
- Human gallery: [`HELP_GALLERY.md`](HELP_GALLERY.md) (regenerate: `python scripts/help_gallery.py`)
