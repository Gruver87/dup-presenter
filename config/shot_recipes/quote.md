---
id: quote
slide_type: quote
energy: low
duration_sec: [4, 10]
demo_deck: showcase-theme-paper-warm.json
pitfalls:
  - title over ~220 chars hard-fails readability
  - hold under ~1.5s feels like a flash cut (LQ_HOLD_SHORT)
  - no voice + short duration = empty margin
---

# Shot recipe — `quote`

**Job:** one line that lands. Quiet energy; give the viewer a hold.

## Deck fields

- `type: "quote"`
- `title` — the quote body (budget ~220)
- optional attribution in tagline / subtitle patterns used by theme showcases

## Timing

- Prefer ≥4s hold; under 1.5s → `LQ_HOLD_SHORT`.

## Pitfalls

- Do not pack a paragraph into `title` — split slides instead.
- Theme showcase decks are the visual reference for quote chrome.

## Verify

```powershell
python scripts/readability_qa.py decks/showcase-theme-paper-warm.json
python scripts/layout_qa.py decks/showcase-theme-paper-warm.json
```
