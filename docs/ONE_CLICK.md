# One-click first run

## Windows (recommended)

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

Script path: [`scripts/first_run.ps1`](../scripts/first_run.ps1).

After success, open the console (`python scripts/console_server.py --open`) → tab **06 · Help** for the checklist, or render:

```powershell
python scripts/build_deck.py decks/studio-universal-demo-v2.json --render
```

## Docker (existing Dockerfile targets)

No new engine — profiles reuse `Dockerfile` targets `lite` / `full`.

```bash
# Validate / MCP tools that do not need Remotion
docker build --target lite -t dup-presenter:lite .
docker run -i --rm dup-presenter:lite

# Full render toolchain (Node + Remotion + Chromium + TTS pins)
docker build --target full -t dup-presenter:full .
docker run -i --rm -v "%CD%/out:/app/out" -v "%CD%/decks:/app/decks" dup-presenter:full
```

Optional Compose (same targets):

```bash
docker compose --profile lite up --build
docker compose --profile full up --build
```

See [`docker-compose.yml`](../docker-compose.yml).

## PyPI / uvx (MCP without checkout)

```bash
uvx dup-presenter
# or: pip install dup-presenter && dup-presenter
```

Bundled home unpacks scripts/decks/config/skills. **Render tools** still need a git checkout + Node Remotion (`DUP_PRESENTER_HOME` must point at a real checkout) or the `full` image. See root README MCP section.

## Related

- [GETTING_STARTED.md](GETTING_STARTED.md)  
- [TROUBLESHOOTING.md](TROUBLESHOOTING.md)  
- [MCP_TOOL_MAP.md](MCP_TOOL_MAP.md)
