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

CLI:
- `python scripts/agent_video_factory.py "<brief>" --profile product`
- `python scripts/agent_video_factory.py --use-sample-brief --profile pitch`
- `python scripts/agent_video_factory.py --list-briefs`
- `--write` writes the deck **and** applies the profile Brand Kit (use `--skip-brand-kit` to opt out)  
(dry-run by default; `--write` only after review)

Sample briefs live in `docs/guides/factory_briefs/`.

## Ordered steps (stop on first failure)

**Factory CLI (`--write`) already runs 2–4** (optional `--pptx`, `--preview-stills`, `--render-draft`). You continue with poll → Media QA → master.

1. `list_decks` — avoid clobbering an existing slug.
2. `draft_from_prompt` (or factory CLI) — `write: false` first; then `write: true`.
3. `apply_brand_kit` — factory `--write` applies it (`override_existing: false`); MCP path: dry-run first, then write.
4. `deck_doctor` — **do not render** while `ok` is false (factory re-runs this on `--write`).
5. `preview_stills` — factory `--preview-stills` does `s1` only; else **agent** full stills before long masters.
6. `render_deck` draft — factory `--render-draft` starts background job; poll `--render-status <slug>` (`started≠PASS`). Master `draft: false` stays **agent**.
7. `run_media_qa` — factory `--media-qa <slug>` on `out/<slug>_draft.mp4` (exit 0 only on real PASS); or MCP `run_media_qa`. Publish **only** if `ok: true` and `hard_fails == 0`.
8. Optional: `build_publish_pack`, `export_pptx` / factory `--pptx`, `make_short_cutdown`.

Look at plan JSON fields `factory_ran`, `agent_next`, and `agent_cli` — do not treat `started=true` or a written deck as Media QA PASS.

## Forbidden

- Claiming the video is ready without Media QA PASS on that exact MP4.
- Skipping doctor after write.
- Inventing `public/` asset paths.
- Silent LLM fallback (draft modes fail closed).
- Mixing this path with unpaid `cinema_oneshot` / paid plates unless the user explicitly budgets them.
