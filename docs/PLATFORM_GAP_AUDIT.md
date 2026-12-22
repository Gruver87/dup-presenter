# DUP Presenter — platform & technical gap audit

**Date:** 2026-12-22 · Counts below are the live catalogs on disk, not a PASS or soak claim.
**Scope:** [Gruver87/dup-presenter](https://github.com/Gruver87/dup-presenter) only (not L1 / Market Radar).  
**Honesty:** Prior defect write-up: [`EXPERT_AUDIT_2026-12-02.md`](EXPERT_AUDIT_2026-12-02.md) (several “still open” rows there are **superseded** — see below).  
**Avatar story:** default = stylized [`CINEMA_STAGE_HOSTS.md`](CINEMA_STAGE_HOSTS.md); HeyGen BYO pack [`heygen_status_endpoint.json`](evidence/vendor_schema/heygen_status_endpoint.json) has `verified_live=true` (2026-12-10 lab, not SaaS SLA). Phase 3: lab DX + Stage look remaster Release `showreel-cinema-stage-look-p3` + VRM/RPM import docs.

## Snapshot (on disk)

| Surface | State |
|---------|--------|
| Slide types (`ALLOWED_TYPES`) | **30** (incl. `universe_inside_3d`, `cinema_stage`, `brain_graph_3d`, `silicon_inside_3d`) |
| MCP tools | **49** (stdio + HTTP; includes `avatar_lab_status`, `studio_*`) |
| Director presets | **13** (`cinema_cosmos` … `matcha_brief`) |
| Brand kits | **10** JSON kits in `config/brands/` + optional `enforce` |
| Aspects | **16:9**, **9:16**, **1:1** |
| Console product panel | `/api/product/status` inventory; `ready=false` |
| Translate langs | en/ru + de/es/fr/pt/zh (Edge; no Silero twin for long-tail) |
| Cinema providers | ComfyUI, Runway, fal, Kling, Luma, Veo via `cinema_router` |
| Oneshot | `cinema_oneshot` + mandatory `--budget`, async JobRunner **202**, `plan_source` **llm** (default) \| script \| template (opt-in); optional `claim_identity_lock` |
| Vendor schema packs | HeyGen **live**; Fal FLF **live** (`fal_previs_tail_frame`); Kling / Luma / Veo still `verified_live=false` until their labs |
| Soak | **not claimed** |

## What Presenter already owns (strengths)

1. **Deterministic product video as code** — Remotion 4 deck → broadcast H.264 + LUFS + Media QA fail-closed.
2. **Industrial gates** — schema, storyboard SHA bind, claim audit, egress APPROVE, offline Privacy Lock, no silent synthetic cinema.
3. **Hybrid 3D** — Three.js + `@pixiv/three-vrm` + optional Blender Cycles + OTIO handoff.
4. **Agent surface** — MCP 49 tools + Agent Skill; Idea Engine / real-media / multi-agent **optional**.
5. **Cloud cinema router** — FLF gated on verified schema; honest `chain_first_frame` for Runway gen4_turbo.
6. **Local console** — doctor / claim-audit / translate / brand / B-roll insert / oneshot plan_source+offline_only (**0.1.34**) + competitive strip (transcript/screen/semantic/provenance/avatar/vendor) + budget audit/release (**0.1.38**).
7. **Light / SaaS corridor** — presets `saas_product` / `creator_clean`, kit `saas-clean`, demo `saas-product-demo` (**0.1.35**).

## Competitive map (honest residual gaps)

### A. Generative cinema (Runway / Kling / Luma / Veo)

| Capability | Leaders | Presenter today | Gap |
|------------|---------|-----------------|-----|
| Continuous take | Long single-API clips | Oneshot stitch / `long_take` when FLF verified | Fal FLF pack live; Kling/Luma/Veo labs + soak still open |
| Native audio in gen | Veo / Kling | `--keep-native-audio` + LUFS | Pack `kling_native_audio` still unverified |
| Multi-ref identity | Kling / Pika | `oneshot_refs` stills | Multi-ref **lock** not claimed |
| Edit uploaded clip by prompt | Kling / Luma Modify | Stock + Remotion cut | No prompt-rework product tool |
| 4K finish | Vendor upscale paths | `--uhd` local; cloud upscale `productized=false` | Cloud schema + soak |
| C2PA | Veo | Receipt + JSON sidecar (`c2pa_sidecar`); binary not embedded | Binary embed open |

### B. Motion / presentation studios (CapCut, Remotion Studio, Descript)

| Capability | Leaders | Presenter today | Gap |
|------------|---------|-----------------|-----|
| WYSIWYG NLE | CapCut / Remotion Studio | Console timeline scrub seek + cinema_clip trim/split | CapCut-grade NLE **non-goal** |
| Transcript-first cut | Descript | Captions retime + `transcript_cut` subsequence delete | Phonetic ASR realign still open |
| Template marketplace | CapCut | Director presets + video_pack | Consumer marketplace **non-goal** |

### C. Avatar / VO / LMS (HeyGen, Synthesia, Eleven)

| Capability | Leaders | Presenter today | Gap |
|------------|---------|-----------------|-----|
| Persistent avatar | HeyGen / Eleven | Stage default + HeyGen BYO (`verified_live` pack) + VRM/RPM import | Eleven Avatars productize |
| 100+ lang dubbing | SaaS suites | en/ru + de/es/fr/pt/zh | Broader matrix / offline twins |
| LMS | Synthesia | Minimal SCORM 1.2 | Full LMS suite |

## Shipped roadmap (closed on disk)

| Era | Item | State |
|-----|------|--------|
| ≤0.1.31 | Vendor stubs + budget keep + async oneshot + Coverr/B-roll + planner/refs + Remotion skills + warp_audio + OptiX honesty | **DONE** |
| 0.1.34 | Console P0 studio strip | **DONE** |
| 0.1.35 | Light SaaS corridor (presets/kit/demo) | **DONE** |
| 0.1.37 | Competitive P1–P3 studio surface (office/transcript/screen/scrub/enforce/langs/semantic/C2PA sidecar/avatar_lab; MCP 40) | **DONE** |
| 0.1.38 | Audit backlog: budget UX, llm oneshot default, ASR realign, identity-lock claim gate, console competitive strip | **DONE** |
| 0.1.39 | Onboarding: Docker console `:8787`, `first_run -OfflineDemo`, short happy path (no .exe) | **DONE** |
| 0.1.40 | GHCR prebuilt `lite`/`full` images + compose/docs prefer pull | **DONE** |
| 0.1.43 | Phase 1–3 avatars + Fal FLF live + Kling mid honesty + CredMan Kling | **DONE** |
| 0.1.68 | Pinned theme worlds, 9:16 caption inset, Literata, style kits | **DONE** |
| next | 9:16 card clearance 400 px, 1:1 decks, photo plate only when the file exists, console product inventory | **this checkout** |

## Still open (ordered backlog)

### P0 — evidence / honesty

1. Remaining **vendor schema labs** (Kling mid / native-audio, Luma mid, Veo last-frame / download auth) — set `verified_live=true` only with redacted packs. **Fal FLF** and **HeyGen** packs are live on disk (single-call evidence).
2. Keep this audit + EXPERT_AUDIT honesty in sync when claims change.
3. Optional packaged oneshot/UHD lab folders.

### P1 — cinema fidelity (paid path)

1. Kling mid-keyframes — **honesty lock:** `supports_mid_keyframes=false` until mid frames are serialized + `kling_mid_keyframes` live pack (`KLING_API_KEY` still required). Refuse silent mid drop.
2. Multi-ref identity lock — **fail-closed claim path** (`claim_identity_lock` + pack); live lock still unverified.
3. Prefer FLF providers; keep Runway-only destruction refuse.
4. Cloud upscale — productize-on-pack only (`cloud_upscale_submit`).

### P2 — studio / SaaS surface

1. Deeper multi-clip NLE preview — **bounded DONE** (`nle_preview` inspect/trim/retime/replace + console `/api/nle/*`; CapCut clone remains non-goal).
2. Phonetic ASR realign — **lab path** (`asr_realign` + faster-whisper) + CLI `scripts/transcript_cut.py`; Descript-grade polish still open.
3. More light demo decks on `saas_product` / `corporate_blue` — **DONE**.
4. Help gallery — **DONE** (`docs/HELP_GALLERY.md` + `help_gallery_index.json` + corpus lint + MCP resources). Light vs cosmos thumbs — **DONE** (`docs/HELP_GALLERY_THUMBS.md` SVG swatches).
5. Binary C2PA — **refuse honesty DONE** (`embed_c2pa_binary` always refuses; sidecar supported; gallery/honesty docs). HeyGen BYO is live-pack verified; Stage remains offline default.
6. Deck JSON Schema v1 + QA-report `reason_codes` (`dup-presenter.qa.v1`) + asset catalog reuse-first CLI — **DONE** (free/CPU DX from 2026-12-16 general audit).
7. Render lock / manifest (`out/<slug>.render_lock.json`) + provenance ledger (`assets_meta` → credits / commercial refuse) — **DONE** (full-file replay verify only; incremental scene re-render **not** claimed). Golden structural corpus + showcase decks for `animated_chart` / `before_after`. Lock now binds optional `style.style_fp` from style precedence.
8. MCP contract hardening + readability QA + NLE boundary docs — **DONE** (free/CPU wave 3). Paid cinema fidelity still open when ordered.
9. Round-2 free/CPU DX — **DONE (contracts, not Remotion skip):** `config/capability_registry.json` + drift `--check`; `style_resolve` → `resolved_deck`; `scene_cache` fingerprint DAG (+ TTS/proxy honesty notes); `layout_qa` / `audio_qa_v2`; `apply_brand_kit` `dry_run`; `deck_diff` / `deck_migrate`; `mood_lint` + `pronunciation_lexicon_ru.json`; `present_pack`; `deck_stats` / `docs/COOKBOOK.md`.
10. Wiring wave — **DONE (pipeline hooks):** `layout_qa` in `deck_doctor`; lexicon merged in `ru_speech`; `style_fp` + style/cache artifacts from `build_deck`; MCP `dry_run` on `render_deck` / `write_provenance_sidecar`; `skeleton_cinema_direct` `budget`+`estimate_only`. Remotion incremental skip still **not** claimed.
11. Round-3 competitive shippable — **DONE (local+network without tool-count inflate):** corpus 13/13 themes + lang hygiene + `--strict`; `explain` registry; PDF present_pack; YouTube chapters validator; mcp_score + skill recipes; vendor evidence scan; clip reuse **plan** (unsafe→`cache.incremental_unsafe`). MCP resources for score/explain. Full Remotion dirty-skip / job-cancel SSE / doctor--fix / transcript EDL — still open (next wave).

### P3 — distribution (only if vertical ordered)

Binary C2PA embed productize · cloud upscale live · Eleven Avatars · SCORM suite · langs beyond current seven.

## Explicit non-goals

- Hosted CapCut / Gamma clone or consumer template marketplace.
- Claiming FLF / native audio / 4K soak / Glama 5.0 without packs.
- Mixing Presenter readiness with DUP Protocol L1 evidence.
- Making `--multi-agent` a required default.
- Marketing Stage hosts as Synthesia/HeyGen photoreal.
- **HyperFrames dual-renderer bridge** (`scenes[]` + per-slide `engine: remotion|hyperframes`, `render_hybrid.py`, ffmpeg concat of per-scene MP4s, fake `kinetic_typography`). Vendor Remotion↔HF interop exists upstream; Presenter stays **Remotion-only** for voice/captions/LUFS/Media QA. Kinetic / motion text → existing `ALLOWED_TYPES` (`stat_burst`, `quote`, `hero_3d`, karaoke captions) + [`docs/prompts/`](prompts/README.md). Revisit only with a real GSAP product order and a single validated opt-in slide type — not a second runtime.
- **Global deck `camera` rig** (8 modes: spline/FPV/orbit/freezeRotation/collision/DOF + `camera_rig.js` + `decks/camera-*.json`). Camera stays **per-slide / per-shot** (`universe_inside_3d` `cameraMath`, `cinema_stage` turn cameras, `cinema_clip` Ken Burns, `model_3d` orbit). No top-level `deck.camera`, no stateful FPV `lastPosition`, no HyperFrames camera path, no city-scale raycast collision without explicit meshes. Extend existing slide APIs only if a real product order appears.

## Agent / release policy

- Single-agent / single-CLI on critical path; no Task/subagents for release.
- Push / tag / PyPI only when operator says «залей».
