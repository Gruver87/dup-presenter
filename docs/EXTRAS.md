# Extras — Idea Engine, Thumbnail Studio, Video Pack

Modules that are useful but not required for the first render.

## Idea Engine

```powershell
python scripts/idea_engine.py --topic "product launch" --out work/ideas.json
```

MCP (full profile): `generate_ideas`, `idea_to_deck`. Default agent path prefers `draft_from_prompt` / Factory.

## Thumbnail Studio

```powershell
python scripts/thumbnail_studio.py --deck decks/studio-universal-demo-v2.json --out out/cover.png
```

MCP core: `render_thumbnail`.

## Video Pack / batch

```powershell
python scripts/video_pack.py decks/saas-product-demo.json --plan-only
```

MCP full: `plan_video_pack`, `run_batch_factory`. After a single render: core `build_publish_pack`.

## Pronunciation dictionary

`config/pronunciation.json` · MCP core: `pronunciation_dictionary` · console API `GET/POST /api/pronunciation`.

## Cinema / OTIO / avatar lab

Paid or niche paths live under MCP `--profile full` (`cinema_oneshot`, `export_otio`, `avatar_lab_status`, …). Matrix: [`MCP_TOOL_MAP.md`](MCP_TOOL_MAP.md).
