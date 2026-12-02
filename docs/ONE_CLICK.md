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
| `-OfflineDemo` | Render `studio-universal-demo-v2` with `--offline-only` (no cloud keys) |

Script: [`scripts/first_run.ps1`](../scripts/first_run.ps1).

Offline demo only (after a successful first_run):

```powershell
.\scripts\first_run.ps1 -SkipNpm -OfflineDemo
```

Output: `out/studio-universal-demo-v2.mp4` (+ QA / captions).

## B) Docker console (no local Python/Node for the UI)

Requires [Docker Desktop](https://www.docker.com/products/docker-desktop/). Builds the existing `full` image and publishes the console on **loopback only**.

```powershell
.\scripts\docker_console.ps1
```

Or:

```bash
docker compose --profile console up --build
```

Then open **http://127.0.0.1:8787**.

Honesty:

- Port map is `127.0.0.1:8787` (not `0.0.0.0` on the host).
- Inside the container the process binds `0.0.0.0` only with explicit `--allow-lan` / `DUP_CONSOLE_ALLOW_LAN=1`.
- Host/Origin guard still refuses foreign browser sites.
- Cloud cinema / stock still need keys + egress APPROVE — not invented by Compose.
- First build of `full` is large (Node + Remotion + Chromium).

Script: [`scripts/docker_console.ps1`](../scripts/docker_console.ps1) · Compose: [`docker-compose.yml`](../docker-compose.yml).

## C) MCP / images without the web UI

```bash
docker compose --profile lite up --build   # MCP tools, no Remotion
docker compose --profile full up --build   # MCP + render toolchain
```

```bash
uvx dup-presenter
```

`uvx` / wheel: MCP without checkout; **render tools** still need a git checkout + Remotion or the `full` / `console` image.

## Local console (non-Docker)

Default bind remains loopback:

```powershell
python scripts/console_server.py --open
# http://127.0.0.1:8790
```

Do **not** pass `--bind 0.0.0.0` on a laptop without understanding `--allow-lan` (Docker publish path only).

## Related

- [GETTING_STARTED.md](GETTING_STARTED.md)  
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md)  
- [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md)
