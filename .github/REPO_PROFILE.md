# GitHub Repository Profile

Apply metadata with:

```powershell
gh repo edit Gruver87/dup-presenter --description "DUP Presenter (DUP Labs) — Declarative 3D presentation engine: JSON/MD deck -> neural TTS + karaoke captions -> Remotion 4 3D slides -> -16 LUFS MP4 + Media QA Gate + MCP (45 tools)."
gh repo edit Gruver87/dup-presenter --homepage "https://github.com/Gruver87/dup-presenter#readme"
@(
  "dup-labs","remotion","video-generation","presentation","tts","kokoro","edge-tts",
  "silero","faster-whisper","karaoke-captions","ffmpeg","python","typescript","mcp",
  "fail-closed","playwright","glama"
) | ForEach-Object { gh repo edit Gruver87/dup-presenter --add-topic $_ }
```

## Profile Fields

| Field | Value |
|-------|-------|
| **Description** | DUP Presenter (DUP Labs) — Declarative 3D presentation engine: JSON/MD deck -> neural TTS + karaoke captions -> Remotion 4 3D slides -> -16 LUFS MP4 + Media QA Gate + MCP (45 tools). |
| **Homepage** | `https://github.com/Gruver87/dup-presenter#readme` |
| **Default branch** | `main` |
| **Latest software tag** | `v0.1.45` |
| **PyPI** | `dup-presenter==0.1.45` |
| **Showcase media releases** | `media-dup-labs-universe-director-cut` (+ EN) · `media-dup-protocol-cosmos` · `media-radar-showcase-v2` |
| **Docs hub** | `docs/README.md` · beginner `docs/GETTING_STARTED.md` |
| **MCP / Glama** | 45 tools · [glama.ai/mcp/servers/Gruver87/dup-presenter](https://glama.ai/mcp/servers/Gruver87/dup-presenter) |
| **CI** | `.github/workflows/ci.yml` (`tsc --noEmit`, `py_compile`, Python unit/gate tests; deps in `requirements-dev.txt`) |
| **Cite** | `CITATION.cff` |

## Honest Positioning

- **Is:** A reproducible, fail-closed 3D video presentation engine built on Remotion 4 + Python + FFmpeg, with neural TTS, word-level karaoke captions, local web console, MCP server (45 tools), and Media QA Gate.
- **Is not:** A hosted SaaS video editor, a replacement for checking Remotion's commercial license, or a substitute for verifying facts in target repositories (always pair with `claim_audit.py` and real disk artifacts).
- **Audiences:** [FOR_RECRUITERS.md](../docs/FOR_RECRUITERS.md) · [FOR_COMPANIES.md](../docs/FOR_COMPANIES.md)
