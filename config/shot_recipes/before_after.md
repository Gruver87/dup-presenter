---
id: before_after
slide_type: before_after
energy: medium
duration_sec: [5, 10]
demo_deck: showcase-before-after.json
pitfalls:
  - more than ~5 points per side overcrowds 9:16
  - missing verdict leaves the compare unfinished
  - voice that lists every bullet races CPS
---

# Shot recipe — `before_after`

**Job:** side-by-side compare with a clear verdict. Remotion-native — not a CapCut wipe pack.

## Deck fields

- `type: "before_after"`
- `before_after.before_label` / `after_label`
- `before_after.before_points` / `after_points` (keep ≤5 each)
- `before_after.verdict`

## Timing

- 5–10s hold so both columns read.
- Narrate the *delta*, not every bullet.

## Pitfalls

- Dense point lists → `LQ_POINT_DENSITY`.
- Aspect `9:16` + long titles → `LQ_SAFE_AREA_9X16`.

## Verify

```powershell
python scripts/layout_qa.py decks/showcase-before-after.json --strict
```
