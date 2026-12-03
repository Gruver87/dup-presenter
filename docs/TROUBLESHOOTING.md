# Troubleshooting (fail-closed)

Presenter refuses broken inputs instead of painting green. This page maps common refusals to fixes.

## Install / first_run

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| Want UI without local Node/Python | Host toolchain wall | `.\scripts\docker_console.ps1` or `docker pull ghcr.io/gruver87/dup-presenter:full` → http://127.0.0.1:8787 ([ONE_CLICK.md](ONE_CLICK.md)) |
| `docker pull` denied / not found | GHCR package private or not published yet | Make `ghcr.io/gruver87/dup-presenter` public; wait for `docker-publish` on the version tag; or `-Build` |
| `--bind 0.0.0.0` refused | Missing `--allow-lan` | Default is loopback; LAN bind only for Docker publish |
| Want MP4 without API keys | Cloud TTS/stock path | `.\scripts\first_run.ps1 -SkipNpm -OfflineDemo` (Privacy Lock) |
| `Node.js not found` | Node not on PATH | Install Node **22** LTS; reopen shell — or use Docker console |
| `Python not found` | Wrong interpreter | `py -3.12` or put Python 3.12+ on PATH — or use Docker console |
| `npm ci failed` | Network / lock drift | Retry; do not hand-edit `package-lock.json` casually |
| `deck_doctor` FAIL on demo | Truncated clone / dirty demo JSON | `git status`; restore `decks/studio-universal-demo-v2.json` |
| Render tools fail after `uvx` / wheel | Bundle has no Remotion/`public/` | Use git checkout or Docker `full` / `console` |

## Build / render

| Message / behaviour | Meaning | Fix |
|---------------------|---------|-----|
| `deck doctor refused to render` | Schema / assets / estimates failed | Run doctor via MCP or `python -c` + `deck_doctor.load_and_diagnose`; fix listed errors |
| Missing local screenshot / recording | Path under `public/` absent | Capture UI or point deck at an existing asset |
| Edge TTS / network errors with `--offline-only` | Privacy Lock blocks egress TTS | Expected — use Silero/Kokoro offline engines |
| Remotion / Chromium crash | Headless browser missing | Re-run `npm ci`; Docker `full` includes Chromium |
| `out/<slug>.mp4` exists, render refused | Overwrite guard | Pass overwrite flag / delete stale MP4 intentionally |

## Console

| Symptom | Fix |
|---------|-----|
| Page unreachable | Host: `http://127.0.0.1:8790/` · Docker: `http://127.0.0.1:8787/` — not open LAN by default |
| Foreign Host / CORS refusal | DNS-rebinding / cross-site POST protection — stay on loopback URL |
| Cinema oneshot 202 but “nothing happens” | Soft UI polls Live Log; check JobRunner; paid keys + budget |

## MCP

| Symptom | Fix |
|---------|-----|
| Confused `plan_video_pack` vs publish vs batch | Read [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md) — plan is read-only; publish writes `out/` text; batch writes `work/batch/` |
| `cinema_oneshot` cost / budget refuse | Daily credit ledger; set budget; APPROVE egress where required |
| Tool count ≠ 40 on Glama | Tip may be ahead of last Glama scan — compare `len(TOOLS)` locally |

## Media QA

| Symptom | Fix |
|---------|-----|
| QA FAIL on LUFS / True Peak | Rebuild with loudnorm path; do not ship without PASS if you claim broadcast −16 LUFS |
| Dead-air fail | Shorten silence / fix VO timings |

## Honesty

- Unit tests alone ≠ “production video ready”.  
- Never invent 48h soak or mainnet claims for Presenter.  
- Company / Privacy Lock: [FOR_COMPANIES.md](FOR_COMPANIES.md) · [SECURITY.md](../SECURITY.md).
