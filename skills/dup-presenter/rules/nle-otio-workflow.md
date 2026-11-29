# Rule: NLE Handoff (OpenTimelineIO `.otio`) & Series Stitching

## Exporting to DaVinci Resolve / Premiere Pro / Kdenlive (`export_otio`)

DUP Presenter exports standard **OpenTimelineIO `Timeline.1`** JSON files via `export_otio` (MCP) or `python scripts/export_otio.py decks/<slug>.json`.

### What the `.otio` timeline contains

- **Timeline Markers (`Stack.1`)**: one color-coded chapter marker per slide (`hero_3d` cyan, `kpi` green, `cinema_clip` orange, `model_3d` purple, `outro_3d` magenta) with narration text in the comment field.
- **`V1 · Slides` (`Video`)**: one `Clip.2` per slide with exact frame ranges, `SMPTE_Dissolve` `Transition.1` items between slides (when transitions are enabled), and `ExternalReference.1` pointing to `out/<slug>.mp4` if rendered (otherwise `MissingReference.1` carrying slide metadata).
- **`A1 · Voiceover` (`Audio`)**: narration WAV clips (`public/voice/...`) aligned to exact slide starts + `voice_delay_sec` via `Gap.1`.
- **`A2 · Music & Ambient` (`Audio`)**: background music or ambient bed track when present and `include_music=true`.

### Timing honesty

- If `src/generated/deck_resolved.json` matches the deck (`source_deck_sha256` or `slug` + slide IDs), `timing_source` is `"resolved"` (frame-exact).
- Otherwise `timing_source` is `"estimated"` (derived from `duration_sec` or speech-rate calibration). Pass `require_resolved: true` whenever frame-exact NLE sync is mandatory.

## Stitching Multi-Part Series (`merge_videos`)

When combining 2+ rendered decks (e.g. intro + deep dive + outro, or a multi-episode series):
1. Ensure every input `out/<clip_slug>.mp4` exists and passed `run_media_qa`.
2. Call `merge_videos` with `out_slug` and ordered `clip_slugs` (refuses to overwrite existing `out/<out_slug>.mp4` unless `overwrite: true`).
3. `merge_videos` automatically shifts and merges matching `.srt` and `.vtt` subtitle sidecars.
4. Re-run `run_media_qa` on the merged MP4 before publishing.
