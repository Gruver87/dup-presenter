# DUP Presenter — platform & technical gap audit

**Date:** 2026-12-02 · **Target release:** `v0.1.31` · **Prior PyPI:** `dup-presenter==0.1.30`  
**Scope:** [Gruver87/dup-presenter](https://github.com/Gruver87/dup-presenter) only (not L1 / Market Radar).  
**Honesty:** CI green ≠ 48h soak. No sealed “mainnet-ready” claim. Full defect write-up: [`EXPERT_AUDIT_2026-12-02.md`](EXPERT_AUDIT_2026-12-02.md).

## Snapshot (on disk)

| Surface | State |
|---------|--------|
| Slide types (`ALLOWED_TYPES`) | **28** (incl. `universe_inside_3d`, `cinema_stage`) |
| MCP tools | **35** (stdio + HTTP) |
| Scripts (`scripts/*.py`) | ~121 |
| Unit tests (`tests/test_*.py`) | ~110 |
| Decks | ~65 |
| CI (`ci.yml`) | green on tip |
| PyPI OIDC | tag-push `v*.*.*` (release-only trigger was unreliable from `gh`) |
| Cinema providers | ComfyUI, Runway, fal, Kling, Luma, Veo via `cinema_router` |
| Oneshot | `cinema_oneshot` + mandatory `--budget`, fail-closed keys |

## What Presenter already owns (strengths)

1. **Deterministic product video as code** — Remotion 4 deck → broadcast H.264 + LUFS + Media QA fail-closed (CapCut/Canva do not give this control).
2. **Industrial gates** — schema, storyboard SHA bind, claim audit, egress APPROVE, offline Privacy Lock, no silent synthetic cinema.
3. **Hybrid 3D** — Three.js templates + optional Blender Cycles (`blender_stage_export` / `blender_fpv_scene` photoreal pass) + OTIO handoff to Resolve/Premiere.
4. **Agent surface** — MCP 35 tools + Agent Skill; Idea Engine / real-media / multi-agent **optional**, not required for core build.
5. **Cloud cinema router** — FLF when fal/kling/luma/veo keyed; honest `chain_first_frame` for Runway gen4_turbo.

## Competitive map (what “top platforms” do that we lack or only partially cover)

### A. Generative cinema (Runway Gen-4.5 / Kling 4.0 / Luma Ray3 / Veo 3.1 / Pika)

| Capability | Leaders (public claims) | Presenter today | Gap |
|------------|-------------------------|-----------------|-----|
| Continuous take length | Kling ~3–30s one clip; Luma edit up to ~20s | Oneshot stitches 5/10s beats → max ~40s concat | Mid-clip multi-keyframe (8–16 frames) not first-class; no single-API 30s hero without stitch |
| Native audio in gen | Veo / Kling 4.0 (sound with picture) | Separate TTS + music bed + SFX | No “picture+native dialogue in one gen” path |
| Character / product refs | Kling up to ~15 refs; Pika Scene Ingredients | Tripo emblems + still keyframes; no multi-ref identity lock API | Persistent character ID / reference pack for oneshot |
| Edit existing footage | Kling / Luma Modify Video | Stock/archive ingest + Remotion cut | No “rework uploaded 30s clip by prompt” product tool |
| Resolution | Veo/Kling 1080p–4K paths | `--hq` 1080p + `--uhd` 3840×2160 High@5.1 (working tree; soak not claimed) | Live 4K soak pack still missing |
| Upscale / finish | Runway 4K upscale | Local CAS/deband HQ; cloud adapter refuses (`productized=false`) | Verified cloud schema |
| C2PA / Content Credentials | Veo | Receipt JSON only (`c2pa: not_embedded`) | Binary Content Credentials in MP4 |

### B. Motion / presentation studios (Remotion Studio, CapCut, Raylight, AE)

| Capability | Leaders | Presenter today | Gap |
|------------|---------|-----------------|-----|
| Non-code interactive edit | CapCut / Remotion Studio / Eleven Studio | Local console + JSON/MCP; not a full NLE UI | Timeline WYSIWYG still thin vs CapCut |
| One-click social templates | CapCut | Director presets + video_pack Shorts | Consumer template marketplace missing (by design) |
| Remotion Agent/WebMCP | Remotion 2026 agent plugins | Our MCP Skill exists; not wired to Remotion’s first-party Agent Plugins | Optional alignment with Remotion Agent Skills |
| True AE-grade compositing | After Effects | Blender Cycles + Remotion effects | No AE plugin; OTIO is the bridge |

### C. Avatar / VO studios (ElevenLabs Avatars, HeyGen, Synthesia, Descript)

| Capability | Leaders | Presenter today | Gap |
|------------|---------|-----------------|-----|
| Persistent talking avatar | Eleven / HeyGen / Synthesia | `cinema_stage` default + **opt-in** HeyGen (`avatar_adapter`, never `auto`) | Eleven Avatars API; live HeyGen evidence |
| Transcript-first edit | Descript | `/api/transcript/retime` text/captions v1 (warnings: no audio warp) | Audio-aligned retime |
| Enterprise dubbing 100+ langs | HeyGen / Synthesia | RU↔EN translate_deck + isochronous | Long-tail language matrix missing |
| LMS / SCORM | Synthesia | Minimal SCORM 1.2 pack (`scorm_pack`; complete on `ended`) | Full LMS conformance suite |

## Internal technical debt / honesty holes (same repo)

1. **Docs drift:** largely closed for 28/35; residual risk if new slides land without SKILL sync.
2. **Oneshot fidelity:** Runway path cannot FLF; hero+destruction now **refuses** Runway-only chain; UX still can pick Runway on non-destruction previs.
3. **Oneshot length model:** `long_take` + Luma mid-keyframes shipped; Kling mid still start+tail only (honest).
4. **Multi-Angle Look:** documented as mandatory process; not an automatic CI hard-gate on every 3D deck (still agent/operator discipline).
5. **Universe / Tripo:** capture needs interactive egress APPROVE; not “one button green” offline.
6. **Release ops:** tag-push `v*.*.*` is the PyPI ritual — do not push until operator says «залей».
7. **No soak pack** for Presenter cinema oneshot / universe HQ / UHD claimed in this audit.
8. **Cloud upscale:** adapter present but `productized=false` (refuse until verified schema).
9. **Avatar:** HeyGen only; Eleven Avatars API not wired.

## Priority backlog (strengthen product, ordered)

### Post-0.1.30 roadmap (approved 2026-12-02) — working tree

| Step | Item | State |
|------|------|--------|
| P0 | Vendor schema evidence + router/oneshot gates | **DONE** (stubs `verified_live=false`) |
| P0 | Budget keep-on-timeout + default cap 150 | **DONE** |
| P0 | Async oneshot (JobRunner 202 + MCP Tasks note) | **DONE** |
| P1 | Coverr adapter + egress/attribution | **DONE** |
| P1 | Pexels Videos first-class B-roll + media_catalog | **DONE** |
| P1 | Local curated B-roll pack manifest | **DONE** (binaries operator-fetched) |
| P1b | Free-form planner (`template\|script\|llm`) | **DONE** |
| P1b | Character/product ref packs | **DONE** (stills; multi-ref lock not claimed) |
| P2 | Remotion Agent Skills ops path | **DONE** (docs + install script; not auto-installed) |
| P2 | Transcript audio warp (`warp_audio` atempo) | **DONE** (0.5..2.0; not Descript-grade) |
| P2 | Cycles OptiX honesty | **DONE** (`docs/CYCLES_OPTIX.md`) |

Live vendor labs / 48h soak / binary C2PA / Eleven Avatars — still open. No «залей» this change.

### P0 — correctness / ops (do first)

1. Keep **tag-push → PyPI** + CI green as non-negotiable release ritual (no “push main and stop”). — **policy on disk** (`.cursor/rules/release-and-no-subagents.mdc`); not re-run this change.
2. Sync **ARCHITECTURE / types.ts comments** to 28 templates / 35 MCP (doc honesty). — **DONE** (`ARCHITECTURE.md` already 28/35; `skills/…/deck-schema.md` + SKILL synced).
3. Oneshot: prefer FLF providers in UI copy; refuse hero destruction claims on Runway-only chain. — **DONE** (`assert_provider_ok_for_job`, console copy).

### P1 — cinema parity with 2026 gens

1. **Mid-keyframe / multi-ref** adapter for Kling/Luma (beyond start+end). — **DONE for Luma** (`supports_mid_keyframes`); Kling stays start+tail in this adapter (honest refuse mid). Live schema still unverified until evidence `verified_live=true`.
2. Optional **native-audio** ingest when provider returns soundtrack (Veo/Kling) + LUFS still fail-closed. — **DONE** (`--keep-native-audio` / assemble + `normalize_mp4_loudness`).
3. Optional **single continuous take** mode (provider max duration) without forced 5/10 stitch when FLF long-take available. — **DONE** (`--mode long_take` + `max_take_sec` gate).
4. Generation receipt in `oneshot_report.json` (model/task_id/continuity + `c2pa: not_embedded`). — **DONE (receipt fields)**; binary C2PA still open.
5. Expert audit P0 (ComfyUI kwarg, Veo stitch cap, EN speaker, UHD@5.1, destruction stems). — **DONE**; shipped in **0.1.30**.

### P2 — studio UX / avatar

1. Deeper console timeline (trim/split cinema_clip) without leaving JSON. — **DONE** (`cinema_clip_edit` + NaN/SFX/VO fixes).
2. Optional **avatar adapter** (Eleven Avatars or HeyGen) behind egress + budget — fail-closed, never default. — **DONE (HeyGen opt-in)** + `/api/avatar/status`.
3. Transcript-edit → retime — **DONE captions + optional `warp_audio` atempo** (phonetic Descript-grade alignment still open).

### P3 — finish / distribution

1. Product **4K** Remotion path + Media QA ceilings. — **DONE** (`--uhd`, High@5.1, QA 50 Mbps). Soak not claimed. **0.1.30** includes 5.1.
2. Cloud upscale adapter (optional). — **Honest refuse** (`cloud_upscale.py`, `productized=false`) + `/api/upscale/status`.
3. SCORM / embed pack if training vertical is in scope. — **DONE minimal SCORM 1.2** (complete on video `ended`; pack root hardened).

## Explicit non-goals (do not fake)

- Replacing CapCut for casual social editors.
- Claiming FLF / native audio / 4K / 48h soak without packs.
- Turning `multi-agent` into a required default (keeps fail-closed single-path builds).

## Agent / automation policy (operator ask 2026-12-02)

- Core build path stays **single-agent / single-CLI**; `--multi-agent` remains **opt-in**.
- Cursor coding sessions: do **not** spawn Task/subagents for release or critical-path work; execute CI → version bump → **tag push** → verify PyPI locally.
