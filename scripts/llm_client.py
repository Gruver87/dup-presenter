"""Moved to dup_presenter/engine/llm_client.py; this alias keeps `import llm_client` working."""

from engine_bridge import alias

alias(__name__, "llm_client")
