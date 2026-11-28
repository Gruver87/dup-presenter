FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# ffmpeg is used by the media QA and cutdown tools; without it those tools fail closed.
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg \
 && rm -rf /var/lib/apt/lists/*

# Runtime-only deps for scripts/mcp_server.py (versions pinned to requirements-dev.txt).
RUN pip install numpy==2.2.6 scipy==1.17.1

RUN useradd --create-home --uid 10001 mcp
WORKDIR /app
COPY scripts/ /app/scripts/
COPY decks/ /app/decks/
USER mcp

# MCP over stdio (JSON-RPC 2.0, newline-delimited).
ENTRYPOINT ["python", "/app/scripts/mcp_server.py"]
