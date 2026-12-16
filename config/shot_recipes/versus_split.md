---
id: versus_split
slide_type: versus_split
energy: high
duration_sec: [6, 12]
demo_deck: studio-universal-demo.json
pitfalls:
  - unbalanced left/right point counts read as bias noise
  - >5 points per side fails LQ_POINT_DENSITY soft
  - verdict missing = unfinished argument
---

# Shot recipe — `versus_split`

**Job:** adversarial compare (legacy vs fail-closed). One verdict line closes the beat.

## Deck fields

- `type: "versus_split"`
- `versus.left` / `versus.right` — `label`, `badge`, `accent`, `points`
- `versus.verdict`

## Timing

- 6–12s. VO states the rule, not every bullet.

## Pitfalls

- Mirror point counts (±1) when possible.
- Keep accents high-contrast on light themes (readability soft).

## Verify

```powershell
python scripts/layout_qa.py decks/studio-universal-demo.json
```
