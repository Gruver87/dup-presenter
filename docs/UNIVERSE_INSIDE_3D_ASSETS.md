# Universe Inside 3D — asset pack recipe

`public/cinema/` is **gitignored** (large binaries). Code + deck JSON live in git; GLB / HQ frames / skybox must be regenerated or restored per machine.

Repo: [Gruver87/dup-presenter](https://github.com/Gruver87/dup-presenter)

## Locked visual defaults (production deck)

| Knob | Value | Notes |
|------|--------|------|
| Deck | `decks/dup-labs-universe-3d-inside.json` | 12 slides `universe_inside_3d` |
| Floor | `deck_floor: "glass_deck"` | Fail-closed enum in `build_deck.py` |
| Emblems | Tripo card→GLB under `cinema/product_emblems/capture/` | Quality label `tripo_card_emblem_v1` |
| Gallery | `cinema/universe3d_frames/hq/*.png` | Prefer HD extract, not soft 540p jpg |
| Render | `render.quality: "high"` + Remotion `--hq --scale 2` | TEMP on large drive if C: fills |

## 1. Tripo card emblems (required)

Hub (`dup-labs-hub`, scenes u0/u9/u10) is listed in `PRODUCT_EMBLEM_CAPTURE_GLB_PATHS` — remount **fails closed** until `capture/dup-labs-hub.glb` exists. Crop source: `emblem_crops/dup-labs-hub.png`.

```powershell
# Key stays in process env — never paste into chat / commit
.\scripts\set_tripo_key.ps1

# Interactive egress (OpenAPI v3 host — NOT api.tripo3d.ai). Grants expire <=60 min.
python scripts/egress_approve.py --host openapi.tripo3d.ai --ttl-min 30 --uses 100
# type exactly: APPROVE openapi.tripo3d.ai
python scripts/egress_approve.py --host cdn.tripo3d.ai --ttl-min 30 --uses 100

# Bake hub first (blocked without fresh APPROVE), then the rest as needed
python scripts/hero_capture_paid.py --bake --ids dup-labs-hub
python scripts/hero_capture_paid.py --bake

# Honest gate: sha256 + bytes + quality must match disk
python scripts/hero_capture_paid.py --validate

# If GLBs exist but manifest is stale (Runway labels / wrong bytes):
python scripts/hero_capture_paid.py --resync-manifest
```

Sources: `public/cinema/product_emblems/emblem_crops/<id>.png` (including `dup-labs-hub.png` for u0/u9/u10).

Runtime: `PRODUCT_EMBLEM_CAPTURE_GLB_PATHS` — missing listed GLB **fails closed** (no silent Blender fallback).

## 2. HQ gallery frames

```powershell
python scripts/regen_universe3d_hq_frames.py
python scripts/regen_universe3d_hq_frames.py --ids u0 u3 --dry-run
```

Writes `public/cinema/universe3d_frames/hq/`. Deck `gallery_frames` already point here.

## 3. Skybox + chapter HD

- Skybox: `public/cinema/universe3d_skybox_360.jpg` (required by `build_deck` when `check_assets`)
- Optional chapter HD: `public/cinema/dup_0N_*_hd.mp4` (used by HQ regen when present)

## 4. Validate deck (fail-closed)

```powershell
python -c "import json; from pathlib import Path; import sys; sys.path.insert(0,'scripts'); from build_deck import validate_deck; d=json.loads(Path('decks/dup-labs-universe-3d-inside.json').read_text(encoding='utf-8')); validate_deck(d, check_assets=True); print('OK')"
```

Unknown `deck_floor` / bad `cinema_live` video paths are refused.

## 5. Quarantine (do not productize)

Session floor A/B/L/P/T preview decks and drafts under `work/floor_preview/` and `out/*_floor*_draft*` are **lab debris**. Prefer `work/quarantine/` — not shipped as industrial evidence.

## Honesty

- Do not claim 48h soak / mainnet from stills or a single master encode.
- Tripo egress host in docs/scripts must stay `openapi.tripo3d.ai` (v3).
- Capture manifest with wrong `quality` / sha is a **FAIL**, not a warning.
