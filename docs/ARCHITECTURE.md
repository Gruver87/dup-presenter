# Architecture — DUP Presenter

DUP Presenter separates **declarative deck authoring & fail-closed validation (Python)** from **deterministic 3D frame rendering (TypeScript / React / Remotion 4)** and **broadcast audio mastering / verification (FFmpeg + Media QA Gate)**.

## End-to-End Pipeline

```text
decks/<slug>.json  (or examples/*.md via scripts/md_deck.py)
   │
   ▼  1. Schema & Fact Gates (fail-closed)
      scripts/build_deck.py · scripts/deck_doctor.py · scripts/claim_audit.py · scripts/storyboard_gate.py
      - Validates slide types, required fields, theme ID parity, local asset paths
      - Optional --audit-repo verifies deck claims against a target git repository
      - Optional --require-storyboard enforces draft approval bound to exact deck SHA-256
   │
   ▼  2. Voice Synthesis, Per-Slide Content Cache & Word Alignment
      scripts/tts_engines.py · scripts/edge_engine.py · scripts/tts_cache.py · scripts/ru_speech.py · scripts/audio_fx.py
      - RU: Edge Neural TTS (dmitry / svetlana) with real WordBoundary events; offline Silero v5 fallback; Russian clips without engine events use local faster-whisper (`small`) word alignment
      - EN: Kokoro-82M v1.0 ONNX (am_michael / af_bella / ...) + local faster-whisper (base.en) ASR word alignment
      - Content-addressed per-slide cache (work/tts_cache/, SHA-256 verified, bypass with --no-tts-cache)
      - Audio conditioning: STFT de-esser, silence trimming, speech-activity envelope for dynamic music ducking
      - Procedural SFX: transition whoosh + UI pop + named SFX library (scripts/sfx_library.py)
   │
   ▼  3. Resolved Build Manifest & inputProps
      work/jobs/<slug>_<pid>_resolved.json (per-job inputProps) + src/generated/deck_resolved.json (Studio fallback)
      - Exact frame counts, audio paths, aligned word timings, resolved theme palette, aspect ratio
   │
   ▼  4. Deterministic 3D Video Render (Remotion 4 + Rspack)
      scripts/remotion_runner.mjs · src/Root.tsx · src/Composition.tsx · src/fonts.ts · src/themes.ts
      - Single-bundle, single-browser runner via @remotion/bundler (Rspack) + @remotion/renderer
      - Bundled offline variable fonts (@fontsource-variable/inter + @fontsource-variable/jetbrains-mono + @fontsource/literata)
      - Single-pass broadcast H.264 encode (yuv420p, BT.709, High@4.1 for 1080p / High@5.1 for UHD, GOP 60, +faststart)
      - TransitionSeries (fade / slide / wipe / none / whip-pan / light-leak / zoom-blur / flash-cut / glitch-cut), 16:9 (1920x1080), 9:16 (1080x1920), or 1:1 (1080x1080)
      - 30 slide templates (core + radar + showcase + `cinema_stage` + `universe_inside_3d`) + 19 themes + broadcast `LowerThirdOverlay`
      - Caption presets: box | karaoke (word-by-word highlight) | bold | minimal | highlight
   │
   ▼  5. Broadcast Audio Mastering (FFmpeg)
      - Two-pass loudnorm to -16.0 LUFS / -1.5 dBTP (48 kHz AAC 320 kbps, video stream copied lossless)
   │
   ▼  6. Fail-Closed Media QA Gate
      scripts/media_qa.py -> out/<slug>_qa.json
      - Checks H.264 video, yuv420p, dynamic bitrate ceiling (<= 16 Mbps `standard` / <= 24 Mbps `high`), 30 fps, AAC 48 kHz audio,
        exact resolution & duration, integrated LUFS (-16.0 ± 2.5), True Peak (<= -0.2 dBTP),
        black/frozen frame detection, and interior dead-air silence (<= 4.5s)
      - Non-zero hard_fails fails the build
   │
   ▼  7. Publish Pack & Distribution
      scripts/publish_pack.py -> .srt, .vtt, _chapters.txt, _post_copy.md, _metadata.json, _thumb.png
      scripts/thumbnail_studio.py · scripts/video_pack.py · scripts/github_release_uploader.py · scripts/tiktok_uploader.py
```

## Module Map

### Renderer (`src/` & `scripts/remotion_runner.mjs`)
| File | Responsibility |
|------|----------------|
| `scripts/remotion_runner.mjs` | Single-bundle (Rspack), single-browser Node runner for `stills` and single-pass broadcast `render` via `inputProps` |
| `src/index.ts`, `src/Root.tsx`, `src/fonts.ts` | Remotion entry point, offline bundled Inter + JetBrains Mono + Literata font loading (`delayRender`), composition registration (`DupPresenter`, `DupThumbnail`) |
| `src/types.ts` | TypeScript interfaces for resolved decks, all 30 slide types, `LowerThirdOverlay`, 5 caption styles, and word timings |
| `src/BeforeAfterSlide.tsx` | Animated Before/After wipe comparison slide (`before_after`) supporting paired images or metric columns |
| `src/ShowcaseSlides.tsx` | Wave 4C showcase slide templates: `bento_grid`, `device_showcase` (3D laptop/phone/browser), `animated_chart` (multi-series area & grouped bar) |
| `src/themes.ts` | Single TypeScript registry for all 19 visual palettes (`ThemeId`, `THEMES`) |
| `src/composition/deckContext.ts` | React Context (`DeckProvider` / `useDeck` / `deriveDeckRuntime`) binding `inputProps.deck` dynamically with Studio fallback |
| `src/CosmosBackdrop.tsx` | `QuantumWarpBackdrop`: concave 3D tunnel, meridians, depth rings, nebulae, and 22 transaction light beams |
| `src/StorySlides.tsx` | `LedgerLayersSlide`, `TxJourneySlide`, `MeshNetworkSlide`, `ProtocolCosmosSlide` (16:9 and 9:16 layouts) |
| `src/UniversalSlides.tsx` | `VersusSplitSlide`, `ChartStorySlide`, `StatBurstSlide`, `BRollCinematicSlide`, `CinemaClipSlide` |
| `src/RadarArenaSlides.tsx`, `src/RadarHeart3D.tsx`, `src/RadarRaymarch.ts` | Specialized 3D Three.js & raymarch radar presentation templates (`radar_arena`, `radar_heart_3d`) |
| `src/Composition.tsx`, `src/composition/*` | Composition wiring, core 3D slides, transitions, captions, stock/aurora/cosmic backdrops, and audio tracks |
| `src/Thumbnail.tsx` | 1280x720 clickable cover composition (`DupThumbnail`) |

### Build, Audio, QA & Automation (`scripts/`)
| Group | Scripts |
|-------|---------|
| **Core build & validation** | `build_deck.py`, `remotion_runner.mjs`, `ci_render_smoke.py`, `deck_doctor.py`, `claim_audit.py`, `storyboard_gate.py`, `theme_catalog.py`, `broadcast_encode.py`, `media_qa.py`, `publish_pack.py`, `cinema_preflight.py`, `clip_identity_gate.py`, `still_brief_gate.py` |
| **Speech, cache & audio DSP** | `tts_engines.py`, `tts_adapters.py` (cloud + local OpenAI-compatible `local:`), `tts_cache.py`, `edge_engine.py`, `ru_speech.py`, `audio_fx.py`, `audio_profiles.py` (loudness/SFX profiles), `sfx_library.py`, `voice_clean.py`, `voice_bench.py`, `voice_samples.py`, `calibrate_speech.py`, `pacing.py`, `speech_phrasing.py` |
| **Studio, authoring & AI** | `idea_engine.py`, `director_presets.py`, `director_script.py`, `thumbnail_studio.py`, `video_pack.py`, `studio_3d.py`, `cinema_api.py`, `cinema_router.py` (multi-provider ComfyUI/Runway/Kling/Luma/Veo fail-closed router), `polyhaven_hub.py`, `media_hub_insert.py`, `music_hub.py` (FreePD/Freesound CC0 + DSP passport), `archive_sources.py` (NASA/Wikimedia/Openverse/Smithsonian), `auto_reframe.py` (9:16 OpenCV Haar face tracking + stability gate), `visual_qa_frames.py` (keyframe grid + `--hq` sharpness diff), `voice_to_deck.py` (real live voice slicing + Whisper), `asset_store.py`, `research_agent.py`, `cloud_llm.py`, `md_deck.py`, `plan_deck.py`, `make_project_deck.py`, `analyze_project.py`, `fetch_repo.py`, `translate_deck.py` (isochronous auto-dubbing), `make_cutdown.py`, `merge_videos.py`, `stock_media.py` (Pexels/Pixabay) |
| **Security & boundaries** | `secret_guard.py`, `credstore.py`, `egress_approve.py`, `workspace_tools.py` |
| **UI capture & checks** | `capture_ui.py`, `record_ui.py`, `console_ui_check.py`, `console_click_audit.py`, `glb_viewer_check.py` |
| **Interactive interfaces** | `console_server.py` (thin HTTP entrypoint) split into `console_assets.py` (static whitelist + `/vendor/three/`), `console_system.py` (decks/timeline/Ollama/`JobRunner`), `console_get_routes.py`, `console_post_routes.py`, `console_ui.html` + `console_static/console_app.js` + generated `player.js` (`src/consolePlayer/`); `tts_adapters.py` (OpenAI / ElevenLabs / Qwen3-TTS, fail-closed); `brand_kits.py` (`config/brands/*.json`) + `export_otio.py` (OpenTimelineIO `Timeline.1` export for DaVinci/Premiere/Kdenlive); `mcp_server.py` + `mcp_tasks.py` + `mcp_http.py` (stdio & `--http` Streamable HTTP MCP 2025-11-25 with Tasks & `notifications/progress`, stdlib-only startup, 49 tools, 4 catalog resources + one per deck, 3 prompts) + `slide_edit.py`; `skills/dup-presenter/` (Agent Skills package); `pyproject.toml` + `setup.py` (`dup_presenter` launcher; the wheel bundles `scripts/`, `decks/`, `config/`, `skills/` into `dup_presenter/_bundle/`, unpacked on first run to the per-user home; `dup-presenter` = MCP server, `dup-presenter-build` = deck builder; `DUP_PRESENTER_HOME` overrides with a checkout) & `server.json` (MCP Registry manifest); `remotion_runner.mjs` removes its temp bundle after every run |
| **Publishing** | `github_release_uploader.py`, `tiktok_uploader.py`, `linkedin_copy.py` |

## Fail-Closed Invariants

1. **Theme parity:** `scripts/theme_catalog.py` (`THEME_IDS`) and `src/themes.ts` (`ThemeId`) must stay in lockstep.
2. **No silent broken assets:** `build_deck.py` refuses missing screenshots, cinema clips, or UI recordings before invoking Remotion.
3. **Honest caption timing:** Word alignment source (`WordBoundary` vs `faster-whisper` ASR vs `estimated`) and match percentage are always logged; estimated timing is never labeled as real word alignment.
4. **Verified TTS cache:** Every cached slide WAV is verified by SHA-256 digest, WAV header, and duration before reuse; any mismatch forces fresh synthesis.
5. **Broadcast QA gate:** Every rendered MP4 is verified by `media_qa.py`; `hard_fails > 0` fails the pipeline.
6. **Privacy Lock (`--offline-only`) & Egress Guard:** Blocks outbound network TTS, stock media, and unapproved egress when local-only operation is required.
7. **Cinema spend gates:** `cinema_preflight.py` refuses cinema below native 1920×1080 or on draft LTX/SVD/Wan sizes; `still_brief_gate.py` refuses stills under 1920×1080; `clip_identity_gate.py` refuses a gen-video clip whose first frame does not match the source still. Studio and the GPU worker refuse `profile=cinema` before a paid render.
