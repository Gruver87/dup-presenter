# Cinema A→Z pipeline (Presenter)

How the beautiful `cinema_clip` masters are made — and what belongs in **git** vs **disk**.

## Two layers (fail-closed)

| Layer | Paid cloud? | What |
|-------|-------------|------|
| `build_deck` + Remotion + Silero + loudnorm + Media QA | **No** (`--offline-only`) | Assembly only |
| B-roll plates under `public/cinema/` | Historically **Grok Imagine / GenerateVideo** (Nov‑27 library + later batches); optional Runway/fal | **Not** committed (`.gitignore`) |

`scripts/hero_capture_catalog.py` once said “paid Runway HD” for `dup_*_hd` — that label is a **later Tripo/refine convention**, not the Nov‑27 provenance. Authoritative: Cursor GenerateVideo + optional ffmpeg HD polish.

## Modules

```text
decks/<slug>.json          cinema_clip + voice_text (hand or LLM text-only)
  → deck_doctor
  → Silero eugene TTS + karaoke
  → music / local sfx (public/sfx/eleven/* = files, not live API)
  → src/generated/deck_resolved.json
  → Remotion CinemaClipSlide (fullscreen, grade, crossfade)
  → ffmpeg loudnorm ≈ −16 LUFS
  → media_qa (hard_fails=0)
```

```powershell
python scripts/build_deck.py decks/<slug>.json --offline-only --render --overwrite [--hq]
```

## Decks from 2026-12-04 cinema rebuilds

| Deck | Role | Plates (local, gitignored) |
|------|------|----------------------------|
| `decks/dup-labs-nine-lenses.json` | Outer orbit 07–15 mythic cinema | `public/cinema/nine_lenses/*_16x9.mp4` (+ dual `u_*` / `dup_*_hd`) |
| `decks/dup-silicon-skeleton-cinema.json` | L0→L4 skeleton + microchips cinema | `public/cinema/silicon_skeleton/*_16x9.mp4` |
| `decks/dup-presenter-silicon-inside.json` | Free Remotion wrap (`silicon_inside_3d`) | `public/cinema/silicon_inside/` Blender layers |

`dup-labs-shadow-ring` Ken Burns on product cards = **rejected** beauty tier (do not treat as Universe-class). Enforced for new work: [`PLATE_CONTRACT.md`](PLATE_CONTRACT.md) — `cinema_cosmos` requires ≥1 living video plate per `cinema_clip` (or explicit `allow_still_hero`).

## Grok Imagine policy

**Opt-in only.** Agents must not call `GenerateVideo` / Grok Imagine unless the operator explicitly asks. Rule: `.cursor/rules/no-grok-imagine-unless-asked.mdc`. Rebuild masters from plates already on disk.

## Related

- `docs/SKELETON_CINEMA_STACK.md` — free Blender → Remotion / optional Comfy·fal
- `docs/VISUAL_CONTRACT.md` — reference master profile
