# Changelog

All notable changes to **DUP Presenter** are documented in this file. Dates and versions match actual commits and verified runs on disk.

## [Unreleased]

- **Docs.** `README.md` and `README.ru.md` now name the existing host tools, `--draft` / `--concurrency auto` / `--offline-only` path, and that the portable `.exe` does not ship Chromium, Node.js, or Remotion. No new render flags.

## [0.1.70] - 2027-01-02

Target release: v0.1.70

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/53217496401
GHCR Docker publish run: https://github.com/Gruver87/dup-presenter/actions/runs/53217496417
CI verify (bump): https://github.com/Gruver87/dup-presenter/actions/runs/53216850640
CI verify (pre-bump): https://github.com/Gruver87/dup-presenter/actions/runs/53215640801

- **Simple Wizard.** The console opens on a three-step path: topic and director, storyboard review, then CPU draft → storyboard → master MP4. **Pro / Engineer** opens the full studio. The top bar keeps the local / free-internet / paid-after-price choice visible. `ready` stays false.
- **First-run preset.** `decks/ru-quickstart.json` is a short Russian deck with music off. The wizard button **Открыть готовый пример** loads it. The build step shows elapsed seconds from the job clock. Windows can start the studio with `START_STUDIO.bat`.
- **Russian word timings.** Offline Silero clips without Edge word boundaries use local faster-whisper `small`. If that model cannot load, captions stay on the labelled length estimate.
- **Picture gate.** Media QA refuses a master whose sampled interior frames are all one flat colour. Storyboard frames that are missing, tiny, or single-colour are refused before approval.
- **`deck_doctor` CLI.** `python scripts/deck_doctor.py decks/<slug>.json` prints the report and exits non-zero when the deck is not ready.
- **Local planner fallback.** If Ollama cannot answer, the wizard builds an offline template and keeps that reason on the storyboard step. Cloud planner keys stay split: DeepSeek uses `DUP_LLM_API_KEY`, OpenAI uses `OPENAI_API_KEY`.
- **Docs.** Beginner pages, `llms.txt`, the docs hub, and the GitHub profile note name the Simple Wizard, `ru-quickstart`, and the current package tag.
- **CI.** The env registry no longer names `LD_LIBRARY_PATH` unless a committed script reads it. Qwen egress tests sign approvals with a fixture HMAC key, so Linux CI does not need Windows Credential Manager.

## [0.1.69] - 2026-12-22

Target release: v0.1.69

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/51145170159
GHCR Docker publish run: https://github.com/Gruver87/dup-presenter/actions/runs/51145170067
CI verify (bump): https://github.com/Gruver87/dup-presenter/actions/runs/51143583477
CI verify (pre-bump): https://github.com/Gruver87/dup-presenter/actions/runs/51141019834

- **9:16 card clearance.** Showcase cards and slide chrome keep 400 px clear at the bottom so bold captions no longer cover the lower cards. Burned captions stay 220 px above the bottom and 148 px in from the right.
- **Square decks.** Aspect `1:1` renders 1080×1080 with the narrow column layout. Captions sit 72 px above the bottom.
- **Portrait worlds.** Vertical scenes for the weaker themes now include floor, architecture, and a second depth layer. They stay illustrations, not photographs.
- **Photo plates.** A local file in `public/visual/photos/` attaches only when that file exists and is labeled `photo`. A missing file does not invent a photograph. The gold Cycles still stays a path-traced plate.
- **Console inventory.** The new-video tab shows `/api/product/status`: formats, caption clearance, plate files, and which vendor packs are live. `ready` stays false.

## [0.1.68] - 2026-12-22

Target release: v0.1.68

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/51126081610
GHCR Docker publish run: https://github.com/Gruver87/dup-presenter/actions/runs/51126081647
CI verify (bump): https://github.com/Gruver87/dup-presenter/actions/runs/51123932337
CI verify (pre-bump): https://github.com/Gruver87/dup-presenter/actions/runs/51121840794

- **Theme worlds stay pinned.** Each of the 19 themes keeps one illustrated world on every slide. 9:16 draws a vertical scene for that world.
- **Style kits.** Brand kits `atelier-gold`, `signal-reel`, `porcelain-editorial`, `sage-studio`, `ember-editorial`, and `matcha-brief` ship with the new palettes. Caption styles `minimal` and `highlight` are valid on a brand kit.
- **Editorial type.** Themes `obsidian_gold`, `porcelain_ink`, `ember_ink`, `paper_warm`, and `sage_studio` set titles in bundled Literata. Other themes stay on Inter.
- **Cycles world plates.** `obsidian_gold` can use the local Blender still `public/visual/worlds/gold_hall_landscape.png` when that file exists. The still is path-traced, not a photograph. Other atelier Cycles stills stay off the slides until a still is accepted. A missing file keeps the illustrated world.
- **9:16 safe area.** Burned captions sit 220 px above the bottom edge and 148 px in from the right. Slide chrome keeps 300 px clear at the bottom.
- **Sage studio frame.** The sofa and table sit left of the hero cube column.
- **Model color.** Default `model_3d` slides keep the source material color. ACES tone mapping stays on cinema and premium looks only.

## [0.1.67] - 2026-12-22

Target release: v0.1.67

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/51061699887
GHCR Docker publish run: https://github.com/Gruver87/dup-presenter/actions/runs/51061699888
CI verify (bump): https://github.com/Gruver87/dup-presenter/actions/runs/51060667054
CI verify (pre-bump): https://github.com/Gruver87/dup-presenter/actions/runs/51058458822

- **Cinema preflight, fail-closed.** `scripts/cinema_preflight.py` refuses a cinema render when the
  output is below native 1920×1080, when LTX/SVD/Wan draft sizes are offered as cinema, when Wan 2.2
  A14B is not BF16 on ≥80 GB VRAM and RAM, or when the cost estimate exceeds the budget.
- **First-frame identity gate.** `scripts/clip_identity_gate.py` refuses a clip whose first frame
  does not match the source still (MAE and sharpness). A valid MP4 is not enough.
  A flat still is judged by MAE only: its Laplacian is ~0, so the sharpness ratio is not used.
- **Still size gate.** `scripts/still_brief_gate.py` refuses stills below 1920×1080.
  Bead and groove counts are not claimed.
- **GPU worker: `profile=cinema` refused.** `/task/gen-video` stays draft (LTX 768×512 / SVD 1024×576).
  Health reports `gen_video_cinema` as refused. Draft responses carry `X-Worker-Profile: draft`.
- **Studio gen-video uses the gates.** `fx_gpu` and `studio_graph.plan` refuse `profile=cinema`
  before any worker call. Draft clips are checked against the source still; a mismatched first
  frame is deleted and not registered.
- **Remotion Agent Skills installed on this checkout.** `.\node_modules\.bin\remotion.cmd skills add`
  wrote 14 skills under `.agents/skills/` and `skills-lock.json`. They do not replace
  `skills/dup-presenter/` or the Media QA gates. Skill pack version `4.0.551`; Remotion pin stays `4.0.550`.
- **GPU worker: TRELLIS attention env is normalized.** `_trellis_status()` rewrites
  `ATTN_BACKEND` / `SPARSE_ATTN_BACKEND` to `flash_attn` or `xformers` from what is actually
  installed. A pod preset such as `SPARSE_ATTN_BACKEND=spconv` no longer selects a missing backend.
- **Emblem council pack.** `docs/deliberation/emblem_council_2026-12-21_*` records the real
  DeepSeek / Qwen Max / Ollama runners and the eight selected emblems. Images and cinema video
  are not claimed.

## [0.1.66] - 2026-12-20


Target release: v0.1.66

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50612729971
GHCR Docker publish run: https://github.com/Gruver87/dup-presenter/actions/runs/50612730008
CI verify (bump): https://github.com/Gruver87/dup-presenter/actions/runs/50612094628
CI verify (pre-bump): https://github.com/Gruver87/dup-presenter/actions/runs/50611483559

- **GPU worker: TripoSR loads under transformers >= 5.** `gpu_worker_server._load_triposr()` falls back to a
  manual load with checkpoint keys remapped (`encoder.layer.*.attention.attention.*` →
  `layers.*.attention.*_proj`, `intermediate/output dense` → `mlp fc1/fc2`) when the standard load fails on
  `state_dict` keys; TripoSR's own pin is transformers 4.35, whose CLIP layout the checkpoint still uses.
  Verified live on a Secure RTX 4090 pod: strict load OK, image-to-3d produced a 1.9 MB GLB in 5.5 s.
- **Install recipes: torchmcubes needs `--no-build-isolation`.** Pod bootstrap (`_start_gpu_worker.ps1`,
  best-effort) and the Colab notebook now install `pybind11` + `scikit-build-core` and build torchmcubes
  with `--no-build-isolation`; pip's isolated build env has no torch, so metadata generation failed before.

## [0.1.65] - 2026-12-20

Target release: v0.1.65

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50608561169
GHCR Docker publish run: https://github.com/Gruver87/dup-presenter/actions/runs/50608561123
CI verify (bump): https://github.com/Gruver87/dup-presenter/actions/runs/50607954271
CI verify (pre-bump): https://github.com/Gruver87/dup-presenter/actions/runs/50597708616

- **Docker/GHCR: engine package missing from the image (regression since v0.1.60).** The `Dockerfile` copied
  only `scripts/` into the image, but the `scripts/` shims import `dup_presenter.engine.*` from the tree next
  to `scripts/` (`engine_bridge`), so the GHCR smoke test died with `ModuleNotFoundError: No module named
  'dup_presenter'` and no image was published for v0.1.60–v0.1.64. The image now also copies `dup_presenter/`
  to `/app/dup_presenter/`; `tests/test_docker_image_layout.py` guards the layout in unit CI.

## [0.1.64] - 2026-12-20

Target release: v0.1.64

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50596366007
CI verify (bump): https://github.com/Gruver87/dup-presenter/actions/runs/50595874679
CI verify (pre-bump): https://github.com/Gruver87/dup-presenter/actions/runs/50595230165

- **GPU worker `/health/ready` model diagnostics + 07 UI tooltip:** `GET /health/ready` now includes a `models`
  object (`gen_2d`, `flux_token_present`, `gen_video`, `image_to_3d`, and `trellis_reason` when TRELLIS is
  unavailable). `worker_mesh.probe_ready()` forwards it to the 07 Montage Studio GPU badge tooltip and worker
  status panel so active models (FLUX vs SDXL, TRELLIS vs TripoSR) are visible before running a task.
- **Security: Pillow pin 11.3.0 → 13.0.0** in `requirements.txt` / `requirements-dev.txt` (used by the
  `Dockerfile` / GHCR image and `first_run.ps1`); `pip-audit` reported 76 known vulnerabilities in 11.3.0 with the
  fix in 13.0.0. `pyproject.toml` floor raised to `pillow>=13.0.0`. Dev tooling pins bumped past advisories:
  `pytest` 9.0.2 → 9.2.0, `setuptools` 82.0.0 → 84.2.1.

## [0.1.63] - 2026-12-20

Target release: v0.1.63

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50590322237
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/50589933695
Tagged at `df6c0ef`, published to PyPI (`dup-presenter==0.1.63`) via OIDC Trusted Publishing.

- **Fix: GPU worker requests carry a `User-Agent`** (`worker_mesh`): the Runpod proxy (Cloudflare error 1010)
  answers HTTP 403 to urllib's default `Python-urllib` User-Agent, so `probe_ready` and every task via a
  `*.proxy.runpod.net` worker failed while direct clients worked — found and fixed during the v0.1.62 live run
  on a Runpod Secure RTX 4090 (SDXL-Turbo image, LTX-Video clip and local depth parallax all completed through
  the studio paths). The same header now goes to the Hugging Face Space requests.

## [0.1.62] - 2026-12-20

Target release: v0.1.62

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50586311877
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/50585811520
Tagged at `54ab369`, published to PyPI (`dup-presenter==0.1.62`) via OIDC Trusted Publishing.

- **GPU worker TRELLIS 3D + gated FLUX handling:** `POST /task/image-to-3d` now supports TRELLIS
  (`microsoft/TRELLIS-image-large`, MIT) via `?model=auto|trellis|triposr`. Auto picks TRELLIS only when it
  really imports (cached probe: `kaolin`, `open3d`/`libEGL`, and `flash_attn` or `xformers` for sparse attention),
  otherwise TripoSR, and `/health/ready` reports the import failure instead of a raw 500 on the first task.
  `POST /task/gen-2d` now defaults to `?model=auto`
  (`flux` when `HF_TOKEN`/`HUGGING_FACE_HUB_TOKEN` is set, otherwise `sdxl`), and explicit `?model=flux`
  without `HF_TOKEN` fails closed with HTTP 501 instead of a raw 500 `GatedRepoError` (live Runpod RTX 4090
  testing showed `black-forest-labs/FLUX.1-schnell` is gated on Hugging Face, while SDXL-Turbo and LTX-Video
  ran token-free). Rebuilt `scripts/colab_worker.ipynb`; mocked routing tests pass (`tests/test_gpu_worker_models.py`,
  4/4). Live GPU inference for TRELLIS was attempted on Runpod `runpod-torch-v280` (PyTorch 2.8.0 / CUDA 12.8)
  and stopped at `kaolin` (upstream `microsoft/TRELLIS` `setup.sh` ships wheels up to PyTorch 2.4.0 / `cu121`),
  so live TRELLIS inference requires a PyTorch 2.4 image and is not yet proven; token-authenticated FLUX also
  requires a Hugging Face token with gated-repo access enabled and license accepted.
- **Worker reports the real model; 07 labels it honestly:** every task response carries `X-Worker-Model`
  (`FLUX.1-schnell`, `SDXL-Turbo`, `LTX-Video`, `SVD-XT`, `TRELLIS-image-large`, `TripoSR`), and 07 «Картинка по
  тексту» / GPU effects show it in the media label instead of a hard-coded «SDXL-Turbo». Fixed: `worker_mesh.run_task`
  now normalises header case, because uvicorn sends lowercase `x-worker-seconds` and 07 never showed worker time.
  LTX-Video frame counts snap to 8n+1 (the VAE truncates other counts).
- **07 «Оживить фото» speaks LTX-Video:** sends frames 9–121 (default 49) at 24 fps plus an optional camera-motion
  prompt (new field in the UI) instead of the old SVD `motion` / 8–25 frames; result-cache key bumped to v2.
  UI titles, recipe/graph descriptions, MCP tool descriptions, translations and the Colab notebook intro now
  name the current models (Colab installs `sentencepiece`, `protobuf`, `imageio[ffmpeg]` that LTX/FLUX need).
- **07 «🌊 Параллакс по глубине» (offline):** new local effect for a picture — Depth Anything V2 depth map on the
  CPU, then the `nexus_depth_parallax` displace bake into a 16:9 clip (4/5/8 s) in the media bin, with the result
  cache. In «Локально» mode only an already cached model is used (no download). Tested with real ffmpeg and a
  stubbed depth estimator (`tests/test_depth_map.py`).
- **Safety:** `bake_shadow_ring_plates.py` and `city_box_video.py` no longer start work on `--help` or any
  argument (earlier `--help` re-baked and overwrote the untracked Shadow Ring plates); `city_box_video.py` fails
  with a clear message instead of `StopIteration` when `deck_resolved.json` belongs to another deck.

## [0.1.61] - 2026-12-20

Target release: v0.1.61

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50578587053
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/50578108335
Tagged at `3994de7`, published to PyPI (`dup-presenter==0.1.61`) via OIDC Trusted Publishing.

- **Local depth maps (Depth Anything V2, ONNX):** new `depth_map` engine module estimates an 8-bit grayscale
  depth PNG from any still on CPU via `onnxruntime` (`onnx-community/depth-anything-v2-small`, Apache-2.0,
  94.5 MB cached locally, no torch/CUDA). `nexus_depth_parallax --auto-depth` (or `--depth auto`) now builds
  the depth map itself before the displace pass; measured 0.78 s for 1280x720 on an Intel Core 5 220H.
  `tests/test_depth_map.py` (7 tests, no network or model download).
- **GPU worker model defaults:** `POST /task/gen-video` now defaults to LTX-Video (`Lightricks/LTX-Video`,
  Apache-2.0, prompt-driven camera motion, up to 121 frames at 24 fps; `?model=svd` keeps the gated SVD-XT
  fallback), and `POST /task/gen-2d` now defaults to FLUX.1-schnell (`black-forest-labs/FLUX.1-schnell`,
  Apache-2.0, 4 steps; `?model=sdxl` keeps SDXL-Turbo). The defaults need no `HF_TOKEN`; the rebuilt
  `colab_worker.ipynb` embeds the updated server. Live GPU inference with the new defaults is not yet run.

## [0.1.60] - 2026-12-20

Target release: v0.1.60

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50566651773
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/50566105518
Tagged at `988f537`, published to PyPI (`dup-presenter==0.1.60`) via OIDC Trusted Publishing.

- **Fix: refused uploads reset the connection on Windows.** Routes that answered 400/413 before reading the body
  closed the socket with unread bytes, so the client got a TCP reset instead of the answer. `do_POST` now drains the
  rest of the declared body (up to 8 MB, else closes the connection). `tests/test_console_upload_drain.py`: 20 errors
  without the fix, OK with it.
- **Fix: shaking Ken Burns zoom.** ffmpeg `zoompan` places its crop on whole pixels, so slow push-ins stepped by
  1 px (measured on tracked dots: 0.50 px RMS frame-to-frame jitter, 1.35 px max). `ken_burns.zoom_filter` drives
  `perspective` with cubic interpolation per frame instead: 0.026 px RMS, 0.09 px max, same sharpness. Used in tab 07
  clips, stop-motion slideshow zoom, city-box, depth parallax and the Shadow Ring plate bake (all 22 plates rebaked).
  Two more bugs went with it: the slideshow zoom stretched non-16:9 stills to 1280x720 (a 1:2 portrait came out
  16:9), and the depth-parallax `zoompan d=N` froze the displacement on its first frame (zero X parallax). The
  parallax now animates, so a 5 s render takes about 9 s instead of about 3 s. `tests/test_ken_burns.py` fails on
  the old filter for all three.
- **One LLM client (`llm_client`):** all nine cloud chat-completions callers (idea engine, plan_deck, director,
  research agent, real-media sourcing, archive and stock search translation, silicon art direction, skeleton cinema
  director) use one call: https only (http for loopback), typed `LLMError` (config/http/network/invalid_json/
  no_choices), key masked in network errors, egress-guard refusals pass through. Caller-facing error texts kept.
- **Console GET routes split** into `console_get_<group>.py` (system, deck, qa, media, art, timeline, files), an
  exact-path table plus ordered file-serving patterns, like the POST side. An 82-request snapshot of every GET route
  (status, content type, body fingerprint, incl. a 60 MB video and a Range 206) matched before and after, except
  live worker/job stats that also differ between two baseline runs.
- **Environment registry (`env_registry`):** the 79 variables shipped code reads, each with kind, purpose and
  whether a bad value is refused or silently ignored. Checks URLs, numbers, flags as each module really parses them
  (`WORKER_ALLOW_CPU=true` is reported as ignored), choices, paths, secret paste mistakes (quotes, whitespace,
  placeholders), cross-checks and unknown `DUP_*` names with typo hints. Reports names and states only, never
  values. Runs at console start (before `idea_engine` parses `DUP_IDEA_TIMEOUT_SEC` on import), at
  `GET /api/env/check` and as `python scripts/env_registry.py [--all] [--json]` (exit 1 on errors). A test scans
  shipped `.py`/`.mjs`, so a new unregistered variable fails CI.
- **`dup_presenter.engine` package, first batch:** `llm_client`, `cloud_llm`, `env_registry`, `hw_accel`,
  `credstore` moved; old names stay importable as the same module object via `scripts/engine_bridge.py`, which
  refuses a `dup_presenter` from another tree. The built wheel imports them from site-packages.
- **Packaging:** `scripts/_*` (audit runners, local verify scripts) and `scripts/experiments/` no longer ship in the
  wheel or sdist (built: 0 such files in either).
- **Per-slug resolved decks:** `src/generated/resolved/<slug>.json`; `/api/preview/resolved?slug=` and OTIO export
  read the deck they were asked for instead of the last build.
- **Dependencies:** all `@remotion/*` 4.0.550, `semver` override 7.8.6; `npm audit`: 0 vulnerabilities.
- **CI and tests:** ruff runs the pyproject rule set (F, E9, W6, B) instead of `--select F`; coverage measured with
  listed omissions (Blender-only and one-off scripts) and a 52% floor (local: 56.7%); unit tests also on Python 3.11
  and 3.13; headless browser smoke over all 8 console tabs in RU and EN; tests for the skeleton cinema director, the
  GET route table, the engine bridge and the wheel exclusions. Full local suite: 1549 tests OK, 11 skipped.
- **Dev tools:** `scripts/run_fast_tests.py` (121 tests, ~11 s) and `scripts/bench_build.py`. The bench now passes
  `--render` and rejects a Media QA report older than the run: without `--render` `build_deck.py` does not render,
  and earlier 1–2 s "builds" had read a stale report. A real benchmark render: 48.5 s, QA ok.

## [0.1.59] - 2026-12-20

Target release: v0.1.59

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50553806176
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/50553401782
Tagged at `53a4ea8`, published to PyPI (`dup-presenter==0.1.59`) via OIDC Trusted Publishing.

- **07 export «Master»:** two-pass EBU R128 loudnorm to −16 LUFS / −1.5 dBTP (video stream copied),
  then the Media QA gate with a hash-bound report `out/<stem>_qa.json`; silent timelines are refused.
  Measured on a local 07 project: −13.79 → −16.01 LUFS, QA 12 checks, 0 hard fails.
- **07 node graphs:** `workflows/*.studio.json` (schema `dup-presenter.studio-graph.v1`), Kahn topological
  order; cycles, dangling links, wrong input kinds and a missing GPU worker refuse before any work.
  Shipped graphs: `default-photo-to-3d`, `photo-widescreen`, `text-to-picture`. Listed next to recipes in 07.
- **MCP full profile 48 → 49:** `studio_run_graph`.
- **Text to picture (`gen-2d`):** SDXL-Turbo task on the GPU worker (`POST /task/gen-2d`), else the free
  official Hugging Face Space FLUX.1-schnell over the Gradio queue protocol through the egress guard
  (exact host only, managed by the «Интернет» toggle). Refuses in power mode «local». Not run on a real GPU;
  the anonymous live Space call returned the honest ZeroGPU-quota refusal.
  Opt-in `DUP_SPACE_USE_HF_TOKEN=1`: `HF_TOKEN` is bound in the egress guard to that one Space host and sent only
  on the queue calls (account quota instead of the anonymous one); off by default. Verified live with the opt-in:
  a 1024×576 picture in 8.8 s on project `cmp-test` (result cached, not committed). Still not run on a real GPU worker.
- **07 UI EN layer:** `scripts/console_static/timeline_i18n.js` translates tab 07 when the console language is EN.
- `tests/test_studio_pipeline.py`: cache keys, paid lock, `/health/ready`, `gen-2d` validation, Space protocol
  (fakes, no network), graphs, −16 LUFS master on a synthetic tone (skipped without ffmpeg).
- **Intel laptops (`scripts/hw_accel.py`):** `build_deck.py --hw-accel auto|qsv|cpu` (default `auto`, or
  `DUP_HW_ACCEL`). `auto` uses Intel Quick Sync (`h264_qsv`) for the ffmpeg broadcast pass (standard master
  post-pass and HQ/UHD final encode) only after `ffmpeg -encoders` lists it and a 1-frame QVBR test encode
  succeeds; otherwise libx264, and a failed QSV encode is retried once on libx264. `qsv` fails closed.
  QSV runs QVBR (`-global_quality` = CRF) under the same `-maxrate`/`-bufsize`, High@4.1/5.1, BT.709 VUI.
  Remotion's in-process encode (drafts, single-pass profile) stays libx264.
  Measured on Intel Graphics (no discrete GPU), 24 s `cinema-stage-mage` master: encode 6.1 s vs 13.8 s
  (libx264 slow), PSNR 49.5 vs 49.4 dB, Media QA PASS; whole build 122 s vs 128 s (Remotion frames dominate).
  HQ with QSV: 12.3 Mbps under the 24 Mbps ceiling, Media QA PASS.
- **Remotion `--concurrency auto`:** workers capped by free RAM (1.5 GB per 3D worker, 0.75 GB 2D, 2.5 GB
  reserve), half the logical CPUs and an iGPU ceiling (6 for 3D decks); a discrete GPU keeps Remotion's default
  unless RAM is short. Measured: 8 workers on the 3D deck used ~0.8 GB each; auto chose 6, build 106 s
  (same as 8), min free RAM 16.2 GB. Low-RAM behaviour (8 GB laptops) is computed, not measured.
- **Console:** «Кодировщик» select next to master quality; `/api/render` forwards `--hw-accel` (400 on unknown).
- `tests/test_hw_accel.py` (25), `tests/test_console_render_hw_accel.py` (2).
- **Fix: BT.709 now reaches the H.264 bitstream.** With a `-vf` chain ffmpeg did not pass `-color_primaries` /
  `-color_trc` to libx264: masters from the broadcast pass probed `primaries=unknown, transfer=unknown`.
  `broadcast_encode.bt709_vui_args()` writes the VUI (`-x264-params` / `h264_metadata` for QSV) and is used by the
  broadcast pass, the cinema grade (`dup-color-pipeline/2`, so old untagged cache entries are not reused) and the
  07 export. Live: `cinema-stage-mage` libx264 master now probes bt709/bt709/bt709/tv.
- **Fix: 07 export colour matrix.** RGBA clips were overlaid on a yuv420p base, so ffmpeg converted them with its
  default BT.601 matrix. The graph now composites in RGB and converts once with `out_color_matrix=bt709`;
  a new test decodes a saturated photo with BT.709 and gets the source colour back (±6), and fails on the old graph.
- **Fix: 07 QSV master had no bitrate ceiling** (ICQ only). It now runs QVBR under the same 20M maxrate as x264.
- **Media QA:** soft check `color_tags_bt709` (warns on untagged or non-BT.709 masters; not a hard gate).
- **Silent failures removed (product code outside Blender scripts / `experiments/`):**
  - Music credits: an unreadable `assets/music/catalog.json` was swallowed, so CC BY music could ship without
    attribution. Now the build refuses when the deck uses music; decks without music are not blocked.
  - Visual credits file write failure and the real-media licence-URL credits fallback (now `KeyError` only) are logged.
  - Console: «Интернет» grant sync before networked jobs logged its errors nowhere (3 routes); now logged to stderr.
    The egress guard still refuses hosts without a grant.
  - `fetch_music_track` reports `catalog_refreshed` / `catalog_error` instead of a silent stale catalog.
  - Optional imports (imageio-ffmpeg, psutil), `render_lock`, TikTok browser open, Colab `HF_TOKEN` read and a double
    `browser.close()` narrowed or made explicit. Blender scripts keep their version fallbacks (bpy enum differences).
  - `tests/test_silent_failures.py` (7).
- **Refactor (no behaviour change): `build_deck._validate_and_annotate` 1150 → 268 lines.** Each `if stype == ...`
  block became `_check_<type>_slide()` (27 functions) behind `_SLIDE_TYPE_CHECKS`; the three call sites keep their
  original order around the shared per-slide checks. Equivalence: every deck in `decks/` plus 2418 mutated decks,
  with and without asset checks (5056 outcomes: annotated deck hash or exact error text) — identical before/after.
- **Refactor (no behaviour change): `build_deck.main` 588 → 379 lines.** The render stage (draft / standard / HQ / UHD,
  post-process, Media QA, draft record) moved to `_render_stage()`. Equivalence on `cinema-stage-mage --offline-only`:
  draft decoded video/audio MD5 and normalised log identical old vs new; master audio and log identical, master video
  MD5 differs between any two runs of the same code (render is not bit-deterministic), so it is not a signal.
- **Refactor (no behaviour change): `build_deck._synthesize_deck_with` 488 → 146 lines.** Per-slide voicing moved to
  `_voice_slide()` (live recording / TTS cache hit / synthesis of cinema_stage, podcast or single slides) behind a
  frozen `_VoiceCtx`; scene floors, the resolved slide item and the work/ style + scene-cache artifacts are separate
  helpers. Equivalence: every deck in `decks/` (base, forced podcast, forced Edge fallback for cinema_stage), cold and
  warm TTS cache, with a deterministic fake synth — 457 outcomes (resolved JSON, deck_resolved.json, WAV hashes, log)
  identical; only `generated_utc` in `work/<slug>/resolved_deck.json` differs. Live `cinema-stage-mage` draft:
  identical `deck_resolved.json` and audio MD5. With fixed `--concurrency 4` the draft video MD5 matched the old code in
  2 of 3 new-code runs; the third differed on its own, so the draft render is not bit-deterministic either.
- **Refactor (no behaviour change): `build_deck.main` 378 → 6 lines** (`_build` 49). Each pipeline stage is its own
  function (CLI checks, deck load, real-media, storyboard gate, montage, shot triage, quality, doctor, claim audit,
  only-slide, TTS / skip-tts resolve, Remotion job runner, preview stills); a refusing stage prints the same
  `[ERROR]` line and raises `_BuildExit(code)`, which `main` returns. Equivalence: 902 CLI cases (21 decks covering
  every slide type + a missing deck × 43 flag sets) with synth/render/network stages replaced by recorders —
  exit code, stdout, stderr, stage calls, deck_resolved.json and new out/ files identical (free-RAM figure in the
  `[hw]` line normalised). Live `cinema-stage-mage` draft: Media QA PASS.
- **Refactor (no behaviour change): `console_post_routes.dispatch_post` 3346 → 32 lines.** Each route branch is now
  `_post_<route>()` (104 functions); the dispatcher matches the two non-JSON uploads, then `_RAW_POST_ROUTES` (raw
  bodies, before JSON is read), then `_JSON_POST_ROUTES` + the `/api/tl/` prefix, else 404. Same module, so test
  patches of `DECKS_DIR` / `OUT_DIR` / `_load_user_env_into_os` still apply. Equivalence: every handler body is
  AST-identical to its original branch (104/104), and 1776 probe requests (every route, unknown and prefix paths,
  4 Content-Types, with/without query, valid/invalid JSON) select the same branch in the old if-chain and the new
  dispatcher. Live console on :8790: 404 / invalid-JSON 400 / doctor / workspace / timeline-prefix / storyboard
  routes answered as before. File size is unchanged in substance (3829 lines incl. 104 headers); moving route
  groups to their own modules is a separate step.
- **Refactor (no behaviour change): `mcp_server.handle_tool_call` 490 → 5 lines.** Each tool branch is now
  `_tool_<name>(arguments)` (45 functions, 49 tools) behind `_TOOL_HANDLERS`; the five slide tools share
  `_tool_slide_ops(name, arguments)` via `functools.partial`. Unknown names still raise `ValueError("Unknown tool: …")`.
  Equivalence: every handler body AST-identical to its branch (45/45); table routes == branch conditions ==
  the 49-tool `TOOLS` catalog; 103 old-vs-new probes (every tool with exploding and empty arguments, five unknown
  names) with heavy helpers stubbed — same outcomes and same call sequences. Live stdio smoke: `initialize`,
  `tools/list` (core profile 18/49), `tools/call list_decks` (110 decks), unknown tool → `isError`.
- **Refactor (no behaviour change): console POST routes split out of `console_post_routes.py` (3829 → 76 lines).**
  The 103 moved handlers now live in `console_routes_{uploads,art,cinema,deck,studio3d,ops}.py` and receive the shared
  `ConsoleCtx` explicitly (`scripts/console_context.py`: root/scripts/decks/out/work paths + the user-env loader;
  `_paid_required` / `_sync_internet_logged` moved there too and are re-exported). `console_post_routes.py` only
  assembles `_RAW_POST_ROUTES` / `_JSON_POST_ROUTES` and dispatches; `_post_timeline` stays there. Tests now patch
  `CTX.decks_dir` / `CTX.out_dir` / `CTX.load_user_env_into_os` instead of module globals. Equivalence: every moved
  handler body AST-identical modulo `ROOT/DECKS_DIR/… → ctx.*` substitutions (103/103), route tables unchanged
  (9 raw + 94 JSON), and 1776 dispatch-selection probes (old vs new) agree on every request. Live console on :8790
  answered as before.
- **Refactor (no behaviour change): deck validation and constants split out of `build_deck.py` (3926 → 2343 lines).**
  `validate_deck` / `prepare_deck` / `_validate_and_annotate`, the 27 `_check_*_slide` functions and their media/
  cinema helpers now live in `scripts/deck_validation.py` (1612 lines) behind an explicit `ValidationCtx`
  (`public_dir`, `music_dir`, `media_duration_sec`, `media_has_audio`; `ctx=None` falls back to that module's
  defaults). The 28 module constants (`ALLOWED_TYPES`, `ASPECT_DIMS`, …) moved verbatim to
  `scripts/deck_constants.py` (161 lines); external imports now come from there, and the regex source parsers
  (`capability_registry.py`, `deck_migrate.py`) read `deck_constants.py` for `ALLOWED_TYPES`. `build_deck` keeps
  thin `validate_deck` / `prepare_deck` wrappers that build the ctx from the module's current globals at call time,
  so tests patching `build_deck.PUBLIC_DIR` / `_media_duration_sec` keep working unchanged. Equivalence: all 40
  moved functions AST-identical modulo `ctx.*` substitutions, 28/28 constants identical, `_SLIDE_TYPE_CHECKS`
  identical; a snapshot of `_validate_and_annotate` outcomes over every deck in `decks/` plus 2418 mutants ×
  `check_assets` True/False (5056 outcomes) is byte-identical before/after. Full suite: 1493 tests, only the known
  sandbox flakes (`test_record_ui` needs Playwright's ffmpeg, absent here; `test_art_studio` is order-dependent and
  passes standalone). Live `cinema-stage-mage --offline-only --draft` build: Media QA PASS; console smoke on :8790
  unchanged (404/400/404/200/404/400 as before).

## [0.1.58] - 2026-12-19

Target release: v0.1.58

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50393821186
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/50392915729
Tagged at `4da2b41`, published to PyPI (`dup-presenter==0.1.58`) via OIDC Trusted Publishing.
Release: https://github.com/Gruver87/dup-presenter/releases/tag/v0.1.58

- **Console tab 07 — montage studio:** timeline editor with task queue, takes/tags,
  LUT/mixer/ducking, 3D viewport + model catalog, retouch (remove object, outpaint,
  upscale, smooth motion), storyboard; export with optional Intel QuickSync
  (automatic x264 fallback, measured not faster on a short 720p clip).
- **Result cache:** content-addressed SHA-256 cache for fx / TTS / 3D turntables
  under `work/result_cache/` (tampered entry = miss; LRU prune above 5 GB).
- **Optional GPU worker:** `scripts/gpu_worker_server.py` + `scripts/colab_worker.ipynb`
  + `worker_mesh.py` — Bearer token bound to the worker host in the egress guard,
  `/health/ready`, soft-refuse to local; never probed in power mode «local».
  Not run on Colab from CI or this release process.
- **Background removal** via local rembg; **recipes** `photo_3d_orbit`,
  `cutout_over_bg`, `vertical_short` (refuse before work when a step cannot run).
- **MCP full profile 45 → 48:** `studio_health`, `studio_image_to_3d`, `studio_run_recipe`.
- **07 export ProofPack seal:** one pack per content hash with `--prev` lineage;
  verify = byte match only (not authenticity, not QA, not PASS).
- `requirements-dev.txt` adds `fastapi` / `uvicorn` for the worker contract tests.

## [0.1.57] - 2026-12-17

Target release: v0.1.57

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50138015302
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/50136539121
Tagged at `eaeaa68`, published to PyPI (`dup-presenter==0.1.57`) via OIDC Trusted Publishing.
Release: https://github.com/Gruver87/dup-presenter/releases/tag/v0.1.57

- **Windows portable:** `scripts/portable_launcher.py` + `scripts/build_exe.ps1` /
  `build_zip.ps1` — one-click EXE/ZIP without shipping Chromium/Node in the
  bundle; isolated PyInstaller venv; ASCII-safe `--help`.
- Quick start / ONE_CLICK docs for portable install path.

## [0.1.56] - 2026-12-17

Target release: v0.1.56

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50128943924
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/50127629095
Tagged at `31aad50`, published to PyPI (`dup-presenter==0.1.56`) via OIDC Trusted Publishing.
Release: https://github.com/Gruver87/dup-presenter/releases/tag/v0.1.56

- **Image Studio edit stack:** free-first instruction edit (`/api/art/edit`) via
  pollinations → HF → OpenAI → Fal Kontext; explicit provider picker; **платный
  fallback** checkbox (`allow_paid`) + `is_paid` in response (no silent surprise).
- **Multi-ref compose:** `/api/art/compose` → Fal `flux-pro/kontext/multi`
  (character + sword/hat/ring → one coherent still). Gallery **+ в сборку**
  (touch-friendly) + Shift+click.
- **Save / Delete:** `/api/art/save` (`art_saved_*`), `/api/art/delete`
  (art_/comfy_/brand_ only).
- **Import URL** UI wired; `/api/art/status` key flags for Fal/OpenAI/Poly/HF +
  `features.compose_multi`.
- Secret-guard: shared OPENAI/DASHSCOPE value alias-aware; HF/Pollinations hosts.
- Deliberation: `docs/deliberation/image-edit-free-*`,
  `image-studio-workability-*` (DeepSeek + Ollama Qwen). Not PASS / soak.

## [0.1.55] - 2026-12-17

Target release: v0.1.55

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/50117948670
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/50116758699
Tagged at `32520c0`, published to PyPI (`dup-presenter==0.1.55`) via OIDC Trusted Publishing.
Release: https://github.com/Gruver87/dup-presenter/releases/tag/v0.1.55

- **Image Studio (console tab 06):** drag-drop upload (`/api/art/upload`), gallery,
  before/after, stock search Pixabay/Pexels when Internet ON (RU→EN), allowlisted
  HTTPS import, Real-ESRGAN/Lanczos **Сделать чётче** (`/api/art/upscale`), restyle
  via pollinations/comfyui/hf_space with clearer UX, extra style presets
  (`dashboard_neon`, `ui_glass`, …). Verify: `scripts/verify_image_studio.ps1`.
- **Help (tab 07):** full operator guide for tabs 01–06 + sidebar Privacy Lock.
- **Folder pick:** in-dashboard browse modal (WinForms focus-steal avoided).
- Deliberation audits (DeepSeek / Qwen) under `docs/deliberation/image-studio-*`
  and `console-dashboard-*`. Not PASS / soak.

## [0.1.54] - 2026-12-16

Target release: v0.1.54

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/49877569071
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/49876625818
Tagged at `3665776`, published to PyPI (`dup-presenter==0.1.54`) via OIDC Trusted Publishing.
Release: https://github.com/Gruver87/dup-presenter/releases/tag/v0.1.54

- **Console UI:** Competitive APIs → VO trim (plan) fills edited transcript;
  Visual QA lightbox → contact-sheet pin note + pins list under frames.

## [0.1.53] - 2026-12-16

Target release: v0.1.53

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/49873362934
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/49872346766
Tagged at `e72f32d`, published to PyPI (`dup-presenter==0.1.53`) via OIDC Trusted Publishing.
Release: https://github.com/Gruver87/dup-presenter/releases/tag/v0.1.53

- **Peer-steal P0/P1 (shotcraft / talkcraft / remotion-SOP):**
  `config/shot_recipes/` — 5 markdown cards (`stat_burst`, `before_after`,
  `device_showcase`, `versus_split`, `quote`) mapped to existing slide types;
  Help Gallery + MCP resource `dup://catalog/shot-recipes` (tools stay 18/45).
  `layout_qa` pre-layout gates: `LQ_HOLD_SHORT`, `LQ_SPARSE_HOLD`, `LQ_TITLE_MIN`,
  `LQ_POINT_DENSITY` + reason_codes.explain. `scripts/voice_trim.py` — filler/stutter
  vs script, never cuts fuzzy ASR mistranscribes; console `POST /api/voice/trim`.
  Contact-sheet review: `schemas/contact_sheet_review.v1.schema.json`,
  `scripts/contact_sheet_review.py`, console GET/POST `/api/qa/contact-sheet*`,
  MCP schema resource. Tests: `tests/test_peer_steal_p0_p1.py`.
- **Peer-steal P2:** `config/sfx_library.lock.json` + `sfx_library.py lock|verify`
  (whitelist + sha256); resolve refuses tampered named SFX. Music catalog
  `verify_catalog_sha256`. Claim audit `--derive` requires `analyze_project`
  facts schema `dup-presenter.facts.v1`; evidence may cite `D*`/`C*`/`I*` ids.

## [0.1.52] - 2026-12-16

Target release: v0.1.52

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/49854807517
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/49853804246
Tagged at `058a817`, published to PyPI (`dup-presenter==0.1.52`) via OIDC Trusted Publishing.
Release: https://github.com/Gruver87/dup-presenter/releases/tag/v0.1.52

- **Product tone:** drop ritual PASS/soak disclaimers from docs, console, honesty
  strings, and agent rules. Media QA and CI gates unchanged. Studio claims stay
  tied to CI + artifacts on disk.

## [0.1.51] - 2026-12-16

Target release: v0.1.51

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/49848786131
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/49847773830
Tagged at `25e4571`, published to PyPI (`dup-presenter==0.1.51`) via OIDC Trusted Publishing.
Release: https://github.com/Gruver87/dup-presenter/releases/tag/v0.1.51

- **Studio DX round-3 (Qwen Max + DeepSeek, competitive max, shippable):**
  real runners → `docs/deliberation/*_round3.md`. Corpus: `lang` on 3 legacy
  decks; 5 theme showcase decks → 13/13 coverage; `corpus_lint --strict`.
  `explain.py` + `config/reason_codes.explain.json`; `present_pack --pdf`
  (stdlib PDF, no reportlab); `publish_youtube.py`; `mcp_score.py`; `skill_export.py`;
  `vendor_pack_verify.py` (offline evidence); `clip_cache_reuse.py` (plan only,
  fail-closed unsafe transitions — not Remotion skip). MCP resources
  `dup://catalog/mcp-score`, `dup://catalog/reason-codes-explain` (tools stay
  18/45). Tests: `tests/test_round3_upgrade.py`. 
- **Studio DX wiring wave (free/CPU):** `layout_qa` hard CPS/aspect into
  `deck_doctor`; `pronunciation_lexicon_ru.json` merged in `ru_speech`
  (built-in < lexicon < overrides); `build_deck` passes `style_fp` into
  render_lock; MCP `render_deck` / `write_provenance_sidecar` `dry_run`;
  `skeleton_cinema_direct` gains `budget` + `estimate_only`; mcp_contract
  treats `estimate_only` as dry-run gate. 
- **Studio DX round-2 (free/CPU, post Qwen/DeepSeek audit):** unified
  `config/capability_registry.json` + `--check` drift vs schema/gallery;
  `style_resolve.py` → `work/<slug>/resolved_deck.json` + `style_fp` in
  `render_lock`; `scene_cache.py` fingerprint plan (not Remotion skip);
  `gallery_thumbs.py` → `HELP_GALLERY_THUMBS.md`; `layout_qa` / `audio_qa_v2`;
  MCP `apply_brand_kit` gains `dry_run`; `deck_diff` / `deck_migrate`;
  `mood_lint` + `config/pronunciation_lexicon_ru.json`; `present_pack`;
  `deck_stats` + generated `docs/COOKBOOK.md`. Tests:
  `tests/test_round2_dx.py`. Scene cache is a fingerprint plan,
  not incremental Remotion skip.
- **Studio DX wave 3 (free/CPU):** MCP contract hardening
  (`mcp_contract.py` audit + idempotency store + paid preflight;
  `cinema_oneshot` gains `estimate_only` + `idempotency_key`); readability QA
  (`readability_qa.py`, wired into `deck_doctor` errors/warnings); bounded NLE
  preview (`nle_preview.py`, `docs/NLE_PREVIEW.md`, console
  `/api/nle/preview` + `/api/nle/op` — CapCut non-goal). MCP resources
  `dup://catalog/mcp-contract`, `dup://docs/nle-boundary`. Tools still 18/45.
  Tests: `tests/test_wave3_mcp_readability_nle.py`. 
- **Studio DX wave 2 (free/CPU):** `render_lock.py` → `out/<slug>.render_lock.json`
  after master (draft uses `.draft.render_lock.json`); verify = byte replay.
  `provenance_ledger.py` aggregates `assets_meta` + commercial refuse +
  credits markdown. Showcase decks `showcase-animated-chart` /
  `showcase-before-after` close corpus coverage gaps. Golden structural set
  `config/golden_corpus.json`. Tests: `tests/test_render_lock_and_ledger.py`.
- **Studio DX (free/CPU, general audit):** machine `schemas/deck.v1.schema.json`
  (`export_deck_schema.py`); `corpus_lint.py`; Help Gallery
  (`docs/HELP_GALLERY.md` + index); Media QA `dup-presenter.qa.v1` with
  `reason_codes` / `waiver_policy` / `ready=false`; `asset_catalog.py`
  reuse-first index; ASR realign CLI on `transcript_cut.py`; MCP resources
  `dup://docs/help-gallery`, `dup://catalog/mcp-profiles`,
  `dup://schemas/deck.v1`. Binary C2PA remains refuse-only. Tests:
  `tests/test_studio_dx_p0.py`. 

## [0.1.50] - 2026-12-15

Target release: v0.1.50

PyPI OIDC run: https://github.com/Gruver87/dup-presenter/actions/runs/49563713459
CI verify: https://github.com/Gruver87/dup-presenter/actions/runs/49563704134

- **Product README refactor:** clear product language (JSON → TTS → Remotion → −16 LUFS);
  templates/themes → `docs/TEMPLATES.md`; Idea Engine / Thumbnail / Video Pack →
  `docs/EXTRAS.md`; primary MCP render/QA path (10 tools) documented; Remotion license
  called out. Removed `docs/deliberation/` (backup `%USERPROFILE%\presenter-deliberation`).
  Core MCP still 18 / full 45 (tests unchanged).

## [0.1.49] - 2026-12-14

Target release: v0.1.49

- **Nexus free plates + art restyle:** Cycles beauty / CN pilots / KB+parallax
  pipeline docs; free-ceiling deliberation (no more free CN/Pollinations loop).
  `scripts/art_restyler.py` + console `POST /api/art/restyle` fail-closed:
  path allowlist, `offline_only` default true, provider default `comfyui`,
  Origin/Host guard. Premium `material_preset` + cyber_crystal tuning;
  Blender Cycles/OIDN + Comfy loopback bridges. Decks: constellation reveal,
  cyber-mage (JSON only; media gitignored). Tests: art restyle, console
  restyle, comfy/blender/parallax/nexus pilots. Trailer 

Tagged at `939ba91`, published to PyPI (`dup-presenter==0.1.49`) via OIDC Trusted
Publishing (run `49279180981`). CI verify `49278515180` green. 

## [0.1.48] - 2026-12-14

Target release: v0.1.48

- **Honesty Console kit (shell):** RU/EN/ES/PT/DE chrome, dark/light/system theme,
  regular/compact density, world clocks, Scratch map (`decks/`/`out/`/`work/`),
  `/api/health` + payloads keep `ready=false`, `X-Frame-Options: DENY`,
  `docs/CONSOLE.md`, screenshots `docs/console/console-{ru,en}.png`.
  Deliberation: real DeepSeek + Ollama Qwen → `docs/deliberation/*0.1.48*`.
  Host/Origin CSRF guard unchanged. Open folder already wired.
  Tests: `tests/test_console_pulpit.py`. 

Tagged at `302475a`, published to PyPI (`dup-presenter==0.1.48`) via OIDC Trusted
Publishing (run `49171088003`). CI verify `49170575299` green. 

- **ProofPack IMAX decks + EN media tag:** `decks/dup-proofpack-imax-{en,ru}.json`,
  factory brief + storyboard example; release `media-dup-proofpack-imax` (EN only;
  Media QA `hard_fails=0`).  RU MP4 not in this tag.
- **Dashboard UX P0 (Qwen review):** MCP `--profile core|full` (CLI default core = 18,
  full = 45; module import stays full for unit tests); full-only `tools/call` →
  explicit `isError`. Console: `.pill.checked` for Media QA / capability (never green
  PASS theatre on `hard_fails=0`); First-10-min panel = Open demo / Deck Doctor /
  Build MP4 + Docker one-liner. Tests: `tests/test_mcp_profile.py`. Docs:
  `MCP_TOOL_MAP.md`, README.
- **Media QA honesty gates (code-reviewed):** speech-band dead-air (music must not
  mask missing narration); freeze → hard when motion slide types are present;
  final LUFS tolerance +/-1.0 LU (draft stays +/-2.5); True Peak ≤ −1.0 dBTP on
  finals; `_qa.json` records `source_deck_sha256` / slug / `lufs_tolerance`.
  Path resolve under `public/`; Silero download refused under `--offline-only`.
  README/ARCHITECTURE wording: `hard_fails=0`, tool/template counts aligned.
  Tests: `tests/test_media_qa_honesty_gates.py`. Still 
- **ProofPack + Agent Roomba cinema:** flagship decks
  `dup-proofpack-cinema-{en,ru}`, `dup-agent-roomba-cinema-{en,ru}` with living
  HD emblem plates (`cinema/dup_09_*`, `cinema/dup_10_*`, Grok Imagine — gitignored).
  Emblem crops under `product_emblems/emblem_crops/`; registered in
  `hero_capture_catalog.py`. Tripo GLBs baked (`dup-proofpack.glb`, `dup-agent-roomba.glb`).
  Media releases: `media-dup-proofpack-cinema`, `media-dup-agent-roomba-cinema`
  (EN+RU, Media QA `hard_fails=0`). Thumbs in `docs/media/`. Factory brief:
  `docs/guides/factory_briefs/agent-roomba.md`.
- **Optional ProofPack sibling bridge:** [`docs/PROOFPACK_BRIDGE.md`](docs/PROOFPACK_BRIDGE.md) +
  `scripts/seal_render_with_proofpack.py` (soft dep on `proofpack` CLI). Seals `out/`
  artifacts after Media QA — residuals expected; never merges MCP servers; seal ≠
  Media QA PASS. Tests: `tests/test_seal_render_with_proofpack.py`.

## [0.1.47] - 2026-12-13

Target release: v0.1.47

- **Faultline product card + Tripo GLB:** Grok card/emblem under
  `product_emblems/` (gitignored cinema binaries); bake id `dup-faultline` in
  `OUTER_IDS`; capture GLB `tripo_card_emblem_v1` (sha `9e6bf5e07773…`, ~8.0 MB).
  Factory brief: `docs/guides/factory_briefs/faultline.md`. HeyGen skipped
  (face-only). Card+Tripo 
  Tests: `tests/test_hero_capture_paid.py` (`dup-faultline` in OUTER_IDS).

Tagged at `6acd244`, published to PyPI (`dup-presenter==0.1.47`) via OIDC Trusted
Publishing (run `49072535783`). CI verify `49072270780` green. 

## [0.1.46] - 2026-12-13

Target release: v0.1.46

- **P0 honesty (Qwen audit + principal verify — ):**
  - Media QA **H01:** speech-band silence never paints `0.0` on detector fail;
    primary band-pass → fullband fallback; both fail → `null` + hard check when
    voice present (CI-safe vs aborting entire QA on ffmpeg exit 8).
  - Media QA **H02:** whole-file / near-full-track silence kept (head/tail fade
    filter no longer drops muted tracks).
  - ProofPack bridge **H03:** `--also-qa` requires `ok=true`, `hard_fails=0`, MP4
    sha bind; dry-run prints `would seal`; scorecard refuse → exit 2; forbidden
    vocab scans real inputs; non-JSON seal stdout refused.
  - **H13:** `CITATION.cff` Media QA wording → `hard_fails=0` 
  - Tests: `test_media_qa_honesty_gates.py`, `test_seal_render_with_proofpack.py`.

Tagged at `02fc6a7`, published to PyPI (`dup-presenter==0.1.46`) via OIDC Trusted
Publishing (run `49029464752`). CI verify `49029116773` green. 

## [0.1.45] - 2026-12-12

Target release: v0.1.45

- **CI:** BlackBox cinema deck tests validate schema + own-plate paths without
  requiring gitignored `public/cinema/dup_11_*` binaries on CI runners.
- **Media:** EN trailer release `media-dup-blackbox-cinema` (Media QA
  `hard_fails=0`, `95.3 s`, `−16.06 LUFS`). RU MP4 not in this tag. 

## [0.1.44] - 2026-12-12

Target release: v0.1.44

- **BlackBox cinema decks + Grok emblem pack + Tripo GLB:** decks
  `dup-blackbox-cinema-{en,ru}` wired to own `cinema/dup_11_blackbox_*_hd.mp4`;
  product card/emblem under `product_emblems/`; catalog id `dup-blackbox`;
  capture GLB baked (`tripo_card_emblem_v1`).
- **Tripo CDN download hardening:** rewrite dead `cdn.tripo3d.ai` →
  `openapi-dl.data.tripo3d.com` + DoH IPv4 pin when system DNS fails; allow-list
  `cdn.tripo3d.com` / `openapi-dl.data.tripo3d.com`. 
  Tests: `tests/test_blackbox_cinema_decks.py`.

## [0.1.43] - 2026-12-11

Target release: v0.1.43

### Phase 3 — Avatar DX + Stage look + VRM path

- HeyGen lab: `GET /v3/avatars` auto-pick → `work/avatar_lab/chosen_avatar.json`; duration clamp vs cinema daily cap; budget honesty in docs + `CinemaApiError`.
- `avatar_lab_status` MCP tool (**45**) + console `/api/avatar/lab` include last redacted receipt (never API key).
- Cinema Stage look: softer starter PBR, tighter framing/lighting; remaster `cinema-stage-demo` (new Release tag — do not rewrite Phase 1 tag).
- `@pixiv/three-vrm` + [`AVATAR_VRM_IMPORT.md`](docs/AVATAR_VRM_IMPORT.md) + `scripts/import_rpm_actor.py` (RPM/Avaturn one-liner).

### P0 evidence — Fal FLF live pack

- `scripts/vendor_schema_lab_fal_tail.py --live`: fixtures ≥256² (Fal min 240); pack `fal_previs_tail_frame.json` → `verified_live=true` (single call evidence).

### Niche honesty — Kling mid

- Kling `supports_mid_keyframes=false` until image2video actually sends mids (was advertised while payload only had `image`/`image_tail`). Lab scaffold `vendor_schema_lab_kling_mid.py` refuses `--live` without wiring + key. Skill niche lock: Stage default / evidence-gated cinema / no CapCut clone.

### Phase 2 — HeyGen BYO + flagship

- `avatar_adapter`: HeyGen **API v3** (`POST /v3/videos` + poll); refuse without egress grant; v2 generate retired.
- `scripts/heygen_phase2_lab.py` + evidence pack `heygen_status_endpoint.json` (`verified_live=true`, 2026-12-10).
- Docs: [`AVATAR_HEYGEN.md`](docs/AVATAR_HEYGEN.md); `avatar_lab` reads on-disk pack.
- Flagship deck `decks/dup-presenter-flagship-phase2.json` (Stage default vs HeyGen BYO cinema_clip); master via Release.

### Docs / Cinema Stage hosts (Phase 1 recognition)

- `decks/cinema-stage-demo.json`: awareness timeline + honest “stylized hosts ≠ HeyGen” dialogue; outro counts **30 / 45**; `music.enabled=false`.
- New [`docs/CINEMA_STAGE_HOSTS.md`](docs/CINEMA_STAGE_HOSTS.md); wired from README EN/RU, GETTING_STARTED(+RU), ONE_CLICK, docs hub; `first_run` tip for Stage path.
- `PLATFORM_GAP_AUDIT` snapshot refreshed to tip **0.1.43** / 30 types / 45 tools (soak still not claimed).
- **Fix:** `tts_cache.build_cache_key` now hashes `cinema_stage` dialogue turns (was ignoring turn text → stale WAV after script edits).

### Docs / Windows first MP4

### Docs / Windows first MP4

- README EN/RU: Serverdex listing badge (free claim verification link).
- `windows-quickstart` outro cube: `MUSIC` → `DEMO` so the frame matches `no stock track` (quickstart has no soundtrack; cinema demo is the next step).
- `first_run.ps1 -OfflineDemo`: `deck_doctor` + `build_deck` use overwrite so re-runs replace `out/windows-quickstart.mp4`.
- `ONE_CLICK` + `GETTING_STARTED` (+RU): OfflineDemo documents `windows-quickstart` (not cinema); new **Cinema second step** for `assets/music` + `studio-universal-demo-v2`.
- Add `decks/dup-presenter-platform-engine.json` + factory brief (unusual-montage showreel source; master MP4 published via GitHub Release, not git).
- `GETTING_STARTED` (EN/RU): explicit **runtime vs `deck_doctor` vs Media QA** table; missing soundtrack called out as deck-asset fail-closed (not host install failure) — beta feedback from Mark Bushe.
- New clean-clone deck `decks/windows-quickstart.json` (`music.enabled=false`); `first_run.ps1` smoke + `-OfflineDemo` use it instead of cinema demo that needs gitignored `assets/music/*`.
- `deck_doctor` music-missing errors now point at deck-asset vs runtime and `windows-quickstart`.

## [0.1.42] - 2026-12-07

Target release: v0.1.42

### Agent Video Factory (overlay)

- Planner CLI `scripts/agent_video_factory.py` — brief → `draft_from_prompt` + ordered MCP steps (dry-run default; no Media QA PASS claims).
- Skill rule `skills/dup-presenter/rules/agent-video-factory.md`; SKILL.md default path for “make a video from a brief”.
- Guide `docs/guides/AGENT_VIDEO_FACTORY.md`; MCP prompt `create-product-video` steers the same order.
- Sample briefs under `docs/guides/factory_briefs/`; `--use-sample-brief` / `--list-briefs`; plan includes `apply_brand_kit` (profile default kits).
- Idea Engine template titles use a short `_display_topic` (first heading / line) so long markdown briefs stay inside quote/layout limits.
- Factory `--write` applies the profile Brand Kit and re-runs `deck_doctor` (`--skip-brand-kit` to opt out).
- Factory `--write` also emits `out/factory/<slug>/plan.json` (planner artifact; explicitly not Media QA PASS).
- Honesty split: `factory_ran` (draft/brand/doctor[/pptx]) vs `agent_next` (preview → render → Media QA); optional `--pptx` on write.
- Optional `--preview-stills` (s1 + `--skip-tts`); plan JSON includes `agent_cli` recipes for render/QA.
- Optional `--render-draft` (background `--draft --skip-tts`) + `--render-status <slug>` poll; `started≠PASS`.
- `--media-qa <slug>` runs real Media QA on draft MP4 after finished render; exit 0 only on `ok` + `hard_fails=0`.
- Does **not** change Cred Manager, Remotion core, or MCP tool count (still **44**).

## [0.1.41] - 2026-12-07

Target release: v0.1.41 (tag on disk; PyPI upload was blocked by upstream outage on 2026-12-07 — superseded by 0.1.42 for Factory ship)

### World parity + CI green

- PPTX twin export (`export_pptx`), `draft_from_prompt`, `course_pack`; MCP **44** tools (merged via PR #8).
- ESLint CI fix: unused `dur` in `BrainGraph3D.tsx`; Remotion-deterministic `random()` dust in `SiliconInside3D.tsx` (was red on main).
- Drift sync: `SERVER_INFO` / docs / tests → **44** tools and **30** `ALLOWED_TYPES`; `big-bang-cinema-real` still chapter uses explicit `allow_still_hero`; fal previs test tracks Wan 2.7 (retired `wan-i2v`); ruff F401/F841 on silicon bake helpers.
- Fail-closed: `studio_3d.generate_glb` maps egress/network exceptions to `Studio3DError` (no console thread crash); schema-only `deck_doctor` treats HQ disk budget as warning.
- GHCR smoke: assert MCP tool count **44** (was stale 41; blocked `lite`/`full` image publish).
- Agent rule: `.cursor/rules/green-ci-before-push.mdc` — no push/tag/PyPI until CI green.

### Plate contract + Comfy VACE honesty (2026-12-04)

- Fail-closed: under `director_preset: cinema_cosmos`, `cinema_clip` must include ≥1 living video plate; still-only / Ken Burns-only heroes refuse unless `cinema.allow_still_hero=true` ([`docs/PLATE_CONTRACT.md`](docs/PLATE_CONTRACT.md)).
- `scripts/comfy_vace_probe.py` writes `work/comfy_vace_status.json` with `verified_live=false` until a real CUDA Wan queue produces MP4 (Intel/stub ≠ SLA).
- Tests: `tests/test_cinema_clip.py` — cosmos still-only refuse / escape / mixed OK.

### Cinema factory honesty + new offline decks (2026-12-04)

- Docs: [`docs/CINEMA_AZ_PIPELINE.md`](docs/CINEMA_AZ_PIPELINE.md) — A→Z plate provenance (Grok Imagine for Nov‑27/`nine_lenses`/`silicon_skeleton` batches; assembly always local).
- Catalog honesty: `scripts/hero_capture_catalog.py` no longer labels on-disk `dup_*_hd` as “paid Runway HD” provenance.
- Agent rule: `.cursor/rules/no-grok-imagine-unless-asked.mdc` — **no** `GenerateVideo` unless operator explicitly asks.
- MCP **41** tools: `skeleton_cinema_direct` (+ TDQS/docs/docker smoke count sync). Not a PyPI tag bump in this commit.
- Decks (rebuild `$0` if plates already under `public/cinema/`):
  - [`decks/dup-labs-nine-lenses.json`](decks/dup-labs-nine-lenses.json) — outer orbit 07–15 cinema_clip.
  - [`decks/dup-silicon-skeleton-cinema.json`](decks/dup-silicon-skeleton-cinema.json) — L0→L4 skeleton + chips cinema_clip.
- Plates themselves stay gitignored (`public/cinema/`, `out/`). 

### Silicon Inside — Presenter изнутри машины

- Blender 5.3 pack [`scripts/blender_silicon_motherboard.py`](scripts/blender_silicon_motherboard.py) → `public/cinema/silicon_inside/` (textured motherboard.glb + EEVEE stills).
- Surface upgrade: ambientCG CC0 plastic/metal + procedural IC marking / silicon die / green PCB traces (`scripts/fetch_silicon_textures.py`) UV-mapped onto chips.
- Photoreal fab pass: laser die layers (`bake_laser_fab_layers.py`), Metal064 + Poly Haven metal plate, BGA balls + bond wires + laser gantry in Blender; Remotion HTML HUD reticle + point-strike laser + die/IC inset plates.
- New slide `silicon_inside_3d` (`src/SiliconInside3D.tsx`): FPV electron on PCB traces, chip focus pulse, Blender plate + Three.js.
- DeepSeek co-direct storyboard → [`decks/dup-presenter-silicon-inside.json`](decks/dup-presenter-silicon-inside.json) («Электрон внутри машины»).
- Render: `python scripts/build_deck.py decks/dup-presenter-silicon-inside.json --offline-only --render`
- No Runway/Kling/Fal.

### Neural Desk / Brain pipeline (new visual)

- New theme `neural_desk` (`src/themes.ts` ↔ `scripts/theme_catalog.py`) — black desk + amber hub + multi-hue clusters (not `quantum_ledger`).
- Slide `brain_graph_3d` (`src/BrainGraph3D.tsx`): **WebGL** force-graph (Three.js) — 2.4k particles, tube beams, corona hub, aurora ribbons, orbit camera, PBR textures from `cinema/world3026`; optional DeepSeek art-direction fields (`particle_count`, `beam_palette`, …).
- Offline promo deck [`decks/dup-presenter-brain-pipeline.json`](decks/dup-presenter-brain-pipeline.json): tech_pitch + Silero RU, graph-first (no hero cubes).
- Render: `python scripts/build_deck.py decks/dup-presenter-brain-pipeline.json --offline-only --render`

### Promo deck — Эфир из JSON

- Offline explain deck [`decks/dup-presenter-how-it-works.json`](decks/dup-presenter-how-it-works.json): cinema_cosmos + Silero RU, ~50s / 8 beats. No paid cinema/cloud gen.
- Render: `python scripts/build_deck.py decks/dup-presenter-how-it-works.json --offline-only --render`
- Short: `python scripts/make_cutdown.py decks/dup-presenter-how-it-works.json` then offline-render `*-short.json`.

## [0.1.40] - 2026-12-03

Tagged at `18409c0`, published to PyPI (`dup-presenter==0.1.40`) via OIDC Trusted Publishing (run `47149279533`).
GHCR images published (public package): run `47150798872` → `ghcr.io/gruver87/dup-presenter:lite` / `:full` (after smoke fix for missing baked `assets/`).

Target release: v0.1.40

### GHCR prebuilt images

- Workflow [`.github/workflows/docker-publish.yml`](.github/workflows/docker-publish.yml): push `lite` / `full` (+ version tags, `latest`=`full`) to `ghcr.io/gruver87/dup-presenter` on `v*.*.*` or `workflow_dispatch`.
- Smoke before push: MCP tool count 40 + `deck_doctor` (allows expected missing `assets/`/`public/` mounts); `full` also checks Node tree.
- Compose / `docker_console.ps1` prefer GHCR pull; local `--build` / `-Build` remains for contributors.
- Docs: ONE_CLICK + README(+RU) one-liners without clone. MCP remains **40** tools. Soak not claimed.

## [0.1.39] - 2026-12-03

Tagged at `d212bd0`, published to PyPI (`dup-presenter==0.1.39`) via OIDC Trusted Publishing (run `46984868163`).

Target release: v0.1.39

### Onboarding (low-risk, no .exe)

- Docker Compose profile **`console`**: `docker compose --profile console up --build` / `scripts/docker_console.ps1` → **http://127.0.0.1:8787** (host bind loopback-only; in-container `0.0.0.0` only with `--allow-lan`).
- Console: `--bind` / `DUP_CONSOLE_BIND` + `--allow-lan` / `DUP_CONSOLE_ALLOW_LAN` (fail-closed; default remains `127.0.0.1:8790`).
- `first_run.ps1 -OfflineDemo`: Privacy Lock demo render without cloud keys.
- Docs/Help: short A/B happy path in ONE_CLICK + GETTING_STARTED (+RU). Soak / consumer `.exe` not claimed. MCP remains **40** tools.

## [0.1.38] - 2026-12-03

Tagged at `153f9c3`, published to PyPI (`dup-presenter==0.1.38`) via OIDC Trusted Publishing (run `46981680316`).

Target release: v0.1.38

### Post-0.1.37 audit backlog (P0→P2 wiring)

- **P0 budget UX:** `budget_status` surfaces `unknown_outcomes_today` / `unknown_kept_credits`; `budget_audit` + `budget_release(confirm=true)`; console `GET /api/cinema/budget`, `POST /api/cinema/budget/release`.
- **P0 planner default:** oneshot `plan_source=llm` (free-form) default; `template` opt-in; console/MCP/CLI aligned.
- **P0 console strip:** Competitive APIs panel — transcript cut (subsequence|asr_realign dry), screen reframe plan, semantic shorts, provenance write, avatar lab, vendor schema.
- **P1 ASR:** `transcript_cut` mode `asr_realign` via faster-whisper (fail-closed if missing); MCP + console wired.
- **P1 multi-ref:** `claim_identity_lock` / `--claim-identity-lock` refuses without `multi_ref_identity_lock` verified_live + `ref_pack`.
- **P1 Kling mid / native-audio:** gates on evidence packs (`kling_mid_keyframes`, `kling_native_audio`); `verified_live` still false until TTY labs.
- **P1 cloud upscale:** productized only when `cloud_upscale_submit` verified_live (still false).
- **P2 C2PA / HeyGen:** `embed_c2pa_binary` refuse honesty; `avatar_lab` readiness (`verified_live=false`).
- **Honesty:** no fake `verified_live`; soak / Glama 5.0 not claimed. MCP remains **40** tools.

## [0.1.37] - 2026-12-03

Tagged at `b821279`, published to PyPI (`dup-presenter==0.1.37`) via OIDC Trusted Publishing (run `46975802995`).

Target release: v0.1.37

### Competitive backlog P0–P3 (studio surface)

- **P0 honesty:** Fal live `verified_live` still false without TTY egress APPROVE; lab runner remains `vendor_schema_lab_fal_tail.py --live`.
- **P1:** `office_deck` PPTX (stdlib) / PDF (optional pypdf) → deck; console `/api/import-office` + MCP `import_office`. `transcript_cut` word-delete → keep intervals / ffmpeg cut; `/api/transcript/cut` + MCP `transcript_cut`.
- **P2:** `screen_reframe` motion/cursor-proxy 9:16 for UI demos; console timeline scrub seek on master MP4.
- **P3:** brand kit `enforce` lock (`brand_kits.enforce` / `brand_kit_enforce`); translate langs **de/es/fr/pt/zh** (Edge neural, no Silero twin); `semantic_shorts` hybrid windows; `c2pa_sidecar` JSON provenance (binary C2PA still not embedded); `avatar_lab` readiness (`verified_live=false`).
- **MCP:** tool count **35 → 40** (`import_office`, `transcript_cut`, `screen_reframe`, `find_semantic_shorts`, `write_provenance_sidecar`). Do not claim a new Glama score until a fresh public scan. Soak not claimed.

## [0.1.36] - 2026-12-02

Tagged at `571d717`, published to PyPI (`dup-presenter==0.1.36`) via OIDC Trusted Publishing (run `46968655268`).

Target release: v0.1.36

### Gap audit + Fal FLF honesty + SaaS demo pack

- Refresh [`docs/PLATFORM_GAP_AUDIT.md`](docs/PLATFORM_GAP_AUDIT.md) to tip **v0.1.35+** (console P0 + SaaS corridor marked DONE; ordered open backlog).
- Fal FLF: public schema probe — `fal-ai/wan-i2v` has **no** end/tail frame; adapter uses `fal-ai/wan/v2.7/image-to-video` + `end_image_url`. Evidence pack updated; **`verified_live` still false** until interactive egress + `scripts/vendor_schema_lab_fal_tail.py --live`.
- Light demo decks: `saas-feature-launch`, `saas-changelog`, `saas-tutorial` (plus existing `saas-product-demo`). Lab: `saas-tutorial` Media QA PASS (−16 LUFS) — soak not claimed.

## [0.1.35] - 2026-12-02

Tagged at `d9539ac`, published to PyPI (`dup-presenter==0.1.35`) via OIDC Trusted Publishing (run `46965603364`).

Target release: v0.1.35

### Light / SaaS visual surface (P2)

- Director presets: `saas_product` (`corporate_blue`, 16:9), `creator_clean` (`minimal_light`, 9:16 bold) — console preset select wired.
- Brand kit `saas-clean` (`config/brands/saas-clean.json`).
- Demo deck [`decks/saas-product-demo.json`](decks/saas-product-demo.json); README EN/RU + GETTING_STARTED corridor (Cosmos flagship unchanged). Lab render: Media QA PASS (−16 LUFS) — soak not claimed.

## [0.1.34] - 2026-12-02

Tagged at `d63126e`, published to PyPI (`dup-presenter==0.1.34`) via OIDC Trusted Publishing (run `46959549595`).

Target release: v0.1.34

### Console P0 (studio strip)

- Edit → Studio tools: **Deck Doctor** (`POST /api/doctor`), **Claim Audit** (`POST /api/claim-audit`), **Translate** dry-run default (`POST /api/translate-deck`), **Brand kit** dry-run default (`GET /api/brands`, `POST /api/brands/apply`).
- Media Hub B-roll: **Вставить в слайд** via `/api/media/insert-slide` (same path as Media Hub; slide select `brSlideSel`).
- Cinema Oneshot UI/POST: `plan_source` (`template|script|llm`), `plan_script`, `offline_only` (Privacy Lock fail-closed).

### Console DX

- Console tab **06 · Help / Справка**: First 10 minutes, docs links, Privacy Lock notes, media catalog status, open demo deck.
- Media Hub: B-roll / Coverr / local pack search + catalog status (`/api/media/catalog`, `/api/broll/search`).
- Oneshot operator copy: async 202 / Live Log; default budget UI 150; GETTING_STARTED (+RU) and guides synced.

## [0.1.33] - 2026-12-02

Tagged at `2567de1`, published to PyPI (`dup-presenter==0.1.33`) via OIDC Trusted Publishing (run `46955189218`).

Target release: v0.1.33

### MCP / Glama TDQS

- Strengthen all 35 tool descriptions for Glama TDQS axes: behavior edges (overwrite/re-run/empty/fail), when/when-not sibling routing, non-echo parameter semantics (esp. `cinema_oneshot`, `export_blender_stage`, `translate_deck`, `merge_videos`, batch re-run, doctor overwrite flag). Hygiene sibling map expanded. Honesty: do not claim a new Glama overall score until a fresh public scan.

## [0.1.32] - 2026-12-02

Tagged at `b2f52dd`, published to PyPI (`dup-presenter==0.1.32`) via OIDC Trusted Publishing (run `46947468358`). A later re-push of the same tag started run `46948554298` and failed (package already on PyPI) — expected.

Target release: v0.1.32

### Docs / Glama coherence (reconstruction)

- Docs hub [`docs/README.md`](docs/README.md), beginner path [`GETTING_STARTED.md`](docs/GETTING_STARTED.md) (+ RU), [`ONE_CLICK.md`](docs/ONE_CLICK.md), [`TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md), [`GLOSSARY.md`](docs/GLOSSARY.md).
- Audience packs [`FOR_RECRUITERS.md`](docs/FOR_RECRUITERS.md), [`FOR_COMPANIES.md`](docs/FOR_COMPANIES.md); [`llms.txt`](llms.txt); guides under `docs/guides/` (Cinema Oneshot, media catalog, warp_audio).
- MCP: tool count **35** synced (README EN/RU, Skill frontmatter); [`MCP_TOOL_MAP.md`](docs/MCP_TOOL_MAP.md); TDQS hygiene gate `scripts/check_mcp_tdqs_hygiene.py` + tests; disambiguation for `plan_video_pack` / `build_publish_pack` / `run_batch_factory`.
- One-click [`scripts/first_run.ps1`](scripts/first_run.ps1) + optional [`docker-compose.yml`](docker-compose.yml) profiles over Dockerfile lite/full.
- `.github/REPO_PROFILE.md` → current tag / 35 tools; SECURITY links company pack.
- Maintainer memo: [`docs/DOCS_DISCIPLINE.md`](docs/DOCS_DISCIPLINE.md) + Cursor rule `.cursor/rules/docs-discipline.mdc`.
- Honesty: do **not** claim Glama 5.0 / new public score without a fresh glama.ai scan; 

## [0.1.31] - 2026-12-02

Tagged at `2e08491`, published to PyPI (`dup-presenter==0.1.31`) via OIDC Trusted Publishing (run `46939745473`).

Target release: v0.1.31

### Added in 0.1.31

- **P0 vendor schema honesty**: `scripts/vendor_schema.py` + `docs/evidence/vendor_schema/*` stubs (`verified_live=false` until live labs). Cinema router gates FLF/mid/fal tail; oneshot soft-omits unverified FLF/mid with `schema_notes` (long_take still refuses start-only).
- **P0 budget ledger**: default daily cap **150** credits (`DUP_CINEMA_DAILY_CREDITS`); `BudgetKeepReservation` — poll timeout / unknown post-submit **keeps** spend (no silent refund).
- **P0 async oneshot**: console `POST /api/cinema/oneshot` → JobRunner **202**; MCP docs prefer Tasks. Soft UI polls Live Log.
- **P1 Coverr**: `coverr_adapter.py` (video + music), egress allow-list, `COVERR_API_KEY`, deck `background.provider=coverr`.
- **P1 B-roll / catalog**: `broll_media.py` (Pexels Videos first-class), curated `assets/broll_pack/`, `fetch_broll_pack.py`, `media_catalog` + `GET /api/media/catalog`, `POST /api/broll/search`.
- **P1b planner / refs**: `oneshot_planner.py` (`template|script|llm`) + report `plan_label`; `oneshot_refs` packs (identity stills; multi-ref lock **not** claimed).
- **P2**: Remotion Agent Skills ops doc + `install_remotion_skills.ps1`; transcript `warp_audio` via ffmpeg atempo; `docs/CYCLES_OPTIX.md` honesty.

### Honesty

- Vendor evidence packs remain `verified_live=false` until live labs. Soak not claimed.

## [0.1.30] - 2026-12-02

Tagged at `c854e48`, published to PyPI (`dup-presenter==0.1.30`) via OIDC Trusted Publishing (run `46934185480`).

Target release: v0.1.30

### Fixed in 0.1.30 (expert audit)

- **UHD H.264 High@5.1** end-to-end (`broadcast_encode`, Remotion stitcher, HQ final, `color_pipeline` grade, `media_upscale`); refuse 4.1 for frames >1920.
- **ComfyUI router**: `dest_dir` kwarg + copy to `out_path`; refuse `kind=video` on T2I path.
- **Oneshot**: Veo stitch chunks ≤ `max_take_sec`; EN Kokoro speaker + deck validate; destruction stem regex; `skip_generate` loads clips; template/C2PA honesty; `hq`⇒`render`.
- **Clip edit**: refuse NaN/Inf; no duplicated VO / `(cont.)`; SFX window filter.
- **SCORM**: complete on `video.ended`; pack only under `out/scorm`; dotted-stem zip.
- **Media QA / console / MCP**: `quality=uhd`; avatar/upscale status routes; retime warnings.
- Docs: `EXPERT_AUDIT_2026-12-02.md`, `PLATFORM_GAP_AUDIT.md` honesty sync.

## [0.1.29] - 2026-12-02

Tagged at `bdb6ae9`, published to PyPI (`dup-presenter==0.1.29`) via OIDC Trusted Publishing (run `46932413835`).

### Added in 0.1.29

- **Cinema Oneshot P0/P1**: `--mode stitched|long_take`, mid-keyframe path (Luma `supports_mid_keyframes`), `--keep-native-audio` + in-place LUFS, hero/destruction fail-closed vs Runway chain, richer `oneshot_report` receipts (`model`/`task_id`/`mid_keyframes`/`long_take`). Console + MCP wired. Docs: 28 slide types / 35 MCP in `skills/…/deck-schema.md` + SKILL.
- **Router**: `CLOUD_ADAPTER_SPECS` flags (`supports_mid_keyframes`, `max_take_sec`, `supports_native_audio`); Luma ordered `frame0..N` keyframes; refuse mid on non-Luma adapters.
- **P2 timeline**: `cinema_clip_edit` trim/split + console card controls + `/api/cinema/clip_edit`.
- **P2 avatar**: opt-in HeyGen `avatar_adapter` (`HEYGEN_API_KEY`, egress, cinema budget); never default.
- **P2 transcript retime**: `transcript_retime` + `/api/transcript/retime` (equal-weight word redistrib).
- **P3 UHD**: `render.quality=uhd` / `--uhd` (3840×2160), Media QA 50 Mbps ceiling. Soak not claimed.
- **P3 cloud upscale**: honest refuse module (`productized=false`) until verified schema.
- **P3 SCORM 1.2**: `scorm_pack` + `/api/scorm/pack` minimal LMS zip.

## [0.1.28] - 2026-12-02

Tagged at `063ae1f`, published to PyPI (`dup-presenter==0.1.28`) via OIDC Trusted Publishing (run `46928059044`).

### Added in 0.1.28

- **Cinema Oneshot (product)**: `scripts/cinema_oneshot.py` — continuous mini-blockbuster (topic → start/end keyframes → FLF or Runway `chain_first_frame` → single `cinema_clip` master). Console `POST /api/cinema/oneshot` + UI card; MCP tool `cinema_oneshot`; tests `tests/test_cinema_oneshot.py`; gate `scripts/verify_cinema_oneshot.ps1`. Honest report labels FLF vs Runway-only chain (gen4_turbo has no last-frame). **Mandatory `--budget`** (CLI/API/MCP): under-estimate or missing provider keys fail closed — no synthetic fallback.
- **Cycles photoreal polish**: shared helpers `scripts/blender_fpv_scene.py` (anti-firefly `sample_clamp_indirect=10`, `volume_step_rate=1.5`, Fog Glow `mix=-0.6`, lens dispersion `0.004`, Nishita sky reserve/fallback); wired into `blender_stage_export.py` / `blender_universe_scene.py`.
- **Docs sync (28 templates)**: README + README.ru — 28 slide types with flagship `universe_inside_3d` (FPV-style 360°), Idea Engine `--multi-agent`, Quick start `--hq`, italic license footnote; Multi-Angle Look gate in `skills/dup-presenter/SKILL.md` + `docs/VISUAL_CONTRACT.md`.
- **PyPI publish trigger hardening**: `.github/workflows/publish-pypi.yml` publishes on `push` of `v*.*.*` tags only (GitHub `release:published` did not start a run for `v0.1.27` from `gh release create`; keeping both triggers would race duplicate uploads).

## [0.1.27] - 2026-12-02

Tagged at `e51dba4`, published to PyPI (`dup-presenter==0.1.27`) via OIDC (run `46928031300`, delayed `release:published`). Prefer **`dup-presenter==0.1.28`** (tag-push publish path + workflow hardening).

## [0.1.26] - 2026-12-02

Tagged at `08b8dec`, published to PyPI (`dup-presenter==0.1.26`) via OIDC Trusted Publishing (run `46910129455`).

### Added in 0.1.26

- **Multi-Agent Consensus (optional)**: `scripts/multi_agent.py` — fan-out to `MULTI_AGENT_MODELS`, judge picks idea JSON; real-media `--consensus` metadata voting (no vision v1); JSONL `out/<slug>_multi_agent.jsonl`; Idea Engine `--multi-agent`, build_deck/console/MCP hooks; fail-closed when survivors &lt;2.
- **Smart Real-Media (`--real-media`)**: optional fail-closed orchestrator `scripts/real_media_sourcing.py` ranks Pexels/Pixabay/archive candidates via LLM metadata JSON, downloads into `public/visual/<slug>/`, wires `cinema_clip`/`broll_cinematic`, refuses under `--offline-only` (no silent synthetic fallback). Console checkbox + Media Hub override API.
- **`universe_inside_3d` productization**: slide type + `src/universe3d/` + `UniverseInside3D.tsx`, deck `dup-labs-universe-3d-inside`, Tripo card→GLB capture (`hero_capture_paid.py` with honest sha/bytes/`tripo_card_emblem_v1` gate + `--resync-manifest`), fail-closed `deck_floor` enum (`glass_deck` pin), egress docs/host `openapi.tripo3d.ai`, asset recipe `docs/UNIVERSE_INSIDE_3D_ASSETS.md`, HQ regen `scripts/regen_universe3d_hq_frames.py`. Hub `dup-labs-hub` wired in CAPTURE paths (bake still needs interactive egress APPROVE). Floor A/B/L session debris quarantined under `work/quarantine/`.

## [0.1.25] - 2026-11-30

Tagged at `d861ef0`, published to PyPI (`dup-presenter==0.1.25`) via OIDC Trusted Publishing (run `46516131433`).

### Fixed & Added in 0.1.25

- **`src/BeforeAfterSlide.tsx` layout & LowerThird clearance** (#5): Before/After comparison cards now span full 100% width inside `SlideChrome` and reserve bottom clearance whenever `slide.lower_third` is active so `LowerThirdOverlay` never overlaps the verdict pill.
- **`scripts/cinema_router.py` live probe key mapping** (#5): mapped `comfyui_adapter.probe_comfyui()`'s `available` / `reason` keys cleanly into `router_status()` and auto-routing, with regression tests in `tests/test_stage_e_router_sources.py`.
- **1-click OpenTimelineIO (`.otio`) export in local console** (#6): added `POST /api/export/otio` (`scripts/console_post_routes.py`, inheriting `ConsoleHandler` loopback `Host` + `Origin` / `Sec-Fetch-Site` guards), `#sbOtioBtn` next to `#sbQualitySel` in tab `02 · Editor`, and unit tests (`tests/test_console_otio_route.py`).
- **Console `#cinemaPromptsBtn` null guard** (#6): safely guard `Array.isArray(d.prompts)` (caught by `scripts/console_click_audit.py`; all 106 controls across 5 tabs pass).
- **Documentation sync** (#5): updated `README.md`, `README.ru.md`, `docs/DECK_SCHEMA.md`, and `docs/ARCHITECTURE.md` to reflect 27 slide templates (`before_after`), 5 caption styles (`minimal`, `highlight`), 9 transitions (`glitch-cut` + auto-SFX), `lower_third`, live voice, isochronous auto-dubbing, and Stage A–E modules.

## [0.1.24] - 2026-11-30

Tagged at `c40c694`, published to PyPI (`dup-presenter==0.1.24`) via OIDC Trusted Publishing (run `46508013703`).

### Added in 0.1.24 (Audit Plan Stages A–E complete)

- **Stage A — 1-click Media Hub / Poly Haven slide insertion, auto `credits_lines` & Visual QA Before/After (`scripts/media_hub_insert.py`, `scripts/stock_media.py`, `scripts/visual_qa_frames.py`, `POST /api/media/insert-slide`, `GET /api/qa/compare`)**:
  - Media Hub now supports Pexels and Pixabay (API key, fail-closed) alongside NASA/Wikimedia/Openverse/Archive.org, with a target slide selector and 1-click "Вставить в слайд" button that downloads HTTPS media into `public/assets/<slug>/`, attaches it to the slide's canonical field, validates via `prepare_deck`, and deduplicates attribution into both `deck["credits_lines"]` and `out/<slug>_visual_credits.txt`.
  - Poly Haven cards add 1-click download + slide insertion (copies into `public/assets/<slug>/` for Remotion).
  - Visual QA auto-refreshes after a render completes in the console and adds an interactive Before / After (`--hq`) split-slider comparison with real Laplacian-variance sharpness delta %.
- **Stage B — Isochronous Auto-Dubbing (`scripts/pacing.py`, `scripts/translate_deck.py`, `scripts/build_deck.py`)**:
  - `translate_deck(..., isochronous=True)` extracts per-slide reference durations (from a resolved deck or source estimates), locks `target_duration_sec` + `min_duration_sec`, and preserves `music.drop_sec` in `deck["dubbing"]`.
  - `build_deck._paced_synth` converges translated narration to `target_duration_sec` within safe `[0.92x, 1.12x]` rate bounds (`isochronous_rate`) and records `dub_drift_sec` per slide.
- **Stage C — Cinematic `glitch-cut`, Lower Thirds, `before_after` slide & 5 caption styles (`src/BeforeAfterSlide.tsx`, `src/Composition.tsx`, `src/composition/captions.tsx`, `src/types.ts`, `scripts/build_deck.py`)**:
  - Added `glitch-cut` transition paired with `impact` auto-SFX; `LowerThirdOverlay` broadcast chyron on any slide (`slide.lower_third`); 27th slide type `before_after` with animated wipe divider (images or bullet comparison cards); and `minimal` + `highlight` caption styles (joining `box`, `karaoke`, `bold`).
- **Stage D — Real Live Voice Audio Track (`scripts/voice_to_deck.py`, `scripts/build_deck.py`, `POST /api/voice-to-deck/upload`)**:
  - `voice_to_deck` slices the trimmed recording per slide into `public/voice_live/<slug>/sNN.wav` and stores slide-local word timings (`voice_words`).
  - `build_deck.synthesize_deck` loads `slide.voice_audio` directly (bypassing TTS) and builds karaoke/highlight captions from real word timestamps (`voice_rate_used: "live"`). Console adds binary audio upload panel.
- **Stage E — Unified Multi-Provider AI Router & Extra CC0 Sources (`scripts/cinema_router.py`, `scripts/archive_sources.py`, `scripts/music_hub.py`)**:
  - `cinema_router` routes across local `comfyui` ($0 loopback), `runway` (budgeted), and registered fail-closed cloud adapters (`kling`, `luma`, `veo` — explicitly refused without vendor keys/verified transport); `/api/studio/status` exposes `ai_router`.
  - Added Smithsonian Open Access (`CC0`) to `archive_sources.py` and Media Hub.
  - Added `scripts/music_hub.py` (`GET /api/music/hub`, `POST /api/music/fetch`) for FreePD / Freesound CC0 music downloads with strict HTTPS host allowlist and immediate BPM/`drop_sec`/mood DSP passport analysis.

## [0.1.23] - 2026-11-30

Tagged at `d243769`, published to PyPI (`dup-presenter==0.1.23`) via OIDC Trusted Publishing (run `46500887192`). Version 0.1.22 was never tagged or published; its entries shipped in 0.1.23.

### Added in 0.1.23 (Studio console, Visual QA, Media Hubs, Auto-Reframe)

- **Studio status bar and console redesign (`scripts/console_ui.html`, `scripts/console_static/console_app.js`, `GET /api/studio/status`)**: live pills for version, QA, Real-ESRGAN, Blender, ComfyUI, faster-whisper and anti-reuse. Offline font stack only (the Google Fonts link was removed).
- **Visual QA (`scripts/visual_qa_frames.py`, `GET /api/qa/videos|frames|flags|frame-full`)**: extracts 8 contact-sheet frames (width ≤ 640) from a finished MP4, shows Safe Zones (YouTube 16:9, TikTok / Reels 9:16) and opens any frame at full resolution in a lightbox (`full_<ms>.jpg`, `-q:v 2`). Frames are cached by source stamp.
- **Automatic defect flags**: reuses `media_qa._measure_video_qa` (`blackdetect` / `freezedetect`) and returns `PASS` or `FAIL` with timestamped flags. Flagged frames are marked in the grid. Text-overlap detection is not implemented (needs OCR).
- **Media Hub (`scripts/asset_store.py` `search_free_archives`, `GET /api/media/hub`)**: search across NASA, Wikimedia Commons, Openverse and Internet Archive. No API keys required.
- **Poly Haven CC0 assets (`scripts/polyhaven_catalog.py`, `GET /api/polyhaven/search|local`, `POST /api/polyhaven/fetch`)**: HTTPS only, host allowlist (`dl.polyhaven.org`, `cdn.polyhaven.com`), 60 MB cap, SHA-256 manifest per asset. Fails closed on any other host.
- **Cinematic transitions with auto SFX (`scripts/build_deck.py`, `src/Composition.tsx`, `src/types.ts`)**: `whip-pan`, `zoom-blur`, `light-leak` and `flash-cut` join `fade`, `slide`, `wipe` and `none`. Each cinematic transition pairs with a library SFX (`whoosh`, `riser`, `impact`) when audio is enabled.
- **Blender HDRI world (`scripts/blender_stage_export.py`)**: uses `hdri_path` / `hdri_strength` when the file exists, otherwise falls back to the midnight colour.
- **Local ComfyUI adapter (`scripts/comfyui_adapter.py`, `GET /api/studio/status`)**: loopback-only (`127.0.0.1`, `localhost`, `::1`). Queues a workflow, polls `/history` and downloads outputs into `public/cinema/generated/`. Not yet verified against a live ComfyUI server.
- **Voice-to-deck (`scripts/voice_to_deck.py`)**: silence trim (ffmpeg `silenceremove`), faster-whisper transcription with word timestamps, and slide generation (`hero_3d`, `quote`, `kpi`, `timeline`, `outro_3d`). Covered by unit tests only; not yet run on real speech with a loaded Whisper model.
- **Auto-Reframe 9:16 (`scripts/reframe_viral.py`, `GET /api/reframe/windows`, `POST /api/reframe/render`)**:
  - v1: finds the top energy windows (RMS envelope, 30–60 s clips) and renders a static 1080x1920 crop. Refuses non-16:9 and silent sources. Energy is a proxy, not semantic analysis.
  - v2: `--track` / `track=true` follows the largest detected face (OpenCV Haar frontal cascade bundled with `opencv-python-headless`, no model download), with smoothed interpolation. Stability gate: tracking engages only with at least 3 detections and at least 20% of samples; otherwise the result reports `tracking.mode = "static_no_face"` with `reason` `no_face` or `face_too_sparse` and uses the static `focus_x` crop. The gate exists because a real run on `dup-presenter-director-cut` produced one Haar false positive on a 3D object in 24 samples, which steered the whole crop without it. Haar is weaker than DNN detectors, and tracking on human faces is not yet verified.
  - Console panel "Auto-Reframe 9:16" lists windows and renders each one in place.
- **Idea engine anti-reuse and pre-production visual research (`scripts/idea_engine.py`, `skills/dup-presenter/SKILL.md`, `docs/VISUAL_CONTRACT.md`)**: a deck cannot repeat a previous visual concept; research is recorded before production.
- **Dependencies**: `opencv-python-headless==4.12.0.88` added to `requirements.txt` and `requirements-dev.txt`; new `vision` extra in `pyproject.toml`.

### Added and fixed after 0.1.21

- **Stdlib-only MCP server startup (`scripts/mcp_server.py`, `scripts/batch_factory.py`, `scripts/music_library.py`)**: moved heavy third-party imports (`numpy`, `scipy`, `PIL`, `httpx`) and 13 script imports behind lazy loaders so `mcp_server.py` starts and serves `initialize` / `tools/list` (34 tools) on pure Python 3.12+ stdlib without `requirements.txt` (fixes Glama.ai scanner startup). Heavy tools fail closed with an actionable `pip install -r requirements.txt` hint when dependencies are absent.
- **CI fixes**: removed unused local/import in experimental render scripts (`ruff --select F`) and pinned `setuptools==82.0.0` in `requirements-dev.txt` for `tests/test_bundle_setup.py` on Python 3.12 CI.
- **Docs alignment**: synchronized tool counts (34), slide types (26), catalog resources (4), `--http` transport, dynamic Media QA ceiling (16/24 Mbps), and `SECURITY.md` supported version across `README.md`, `README.ru.md`, `docs/ARCHITECTURE.md`, `SECURITY.md`, and `docs/VISUAL_CONTRACT.md`.

## [0.1.21] - 2026-11-30

Tagged at `ae9a475`, published to PyPI (`dup-presenter==0.1.21`) via OIDC Trusted Publishing (run `46457178328`).

### Fixed and added in 0.1.21 (wheel bundle, render quality, dynamic QA, Real-ESRGAN)

- **Wheel bundle missed new code modules (`setup.py`)**: the bundle copied only `git ls-files` output, so a module that was new but not yet committed (`scripts/render_quality.py`, `scripts/upscale_images.py`, `scripts/media_upscale.py`) was left out. The wheel built fine and then failed on import. Code (`scripts/`, `skills/`, `docs/DECK_SCHEMA.md`) now includes tracked files and new files that git does not ignore. Decks and config still ship only when tracked, so local drafts never enter the package.
- **Secret guard in the bundle hook**: the build refuses `.env*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, `*.kdb`, and secret or credential JSON/TXT files instead of copying them. Code whose name contains "secret" (`scripts/secret_guard.py`) is allowed. Tests: `tests/test_bundle_setup.py`.
- **Render quality `render.quality: "standard" | "high"` & dynamic Media QA ceiling (`scripts/render_quality.py`, `scripts/media_qa.py`, `scripts/build_deck.py`, `docs/DECK_SCHEMA.md`)**: `standard` is the unchanged default (`maxrate 14M`, QA ceiling `16 Mbps`). `high` (`--hq` or `render.quality`) writes a near-lossless intermediate (`crf 1`, `yuv444p`) and makes one final pass: `deband` then `cas=0.35`, libx264 `medium` `crf 15`, `maxrate 22M` / `bufsize 44M`, with a dynamic Media QA ceiling of `24 Mbps` (unknown quality values fail closed with `MediaQAError`). Measured on full `dup-presenter-director-cut`: +7.16% sharper than standard on Laplacian-variance (3 frames), 368.5 MB at 19.1 Mbps, QA PASS (`hard_fails=0`). Scope limit: Remotion refuses `crf 0` for H.264, so the intermediate is `crf 1`.
- **Real-ESRGAN official v0.2.5.0 bundle (`scripts/upscale_images.py`, `docs/UPSCALE.md`)**: Real-ESRGAN is used only when both the binary and `models/realesrgan-x4plus.{param,bin}` are present, pinned to `-n realesrgan-x4plus -m <models>`. Verified on Intel iGPU Vulkan with official `xinntao/Real-ESRGAN` `v0.2.5.0` Windows bundle (`tools/realesrgan/`, gitignored). Without binary or models, falls back to Lanczos and logs the reason.
- **Visual contract (`docs/VISUAL_CONTRACT.md`)**: cinema and presentation profiles are not mixed in one deck; a 3D change is checked on one frame first; the reference is `dup-presenter-director-cut`.

### Added in 0.1.20 (Wave 8 — Music & SFX Director, PyPI OIDC Trusted Publishing & Two-Stage Workflow Docs)

- **PyPI OIDC Trusted Publishing workflow (`.github/workflows/publish-pypi.yml`, `tests/test_publish_workflow.py`)**:
  - Two-job least-privilege pipeline (`build-and-verify` → `publish-pypi`) triggered once on `release: [published]` (+ manual dry-run `workflow_dispatch`).
  - Fail-closed gates before publish: tag-to-version match (`v<pyproject.version>`), cross-manifest version alignment, `python -m build`, `twine check dist/*`, and wheel hygiene check (rejects `.env`, `.glb`, `.vrm`, `.mp3`, `.wav`, `.cache`, `assets/music/`).
  - `id-token: write` scoped exclusively to `publish-pypi` (`environment: pypi`) using `pypa/gh-action-pypi-publish@release/v1` with no long-lived API tokens.
- **Music & SFX Director (`scripts/music_library.py`, `scripts/music_director.py`, `scripts/sfx_library.py`, `scripts/build_deck.py`, `scripts/publish_pack.py`, `scripts/idea_engine.py`, `scripts/mcp_server.py`)**:
  - Local music library scanner & deterministic DSP analyzer (`numpy`/`scipy` + `ffmpeg`): measures `duration_sec`, `rms_energy`, `energy_tier`, `brightness`, `bpm_est` + confidence, `drop_sec`, and `mood` (preserving `mood_source: "manual"` across rescans) into gitignored `assets/music/catalog.json`.
  - Legal CC0 / PDM / CC BY / CC BY-SA audio fetcher for Openverse Audio and Wikimedia Commons (fail-closed license whitelist refusing `NC`/`ND`/unknown, TLS verify on, 80 MB cap, audio magic-byte validation).
  - Per-slide `music_cue` (`continue` | `mute` | `boost` | `switch`, `start_offset_sec` or `"drop"`, `fade_sec` `0.2..3.0`, `gain_db` `-12..+6`) pre-mixed into a deterministic, peak-safe 48 kHz stereo score WAV (`public/music/<slug>_score.wav`) before Remotion frame-level speech ducking and final `-16 / -14 LUFS` mastering.
  - Expanded procedural `slide.sfx[]` library from 6 to 10 deterministic effects (`+click`, `terminal`, `error`, `success`).
  - Automatic CC BY / CC BY-SA music attribution (`music_credit_lines`) in `out/<slug>_post_copy.md`.
  - Idea Engine attaches dramatic `mute` / `boost` cues automatically (never fabricating missing switch tracks); MCP server exposes read-only tool #34 `list_music_catalog` (documented in `skills/dup-presenter/SKILL.md` and `docs/DECK_SCHEMA.md`).
- **Two-Stage Workflow guide (`README.md`, `README.ru.md`)**:
  - Documented the "$0 free/local Stage 1 → targeted single-pass Stage 2 upgrade" workflow after Pipeline architecture with honest notes on voice re-syncing, Blender `cinema_stage` scope, and Remotion licensing.

### Verification (Wave 8 release gate, 2026-11-29)

- `ruff check --select F scripts dup_presenter tests`: All checks passed.
- `DUP_REQUIRE_VRM_SAMPLES=1 python -m pytest tests -q`: 841 passed, 159 subtests passed.
- `python -m unittest discover -s tests`: Ran 834 tests, OK.
- Live DSP scan on 6 real local MP3s in `assets/music/` + live real-MP3 score pre-mix (`mute` RMS `0.0`, `boost` lift, `switch` at measured `drop_sec=56.2s`, peak `0.96`).
- Not run: live network Openverse/Wikimedia download test, full Remotion MP4 render with `music_cue`, or 48-hour soak.

### Added in 0.1.19 (Wave 7 — Real VRM Models, Spring-Bone Physics, Render Farm & Interactive 3D Charts)

- **Real VRM 0.x / 1.0 import verified on pinned sample models (`scripts/fetch_vrm_samples.py`, `tests/test_vrm_real_models.py`)**:
  - Pinned, SHA-256 checked VRM sample downloads; with `DUP_REQUIRE_VRM_SAMPLES=1` missing samples fail the test run instead of being skipped (fail-closed).
- **Spring-bone hair & cloth physics (`scripts/spring_bones.py`, `src/composition/cinemaStage.tsx`, `scripts/blender_stage_export.py`)**:
  - Deterministic Verlet-style baker for `VRMC_springBone` (VRM 1.0) and `secondaryAnimation` (VRM 0.x): pinned roots, stiffness, gravity, drag, sphere/capsule colliders, bone-length projection. Output is a per-frame swing track (`SPRING_BAKE_VERSION = "w7b-1"`) with SHA-256 binding.
  - Three.js applies the baked track after the animation mixer; headless Blender applies the same track through a quaternion rig with a measured basis probe (max error 0.68°).
  - Fail-closed: missing spring nodes raise `SpringBoneError`; actors without spring data are unchanged.
  - Verified live: Three.js/Remotion and Blender renders with spring ON vs OFF show the expected pixel difference; `tests/test_spring_bones.py`.
  - Honest limit: no automated Three.js unit test for the physics rig; verified via live renders and lint.
- **Web render farm with multi-worker queue (`scripts/render_farm.py`, `tests/test_render_farm.py`)**:
  - SQLite WAL queue with atomic `BEGIN IMMEDIATE` claims, one running job per deck, leases with heartbeat, reclaim of expired leases, retry/fail limits, cooperative cancel with process-tree kill (`taskkill /T /F`), and fail-closed output verification (non-empty file + SHA-256).
  - CLI: `enqueue | worker | status | cancel`.
  - Remotion bundler cache race under concurrent bundles fixed: the farm sets `DUP_REMOTION_CACHE=0`, read by `scripts/remotion_runner.mjs` (`enableCaching`). Verified with two concurrent real renders that both succeeded.
  - Honest limits: single host only (no cross-host workers); parallel renders do not increase single-host throughput; the console UI for the farm is not integrated yet (CLI only).
- **Interactive 3D charts (`src/composition/chart3d.tsx`, `render_mode: "2d" | "3d"`)**:
  - `chart_story` (`bar` / `line` / `donut`) and `animated_chart` (`area` / `grouped_bar`) accept an optional `render_mode` (default `"2d"`, fail-closed validation of other values in `scripts/build_deck.py`).
  - `"3d"` renders extruded bars, tube lines, donut sectors, and translucent area ribbons in Three.js, with an overlay for labels, legend, and a deterministic camera framing and highlight.
  - Honest limit: "interactive" means a deterministic camera and highlight motion in the rendered output; there is no drag-orbit in the MP4.
  - Verified with stills in landscape (16:9) and portrait (9:16) preview decks; `tests/test_chart3d_modes.py`.
- **Docs**: `docs/DECK_SCHEMA.md` documents `render_mode` for both chart types.

### Verification (Wave 7 release gate, 2026-11-29)

- `npm run lint` (eslint + tsc): exit 0.
- `DUP_REQUIRE_VRM_SAMPLES=1 python -m pytest tests -q`: 827 passed, 159 subtests passed.
- `python -m unittest discover -s tests`: Ran 820 tests, OK.
- `ruff check --select F`: All checks passed.
- Not run: 48-hour soak. No soak claim is made for this release.

### Added in 0.1.18 (Wave 6C — MCP 2025-11-25 Streamable HTTP Transport & Multi-Lang Batch Factory)

- **MCP 2025-11-25 Streamable HTTP Transport (`scripts/mcp_http.py`, wired into `scripts/mcp_server.py --http`)**:
  - Zero-dependency stdlib `ThreadingHTTPServer` implementing `POST /mcp` (JSON-RPC 2.0 + `Mcp-Session-Id` + `202 Accepted` on notifications + `application/json` & `text/event-stream` SSE responses), `DELETE /mcp` (session termination), `GET /mcp` (SSE readiness), and `GET /health`.
  - Fail-closed security invariants: loopback-only default (`127.0.0.1:8795`), refuses non-loopback bind without `--bearer-token` / `DUP_MCP_HTTP_TOKEN` (`hmac.compare_digest`), DNS Rebinding / `Origin` allow-list (`403 Forbidden`, never `*`), and hard 4 MiB request cap (`413`).
  - Works directly via `dup-presenter --http --port 8795` and `python scripts/mcp_server.py --http`.
- **Multi-Lang Batch Factory (`scripts/batch_factory.py`, MCP tool #33 `run_batch_factory`, Console `POST /api/batch-factory` + Studio UI panel)**:
  - Turns one validated source deck into multi-language variants (`RU` + `EN`, reusing validated sibling decks or invoking `translate_deck.py`, or honestly reporting `missing_translation` without faking), 9:16 vertical Short cutdowns (`make_cutdown.py`), OpenTimelineIO (`.otio`) NLE timelines, deterministic offline 1280×720 & 1080×1920 PNG cover cards + Remotion thumbnail props, and a SHA-256 bound `work/batch/<slug>/batch_manifest.json`.
  - Dry-run by default (`dry_run=true`); full MP4 rendering (`render=true`) is explicit opt-in.
  - Verified live on `decks/radar-pro.json` (`langs=["ru", "en"]`): 12 SHA-256 verified artifacts written (`short_deck`, `otio_main`, `otio_short`, `thumbnail_props`, `cover_16x9`, `cover_9x16` for both RU & EN) + visual inspection of `radar-pro_cover_16x9.png`.

### Added in 0.1.17 (Wave 6B — VRM 0.x/1.0 & Mixamo/RPM Humanoids + Eye-Gaze & Speech Gestures)

- **VRM 0.x / VRM 1.0 & Mixamo / Ready Player Me Humanoid Support (`scripts/actor_catalog.py`, `scripts/console_get_routes.py`, `scripts/console_post_routes.py`)**:
  - Extended `inspect_glb_bytes()` to parse `extensions.VRMC_vrm` (VRM 1.0) and `extensions.VRM` (VRM 0.x), extract explicit humanoid bone maps (`head`, `neck`, `spine`, `leftUpperArm`, `rightUpperArm`, `leftEye`, `rightEye`, `jaw`) and VRM expression presets, plus heuristic bone detection for Mixamo (`mixamorig:*`), Ready Player Me (`Wolf3D` / `EyeLeft`/`EyeRight`), and DUP starter rigs.
  - Added `.vrm` upload & serving support (`model/gltf-binary`), preserving `.vrm` extensions in `config/actor_catalog.json` with honest capabilities (`vrm_1.0`, `vrm_0.x`, `humanoid_rig`, `arm_bones`, `eye_bones`) and VRM 0.x `180°` forward-axis auto-normalization in both Three.js and Blender.
- **Deterministic Eye-Gaze & Speech-Driven Arm Gestures (`scripts/build_deck.py`, `src/types.ts`, `src/composition/cinemaStage.tsx`, `scripts/blender_stage_export.py`)**:
  - Added fail-closed `turns[].gaze` schema field (`auto` | `camera` | `speaker` | `audience`, default `auto`) validated in `build_deck.py` and exposed in the Cinema Stage Director UI (`scripts/console_ui.html`, `scripts/console_static/console_app.js`).
  - Implemented deterministic per-frame head & eye tracking plus non-accumulating arm gestures in Three.js (`collectActorBindings`) and headless Blender (`collect_humanoid_pose_bones` + quaternion rest-pose preservation `base_quat @ delta_q` across both skinned `ARMATURE.pose.bones` and hierarchical glTF `Object` nodes).
  - Verified live on disk via Chromium WebGL smoke (`ci_cinema_stage_smoke.py`), headless **Blender 5.3.0 EEVEE** (`frame_45.png` visual check confirming anatomically upright listener head-turn toward speaker & speaker arm gesture), and `tests/test_vrm_and_humanoid_gaze.py`.

### Added in 0.1.16 (Wave 6A — Blender Broadcast Master Pipeline & Cinema Stage Director UI)

- **Blender Broadcast Master & ASS Overlay Pipeline (`scripts/blender_master.py`, wired into `scripts/blender_stage_export.py`)**:
  - Generates broadcast ASS overlays (`WrapStyle: 0`, 7-word karaoke chunks `{\kf}`, top-left live speaker + emotion pill badge) clipped and shifted accurately for partial `frame_range` renders.
  - Encodes raw headless Blender MP4s via `broadcast_encode.broadcast_video_args` (H.264 High@4.1, `yuv420p`, BT.709, 30 fps, `+faststart`), applies two-pass EBU R128 `-16.0 LUFS / -1.5 dBTP` loudness normalization (`audio_fx.normalize_mp4_loudness`), and runs the mandatory fail-closed Media QA Gate (`media_qa.run_media_qa`) writing a SHA-256 bound `*_qa.json` report.
  - Verified live on disk with headless **Blender 5.3.0 EEVEE** (`frame_range 0:119` on `decks/cinema-stage-demo.json`, `cs1`): `1920x1080`, `30 fps`, `yuv420p`, `-16.07 LUFS`, `-1.5 dBTP`, **12/12 Media QA checks PASS (`hard_fails=0`)**; visually verified extracted master frame.
- **Auto-GPU Cycles & Partial Range Support (`scripts/blender_stage_export.py`, `scripts/mcp_server.py`)**:
  - Added `device` (`auto` tries `OPTIX`/`CUDA`/`HIP`/`ONEAPI`/`METAL` with honest CPU fallback; `gpu` fails closed when unavailable; `cpu` forces CPU), `frame_range` (`[start, end]`), `master`, and `burn_captions` to `export_blender_stage` CLI, MCP tool schema, and Console API.
  - Added Blender 5.x video output compatibility (`image_settings.media_type = "VIDEO"`, `sequence_editor.strips`).
- **Cinema Stage Director & Blender Panel in Local Web Console (`scripts/console_ui.html`, `scripts/console_static/console_app.js`, `scripts/console_get_routes.py`, `scripts/console_post_routes.py`)**:
  - Interactive editor for `cinema_stage` slides (stage GLB, lighting preset, dialogue `turns` actor/camera/emotion/text) with fail-closed validation via `POST /api/cinema-stage/save-slide`.
  - Live Blender availability badge, one-click `scene.py` export, in-browser PNG still preview (`GET /work/blender/<subdir>/<file>` with path-traversal guard), and broadcast Master MP4 player + Media QA readout.

### Added in 0.1.15 (Wave 5B + 5C — ARKit/VRM Visemes & Expressive Emotions + Optional Headless Blender Cycles/EEVEE Backend)

- **Optional Headless Blender Cycles/EEVEE Backend (`scripts/blender_stage_export.py`, Wave 5C)**:
  - Exports any validated `cinema_stage` slide into a self-contained Blender Python script (`scene.py`) + JSON manifest (`scene_manifest.json`) under `work/blender/<slug>_<slide_id>/` using the same `.glb` stage & actors, 3-point studio lighting, smooth camera cuts (`wide`/`closeup`/`over_shoulder`/`auto`), `lip_envelope`, `viseme_frames`, and emotion curves.
  - Supports Blender 3.6, 4.x, and 5.x (`CYCLES` path-tracing with denoiser + `BLENDER_EEVEE_NEXT`/`BLENDER_EEVEE`, `AgX`/`Filmic`, Z-up transform matching DUP Three.js Y-up, `Camera.lens` animation, Shape Key binding across ARKit/VRM/OVR/starter morphs, and optional VSE narration audio).
  - Auto-detects local Blender via `DUP_BLENDER_BIN`, `PATH`, or standard OS install folders; always invokes `--python-exit-code 1` and fails closed if Blender is missing or exits non-zero.
  - Verified live on disk with headless **Blender 5.3.0** rendering 1920×1080 PNG stills in both **Cycles** (`frame_45.png`, 2.19 MB) and **EEVEE** (`frame_180.png`, `frame_320.png` closeup + `browDown`).
- **MCP surface expanded to 32 tools + Console Blender routes (`scripts/mcp_server.py`, `scripts/console_get_routes.py`, `scripts/console_post_routes.py`)**:
  - Added `export_blender_stage` MCP tool (dry-run by default: `write=false`, `render=false`, with full `outputSchema`/`structuredContent`).
  - `list_actors` and `GET /api/actors/catalog` now report honest host `blender` availability (`available`, `executable`, `version`); added `POST /api/actors/export-blender`.
  - Added `tests/test_blender_stage_export.py` covering dry-run, AST validation of `scene.py`, manifest integrity, fail-closed errors, and MCP contract.
- **RU + EN Acoustic-Phonetic Viseme Engine (`scripts/viseme_engine.py`, wired into `scripts/build_deck.py` + `SlideTTSCache`, Wave 5B)**:
  - Combines word-level captions (`build_word_captions`) with the 30 fps WAV energy envelope (`lip_envelope`) to compute 5 deterministic, smoothed per-frame viseme tracks (`aa`, `ee`, `oh`, `ou`, `pp`) stored in `cinema_stage.viseme_frames` and persisted in `SlideTTSCache.extra_meta`.
  - Enforces a hard acoustic silence gate (`lip_envelope <= 0.04` forces open-mouth visemes to `0.0`) so actors never mouth words during real silence.
- **6 ARKit-compatible blendshapes on procedural starter hosts (`scripts/starter_actors.py`, `scripts/actor_catalog.py`, `config/actor_catalog.json`)**:
  - Upgraded `nova-host.glb` and `atlas-cohost.glb` with articulated glowing brows and 6 real morph targets: `jawOpen`, `mouthFunnel`, `mouthSmile`, `eyeBlink`, `browInnerUp`, `browDown`.
  - Extended `inspect_glb_bytes()` to detect ARKit 52, Ready Player Me, Oculus OVR LipSync (`viseme_*`), and VRM morph conventions (`morph_visemes`, `morph_smile`, `morph_brows`).
- **Multi-standard Three.js facial animation & emotion blending (`src/types.ts`, `src/composition/cinemaStage.tsx`)**:
  - Supports paired L/R ARKit blendshapes (`mouthSmileLeft`/`Right`, `eyeBlinkLeft`/`Right`, `browDownLeft`/`Right`), OVR `viseme_*`, VRM, and procedural starter targets with graceful fallback to `lip_envelope` for single-jaw models.
  - Smooth Hermite emotion blending (`neutral`, `happy`, `serious`, `surprised`) across turn boundaries with subtle empathetic listening reactions on non-speaking actors.
- **Verification & CI**:
  - Upgraded `scripts/ci_cinema_stage_smoke.py` to render 3 real 1920×1080 frames (`wide`/`happy` + `ee`, `closeup`/`surprised` + `oh` + `browInnerUp`, `closeup`/`serious` + `aa` + `browDown`) and assert both camera-cut diff and viseme/emotion facial diff (`emo_diff > 1.0`).
  - Added `tests/test_visemes_and_emotions.py` covering RU/EN grapheme-to-viseme rules, silence gating, external RPM/OVR/ARKit52 classification, and `build_deck` + TTS cache `viseme_frames` persistence.

### Added in 0.1.14 (Wave 5A — 3D Cinema Stage Studio `cinema_stage` & Actor/Stage Catalog)

- **Procedural starter 3D studio assets (`scripts/starter_actors.py`)**: pure Python + NumPy deterministic glTF 2.0 binary generator producing 2 full-rig+morph stylized 3D hosts (`public/actors/nova-host.glb`, `public/actors/atlas-cohost.glb` — skeleton skins, `Head`/`ArmLeft`/`ArmRight` nodes, `jawOpen`/`eyeBlink` morph targets, `Idle` + `Talk` animation clips) and 1 broadcast stage (`public/stages/neon-studio-stage.glb` — dark studio floor, hollow neon rings, curved wall, 5 light pillars, foreground talk desk). Zero external 3D licenses; materialized deterministically on demand (`public/actors/` and `public/stages/` gitignored; `config/actor_catalog.json` tracked).
- **Actor & Stage Catalog + Binary GLB Inspector (`scripts/actor_catalog.py`, `config/actor_catalog.json`)**:
  - Fail-closed `inspect_glb_bytes()` validates glTF v2 binary headers/chunks and classifies every `.glb` into capability tiers (`full_rig_morph`, `rigged`, `morph_actor`, `static_actor`) with skeleton, morph target names, and animation clip names.
  - Direct `.glb` import (`import_glb_to_catalog`) for Mixamo/Sketchfab/Ready Player Me assets and one-click promotion (`promote_studio_model`) from `05 · 3D Studio` (`public/models3d/`) with path-traversal rejection.
  - Deterministic 30 fps WAV energy curve `compute_lip_envelope(audio, sr, fps=30, voice_delay_sec=...)` for frame-exact lip-sync.
- **`cinema_stage` slide type (`scripts/build_deck.py`, `scripts/export_otio.py`, `src/types.ts`, `src/composition/cinemaStage.tsx`, `src/Composition.tsx`: 25 → 26 slide types)**:
  - Fail-closed validation for 1–3 actors (`left`/`center`/`right` slots), optional 3D stage, 3-point lighting presets (`studio_3point`/`dramatic`/`neon_studio`), 1–20 dialogue turns (`wide`/`closeup`/`over_shoulder`/`auto` cameras, emotions), and `--offline-only` Privacy Lock enforcement on per-actor voices.
  - Multi-voice per-actor synthesis in a single slide (`resolved_turns` with exact `start_sec`/`end_sec` + 30 fps `lip_envelope` + `SlideTTSCache` `extra_meta` persistence).
  - Frame-deterministic Three.js renderer (`GLTFLoader` + `RoomEnvironment`, local bundle, zero CDN) using `AnimationMixer.setTime(t)` (never `update(delta)`), morph `jawOpen`/`eyeBlink`, smooth Hermite camera transitions + auto-zoom push-in, active-speaker `SpotLight`, and live speaker badge.
  - OpenTimelineIO (`scripts/export_otio.py`) exports `cinema_stage` slides with `MAGENTA` chapter markers.
- **Console Studio UI & API (`scripts/console_get_routes.py`, `scripts/console_post_routes.py`, `scripts/console_ui.html`, `scripts/console_static/console_app.js`)**:
  - Added `/public/actors/` and `/public/stages/` static serving, `GET /api/actors/catalog`, `POST /api/actors/import-glb`, `POST /api/actors/promote`, `POST /api/actors/init-starters`.
  - Added `→ Актёр` / `→ Сцена` promotion buttons on `05 · 3D Studio` models and a dedicated Actor & Stage Library card with drag-and-drop `.glb` upload and capability tier badges.
- **MCP surface expanded to 31 tools + 4 catalog resources (`scripts/mcp_server.py`, `skills/dup-presenter/SKILL.md`)**:
  - Added read-only tool `list_actors` (with MCP `2025-11-25` `outputSchema`/`structuredContent`) and catalog resource `dup://catalog/actors`.
- **Demo deck, CI smoke & unit/integration tests**:
  - Added `decks/cinema-stage-demo.json` (2-voice EN dialogue: `nova-host` + `atlas-cohost` on `neon-studio-stage`).
  - Added `scripts/ci_cinema_stage_smoke.py` (wired into `.github/workflows/ci.yml`) rendering two real 1920×1080 headless Chromium Three.js frames (`wide` → `closeup`) and verifying resolution, visual richness, and camera cut diff.
  - Added `tests/test_cinema_stage.py` covering deterministic GLB generation, tier classification, fail-closed validation, Privacy Lock, multi-voice synthesis + TTS cache restoration, OTIO export, Console HTTP routes, and MCP resource/tool contracts.

**Verification (real runs, not mocks):**
- Full master MP4 render of `decks/cinema-stage-demo.json` (`--render --offline-only --overwrite`, local Kokoro `af_bella` + `am_michael`, 2-pass loudnorm + Media QA): `out/cinema-stage-demo.mp4` (`17.03 MB`, `1920x1080`, `43.7s`, `LUFS=-16.08`, `TP=-1.49 dBTP`, `max_silence=0.0s`, `hard_fails=0`), visually verified thumbnail + wide/closeup Three.js stills.
- CI WebGL smokes: `ci_model3d_smoke.py` (`PASS: 1920x1080, std=63.2, frame-diff=19.59`) and `ci_cinema_stage_smoke.py` (`OK: 1920x1080, std_wide=56.5, std_closeup=50.9, mean_diff=40.83`).
- Automated suite: `eslint src && tsc` (0 errors), `ruff check --select F` (0 errors), `pytest tests -q` (735 passed, 132 subtests passed), `unittest discover` (728 tests OK).

### Added in 0.1.13 (Wave 4D — local OpenAI-compatible TTS, loudness and SFX profiles)

- **Local OpenAI-compatible TTS adapter (`local:<voice>`, `scripts/tts_adapters.py`)**: speaks `POST /v1/audio/speech` (WAV) to any local server, so Kokoro-FastAPI, OpenedAI-Speech or Piper HTTP can be used as a voice. Fail-closed rules:
  - The URL host must be loopback (`127.0.0.1`, `localhost`, `::1`). Any other host is refused, because a remote host is a cloud voice and needs egress approval.
  - No API key is sent, and no egress approval is requested, because no text leaves the machine. It is allowed under `--offline-only` (Privacy Lock).
  - A server error, a non-WAV reply or an unreachable server raises `TTSAdapterError`. The error text carries no response body, and the build never switches to another voice.
  - Config: `DUP_LOCAL_TTS_URL` (default `http://127.0.0.1:8880/v1/audio/speech`), `DUP_LOCAL_TTS_MODEL` (default `kokoro`).
- **Loudness profile `audio.loudness_profile`** (`scripts/audio_profiles.py`): `broadcast` (default, -16 LUFS / -1.5 dBTP, unchanged) or `streaming` (-14 LUFS / -1.0 dBTP). The normalize step and Media QA both use the profile target. Unknown names fail validation.
- **SFX gain preset `sfx.profile`**: `subtle` (x0.6), `standard` (x1.0, default), `punchy` (x1.4) on the global transition/pop bus. A result above `0.5` is refused rather than clamped.
- `run_media_qa(..., target_lufs=...)`: the loudness window follows the profile target (+/- 2.5 LU). The default stays -16.0.
- Tests: `tests/test_wave4d_local_tts_profiles.py` (25 offline tests). The local adapter is tested against a real loopback HTTP server that speaks the OpenAI protocol.

**Verification (real runs, not mocks):**
- Local adapter, real synthesis: a throwaway loopback shim over the real `models/kokoro` weights (Kokoro-82M ONNX, not shipped) returned 4.1 s of speech through `synth_local('af_bella', ...)` at 48 kHz. Peak 0.574, all samples finite, no `Authorization` header received.
- Streaming profile on a real MP4 (`out/studio-universal-demo-v2_s1_draft.mp4`, copy): normalize -16.42 -> -14.06 LUFS, TP -1.0 dBTP. Media QA with target -14: `hard_fails=0`; `loudness_broadcast` passed at -14.47 LUFS; `no_clipping` passed at -0.99 dBTP.
- Not verified in this wave: a full master render with a `local:` voice in a deck, and perceptual quality of the `punchy`/`subtle` presets. The shipped code has no bundled TTS server; the user runs one.

### Added in 0.1.12 (Wave 4B + 4C — OpenTimelineIO, Brand Kits, Agent Skills, 3 Showcase Slide Templates)

- **3 new showcase slide templates (`src/ShowcaseSlides.tsx`, `src/types.ts`, `src/Composition.tsx`, `scripts/build_deck.py`: 22 → 25 slide types)**:
  - `bento_grid`: adaptive 2/3-column Apple/Linear-style Bento grid (`2..6` cards, optional `span: 2` featured cards, spring entrance + active focus sweep).
  - `device_showcase`: 3D-perspective `laptop`, `phone` (Dynamic Island), or `browser` mockup displaying a validated `public/` image or video with subtle camera breathing and 0..4 animated callout cards.
  - `animated_chart`: multi-series `area` or `grouped_bar` data visualization (`1..4` series, `2..10` X points, legend, Y grid, highlight inflection badge, fail-closed length matching).
- **OpenTimelineIO (`.otio`) NLE export (`scripts/export_otio.py` + MCP `export_otio`)**:
  - Exports standard, zero-dependency OpenTimelineIO `Timeline.1` JSON timelines for DaVinci Resolve, Adobe Premiere Pro, Kdenlive, and Final Cut workflows.
  - Produces color-coded chapter markers (`Stack.1` `Marker.2`), `V1 · Slides` video clips (`ExternalReference.1` linked to `out/<slug>.mp4` when rendered, else `MissingReference.1` with slide metadata) + `SMPTE_Dissolve` `Transition.1` items, `A1 · Voiceover` narration clips aligned with `Gap.1` delays, and optional `A2 · Music & Ambient`.
  - Timing honesty: uses `src/generated/deck_resolved.json` **only** when `source_deck_sha256` (or slug + slide IDs) matches this exact deck (`timing_source="resolved"`); otherwise labels `timing_source="estimated"` or fails closed when `require_resolved=true`. Refuses overwrite unless `overwrite=true`.
- **Reusable Brand Kits (`scripts/brand_kits.py`, `config/brands/*.json`, `build_deck.py`, `plan_deck.py` + MCP `list_brands` & `apply_brand_kit`)**:
  - Ships 3 built-in kits: `dup-labs`, `investor-clean`, `dev-launch`.
  - Deck key `brand_kit` resolves defaults before `director_preset` with `override_existing=False` (explicit deck keys always win; backwards-compatible with existing `brand` badge text). Unknown or malformed kit IDs fail closed.
- **Agent Skills package (`skills/dup-presenter/SKILL.md` + `rules/*.md`)**:
  - Standard Agent Skills package for Cursor, Claude Code, Codex, and Windsurf covering the fail-closed workflow (`deck-schema.md`, `visual-qa.md`, `nle-otio-workflow.md`), bundled into the PyPI wheel (`setup.py`, `MANIFEST.in`, `dup_presenter/cli.py`).
- **MCP server expanded to 30 tools (`scripts/mcp_server.py`)**: added `export_otio`, `list_brands`, and `apply_brand_kit` with full MCP `2025-11-25` `outputSchema` / `structuredContent` and strict input validation.

## [0.1.11] - 2026-11-29

Tagged at `6fc2662`, CI `#46258639621` green, published to PyPI (`dup-presenter==0.1.11`) and MCP Registry (`active`, `isLatest`; `0.1.10` deprecated).

### Added & Fixed in 0.1.11 (Wave 4A)

- **6 new fail-closed MCP tools (`scripts/mcp_server.py`, 21 → 27 tools)**, all with MCP `2025-11-25` `outputSchema` / `structuredContent`, input schema validation (`additionalProperties: false`), and explicit annotations:
  - `list_assets` (read-only): lists local `public/` media (`.glb`, images, videos, audio), skips generated `public/tts/`, returns relative paths directly usable in deck slides.
  - `import_markdown` (dry-run default, overwrite-protected): parses and validates Markdown presentations via `md_deck.py` into `decks/<slug>.json`.
  - `translate_deck` (dry-run default, overwrite-protected before LLM call): RU ↔ EN translation via `translate_deck.py` with fail-closed Cyrillic check and optional `offline_only`.
  - `storyboard_status` (read-only): inspects the SHA-256 storyboard publish gate for a slug.
  - `merge_videos` (overwrite-protected): concatenates 2+ rendered `out/<slug>.mp4` videos and shifted `.srt`/`.vtt` captions via `merge_videos.py`.
  - `render_slide_clip`: renders a single slide into an animated `mp4` or two-pass FFmpeg palette `gif` (`draft=true` default) so motion, 3D rotation, and karaoke timing can be checked without rendering the full deck.
- **Glama schema polish (`scripts/mcp_server.py`)**: tightened error/edge-case descriptions and sibling tool routing in `get_slide`, `update_slide`, `move_slide`, and all 6 new tools.
- **Console HTTP double-response bug fixed (`scripts/console_server.py`)**: `ConsoleHandler.do_GET` missed `return` after `_send_asset(asset)`, so every static file request (`/`, `/static/console_app.js`, `/player/player.js`) fell through into `dispatch_get` and wrote a stray `404` JSON body onto the same socket. Fixed with `return` and covered by a keep-alive regression test.
- **Console health & safe restart (`scripts/console_get_routes.py`, `scripts/console_server.py`)**: added `GET /api/health` (version, git HEAD, PID, startup timestamp, `routes_v2`) and CLI flag `--replace-existing` which stops a stale `DUP Presenter Console` on `--port` only after verifying `product == "DUP Presenter Console"` and PID (refuses foreign processes).
- **`CITATION.cff` aligned (`tests/test_version_alignment.py`)**: updated `CITATION.cff` from `0.1.6` to `0.1.11` and enforced alignment in the test suite.

## [0.1.10] - 2026-11-29

Tagged at `f75089f`, published to PyPI (`dup-presenter==0.1.10`) and MCP Registry (`active`, `isLatest`; `0.1.9` and `0.1.8` deprecated).

- **`update_slide` was annotated `destructiveHint: false`**, but its description says that a `null` value removes the field, and with `write=true` that edit is saved. The annotation now says `destructiveHint: true`. The dry-run default (`write=false`) is unchanged. A regression test is in `tests/test_mcp_schema_quality.py`. Found through the Glama tool-quality review, which scored this tool 3.3/5 with behaviour 1/5.

## [0.1.9] - 2026-11-29

Tagged at `83cc3e5` (code identical to `62b28bd`). Published to PyPI (`dup-presenter==0.1.9`) and MCP Registry (now superseded by `0.1.10`). There is no `v0.1.7` tag in git: the Glama release 0.1.7 was built from commit `33b965c` (the same code as `v0.1.6`, reporting `serverInfo` 0.1.6).

- **Defect in 0.1.8 (published to PyPI and the MCP Registry)**: the wheel contained only the launcher, and the default console script `dup-presenter` ran the deck builder. Outside a clone, `uvx dup-presenter` refused with `DUP_PRESENTER_HOME` required, so the MCP server listed in the registry could not start for users who had no checkout. 0.1.9 fixes this; 0.1.8 is superseded.
- **Bundled runtime** (`setup.py`, `MANIFEST.in`): the wheel and sdist carry `scripts/`, `decks/`, `config/` and `docs/DECK_SCHEMA.md` under `dup_presenter/_bundle/`. From a git checkout only tracked files are copied (`git ls-files`), so untracked or ignored files never ship. `public/` (media), `__pycache__`, `*.pyc`, `player.js` and `player.css` are not bundled.
- **First run** (`dup_presenter/cli.py`): the bundle is copied to `%LOCALAPPDATA%/dup-presenter/home` (or `$XDG_DATA_HOME/dup-presenter/home`). Code (`scripts/`) is refreshed when the package version changes or `mcp_server.py` is missing. Decks and config are copied only when missing and only on a version change, so user decks and deleted decks are not restored on every start. `out/`, `work/` and `public/` are created as writable directories.
- **Command names**: `dup-presenter` and `dup-presenter-mcp` run the MCP server. The deck builder is now `dup-presenter-build`. Breaking for anyone who used `dup-presenter` as the builder.
- **No working-directory fallback**: the launcher no longer imports `scripts/` from the current folder. Running `uvx` inside an untrusted folder cannot import code from it. `DUP_PRESENTER_HOME` must point to a checkout, otherwise the launcher refuses.
- **`server.json`**: `DUP_PRESENTER_HOME` is optional. Render tools still need Node.js and Remotion (not in the PyPI package); use a checkout or the Docker `full` image for renders.
- **Verified**: `tests/test_cli_launcher.py` (11 tests: env checkout, invalid env refusal, in-tree checkout, cwd never searched, first-run copy, same-version keeps user edits and deleted decks, version change refreshes code, broken wheel refuses, bundle path resolves to a runnable `scripts/`, command names, `server.json` flags). A clean venv from the 0.1.9 wheel with an isolated `LOCALAPPDATA` answered `initialize` (serverInfo 0.1.9, protocol 2025-11-25), `tools/list` (21 tools) and `list_decks` (47 decks) with no checkout; `render_deck` refused with the toolchain message, as designed. The end-to-end run also found a bug (`_scripts_dir()` appended `scripts` twice, so `uvx dup-presenter` failed to import `mcp_server`), which is fixed and covered by a regression test.
- **Published and checked after the commit**: PyPI `dup-presenter` 0.1.9 (https://pypi.org/project/dup-presenter/0.1.9/); `uvx --no-cache --from dup-presenter==0.1.9 dup-presenter` with an isolated `LOCALAPPDATA` and no checkout: `initialize` serverInfo 0.1.9, `tools/list` 21 tools, `list_decks` 47 decks, marker `0.1.9`. MCP Registry `io.github.Gruver87/dup-presenter` 0.1.9 is `active` and `isLatest`. 0.1.8 remains `active` in the registry until it is deprecated.
- **Not verified**: second-run behaviour of a deleted deck on a real machine (covered by unit tests only); Glama rebuild of this SHA (done by the operator in the Glama dashboard).

### Fixed (full audit after v0.1.6)
- **Remotion temp bundle leak** (`scripts/remotion_runner.mjs`): every render left a `remotion-webpack-bundle-*` directory in the OS temp dir. Each one is a full copy of `public/` (3.5 GB on the development machine), and 4 renders on 2026-11-29 left 14 GB; the same leak filled the disk during Wave 3. The runner now removes its bundle in `finally` (also when the browser fails to start or the render throws), and only if it is a `remotion-webpack-bundle-*` directory directly inside the OS temp dir. `scripts/ci_render_smoke.py` now fails if a bundle directory is left behind, so CI catches a regression.
- **Launcher packaging made honest** (`dup_presenter/cli.py`, `server.json`): the wheel contains only the `dup_presenter` launcher, not `scripts/`, `decks/`, `public/` or the Remotion toolchain. `server.json` now marks `DUP_PRESENTER_HOME` as required and says so. An explicit `DUP_PRESENTER_HOME` that is not a checkout now refuses instead of silently falling through to `./scripts`. Tests: `tests/test_cli_launcher.py`.
- **CHANGELOG matches tags**: released work moved out of `[Unreleased]` into `0.1.6`, `0.1.5`, `0.1.4` and `0.1.2` sections (tag commits `33b965c`, `7b4d13b`, `5351bd4`, `52348e0`).
- **Docs**: README / README.ru describe Qwen3 as implemented but mock-tested only (they still said "preflight only"); the MCP resource count is stated as 3 catalog resources plus one per deck; the CI test count and the ruff rule set (`--select F`) are current; `CONTRIBUTING.md` no longer quotes a stale test count; `CITATION.cff` cites the latest GitHub release `v0.1.6`; slide template counts match `ALLOWED_TYPES` (20 templates + 2 radar = 22; README said 19 in one place, `docs/ARCHITECTURE.md` said 21).
- **CI gate extended** (`.github/workflows/ci.yml`): `scripts/ci_model3d_smoke.py` (GLB turntable + narration-driven bars) now runs on every push/PR; before this, the Wave 3 render path was checked only locally and in the container.
- **Live preview check made strict** (`scripts/verify_console_preview.py`): it used a plain `ThreadingHTTPServer` instead of the production `_DupConsoleServer` (so a normal client abort printed a traceback), and it printed PASS even when the browser logged console errors. It now uses the production server class and fails on page errors, console errors, or any HTTP response >= 400 from the console server.
- Verified on this change: `unittest discover -s tests` 665 OK; `pytest tests` 672 passed, 112 subtests; `ruff --select F`, `py_compile`, `tsc --noEmit`, `eslint src`, `node --check` clean; `ci_render_smoke.py` and `ci_model3d_smoke.py` PASS on Windows (`gl=angle`) and inside the `full` image (`gl=swangle`), with 0 bundle directories left in temp; `verify_console_preview.py` PASS (page/console/HTTP errors 0); `docker build --target lite` and `--target full` succeed; MCP over stdio in both images reports `serverInfo` 0.1.8, protocol 2025-11-25, 21 tools; `lite` refuses `render_deck` with the toolchain message; wheel 0.1.8 installed in a clean venv: refuses with no checkout, refuses a wrong `DUP_PRESENTER_HOME`, and answers `initialize` with the checkout set.
- Still not verified: live OpenAI / ElevenLabs calls (no API keys on this machine), Qwen3-TTS on a real GPU (no NVIDIA GPU or weights). No soak run.
- PyPI `dup-presenter` 0.1.8 and MCP Registry `io.github.Gruver87/dup-presenter` 0.1.8 were published from this audit state; both are superseded by 0.1.9 because of the `uvx` defect above.

## [0.1.6] - 2026-11-29

Tag `v0.1.6` -> `33b965c`. GitHub release with wheel and sdist attached; not published to PyPI or the MCP Registry.

### Added & Changed (Wave 3: 3D model slide, live preview, audio-reactive bars, voice adapters)
- **`model_3d` slide** (`scripts/build_deck.py`, `src/composition/model3d.tsx`): a local `.glb` turntable (GLTFLoader, `delayRender` until loaded, rotation = frame / fps * `rotate_deg_per_sec`). Validation refuses non-`.glb` paths, a missing file or a file without the `glTF` magic. A load failure fails the render; it never captures empty frames.
  - Bug found and fixed during verification: the first version drew the canvas only in a layout effect, so the first captured frame after the async load was blank. The model is now drawn inside the load callback too.
  - Verified: `scripts/ci_model3d_smoke.py` renders a generated tetrahedron at frames 10 and 40 (1920x1080). Frames were inspected visually; the model is visible and rotates between them. The check counts model-coloured pixels in the centre, so a blank frame fails.
  - Tests: `tests/test_model3d_slide.py` (validation and fixtures).
- **Audio-reactive bars** (`audio_viz: "bars"`, `src/composition/voiceBars.tsx`, `@remotion/media-utils`): a 32-bar spectrum from the slide's own narration WAV, frame-deterministic. Verified in the same smoke test with a tone as narration (bars visible in the top-right corner).
- **Live preview in the console** (`src/consolePlayer/entry.tsx` -> `npm run build:player` -> `scripts/console_static/player.js`): the same `DupPresenter` component is mounted in `@remotion/player`, with timing from `deriveDeckRuntime`. `GET /api/preview/resolved` serves the last resolved deck and fails closed with the build command when none exists. The bundle is generated and git-ignored. Fixed `/public/` static audio serving (`voice|sfx|music|stock|ui_recordings`, `.wav/.mp3/.ogg/.m4a/.flac`) after visual verification caught 400 errors on narration audio. Verified visually via headless Chromium (`scripts/verify_console_preview.py` -> `work/console_live_preview.png`, 1080x607 box, `console_errors=0`, `page_errors=0`).
- **Console server split (complete)**: `scripts/console_server.py` reduced from ~2,130 lines to ~370 lines (HTTP entrypoint + internet egress state + `JOBS`). Responsibilities moved to `scripts/console_assets.py` (whitelisted static assets), `scripts/console_system.py` (decks, videos, timeline/waveform, Ollama/system status, `JobRunner`), `scripts/console_get_routes.py` (GET API), `scripts/console_post_routes.py` (POST API), and `scripts/console_static/console_app.js` (extracted 77 KB UI script). `verify_stage4_storyboard.ps1` checks the external JS file.
- **Voice adapters, optional and fail-closed** (`scripts/tts_adapters.py`): `openai:<voice>` and `elevenlabs:<voice_id>` (cloud; env keys only; per-host egress approval; refused under `--offline-only`; no silent voice switch; no SSML on adapter voices). `qwen3:<name>` validates `DUP_QWEN3_MODEL_DIR`, `torch`+CUDA, and `qwen_tts`, then loads local weights (`local_files_only=True`, `device_map="cuda:0"`) and calls `generate_custom_voice`. Covered by `tests/test_tts_adapters.py` (22 tests) with mocked HTTP and mocked `qwen_tts`.
  - **Honest gap**: no live OpenAI/ElevenLabs HTTP call was made (no API keys in env or credstore), and no live GPU Qwen3 synthesis was run (no NVIDIA GPU / weights on this machine).
  - `scripts/secret_guard.py`: `ELEVENLABS_API_KEY` bound to `api.elevenlabs.io`; `xi-api-key` added to the auth-header names so the guard treats it as a credential.
- **MCP 2025-11-25 Tasks & `notifications/progress`** (`scripts/mcp_tasks.py`, `scripts/mcp_server.py`, `tests/test_mcp_tasks_and_progress.py`): `initialize` advertises `capabilities.tasks` in `2025-11-25` sessions; `tools/call` supports `params.task` (`CreateTaskResult`) and `_meta.progressToken` (`notifications/progress` 0 -> 100 + `notifications/tasks/status`); `tasks/get`, `tasks/list`, `tasks/result`, `tasks/cancel` implemented with fail-closed `-32602` on unknown IDs or invalid transitions.
- **PyPI / `uvx` packaging & MCP Registry manifest** (`pyproject.toml`, `dup_presenter/__init__.py`, `dup_presenter/cli.py`, `server.json`): console entry points `dup-presenter-mcp`, `dup-presenter-console`, `dup-presenter`; `python -m build --no-isolation` produces `dup_presenter-0.1.6-py3-none-any.whl` and sdist; `server.json` follows the MCP Registry schema (`io.github.Gruver87/dup-presenter`). Not published to PyPI or MCP Registry yet (local build verified only).
- **Dependencies declared**: `@remotion/media-utils`, `@remotion/player`, `esbuild` (all exact versions; `media-utils` and `player` were already present transitively).
- **Version alignment**: `package.json`, `pyproject.toml`, `dup_presenter/__init__.py`, `server.json`, and MCP `serverInfo` are all aligned to `0.1.6`. Covered by `tests/test_version_alignment.py`.
- **Ops fix**: the render needs free disk space because Remotion copies `public/` into a temp bundle. Leftover `remotion-webpack-bundle-*` folders (about 35 GB) were removed from `%TEMP%` while the disk was full. They were Remotion's own temp bundles.
- **Remaining unverified items**: live GPU Qwen3-TTS run (needs NVIDIA GPU + local weights); live OpenAI/ElevenLabs API calls (need user API keys); publishing wheel to PyPI and submitting `server.json` to the MCP Registry.

## [0.1.5] - 2026-11-29

Tag `v0.1.5` -> `7b4d13b` (Wave 1 and Wave 2).

### Added & Changed (Wave 2: MCP 2025-11-25, Slide Editing, Agent Skill, Docker Profiles)
- **MCP protocol 2025-11-25** (`scripts/mcp_server.py`): `initialize` negotiates the version (echoes `2025-11-25` or `2024-11-05`, otherwise offers the latest). `tools/call` returns `structuredContent` for 11 tools with a declared `outputSchema` (in 2025-11-25 sessions only; text content is always included). Non-object requests get `-32600` instead of crashing the loop; `ping` is answered; notifications get no response.
- **Slide editing tools** (`scripts/slide_edit.py`): `get_slide`, `update_slide`, `insert_slide`, `remove_slide`, `move_slide`. Dry-run by default (`write: true` saves). Each resulting deck must pass `validate_deck` with asset checks, or the edit is refused and the file is unchanged. Slide ids cannot be renamed through `update_slide`; the last slide cannot be removed; deck paths are limited to `decks/<name>.json`; saves are atomic.
- **Resources**: `dup://catalog/themes`, `dup://catalog/templates`, `dup://docs/deck-schema`, `dup://decks/<file>`. Unknown or traversal URIs return `-32002`.
- **Prompts**: `create-product-video`, `audit-and-fix`, `make-short`. Missing required arguments return `-32602`.
- **`preview_stills` `include_images`**: returns up to 8 stills as MCP image content, downscaled to 1280 px (originals stay on disk). Anything not inlined is counted in `images_omitted`.
- **Agent Skill** `skills/dup-presenter/SKILL.md`: pipeline, slide-edit rules and honesty rules for agents.
- **Render guard**: `render_deck`, `preview_stills` and `render_thumbnail` now refuse up front with a clear message when `node` is missing or `node_modules` is absent, instead of failing deep inside a subprocess.
- **`list_decks` description** corrected: it returns `{decks: [...]}`, not a bare array.
- **Docker: two profiles** (`Dockerfile`): `lite` (Python + ffmpeg, no render toolchain) and `full` (Node 22, Remotion, headless Chromium, pinned narration engines from `requirements-tts.txt`). Both run as non-root `mcp`. `.dockerignore` re-includes `src/` and `docs/DECK_SCHEMA.md`.
- **Tests**: `tests/test_mcp_protocol_2025.py` (35 tests). Every argument a test sends is checked against the tool's `inputSchema`; outputs are checked against `outputSchema` with `jsonschema` (added to `requirements-dev.txt`). `tests/test_mcp_schema_quality.py` now expects 21 tools.
- **Not done in this wave**: MCP Tasks (experimental in the spec); `notifications/progress` (renders are detached jobs polled through `render_status`); PyPI / `uvx` packaging and the MCP Registry `server.json` (the scripts are not an installable package yet, so there is nothing to publish honestly).
- Verified: `docker build --target lite` and `--target full` succeed. `lite` over stdio: 21 tools, render tools refuse with the toolchain message. `full` over stdio: `ci_render_smoke.py` PASS (1920x1080, `gl=swangle`), and `preview_stills` with narration + `include_images` returned a real slide still (`s1`, 1280x720 inline). `pytest tests` 615 passed; `ruff --select F` clean.

### Added & Changed (Wave 1: Render Core Speed, Single-Pass Broadcast Encode, Offline Determinism & CI Smoke)
- **Content-addressed per-slide TTS cache** (`scripts/tts_cache.py`, integrated in `scripts/build_deck.py`): hashes mode, language, speaker(s), base rate, pacing spec, SSML/phrasing, spoken text/turns, pronunciation table digest, DSP parameters, and ASR state; stores zero-offset captions/speech windows and SHA-256-verified WAVs in `work/tts_cache/` with atomic `os.replace` writes. Fail-closed on any corruption; bypass with `--no-tts-cache` or `DUP_NO_TTS_CACHE=1`.
- **Dynamic `inputProps` + unified Remotion 4 Node runner** (`src/composition/deckContext.ts`, `src/Composition.tsx`, `scripts/remotion_runner.mjs`): converted static `deck_resolved.json` reads to React Context (`DeckProvider` / `useDeck`) with Studio fallback. `remotion_runner.mjs` bundles once via Rspack (`@remotion/bundler`) and reuses a single Chromium session (`openBrowser`) across all `--preview-stills` frames or `renderMedia` + thumbnail, passing per-job `propsFile` so parallel renders no longer collide on `src/generated/deck_resolved.json`.
- **Single-pass broadcast H.264 encode** (`scripts/remotion_runner.mjs`, `scripts/build_deck.py`): renders directly to `yuv420p` / `bt709` / H.264 High@4.1 / GOP 60 / `maxrate 12M` / `bufsize 24M` / `+faststart`, eliminating the lossy second H.264 re-encode (opt-in `--legacy-reencode` and `--hwaccel` flags available; Media QA Gate still verifies every output).
- **Offline bundled fonts** (`src/fonts.ts`, `@fontsource-variable/inter`, `@fontsource-variable/jetbrains-mono`): replaced hardcoded Windows fonts (`Segoe UI` / `Consolas`) across `src/` with locally bundled Cyrillic+Latin variable fonts gated via `delayRender()`, ensuring identical typography on Windows, Linux, and Docker.
- **Offline local Three.js in web console** (`scripts/console_server.py`, `scripts/console_ui.html`): serves `/vendor/three/` safely from `node_modules/three` via `<script type="importmap">`, removing the external `esm.sh` CDN dependency.
- **CI 1-frame render smoke** (`scripts/ci_render_smoke.py`, `.github/workflows/ci.yml`) and updated `docs/ARCHITECTURE.md` / `README.md` / `README.ru.md`.
- Verified: `npx tsc --noEmit`, `npx eslint src`, `ruff --select F`, `unittest discover` (573/573 OK), `ci_render_smoke.py` PASS (1920x1080), and end-to-end single-pass render + Media QA Gate PASS.

## [0.1.4] - 2026-11-28

Tag `v0.1.4` -> `5351bd4` (TDQS rounds 2 and 3).

### Changed (MCP tool descriptions, round 3: lowest-scored tools)
- **`render_status`, `audit_deck_claims`, `build_publish_pack`, `run_media_qa`** (`scripts/mcp_server.py`): descriptions and parameter docs now list the exact return fields, read-only vs. write behavior, and call order. `run_media_qa` states that a missing `ffprobe`/`ffmpeg` returns an error (`isError`), not `ok: false`, matching the code path in `audio_fx.find_ffprobe`. These four were the lowest TDQS grades (4.1-4.2/5) in the 0.1.3 re-score.
- Verified: `tests/test_mcp_schema_quality.py` 3/3 OK; full `unittest discover` 566/566 OK.

### Changed (MCP tool descriptions, round 2: usage guidance for TDQS)
- **All 16 MCP tool descriptions** (`scripts/mcp_server.py`): each now states the order of calls (e.g. `list_decks` -> `deck_doctor` -> `render_deck` -> `render_status` -> `run_media_qa`), which sibling tool to pick instead, side effects, and the return shape. Targets the lowest TDQS criterion ("Руководство по использованию", 2-4/5 on Glama).

## [0.1.2] - 2026-11-28

Tag `v0.1.2` -> `52348e0`. There are no `v0.1.1` or `v0.1.3` tags in git; those numbers exist only as Glama releases.

### Changed (MCP tool descriptions for Glama TDQS)
- **MCP tool descriptions** (`scripts/mcp_server.py`): rewrote descriptions and parameter docs for `generate_ideas`, `auto_fix_deck`, `render_thumbnail`, `pronunciation_dictionary` (the four tools rated B on Glama TDQS 0.1.1: 3.2–3.4/5). Descriptions now state side effects, LLM failure behavior, and dry-run defaults.
- **`generate_ideas` schema**: added `deepseek` to the `mode` enum; the code already accepted it.
- **README** (EN + RU): added the Glama card badge next to the existing score badge.
- Verified: `tests/test_mcp_schema_quality.py` 3/3 OK; full `unittest discover` 566/566 OK. TDQS re-score not yet run (requires a new Glama release).

## [1.4.0] - 2026-11-28

### Added / Changed (MCP schema quality, packaging, CI, audit hardening)
- **MCP server tool schemas & annotations** (`scripts/mcp_server.py`, `tests/test_mcp_schema_quality.py`): added parameter descriptions, integer bounds, and standard MCP `annotations` (`title`, `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) to all 16 tools; bumped server version to `1.4.0`.
- **Runtime packaging & Glama manifest** (`requirements.txt`, `glama.json`, `Dockerfile`, `.dockerignore`): added pinned core runtime `requirements.txt`, `glama.json` maintainer manifest, and reproducible non-root Python 3.12 + `ffmpeg` container image for `scripts/mcp_server.py`.
- **CI hygiene** (`.github/workflows/ci.yml`): upgraded `actions/checkout`, `actions/setup-node`, `actions/setup-python` to v7 (resolving Node 20 deprecation warnings) and added `npx eslint src` to the CI gate.
- **Cross-platform `run_cmd` without `shell=True`** (`scripts/build_deck.py`): resolves the executable via `shutil.which()` and invokes `subprocess.run(..., shell=False)`. Previously `subprocess.run(list, shell=True)` dropped all arguments on Linux/macOS and risked shell metacharacter interpretation. Covered by `tests/test_run_cmd.py`.
- **No silent exception swallow in console archive search** (`scripts/console_server.py`): optional LLM query translation now catches specific I/O/parse errors, logs a warning, and returns `translate_warning` instead of `except Exception: pass`.
- **TikTok credentials in Windows Credential Manager** (`scripts/credstore.py`, `scripts/tiktok_uploader.py`): `TIKTOK_KEY_NAMES` added; Credential Manager is the highest-priority source and token persistence target, with verified one-time `--migrate-secrets-file` / `--remove-secrets-file`. Covered by `tests/test_tiktok_credstore.py`.
- **Fail-closed deck revision without `facts.json`** (`scripts/plan_deck.py`): refuses revisions of decks containing repository-bound slides (`code_split`, `terminal`, `arch_flow`, `kpi`, `quote`, `screen_split`) when `facts.json` is missing. Covered by `tests/test_plan_revision_refusal.py`.

### Changed (publish gate, pending state, LinkedIn copy, aspect guard)
- **Media QA is bound to the exact file** (`scripts/media_qa.py`): every QA report now records the MP4's `sha256` and byte size. `qa_binding_error()` refuses an upload when the report is missing, unreadable, has no hash (reports written before this change), describes a different size or hash, or has a hard failure. The TikTok uploader runs this gate before any token or network call, dry runs included. Covered by `tests/test_media_qa_binding.py`.
- **Re-QA needed for existing masters**: the Russian and English Director's Cut MP4s on disk were QA'd before this change, so the gate refuses them until media QA is run again on the same file (or the master is rebuilt).
- **Audited verification** (`scripts/tiktok_uploader.py`): every status check appends a row (`verification`, `status_check`, `recheck`) to `work/tiktok_publish_audit.jsonl` with the TikTok status, verified flag and poll count. Upload rows gained `event: "upload"`; older rows without the field count as uploads.
- **PENDING state for accepted-but-unconfirmed uploads**: an upload TikTok accepted but has not finished processing exits with code 3 (`EXIT_PENDING`), not 1. The console shows it as `pending`, not `error`. `--list-pending` and `--recheck-pending` re-query uploads the audit log has not settled; the console has a "Проверить ожидающие TikTok" button that runs the recheck as a job. Covered by `tests/test_tiktok_pending.py`.
- **LinkedIn copy in every publish pack** (`scripts/linkedin_copy.py`, `scripts/publish_pack.py`): `out/<slug>_linkedin.md` holds a post and a first comment, with their lengths checked against 3,000 and 1,250 characters. Over-limit text is flagged, not truncated. QA facts appear only for a report that passed. The copy is English and generic: it has no slug or brand fallback for the headline and no repository link unless the deck's last slide has a `url`. Covered by `tests/test_linkedin_copy.py`.
- **Aspect change needs confirmation** (`scripts/console_server.py`, `scripts/console_ui.html`): `/api/save-deck` refuses a changed `aspect` unless `confirm_aspect_change` is true, before writing anything. The console asks for confirmation before sending a changed format. Covered by `tests/test_console_aspect_guard.py`.
- **Publish-gate smoke** (`scripts/smoke_publish_gate.py`): real ffmpeg, a 4-second synthetic MP4, no TTS, Remotion or network. It checks QA pass, binding, the TikTok gate, refusal after a one-byte change, and the LinkedIn file. Run as `tests/test_smoke_publish_gate.py`. This is not a full render and does not replace a real master build.
- **Not done in this change**: the pacing feature is still not enabled by any deck (enabling it changes approved voices and needs a measured TTS run). The 16:9 end cards are rendered by scripts outside this repository and are not on the shared visual tokens.

### Changed (pipeline hardening: media QA, encode, pacing, publish verification)
- **Media QA video gates** (`scripts/media_qa.py`): black spans longer than 0.6 s inside a film fail (`no_black_frames`, hard), frozen pictures over 6 s warn (`no_long_freeze`, soft), and pixel format, bitrate ceiling (16 Mbps) and frame rate (30 fps) are hard gates. The ffmpeg used must provide `blackdetect` and `freezedetect`; otherwise QA fails closed. Covered by `tests/test_media_qa_video.py`.
- **Cinema coverage check** (`scripts/deck_doctor.py`): a `loop=false` cinema slide whose shots end before the slide ends is flagged. It is a **warning** because it works on word-count estimates, which run 2-5 s above real narration. Real black tails are caught by the rendered-output gate above. `playback_rate` is now honoured for single-`src` clips.
- **Broadcast encode in the pipeline** (`scripts/broadcast_encode.py`): every render (master and draft) is re-encoded to H.264 High@4.1, yuv420p, BT.709, maxrate 12M, GOP 60, 30 fps, faststart, with audio copied, before loudness and QA. Vertical teasers use the same module with maxrate 10M. Verified on a real 16:9 render: yuvj420p to yuv420p, 5.07 to 3.86 Mbps, no black or freeze. Fractional `playback_rate` values get a doctor warning (`fractional_rate_warnings`).
- **Source decks are no longer written by validation** (`scripts/build_deck.py`): `validate_deck` is pure. The build pipeline uses `prepare_deck`, which annotates a copy (`kind`, `clip_duration_sec`) that goes only into the resolved deck. Previously validation put these fields into the source deck through the console save path. Covered by `tests/test_deck_pure_validation.py`.
- **Automatic pacing** (`scripts/pacing.py`, `scripts/build_deck.py`): a deck may set `"pacing": {"target_wpm": N, "tolerance": 0.04, "min_rate_pct": 70, "max_rate_pct": 110}`. Each plain single-speaker slide is measured and re-synthesized at most twice, with the rate clamped. The rate used and the measured wpm are written per slide to the resolved deck. Slides with `voice_ssml` keep their own rate and are reported. Podcast mode is not paced. No deck opts in yet. Covered by `tests/test_pacing.py` (fake synthesizer, no real TTS).
- **TikTok publish verification** (`scripts/tiktok_uploader.py`): after an upload the publish status is polled (`/v2/post/publish/status/fetch/`) until `SEND_TO_USER_INBOX` or `PUBLISH_COMPLETE`. `FAILED` is reported with its reason. A timeout or unknown state is **not** reported as verified. New CLI: `--check-publish <publish_id>`, `--verify-wait-sec`. Covered by `tests/test_tiktok_publish_status.py`. The live status endpoint was not called in this change.
- **Verified release publish** (`scripts/github_release_uploader.py`): a SHA-256 manifest (`<stem>_release_manifest.json`) is written and uploaded with the assets. Same-named assets are refused unless `--replace` is given (which alone enables `--clobber`). After upload, the release is queried and every local file must be present with the same size. Covered by `tests/test_release_publish.py` with a scripted `gh`. Not run against a live release in this change.
- **Shared visual tokens** (`scripts/visual_tokens.py`): TikTok outro cards take background, text, muted text, panel and font stacks from one module that mirrors `THEMES.neon_cyber`. Drift from `src/themes.ts` fails `tests/test_visual_tokens.py`. Outro panels move to the theme card colour (alpha 0.72 instead of 0.86), so re-rendered outros will look slightly different. The 16:9 end cards are still rendered by scripts outside this repo and are not yet on these tokens.
- **Console refusals drain the request body** (`scripts/console_server.py`): the 403 guard (Host, Origin, Sec-Fetch-Site) reads the unread body before replying and closes the connection. Previously Windows could reset the socket and the client saw `ConnectionAbortedError` instead of the 403, which made `tests/test_console_dashboard.py::test_cross_site_and_dns_rebinding_requests_refused` flaky under load. Six isolated runs and two full-suite runs (374 passed) were green after the change.

### Added
- **Interactive Studio — Iteration 1 (HTML5 Drag-and-Drop, Asset Inspector, Free Archive Search & Idea Engine Web Search)** (`scripts/asset_store.py`, `scripts/web_search.py`, `scripts/idea_engine.py`, `scripts/publish_pack.py`, `scripts/console_server.py`, `scripts/console_ui.html`):
  - **Drag-and-Drop & Asset Store**: slide cards (`cinema_clip`, `broll_cinematic`, `screenshot`) have native HTML5 drop zones accepting local Windows files (binary upload up to 100 MB into gitignored `public/uploads/<slug>/`), `https://` links, and draggable cards from the built-in archive search. Magic-byte + PIL/ffprobe validation, smart binding (`cinema.src` for video, `cinema.shots` for image on `cinema_clip`, `broll.image` on `broll_cinematic`), per-deck `work/<slug>/assets_meta.json` automatically read by `publish_pack.py` for CC BY / BY-SA credits.
  - **Asset Inspector & Free Archive Search**: inspect resolution/size/format/license, edit attribution metadata inline, and search Wikimedia / NASA / Openverse right inside the console and drag results onto slides.
  - **Promoted Director Presets**: preset selector (`cinema_cosmos`, `fast_shorts`, `documentary`, `news_flash`, `tech_pitch`) moved to the top bar of the Editor tab.
  - **Idea Engine `--web-search`**: optional flag in `scripts/idea_engine.py` and checkbox in the console using `SERPER_API_KEY` or `BRAVE_API_KEY` (fail-closed when no key is set or in template mode). Covered by `tests/test_web_search.py` (5 tests) and `tests/test_console_dnd.py` (3 tests).
- **Interactive Studio — Iteration 2 (Timeline & 3D Studio)** (`scripts/studio_3d.py`, `scripts/console_server.py`, `scripts/console_ui.html`, `tests/test_timeline_and_3d.py`):
  - **Timeline**: horizontal draggable slide strip in Tab 02 (`POST /api/slides/reorder`, fail-closed exact permutation check) with aligned real voice WAV amplitude waveform bars and inline ▶ audio audition (`GET /voice/<slug>/<sid>.wav`).
  - **3D Studio (`05 · 3D Studio`)**: Image-to-3D backend (`TRIPO_API_KEY` / `FAL_KEY`, fail-closed 503 when unconfigured), offline `.glb` drag-and-drop upload (`public/models3d/`, gitignored, 50 MB cap, `glTF` magic-byte check), and interactive Three.js + `OrbitControls` + `GLTFLoader` viewport. Covered by `tests/test_timeline_and_3d.py` (4 tests).
- **Visual credits in the publish pack** (`scripts/publish_pack.py`): `out/<slug>_post_copy.md` gets a "Источники визуалов" / "Visual credits" section listing every assigned visual under CC BY or CC BY-SA (creator, title, licence, licence URL, source page), read from `work/visual_sources/<slug>/plan.json`. CC0 and PDM need no credit and are not listed. Covered by `tests/test_publish_credits.py` (3 offline tests).

### Added
- **CI and dependency hygiene**: `requirements-dev.txt` pins the test dependencies (numpy, scipy, httpx, playwright, pillow, ruff). Previously CI installed no Pillow, so `test_console_dnd`, `test_timeline_and_3d` and `test_visual_sourcing` failed to import on every push to `main`. CI now installs from the pinned file and runs `ruff check --select F` (undefined names, unused imports). Verified in a clean virtualenv built from the pinned file: 324 tests OK.
- **`scripts/console_click_audit.py`**: clicks every visible button and checkbox in every console tab once. Requests to `/api/` are intercepted and mocked, so nothing is published or written. Each control is reported as `api` (sent a request), `ui-only`, `failed` or `skipped` with a reason. Verified: `RESULT: PASS`, 0 failed, 0 5xx. Controls that call external services (arc search) are reported as skipped, not as passing.
- **`scripts/glb_viewer_check.py`**: live check of the 3D Studio viewport. Uploads a real glTF 2.0 triangle, loads it in Three.js and checks the success status and absence of page errors. Verified: `RESULT: PASS`.
- **`scripts/backup_user_data.ps1`**: copies `decks/`, `work/` (licence and attribution records, storyboard approvals), `public/uploads/` and `public/models3d/` to a timestamped folder outside the repo. `secrets/` and `.env` are never copied. Verified on a temporary destination.
- **`DISCLAIMER.md`**: software is provided AS IS (MIT); the user is responsible for content, third-party asset rights, API keys and platform rules; forks and contributions terms. Linked from README and `CONTRIBUTING.md`. `LICENSE` text is unchanged.
- **TikTok licence gate** (`scripts/asset_store.py`, `scripts/console_server.py`): `/api/tiktok/upload` refuses (409, `unlicensed` list) when a deck uses an uploaded asset whose licence is `unknown` or empty. Only files with a metadata record are checked; hand-placed files under `public/` are not. Covered by `test_tiktok_blocked_until_uploaded_asset_has_licence`.

### Security
- **Console CSRF / DNS-rebinding guard** (`scripts/console_server.py`): every request must carry `Host: 127.0.0.1:<port>` or `localhost:<port>`; POSTs with a foreign `Origin` (including `null`) or `Sec-Fetch-Site: cross-site` are refused with 403. Previously any open web page could send a "simple" `text/plain` POST (no CORS preflight) that the server parsed as JSON — enough to overwrite decks, start renders or trigger `/api/tiktok/upload`. Covered by `tests/test_console_dashboard.py::test_cross_site_and_dns_rebinding_requests_refused`.
- **Fal.ai key leak guard** (`scripts/studio_3d.py`): `status_url` / `response_url` from the queue response receive the `Authorization` header, so they must start with `https://queue.fal.run/`; anything else is refused before a request is sent. Covered by `test_fal_queue_urls_outside_fal_host_are_refused`.
- **https-only after redirects** (`scripts/asset_store.py`, `scripts/studio_3d.py`): URL downloads now check the final URL after redirects, not only the initial one.

### Fixed
- **Corrupt `assets_meta.json` no longer wipes attribution** (`scripts/asset_store.py`): a malformed file used to load as `{}`, and the next upload or metadata save overwrote it, silently dropping CC BY credits for every other asset. It now raises `AssetStoreError` (HTTP 400) and leaves the file untouched; a malformed visual plan likewise raises instead of hiding licence info. Inspector shows ffprobe/PIL failures (`probe_error`) instead of silent `0×0`. Covered by `test_corrupt_assets_meta_refuses_instead_of_overwriting`.
- **Studio buttons silent without a deck** (`scripts/console_ui.html`): Советчик, Авто-исправить, Обложка, Short, Media QA, Video Pack, Feedback and Save returned without any message when no deck was selected. They now state what is missing (`requireSlug`). Verified in a browser with no deck selected.
- **QA LUFS shown as "?"** (`scripts/console_server.py`, `scripts/console_ui.html`): the console read top-level `lufs`, but `media_qa` writes `audio.integrated_lufs` / `audio.true_peak_dbtp`; fixed in the file panel and the Media QA button.
- **Web search toggle** (`scripts/console_ui.html`): disabled in "offline templates" mode, where the server refuses web search.
- **Provider keys without relaunch** (`scripts/console_server.py`): `SERPER_API_KEY`, `BRAVE_API_KEY`, `TRIPO_API_KEY`, `FAL_KEY` are refreshed from the Windows User environment like `DUP_LLM_*`, so a newly set key works after a page reload.
- **Console dashboard reliability & gates** (`scripts/console_server.py`, `scripts/console_ui.html`, `tests/test_console_dashboard.py`):
  - Fixed a `TypeError` crash on `/api/video-pack/build` (`JOBS.start` argument mismatch) and added upfront fail-closed storyboard gate check (409 when unapproved).
  - Fixed `/api/save-deck` overwriting `deck.music.file` and custom `volume` (and extra `background` fields) when saving edits.
  - Gated `/api/tiktok/upload` fail-closed (409) for deck-backed MP4s unless the storyboard is approved for the current deck (merged MP4s without a deck remain uploadable).
  - Exposed full Publish Pack exports (`_post_copy.md`, `_chapters.txt`, `_visual_credits.txt`, `_cover.png`, `_qa.json`, `_draft.mp4`) + one-click post copy, Media QA, Short 9:16 cutdown, and Save-Only buttons in the UI; fixed undefined `--bg2`, dimmed disabled buttons, and added status chip tooltips. Verified with `tests/test_console_dashboard.py` (6 tests) and Playwright `scripts/console_ui_check.py` (`RESULT: PASS`, 0 page errors).
- **`@remotion/media` engine warning** (`src/composition/sceneVideo.tsx`): `objectFit` is passed as a prop instead of `style.objectFit`, which logged a warning per tab. Verified with `verify_stage5_sfx_split.ps1 -Live`: no warning, media-engine draft passes Media QA.
- **Off-topic visual in the Big Bang film** (`work/visual_sources/bolshoy-vzryv-kak-iz-odnoy-tochki-voznikla-vselenn-1min/plan.json`, scene `a1s01`): a Kingdom Hearts game map matched the word "Universe" and was replaced with the public-domain painting "Big bang" (PDM, no credit needed).

- **Storyboard approval gate (Stage 4)** (`scripts/storyboard_gate.py`, `scripts/build_deck.py`, `scripts/console_server.py`, `scripts/console_ui.html`): drafts record the deck and draft hashes; the console builds one frame per slide, shows the visual licence and source, and enables "master MP4" only after a human approves. Any deck edit or new draft invalidates the approval. Generation, feedback, "save edits" and Video Pack now build drafts or pass `--require-storyboard`. Covered by `tests/test_storyboard_gate.py` (17 offline tests) and `scripts/verify_stage4_storyboard.ps1 -Live` (real draft render, gate refusals, console HTTP probes, approval invalidation).
- **Named SFX library (Stage 5, part 1)** (`scripts/sfx_library.py`, `scripts/build_deck.py`): slide cues may use `name` (`whoosh`, `pop`, `impact`, `tick`, `riser`, `ding`) instead of `src`; effects are synthesized deterministically into `public/sfx/library/` and resolved before validation. Covered by `tests/test_sfx_library.py` (11 offline tests).
- **`@remotion/media` as an opt-in cinema video engine (Stage 5, part 3)** (`scripts/build_deck.py`, `src/composition/sceneVideo.tsx`, `src/UniversalSlides.tsx`, `src/types.ts`): new optional deck field `media_engine` (`"offthread"` default, or `"media"`). The cinema clip shots use a `SceneVideo` wrapper; the default path renders the same bytes as before (6 reference frames SHA256-identical). `"media"` sets `disallowFallbackToOffthreadVideo`, so it cannot fall back silently. A/B on the same deck: the engines are not bit-identical (PSNR 20–26 dB, fine texture differences; same scene and layout). Covered by `tests/test_media_engine.py` and `scripts/verify_stage5_sfx_split.ps1 -Live`. `@remotion/three` is deferred (needs a WebGL render check).
- **Split `src/Composition.tsx` (Stage 5, part 2)** into `src/composition/` (`deckContext.ts`, `cosmicBackdrop.tsx`, `aurora3d.tsx`, `primitives.tsx`, `slides3d.tsx`, `captions.tsx`, `stockBackdrop.tsx`). The entry file is now 246 lines. Verified as a pure refactor: six reference frames are byte-identical (SHA256) before and after, and `tsc --noEmit` passes. Covered by `scripts/verify_stage5_sfx_split.ps1`.
- **`cinema_clip` v2 cinematic scene engine** (`scripts/build_deck.py`, `src/UniversalSlides.tsx`, `src/Composition.tsx`, `src/types.ts`): full-screen single clip or multi-shot sequence (`cinema.shots[1..8]`, mixing video clips and Ken Burns still images), zero-dip dissolve crossfades between shots and on loops (`crossfade_frames`), trim (`start_sec`/`end_sec`), slow-mo/speed (`playback_rate`), optional auto-ducked native clip audio (`audio_volume`, fail-closed if clip has no audio track), color grading (`grade`), and 2.39:1 `letterbox` bars.
- **Per-slide SFX cues (`slide.sfx[]`)** (`scripts/build_deck.py`, `src/Composition.tsx`, `src/types.ts`): timed audio cues under `public/` on any slide type, auto-ducked under speech, validated fail-closed.
- **H.264 `--crf` quality control & fast `--draft` preview mode** (`scripts/build_deck.py`, `scripts/media_qa.py`, `scripts/deck_doctor.py`, `scripts/console_server.py`): default master `--crf 20` (reduces 1080p MP4 bloat), `--draft` renders `0.5×` preview to `out/<slug>_draft.mp4` + `out/<slug>_draft_qa.json` (`"draft": true`) without touching master MP4. Covered by `tests/test_cinema_clip.py` (18 tests).
- **`deepseek` LLM mode in the Idea Engine** (`scripts/idea_engine.py`): `--mode deepseek` (key `DEEPSEEK_API_KEY` or `DUP_LLM_API_KEY`, model `DEEPSEEK_MODEL`/`DUP_LLM_MODEL`, default `deepseek-chat`, base `https://api.deepseek.com/v1`, `max_tokens: 8192`). `--mode cloud` picks DeepSeek when only `DEEPSEEK_API_KEY` is set. Covered by `tests/test_deepseek_mode.py` (8 mocked tests) and live-verified against `api.deepseek.com/v1` (`count=3` → 3/3 validated decks).

- **Director Script engine (`scripts/director_script.py`)**: turns a topic into a 1–10 minute multi-act script with a per-act scene plan (≤150 s per act, ≤4 acts, ≤14 scenes per act), validated timing (±15 % of requested length), speech rate (≤3.0 words/sec), language (ru/en, script-language match), visual types (`cinema_clip`, `broll_cinematic`, `stat_burst`, `kpi`), and stock queries (latin only). Output is a `build_deck` deck plus a script JSON with `fact_status: "unverified_llm_output"`. Schema errors are repaired by feeding the error back to DeepSeek (max 4 attempts per act); transport errors (HTTP, network, missing key, truncated output) are never retried. Quote slides are not allowed for LLM output (no unverifiable attributions). Covered by `tests/test_director_script.py` (33 offline tests) and `scripts/verify_stage2_director.ps1` (`-Live` runs one real 1-min DeepSeek call into `work/`).
- **Visual sourcing layer from free archives (Stage 3)** (`scripts/archive_sources.py`, `scripts/visual_sourcing.py`): per-scene search across four keyless public archives: **NASA Images**, **Wikimedia Commons**, **Internet Archive** and **Openverse** (general photos, not only space). Licence gate is fail-closed: only CC0, Public Domain Mark, CC BY, CC BY-SA and NASA media pass; NC, ND, unknown or missing licences are rejected, including a server-side `NOT licenseurl:(*-nc*)` filter on Internet Archive. Relevance is lexical and needs the query to match the title or keywords (description-only matches are not enough). Downloads are https-only, size-capped, magic-byte checked and probed (Pillow for images, ffprobe for video) before they are placed in `public/visual/<slug>/`. `apply` wires assets into `cinema.src` (`cinema_clip`) and `broll.image` (`broll_cinematic`) and validates the result with `check_assets=True`. A `cinema_clip` without media fails closed even with `--allow-missing`. Credits are written to `out/<slug>_visual_credits.txt`. Covered by `tests/test_visual_sourcing.py` (44 offline tests) and `scripts/verify_stage3_visuals.ps1`.
- **`min_duration_sec` slide field** (`scripts/build_deck.py`, optional, 1..120): a slide keeps at least this length even if its narration is shorter. The director sets it to each scene's `target_sec`.

### Changed (director, Stage 3 follow-up)
- Director narration bounds are now enforced in both directions: 1.8 to 3.3 words/sec (dead air below, too fast above). The repair message states the exact word range to write. Before this change a requested 1-minute script rendered at 31 s because the renderer sized slides from narration only.

### Changed
- `public/cinema/` is git-ignored: the AI clips are large binaries and must be regenerated per machine; decks that reference them fail closed when they are missing.
- **Canonical studio demo is `decks/studio-universal-demo-v2.json`** (slug `studio-universal-demo-v2`): 7 slides with `outro_3d` CTA, chart slides separated, portrait chart/versus layout fixed.
- **`decks/studio-universal-demo.json` is restored to the v1.3.0 snapshot** (6 slides, no outro) so that the existing `studio-universal-demo*` MP4s still match their source deck. It is superseded and kept only for reproducibility.

### Fixed
- `make_cutdown` now fails closed on two adjacent `chart_story` slides in a 9:16 short: the second chart is replaced by a non-chart slide from the same deck, or the build raises.
- Portrait (9:16) `chart_story` bar/line/donut and `versus_split` cards fill the canvas instead of letterboxing.

## [1.3.0] — 2026-11-26

### Fixed
- **Console video-pack build no longer overwrites MP4s implicitly** (`scripts/console_server.py`): `POST /api/video-pack/build` passes `--overwrite` only on explicit `overwrite: true`; otherwise an existing MP4 fails closed.
- **Docs & counts synced:** `docs/DECK_SCHEMA.md` documents the 4 universal slide types, `director_preset`, and voice `mode: "podcast"` (the `duo` value was never a real build mode); test count corrected to 157.

### Added (Universal Studio Roadmap A–D)
- **Phase A — Built-in Idea Engine (`scripts/idea_engine.py`, `console_server.py`, `console_ui.html`, `mcp_server.py`):** 7 video genres (`tech_explainer`, `versus_battle`, `short_60s`, `news_digest`, `investor_pitch`, `case_study`, `tutorial`), honest offline template mode vs fail-closed Ollama/Cloud LLM mode, and 1-click conversion into validated `decks/<slug>.json`.
- **Phase B — 4 Universal Slide Templates (`src/UniversalSlides.tsx`, `src/types.ts`, `scripts/build_deck.py`):** `versus_split` (A vs B 3D comparison + verdict), `chart_story` (`bar` / `line` / `donut`), `stat_burst` (high-impact hook slide), and `broll_cinematic` (Ken Burns full-bleed storytelling) — total **18 slide types**.
- **Phase C — Director Presets, Thumbnail Studio & Duo Speaker Indicator:**
  - `scripts/director_presets.py` (`cinema_cosmos`, `fast_shorts`, `documentary`, `news_flash`, `tech_pitch`).
  - `scripts/thumbnail_studio.py` + Remotion `DupThumbnail` (`src/Thumbnail.tsx`, `1280×720`).
  - Upgraded two-voice active-speaker badge (`HOST` / `EXPERT`) in `src/Composition.tsx`, shared by `karaoke`, `bold` and `box` caption styles (`DuoSpeakerChip`).
- **Studio finalize (`c5c9f6c`):**
  - `auto_fix_deck()` in `scripts/idea_engine.py`: deterministic safe fixes (9:16 `box` → `bold` captions, `fast_shorts` default preset, missing `outro_3d`), validated fail-closed. Exposed as `POST /api/critique/autofix`, the «Авто-исправить дек» button, and the MCP tool `auto_fix_deck`.
  - Two-voice recommendation now uses the real `podcast` mode (was the non-existent `duo` mode in the advisor output).
  - `scripts/build_deck.py` resolves `director_preset` from the CLI (`resolve_director_preset`, explicit keys win).
  - `scripts/video_pack.py` applies `fast_shorts` to the 9:16 Short; console `POST /api/video-pack/build` + «Собрать Video Pack» button.
  - `decks/studio-universal-demo.json` gained `s5` (`chart_story` line) and `s6` (`chart_story` donut); both visually verified as stills.
- **Docs:** `docs/DECK_SCHEMA.md` documents the 4 universal slide types, `director_preset`, and `voice.mode` `podcast` (the `duo` value was never a real build mode).
- **Phase D — Multi-Format Video Pack (`scripts/video_pack.py` + MCP `plan_video_pack` / `render_thumbnail`):** builds coordinated 16:9 + 9:16 Short + optional translation + 1280×720 cover + unified fail-closed `out/<slug>_pack_manifest.json`.
- **Tests:** `tests/test_idea_engine.py`, `tests/test_universal_slides.py`, `tests/test_director_thumb_pack.py` (**157 total tests passing**).

## [1.2.0] — 2026-11-25

### Added
- **Cosmic `quantum_ledger` theme (`src/CosmosBackdrop.tsx`, `src/themes.ts`, `scripts/theme_catalog.py`):**
  - Deep concave 3D cosmic tunnel with converging meridians, concentric depth rings, multi-tone flank nebulae, and 22 animated transaction light beams (cyan/emerald/gold/violet flowing inward; red invalid packets deflecting with shockwave rings at the outer fail-closed perimeter).
  - Inflated/beveled 3D shelves, concave column angling (`rotateY`), and floating detached typography/KPI numbers across story and core slides.
- **4 new visual storytelling slide types (`src/StorySlides.tsx`, `scripts/build_deck.py`, `src/types.ts`):**
  - `protocol_cosmos` — central rotating holographic crypto reactor (`DUP CORE`), 6 angled 3D stations, Bezier optical conduits with traveling light packets, and animated red fail-closed shield deflection.
  - `ledger_layers` — 3D isometric layer stack (3–6 layers) with per-layer highlight and localized `GUARANTEE:` / `ГАРАНТИЯ:` banner.
  - `tx_journey` — animated transaction lifecycle with golden Merkle tree folding, `prev_hash` block chaining, and atomic green `SEALED ✓` / `ROCKSDB COMMITTED ✓` stamp.
  - `mesh_network` — 3–4 node P2P mesh topology with live block propagation pulses, consistency probes, and recovery/fail-closed cards.
- **New DUP Protocol showcase decks:**
  - `decks/dup-protocol-cosmos.json` (RU, 10 scenes, `quantum_ledger`, Edge Neural `dmitry`, `229.42s`, Media QA PASS `-16.0 LUFS`).
  - `decks/dup-protocol-cosmos-en.json` (EN, 10 scenes, `quantum_ledger`, Kokoro `am_michael` + `faster-whisper` ASR 88–100% word alignment, `245.50s`, Media QA PASS `-16.06 LUFS`).
  - `decks/dup-protocol-story.json` (RU mini-film, `213.8s`, Media QA PASS `-16.02 LUFS`).
- **Repository & documentation suite:** `CHANGELOG.md`, `CITATION.cff`, `SECURITY.md`, `CONTRIBUTING.md`, `docs/ARCHITECTURE.md`, `docs/DECK_SCHEMA.md`, `.github/REPO_PROFILE.md`, and GitHub Issue/PR templates.
- **Tests:** `tests/test_story_slides.py` covering positive and fail-closed validation for all 4 new story slide types (137 total unit tests passing).

### Changed
- `decks/dup-protocol.json`: updated `screen_split` to use all 5 full-resolution (`2560×1528`) local Ops Console screenshots.
- `package.json`: updated package metadata (`dup-presenter`, `1.2.0`, repository/homepage/keywords).

## [1.1.0] — 2026-11-25

### Added
- **Caption styles (`caption_style`):** `box` (default), `karaoke` (word-level highlight), and `bold` (shadowed vertical-video captions).
- **Real word-level caption timing:**
  - Russian Edge TTS `WordBoundary` token alignment with fail-closed fallback and explicit match-percentage logging.
  - English local `faster-whisper` (`base.en`) ASR word timing for Kokoro / Silero EN voices.
- **Markdown deck importer (`scripts/md_deck.py`):** fail-closed conversion from Markdown to JSON for `hero_3d`, `outro_3d`, `kpi`, and `timeline`, plus `/api/import-md` in the web console.
- **New slide types:** `quote` (single statement with attribution, strict planner rules) and `ui_recording` (Playwright UI scenario recordings with auto-zoom via `scripts/record_ui.py` and `ffprobe` duration sizing in `deck_doctor.py`).
- **Web console upgrades (`scripts/console_server.py`, `scripts/console_ui_check.py`):** caption style selector, Markdown import UI, and live Chromium UI smoke verification.

### Fixed
- 3D cube faces (`backfaceVisibility: "hidden"`) so rear cube labels no longer bleed mirrored through front faces.
- `deck_doctor.py` speech duration estimation calibrated per language from narration words rather than on-screen text, plus `check_assets` flag for CI runs on clean checkouts.

## [1.0.0] — 2026-11-25

### Added
- Core declarative pipeline: JSON deck validation (`build_deck.py`, `deck_doctor.py`), repository fact audit (`claim_audit.py`), neural TTS (`tts_engines.py`, `edge_engine.py`, `ru_speech.py`), STFT de-esser & dynamic music ducking (`audio_fx.py`), procedural SFX, Remotion 4 3D renderer (`src/Composition.tsx`), two-pass `-16 LUFS` broadcast mastering, fail-closed `Media QA Gate` (`media_qa.py`), and `Publish Pack` generator (`publish_pack.py`).
- Core slide templates: `hero_3d`, `code_split`, `screen_split`, `arch_flow`, `kpi`, `timeline`, `terminal`, `outro_3d`.
- Automation tools: local web console (`console_server.py`), stdio JSON-RPC 2.0 MCP server (`mcp_server.py`), 9:16 short cutdown (`make_cutdown.py`), RU↔EN deck translator (`translate_deck.py`), Playwright screenshotter (`capture_ui.py`), and GitHub Release / TikTok uploaders.
- First published showcase release: [`media-radar-showcase-v2`](https://github.com/Gruver87/dup-presenter/releases/tag/media-radar-showcase-v2).
