# Cinema plate contract (Presenter)

Fail-closed rules for flagship `cinema_clip` decks.

## Living plate required (`cinema_cosmos`)

Under `director_preset: cinema_cosmos`, every `cinema_clip` slide must include **at least one video** shot (`.mp4` / allowed video ext).

- **Refused:** still-only chapters (PNG/JPG Ken Burns as the whole hero).
- **Escape hatch:** `cinema.allow_still_hero: true` on that slide only (explicit, logged by validation message).

Reason: Universe / ops-walk / nine-lenses beauty = living AI/3D plates + Remotion wrap. Card Ken Burns is a rejected beauty tier (`shadow-ring`).

## Free path vs Grok-class motion

| Path | Cost | Status |
|------|------|--------|
| Reuse `public/cinema/**` + `build_deck --offline-only` | $0 | **Production** |
| Blender L0–L4 + Remotion silicon wrap | $0 | **Production** |
| Comfy Wan VACE (depth + L4) | $0 GPU | **Handoff ready** — `verified_live=false` until CUDA Comfy queues a real clip |
| Cursor Grok Imagine / paid Runway·fal | paid / quota | **Opt-in only** (operator ask + egress) |

Probe: `python scripts/comfy_vace_probe.py` → writes `work/comfy_vace_status.json`.

## Operator rebuild

```powershell
python scripts/build_deck.py decks/<slug>.json --offline-only --render --overwrite [--hq]
.\scripts\rebuild_cinema_disk_masters.ps1 -Hq
```
