---
name: dup-presenter
description: Create, validate, edit, audit, render, export (.otio / Blender Cycles & EEVEE / Multi-Lang Batch Factory), and publish narrated 3D slide videos (16:9, 9:16 Shorts, and 1:1) with DUP Presenter through its 49-tool MCP server (stdio & Streamable HTTP). Default for "make a video from a brief": Agent Video Factory (rules/agent-video-factory.md → draft_from_prompt → deck_doctor → render_deck → run_media_qa). Use when working with deck JSON/Markdown, product demos, pitches, changelogs, Shorts, Media QA, or NLE handoffs. Prefer docs/MCP_TOOL_MAP.md for plan_video_pack vs build_publish_pack vs run_batch_factory.
---

# DUP Presenter — Agent Skill

DUP Presenter turns declarative JSON or Markdown decks into narrated 3D videos via Remotion 4, offline/edge TTS, word-level karaoke captions, and a fail-closed Media QA gate. The MCP server (`scripts/mcp_server.py`, stdio & `--http` Streamable HTTP 2025-11-25, `uvx dup-presenter`) exposes **49 tools**, **4 catalog resources + one per deck**, and **3 prompts**. Work through the MCP tools rather than editing generated files by hand.

## Niche lock (do not abandon)

Presenter is a **local declarative agent studio** — not HeyGen/Synthesia/CapCut/Shotstack.

| Default | Opt-in only |
|---------|-------------|
| Cinema Stage stylized hosts (offline) | HeyGen BYO (`avatar_lab_status` / lab; never print keys) |
| Remotion deck → Media QA | Paid cinema oneshot / FLF **only** with evidence packs `verified_live` |
| MCP Factory happy path below | UGC ads, hosted NLE, “we are Synthesia” marketing |

Refuse silent fallbacks, invented `verified_live`, and CapCut-clone feature sprawl.

## Agent Video Factory (default when the user wants a video from a brief)

One ordered path — do **not** invent a parallel workflow:

1. Plan: `python scripts/agent_video_factory.py "<brief>" --profile product|pitch|changelog|short|lesson` (dry-run) **or** `--use-sample-brief` **or** MCP `draft_from_prompt` with `write: false`.
2. Review doctor errors; then write (`--write` / `write: true`).
3. `apply_brand_kit` (dry-run) → `deck_doctor` → `preview_stills` → `render_deck` (`draft: true` first) → `render_status` → `run_media_qa`.
4. Claim “ready” **only** after Media QA `ok: true` (`hard_fails: 0`) on that MP4.
5. Optional: `build_publish_pack`, `export_pptx`, Shorts tools. Sample briefs: `docs/guides/factory_briefs/`.

Full contract: `rules/agent-video-factory.md` and `docs/guides/AGENT_VIDEO_FACTORY.md`. This overlay does not touch Windows Credential Manager or replace existing tools.

## Pre-Production Gate (Anti-Reuse & Visual Research — Mandatory for Every New Film)

Before authoring or directing any new video:
1. **Anti-Reuse Rule (Clean Slate)**: NEVER copy slides, video clips, or visual templates from old decks (`decks/archive/`, previous showreels, or past renders). Every new film must generate fresh visual metaphors, camera framing, and scene prompts tailored to its topic.
2. **Mandatory Visual Research**: Search for fresh visual references before writing the script or locking visuals (web search / Openverse / Wikimedia / NASA / modern cinema design references: Unreal Engine / Pixar lighting, cyberpunk, cosmic graphics, scientific visualization) to pull new compositions, palettes, and angles.
3. **3-Act Cinematic Dramaturgy** (story over flat lists):
   - **Act 1 (Hook + Conflict, first 3s)**: drop the viewer immediately into a high-stakes 3D scene or problem (`stat_burst` / `cinema_stage` / `broll_cinematic` / `hero_3d`).
   - **Act 2 (Escalation + Climax with Musical Drop)**: build tension with varied camera scales, vivid 3D metaphors, and a dramatic turn backed by `music_cue` (`mute` before the pivotal insight → `boost` or `switch` on the climax).
   - **Act 3 (Epic Finale)**: wide establishing payoff, crisp conclusion, and memorable closing image (`outro_3d`).
4. **Scene Diversity & Reference Quality**: NEVER place two slides of the same `type` back-to-back — alternate large-scale 3D scenes, `cinema_stage` 3D character animation, dynamic charts/infographics, and native 1080p+ cinema footage. Follow `docs/VISUAL_CONTRACT.md` (1080p+ sources only, native 3D or Blender Cycles/EEVEE for complex scenes, `--hq` final master).
5. **Real Photogrammetric 3D Scans First (Zero Primitive-Cube Scenes)**: For any cinematic 3D scene (`cinema_stage`, Blender renders), ALWAYS use real CC0 / Public Domain 3D `.glb`/`.gltf` scans and PBR materials (**Poly Haven**, **NASA 3D Resources**, **ambientCG**, **Smithsonian CC0**) before authoring geometry — never build furniture, spacecraft, or props out of primitive cubes. All fetched attributions must be written into `_visual_credits.txt` and `_post_copy.md`. For `universe_inside_3d`, prefer Tripo card-emblem GLBs (`tripo_card_emblem_v1`, egress host `openapi.tripo3d.ai`) per `docs/UNIVERSE_INSIDE_3D_ASSETS.md`; never silent-fallback when a capture path is listed.
6. **Human-Vision Asset Filter & Source Separation**: Apply strict cinema curation — ban 1:1 square images in 16:9 (`aspect` `1.50..2.45`), require `>= 1920×1080` for cinema slots, fetch `raw`/`full` URLs only, verify `HTTP 200` + MIME + magic bytes. Use **Production Cinema** sources (NASA Images/3D, Wikimedia, Openverse, Unsplash, Poly Haven, ambientCG, Smithsonian 3D, Freesound CC0); NEVER put **Dev-only** (`Lorem Picsum`, `AI Horde`) or **CV-training** (`Open Images`, `COCO`, `Roboflow`) images into production decks. For maximum photorealism on hero shots, render via **Blender 5.3 Cycles (`AgX` + `OIDN` + `f/2.2` + `Glare`)** and wire as `cinema_clip`.

## Golden Workflow (run in order; stop on first error)

1. **Discover existing context (read-only)**
   - `list_decks` — find the exact `decks/<name>.json` path so you never clobber an existing deck.
   - `list_brands` — inspect reusable Brand Kits in `config/brands/*.json` (`dup-labs`, `investor-clean`, `dev-launch`).
   - `list_assets` — inspect real `.glb`, image, video, and audio paths in `public/`. **Never invent asset paths.**
   - `list_actors` — inspect registered 3D Cinema Stage actors & stages (`config/actor_catalog.json`: starter hosts `nova-host`, `atlas-cohost`, stage `neon-studio-stage`, plus promoted/imported `.glb`/`.vrm` assets with capability tiers).
   - `avatar_lab_status` — HeyGen BYO readiness + last redacted receipt + cinema budget honesty (no API key). Does not generate clips.
   - `studio_health` — 07 montage studio compute status: power mode, QuickSync/rembg on this PC, GPU worker `/health/ready` state, paid lock, result cache, recipe ids (never the worker token).
   - `studio_image_to_3d` — one picture → GLB (TripoSR) on the GPU worker; refuses without a READY worker (no local fallback, no fake model).
   - `studio_run_recipe` — `photo_3d_orbit` / `cutout_over_bg` / `vertical_short` into a 07 project (clips or storyboard); a step that cannot run refuses before any work.
   - `studio_run_graph` — run a node graph (`workflows/<name>.studio.json`, e.g. `default-photo-to-3d`, or an inline graph) in topological order into a 07 project; cycles, dangling links, wrong input kinds and a missing GPU worker are refused before any work.
   - `list_music_catalog` — inspect local music tracks in `assets/music/` with DSP passports (`duration_sec`, `bpm_est`, `energy`, `drop_sec`, `mood`, `license`), valid `music_cue` actions (`continue`/`mute`/`boost`/`switch`), and procedural `slide.sfx` library names (`whoosh`, `pop`, `impact`, `tick`, `riser`, `ding`, `click`, `terminal`, `error`, `success`).

2. **Author, import, or brand the deck (dry-run before write)**
   - Brainstorm & scaffold: `generate_ideas` → `idea_to_deck` (dry-run / overwrite-protected).
   - From Markdown: `import_markdown` (YAML front matter + `## [hero_3d|outro_3d|kpi|timeline] Title`; dry-run unless `write: true`).
   - From Office: `import_office` (`.pptx` stdlib / `.pdf` optional pypdf → hero_3d deck; dry-run unless `write: true`).
   - From one-line / brief: `draft_from_prompt` (template default + doctor estimates; optional `write`).
   - Office twin out: `export_pptx` (deck → editable PPTX; voice in notes).
   - Course pack: `course_pack` (multi-deck / split-slide lesson manifest under `out/courses/`).
   - Apply Brand Kit defaults: `apply_brand_kit` (`write: false` by default; `override_existing: false` preserves explicit deck keys; kit `enforce` locks scalars).
   - Targeted slide edits (never rewrite an entire deck file to edit one slide):
     - `get_slide` — read one slide by `slide_id` (e.g. `s5`).
     - `update_slide` — shallow-merge fields (`null` removes a field; `id` cannot change; dry-run unless `write: true`).
     - `insert_slide` — insert a complete slide after `after_id` (empty = first).
     - `remove_slide` — delete a slide (cannot remove the last slide).
     - `move_slide` — reorder with 0-based `to_index`.
   - Pronunciation overrides (RU): `pronunciation_dictionary`.

3. **Audit facts, quality & pre-render gate**
   - `audit_deck_claims` (mandatory for factual/technical decks) — verify numbers, symbols, and `file:line` citations against a source repo.
   - `critique_deck` / `auto_fix_deck` — quality review and safe deterministic fixes (dry-run unless `write: true`).
   - `deck_doctor` — fail-closed schema, asset, Cyrillic-leak, overwrite-risk, and duration check. Do not render while `ok` is `false`.

4. **Visual & motion spot-check before full render (Multi-Angle Look — Mandatory)**
   - **Multi-Angle Look (hard gate before long final MP4)**: For **any** 3D scene (`cinema_stage`, `universe_inside_3d`, Blender Cycles/EEVEE export, FPV-style flythrough), the agent **must** first render and **inspect with their own eyes** at least **2–3 key angles** via `--preview-stills` / MCP `preview_stills` or a Blender still frame (`wide` establishing, `eye_level` camera, `closeup` materials) **before** launching a long final MP4. Check geometry, lighting, and the absence of flat primitives / sticker windows. Skipping this gate is a process failure even if Media QA later passes.
   - Use `media_qa.validate_multi_angle_stills()` when stills are on disk (fail-closed). Photoreal Cycles helpers: `scripts/blender_fpv_scene.py` (clamp/volume, Fog Glow mix=-0.6, lens dispersion, Nishita reserve).
   - `preview_stills` — render static PNG frames (`only_slide` for one slide; `include_images: true` returns downscaled PNGs inline).
   - `render_slide_clip` — render one slide into an animated `mp4` or two-pass palette `gif` (`draft: true` default) to verify 3D motion and karaoke timing in seconds.

5. **Full render, Media QA, and distribution / NLE handoff**
   - `cinema_oneshot` — paid cloud mini-blockbuster (topic → planner → keyframes → FLF/chain → one `cinema_clip`); mandatory `budget`; prefer MCP Tasks / console JobRunner 202; fail-closed without keys (no synthetic fallback). See `docs/guides/CINEMA_ONESHOT.md`.
   - `skeleton_cinema_direct` — skeleton→cinema director / silicon plates (plan + optional paid I2V); not a Remotion `render_deck`, not full `cinema_oneshot`.
   - `render_deck` — starts a background render (`draft: true` first, then `draft: false` for release master).
   - `render_status` — poll by `slug` until `status` is `finished` and inspect `exit_code`.
   - `run_media_qa` — mandatory fail-closed gate on the rendered MP4. Publish only when `ok` is `true` and `hard_fails == 0`.
   - `storyboard_status` — inspect SHA-256 storyboard publish gate for a slug.
   - `plan_video_pack` — **read-only** multi-format plan (no writes). Not publish text; not batch factory. See `docs/MCP_TOOL_MAP.md`.
   - `build_publish_pack` — **after** render: YouTube chapters, post/LinkedIn copy, `metadata.json` in `out/` (not a planner).
   - `make_short_cutdown` / `render_thumbnail` — one 9:16 Short deck JSON / one 1280×720 cover PNG.
   - `find_semantic_shorts` — hybrid energy + caption-keyword Short windows (requires captions; not energy-only).
   - `transcript_cut` — Descript-like subsequence word-delete → keep intervals / ffmpeg cut (`dry_run: true` default).
   - `screen_reframe` — screen-demo motion/cursor-proxy 9:16 plan or render (not face track).
   - `write_provenance_sidecar` — `<media>.provenance.json` SHA-256 sidecar (`c2pa_binary_embedded=false`).
   - `translate_deck` — en/ru + de/es/fr/pt/zh (Edge long-tail; dry-run unless `write: true`).
   - `merge_videos` — stitch 2+ rendered `out/<slug>.mp4` files with shifted `.srt`/`.vtt` captions.
   - `export_otio` — export an OpenTimelineIO `.otio` timeline (video clips, chapter markers, narration WAVs, music bed) for DaVinci Resolve, Premiere Pro, or Kdenlive.
   - `export_blender_stage` — export a `cinema_stage` slide into a headless Blender Cycles/EEVEE `scene.py` + `scene_manifest.json` (`write: false`, `render: false` by default; supports `device: auto|gpu|cpu`, `frame_range`, and `master: true` for broadcast H.264 + ASS speaker/karaoke overlays + `-16 LUFS` + fail-closed Media QA).
   - `run_batch_factory` — Multi-Lang Batch Factory under `work/batch/<slug>/` (RU/EN, Shorts, `.otio`, covers, SHA-256 manifest; `dry_run: true` by default). Not `plan_video_pack` / not `build_publish_pack`.

## Resources and Prompts

- Resources: `dup://catalog/themes`, `dup://catalog/templates`, `dup://catalog/actors`, `dup://docs/deck-schema`, and one `dup://decks/<file>` per deck. Read `dup://docs/deck-schema` before writing a new deck from scratch.
- Prompts: `create-product-video`, `audit-and-fix` (needs `repo`), `make-short`.

## Non-Negotiable Fail-Closed Rules

- **Dry-run first**: every mutating tool defaults to `write: false` or `overwrite: false`. Show the preview before setting `write: true` or `overwrite: true`.
- **No fabricated claims or assets**: only use paths returned by `list_assets` and numbers verified by `audit_deck_claims`.
- **Never skip Media QA**: never claim a video is ready or published unless `run_media_qa` returned `ok: true` (`hard_fails: 0`) for that exact MP4.
- **No silent errors**: tool errors return `isError: true` with the exact cause; report it and fix the input instead of retrying an identical failing call.
- **Render toolchain**: renders need Node.js and Remotion (use a git checkout via `DUP_PRESENTER_HOME` or the `full` Docker image; the `lite` image and standalone PyPI wheel are for non-render MCP workflows).

## Detailed Reference Rules

- `rules/agent-video-factory.md` — **default** brief → doctor → render → Media QA path (profiles: product/pitch/changelog/short/lesson).
- `rules/deck-schema.md` — 30 slide types (including `cinema_stage`, `before_after`, `universe_inside_3d`, `brain_graph_3d`, `silicon_inside_3d`), 12 themes, Brand Kits, Director Presets, and Markdown importer syntax.
- `rules/visual-qa.md` — Stills, single-slide MP4/GIF clip loop, and `run_media_qa` pass/fail criteria.
- `rules/nle-otio-workflow.md` — OpenTimelineIO (`.otio`) handoff to DaVinci Resolve / Premiere Pro / Kdenlive and `merge_videos` stitching.

## Auto recipes (skill_export)

_Generated 2026-12-16T16:22:08Z — refresh: `python scripts/skill_export.py --write`_

### `offline-render`

Local Silero/Kokoro path; egress not required

1. `python scripts/deck_doctor.py decks/<deck>.json`
1. `python scripts/build_deck.py decks/<deck>.json --offline-only --render`
1. `python scripts/media_qa.py --resolved src/generated/deck_resolved.json`

### `explain-and-fix`

DX loop — not Media QA

1. `python scripts/explain.py --deck decks/<deck>.json`
1. `python scripts/layout_qa.py decks/<deck>.json`
1. `python scripts/deck_diff.py decks/<a>.json decks/<b>.json`

### `publish-pack`

After a successful master; ready=false always

1. `python scripts/present_pack.py decks/<deck>.json --write`
1. `python scripts/present_pack.py decks/<deck>.json --pdf --write`
1. `python scripts/publish_youtube.py --resolved src/generated/deck_resolved.json`

### `mcp-core-happy-path`

MCP --profile core; poll render_status

1. `list_decks`
1. `deck_doctor`
1. `render_deck dry_run=true`
1. `render_deck`
1. `render_status`
1. `run_media_qa`
1. `build_publish_pack`
