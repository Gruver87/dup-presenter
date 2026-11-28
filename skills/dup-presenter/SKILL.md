---
name: dup-presenter
description: Create, validate, edit, render and publish narrated slide videos (16:9 and 9:16 Shorts) with DUP Presenter through its MCP server. Use when the user works with deck JSON files, asks for a product or explainer video, a YouTube Short, a thumbnail, Media QA of an MP4, or publish copy and chapters.
---

# DUP Presenter

DUP Presenter turns a deck JSON file into a narrated video. The MCP server (`scripts/mcp_server.py`, stdio) exposes 21 tools, 3 resources and 3 prompts. Work through the MCP tools, not by editing generated files by hand.

## Pipeline

Run these steps in order. Stop at the first step that fails and report it.

1. `list_decks`: find the exact `decks/<name>.json` path.
2. `deck_doctor`: schema, assets, overwrite risk and time estimates. Do not render while `ok` is false.
3. `audit_deck_claims` (only for factual decks): verify numbers, symbols and file:line citations against a source repo.
4. `preview_stills`: check the layout first. Use `only_slide` for one slide. Pass `include_images: true` to see the PNGs inline.
5. `render_deck`: starts a background render. It returns immediately.
6. `render_status`: poll until `status` is `finished`. Check `exit_code`.
7. `run_media_qa`: the fail-closed gate on the MP4. Publish only when `ok` is `true`.
8. `build_publish_pack`: YouTube chapters, post copy, LinkedIn copy and `metadata.json` in `out/`.

Other tools:
- `plan_video_pack`: read-only build plan (main video, Short, translation, thumbnail).
- `make_short_cutdown`: 9:16 Short, 4 slides by default. Dry-run unless `write: true`.
- `render_thumbnail`: 1280x720 cover PNG only.
- `critique_deck`, `auto_fix_deck`: quality review and automatic fixes (`auto_fix_deck` previews unless `write: true`).
- `generate_ideas`, `idea_to_deck`: brainstorm from a topic, then create a deck from an idea.
- `pronunciation_dictionary`: read or extend the Russian TTS overrides before rendering.

## Editing slides

Use the slide tools instead of rewriting a whole deck file:

- `get_slide`: read one slide by id (for example `s5`).
- `update_slide`: shallow-merge fields. A `null` value removes a field. The id cannot change.
- `insert_slide`: add a complete slide object after `after_id` (empty means first).
- `remove_slide`: delete a slide. The last slide cannot be removed. The response includes the removed object.
- `move_slide`: change order with `to_index` (final 0-based position).

All of these are dry-run by default (`write` defaults to `false`). Show the returned preview to the user. Set `write: true` only after they agree. Every result must pass `validate_deck`, including asset checks, or the edit is refused and the file is unchanged. Deck paths must be plain `decks/<name>.json`; paths outside `decks/` are refused.

## Resources and prompts

- Resources: `dup://catalog/themes`, `dup://catalog/templates`, `dup://docs/deck-schema`, and one `dup://decks/<file>` per deck. Read the schema guide before writing a new deck from scratch.
- Prompts: `create-product-video`, `audit-and-fix` (needs `repo`), `make-short`. Each prompt is the pipeline above for one goal.

## Rules

- Never claim a video is ready or published unless `run_media_qa` returned `ok: true` for that exact MP4. Quote its `hard_fails` count.
- Never render while `deck_doctor` reports errors. `render_deck` refuses in that case anyway.
- Do not invent facts in narration. If a claim cannot be verified, use `audit_deck_claims` and fix or remove the slide.
- Do not overwrite `out/<slug>.mp4` unless the user asked for it (`overwrite: true`).
- Renders need Node.js and Remotion. The `lite` Docker image has no Node and returns a clear error for render tools. Use the `full` image or a local `npm ci` install.

## Errors

Tool errors come back with `isError: true` and a message that names the cause (for example `deck doctor refused to render: ...` or `slide id 's9' not found`). Report the message as is and fix the input. Do not retry an identical failing call.
