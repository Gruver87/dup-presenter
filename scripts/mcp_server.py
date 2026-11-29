"""Minimal zero-dependency stdio MCP Server (JSON-RPC 2.0) for DUP Presenter.

Allows AI coding agents (Cursor, Claude Desktop, etc.) to inspect decks, audit claims
against source repos, generate 9:16 Short cutdowns, check Media QA, and manage the
pronunciation dictionary directly via standard MCP tool calls.

Run over stdio:
    python scripts/mcp_server.py
"""

from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from typing import Callable

from build_deck import ALLOWED_TYPES, validate_deck  # noqa: E402
from claim_audit import audit_deck  # noqa: E402
from deck_doctor import load_and_diagnose  # noqa: E402
from idea_engine import auto_fix_deck, critique_deck, generate_ideas, write_idea_deck  # noqa: E402
from make_cutdown import build_short_cutdown  # noqa: E402
from mcp_tasks import (  # noqa: E402
    TaskManager,
    TaskNotFoundError,
    TaskStateError,
    make_progress_notification,
    valid_progress_token,
)
from media_qa import run_media_qa  # noqa: E402
from publish_pack import build_publish_pack  # noqa: E402
from ru_speech import get_latin_ru, load_pronunciation_overrides, save_pronunciation_overrides  # noqa: E402
from slide_edit import (  # noqa: E402
    SlideEditError,
    get_slide,
    insert_slide,
    load_deck_file,
    move_slide,
    remove_slide,
    resolve_deck_file,
    slide_ids,
    update_slide,
    write_deck_atomic,
)
from theme_catalog import THEME_CATALOG  # noqa: E402
from thumbnail_studio import build_thumbnail_props, render_thumbnail  # noqa: E402
from video_pack import plan_video_pack  # noqa: E402

PREVIEW_TIMEOUT_SEC = 900
DECKS_DIR = ROOT / "decks"
DECK_SCHEMA_DOC = ROOT / "docs" / "DECK_SCHEMA.md"
# Stills are inlined as downscaled PNG copies (the originals stay on disk) within these bounds.
MAX_PREVIEW_IMAGES = 8
PREVIEW_MAX_SIDE = 1280
MAX_PREVIEW_IMAGE_BYTES = 1_500_000

SERVER_INFO = {"name": "dup-presenter-mcp", "version": "0.1.10"}  # must equal package.json version (tests/test_version_alignment.py)
PROTOCOL_VERSION = "2025-11-25"
SUPPORTED_PROTOCOL_VERSIONS = (PROTOCOL_VERSION, "2024-11-05")
# Negotiated per session on `initialize`. outputSchema / structuredContent / tasks exist only in 2025-11-25.
_SESSION: dict[str, str] = {"protocol": PROTOCOL_VERSION}
TASKS = TaskManager()
_STDOUT_LOCK = threading.Lock()
_NOTIFY_SINK: Callable[[dict], None] | None = None


def _emit_notification(payload: dict) -> None:
    """Emit a JSON-RPC 2.0 server notification (progress or task status)."""
    if _NOTIFY_SINK is not None:
        _NOTIFY_SINK(payload)
        return
    with _STDOUT_LOCK:
        sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
        sys.stdout.flush()

RESOURCE_THEMES = "dup://catalog/themes"
RESOURCE_TEMPLATES = "dup://catalog/templates"
RESOURCE_DECK_SCHEMA = "dup://docs/deck-schema"
DECK_URI_PREFIX = "dup://decks/"
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_RESOURCE_NOT_FOUND = -32002

TOOLS = [
    {
        "name": "list_decks",
        "description": "Entry point for discovering deck files: lists decks/*.json with slug, file path, slide count, language and aspect ratio. Read-only and idempotent. Call it first to get the exact deck path that plan_video_pack, deck_doctor, critique_deck and render_deck expect. Returns {decks: [...]} where each item has file, slug, lang, aspect and slides (or error for an unreadable file).",
        "annotations": {
            "title": "List Decks",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "generate_ideas",
        "description": "Generate 1..7 structured video concepts for a topic (hook, genre, aspect ratio, theme, slide blueprint). Mode 'template' is offline and deterministic. Modes 'ollama', 'cloud' and 'deepseek' call an LLM and return an error if the backend or API key is missing (no silent fallback to templates). Read-only: writes nothing to disk. Returns {ok, source, topic, lang, ideas}. Use it for brainstorming from a topic; for an existing deck use critique_deck. Pass a returned idea object to idea_to_deck to create a deck.",
        "annotations": {
            "title": "Generate Video Ideas",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Topic, product name, or short brief"},
                "lang": {"type": "string", "enum": ["ru", "en"], "default": "ru", "description": "Target language for hooks and slide copy (ru or en)"},
                "genre": {"type": "string", "default": "all", "description": "Idea genre filter (e.g. all, versus_battle, deep_dive, product_launch)"},
                "count": {"type": "integer", "minimum": 1, "maximum": 7, "default": 5, "description": "Number of video concepts to generate (1..7)"},
                "mode": {"type": "string", "enum": ["template", "ollama", "cloud", "deepseek"], "default": "template", "description": "Generation backend: 'template' (offline), 'ollama' (local LLM), 'cloud' or 'deepseek' (remote LLM, needs API key). LLM modes fail with an error instead of falling back to templates."},
            },
            "required": ["topic"],
            "additionalProperties": False,
        },
    },
    {
        "name": "idea_to_deck",
        "description": "Save one idea object from generate_ideas as a validated deck JSON at decks/<slug>.json. Writes a file and refuses to overwrite an existing deck unless overwrite=true (IdeaDeckExistsError). Returns {ok, slug, path, slides}. Next steps: deck_doctor, then render_deck. Use this instead of hand-writing deck JSON.",
        "annotations": {
            "title": "Convert Idea to Deck",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "idea": {"type": "object", "description": "Idea object returned by generate_ideas"},
                "slug": {"type": "string", "default": "", "description": "Optional target deck slug (defaults to slug derived from idea title)"},
                "overwrite": {"type": "boolean", "default": False, "description": "Allow overwriting an existing decks/<slug>.json file when true"},
            },
            "required": ["idea"],
            "additionalProperties": False,
        },
    },
    {
        "name": "critique_deck",
        "description": "Run the Director Advisor on a deck JSON and return a score (0..100) plus concrete add, remove and upgrade suggestions for slides. Read-only; never modifies the deck. Use it for creative and structural quality. For technical render readiness use deck_doctor; to apply safe automatic fixes use auto_fix_deck.",
        "annotations": {
            "title": "Critique Deck",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Deck path (e.g. decks/dup-protocol-cosmos.json)"},
                "lang": {"type": "string", "default": "", "description": "Optional language override for feedback text (ru or en; defaults to deck language)"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "auto_fix_deck",
        "description": "Apply safe, deterministic Director Advisor fixes (9:16 bold captions, director_preset, missing outro_3d) to a deck. Dry-run by default: returns {ok, changes, critique, written} and leaves the file untouched; write=true saves the fixed deck in place. Only the three fix types listed here are applied. Run critique_deck first to see the suggestions, and deck_doctor before rendering.",
        "annotations": {
            "title": "Auto-Fix Deck",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Path to the deck JSON file to inspect or fix"},
                "write": {"type": "boolean", "default": False, "description": "When true, save the fixed deck back to the same deck file; when false (default), return the preview of changes without touching the file"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "plan_video_pack",
        "description": "Validate a deck and return a multi-format build plan: 16:9 main video, optional 9:16 Short, optional translation and a 1280x720 thumbnail. Read-only planning step: it renders nothing and writes nothing. Use it before render_deck or build_publish_pack to see what will be produced. For an actual render use render_deck.",
        "annotations": {
            "title": "Plan Video Pack",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Source deck path (e.g. decks/radar-pro.json)"},
                "include_short": {"type": "boolean", "default": True, "description": "Include a 9:16 vertical Short cutdown in the build plan"},
                "include_thumbnail": {"type": "boolean", "default": True, "description": "Include a 1280x720 PNG cover thumbnail step in the build plan"},
                "translate_to": {"type": "string", "enum": ["", "ru", "en"], "default": "", "description": "Optional secondary language translation (ru or en; empty to skip)"},
                "preset": {"type": "string", "default": "", "description": "Optional director preset name (e.g. cinema_cosmos, fast_shorts, tech_pitch)"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_thumbnail",
        "description": "Render a 1280x720 cover PNG with the Remotion DupThumbnail composition and write it to the out path. Returns {ok, out, bytes, props}; raises an error if Remotion fails or no file is produced. Title, subtitle, badge and theme come from the arguments; missing values default from deck when it is given. Requires the local Remotion/Node toolchain. Cover image only: use preview_stills for slide frames and render_deck for the video.",
        "annotations": {
            "title": "Render Thumbnail",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "default": "", "description": "Optional source deck JSON to derive default title, subtitle, and theme"},
                "title": {"type": "string", "default": "", "description": "Headline text displayed on the thumbnail (overrides deck title)"},
                "subtitle": {"type": "string", "default": "", "description": "Secondary line below the headline"},
                "accent_badge": {"type": "string", "default": "", "description": "Short corner badge text (e.g. '1080p · 60 FPS')"},
                "theme": {"type": "string", "default": "", "description": "Visual theme name (e.g. quantum_ledger, neon_cyber)"},
                "out": {"type": "string", "description": "Output PNG file path, preferably under out/ (e.g. out/cover.png)"},
            },
            "required": ["out"],
            "additionalProperties": False,
        },
    },
    {
        "name": "audit_deck_claims",
        "description": "Verify factual claims in a deck against a source repository: numeric values, code symbols, file:line citations and safety invariants. Read-only. Returns {ok, hard_ok, verified_hits, evidence_errors, safety_warnings, unverified_symbols, unverified_numbers}; ok is false when any claim is unverified, except runtime approximations. Use it before publishing a factual deck; critique_deck and deck_doctor do not check facts.",
        "annotations": {
            "title": "Audit Deck Claims",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Deck path (e.g. decks/radar-pro.json)"},
                "repo": {"type": "string", "description": "Absolute path to the source repository that the deck's claims refer to (e.g. C:/src/my-project)"},
            },
            "required": ["deck", "repo"],
            "additionalProperties": False,
        },
    },
    {
        "name": "make_short_cutdown",
        "description": "Build a validated 9:16 vertical Short (about 60 s) from a 16:9 deck: keeps at most max_slides slides, shortens text and adds no new claims. Dry-run by default: returns the Short deck; write=true saves it to decks/<slug>-short.json. Use it for Shorts only; the full video comes from render_deck.",
        "annotations": {
            "title": "Make Short Cutdown",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Source deck path (e.g. decks/radar-pro.json)"},
                "max_slides": {"type": "integer", "minimum": 1, "maximum": 12, "default": 4, "description": "Maximum number of slides to include in the vertical Short (1..12)"},
                "write": {"type": "boolean", "default": False, "description": "When true, save to decks/<slug>-short.json"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "run_media_qa",
        "description": "Run the fail-closed Media QA Gate on a rendered MP4: ffprobe format, video and audio checks, loudness (LUFS) and true peak, dead air, black and frozen frames. Read-only. Returns {ok, hard_fails, checks, sha256, width, height, duration_sec, audio, video}; ok is false when any hard check fails. A missing ffprobe or ffmpeg makes the call return an error (isError), not ok:false. Run it after render_deck finishes (poll render_status until finished).",
        "annotations": {
            "title": "Run Media QA Gate",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "mp4": {"type": "string", "description": "Path to the rendered MP4 file (e.g. out/dup-protocol-cosmos.mp4)"},
                "expect_loudnorm": {"type": "boolean", "default": True, "description": "Enforce broadcast loudness (-16 LUFS +/- 2.5) and True Peak ceiling when true"},
            },
            "required": ["mp4"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pronunciation_dictionary",
        "description": "Read or update the Russian TTS pronunciation dictionary (lowercase Latin token -> Cyrillic spelling, stored in config/pronunciation.json). Call with no arguments to read current overrides and total entries. Pass add to merge entries; existing tokens are replaced. Use it before render_deck to fix mispronounced terms.",
        "annotations": {
            "title": "Pronunciation Dictionary",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "add": {
                    "type": "object",
                    "description": "Optional mapping of lowercase Latin token -> Cyrillic spelling to merge and save, e.g. {\"tiktok\": \"тикток\"}. Entries with empty token or value are dropped.",
                    "additionalProperties": {"type": "string"},
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "build_publish_pack",
        "description": "Generate YouTube chapters, social post copy, LinkedIn copy and metadata.json from deck_resolved.json, which build_deck.py creates during a render. Run it after a successful render. Writes four files into out/ with the slug in their names, overwriting existing files with the same names. Returns their paths (chapters, post_copy, linkedin, metadata). Same input gives the same output.",
        "annotations": {
            "title": "Build Publish Pack",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "resolved": {"type": "string", "default": "src/generated/deck_resolved.json", "description": "Path to deck_resolved.json written by build_deck.py during the last render (default src/generated/deck_resolved.json)"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "deck_doctor",
        "description": "Pre-render diagnostics without rendering: schema check, Cyrillic in EN decks, missing screenshots or music, overwrite risk, length and render-time estimates. Read-only. Returns {ok, errors, warnings, estimates}. Run it before render_deck; render_deck refuses when errors are present.",
        "annotations": {
            "title": "Deck Doctor",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Deck path (e.g. decks/radar-cosmic-v4-en.json)"},
                "overwrite": {"type": "boolean", "default": False, "description": "Treat an existing out/<slug>.mp4 as allowed instead of flagging an overwrite error"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_deck",
        "description": "Start a full MP4 render in the background. Run deck_doctor first: this tool refuses when deck_doctor reports errors, or when out/<slug>.mp4 exists and overwrite is false. Returns {started, pid, log, mp4, warnings, estimates}. Poll progress with render_status, then run run_media_qa.",
        "annotations": {
            "title": "Render Deck",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Path to the deck JSON file to render (e.g. decks/radar-pro.json)"},
                "skip_tts": {"type": "boolean", "default": False, "description": "Reuse existing WAV files instead of regenerating TTS"},
                "overwrite": {"type": "boolean", "default": False, "description": "Allow overwriting an existing out/<slug>.mp4 file when true"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_status",
        "description": "Poll a background render started by render_deck, identified by slug. Returns status (not_started, running or finished), exit_code (null while running), mp4_exists, mp4_bytes and tail (the last 12 non-empty log lines). Read-only; safe to call repeatedly. Call it between render_deck and run_media_qa. A slug with no started render returns not_started.",
        "annotations": {
            "title": "Render Status",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {"slug": {"type": "string", "description": "Deck slug previously passed to render_deck: lowercase letters, digits, hyphens or underscores, e.g. dup-protocol-cosmos"}},
            "required": ["slug"],
            "additionalProperties": False,
        },
    },
    {
        "name": "preview_stills",
        "description": "Render one PNG per slide into out/<slug>_stills/ to check layout before a full render. Synchronous: can take up to 15 minutes. Use only_slide (e.g. s5) to render a single slide. include_images=true also returns up to 8 PNGs inline as image content, downscaled to 1280 px wide or tall (originals stay on disk); anything not inlined is counted in images_omitted. Use render_deck for the video and render_thumbnail for the cover image only.",
        "annotations": {
            "title": "Preview Stills",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Path to the deck JSON file to preview"},
                "only_slide": {"type": "string", "default": "", "description": "Optional single slide ID (e.g. s5) to render instead of all slides"},
                "skip_tts": {"type": "boolean", "default": False, "description": "Reuse existing WAV files instead of regenerating TTS"},
                "include_images": {"type": "boolean", "default": False, "description": "When true, return up to 8 rendered PNGs inline as MCP image content, downscaled to 1280 px"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_slide",
        "description": "Read one slide from a deck file by its id (e.g. s5) without changing anything. Returns {ok, path, index, slide, slide_count, slide_ids}: the slide object as stored, its 0-based position and all slide ids. Read-only. Call it before update_slide to see the current fields.",
        "annotations": {
            "title": "Get Slide",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Deck file inside decks/ (e.g. decks/studio-universal-demo-v2.json)"},
                "slide_id": {"type": "string", "description": "Slide id as stored in the deck (e.g. s5)"},
            },
            "required": ["deck", "slide_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "update_slide",
        "description": "Shallow-merge fields into one slide of a deck file (e.g. change title or voice_text). A null value removes that field; the slide id cannot be changed. Dry-run by default: write=false returns the validated result without touching the file; write=true saves atomically. Refuses any edit whose resulting deck fails validate_deck, including missing assets. Returns {ok, written, path, slide_id, changed_fields, slide_count, slide_ids}.",
        "annotations": {
            "title": "Update Slide",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Deck file inside decks/ (e.g. decks/radar-pro.json)"},
                "slide_id": {"type": "string", "description": "Slide id to update (e.g. s3)"},
                "patch": {"type": "object", "description": "Fields to set on the slide; a null value deletes that field. Must not contain id.", "minProperties": 1},
                "write": {"type": "boolean", "default": False, "description": "When true, save the validated deck back to decks/; when false (default), only return the preview"},
            },
            "required": ["deck", "slide_id", "patch"],
            "additionalProperties": False,
        },
    },
    {
        "name": "insert_slide",
        "description": "Insert a new slide object into a deck file after the slide named by after_id (empty string inserts it first). The slide needs a unique id and the fields its type requires; the resulting deck must pass validate_deck. Dry-run by default: write=true saves atomically. Returns {ok, written, path, slide_id, slide_count, slide_ids}.",
        "annotations": {
            "title": "Insert Slide",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Deck file inside decks/ (e.g. decks/radar-pro.json)"},
                "slide": {"type": "object", "description": "Complete slide object with a unique id, e.g. {\"id\": \"s9\", \"type\": \"...\", ...}"},
                "after_id": {"type": "string", "default": "", "description": "Insert after this slide id; empty string inserts at the start"},
                "write": {"type": "boolean", "default": False, "description": "When true, save the validated deck back to decks/; when false (default), only return the preview"},
            },
            "required": ["deck", "slide"],
            "additionalProperties": False,
        },
    },
    {
        "name": "remove_slide",
        "description": "Remove one slide from a deck file by id. Refuses to remove the last slide. Dry-run by default: write=true saves atomically. The preview includes the removed slide object so it can be restored with insert_slide. Returns {ok, written, path, removed_slide_id, removed_slide, slide_count, slide_ids}.",
        "annotations": {
            "title": "Remove Slide",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Deck file inside decks/ (e.g. decks/radar-pro.json)"},
                "slide_id": {"type": "string", "description": "Slide id to remove (e.g. s6)"},
                "write": {"type": "boolean", "default": False, "description": "When true, delete the slide from decks/ and save; when false (default), only return the preview"},
            },
            "required": ["deck", "slide_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "move_slide",
        "description": "Move one slide to a new 0-based position (to_index is the final position) in a deck file. Only the order changes; slide content is untouched. Dry-run by default: write=true saves atomically. Returns {ok, written, path, slide_id, slide_count, slide_ids}.",
        "annotations": {
            "title": "Move Slide",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Deck file inside decks/ (e.g. decks/radar-pro.json)"},
                "slide_id": {"type": "string", "description": "Slide id to move (e.g. s4)"},
                "to_index": {"type": "integer", "minimum": 0, "description": "Final 0-based position of the slide in the deck"},
                "write": {"type": "boolean", "default": False, "description": "When true, save the reordered deck to decks/; when false (default), only return the preview"},
            },
            "required": ["deck", "slide_id", "to_index"],
            "additionalProperties": False,
        },
    },
]


# ---------------------------------------------------------------------------
# Structured output (MCP 2025-11-25). Each schema describes the dict returned by
# handle_tool_call for that tool. Extra keys are allowed; required keys are enforced in tests.
# ---------------------------------------------------------------------------
_STR = {"type": "string"}
_BOOL = {"type": "boolean"}
_INT = {"type": "integer"}
_STR_LIST = {"type": "array", "items": {"type": "string"}}
_OBJ = {"type": "object"}

_SLIDE_EDIT_BASE = {
    "ok": _BOOL,
    "written": _BOOL,
    "path": _STR,
    "slide_id": _STR,
    "slide_count": _INT,
    "slide_ids": _STR_LIST,
}
_SLIDE_EDIT_REQUIRED = ["ok", "written", "path", "slide_count", "slide_ids"]

OUTPUT_SCHEMAS: dict[str, dict] = {
    "list_decks": {
        "type": "object",
        "properties": {
            "decks": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "file": _STR,
                        "slug": {"type": ["string", "null"]},
                        "lang": _STR,
                        "aspect": _STR,
                        "slides": _INT,
                        "error": _STR,
                    },
                    "required": ["file"],
                },
            }
        },
        "required": ["decks"],
    },
    "deck_doctor": {
        "type": "object",
        "properties": {"ok": _BOOL, "errors": _STR_LIST, "warnings": _STR_LIST, "estimates": _OBJ},
        "required": ["ok", "errors", "warnings", "estimates"],
    },
    "render_deck": {
        "type": "object",
        "properties": {
            "started": _BOOL,
            "pid": _INT,
            "log": _STR,
            "mp4": _STR,
            "warnings": _STR_LIST,
            "estimates": _OBJ,
            "note": _STR,
        },
        "required": ["started", "pid", "log", "mp4"],
    },
    "render_status": {
        "type": "object",
        "properties": {
            "slug": _STR,
            "status": {"type": "string", "enum": ["not_started", "running", "finished"]},
            "exit_code": {"type": ["integer", "null"]},
            "mp4_exists": _BOOL,
            "mp4_bytes": _INT,
            "tail": _STR_LIST,
        },
        "required": ["slug", "status"],
    },
    "run_media_qa": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "hard_fails": _INT,
            "checks": {"type": "array"},
            "sha256": _STR,
            "width": _INT,
            "height": _INT,
            "duration_sec": {"type": "number"},
            "audio": _OBJ,
            "video": _OBJ,
        },
        "required": ["ok", "hard_fails", "checks", "sha256", "width", "height", "duration_sec"],
    },
    "preview_stills": {
        "type": "object",
        "properties": {
            "stills_dir": _STR,
            "pngs": _STR_LIST,
            "images_included": _INT,
            "images_omitted": _INT,
        },
        "required": ["stills_dir", "pngs", "images_included", "images_omitted"],
    },
    "get_slide": {
        "type": "object",
        "properties": {
            **_SLIDE_EDIT_BASE,
            "index": _INT,
            "slide": _OBJ,
        },
        "required": ["ok", "path", "index", "slide", "slide_count", "slide_ids"],
    },
    "update_slide": {
        "type": "object",
        "properties": {**_SLIDE_EDIT_BASE, "changed_fields": _STR_LIST},
        "required": _SLIDE_EDIT_REQUIRED + ["slide_id", "changed_fields"],
    },
    "insert_slide": {
        "type": "object",
        "properties": dict(_SLIDE_EDIT_BASE),
        "required": _SLIDE_EDIT_REQUIRED + ["slide_id"],
    },
    "remove_slide": {
        "type": "object",
        "properties": {**_SLIDE_EDIT_BASE, "removed_slide_id": _STR, "removed_slide": _OBJ},
        "required": _SLIDE_EDIT_REQUIRED + ["removed_slide_id", "removed_slide"],
    },
    "move_slide": {
        "type": "object",
        "properties": {**_SLIDE_EDIT_BASE, "to_index": _INT},
        "required": _SLIDE_EDIT_REQUIRED + ["slide_id", "to_index"],
    },
}
for _tool in TOOLS:
    if _tool["name"] in OUTPUT_SCHEMAS:
        _tool["outputSchema"] = OUTPUT_SCHEMAS[_tool["name"]]


def _structured_enabled() -> bool:
    return _SESSION["protocol"] == "2025-11-25"


def _resolve_path(p: str) -> Path:
    path = Path(p)
    return path if path.is_absolute() else (ROOT / path)


def handle_tool_call(name: str, arguments: dict) -> dict:
    if name == "list_decks":
        decks = []
        for p in sorted((ROOT / "decks").glob("*.json")):
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                decks.append({
                    "file": f"decks/{p.name}",
                    "slug": d.get("slug"),
                    "lang": d.get("lang") or (d.get("voice") or {}).get("lang") or "ru",
                    "aspect": d.get("aspect", "16:9"),
                    "slides": len(d.get("slides") or []),
                })
            except Exception as exc:
                decks.append({"file": f"decks/{p.name}", "error": str(exc)})
        return {"decks": decks}

    if name == "audit_deck_claims":
        dp = _resolve_path(arguments["deck"])
        deck = json.loads(dp.read_text(encoding="utf-8"))
        validate_deck(deck)
        return audit_deck(deck, repo_root=Path(arguments["repo"]))

    if name == "make_short_cutdown":
        dp = _resolve_path(arguments["deck"])
        deck = json.loads(dp.read_text(encoding="utf-8"))
        short = build_short_cutdown(deck, max_slides=int(arguments.get("max_slides", 4)))
        saved = None
        if arguments.get("write"):
            out_p = ROOT / "decks" / f"{short['slug']}.json"
            out_p.write_text(json.dumps(short, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            saved = str(out_p)
        return {"slug": short["slug"], "aspect": short["aspect"], "slides": len(short["slides"]), "saved": saved}

    if name == "run_media_qa":
        mp4 = _resolve_path(arguments["mp4"])
        return run_media_qa(mp4, expect_loudnorm=bool(arguments.get("expect_loudnorm", True)))

    if name == "pronunciation_dictionary":
        add_map = arguments.get("add")
        if isinstance(add_map, dict) and add_map:
            cur = load_pronunciation_overrides()
            cur.update({str(k).strip().lower(): str(v).strip() for k, v in add_map.items()})
            save_pronunciation_overrides(cur)
        return {"overrides": load_pronunciation_overrides(), "total_entries": len(get_latin_ru())}

    if name == "build_publish_pack":
        rp = _resolve_path(arguments.get("resolved") or "src/generated/deck_resolved.json")
        resolved = json.loads(rp.read_text(encoding="utf-8"))
        mp4 = ROOT / "out" / f"{resolved['slug']}.mp4"
        pack = build_publish_pack(resolved, mp4_path=mp4 if mp4.is_file() else None)
        return {k: str(v) for k, v in pack.items()}

    if name == "deck_doctor":
        dp = _resolve_path(arguments["deck"])
        return load_and_diagnose(dp, overwrite=bool(arguments.get("overwrite", False)))

    if name == "render_deck":
        return _start_render(
            _resolve_path(arguments["deck"]),
            skip_tts=bool(arguments.get("skip_tts", False)),
            overwrite=bool(arguments.get("overwrite", False)),
        )

    if name == "render_status":
        return _render_status(str(arguments["slug"]))

    if name == "preview_stills":
        return _preview_stills(
            _resolve_path(arguments["deck"]),
            only_slide=str(arguments.get("only_slide") or "").strip(),
            skip_tts=bool(arguments.get("skip_tts", False)),
            include_images=bool(arguments.get("include_images", False)),
        )

    if name in ("get_slide", "update_slide", "insert_slide", "remove_slide", "move_slide"):
        return _handle_slide_tool(name, arguments)

    if name == "generate_ideas":
        return generate_ideas(
            str(arguments["topic"]),
            lang=str(arguments.get("lang") or "ru"),
            genre=str(arguments.get("genre") or "all"),
            count=int(arguments.get("count") or 5),
            mode=str(arguments.get("mode") or "template"),
        )

    if name == "idea_to_deck":
        deck, deck_path = write_idea_deck(
            arguments["idea"],
            ROOT / "decks",
            slug=str(arguments.get("slug") or ""),
            overwrite=bool(arguments.get("overwrite", False)),
        )
        return {"ok": True, "slug": deck["slug"], "path": str(deck_path), "slides": len(deck["slides"])}

    if name == "critique_deck":
        deck = json.loads(_resolve_path(arguments["deck"]).read_text(encoding="utf-8"))
        return critique_deck(deck, lang=str(arguments.get("lang") or ""))

    if name == "auto_fix_deck":
        dp = _resolve_path(arguments["deck"])
        deck = json.loads(dp.read_text(encoding="utf-8"))
        fixed, changes = auto_fix_deck(deck)
        if bool(arguments.get("write", False)):
            dp.write_text(json.dumps(fixed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"ok": True, "changes": changes, "critique": critique_deck(fixed), "written": bool(arguments.get("write", False))}

    if name == "plan_video_pack":
        return plan_video_pack(
            _resolve_path(arguments["deck"]),
            include_short=bool(arguments.get("include_short", True)),
            include_thumbnail=bool(arguments.get("include_thumbnail", True)),
            translate_to=str(arguments.get("translate_to") or ""),
            preset=str(arguments.get("preset") or ""),
        )

    if name == "render_thumbnail":
        deck_data = None
        if arguments.get("deck"):
            deck_data = json.loads(_resolve_path(arguments["deck"]).read_text(encoding="utf-8"))
        props = build_thumbnail_props(
            deck=deck_data,
            title=str(arguments.get("title") or ""),
            subtitle=str(arguments.get("subtitle") or ""),
            accent_badge=str(arguments.get("accent_badge") or ""),
            theme=str(arguments.get("theme") or ""),
        )
        out_p = _resolve_path(arguments["out"])
        _require_render_toolchain()
        return render_thumbnail(out_p, props, dry_run=False)

    raise ValueError(f"Unknown tool: {name}")


def _slide_edit_response(path: Path, deck: dict, *, written: bool, **extra) -> dict:
    ids = slide_ids(deck)
    return {
        "ok": True,
        "written": written,
        "path": f"decks/{path.name}",
        **extra,
        "slide_count": len(ids),
        "slide_ids": ids,
    }


def _handle_slide_tool(name: str, arguments: dict) -> dict:
    """Slide tools. Every mutation is validated by slide_edit before anything is written."""
    path = resolve_deck_file(DECKS_DIR, str(arguments.get("deck") or ""))
    deck = load_deck_file(path)
    slide_id = str(arguments.get("slide_id") or "")
    write = bool(arguments.get("write", False))

    if name == "get_slide":
        got = get_slide(deck, slide_id)
        return {"ok": True, "path": f"decks/{path.name}", **got, "slide_ids": slide_ids(deck)}

    if name == "update_slide":
        patch = arguments.get("patch")
        new_deck = update_slide(deck, slide_id, patch if isinstance(patch, dict) else {})
        changed = sorted(str(k) for k in patch)
    elif name == "insert_slide":
        slide = arguments.get("slide")
        new_deck = insert_slide(deck, slide if isinstance(slide, dict) else {}, str(arguments.get("after_id") or ""))
        slide_id = str(slide.get("id", "")) if isinstance(slide, dict) else ""
        changed = []
    elif name == "remove_slide":
        removed = get_slide(deck, slide_id)["slide"]
        new_deck = remove_slide(deck, slide_id)
        changed = []
    else:  # move_slide
        if "to_index" not in arguments:
            raise SlideEditError("to_index is required")
        new_deck = move_slide(deck, slide_id, arguments.get("to_index"))
        changed = []

    if write:
        write_deck_atomic(path, new_deck)

    if name == "update_slide":
        return _slide_edit_response(path, new_deck, written=write, slide_id=slide_id, changed_fields=changed)
    if name == "insert_slide":
        return _slide_edit_response(path, new_deck, written=write, slide_id=slide_id)
    if name == "remove_slide":
        return _slide_edit_response(path, new_deck, written=write, removed_slide_id=slide_id, removed_slide=removed)
    return _slide_edit_response(path, new_deck, written=write, slide_id=slide_id, to_index=int(arguments.get("to_index")))


# ---------------------------------------------------------------------------
# MCP resources and prompts
# ---------------------------------------------------------------------------
PROMPTS: list[dict] = [
    {
        "name": "create-product-video",
        "title": "Create a product video",
        "description": "Walk through deck selection, validation, preview, render, Media QA and the publish pack, in that order.",
        "arguments": [
            {"name": "deck", "description": "Deck file inside decks/ (optional; empty means start from list_decks)", "required": False},
        ],
    },
    {
        "name": "audit-and-fix",
        "title": "Audit and fix a deck",
        "description": "Verify a deck's factual claims against a source repo, then fix the failing slides with previewed edits.",
        "arguments": [
            {"name": "deck", "description": "Deck file inside decks/", "required": True},
            {"name": "repo", "description": "Absolute path to the source repository the claims refer to", "required": True},
        ],
    },
    {
        "name": "make-short",
        "title": "Cut a 9:16 Short",
        "description": "Build a vertical Short cutdown from a 16:9 deck, review it, then validate it.",
        "arguments": [
            {"name": "deck", "description": "Source 16:9 deck inside decks/", "required": True},
        ],
    },
]


def _prompt_text(name: str, args: dict[str, str]) -> str:
    if name == "create-product-video":
        deck = args.get("deck", "").strip()
        start = f"Deck: {deck}." if deck else "No deck given: call list_decks first and pick one."
        return (
            f"Produce a DUP Presenter video. {start}\n"
            "1. Run deck_doctor on the deck. Do not continue while it reports ok=false.\n"
            "2. Run preview_stills (only_slide for a quick check) and review the PNGs.\n"
            "3. Optionally run plan_video_pack to see the full build plan.\n"
            "4. Run render_deck, then poll render_status until status is finished.\n"
            "5. Run run_media_qa on the MP4. Publish only when ok is true.\n"
            "6. Run build_publish_pack for chapters and post copy."
        )
    if name == "audit-and-fix":
        deck = args.get("deck", "").strip()
        repo = args.get("repo", "").strip()
        return (
            f"Audit the deck {deck} against the repository {repo}.\n"
            "1. Run audit_deck_claims. Note every unverified claim and its slide id.\n"
            "2. For each failing slide, call get_slide, then update_slide with write=false to preview the fix.\n"
            "3. Show the previews to the user. Call update_slide with write=true only after they confirm.\n"
            "4. Re-run audit_deck_claims and deck_doctor until both pass."
        )
    if name == "make-short":
        deck = args.get("deck", "").strip()
        return (
            f"Make a 9:16 Short from {deck}.\n"
            "1. Run make_short_cutdown with write=false and review the slide list.\n"
            "2. Re-run with write=true only when the cut is acceptable.\n"
            "3. Run deck_doctor on the written decks/<slug>-short.json file.\n"
            "4. Render it with render_deck only after deck_doctor reports ok=true."
        )
    raise ValueError(f"unknown prompt {name!r}")


def _list_resources() -> list[dict]:
    resources = [
        {"uri": RESOURCE_THEMES, "name": "themes", "title": "Visual themes", "mimeType": "application/json",
         "description": "Theme ids, labels and modes from theme_catalog.THEME_CATALOG."},
        {"uri": RESOURCE_TEMPLATES, "name": "templates", "title": "Slide types", "mimeType": "application/json",
         "description": "Slide type names accepted by the deck validator (build_deck.ALLOWED_TYPES)."},
        {"uri": RESOURCE_DECK_SCHEMA, "name": "deck-schema", "title": "Deck JSON schema guide", "mimeType": "text/markdown",
         "description": "docs/DECK_SCHEMA.md: the deck file format."},
    ]
    for p in sorted(DECKS_DIR.glob("*.json")):
        resources.append({
            "uri": DECK_URI_PREFIX + p.name,
            "name": p.name,
            "title": f"Deck {p.name}",
            "mimeType": "application/json",
        })
    return resources


class ResourceNotFound(LookupError):
    """Unknown or disallowed resource URI (mapped to JSON-RPC -32002)."""


def _read_resource(uri: str) -> dict:
    if uri == RESOURCE_THEMES:
        text = json.dumps(THEME_CATALOG, ensure_ascii=False, indent=2)
        mime = "application/json"
    elif uri == RESOURCE_TEMPLATES:
        text = json.dumps(sorted(ALLOWED_TYPES), ensure_ascii=False, indent=2)
        mime = "application/json"
    elif uri == RESOURCE_DECK_SCHEMA:
        if not DECK_SCHEMA_DOC.is_file():
            raise ResourceNotFound(uri)
        text = DECK_SCHEMA_DOC.read_text(encoding="utf-8")
        mime = "text/markdown"
    elif uri.startswith(DECK_URI_PREFIX):
        try:
            path = resolve_deck_file(DECKS_DIR, uri[len(DECK_URI_PREFIX):])
        except SlideEditError as exc:
            raise ResourceNotFound(uri) from exc
        text = path.read_text(encoding="utf-8")
        mime = "application/json"
    else:
        raise ResourceNotFound(uri)
    return {"uri": uri, "mimeType": mime, "text": text}


def _image_content(pngs: list[bytes]) -> list[dict]:
    return [
        {"type": "image", "data": base64.b64encode(png).decode("ascii"), "mimeType": "image/png"}
        for png in pngs
    ]


def _require_render_toolchain() -> None:
    """Fail closed with a clear reason when the host cannot render (lite image or missing install)."""
    if shutil.which("node") is None:
        raise ValueError(
            "render tools need Node.js and Remotion; no `node` on PATH. "
            "Use the full Docker image (docker build --target full) or install Node 22 and run npm ci."
        )
    if not (ROOT / "node_modules").is_dir():
        raise ValueError("render tools need Remotion dependencies; run `npm ci` in the project root first")


def _safe_slug(slug: str) -> str:
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,80}", slug):
        raise ValueError(f"invalid slug {slug!r}")
    return slug


def _start_render(deck_path: Path, *, skip_tts: bool, overwrite: bool) -> dict:
    _require_render_toolchain()
    report = load_and_diagnose(deck_path, overwrite=overwrite)
    if not report["ok"]:
        raise ValueError("deck doctor refused to render: " + "; ".join(report["errors"]))
    slug = _safe_slug(str(json.loads(deck_path.read_text(encoding="utf-8"))["slug"]))
    out_dir = ROOT / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / f"{slug}_build.log"
    mp4_path = out_dir / f"{slug}.mp4"
    # Fail closed on concurrent renders: a second build would truncate the log and write the same MP4.
    if log_path.is_file() and "BUILD_EXIT=" not in log_path.read_text(encoding="utf-8", errors="replace"):
        raise ValueError(f"render already running for slug {slug!r}; poll render_status first")

    cmd = [sys.executable, str(ROOT / "scripts" / "build_deck.py"), str(deck_path), "--render"]
    if skip_tts:
        cmd.append("--skip-tts")
    if overwrite:
        cmd.append("--overwrite")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    logf = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=logf, stderr=subprocess.STDOUT, env=env)

    def _finish() -> None:
        rc = proc.wait()
        logf.write(f"\nBUILD_EXIT={rc}\n")
        logf.close()

    threading.Thread(target=_finish, daemon=True).start()
    return {
        "started": True,
        "pid": proc.pid,
        "log": str(log_path),
        "mp4": str(mp4_path),
        "warnings": report["warnings"],
        "estimates": report["estimates"],
        "note": "Background render. Poll render_status with the slug; the render can take several minutes.",
    }


def _render_status(slug: str) -> dict:
    slug = _safe_slug(slug)
    log_path = ROOT / "out" / f"{slug}_build.log"
    mp4_path = ROOT / "out" / f"{slug}.mp4"
    if not log_path.is_file():
        return {"slug": slug, "status": "not_started"}
    text = log_path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"BUILD_EXIT=(\d+)", text)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    return {
        "slug": slug,
        "status": "finished" if m else "running",
        "exit_code": int(m.group(1)) if m else None,
        "mp4_exists": mp4_path.is_file(),
        "mp4_bytes": mp4_path.stat().st_size if mp4_path.is_file() else 0,
        "tail": lines[-12:],
    }


def _preview_stills(deck_path: Path, *, only_slide: str, skip_tts: bool, include_images: bool = False) -> dict:
    _require_render_toolchain()
    validate_deck(json.loads(deck_path.read_text(encoding="utf-8")))
    if only_slide and not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", only_slide):
        raise ValueError(f"invalid only_slide {only_slide!r}")
    cmd = [sys.executable, str(ROOT / "scripts" / "build_deck.py"), str(deck_path), "--preview-stills"]
    if only_slide:
        cmd += ["--only-slide", only_slide]
    if skip_tts:
        cmd.append("--skip-tts")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=PREVIEW_TIMEOUT_SEC, env=env)
    if proc.returncode != 0:
        raise ValueError(f"preview failed (exit {proc.returncode}): {proc.stderr[-800:]}")
    slug = json.loads(deck_path.read_text(encoding="utf-8"))["slug"]
    if only_slide:
        slug = f"{slug}_{only_slide}"
    stills = ROOT / "out" / f"{slug}_stills"
    names = sorted(p.name for p in stills.glob("*.png"))
    blobs: list[tuple[str, bytes]] = []
    if include_images:
        # Inline downscaled PNGs as MCP image blocks, bounded in count and size.
        # Anything not inlined is counted in images_omitted, never dropped silently.
        for name in names:
            if len(blobs) >= MAX_PREVIEW_IMAGES:
                break
            png = _preview_png(stills / name)
            if len(png) <= MAX_PREVIEW_IMAGE_BYTES:
                blobs.append((name, png))
    return {
        "stills_dir": str(stills),
        "pngs": names,
        "images_included": len(blobs),
        "images_omitted": (len(names) - len(blobs)) if include_images else 0,
        "_image_blobs": [png for _, png in blobs],
    }


def _preview_png(path: Path) -> bytes:
    """Downscale a still to fit PREVIEW_MAX_SIDE (aspect kept) and re-encode as PNG."""
    from PIL import Image  # pinned in requirements.txt; a missing package fails the call

    with Image.open(path) as im:
        im.thumbnail((PREVIEW_MAX_SIDE, PREVIEW_MAX_SIDE))
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _rpc_error(req_id, code: int, message: str, data: object = None) -> dict:
    err: dict = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {"jsonrpc": "2.0", "id": req_id, "error": err}


def _tools_for_session() -> list[dict]:
    """Tool list for the negotiated protocol. outputSchema is sent only where the spec defines it."""
    if _structured_enabled():
        return TOOLS
    return [{k: v for k, v in t.items() if k != "outputSchema"} for t in TOOLS]


def handle_rpc(req: dict) -> dict | None:
    req_id = req.get("id")
    method = req.get("method")
    params = req.get("params") or {}

    if method is None:
        return _rpc_error(req_id, -32600, "Invalid Request: missing method")
    # Notifications carry no id and never get a response (JSON-RPC 2.0 section 4.1).
    if str(method).startswith("notifications/"):
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "initialize":
        requested = str(params.get("protocolVersion") or "")
        # Negotiation: echo a version we support, otherwise offer our latest and let the client decide.
        negotiated = requested if requested in SUPPORTED_PROTOCOL_VERSIONS else PROTOCOL_VERSION
        _SESSION["protocol"] = negotiated
        caps: dict = {"tools": {}, "resources": {}, "prompts": {}}
        if negotiated == PROTOCOL_VERSION:
            caps["tasks"] = {"list": {}, "cancel": {}, "requests": {"tools": {"call": {}}}}
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": negotiated,
                "capabilities": caps,
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": _tools_for_session()}}
    if method == "resources/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"resources": _list_resources()}}
    if method == "resources/read":
        uri = str(params.get("uri") or "")
        try:
            content = _read_resource(uri)
        except ResourceNotFound:
            return _rpc_error(req_id, JSONRPC_RESOURCE_NOT_FOUND, "Resource not found", {"uri": uri})
        return {"jsonrpc": "2.0", "id": req_id, "result": {"contents": [content]}}
    if method == "prompts/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"prompts": PROMPTS}}
    if method == "prompts/get":
        pname = str(params.get("name") or "")
        spec = next((p for p in PROMPTS if p["name"] == pname), None)
        if spec is None:
            return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, f"Unknown prompt: {pname}")
        raw_args = params.get("arguments") or {}
        args = {str(k): str(v) for k, v in raw_args.items()} if isinstance(raw_args, dict) else {}
        missing = [a["name"] for a in spec["arguments"] if a.get("required") and not args.get(a["name"], "").strip()]
        if missing:
            return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, f"Missing required arguments: {missing}")
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "description": spec["description"],
                "messages": [{"role": "user", "content": {"type": "text", "text": _prompt_text(pname, args)}}],
            },
        }
    if method == "tasks/list":
        if not _structured_enabled():
            return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, "MCP Tasks require protocolVersion 2025-11-25")
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tasks": TASKS.list_tasks()}}
    if method == "tasks/get":
        if not _structured_enabled():
            return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, "MCP Tasks require protocolVersion 2025-11-25")
        tid = str(params.get("taskId") or "")
        try:
            return {"jsonrpc": "2.0", "id": req_id, "result": TASKS.get(tid)}
        except TaskNotFoundError as exc:
            return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, str(exc))
    if method == "tasks/result":
        if not _structured_enabled():
            return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, "MCP Tasks require protocolVersion 2025-11-25")
        tid = str(params.get("taskId") or "")
        try:
            return {"jsonrpc": "2.0", "id": req_id, "result": TASKS.result(tid)}
        except (TaskNotFoundError, TaskStateError) as exc:
            return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, str(exc))
    if method == "tasks/cancel":
        if not _structured_enabled():
            return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, "MCP Tasks require protocolVersion 2025-11-25")
        tid = str(params.get("taskId") or "")
        try:
            return {"jsonrpc": "2.0", "id": req_id, "result": TASKS.cancel(tid)}
        except (TaskNotFoundError, TaskStateError) as exc:
            return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, str(exc))
    if method == "tools/call":
        name = str(params.get("name") or "")
        arguments = params.get("arguments") or {}
        progress_token = valid_progress_token(params.get("_meta"))
        task_req = params.get("task")

        def _execute_tool() -> dict:
            try:
                data = handle_tool_call(name, arguments)
                pngs = data.pop("_image_blobs", [])
                content: list[dict] = [{"type": "text", "text": json.dumps(data, ensure_ascii=False, indent=2)}]
                content.extend(_image_content(pngs))
                result: dict = {"content": content, "isError": False}
                if _structured_enabled() and name in OUTPUT_SCHEMAS:
                    result["structuredContent"] = data
                return result
            except Exception as exc:
                return {
                    "content": [{"type": "text", "text": f"Error: {type(exc).__name__}: {exc}"}],
                    "isError": True,
                }

        if task_req is not None:
            if not _structured_enabled():
                return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, "MCP Tasks require protocolVersion 2025-11-25")
            if not isinstance(task_req, dict):
                return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, "params.task must be an object")
            ttl = task_req.get("ttl")
            if ttl is not None and (isinstance(ttl, bool) or not isinstance(ttl, (int, float)) or ttl <= 0):
                return _rpc_error(req_id, JSONRPC_INVALID_PARAMS, "params.task.ttl must be a positive number (ms)")
            created = TASKS.create(
                name,
                _execute_tool,
                ttl_ms=int(ttl) if ttl is not None else None,
                progress_token=progress_token,
                emit=_emit_notification,
            )
            return {"jsonrpc": "2.0", "id": req_id, "result": created}

        if progress_token is not None:
            _emit_notification(make_progress_notification(progress_token, 0, total=100, message=f"Starting {name}"))
        res_payload = _execute_tool()
        if progress_token is not None:
            done_msg = f"Failed {name}" if res_payload.get("isError") else f"Completed {name}"
            _emit_notification(make_progress_notification(progress_token, 100, total=100, message=done_msg))
        return {"jsonrpc": "2.0", "id": req_id, "result": res_payload}
    return _rpc_error(req_id, -32601, f"Method not found: {method}")


def main() -> int:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stdout.write(
                json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}) + "\n"
            )
            sys.stdout.flush()
            continue
        if not isinstance(req, dict):
            resp = _rpc_error(None, -32600, "Invalid Request: expected a JSON object")
        else:
            resp = handle_rpc(req)
        if resp is not None:
            with _STDOUT_LOCK:
                sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
                sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
