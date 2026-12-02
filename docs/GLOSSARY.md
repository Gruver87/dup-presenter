# Glossary

| Term | Meaning |
|------|---------|
| **Deck** | JSON (or Markdown→JSON) description of a presentation: slides, VO, theme, assets. Lives under `decks/`. |
| **Slug** | Deck filename stem (`studio-universal-demo-v2`) — also the `out/<slug>.mp4` basename. |
| **Slide template** | Remotion layout type (`hero_3d`, `kpi`, `cinema_stage`, …). Unknown types fail closed. |
| **Theme** | Visual skin (e.g. `quantum_ledger`) applied across slides. |
| **LUFS** | Loudness units relative to full scale. Presenter masters to about **−16 LUFS** integrated for broadcast-ish dialogue. |
| **True Peak (dBTP)** | Peak after oversampling; pipeline targets headroom (e.g. −1.5 dBTP) via two-pass loudnorm. |
| **Media QA Gate** | Post-render checks (`ffprobe`, LUFS, True Peak, dead-air) → `out/<slug>_qa.json`. |
| **Publish Pack** | Social/metadata artifacts in `out/` (chapters, post copy, LinkedIn, `metadata.json`, thumb). MCP: `build_publish_pack`. |
| **plan_video_pack** | **Read-only** multi-format plan. Does **not** write publish text or batch folders. |
| **Batch Factory** | `run_batch_factory` — RU/EN + Shorts + OTIO + covers under `work/batch/<slug>/`. |
| **deck_doctor** | Technical pre-render diagnosis (schema/assets/estimates). Not creative critique; not claim audit. |
| **critique_deck** | Director Advisor score + creative suggestions. |
| **Claim Audit** | `audit_deck_claims` / `claim_audit.py` — facts vs a real `--repo` on disk. |
| **Privacy Lock** | `--offline-only`: no network TTS / stock fetches; local engines + local assets only. |
| **Egress APPROVE** | Explicit operator approval before selected cloud/vendor calls (cinema / stock). |
| **Budget credits** | Cinema daily ledger (`DUP_CINEMA_DAILY_CREDITS`, default 150). Keep-reservation on ambiguous post-submit. |
| **Cinema Oneshot** | Paid cloud mini-blockbuster path (`cinema_oneshot` / console JobRunner). Prefer async Tasks. |
| **FLF** | First–last frame (vendor video conditioning). Schema honesty may soft-omit unverified vendors. |
| **OptiX** | NVIDIA OptiX path for Blender Cycles where documented; see `docs/CYCLES_OPTIX.md` — no invented GPU claims. |
| **Coverr / media_catalog** | Stock/video catalog adapters + curated B-roll; keys stay out of git. |
| **warp_audio** | Transcript-aligned audio retime via ffmpeg `atempo` (not a silent pitch claim). |
| **SCORM** | Minimal LMS zip under `out/scorm` — honesty: complete-on-ended, not a full LMS suite. |
| **MCP** | Model Context Protocol — stdio / Streamable HTTP tool surface (**35** tools). |
| **Fail-closed** | Refuse / error instead of silent success when invariants break. |
| **DUP Labs** | Org behind DUP Presenter / Protocol / Market Radar — separate products; do not mix evidence packs. |

See also: [DECK_SCHEMA.md](DECK_SCHEMA.md), [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md).
