"""Minimal zero-dependency stdio MCP Server (JSON-RPC 2.0) for DUP Presenter.

Allows AI coding agents (Cursor, Claude Desktop, etc.) to inspect decks, audit claims
against source repos, generate 9:16 Short cutdowns, check Media QA, and manage the
pronunciation dictionary directly via standard MCP tool calls.

Run over stdio:
    python scripts/mcp_server.py
"""

from __future__ import annotations

import base64
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from brand_kits import apply_brand_kit as apply_brand_kit_obj, list_brand_kits  # noqa: E402
from mcp_http import McpHttpSecurityError, serve_mcp_http  # noqa: E402
from claim_audit import audit_deck  # noqa: E402
from deck_doctor import load_and_diagnose  # noqa: E402
from export_otio import export_otio as export_otio_timeline  # noqa: E402
from md_deck import parse_markdown_deck, write_deck_from_markdown  # noqa: E402
from mcp_tasks import (  # noqa: E402
    TaskManager,
    TaskNotFoundError,
    TaskStateError,
    make_progress_notification,
    valid_progress_token,
)
from merge_videos import find_bin as find_ffmpeg_bin, merge_videos as merge_mp4_videos  # noqa: E402
from publish_pack import build_publish_pack  # noqa: E402
from ru_speech import get_latin_ru, load_pronunciation_overrides, save_pronunciation_overrides  # noqa: E402
from storyboard_gate import storyboard_view  # noqa: E402
from theme_catalog import THEME_CATALOG  # noqa: E402
from thumbnail_studio import build_thumbnail_props, render_thumbnail  # noqa: E402


def _lazy_import(module_name: str, *, feature: str = "") -> Any:
    """Import a local script lazily; fail closed with an actionable hint if a runtime dep is missing."""
    try:
        return importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        missing = exc.name or "unknown"
        if missing == module_name:
            raise
        label = feature or module_name
        raise RuntimeError(
            f"Missing optional dependency '{missing}' required by '{label}'. "
            "Install runtime dependencies with: pip install -r requirements.txt"
        ) from exc

PREVIEW_TIMEOUT_SEC = 900
DECKS_DIR = ROOT / "decks"
PUBLIC_DIR = ROOT / "public"
DECK_SCHEMA_DOC = ROOT / "docs" / "DECK_SCHEMA.md"
# Stills are inlined as downscaled PNG copies (the originals stay on disk) within these bounds.
MAX_PREVIEW_IMAGES = 8
PREVIEW_MAX_SIDE = 1280
MAX_PREVIEW_IMAGE_BYTES = 1_500_000

SERVER_INFO = {"name": "dup-presenter-mcp", "version": "0.1.31"}  # must equal package.json version (tests/test_version_alignment.py)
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
RESOURCE_ACTORS = "dup://catalog/actors"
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
                "multi_agent": {
                    "type": "boolean",
                    "default": False,
                    "description": "Optional fan-out + judge consensus (needs >=2 configured providers). Refused in template mode.",
                },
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
        "description": "Read-only multi-format BUILD PLAN only (no files written, no MP4). Returns the intended 16:9 main, optional 9:16 Short, optional translation, and 1280x720 thumbnail steps so an agent can preview cost/scope. Use BEFORE render_deck. Do NOT use for social/YouTube text files (that is build_publish_pack, after render). Do NOT use to materialize RU/EN+Short+.otio batch artifacts (that is run_batch_factory). For a single Short deck JSON use make_short_cutdown; for cover PNG only use render_thumbnail.",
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
                "quality": {
                    "type": "string",
                    "enum": ["standard", "high", "uhd"],
                    "description": "Bitrate ceiling profile (standard=16M, high=24M, uhd=50M). Omit to infer uhd from frame size >1920.",
                },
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
        "description": "AFTER a successful render: write YouTube chapters, social/LinkedIn post copy, and metadata.json from deck_resolved.json into out/<slug>_*. Overwrites same-named pack files. Not a planner (use plan_video_pack before render) and not a multi-lang batch (use run_batch_factory). Does not render video — run render_deck first, then optionally run_media_qa, then this pack.",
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
        "description": "Technical pre-render diagnostics (schema, missing assets, EN Cyrillic, overwrite risk, duration estimates). Read-only; renders nothing. Run before render_deck (render_deck refuses on errors). Not creative advice (use critique_deck) and not fact-check against a repo (use audit_deck_claims). Not storyboard approval state (use storyboard_status).",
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
        "name": "cinema_oneshot",
        "description": "Build Cinema Oneshot from a fixed alpine-cabin/meteor/tsunami beat template (topic is appended to prompts, not a free-form planner): keyframes → FLF/long_take or Runway-chain I2V → cinema_clip deck + master. Prefer fal/kling/luma/veo for FLF; Luma mid-keyframes; long_take = one continuous FLF clip. Optional keep_native_audio + LUFS. C2PA not embedded (receipt JSON only). Paid cloud; fails closed without keys/egress/budget. LONG-RUNNING: prefer MCP Tasks (params.task) so the client does not block for minutes; console uses JobRunner async POST /api/cinema/oneshot → 202.",
        "annotations": {
            "title": "Cinema Oneshot",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "Story brief appended to the fixed disaster template prompts"},
                "slug": {"type": "string", "description": "Output slug for deck + public/cinema/<slug>/"},
                "budget": {"type": "integer", "minimum": 1, "description": "Mandatory credit limit for this run; fail-closed when below estimate"},
                "duration": {"type": "integer", "minimum": 10, "maximum": 40, "default": 20, "description": "Target length seconds (multiple of 5)"},
                "provider": {"type": "string", "default": "auto", "description": "auto|runway|fal|kling|luma|veo"},
                "tier": {"type": "string", "enum": ["previs", "hero"], "default": "previs", "description": "previs (draft) or hero (1080p; needs approve_all)"},
                "mode": {"type": "string", "enum": ["stitched", "long_take"], "default": "stitched", "description": "stitched 5/10s beats or one continuous long_take (FLF only)"},
                "keep_native_audio": {"type": "boolean", "default": False, "description": "Keep provider native audio through assemble + LUFS"},
                "approve_all": {"type": "boolean", "default": False, "description": "Required for hero tier"},
                "offline_only": {"type": "boolean", "default": False, "description": "Privacy Lock: refuse all cloud oneshot generation"},
                "render": {"type": "boolean", "default": False, "description": "Also run build_deck --render"},
                "hq": {"type": "boolean", "default": False, "description": "Pass --hq (implies render inside run_oneshot)"},
                "lang": {"type": "string", "enum": ["ru", "en"], "default": "ru", "description": "Deck/VO language ru|en"},
                "plan_source": {"type": "string", "enum": ["template", "script", "llm"], "default": "template", "description": "template=fixed disaster; script=operator beats JSON; llm=planned beats"},
                "plan_script": {"type": "string", "description": "JSON beats string when plan_source=script"},
                "ref_pack": {"type": "string", "description": "Optional assets/oneshot_refs pack id (identity stills; multi-ref lock not claimed)"},
            },
            "required": ["topic", "slug", "budget"],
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
        "description": "Read one slide from a deck file by its id (e.g. s5) without changing anything. Fails with isError=true if the deck path is outside decks/, unreadable, or slide_id does not exist. Call it before update_slide to see the current fields.",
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
        "description": "Shallow-merge fields into one existing slide of a deck file (e.g. change title or voice_text). A null value removes that field; the slide id cannot be changed. Use insert_slide to add a slide, remove_slide to delete one, and move_slide to reorder. Dry-run by default: write=false returns the validated result without touching the file; write=true saves atomically. Refuses unknown slide_id or any edit whose resulting deck fails validate_deck, including missing assets.",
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
        "description": "Move one slide to a new 0-based position (to_index is the final position) in a deck file. Only the order changes; slide content is untouched. Fails with isError=true if slide_id does not exist or to_index is out of range. Dry-run by default: write=true saves atomically.",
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
                "to_index": {"type": "integer", "minimum": 0, "description": "Final 0-based position of the slide in the deck (0 to slide_count - 1)"},
                "write": {"type": "boolean", "default": False, "description": "When true, save the reordered deck to decks/; when false (default), only return the preview"},
            },
            "required": ["deck", "slide_id", "to_index"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_assets",
        "description": "List local media assets available under public/ (3D .glb models, screenshots/images, video clips, and audio tracks) as relative paths usable directly in slide fields like model3d.model, image, or clip. Skips generated TTS files under public/tts/. Call this before insert_slide or update_slide so asset paths pass validate_deck without guessing.",
        "annotations": {
            "title": "List Local Assets",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "kind": {
                    "type": "string",
                    "enum": ["all", "glb", "image", "video", "audio"],
                    "default": "all",
                    "description": "Filter by asset category: all (default), glb (.glb 3D models), image (.png/.jpg/.webp), video (.mp4/.webm/.mov), or audio (.wav/.mp3/.ogg/.m4a)",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 500,
                    "default": 100,
                    "description": "Maximum number of asset entries to return (1..500; truncated=true when more exist)",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "import_markdown",
        "description": "Convert a Markdown presentation (YAML front matter with slug/lang/theme/aspect/caption_style/burn_captions, followed by '## [hero_3d|outro_3d|kpi|timeline] Title' slide headings, voice:/tag:/subtitle:/url:/tagline: lines, and '- left :: right' bullets) into a validated DUP Presenter deck JSON. Dry-run by default: write=false parses and validates without writing to disk; write=true writes decks/<slug>.json. Refuses unsafe slugs, unknown keys/slide types with line numbers, oversized input (>300 KB), or overwriting an existing deck unless overwrite=true. Use idea_to_deck when starting from a JSON idea instead of Markdown.",
        "annotations": {
            "title": "Import Markdown Deck",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "markdown": {"type": "string", "minLength": 1, "description": "Markdown document starting with '---' front matter (slug, lang, theme, aspect, caption_style, burn_captions) and slides headed by '## [hero_3d|outro_3d|kpi|timeline] Title'"},
                "write": {"type": "boolean", "default": False, "description": "When true, write decks/<slug>.json; when false (default), validate and return the preview only"},
                "overwrite": {"type": "boolean", "default": False, "description": "Allow replacing an existing decks/<slug>.json when write=true (default false refuses)"},
            },
            "required": ["markdown"],
            "additionalProperties": False,
        },
    },
    {
        "name": "translate_deck",
        "description": "Translate an existing deck between Russian and English while preserving slide IDs, metrics, numbers, and schema validity. Fails closed if an English translation still contains Cyrillic characters or if the LLM is unavailable. Dry-run by default: write=false returns the translated summary without writing; write=true saves decks/<base>-<target_lang>.json (refuses overwrite unless overwrite=true).",
        "annotations": {
            "title": "Translate Deck (RU <-> EN)",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Source deck JSON path inside decks/ (e.g. decks/radar-pro.json)"},
                "target_lang": {"type": "string", "enum": ["en", "ru"], "description": "Target language code: en or ru"},
                "write": {"type": "boolean", "default": False, "description": "When true, save decks/<base>-<target_lang>.json; when false (default), preview only"},
                "overwrite": {"type": "boolean", "default": False, "description": "Allow replacing an existing translated deck when write=true (default false refuses)"},
                "offline_only": {"type": "boolean", "default": False, "description": "When true, force local Ollama only and refuse cloud LLM egress"},
            },
            "required": ["deck", "target_lang"],
            "additionalProperties": False,
        },
    },
    {
        "name": "storyboard_status",
        "description": "Inspect the SHA-256 storyboard publish gate for a deck slug: whether a draft build exists, whether its storyboard matches the current deck file, and whether master rendering is approved. Read-only. Call before master renders when storyboard approval is enabled.",
        "annotations": {
            "title": "Storyboard Gate Status",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "Deck slug (e.g. radar-pro), matching decks/<slug>.json"},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
    },
    {
        "name": "merge_videos",
        "description": "Concatenate two or more rendered videos from out/<slug>.mp4 (along with their shifted .srt and .vtt subtitles when present) into out/<out_slug>.mp4 via FFmpeg. Fails closed if any input MP4 is missing, slugs are invalid, FFmpeg is missing, or out/<out_slug>.mp4 exists and overwrite=false.",
        "annotations": {
            "title": "Merge Rendered Videos",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "out_slug": {"type": "string", "description": "Output slug for out/<out_slug>.mp4 (lowercase letters, digits, _ or -)"},
                "clip_slugs": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 2,
                    "description": "Ordered list of 2 or more existing video slugs in out/ to concatenate",
                },
                "overwrite": {"type": "boolean", "default": False, "description": "Allow replacing an existing out/<out_slug>.mp4 (default false refuses)"},
            },
            "required": ["out_slug", "clip_slugs"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_slide_clip",
        "description": "Render a single slide into a short animated video clip (MP4 or palette-optimized GIF) to inspect motion, 3D rotation, transitions, or karaoke timing without rendering the whole deck. Requires Node.js + Remotion (and FFmpeg for GIF). Use preview_stills for a faster static PNG check, or render_deck for the full video. Writes to out/<slug>_<slide_id>[_draft].mp4 (or .gif), overwriting any prior clip for that slide.",
        "annotations": {
            "title": "Render Single Slide Clip (MP4 / GIF)",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Path to the deck JSON file inside decks/ (e.g. decks/radar-pro.json)"},
                "slide_id": {"type": "string", "description": "Exact slide id to render (e.g. s3)"},
                "format": {"type": "string", "enum": ["mp4", "gif"], "default": "mp4", "description": "Output clip format: mp4 (default) or gif (two-pass FFmpeg palette GIF)"},
                "draft": {"type": "boolean", "default": True, "description": "When true (default), render at fast draft resolution; when false, render full resolution"},
                "skip_tts": {"type": "boolean", "default": False, "description": "Reuse existing timeline/WAV files instead of regenerating TTS"},
                "gif_fps": {"type": "integer", "minimum": 5, "maximum": 30, "default": 12, "description": "Frame rate for GIF output (ignored when format=mp4)"},
                "gif_width": {"type": "integer", "minimum": 240, "maximum": 1280, "default": 640, "description": "Width in pixels for GIF output, aspect kept (ignored when format=mp4)"},
            },
            "required": ["deck", "slide_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "export_otio",
        "description": "Export a DUP Presenter deck to a standard OpenTimelineIO (.otio) JSON timeline for DaVinci Resolve, Adobe Premiere Pro, Kdenlive, or Final Cut NLE workflows. Includes V1 slide clips (linked to out/<slug>.mp4 when rendered), SMPTE_Dissolve transitions, color-coded chapter markers, A1 narration WAV clips, and optional A2 music/ambient bed. Uses frame-exact timing from src/generated/deck_resolved.json ONLY when it matches this deck; otherwise reports timing_source='estimated' (or fails closed when require_resolved=true). Refuses to overwrite an existing .otio file unless overwrite=true.",
        "annotations": {
            "title": "Export OpenTimelineIO (.otio) Timeline",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Path to the deck JSON file inside decks/ (e.g. decks/dup-protocol.json)"},
                "out": {"type": "string", "description": "Optional output path ending in .otio (default: out/<slug>.otio)"},
                "overwrite": {"type": "boolean", "default": False, "description": "Allow replacing an existing .otio file (default false refuses)"},
                "require_resolved": {"type": "boolean", "default": False, "description": "When true, fail closed unless src/generated/deck_resolved.json matches this exact deck"},
                "include_music": {"type": "boolean", "default": True, "description": "Include A2 music/ambient track when present (default true)"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_brands",
        "description": "List all reusable Brand Kits available in config/brands/*.json (ID, name, description, brand label, theme, aspect, caption_style). Use this read-only tool before apply_brand_kit or before setting brand_kit on a new deck.",
        "annotations": {
            "title": "List Brand Kits",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "apply_brand_kit",
        "description": "Apply a reusable Brand Kit from config/brands/<brand_kit>.json to an existing deck inside decks/. Dry-run by default (write=false): validates the updated deck and reports planned field changes without modifying the file. Explicit deck settings are preserved unless override_existing=true. Fails closed on unknown brand_kit IDs, invalid slugs, or schema violations. Call list_brands first to inspect available kits.",
        "annotations": {
            "title": "Apply Brand Kit to Deck",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Path to the deck JSON file inside decks/ (e.g. decks/radar-pro.json)"},
                "brand_kit": {"type": "string", "description": "Brand Kit ID from list_brands (e.g. dup-labs, investor-clean, dev-launch)"},
                "override_existing": {"type": "boolean", "default": False, "description": "When true, overwrite explicit deck fields with kit values; when false (default), only fill missing fields"},
                "write": {"type": "boolean", "default": False, "description": "When true, atomically save the updated deck; when false (default), dry-run only"},
            },
            "required": ["deck", "brand_kit"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_actors",
        "description": "List all registered 3D actors (public/actors/*.glb) and studio stages (public/stages/*.glb) from config/actor_catalog.json, including honest GLB capability tiers (full_rig_morph, rigged, morph_actor, static_actor), embedded animation clip names, morph targets, and default TTS voices. Read-only and idempotent. Call this before authoring a cinema_stage multi-voice 3D dialogue slide, or read the dup://catalog/actors resource.",
        "annotations": {
            "title": "List 3D Actors & Stages",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "export_blender_stage",
        "description": "Export a validated cinema_stage slide into a self-contained headless Blender Cycles/EEVEE script (scene.py + scene_manifest.json) with glTF actors, 3-point studio lighting, camera cuts, and ARKit/viseme Shape Key animation. Dry-run by default (write=false, render=false). Set write=true to write scene files into work/blender/, and optionally render=true to run local headless Blender (fails closed if Blender is not installed).",
        "annotations": {
            "title": "Export Cinema Stage to Blender",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Path to the deck JSON file inside decks/ (e.g. decks/cinema-stage-demo.json)"},
                "slide_id": {"type": "string", "description": "Optional cinema_stage slide id (defaults to the first cinema_stage slide in the deck)"},
                "engine": {"type": "string", "enum": ["eevee", "cycles"], "default": "eevee", "description": "Blender render engine: eevee (fast) or cycles (path-traced)"},
                "device": {"type": "string", "enum": ["auto", "gpu", "cpu"], "default": "auto", "description": "Cycles compute device: auto (OPTIX/CUDA/HIP/ONEAPI/METAL with CPU fallback), gpu (fail-closed if no GPU), or cpu"},
                "samples": {"type": "integer", "minimum": 1, "maximum": 512, "default": 32, "description": "Render sample count (1-512)"},
                "still_frame": {"type": "integer", "minimum": 0, "description": "Optional 0-based frame index to render a single PNG still instead of full MP4"},
                "frame_range": {"type": "array", "items": {"type": "integer", "minimum": 0}, "minItems": 2, "maxItems": 2, "description": "Optional inclusive 0-based [start, end] frame range for partial clip renders (mutually exclusive with still_frame)"},
                "write": {"type": "boolean", "default": False, "description": "When true, write scene.py and scene_manifest.json under work/blender/; when false (default), dry-run only"},
                "render": {"type": "boolean", "default": False, "description": "When true (requires write=true), invoke local headless Blender immediately; fails closed if Blender is unavailable"},
                "master": {"type": "boolean", "default": False, "description": "When true with render=true (animation), run broadcast H.264 + ASS speaker/karaoke overlays + -16 LUFS loudnorm + fail-closed Media QA into out/"},
                "burn_captions": {"type": "boolean", "default": True, "description": "When master=true, burn speaker badge and karaoke captions via libass (default true)"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "run_batch_factory",
        "description": "Multi-Lang Batch Factory for ONE source deck → many artifacts under work/batch/<slug>/: RU/EN deck variants, 9:16 Shorts, .otio NLE timelines, offline cover PNGs, SHA-256 batch_manifest.json. Dry-run default (dry_run=true). Not plan_video_pack (that only returns a plan JSON with no writes). Not build_publish_pack (that writes YouTube/social text after a single render into out/). Use when you need a language/format matrix; use translate_deck for a single RU↔EN deck file; use render_deck for one MP4.",
        "annotations": {
            "title": "Run Multi-Lang Batch Factory",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "description": "Path to source deck JSON inside decks/ (e.g. decks/radar-pro.json)"},
                "langs": {"type": "array", "items": {"type": "string", "enum": ["ru", "en"]}, "description": "Target languages (e.g. ['ru', 'en']); defaults to source deck language"},
                "include_short": {"type": "boolean", "default": True, "description": "Generate 9:16 vertical Short cutdown per ready language"},
                "include_otio": {"type": "boolean", "default": True, "description": "Export OpenTimelineIO (.otio) timelines for main and short decks"},
                "include_thumbnails": {"type": "boolean", "default": True, "description": "Render offline 1280x720 + 1080x1920 PNG cover cards and Remotion thumbnail props"},
                "translate": {"type": "boolean", "default": False, "description": "Translate missing languages via translate_deck.py (fails closed if LLM key/Ollama is unavailable)"},
                "offline_only": {"type": "boolean", "default": False, "description": "When translate=true, restrict translation to local Ollama only"},
                "render": {"type": "boolean", "default": False, "description": "When dry_run=false, also run build_deck.py full MP4 renders (off by default)"},
                "dry_run": {"type": "boolean", "default": True, "description": "When true (default), validate and return the batch plan without writing files"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_music_catalog",
        "description": "Read-only inspection of local music tracks in assets/music/ with DSP passports (duration_sec, bpm_est, energy, drop_sec, mood, license) plus available procedural slide.sfx library names and valid music_cue actions. Call before directing per-slide music_cue (mute / boost / switch / continue) or slide.sfx accents.",
        "annotations": {
            "title": "List Music Catalog & SFX Library",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "mood": {
                    "type": "string",
                    "description": "Optional mood filter (epic, calm, cyber, comedy, tension, corporate, cinematic)",
                },
            },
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
    "list_assets": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "public_dir": _STR,
            "kind": _STR,
            "total": _INT,
            "truncated": _BOOL,
            "assets": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"path": _STR, "kind": _STR, "bytes": _INT},
                    "required": ["path", "kind", "bytes"],
                },
            },
        },
        "required": ["ok", "public_dir", "kind", "total", "truncated", "assets"],
    },
    "import_markdown": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "written": _BOOL,
            "slug": _STR,
            "path": _STR,
            "slides": _INT,
            "slide_ids": _STR_LIST,
        },
        "required": ["ok", "written", "slug", "path", "slides", "slide_ids"],
    },
    "translate_deck": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "written": _BOOL,
            "slug": _STR,
            "lang": _STR,
            "path": _STR,
            "slides": _INT,
        },
        "required": ["ok", "written", "slug", "lang", "path", "slides"],
    },
    "storyboard_status": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "slug": _STR,
            "status": _OBJ,
        },
        "required": ["ok", "slug", "status"],
    },
    "merge_videos": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "out_slug": _STR,
            "mp4": _STR,
            "bytes": _INT,
            "clips": _STR_LIST,
        },
        "required": ["ok", "out_slug", "mp4", "bytes", "clips"],
    },
    "render_slide_clip": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "slug": _STR,
            "slide_id": _STR,
            "format": _STR,
            "path": _STR,
            "bytes": _INT,
            "mp4_path": _STR,
        },
        "required": ["ok", "slug", "slide_id", "format", "path", "bytes", "mp4_path"],
    },
    "export_otio": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "path": _STR,
            "bytes": _INT,
            "slug": _STR,
            "fps": {"type": "number"},
            "total_frames": _INT,
            "total_seconds": {"type": "number"},
            "timing_source": _STR,
            "rendered_mp4_linked": _BOOL,
            "video_clips": _INT,
            "audio_clips": _INT,
            "markers": _INT,
            "tracks": _INT,
        },
        "required": [
            "ok",
            "path",
            "bytes",
            "slug",
            "fps",
            "total_frames",
            "total_seconds",
            "timing_source",
            "rendered_mp4_linked",
            "video_clips",
            "audio_clips",
            "markers",
            "tracks",
        ],
    },
    "list_brands": {
        "type": "object",
        "properties": {
            "count": _INT,
            "brands": {"type": "array", "items": _OBJ},
        },
        "required": ["count", "brands"],
    },
    "apply_brand_kit": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "written": _BOOL,
            "path": _STR,
            "brand_kit": _STR,
            "override_existing": _BOOL,
            "changes": _STR_LIST,
        },
        "required": ["ok", "written", "path", "brand_kit", "override_existing", "changes"],
    },
    "list_actors": {
        "type": "object",
        "properties": {
            "schema": _STR,
            "actors_count": _INT,
            "stages_count": _INT,
            "actors": {"type": "array", "items": _OBJ},
            "stages": {"type": "array", "items": _OBJ},
            "blender": _OBJ,
        },
        "required": ["schema", "actors_count", "stages_count", "actors", "stages"],
    },
    "export_blender_stage": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "dry_run": _BOOL,
            "slug": _STR,
            "slide_id": _STR,
            "engine": _STR,
            "device": _STR,
            "samples": _INT,
            "still_frame": {"type": ["integer", "null"]},
            "frame_range": {"type": ["array", "null"]},
            "timing_source": _STR,
            "actors_count": _INT,
            "turns_count": _INT,
            "has_visemes": _BOOL,
            "script_path": _STR,
            "manifest_path": _STR,
            "out_media": _STR,
            "blender": _OBJ,
            "command": _STR_LIST,
            "rendered": _BOOL,
            "master": {"type": ["object", "null"]},
        },
        "required": [
            "ok",
            "dry_run",
            "slug",
            "slide_id",
            "engine",
            "samples",
            "timing_source",
            "actors_count",
            "turns_count",
            "script_path",
            "manifest_path",
            "out_media",
            "blender",
            "rendered",
        ],
    },
    "run_batch_factory": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "dry_run": _BOOL,
            "source_slug": _STR,
            "source_lang": _STR,
            "source_deck": _STR,
            "requested_langs": _STR_LIST,
            "batch_dir": _STR,
            "manifest_path": _STR,
            "generated_at_utc": _STR,
            "variants": {"type": "array", "items": _OBJ},
            "artifacts": {"type": "array", "items": _OBJ},
            "artifacts_count": _INT,
        },
        "required": [
            "ok",
            "dry_run",
            "source_slug",
            "source_lang",
            "requested_langs",
            "batch_dir",
            "manifest_path",
            "variants",
            "artifacts",
            "artifacts_count",
        ],
    },
    "list_music_catalog": {
        "type": "object",
        "properties": {
            "schema": _STR,
            "tracks_count": _INT,
            "tracks": {"type": "array", "items": _OBJ},
            "allowed_moods": _STR_LIST,
            "music_cue_actions": _STR_LIST,
            "sfx_library": _STR_LIST,
        },
        "required": [
            "schema",
            "tracks_count",
            "tracks",
            "allowed_moods",
            "music_cue_actions",
            "sfx_library",
        ],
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
        _lazy_import("build_deck", feature="audit_deck_claims").validate_deck(deck)
        return audit_deck(deck, repo_root=Path(arguments["repo"]))

    if name == "make_short_cutdown":
        dp = _resolve_path(arguments["deck"])
        deck = json.loads(dp.read_text(encoding="utf-8"))
        mc = _lazy_import("make_cutdown", feature="make_short_cutdown")
        short = mc.build_short_cutdown(deck, max_slides=int(arguments.get("max_slides", 4)))
        saved = None
        if arguments.get("write"):
            out_p = ROOT / "decks" / f"{short['slug']}.json"
            out_p.write_text(json.dumps(short, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            saved = str(out_p)
        return {"slug": short["slug"], "aspect": short["aspect"], "slides": len(short["slides"]), "saved": saved}

    if name == "run_media_qa":
        mp4 = _resolve_path(arguments["mp4"])
        mqa = _lazy_import("media_qa", feature="run_media_qa")
        qa_quality = arguments.get("quality")
        if qa_quality is not None:
            qa_quality = str(qa_quality).strip().lower()
            if qa_quality not in ("standard", "high", "uhd"):
                raise ValueError("quality must be standard|high|uhd")
        return mqa.run_media_qa(
            mp4,
            expect_loudnorm=bool(arguments.get("expect_loudnorm", True)),
            quality=qa_quality,
        )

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

    if name == "cinema_oneshot":
        co = _lazy_import("cinema_oneshot", feature="cinema_oneshot")
        if arguments.get("budget") is None:
            raise ValueError("cinema_oneshot requires budget (credit limit)")
        return co.run_oneshot(
            str(arguments["topic"]),
            slug=str(arguments["slug"]),
            duration_sec=int(arguments.get("duration") or 20),
            provider=str(arguments.get("provider") or "auto"),
            tier=str(arguments.get("tier") or "previs"),
            mode=str(arguments.get("mode") or "stitched"),
            keep_native_audio=bool(arguments.get("keep_native_audio", False)),
            approve_all=bool(arguments.get("approve_all", False)),
            offline_only=bool(arguments.get("offline_only", False)),
            render=bool(arguments.get("render", False)),
            hq=bool(arguments.get("hq", False)),
            lang=str(arguments.get("lang") or "ru"),
            budget=int(arguments["budget"]),
            plan_source=str(arguments.get("plan_source") or "template"),
            plan_script=arguments.get("plan_script"),
            ref_pack=str(arguments.get("ref_pack") or "").strip() or None,
        )

    if name == "generate_ideas":
        ie = _lazy_import("idea_engine", feature="generate_ideas")
        return ie.generate_ideas(
            str(arguments["topic"]),
            lang=str(arguments.get("lang") or "ru"),
            genre=str(arguments.get("genre") or "all"),
            count=int(arguments.get("count") or 5),
            mode=str(arguments.get("mode") or "template"),
            multi_agent=bool(arguments.get("multi_agent", False)),
        )

    if name == "idea_to_deck":
        ie = _lazy_import("idea_engine", feature="idea_to_deck")
        deck, deck_path = ie.write_idea_deck(
            arguments["idea"],
            ROOT / "decks",
            slug=str(arguments.get("slug") or ""),
            overwrite=bool(arguments.get("overwrite", False)),
        )
        return {"ok": True, "slug": deck["slug"], "path": str(deck_path), "slides": len(deck["slides"])}

    if name == "critique_deck":
        ie = _lazy_import("idea_engine", feature="critique_deck")
        deck = json.loads(_resolve_path(arguments["deck"]).read_text(encoding="utf-8"))
        return ie.critique_deck(deck, lang=str(arguments.get("lang") or ""))

    if name == "auto_fix_deck":
        ie = _lazy_import("idea_engine", feature="auto_fix_deck")
        dp = _resolve_path(arguments["deck"])
        deck = json.loads(dp.read_text(encoding="utf-8"))
        fixed, changes = ie.auto_fix_deck(deck)
        if bool(arguments.get("write", False)):
            dp.write_text(json.dumps(fixed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"ok": True, "changes": changes, "critique": ie.critique_deck(fixed), "written": bool(arguments.get("write", False))}

    if name == "plan_video_pack":
        vp = _lazy_import("video_pack", feature="plan_video_pack")
        return vp.plan_video_pack(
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

    if name == "list_assets":
        return _list_assets(
            kind=str(arguments.get("kind") or "all"),
            limit=int(arguments.get("limit") or 100),
        )

    if name == "import_markdown":
        return _import_markdown(
            markdown=str(arguments.get("markdown") or ""),
            write=bool(arguments.get("write", False)),
            overwrite=bool(arguments.get("overwrite", False)),
        )

    if name == "translate_deck":
        return _translate_deck(
            deck_arg=str(arguments.get("deck") or ""),
            target_lang=str(arguments.get("target_lang") or ""),
            write=bool(arguments.get("write", False)),
            overwrite=bool(arguments.get("overwrite", False)),
            offline_only=bool(arguments.get("offline_only", False)),
        )

    if name == "storyboard_status":
        return _storyboard_status(str(arguments.get("slug") or ""))

    if name == "merge_videos":
        return _merge_videos(
            out_slug=str(arguments.get("out_slug") or ""),
            clip_slugs=list(arguments.get("clip_slugs") or []),
            overwrite=bool(arguments.get("overwrite", False)),
        )

    if name == "render_slide_clip":
        return _render_slide_clip(
            _resolve_path(arguments["deck"]),
            slide_id=str(arguments.get("slide_id") or "").strip(),
            fmt=str(arguments.get("format") or "mp4").strip().lower(),
            draft=bool(arguments.get("draft", True)),
            skip_tts=bool(arguments.get("skip_tts", False)),
            gif_fps=int(arguments.get("gif_fps") or 12),
            gif_width=int(arguments.get("gif_width") or 640),
        )

    if name == "export_otio":
        return _export_otio(
            deck_arg=str(arguments.get("deck") or ""),
            out_arg=str(arguments.get("out") or "").strip(),
            overwrite=bool(arguments.get("overwrite", False)),
            require_resolved=bool(arguments.get("require_resolved", False)),
            include_music=bool(arguments.get("include_music", True)),
        )

    if name == "list_brands":
        return _list_brands()

    if name == "apply_brand_kit":
        return _apply_brand_kit(
            deck_arg=str(arguments.get("deck") or ""),
            brand_kit=str(arguments.get("brand_kit") or "").strip(),
            override_existing=bool(arguments.get("override_existing", False)),
            write=bool(arguments.get("write", False)),
        )

    if name == "list_actors":
        return _list_actors()

    if name == "export_blender_stage":
        raw_sf = arguments.get("still_frame")
        raw_fr = arguments.get("frame_range")
        return _export_blender_stage(
            deck_arg=str(arguments.get("deck") or ""),
            slide_id=str(arguments.get("slide_id")).strip() if arguments.get("slide_id") else None,
            engine=str(arguments.get("engine") or "eevee"),
            device=str(arguments.get("device") or "auto"),
            samples=int(arguments.get("samples", 32)),
            still_frame=int(raw_sf) if raw_sf is not None else None,
            frame_range=list(raw_fr) if raw_fr is not None else None,
            write=bool(arguments.get("write", False)),
            render=bool(arguments.get("render", False)),
            master=bool(arguments.get("master", False)),
            burn_captions=bool(arguments.get("burn_captions", True)),
        )

    if name == "run_batch_factory":
        raw_langs = arguments.get("langs")
        return _run_batch_factory(
            deck_arg=str(arguments.get("deck") or ""),
            langs=[str(x) for x in raw_langs] if isinstance(raw_langs, list) else None,
            include_short=bool(arguments.get("include_short", True)),
            include_otio=bool(arguments.get("include_otio", True)),
            include_thumbnails=bool(arguments.get("include_thumbnails", True)),
            translate=bool(arguments.get("translate", False)),
            offline_only=bool(arguments.get("offline_only", False)),
            render=bool(arguments.get("render", False)),
            dry_run=bool(arguments.get("dry_run", True)),
        )

    if name == "list_music_catalog":
        raw_mood = arguments.get("mood")
        return _list_music_catalog(mood=str(raw_mood).strip().lower() if raw_mood else None)

    raise ValueError(f"Unknown tool: {name}")


def _slide_edit_response(path: Path, deck: dict, *, written: bool, **extra) -> dict:
    se = _lazy_import("slide_edit", feature="slide_edit")
    ids = se.slide_ids(deck)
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
    se = _lazy_import("slide_edit", feature=name)
    path = se.resolve_deck_file(DECKS_DIR, str(arguments.get("deck") or ""))
    deck = se.load_deck_file(path)
    slide_id = str(arguments.get("slide_id") or "")
    write = bool(arguments.get("write", False))

    if name == "get_slide":
        got = se.get_slide(deck, slide_id)
        return {"ok": True, "path": f"decks/{path.name}", **got, "slide_ids": se.slide_ids(deck)}

    if name == "update_slide":
        patch = arguments.get("patch")
        new_deck = se.update_slide(deck, slide_id, patch if isinstance(patch, dict) else {})
        changed = sorted(str(k) for k in patch)
    elif name == "insert_slide":
        slide = arguments.get("slide")
        new_deck = se.insert_slide(deck, slide if isinstance(slide, dict) else {}, str(arguments.get("after_id") or ""))
        slide_id = str(slide.get("id", "")) if isinstance(slide, dict) else ""
        changed = []
    elif name == "remove_slide":
        removed = se.get_slide(deck, slide_id)["slide"]
        new_deck = se.remove_slide(deck, slide_id)
        changed = []
    else:  # move_slide
        if "to_index" not in arguments:
            raise se.SlideEditError("to_index is required")
        new_deck = se.move_slide(deck, slide_id, arguments.get("to_index"))
        changed = []

    if write:
        se.write_deck_atomic(path, new_deck)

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
        {"uri": RESOURCE_ACTORS, "name": "actors", "title": "3D Actors & Stages Catalog", "mimeType": "application/json",
         "description": "Registered 3D actors and stages for cinema_stage slides (config/actor_catalog.json) with GLB capabilities."},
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
        bd = _lazy_import("build_deck", feature=RESOURCE_TEMPLATES)
        text = json.dumps(sorted(bd.ALLOWED_TYPES), ensure_ascii=False, indent=2)
        mime = "application/json"
    elif uri == RESOURCE_ACTORS:
        ac = _lazy_import("actor_catalog", feature=RESOURCE_ACTORS)
        text = json.dumps(ac.list_catalog_with_status(ensure_starters=True), ensure_ascii=False, indent=2)
        mime = "application/json"
    elif uri == RESOURCE_DECK_SCHEMA:
        if not DECK_SCHEMA_DOC.is_file():
            raise ResourceNotFound(uri)
        text = DECK_SCHEMA_DOC.read_text(encoding="utf-8")
        mime = "text/markdown"
    elif uri.startswith(DECK_URI_PREFIX):
        se = _lazy_import("slide_edit", feature=uri)
        try:
            path = se.resolve_deck_file(DECKS_DIR, uri[len(DECK_URI_PREFIX):])
        except se.SlideEditError as exc:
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
    _lazy_import("build_deck", feature="preview_stills").validate_deck(json.loads(deck_path.read_text(encoding="utf-8")))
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


_ASSET_EXT_KIND: dict[str, str] = {
    ".glb": "glb",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
    ".mp4": "video",
    ".webm": "video",
    ".mov": "video",
    ".wav": "audio",
    ".mp3": "audio",
    ".ogg": "audio",
    ".m4a": "audio",
}


def _list_assets(*, kind: str = "all", limit: int = 100) -> dict:
    """List local media assets under public/ as relative POSIX paths, skipping public/tts/."""
    if kind not in {"all", "glb", "image", "video", "audio"}:
        raise ValueError(f"unsupported asset kind {kind!r}; expected all|glb|image|video|audio")
    limit = max(1, min(500, int(limit)))
    assets: list[dict] = []
    if PUBLIC_DIR.is_dir():
        for p in sorted(PUBLIC_DIR.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(PUBLIC_DIR)
            if rel.parts and rel.parts[0].lower() == "tts":
                continue
            item_kind = _ASSET_EXT_KIND.get(p.suffix.lower())
            if item_kind is None:
                continue
            if kind != "all" and item_kind != kind:
                continue
            assets.append({
                "path": rel.as_posix(),
                "kind": item_kind,
                "bytes": p.stat().st_size,
            })
    total = len(assets)
    truncated = total > limit
    return {
        "ok": True,
        "public_dir": str(PUBLIC_DIR),
        "kind": kind,
        "total": total,
        "truncated": truncated,
        "assets": assets[:limit],
    }


def _import_markdown(*, markdown: str, write: bool = False, overwrite: bool = False) -> dict:
    """Parse and validate Markdown into a deck JSON; write to decks/<slug>.json only when write=True."""
    from md_deck import DECK_SLUG_RE, MAX_MARKDOWN_BYTES, MarkdownDeckExists, MarkdownImportError

    if not markdown.strip():
        raise ValueError("markdown must be a non-empty string")
    if len(markdown.encode("utf-8")) > MAX_MARKDOWN_BYTES:
        raise ValueError(f"Markdown is larger than {MAX_MARKDOWN_BYTES // 1000} KB")

    if write:
        deck = write_deck_from_markdown(markdown, DECKS_DIR, overwrite=overwrite)
    else:
        deck = parse_markdown_deck(markdown)
        slug = str(deck.get("slug", ""))
        if not DECK_SLUG_RE.match(slug):
            raise MarkdownImportError(f"unsafe or empty slug {slug!r} (use letters, digits, '_' or '-')")
        _lazy_import("build_deck", feature="import_markdown").validate_deck(deck, check_assets=False)
        target = DECKS_DIR / f"{slug}.json"
        if target.exists() and not overwrite:
            raise MarkdownDeckExists(f"deck {slug!r} already exists; pass overwrite=true or change slug")

    slug = str(deck["slug"])
    return {
        "ok": True,
        "written": write,
        "slug": slug,
        "path": f"decks/{slug}.json",
        "slides": len(deck.get("slides") or []),
        "slide_ids": [str(s.get("id", "")) for s in (deck.get("slides") or []) if isinstance(s, dict)],
    }


def translate_deck_obj(deck: dict, *, target_lang: str, offline_only: bool = False) -> dict:
    """Lazy wrapper around translate_deck.translate_deck (keeps mcp_server startup stdlib-only and patchable)."""
    td = _lazy_import("translate_deck", feature="translate_deck")
    return td.translate_deck(deck, target_lang=target_lang, offline_only=offline_only)


def _translate_deck(
    *,
    deck_arg: str,
    target_lang: str,
    write: bool = False,
    overwrite: bool = False,
    offline_only: bool = False,
) -> dict:
    """Translate a deck between RU and EN via translate_deck.py; fails closed before LLM on overwrite conflict."""
    if target_lang not in {"en", "ru"}:
        raise ValueError(f"unsupported target_lang {target_lang!r}; use 'en' or 'ru'")
    se = _lazy_import("slide_edit", feature="translate_deck")
    src_path = se.resolve_deck_file(DECKS_DIR, deck_arg)
    deck = se.load_deck_file(src_path)
    base_slug = re.sub(r"-(en|ru)$", "", str(deck["slug"]))
    out_slug = _safe_slug(f"{base_slug}-{target_lang}")
    out_path = DECKS_DIR / f"{out_slug}.json"
    if write and out_path.exists() and not overwrite:
        raise ValueError(f"translated deck {out_path.name!r} already exists; pass overwrite=true to replace")

    translated = translate_deck_obj(deck, target_lang=target_lang, offline_only=offline_only)
    if write:
        se.write_deck_atomic(out_path, translated)
    return {
        "ok": True,
        "written": write,
        "slug": str(translated["slug"]),
        "lang": target_lang,
        "path": f"decks/{out_path.name}",
        "slides": len(translated.get("slides") or []),
    }


def _storyboard_status(slug: str) -> dict:
    """Return storyboard publish gate view for a deck slug."""
    clean = _safe_slug(slug.strip())
    view = storyboard_view(clean, root=ROOT)
    return {
        "ok": True,
        "slug": clean,
        "status": view,
    }


def _merge_videos(*, out_slug: str, clip_slugs: list[str], overwrite: bool = False) -> dict:
    """Concatenate rendered MP4s from out/ into out/<out_slug>.mp4 via merge_videos.py."""
    clean_out = _safe_slug(out_slug.strip())
    if not isinstance(clip_slugs, list) or len(clip_slugs) < 2:
        raise ValueError("clip_slugs must contain at least 2 video slugs")
    clean_clips = [_safe_slug(str(s).strip()) for s in clip_slugs]
    out_mp4 = ROOT / "out" / f"{clean_out}.mp4"
    if out_mp4.exists() and not overwrite:
        raise ValueError(f"output video {out_mp4.name!r} already exists; pass overwrite=true to replace")
    for s in clean_clips:
        src_mp4 = ROOT / "out" / f"{s}.mp4"
        if not src_mp4.is_file():
            raise ValueError(f"input video not found: out/{s}.mp4")
    merged = merge_mp4_videos(clean_out, clean_clips)
    return {
        "ok": True,
        "out_slug": clean_out,
        "mp4": str(merged),
        "bytes": merged.stat().st_size,
        "clips": clean_clips,
    }


def _mp4_to_gif(mp4_path: Path, gif_path: Path, *, fps: int, width: int) -> Path:
    """Convert an MP4 clip to a two-pass palette-optimized GIF via FFmpeg."""
    ffmpeg = find_ffmpeg_bin("ffmpeg")
    work_dir = ROOT / "work" / "gif_tmp"
    work_dir.mkdir(parents=True, exist_ok=True)
    palette = work_dir / f"{mp4_path.stem}_{os.getpid()}_palette.png"
    # Use -r instead of the 'fps=' lavfi filter so minimal FFmpeg builds (e.g. Remotion's bundled binary) work cleanly.
    scale_filter = f"scale={width}:-1:flags=lanczos"
    try:
        p1 = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(mp4_path),
                "-r",
                str(fps),
                "-vf",
                f"{scale_filter},palettegen=stats_mode=diff",
                str(palette),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
        if p1.returncode != 0:
            raise ValueError(f"ffmpeg palettegen failed (exit {p1.returncode}): {p1.stderr[-400:]}")
        p2 = subprocess.run(
            [
                ffmpeg,
                "-y",
                "-i",
                str(mp4_path),
                "-i",
                str(palette),
                "-lavfi",
                f"{scale_filter} [x]; [x][1:v] paletteuse=dither=bayer:bayer_scale=5",
                "-r",
                str(fps),
                str(gif_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=180,
        )
        if p2.returncode != 0:
            raise ValueError(f"ffmpeg paletteuse failed (exit {p2.returncode}): {p2.stderr[-400:]}")
    finally:
        palette.unlink(missing_ok=True)
    return gif_path


def _render_slide_clip(
    deck_path: Path,
    *,
    slide_id: str,
    fmt: str = "mp4",
    draft: bool = True,
    skip_tts: bool = False,
    gif_fps: int = 12,
    gif_width: int = 640,
) -> dict:
    """Render one slide into a short MP4 or palette-optimized GIF clip."""
    _require_render_toolchain()
    if fmt not in {"mp4", "gif"}:
        raise ValueError(f"unsupported clip format {fmt!r}; expected 'mp4' or 'gif'")
    if not slide_id or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", slide_id):
        raise ValueError(f"invalid slide_id {slide_id!r}")
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    _lazy_import("build_deck", feature="render_slide_clip").validate_deck(deck)
    ids = [str(s.get("id", "")) for s in (deck.get("slides") or []) if isinstance(s, dict)]
    if slide_id not in ids:
        raise ValueError(f"slide_id {slide_id!r} not found in deck; available: {ids}")
    if fmt == "gif":
        # Verify ffmpeg before spending time rendering MP4.
        find_ffmpeg_bin("ffmpeg")

    gif_fps = max(5, min(30, int(gif_fps)))
    gif_width = max(240, min(1280, int(gif_width)))

    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "build_deck.py"),
        str(deck_path),
        "--only-slide",
        slide_id,
        "--render",
        "--overwrite",
    ]
    if draft:
        cmd.append("--draft")
    if skip_tts:
        cmd.append("--skip-tts")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    proc = subprocess.run(
        cmd,
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=PREVIEW_TIMEOUT_SEC,
        env=env,
    )
    if proc.returncode != 0:
        raise ValueError(f"slide clip render failed (exit {proc.returncode}): {proc.stderr[-800:]}")

    base_slug = str(deck["slug"])
    stem = f"{base_slug}_{slide_id}_draft" if draft else f"{base_slug}_{slide_id}"
    mp4_path = ROOT / "out" / f"{stem}.mp4"
    if not mp4_path.is_file():
        raise ValueError(f"expected rendered clip not found: {mp4_path}")

    out_path = mp4_path
    if fmt == "gif":
        out_path = _mp4_to_gif(mp4_path, ROOT / "out" / f"{stem}.gif", fps=gif_fps, width=gif_width)

    return {
        "ok": True,
        "slug": base_slug,
        "slide_id": slide_id,
        "format": fmt,
        "path": str(out_path),
        "bytes": out_path.stat().st_size,
        "mp4_path": str(mp4_path),
    }


def _export_otio(
    *,
    deck_arg: str,
    out_arg: str = "",
    overwrite: bool = False,
    require_resolved: bool = False,
    include_music: bool = True,
) -> dict:
    """Export a deck to OpenTimelineIO (.otio), confining output to ROOT/out when relative."""
    deck_path = _lazy_import("slide_edit", feature="export_otio").resolve_deck_file(DECKS_DIR, deck_arg)
    out_dir = ROOT / "out"
    out_path = _resolve_path(out_arg) if out_arg else None
    return export_otio_timeline(
        deck_path,
        out_path=out_path,
        overwrite=overwrite,
        require_resolved=require_resolved,
        include_music=include_music,
        resolved_path=ROOT / "src" / "generated" / "deck_resolved.json",
        out_dir=out_dir,
        public_dir=PUBLIC_DIR,
    )


def _list_brands() -> dict:
    """List all validated Brand Kits in config/brands/."""
    kits = list_brand_kits(brands_dir=ROOT / "config" / "brands")
    return {"count": len(kits), "brands": kits}


def _list_actors() -> dict:
    """List all registered 3D actors and studio stages from config/actor_catalog.json."""
    ac = _lazy_import("actor_catalog", feature="list_actors")
    bse = _lazy_import("blender_stage_export", feature="list_actors")
    cat = ac.list_catalog_with_status(ensure_starters=True)
    return {
        "schema": cat["schema"],
        "actors_count": len(cat["actors"]),
        "stages_count": len(cat["stages"]),
        "actors": cat["actors"],
        "stages": cat["stages"],
        "blender": bse.probe_blender(),
    }


def _list_music_catalog(*, mood: str | None = None) -> dict:
    """Read-only inspection of local music tracks (assets/music/) and procedural SFX library."""
    ml = _lazy_import("music_library", feature="list_music_catalog")
    md = _lazy_import("music_director", feature="list_music_catalog")
    sfx = _lazy_import("sfx_library", feature="list_music_catalog")
    if mood is not None and mood not in ml.ALLOWED_MOODS:
        raise ValueError(f"Unsupported mood {mood!r}; allowed: {sorted(ml.ALLOWED_MOODS)}")
    cat = ml.scan_music_library(ml.MUSIC_DIR, write=False)
    tracks = list(cat.get("tracks") or [])
    if mood is not None:
        tracks = [t for t in tracks if str(t.get("mood") or "").lower() == mood]
    return {
        "schema": str(cat.get("schema") or "dup-music-catalog/1"),
        "tracks_count": len(tracks),
        "tracks": tracks,
        "allowed_moods": sorted(ml.ALLOWED_MOODS),
        "music_cue_actions": sorted(md.MUSIC_CUE_ACTIONS),
        "sfx_library": sorted(sfx.LIBRARY_NAMES),
    }


def _export_blender_stage(
    *,
    deck_arg: str,
    slide_id: str | None = None,
    engine: str = "eevee",
    device: str = "auto",
    samples: int = 32,
    still_frame: int | None = None,
    frame_range: list[int] | None = None,
    write: bool = False,
    render: bool = False,
    master: bool = False,
    burn_captions: bool = True,
) -> dict:
    """Export (and optionally headless-render + broadcast-master) a cinema_stage slide for Blender."""
    se = _lazy_import("slide_edit", feature="export_blender_stage")
    bse = _lazy_import("blender_stage_export", feature="export_blender_stage")
    deck_path = se.resolve_deck_file(DECKS_DIR, deck_arg)
    try:
        return bse.export_blender_stage(
            deck_path,
            slide_id=slide_id,
            engine=engine,
            device=device,
            samples=samples,
            still_frame=still_frame,
            frame_range=frame_range,
            write=write,
            render=render,
            master=master,
            burn_captions=burn_captions,
            resolved_path=ROOT / "src" / "generated" / "deck_resolved.json",
        )
    except (bse.BlenderExportError, bse.BlenderNotFoundError) as exc:
        raise ValueError(str(exc)) from exc


def _run_batch_factory(
    *,
    deck_arg: str,
    langs: list[str] | None = None,
    include_short: bool = True,
    include_otio: bool = True,
    include_thumbnails: bool = True,
    translate: bool = False,
    offline_only: bool = False,
    render: bool = False,
    dry_run: bool = True,
) -> dict:
    """Run or plan the Multi-Lang Batch Factory for a validated deck inside decks/."""
    se = _lazy_import("slide_edit", feature="run_batch_factory")
    bf = _lazy_import("batch_factory", feature="run_batch_factory")
    deck_path = se.resolve_deck_file(DECKS_DIR, deck_arg)
    try:
        return bf.run_batch_factory(
            deck_path,
            langs=langs,
            include_short=include_short,
            include_otio=include_otio,
            include_thumbnails=include_thumbnails,
            translate=translate,
            offline_only=offline_only,
            render=render,
            dry_run=dry_run,
            decks_dir=DECKS_DIR,
        )
    except bf.BatchFactoryError as exc:
        raise ValueError(str(exc)) from exc


def _apply_brand_kit(
    *,
    deck_arg: str,
    brand_kit: str,
    override_existing: bool = False,
    write: bool = False,
) -> dict:
    """Apply a Brand Kit to a deck inside decks/ (dry-run unless write=True)."""
    se = _lazy_import("slide_edit", feature="apply_brand_kit")
    bd = _lazy_import("build_deck", feature="apply_brand_kit")
    deck_path = se.resolve_deck_file(DECKS_DIR, deck_arg)
    deck = se.load_deck_file(deck_path)
    updated, changes = apply_brand_kit_obj(
        deck,
        brand_kit,
        override_existing=override_existing,
        brands_dir=ROOT / "config" / "brands",
    )
    bd.validate_deck(updated, check_assets=False)
    if write:
        se.write_deck_atomic(deck_path, updated)
    return {
        "ok": True,
        "written": write,
        "path": f"decks/{deck_path.name}",
        "brand_kit": updated["brand_kit"],
        "override_existing": override_existing,
        "changes": changes,
    }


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


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if "--http" in args:
        import argparse

        ap = argparse.ArgumentParser(description="DUP Presenter MCP 2025-11-25 Server (stdio or Streamable HTTP)")
        ap.add_argument("--http", action="store_true", help="Serve MCP 2025-11-25 Streamable HTTP transport")
        ap.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1; non-loopback requires --bearer-token)")
        ap.add_argument("--port", type=int, default=8795, help="Bind port (default 8795)")
        ap.add_argument("--bearer-token", default="", help="Optional Bearer token (or set DUP_MCP_HTTP_TOKEN)")
        ap.add_argument("--allow-origin", action="append", default=[], help="Additional explicit CORS Origin to allow")
        parsed = ap.parse_args(args)
        try:
            return serve_mcp_http(
                handle_rpc_fn=handle_rpc,
                server_info=SERVER_INFO,
                tools_count=len(TOOLS),
                host=parsed.host,
                port=parsed.port,
                bearer_token=parsed.bearer_token or None,
                allowed_origins=tuple(parsed.allow_origin or ()),
            )
        except McpHttpSecurityError as exc:
            sys.stderr.write(f"[dup-presenter-mcp] ERROR: {exc}\n")
            return 2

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
