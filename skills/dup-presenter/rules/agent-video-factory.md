# Agent Video Factory (default path for “make a video”)

Overlay on existing MCP tools. Does **not** replace Cred Manager, Remotion, or Media QA.

## When to use

User asks for a product demo, pitch, changelog, short, or lesson video from a brief — start here instead of picking among all 44 tools at random.

## Profiles → genre

| Profile | Genre (idea_engine) | Typical use |
|---------|---------------------|-------------|
| `product` | `tech_explainer` | Feature / product explainer |
| `pitch` | `investor_pitch` | Pitch / fundraising story |
| `changelog` | `news_digest` | Release / update digest |
| `short` | `short_60s` | ~60s vertical-style |
| `lesson` | `tutorial` | Teaching / how-to |

CLI: `python scripts/agent_video_factory.py "<brief>" --profile product`  
(dry-run by default; `--write` only after review)

## Ordered steps (stop on first failure)

1. `list_decks` — avoid clobbering an existing slug.
2. `draft_from_prompt` (or factory CLI) — `write: false` first; then `write: true`.
3. `deck_doctor` — **do not render** while `ok` is false.
4. `preview_stills` — spot-check (mandatory before long 3D masters).
5. `render_deck` with `draft: true` → `render_status` → then master `draft: false`.
6. `run_media_qa` — publish **only** if `ok: true` and `hard_fails == 0`.
7. Optional: `build_publish_pack`, `export_pptx`, `make_short_cutdown`.

## Forbidden

- Claiming the video is ready without Media QA PASS on that exact MP4.
- Skipping doctor after write.
- Inventing `public/` asset paths.
- Silent LLM fallback (draft modes fail closed).
- Mixing this path with unpaid `cinema_oneshot` / paid plates unless the user explicitly budgets them.
