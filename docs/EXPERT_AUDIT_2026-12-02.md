# DUP Presenter — independent expert audit (2026-12-02)

**Repo:** [Gruver87/dup-presenter](https://github.com/Gruver87/dup-presenter)  
**Scope:** working tree after P0–P3 productization (oneshot / avatar / scorm / UHD).  
**Honesty:** no 48h soak, no live paid provider calls in this audit pack, no mainnet claim.

## Verdict

Industrial product path is strong (Remotion → broadcast encode → LUFS → Media QA fail-closed). Audit found **foundational defects** that would break paid runs or paint dishonest green; they are fixed in this working tree. Remaining gaps are honesty/docs, unverified vendor schemas, and soak evidence — not silent stubs on the critical path.

## P0 fixed this session

| Defect | Fix |
|--------|-----|
| ComfyUI `queue_workflow(..., out_dir=)` → `TypeError`; video kind mislabeled as still | `dest_dir` + copy to `out_path`; refuse `kind=video` |
| UHD masters encoded / graded as High@**4.1** (illegal 4K@30) | `broadcast_encode` / Remotion / HQ final / `color_pipeline` / `media_upscale` → **5.1** when >1920 |
| Oneshot `--lang en` wrote invalid speaker `andrew` | Kokoro `am_michael` + `validate_deck` before write |
| Stitched Veo planned **10s** beats after money path (`max_take_sec=8`) | Plan chunks ≤ provider max (Veo → 5s×4) |
| `DESTRUCTION_RE` missed inflections + Arabic typo in `снес` | Stem regex + Cyrillic fix |
| `skip_generate` never loaded clips | Load `work/<beat>_clip.mp4` or refuse |
| Media QA / console / MCP ignored `quality=uhd` | CLI/API/MCP accept `uhd`; infer from frame size when omitted |
| Clip trim/split accepted NaN/Inf; split duplicated VO + bad SFX | Finite checks; VO left-only; SFX window filter |
| SCORM completed on `beforeunload`; `rmtree` any `out_dir`; dotted stem zip | Complete on `video.ended`; pack root only; `{name}.zip` |

## P1 honesty / wiring fixed

- Oneshot report: `story_template`, `credits_are_estimates`, `c2pa: not_embedded`, template honesty string.
- `hq` implies `render` inside `run_oneshot` (REST/MCP parity with CLI).
- MCP: `offline_only` + UHD quality on `run_media_qa`; oneshot description labels fixed disaster template.
- Console: `/api/avatar/status`, `/api/upscale/status`; avatar overwrite guard; retime warnings.
- Assemble master: broadcast profile tags + work-dir concat list (not public litter).
- deck_doctor / Media QA: UHD disk + quality claim checks.

## Still open (honest backlog — not claimed done)

1. **Vendor schema verification** (live evidence file): fal wan-i2v tail frame, Luma mid `frameN`, HeyGen status URL `/v1` vs `/v2`, Veo download auth headers.
2. **Budget ledger**: reservation still releases on poll timeout (possible under-count of real spend); daily cap default remains unlimited when env unset.
3. **C2PA binary embed** — receipt fields only; Content Credentials not in MP4.
4. **Free-form oneshot planner** — still fixed cabin/meteor/tsunami template (now labeled).
5. **Oneshot sync HTTP/MCP** — long blocking calls; no background job yet.
6. **Transcript retime** — text/captions only; TTS alignment may overwrite at render; no audio warp.
7. **48h soak** — not run for oneshot / UHD / avatar.
8. **Cloud upscale** — `productized=false` until schema verified.

## Evidence run this change

Unit gates (local): `test_broadcast_encode`, `test_cinema_oneshot`, `test_cinema_clip_edit`, `verify_cinema_oneshot.ps1` (ruff F + unittest).  
Soak: **not run**. Live FLF/HeyGen: **not exercised**.

## Ship rule

Do not push / tag / PyPI until operator says «залей». UHD High@5.1 and oneshot P0 fixes are **unreleased** relative to PyPI `0.1.29` until the next ritual.
