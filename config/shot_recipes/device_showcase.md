---
id: device_showcase
slide_type: device_showcase
energy: medium
duration_sec: [5, 12]
demo_deck: dup-presenter-showreel.json
pitfalls:
  - missing device.media_src shows empty bezel
  - long title fights callout chrome
  - localhost URL bar claims must match honesty
---

# Shot recipe — `device_showcase`

**Job:** product UI locked inside a device frame (laptop/phone) with optional callouts.

## Deck fields

- `type: "device_showcase"`
- `device.kind` — e.g. `laptop`
- `device.media_src` — still under `screens/` or resolved media
- `device.url_bar` / `caption` / `callouts` / `tilt_deg`

## Timing

- 5–12s so the screen still is readable; VO names one CTA.

## Pitfalls

- Title + many callouts → soft density warn.
- Do not invent live egress in VO if the still is localhost-only.

## Verify

```powershell
python scripts/deck_doctor.py decks/dup-presenter-showreel.json
```
