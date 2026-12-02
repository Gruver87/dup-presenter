# DUP Presenter — platform & technical gap audit

**Date:** 2026-12-02 · **Repo tip:** `c0a2fcc` · **Version on PyPI:** `dup-presenter==0.1.28` · **Commits:** 138  
**Scope:** [Gruver87/dup-presenter](https://github.com/Gruver87/dup-presenter) only (not L1 / Market Radar).  
**Honesty:** CI green ≠ 48h soak. No sealed “mainnet-ready” claim. Comparisons use public vendor pages / industry writeups as of 2026-12-02, not side-by-side A/B lab packs on disk.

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
| Resolution | Veo/Kling 1080p–4K paths | Masters 1080p (`--hq`); no 4K Remotion product path | 4K encode + QA ceilings |
| Upscale / finish | Runway 4K upscale | Local CAS/deband HQ chain | No cloud upscale adapter |
| C2PA / Content Credentials | Veo | Not implemented | Provenance watermark/metadata for AI clips |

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
| Persistent talking avatar | Eleven / HeyGen / Synthesia | `cinema_stage` GLB/VRM + ARKit/VRM visemes; ElevenLabs as **voice** adapter only | No HeyGen/Synthesia/Eleven Avatar API productization |
| Transcript-first edit | Descript | Word karaoke + voice_to_deck | No “edit transcript → retime video” loop |
| Enterprise dubbing 100+ langs | HeyGen / Synthesia | RU↔EN translate_deck + isochronous | Long-tail language matrix missing |
| LMS / SCORM | Synthesia | Publish pack (chapters, metadata) | No SCORM/embed training package |

## Internal technical debt / honesty holes (same repo)

1. **Docs drift:** `docs/ARCHITECTURE.md` still says “27 templates” in places while code/README are at **28** / MCP **35**.
2. **Oneshot fidelity:** Runway path cannot FLF; destruction/continuity weaker than Kling/Luma/Veo — already labeled, but UX still defaults `auto` and can land on Runway.
3. **Oneshot length model:** beat grid locked to 5/10s; platforms moved to continuous 15–30s + mid keyframes.
4. **Multi-Angle Look:** documented as mandatory process; not an automatic CI hard-gate on every 3D deck (still agent/operator discipline).
5. **Universe / Tripo:** capture needs interactive egress APPROVE; not “one button green” offline.
6. **Release ops:** first PyPI attempt via `release:published` failed to start; fixed by tag-push workflow — operators must **`git push origin vX.Y.Z`**, not only `gh release create`.
7. **No soak pack** for Presenter cinema oneshot / universe HQ claimed in this audit.

## Priority backlog (strengthen product, ordered)

### P0 — correctness / ops (do first)

1. Keep **tag-push → PyPI** + CI green as non-negotiable release ritual (no “push main and stop”).
2. Sync **ARCHITECTURE / types.ts comments** to 28 templates / 35 MCP (doc honesty).
3. Oneshot: prefer FLF providers in UI copy; refuse hero destruction claims on Runway-only chain.

### P1 — cinema parity with 2026 gens

1. **Mid-keyframe / multi-ref** adapter for Kling/Luma (beyond start+end).
2. Optional **native-audio** ingest when provider returns soundtrack (Veo/Kling) + LUFS still fail-closed.
3. Optional **single continuous take** mode (provider max duration) without forced 5/10 stitch when FLF long-take available.
4. C2PA / generation receipt in `oneshot_report.json` (model, seed/task id, continuity_mode).

### P2 — studio UX / avatar

1. Deeper console timeline (trim/split cinema_clip) without leaving JSON.
2. Optional **avatar adapter** (Eleven Avatars or HeyGen) behind egress + budget — fail-closed, never default.
3. Transcript-edit → retime slide audio (Descript-like) for live `voice_audio` decks.

### P3 — finish / distribution

1. Product **4K** Remotion path + Media QA ceilings.
2. Cloud upscale adapter (optional).
3. SCORM / embed pack if training vertical is in scope.

## Explicit non-goals (do not fake)

- Replacing CapCut for casual social editors.
- Claiming FLF / native audio / 4K / 48h soak without packs.
- Turning `multi-agent` into a required default (keeps fail-closed single-path builds).

## Agent / automation policy (operator ask 2026-12-02)

- Core build path stays **single-agent / single-CLI**; `--multi-agent` remains **opt-in**.
- Cursor coding sessions: do **not** spawn Task/subagents for release or critical-path work; execute CI → version bump → **tag push** → verify PyPI locally.
