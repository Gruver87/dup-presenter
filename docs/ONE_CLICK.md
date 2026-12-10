# One-click first run

**Goal:** see the console or a demo MP4 with the shortest honest path.  
No `.exe`, no silent cloud, no disabled egress.

## A) Windows host (recommended if Node+Python already installed)

```powershell
git clone https://github.com/Gruver87/dup-presenter.git
cd dup-presenter
.\scripts\first_run.ps1
```

Flags:

| Flag | Effect |
|------|--------|
| `-SkipNpm` | Skip `npm ci` (Node deps already installed) |
| `-WithTts` | Also `pip install -r requirements-tts.txt` |
| `-OpenConsole` | After smoke OK, start `console_server.py --open` |
| `-OfflineDemo` | Render `windows-quickstart` with `--offline-only` (no cloud keys, **no stock music file**) |

Script: [`scripts/first_run.ps1`](../scripts/first_run.ps1).

Offline demo only (after a successful first_run):

```powershell
.\scripts\first_run.ps1 -SkipNpm -OfflineDemo
```

Output: `out/windows-quickstart.mp4` (+ QA / captions). Re-runs pass `--overwrite` so a prior quickstart master is replaced intentionally.

Cinema flagship (`studio-universal-demo-v2`) is a **second step**: place the track named in that deck under `assets/music/` (gitignored), then:

```powershell
python scripts/build_deck.py decks/studio-universal-demo-v2.json --offline-only --render
```

See [GETTING_STARTED.md](GETTING_STARTED.md) § Cinema second step.

**Cinema Stage hosts** (stylized 3D Nova/Atlas — not photoreal SaaS avatars): after quickstart,

```powershell
python scripts/starter_actors.py
python scripts/build_deck.py decks/cinema-stage-demo.json --offline-only --render --overwrite
```

Full notes: [CINEMA_STAGE_HOSTS.md](CINEMA_STAGE_HOSTS.md).

## B) Prebuilt Docker images (GHCR) — no local Node/Python

Images: **`ghcr.io/gruver87/dup-presenter`**

| Tag | Meaning |
|-----|---------|
| `lite` / `lite-<version>` | MCP + doctor / QA tools (no Remotion) |
| `full` / `full-<version>` / `latest` | MCP + Remotion + Chromium (also used for console) |

Published by [`.github/workflows/docker-publish.yml`](../.github/workflows/docker-publish.yml) on `v*.*.*` tags (and manual `workflow_dispatch`). First publish after a release may lag until the workflow finishes; package visibility must be **public** for anonymous `docker pull`.

### Console UI (one-liner)

```bash
docker run --rm \
  -p 127.0.0.1:8787:8787 \
  -e DUP_CONSOLE_ALLOW_LAN=1 \
  -v "%CD%/decks:/app/decks" \
  -v "%CD%/out:/app/out" \
  -v "%CD%/work:/app/work" \
  -v "%CD%/public:/app/public" \
  --entrypoint python \
  ghcr.io/gruver87/dup-presenter:full \
  /app/scripts/console_server.py --port 8787 --bind 0.0.0.0 --allow-lan --no-auto-ollama
```

Then open **http://127.0.0.1:8787**.

Windows helper (pull + compose):

```powershell
.\scripts\docker_console.ps1
# force local rebuild: .\scripts\docker_console.ps1 -Build
```

### MCP stdio (one-liner)

```bash
docker run -i --rm ghcr.io/gruver87/dup-presenter:lite
docker run -i --rm ghcr.io/gruver87/dup-presenter:full
```

Honesty:

- Host publish is **`127.0.0.1:8787`** (loopback). In-container bind `0.0.0.0` only with `--allow-lan`.
- Default image ENTRYPOINT is MCP stdio — console needs `--entrypoint` / compose override.
- Cloud cinema / stock still need keys + egress APPROVE.
- `full` image is large (Node + Remotion + Chromium).

## C) Build from Dockerfile (contributors)

```bash
docker build --target lite -t dup-presenter:lite .
docker build --target full -t dup-presenter:full .
docker compose --profile console up --build
```

## D) PyPI / uvx (MCP without checkout)

```bash
uvx dup-presenter
```

Render tools still need a git checkout + Remotion or the `full` / console image.

## Local console (non-Docker)

```powershell
python scripts/console_server.py --open
# http://127.0.0.1:8790
```

## Related

- [GETTING_STARTED.md](GETTING_STARTED.md)  
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md)  
- [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md)
