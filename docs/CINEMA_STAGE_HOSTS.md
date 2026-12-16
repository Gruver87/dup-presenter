# Cinema Stage hosts (Phase 1 avatar story)

**What this is:** DUP Presenter’s shipped “avatar” path — stylized multi-actor **3D Cinema Stage** (GLB/VRM-as-glTF, deterministic lip morphs, local TTS).

**What this is not:** HeyGen / Synthesia / D-ID photoreal talking-head SaaS. That path is opt-in BYO (`avatar_lab_status` / `heygen_phase2_lab`; `verified_live` follows the on-disk evidence pack only). Do not market Stage hosts as photoreal avatars.

## Quick path (Windows)

```powershell
# 1) Materialize starter Nova / Atlas / neon stage (gitignored under public/)
python scripts/starter_actors.py

# 2) Doctor + offline master
python scripts/deck_doctor.py decks/cinema-stage-demo.json
python scripts/build_deck.py decks/cinema-stage-demo.json --offline-only --render --overwrite
```

| Artifact | Path |
|----------|------|
| Hero deck | [`decks/cinema-stage-demo.json`](../decks/cinema-stage-demo.json) |
| Master MP4 | `out/cinema-stage-demo.mp4` |
| Media QA | `out/cinema-stage-demo_qa.json` |
| Showreel (Phase 3 look) | GitHub Release `showreel-cinema-stage-look-p3` (does not rewrite Phase 1 tag) |
| Catalog | [`config/actor_catalog.json`](../config/actor_catalog.json) |

First MP4 on a clean clone (no Stage assets yet): [`windows-quickstart`](GETTING_STARTED.md) via `.\scripts\first_run.ps1 -SkipNpm -OfflineDemo`.

## Console

Open the local console → **3D Studio** / Actor & Stage Library: preview stages, promote models to actors, edit `cinema_stage` turns (camera / emotion / text). Save goes through fail-closed validation (`POST /api/cinema-stage/save-slide`).

```powershell
python scripts/console_server.py --open
```

## Schema & upgrade path

- Slide type contract: [`DECK_SCHEMA.md`](DECK_SCHEMA.md) (`cinema_stage`)
- Optional photoreal stills/MP4 via Blender: MCP `export_blender_stage` / `scripts/blender_stage_export.py` (needs Blender on PATH)
- Optional cloud talking-head (Phase 2 BYO): [AVATAR_HEYGEN.md](AVATAR_HEYGEN.md) · `scripts/heygen_phase2_lab.py` (not the default recognition story)
- Optional RPM / Avaturn / VRM import: [AVATAR_VRM_IMPORT.md](AVATAR_VRM_IMPORT.md) · `python scripts/import_rpm_actor.py <file.vrm>`

## Honesty

- Starter hosts are **procedural stylized** GLBs (`scripts/starter_actors.py`), not scanned humans.
- Lip-sync is acoustic-phonetic visemes on the narration WAV — not ML face performance capture.
- Media QA on a master is an integrity check for that encode.
- MCP listing: [Serverdex — DUP Presenter](https://serverdex.io/server/io-github-gruver87-dup-presenter)

Русский краткий путь: [GETTING_STARTED.ru.md](GETTING_STARTED.ru.md) § Cinema Stage.
