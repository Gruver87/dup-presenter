# Rule: Visual & Media QA Loop

Never jump straight from editing JSON to claiming a final master video is ready. Follow the fast-feedback QA ladder:

## Step 1 — Pre-Render Gate (`deck_doctor`)

Run `deck_doctor` on the deck path. Fix every item in `errors` before invoking Remotion:
- Missing screenshots, `.glb` models, or music files in `public/` / `assets/music/`.
- Cyrillic characters inside a `lang: "en"` deck.
- Invalid schema fields, bad `brand_kit` / `director_preset`, or fractional `playback_rate` warnings on `cinema_clip`.

## Step 2 — Static Layout Check (`preview_stills`)

Render 1–3 representative slides (`0%`, `50%`, `90%`) to PNG and inspect:
- Title / subtitle wrapping and safe margins (especially on `9:16` Shorts).
- Caption box overlap with bottom cards or KPIs.
- Contrast on `minimal_light` vs dark themes.

## Step 3 — Motion & Karaoke Spot-Check (`render_slide_clip`)

Before rendering a multi-minute deck, render a single complex slide (`hero_3d`, `model_3d`, `cinema_clip`, or a dense `kpi`) with `render_slide_clip`:
- `format: "mp4"`, `draft: true` for fast 720p motion + audio verification.
- `format: "gif"`, `gif_fps: 10`, `gif_width: 640` when sharing a lightweight visual diff in a PR, review, or chat.

## Step 4 — Full Render & Mandatory Media QA (`render_deck` → `render_status` → `run_media_qa`)

1. Start `render_deck` (`draft: false` for release masters) and poll `render_status` until `status == "finished"`.
2. Run `run_media_qa` on the rendered MP4.
3. Required pass conditions:
   - `ok == true` and `hard_fails == 0`
   - No black-frame tails (`no_black_frames`)
   - Non-silent narration audio and bounded duration
   - SHA-256 QA report matches the exact MP4 bytes on disk (one changed byte invalidates the gate).
4. Never claim a deck is publish-ready without a passing `run_media_qa` report on the exact output file.
