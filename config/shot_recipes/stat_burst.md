---
id: stat_burst
slide_type: stat_burst
energy: high
duration_sec: [3, 6]
demo_deck: showcase-animated-chart.json
pitfalls:
  - headline over ~24 chars clips hard (RD_STAT_HEADLINE_LEN)
  - too many chips become noise on 9:16
  - voice denser than ~18 CPS fails layout_qa soft
---

# Shot recipe — `stat_burst`

**Job:** one number / short headline punch. Hold the beat; do not narrate a paragraph.

## Deck fields

- `type: "stat_burst"`
- `stat_burst.headline` — short (budget ~24)
- `stat_burst.kicker` / `caption` / `chips` — optional support

## Timing

- Prefer `duration_sec` 3–6s with a short `voice_text`.
- Music cue / SFX impact at `0.0` works; do not stack three impacts.

## Pitfalls

- Long headlines → hard readability fail.
- Empty title + long caption reads as dead space (`LQ_SPARSE_HOLD`).

## Verify

```powershell
python scripts/layout_qa.py decks/showcase-animated-chart.json
python scripts/deck_doctor.py decks/showcase-animated-chart.json
```
