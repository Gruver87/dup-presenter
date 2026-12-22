# Deck Schema Reference (`decks/*.json`)

Every presentation in DUP Presenter is defined by a declarative JSON deck validated fail-closed by `scripts/build_deck.py` and `scripts/deck_doctor.py`.

**Machine schema (v1):** [`schemas/deck.v1.schema.json`](../schemas/deck.v1.schema.json) — export/check with `python scripts/export_deck_schema.py [--check]`. JSON Schema is for LLM constrained decoding and external authors; **`validate_deck` remains the authority** (unknown fields / asset presence still fail closed at build time).

## Top-Level Fields

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `slug` | `string` | Yes | Output identifier (`out/<slug>.mp4`, `_qa.json`, `.srt`, `.vtt`, etc.) |
| `lang` | `"ru" \| "en"` | Yes | Narration and UI label language (`ГАРАНТИЯ:` vs `GUARANTEE:`) |
| `theme` | `ThemeId` | Yes | One of the 19 themes in `scripts/theme_catalog.py` / `src/themes.ts` |
| `aspect` | `"16:9" \| "9:16" \| "1:1"` | No | Video aspect ratio (default `"16:9"`, `1920×1080`; `"9:16"` = `1080×1920`; `"1:1"` = `1080×1080`) |
| `brand` | `string` | No | Top-left brand badge text (e.g. `"DUP LABS"`) |
| `brand_kit` | `string` | No | Reusable Brand Kit profile ID from `config/brands/<id>.json` (built-in: `dup-labs`, `investor-clean`, `dev-launch`, `saas-clean`, `atelier-gold`, `signal-reel`, `porcelain-editorial`, `sage-studio`, `ember-editorial`, `matcha-brief`; see `scripts/brand_kits.py`). Applied by `build_deck.py` before `director_preset` with `override_existing=False`: explicit deck keys always win. Unknown kit = fail-closed error. |
| `burn_captions` | `boolean` | No | Enable burned-in captions (default `true`) |
| `caption_style` | `"box" \| "karaoke" \| "bold" \| "minimal" \| "highlight"` | No | Caption preset (`"box"` default, `"karaoke"` word highlight, `"bold"` vertical, `"minimal"` translucent broadcast strip, `"highlight"` viral active-word pill) |
| `transition_style` | `"fade" \| "slide" \| "wipe" \| "none" \| "whip-pan" \| "light-leak" \| "zoom-blur" \| "flash-cut" \| "glitch-cut"` | No | Remotion `TransitionSeries` style (cinematic styles auto-pair with procedural SFX) |
| `transition_frames` | `number` | No | Transition overlap duration in frames (at `fps: 30`) |
| `sfx_enabled` | `boolean` | No | Procedural transition whoosh and UI pop SFX |
| `sfx_volume` | `number` | No | SFX gain (`0.0–1.0`, e.g. `0.16`) |
| `music` | `object` | No | `{ "enabled": true, "file": "track.mp3", "volume": 0.1, "duck_db": -10.5 }` |
| `voice` | `object` | Yes | `{ "engine": "edge_tts" \| "kokoro_v1" \| "silero_v5_ru", "lang": "ru" \| "en", "speaker": "...", "speaker_b": "..." (podcast only), "rate": "96%", "mode": "single" \| "podcast" }`. `mode: "podcast"` = two-voice dialogue (`speaker` = A, `speaker_b` = B, optional per-slide `dialogue: [{ speaker: "A" \| "B", text }]`). Any other value falls back to single-voice narration. |
| `director_preset` | `string` | No | One of `cinema_cosmos`, `fast_shorts`, `documentary`, `news_flash`, `tech_pitch`, `saas_product`, `creator_clean`, `atelier_gold`, `signal_reel`, `editorial_porcelain`, `sage_brief`, `ember_editorial`, `matcha_brief` (see `scripts/director_presets.py`). Applied by `build_deck.py` before validation with `override_existing=False`: explicit deck keys always win. Unknown preset = fail-closed error. |
| `slides` | `Slide[]` | Yes | Ordered array of slide objects |

## Supported Themes (`theme`)

- **Dark:** `neon_cyber` (default), `quantum_ledger`, `cosmic_radar`, `terminal_green`, `deep_ocean`, `sunset_orange`, `cyber_magenta`, `aurora_purple`, `mono_graphite`, `neural_desk`, `obsidian_gold`, `glacier_signal`, `ember_ink`, `matcha_noir`
- **Backdrop:** each theme keeps one illustrated world on every slide. 16:9 uses the landscape scene. 9:16 uses a vertical scene for that same world. 1:1 cover-crops the landscape scene. The old shared aurora grid is no longer the deck background.
- **Photo plate:** if `public/visual/photos/<world>_<landscape|portrait|square>.jpg` (or png/webp) is on disk, `build_deck.py` sets `world_plate` and `world_plate_kind: photo`. A missing file does not invent a photograph.
- **Cycles plate:** `obsidian_gold` uses `public/visual/worlds/gold_hall_landscape.png` when that file is on disk and no photo plate won. The PNG is a local path-traced plate, not a photograph. A missing file falls back to the illustrated world. Build plates with `blender --background --python scripts/build_world_plates.py`.
- **9:16 safe area:** burned captions sit 220 px above the bottom and 148 px in from the right. Slide chrome and showcase cards keep 400 px clear at the bottom so bold captions stay off the cards.
- **1:1:** square decks use the narrow column layout. Captions sit 72 px above the bottom.
- **Light:** `minimal_light`, `paper_warm`, `corporate_blue`, `porcelain_ink`, `sage_studio`

## Supported Slide Types (`slide.type`)

Every slide requires `id`, `type`, `title`, and `voice_text` (or explicit timing). Optional common fields: `tag`, `subtitle`, `duration_sec`, `voice_delay_sec`.

| `type` | Purpose | Required Type-Specific Payload |
|--------|---------|--------------------------------|
| `hero_3d` | Opening title slide with gradient typography, badges, and rotating 3D cube | `pills` (optional), `cube_faces` (6 strings, optional) |
| `outro_3d` | Closing slide with repository URL, badges, tagline, and 3D cube | `url`, `tagline` (optional), `badges` (optional), `cube_faces` (optional) |
| `code_split` | Split-screen: left bullet cards, right 3D code window with line animation | `bullets`, `code: { filename, lines: [{ text, color }] }` |
| `screen_split` | Split-screen with real screenshots and virtual auto-zoom camera | `bullets`, `screens: [{ src, caption, focus?: { x, y, zoom } }]` |
| `ui_recording` | Live Playwright UI recording clip embedded as a 3D video slide | `recording: { src, caption? }` (clip duration probed via `ffprobe`) |
| `arch_flow` | 3D architecture pipeline with animated packet flow | `nodes`, `links` / flow payload |
| `kpi` | Key metric cards (1–4 items; floating numbers & concave angling in `quantum_ledger`) | `kpis: [{ value, label }]` (1–4 items) |
| `timeline` | Step-by-step pipeline or roadmap (2–6 steps) | `steps: [{ title, desc, ... }]` (2–6 items) |
| `terminal` | Animated terminal output window | `terminal` / command output lines |
| `quote` | Single highlighted quote card with attribution | `title` (<= 220 chars), optional `subtitle` |
| `ledger_layers` | 3D isometric stack of architecture layers with per-layer guarantee banner | `layers: [{ id, name, tech, desc, guarantee, accent? }]` (3–6 items) |
| `tx_journey` | Animated transaction lifecycle: Merkle tree folding, `prev_hash` block chain, RocksDB seal | `journey: { tx_label, amount_label, signature_label, merkle_leaves[4], blocks[3..5], steps[3..6] }` |
| `mesh_network` | 3–4 node P2P mesh topology with propagation pulses, probes, and recovery cards | `mesh: { protocol_label, chain_id, probe_label, nodes[3..4], recovery_steps[2..4] }` |
| `protocol_cosmos` | Central holographic crypto reactor + 6 angled 3D stations + optical conduits + red fail-closed shield | `cosmos: { core_title, core_subtitle, core_badges[2..4], stations[6] (3 left + 3 right, unique ids) }` |
| `versus_split` | A vs B 3D comparison columns with pulsing `VS` center and optional verdict | `versus: { left: { label, points[2..5] }, right: { label, points[2..5] }, verdict? }` |
| `chart_story` | Animated `bar` / `line` / `donut` chart with spring-grown values | `chart: { kind: "bar" \| "line" \| "donut", series[2..8] of { label, value >= 0, display?, color? }, unit?, source_note?, render_mode? ("2d" \| "3d", default "2d") }` — `3d` renders bar/line/donut in Three.js (extruded bars, tube line, donut sectors) with overlay labels; `2d` is the SVG chart |
| `stat_burst` | High-impact hook slide (giant floating headline + energy ring), for the first 3–5 seconds | `stat_burst: { headline (1..24 chars), kicker?, caption, chips? (<= 3) }` |
| `broll_cinematic` | Full-bleed cinematic Ken Burns slide with vignette and thesis callouts | `broll: { image? (safe relative path, no ".."), badge?, caption?, callouts? (0..3) }` |
| `cinema_clip` | Full-screen cinematic scene (single clip or multi-shot sequence of videos & Ken Burns stills, no chrome) | `cinema: { src? \| shots?[1..8], badge?, loop? (default true), crossfade_frames? (0..30, default 12), zoom? (1.0..1.5), start_sec?, end_sec?, playback_rate? (0.25..2.0), audio_volume? (0..1, auto-ducked; clip must have audio stream), letterbox?, grade? ("none" \| "cinema_warm" \| "cinema_cold" \| "noir" \| "vivid"), allow_still_hero? (bool, default false) }`; each shot supports `{ src, kind?, duration_sec?, start_sec?, end_sec?, playback_rate?, zoom?, pan_x?, pan_y?, audio_volume? }`; without `src`/`shots` a `background_query` is required. Under `director_preset: cinema_cosmos`, still-only heroes are **refused** unless `allow_still_hero=true` (see [`PLATE_CONTRACT.md`](PLATE_CONTRACT.md)) |
| `model_3d` | Full-bleed 3D model turntable from a local `.glb` (Three.js + GLTFLoader, deterministic rotation per frame) | `model3d: { model: "models3d/x.glb" (safe relative path under public/, must start with the GLB `glTF` magic), scale? (0.1..5.0, default 1.0), rotate_deg_per_sec? (-360..360, default 20), headline?, caption?, look?: `"studio"` \| `"cinema_nexus"`, material_preset?: `"cyber_crystal"` \| `"liquid_chrome"` \| `"neon_glass"` \| `"raw"` (default `raw`) }`. The `.glb` must exist at validation time. Rebuild Nexus: `python scripts/build_github_constellation_glb.py`. See cyber_crystal + bridges below. |
| `universe_inside_3d` | Spatial Three.js constellation (Tripo card emblems + orbit camera + TV panels). Asset recipe: [UNIVERSE_INSIDE_3D_ASSETS.md](UNIVERSE_INSIDE_3D_ASSETS.md) | `universe3d: { scene (u0_genesis_universe…u11_presenter_finale), shots[1..n], badge?, gallery_frames?[0..4], deck_floor?: "obsidian_plinth" \| "glass_deck" \| "techno_circuit" \| "reactor_pit" \| "cinema_live", deck_floor_video? (required asset when floor video path set), deck_floor_clip_sec? (1..120), material_preset?: `"cyber_crystal"` \| `"liquid_chrome"` \| `"neon_glass"` \| `"raw"` (default `raw`) }`. Unknown `deck_floor` = fail-closed. Production pin uses `glass_deck`. |
| `bento_grid` | Adaptive 2/3-column Apple/Linear-style Bento card grid with spring reveal and active focus sweep | `bento: { columns?: 2 \| 3, cards[2..6]: [{ title, value?, subtitle?, badge?, accent?, span?: 1 \| 2 }], footnote? }` |
| `device_showcase` | 3D-tilted `laptop`, `phone`, or `browser` mockup frame displaying an image/video from `public/` with optional callouts | `device: { kind: "laptop" \| "phone" \| "browser", media_src (safe path under public/, .png/.jpg/.jpeg/.webp/.mp4/.webm/.mov), url_bar?, caption?, tilt_deg? (-25..25), callouts?[0..4]: [{ label, value?, accent? }] }` |
| `animated_chart` | Multi-series animated `area` or `grouped_bar` visualization with legend, Y grid, and highlighted inflection point | `animated_chart: { kind: "area" \| "grouped_bar", x_labels[2..10], series[1..4]: [{ name, values[len==x_labels], color? }], unit?, highlight_index?, highlight_label?, source_note?, render_mode? ("2d" \| "3d", default "2d") }` — `3d` renders area / grouped bars in Three.js with a deterministic camera framing and highlight; `2d` is the SVG chart |
| `cinema_stage` | Full-bleed Three.js 3D Cinema Stage & optional headless Blender Cycles/EEVEE backend with 1–3 `.glb`/`.vrm` (VRM 0.x/1.0, Mixamo, Ready Player Me, starter) actors, multi-voice dialogue turns, deterministic `AnimationMixer.setTime`, 30 fps RU/EN acoustic-phonetic ARKit/VRM viseme lip-sync (`aa`/`ee`/`oh`/`ou`/`pp`), expressive emotions, deterministic eye-gaze (`head`/`leftEye`/`rightEye`) & speech-driven arm gestures, 3-point lighting, and cinematic camera cuts | `cinema_stage: { stage? (catalog stage id or safe .glb path), lighting?: "studio_3point" \| "dramatic" \| "neon_studio", actors[1..3]: [{ id, model?, slot?: "left" \| "center" \| "right", scale? (0.2..3.0), voice?, label? }], turns[1..20]: [{ actor, text, camera?: "wide" \| "closeup" \| "over_shoulder" \| "auto", emotion?: "neutral" \| "happy" \| "serious" \| "surprised", gaze?: "auto" \| "camera" \| "speaker" \| "audience" }], caption? }` (starter assets `nova-host`, `atlas-cohost` with 6 ARKit morphs + humanoid nodes & `neon-studio-stage` materialize deterministically via `scripts/starter_actors.py`; registered in `config/actor_catalog.json`) |
| `before_after` | Split-screen Before/After visual or metric comparison with animated wipe divider | `before_after: { before_label?, after_label?, before_image?, after_image?, before_points?[1..5], after_points?[1..5], verdict?, wipe_sec? }` (requires either paired safe `public/` images or paired bullet lists) |

### `material_preset: "cyber_crystal"` (SwiftShader-safe)

Tuned in `src/composition/premiumGlbMaterials.ts` (`CYBER_CRYSTAL_TUNING`) so RoomEnvironment + emissive + Bloom do **not** crush into a white blob under headless Chromium:

- Background `#020617` → `#09152b`; `environmentIntensity` / `envMapIntensity` **0.45**
- Bloom: strength **0.16**, threshold **0.90**, radius **0.35**; ACES exposure **0.95**; `toneMapped: true`
- Chrome frame `#1e293b` metalness 0.92; sapphire glass `#0284c7` opacity 0.80 + cyan `EdgesGeometry`; core emissive **0.55** (`#00d4ff`)

### Offline cinema bridges (optional)

1. **Blender Crystal Render (Cycles CPU + OIDN)** — true glass/chrome without a discrete GPU:
   ```powershell
   python scripts/blender_crystal_render.py --glb public/models3d/dup-github-constellation-open.glb --out public/uploads/nexus_hq.png
   python scripts/blender_crystal_render.py --glb … --out out/orbit/frame.png --frames 90 --fps 30
   ```
   Fail-closed if Blender is missing (install from [blender.org](https://www.blender.org/download/)).

2. **ComfyUI Bridge (local loopback)** — img2img / ControlNet Depth|Canny polish of a Remotion still:
   ```powershell
   python scripts/build_deck.py decks/your.json --only-slide s1 --preview-stills
   python scripts/comfyui_bridge.py --image out/<slug>_stills/s1.png --prompt "…" --slug nexus
   ```
   Writes `public/uploads/comfy_<slug>.png` for `broll_cinematic`. Fail-closed if `http://127.0.0.1:8188` is down (CPU/OpenVINO ComfyUI OK for laptops without NVIDIA).

### Broadcast Lower-Third, Live Voice & Isochronous Auto-Dubbing (any slide)

- `lower_third`: `{ name, role?, badge?, accent?, start_sec?, duration_sec? }` — renders an animated broadcast speaker chyron (`LowerThirdOverlay`) on any slide.
- `voice_audio` + `voice_words`: relative WAV path under `public/` (e.g. sliced by `scripts/voice_to_deck.py` from a real recorded speech track) + faster-whisper word timings. When set, `build_deck.py` uses the original recording directly (`voice_rate_used: "live"`) instead of synthesizing TTS.
- `target_duration_sec` + top-level `dubbing: { isochronous: true, reference_deck?, rate_min?, rate_max? }`: isochronous auto-dubbing (`scripts/translate_deck.py --isochronous` + `scripts/pacing.py`) converges TTS speech rate within bounded `[0.92x, 1.12x]` so translated slides stay aligned to reference cuts and `music.drop_sec`, recording `dub_drift_sec` in the resolved manifest.

### Per-Slide SFX Cues (any slide type)

Any slide may declare `sfx: [{ src | name, at_sec, volume?, duration_sec? }]` (0..8 cues). Each cue has **exactly one** of:
- `src`: a safe relative audio path under `public/` (`.wav`, `.mp3`, `.ogg`, `.m4a`, `.flac`) that must exist on disk;
- `name`: an effect from the named SFX library (`scripts/sfx_library.py`): `whoosh`, `pop`, `impact`, `tick`, `riser`, `ding`, `click`, `terminal`, `error`, `success`. Library files are synthesized locally and deterministically into `public/sfx/library/` (gitignored, with `manifest.json` sha256s); `build_deck` resolves `name` to `src` before validation. Unknown names are refused.

Playback is automatically ducked under speech.

### Per-Slide Music Direction (`music_cue`, any slide type)

Any slide may declare `music_cue` (requires `deck.music.enabled: true`; refused otherwise so cues are never silently ignored):
```json
{
  "action": "continue | mute | boost | switch",
  "track": "filename.mp3 or catalog id (required ONLY for switch)",
  "start_offset_sec": 24.5,
  "fade_sec": 0.8,
  "gain_db": 3.5
}
```
- `action: "mute"` — smooth raised-cosine fade to silence for a dramatic pause (`gain_db` is refused on `mute`).
- `action: "boost"` — smooth gain surge on hooks/reveals (default `+3.5 dB`, range `-12..+6 dB`).
- `action: "switch"` — equal-power crossfade to another track inside `assets/music/`. `start_offset_sec` accepts either a number `>= 0` or `"drop"` (resolved to the track's DSP-measured climax point from `assets/music/catalog.json` / `scripts/music_library.py`).
- `action: "continue"` — keep current track playing continuously with speech ducking.
- `fade_sec`: optional float in `[0.2, 3.0]` (default `0.8`).

When any slide declares `music_cue`, `build_deck.py` calls `scripts/music_director.py` to pre-mix a single deterministic, peak-safe 48 kHz stereo score WAV (`public/music/<slug>_score.wav`), which Remotion plays through its existing frame-level speech-ducking bus before final `-16 LUFS` / `-14 LUFS` mastering. CC BY / CC BY-SA tracks from `assets/music/catalog.json` are automatically credited in `out/<slug>_post_copy.md`.

## Audio-Reactive Bars (`audio_viz`, any slide)

`audio_viz: "off" | "bars"` (default `off`). `"bars"` draws a 32-bar spectrum in the top-right corner, computed from the slide's own narration WAV (`@remotion/media-utils`, frame-deterministic). Any other value is refused by `validate_deck`.

## Voice Adapters (optional, fail-closed)

`voice.speaker` (and `speaker_b`, podcast) may also be an adapter id. Adapter voices speak plain text only: a per-slide `voice_ssml` on an adapter voice is refused, not ignored.

| Speaker id | Engine | Requirements | Notes |
|---|---|---|---|
| `openai:<voice>` | OpenAI `/v1/audio/speech` | `OPENAI_API_KEY`; optional `DUP_OPENAI_TTS_MODEL` (default `gpt-4o-mini-tts`); voice in `alloy, ash, ballad, coral, echo, fable, nova, onyx, sage, shimmer, verse` | Sends narration text to `api.openai.com`. Needs a per-host egress approval (`python scripts/egress_approve.py --host api.openai.com`). |
| `elevenlabs:<voice_id>` | ElevenLabs text-to-speech | `ELEVENLABS_API_KEY`; optional `DUP_ELEVENLABS_MODEL` (default `eleven_multilingual_v2`) | Sends text to `api.elevenlabs.io`. Egress approval required. Deck rate must be within 70%..120% (provider speed range). |
| `local:<voice>` | Any local OpenAI-compatible `/v1/audio/speech` server (Kokoro-FastAPI, OpenedAI-Speech, Piper HTTP, ...) | `DUP_LOCAL_TTS_URL` (default `http://127.0.0.1:8880/v1/audio/speech`), optional `DUP_LOCAL_TTS_MODEL` (default `kokoro`). Voice: 1..64 chars `[A-Za-z0-9_.-]`. The server must answer with WAV. | URL host must be loopback (`127.0.0.1`, `localhost`, `::1`), otherwise refused. Sends **no API key** and needs **no egress approval**: no text leaves the machine. Allowed under `--offline-only`. Set `voice.lang` explicitly. Verified end-to-end against real Kokoro-82M weights (Wave 4D). |
| `qwen3:<name>` | Qwen3-TTS, local GPU | `DUP_QWEN3_MODEL_DIR` (weights dir), `torch` with CUDA, `qwen-tts` | Fail-closed preflight + `Qwen3TTSModel.from_pretrained(..., device_map="cuda:0", local_files_only=True)` and `generate_custom_voice`. Covered by mocked unit tests; **not verified on live GPU hardware in this environment** (no NVIDIA GPU/weights present). Never downloads or falls back silently. |

Rules: `--offline-only` (Privacy Lock) refuses any `openai:` / `elevenlabs:` voice before a request is made. A failed cloud call fails the build; it does not switch voices silently. Keys live only in environment variables and are bound to their provider host in `scripts/secret_guard.py`.

Language: adapter voices are language-neutral. Set `voice.lang` explicitly; without it the deck language falls back to `ru`.

## Cinema Video Engine (`media_engine`)

Optional top-level field. `"offthread"` (default) keeps Remotion `OffthreadVideo` for cinema clip shots. `"media"` uses `@remotion/media` (`Video`) with `disallowFallbackToOffthreadVideo` set, so a decode failure fails the render instead of switching engines silently. Measured on the same deck (`big-bang-cinema-real`, 12 frames, 0–170 s): the two engines produce the same scene and layout but are **not bit-identical**: PSNR 20–26 dB, differences in fine nebula texture (mean abs diff 5.8–13.3 on a 0–255 scale). Full-resolution check (1920x1080 stills, 8 frames, first two cinema slides, `work/ab2_analyze.py`, dev tool): same timing (source index advances 1:1 with film time), mean RGB delta media−offthread = (−0.34, +0.28, +1.39) on 0–255, laplacian mean |L| offthread 15.76 vs media 16.38 (+3.9%), and media is further from the bicubic-scaled source in every frame (MAE 19.2 vs 17.6). The higher high-frequency energy cannot be attributed to better detail without a reference; it may equally be sharpening or noise. Decision: **keep `offthread` as the default for masters**. `media` stays an opt-in path with fallback disabled and has no measured quality advantage here.

## Audio Profiles (Wave 4D, `scripts/audio_profiles.py`)

| Key | Values | Default | Effect |
|---|---|---|---|
| `audio.loudness_profile` | `"broadcast"` \| `"streaming"` | `"broadcast"` | `broadcast` = -16.0 LUFS / -1.5 dBTP (unchanged pre-4D behaviour). `streaming` = -14.0 LUFS / -1.0 dBTP. Media QA checks integrated loudness within the profile target +/- 2.5 LU, and True Peak <= -0.2 dBTP. |
| `sfx.profile` | `"subtle"` \| `"standard"` \| `"punchy"` | `"standard"` | Gain on the **global** transition/pop SFX bus: `subtle` x0.6, `standard` x1.0, `punchy` x1.4. The result must stay within `[0, 0.5]`; a value above that is **refused**, not clamped. Per-slide `sfx[]` cues keep their own `volume`. |

Unknown profile names fail validation. Decks that do not set these keys render the same as before.

## Named SFX Library (`scripts/sfx_library.py`)

Procedural, project-generated effects with no third-party audio (so no licence to track). Fixed RNG seed: the same bytes on every machine. `public/sfx/library/manifest.json` records schema, sha256, duration and origin for each file. Covered by `tests/test_sfx_library.py` (11 offline tests) and `scripts/verify_stage5_sfx_split.ps1`.

## Storyboard Approval Gate (`scripts/storyboard_gate.py`, console)

Master MP4 is gated behind a human-approved storyboard. The chain is: draft render (`--draft`, records the deck sha256, the draft sha256 and the slide timings in `work/<slug>/storyboard/draft_meta.json`) → storyboard (one still per slide from the draft, `index.json`, with the visual licence and source from the visual plan) → approval (`approval.json` binds the deck sha256 and the draft sha256). A master render with `--require-storyboard` is refused unless that approval matches the current deck and the current draft. Any deck edit or new draft invalidates it. The console always passes `--require-storyboard` for master renders and uses drafts for generation, feedback and "save edits". Ungated paths: direct CLI calls without `--require-storyboard`, `mcp_server.py` renders and `--skip-tts` / `--only-slide` masters (refused when gated). Covered by `tests/test_storyboard_gate.py` (17 offline tests) and `scripts/verify_stage4_storyboard.ps1 -Live`.

### Build Quality & Draft Preview (`scripts/build_deck.py`)

- `--crf <14..32>`: H.264 CRF quality (default `16` for standard master renders; `26` for `--draft`).
- `--hq`: high-quality master (see **Render quality** below). Default is standard.
- `--draft`: Fast `0.5×` preview render to `out/<slug>_draft.mp4` + `out/<slug>_draft_qa.json` (`"draft": true`), without overwriting the master `out/<slug>.mp4` or generating a publish pack. Drafts are always standard quality.

### Render quality (`render`, optional)

Optional top-level field. Absent means `standard`. Unknown keys and unknown values are refused by validation.

```json
"render": { "quality": "high" }
```

| `render.quality` | Master chain (`scripts/render_quality.py`) |
|---|---|
| `"standard"` (default, unchanged) | Remotion PNG frames, CRF 16, x264 `slow`, 14M maxrate, one final CAS pass (`cas=0.35`). Weak sources are upscaled with Lanczos only. |
| `"high"` (1080p Sharp) | Remotion writes a **near-lossless** intermediate (`crf 1`, `yuv444p`, PNG frames; Remotion refuses `crf 0`). Then **one** final pass: Lanczos scale (only when `--scale > 1`) → `deband=1thr=0.02:range=16` → `cas=0.35`, libx264 `medium` `crf 15`, `maxrate 22M`, `bufsize 44M`, `yuv420p`, BT.709. Media QA uses a dynamic ceiling: 16 Mbps for `standard`, 24 Mbps for `high` (22M keeps a 2 Mbps margin). Standard keeps 14M. |

Precedence: `--hq` (CLI) forces `high`; otherwise the deck value; `--draft` always uses `standard` and reports it. `--hq` cannot be combined with `--no-sharpen` or `--legacy-reencode`.

Fail-closed rules for `high`:
- The near-lossless intermediate needs free space on the output volume: about 5 GiB + 3 GiB per minute (×`scale²` for `--scale`). Below that, the doctor and the build refuse to start.
- The encoder ffmpeg must provide the `cas` and `deband` filters (the Remotion-bundled ffmpeg does not); otherwise the build refuses.
- The intermediate `out/<slug>_hq_intermediate.mp4` is deleted only after the final MP4 is written. On failure it is kept for inspection.
- Chroma is kept at 4:4:4 in the intermediate. The only chroma subsampling (4:4:4 → 4:2:0) happens once, in the final encode.

### Slide media upscaling (`scripts/media_upscale.py`, `scripts/upscale_images.py`)

Before a master render, slide videos and images smaller than 1920×1080 are upscaled:
- Videos: Lanczos (`scale=…:flags=lanczos`). No pre-sharpening.
- Images: `realesrgan-ncnn-vulkan -s 2` when the binary is available (`DUP_REALESRGAN_BIN` or PATH; argument list, `shell=False`), then Lanczos to the target frame. Otherwise Lanczos, and the reason is logged (`[upscale:…]` lines show the method).
- Cache: `work/upscale_cache/`, keyed by the SHA-256 of the full source file, target size and method. The copy Remotion uses is published to `public/_upscaled/` (gitignored). Originals are never modified.

## Director Script → Deck (`scripts/director_script.py`)

Generates a deck from a topic with DeepSeek (env `DEEPSEEK_API_KEY` or `DUP_LLM_API_KEY`; https base only):

```powershell
python scripts/director_script.py --topic "..." --minutes 3 --lang ru --overwrite
python scripts/director_script.py --script-file work/director_scripts/<slug>.json --overwrite   # offline re-validation
```

- `--minutes` 1–10; ≤150 s per act, ≤4 acts. Timing must be within ±15 % of the request; speech ≤3.0 words/sec.
- Visual types for LLM output: `cinema_clip`, `broll_cinematic`, `stat_burst`, `kpi`. `quote` is refused for LLM output.
- Stock queries: 2–60 latin letters/spaces/hyphens (`stock_media.validate_query`).
- Outputs: `decks/<slug>.json` (validated with `validate_deck`) and `work/director_scripts/<slug>.json` (carries `fact_status: "unverified_llm_output"`; the facts and numbers are not verified).
- Exit codes: 0 success, 1 fail-closed generation/validation/IO error, 2 bad arguments.

## Cinema Oneshot (`scripts/cinema_oneshot.py`, product)

Continuous mini-blockbuster pipeline (not slide-cut stock):

```text
python scripts/cinema_oneshot.py --topic "mountain lake cabin meteor..." --slug my-oneshot --duration 20 --tier previs --budget 200
python scripts/cinema_oneshot.py --topic "..." --slug my-oneshot --tier hero --budget 500 --approve-all --render --hq
```

- Plans 2..4 beats (5/10 s), generates **start + end keyframes**, then I2V.
- **`--budget` is mandatory** (CLI / console / MCP). If the limit is below the estimated generation cost → fail-closed (no quiet start). Missing Runway/FLF keys also fail closed — **no synthetic fallback**.
- **FLF** (First-Last Frame) via `cinema_router` when `fal` / `kling` / `luma` / `veo` keys exist — recommended for destruction/continuity.
- **Runway-only** uses `continuity_mode=chain_first_frame` (gen4_turbo has no last frame). Report stamps this honestly; do not claim FLF.
- Writes `public/cinema/<slug>/oneshot_master.mp4`, one-slide `cinema_clip` deck (no badge, `burn_captions:false`), and `out/<slug>_oneshot_report.json`.
- Console: Cinema panel → **Собрать Oneshot** (`POST /api/cinema/oneshot` with `budget`). MCP tool: `cinema_oneshot` (requires `budget`).
- `--offline-only` refuses. Hero tier requires `--approve-all`.

## Smart Real-Media (`--real-media`, optional)

Optional fail-closed prep step before TTS/render. Orchestrator: `scripts/real_media_sourcing.py` (reuses `stock_media` + `archive_sources` + cinema probes; does **not** invent parallel download logic).

```powershell
python scripts/build_deck.py decks/<slug>.json --real-media --render
# or deck flag:
# "render": { "quality": "standard", "real_media": true }
```

- Eligible slides: `cinema_clip` / `broll_cinematic` with `background_query` (latin 2–60 chars).
- Search: Pexels/Pixabay (API keys) + Wikimedia/Openverse/NASA (keyless), default `--real-media-count` ≤ 24.
- Rank: DeepSeek/OpenAI JSON over **metadata** (not vision thumbs in v1). Missing key / bad JSON / empty results → error (no synthetic fallback).
- Apply: writes `cinema.src` / `broll.image` under `public/visual/<slug>/`, drops `background_query`, appends `credits_lines` + `out/<slug>_visual_credits.txt`.
- Refused under `--offline-only`. Requires interactive egress approvals for the hosts you hit (`api.pexels.com`, `api.deepseek.com`, archives as needed).
- Standard CLI without `--real-media` is unchanged.
- Optional consensus: `--consensus` or `--multi-agent` (with `--real-media`) uses `scripts/multi_agent.py` metadata voting (`render.real_media_consensus`: bool). Requires ≥2 live providers from `MULTI_AGENT_MODELS`; logs `out/<slug>_multi_agent.jsonl`. No vision/base64 in v1.

## Multi-Agent Consensus (optional)

Orchestrator: `scripts/multi_agent.py` (reuses `idea_engine.call_llm_json`; no parallel HTTP stack).

```powershell
python scripts/idea_engine.py --topic "..." --mode deepseek --multi-agent
python scripts/build_deck.py decks/<slug>.json --real-media --consensus
```

- **Idea Engine**: `--multi-agent` fan-out + judge JSON (`best_index`). Refused with `mode=template`.
- **Real-Media**: `--consensus` replaces single-LLM `select_top_indices` with multi-model metadata rank + script arbiter (intersection, else avg score).
- **build_deck**: `--multi-agent`/`--consensus` only with `--real-media`; does **not** call idea_engine.
- Env: `MULTI_AGENT_MODELS`, `MULTI_AGENT_JUDGE` (see `.env.example`). Missing keys → that provider excluded; &lt;2 survivors → fail-closed.
- Standard CLI without these flags is unchanged.

## Visual Sourcing (`scripts/visual_sourcing.py`)

Fills `cinema_clip` and `broll_cinematic` slides with media from free, keyless archives. No API keys are used.

```powershell
python scripts/visual_sourcing.py search --query "nebula" --kind any
python scripts/visual_sourcing.py plan   --script work/director_scripts/<slug>.json
python scripts/visual_sourcing.py fetch  --plan work/visual_sources/<slug>/plan.json
python scripts/visual_sourcing.py apply  --plan work/visual_sources/<slug>/plan.json --deck decks/<slug>.json --overwrite
```

- Sources: NASA Images, Wikimedia Commons, Internet Archive, Openverse (images only). Topics are not limited to space.
- Licences accepted: CC0, Public Domain Mark, CC BY, CC BY-SA, NASA media guidelines. NC, ND, unknown and missing licences are rejected.
- Formats: images `.jpg/.jpeg/.png/.webp` (1280 px or larger on the long side, at least 720 px on the short side, at most 8192 px); video `.mp4/.webm` (1280x720 or larger, 1 to 120 s).
- Asset files are checked by magic bytes and real decode/probe after download. A content-type of HTML or JSON is refused.
- `apply` sets `cinema.src` (and removes `background_query`, so no hidden stock dependency remains) for `cinema_clip`, and `broll.image` for `broll_cinematic`. `stat_burst` and `kpi` are graphic slides and are skipped.
- A `cinema_clip` without media fails closed, even with `--allow-missing`. `--allow-missing` only relaxes `broll_cinematic`.
- Attribution is written to `out/<slug>_visual_credits.txt` and automatically merged with CC BY / CC BY-SA music credits into `resolved.credits_lines`, rendered as a closing 4-second on-screen attribution overlay in `src/Composition.tsx`.
- Dependencies: Pillow (image probe) and ffprobe (video probe) are required. The project has no requirements file yet.

## Per-Slide Minimum Duration (`min_duration_sec`)

Optional, number in `1..120`. The slide keeps at least this many seconds even if its narration is shorter. Without it, the slide length follows the narration alone and the film can end up shorter than planned.

## Markdown Authoring (`scripts/md_deck.py`)

For quick decks without JSON, write Markdown with slide directives (`hero_3d`, `outro_3d`, `kpi`, `timeline`) and convert fail-closed:

```powershell
python scripts/md_deck.py examples/md-talk-demo.md --out decks/md-talk-demo.json
```

Unknown keys, malformed lines, or unsupported slide types abort with the exact line number and write no output file.



