# DUP Presenter MCP server, two image profiles (select with --target):
#
#   lite  Python only. Deck validation, critique, claim audit, slide edits, Media QA (ffprobe),
#         publish pack, ideas, pronunciation, resources and prompts. Render tools
#         (render_deck, preview_stills, render_thumbnail) return an error here: no Node toolchain.
#   full  lite + Node 22 + Remotion + headless Chromium. Everything, including renders.
#
# Both run as the non-root user `mcp` (uid 10001) over MCP stdio. Mount user media at runtime:
#   -v "$PWD/public:/app/public"     (writable: narration WAVs go to public/voice/; also screenshots, 3D assets)
#   -v "$PWD/assets:/app/assets:ro"  (music and other assets referenced by decks)
#   -v "$PWD/out:/app/out"           (renders, stills, publish packs)
#   -v "$PWD/models:/app/models:ro"  (full only: Kokoro-82M weights for English narration)
# Edge TTS (Russian narration in the default decks) needs outbound HTTPS to Microsoft.
#
#   docker build --target lite -t dup-presenter:lite .
#   docker build --target full -t dup-presenter:full .

ARG PY_BASE=python:3.12-slim-bookworm
ARG NODE_IMAGE=node:22-bookworm-slim

# Node source stage (only built for the full target). COPY --from cannot take a variable,
# so the image is named here as a stage.
FROM ${NODE_IMAGE} AS node

FROM ${PY_BASE} AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ffmpeg backs Media QA and the cutdown tools; without it those tools fail closed.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Same pins as requirements.txt (numpy, scipy, httpx, pillow, imageio-ffmpeg).
COPY requirements.txt /app/requirements.txt
RUN pip install -r /app/requirements.txt

RUN useradd --create-home --uid 10001 mcp

COPY scripts/ /app/scripts/
# Engine package: scripts/ shims (engine_bridge) import dup_presenter.engine.* from the tree
# next to scripts/; without this copy every aliased module fails with ModuleNotFoundError.
COPY dup_presenter/ /app/dup_presenter/
COPY docs/DECK_SCHEMA.md /app/docs/DECK_SCHEMA.md
COPY --chown=mcp:mcp decks/ /app/decks/
COPY --chown=mcp:mcp config/ /app/config/
RUN mkdir -p /app/out /app/work \
 && chown mcp:mcp /app/out /app/work

ENV HOME=/home/mcp
USER mcp

# MCP over stdio (JSON-RPC 2.0, newline-delimited).
ENTRYPOINT ["python", "/app/scripts/mcp_server.py"]


FROM base AS lite

ENV DUP_IMAGE_PROFILE=lite


FROM base AS full

ENV DUP_IMAGE_PROFILE=full \
    DUP_REMOTION_GL=swangle

USER root

# Headless Chromium shared libraries (Remotion's chrome-headless-shell is fetched below).
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ca-certificates fonts-liberation fonts-noto-color-emoji \
      libasound2 libatk-bridge2.0-0 libatk1.0-0 libcairo2 libcups2 libdrm2 libgbm1 \
      libnss3 libpango-1.0-0 libx11-xcb1 libxcomposite1 libxdamage1 libxfixes3 \
      libxkbcommon0 libxrandr2 libxshmfence1 \
 && rm -rf /var/lib/apt/lists/*

# Node 22 from the official image (same Debian release as the base, so glibc matches).
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -sf ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx

# Narration / caption engines (pinned). Model weights are mounted at runtime, not baked in.
COPY requirements-tts.txt /app/requirements-tts.txt
RUN pip install -r /app/requirements-tts.txt

# Install Node dependencies and fetch the browser as the runtime user, so node_modules/.remotion
# (where Remotion caches the browser) is writable by `mcp`.
RUN chown mcp:mcp /app
USER mcp
COPY --chown=mcp:mcp package.json package-lock.json /app/
RUN npm ci --no-audit --no-fund

COPY --chown=mcp:mcp remotion.config.ts tsconfig.json /app/
COPY --chown=mcp:mcp src/ /app/src/

# Download the headless browser Remotion uses for renders (needs network at build time).
RUN npx remotion browser ensure
