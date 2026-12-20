"""Minimal zero-dependency stdio MCP Server (JSON-RPC 2.0) for DUP Presenter.

Allows AI coding agents (Cursor, Claude Desktop, etc.) to inspect decks, audit claims
against source repos, generate 9:16 Short cutdowns, check Media QA, and manage the
pronunciation dictionary directly via standard MCP tool calls.

Run over stdio:
    python scripts/mcp_server.py
"""

from __future__ import annotations

import base64
import functools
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
HELP_GALLERY_DOC = ROOT / "docs" / "HELP_GALLERY.md"
HELP_GALLERY_INDEX = ROOT / "docs" / "help_gallery_index.json"
DECK_SCHEMA_JSON = ROOT / "schemas" / "deck.v1.schema.json"
# Stills are inlined as downscaled PNG copies (the originals stay on disk) within these bounds.
MAX_PREVIEW_IMAGES = 8
PREVIEW_MAX_SIDE = 1280
MAX_PREVIEW_IMAGE_BYTES = 1_500_000

SERVER_INFO = {"name": "dup-presenter-mcp", "version": "0.1.64"}  # must equal package.json version (tests/test_version_alignment.py)
PROTOCOL_VERSION = "2025-11-25"
SUPPORTED_PROTOCOL_VERSIONS = (PROTOCOL_VERSION, "2024-11-05")
# Negotiated per session on `initialize`. outputSchema / structuredContent / tasks exist only in 2025-11-25.
_SESSION: dict[str, str] = {"protocol": PROTOCOL_VERSION}
# Default agent surface: core (~18). Full catalog remains available via --profile full.
# Counts are locked by tests/test_mcp_profile.py — do not pad for Glama metrics.
CORE_TOOL_NAMES: frozenset[str] = frozenset({
    "list_decks",
    "get_slide",
    "update_slide",
    "import_markdown",
    "draft_from_prompt",
    "deck_doctor",
    "critique_deck",
    "audit_deck_claims",
    "preview_stills",
    "render_deck",
    "render_status",
    "run_media_qa",
    "build_publish_pack",
    "make_short_cutdown",
    "pronunciation_dictionary",
    "render_thumbnail",
    "storyboard_status",
    "list_assets",
})
# Module default is full so unit tests importing handle_rpc see the whole catalog.
# CLI / process entry (main) defaults to core — that is the agent-facing surface.
_PROFILE: str = "full"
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
RESOURCE_DECK_SCHEMA_JSON = "dup://schemas/deck.v1"
RESOURCE_HELP_GALLERY = "dup://docs/help-gallery"
RESOURCE_HELP_GALLERY_INDEX = "dup://catalog/help-gallery"
RESOURCE_MCP_PROFILES = "dup://catalog/mcp-profiles"
RESOURCE_MCP_CONTRACT = "dup://catalog/mcp-contract"
RESOURCE_MCP_SCORE = "dup://catalog/mcp-score"
RESOURCE_EXPLAIN = "dup://catalog/reason-codes-explain"
RESOURCE_NLE_BOUNDARY = "dup://docs/nle-boundary"
RESOURCE_SHOT_RECIPES = "dup://catalog/shot-recipes"
RESOURCE_CONTACT_SHEET_SCHEMA = "dup://schemas/contact-sheet-review.v1"
DECK_URI_PREFIX = "dup://decks/"
NLE_BOUNDARY_DOC = ROOT / "docs" / "NLE_PREVIEW.md"
SHOT_RECIPES_INDEX = ROOT / "config" / "shot_recipes" / "index.json"
CONTACT_SHEET_SCHEMA = ROOT / "schemas" / "contact_sheet_review.v1.schema.json"
JSONRPC_INVALID_PARAMS = -32602
JSONRPC_RESOURCE_NOT_FOUND = -32002

TOOLS = [
    {
        "name": "list_decks",
        "description": "Discovery entry: list decks/*.json with file, slug, lang, aspect, slides. Empty folder → decks:[]. Unreadable JSON stays as a per-item error field (list still returns). Sorted by filename. Call first so plan_video_pack, deck_doctor, critique_deck, and render_deck get exact paths. No arguments.",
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
        "description": "Brainstorm 1..7 video concepts (hook, genre, aspect, theme, slide blueprint) from a topic — writes nothing. mode=template is offline/deterministic; ollama|cloud|deepseek call an LLM and hard-refuse if backend/key missing (no silent template fallback). multi_agent=true fans out + judge consensus and needs ≥2 providers; refused in template mode. genre filters idea shape (all|versus_battle|deep_dive|product_launch|…). Use for new topics; for an existing deck use critique_deck. Next: pass one idea to idea_to_deck.",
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
        "description": "Materialize one generate_ideas idea as decks/<slug>.json (validated). Default overwrite=false → IdeaDeckExistsError if the file exists; overwrite=true replaces it. empty slug derives from idea title. Not for Markdown (use import_markdown). Next: deck_doctor → render_deck.",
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
        "description": "Director Advisor: score 0..100 plus add/remove/upgrade suggestions for creative/structure. Does not write the deck. lang overrides feedback language (else deck lang). Not technical readiness (deck_doctor) and not fact-check (audit_deck_claims). To apply the three safe fixes use auto_fix_deck.",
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
        "description": "Apply only three safe Director fixes: 9:16 bold captions, director_preset, missing outro_3d. write=false (default) previews {ok,changes,critique,written:false}; write=true saves in place. If nothing matches, changes=[] and the file stays untouched — not a substitute for deck_doctor errors. Run critique_deck first; deck_doctor before render_deck. Do not use for arbitrary schema repairs.",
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
        "description": "Read-only multi-format BUILD PLAN (no disk writes, no MP4). include_short / include_thumbnail / translate_to / preset only change the returned plan object. Use BEFORE render_deck to preview scope. Not build_publish_pack (post-render out/ social text). Not run_batch_factory (writes work/batch/). Single Short JSON → make_short_cutdown; cover PNG only → render_thumbnail.",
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
        "description": "Render one 1280×720 cover PNG via Remotion DupThumbnail to the required out path. Re-running with the same out overwrites that PNG (idempotent replace). Typical duration: seconds–low minutes (needs Node/Remotion). Missing title/subtitle/theme fall back from deck when provided. Cover only — not slide frames (preview_stills) and not MP4 (render_deck).",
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
        "description": "Fact-check deck claims against a real on-disk repo path (numbers, symbols, file:line, safety invariants). ok=false when claims are unverified (except runtime approximations). safety_warnings are advisory — they do not alone flip ok; treat them as diligence flags before publish. hard_ok reflects hard evidence failures. Not creative critique (critique_deck) and not schema readiness (deck_doctor). Call before publishing factual decks.",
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
        "description": "Build a validated ~60s 9:16 Short deck from a 16:9 source (≤max_slides, shortened copy, no new claims). write=false previews; write=true saves decks/<slug>-short.json and overwrites that Short file if it already exists. 'Validated' means the Short JSON passes the same deck schema checks as a normal deck. For one Short only — full 16:9 MP4 is render_deck; multi-lang matrix is run_batch_factory.",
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
        "description": "Fail-closed Media QA on an existing MP4: container/streams, LUFS/true-peak (when expect_loudnorm), dead-air, black/frozen frames. ok=false on hard check fails. Missing ffprobe/ffmpeg → isError (tool error), not ok:false. quality selects bitrate ceiling (standard/high/uhd) or omit to infer uhd from width>1920. When-not: do not call until render_status is finished and the MP4 exists. After PASS, optional build_publish_pack.",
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
        "description": "RU TTS pronunciation map in config/pronunciation.json (latin token → Cyrillic). No args = read. add= merges/upserts tokens (empty token/value dropped). When-not: EN-only decks, and not a substitute for regenerating TTS after script changes — call before render_deck when RU Edge/Silero misreads product names. Local file only; no cloud auth.",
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
        "description": "AFTER render: write YouTube chapters, social/LinkedIn copy, metadata.json under out/<slug>_* from deck_resolved.json (resolved path defaults to src/generated/deck_resolved.json). Re-run overwrites those same pack filenames. Does not render. Not plan_video_pack (pre-render plan). Not run_batch_factory (work/batch matrix). Prefer after run_media_qa PASS.",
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
        "description": "Technical pre-render diagnostics: schema, missing assets, EN Cyrillic leak, duration estimates, overwrite risk. Renders nothing. overwrite=true tells the doctor that replacing out/<slug>.mp4 is intentional — clears the overwrite-risk error that would otherwise block render_deck when that MP4 already exists. Run before render_deck. Not critique_deck (creative), not audit_deck_claims (facts), not storyboard_status (publish gate).",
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
                "overwrite": {"type": "boolean", "default": False, "description": "When true, do not flag overwrite-risk if out/<slug>.mp4 already exists (signals intentional replace to match render_deck overwrite=true). When false, existing MP4 is reported as an error blocking render."},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "skeleton_cinema_direct",
        "description": "Skeleton→Cinema director: Ollama/DeepSeek art-direct from Blender L0–L4 plates (+ optional depth/normal/edge control pack for Wan VACE). Writes work/skeleton_cinema_plan.json; optional apply_deck patches silicon deck VO/grade; optional gen via cinema_router (fal/runway/…) needs egress APPROVE. Prefer estimate_only=true before gen. Not a Remotion render (use render_deck) and not full oneshot (use cinema_oneshot).",
        "annotations": {
            "title": "Skeleton Cinema Director",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "llm": {
                    "type": "string",
                    "enum": ["auto", "ollama", "deepseek", "cloud"],
                    "default": "auto",
                    "description": "Art-director LLM backend: auto picks available local/cloud; ollama|deepseek|cloud force one",
                },
                "gen": {"type": "string", "default": "", "description": "Optional I2V provider fal|runway|kling|luma|veo|comfyui|auto; empty=plan only"},
                "tier": {
                    "type": "string",
                    "enum": ["previs", "hero"],
                    "default": "previs",
                    "description": "previs = draft plan/gen; hero = higher-res path (may require approve)",
                },
                "apply_deck": {"type": "boolean", "default": False, "description": "Patch decks/dup-presenter-silicon-inside.json from plan"},
                "handoff_comfy": {"type": "boolean", "default": True, "description": "Write work/comfy_vace_handoff.json"},
                "budget": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "Optional spend ceiling in cinema credits when gen is set; refuse if estimate exceeds budget",
                },
                "estimate_only": {
                    "type": "boolean",
                    "default": False,
                    "description": "Plan + credit estimate only — skip gen/apply_deck writes that spend. Prefer before a real gen run.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "cinema_oneshot",
        "description": "Paid cloud Cinema Oneshot: topic + budget build a mini-blockbuster cinema_clip deck (planner beats → keyframes → first-last-frame / long_take or chain image-to-video → optional master). Use when you want one continuous cloud clip path — not ordinary Remotion-only render_deck / piece-by-piece plan_video_pack. Prefer MCP Tasks or console JobRunner 202 so the client does not block for minutes. Re-run with the same slug reuses/overwrites public/cinema/<slug>/ artifacts for that slug. Fails closed without keys, egress APPROVE, or budget. C2PA is receipt JSON only (not embedded in the MP4). hq implies render. offline_only refuses all cloud generation.",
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
                "budget": {"type": "integer", "minimum": 1, "description": "Mandatory spend ceiling in cinema credits for this run; refuse start when estimate exceeds budget. Ambiguous post-submit may keep the reservation (no silent refund)."},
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
                "plan_source": {"type": "string", "enum": ["template", "script", "llm"], "default": "llm", "description": "llm=free-form default; script=operator beats JSON; template=fixed disaster (opt-in)"},
                "plan_script": {"type": "string", "description": "JSON beats string when plan_source=script"},
                "ref_pack": {"type": "string", "description": "Optional assets/oneshot_refs pack id (identity stills; multi-ref lock not claimed unless claim_identity_lock)"},
                "claim_identity_lock": {"type": "boolean", "default": False, "description": "Refuse unless multi_ref_identity_lock verified_live; requires ref_pack"},
                "estimate_only": {
                    "type": "boolean",
                    "default": False,
                    "description": "Plan + credit estimate + budget gate only — no cloud spend. Prefer before a real oneshot.",
                },
                "idempotency_key": {
                    "type": "string",
                    "description": "Optional key: identical tool+args replay returns cached result (no re-spend). Different args with same key → refuse.",
                },
            },
            "required": ["topic", "slug", "budget"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_deck",
        "description": "Start a full Remotion MP4 render in the background (TTS+master unless skip_tts reuses WAVs). dry_run=true (default false) runs deck_doctor + returns estimates without spawning the build. Refuses if deck_doctor would error, or if out/<slug>.mp4 exists and overwrite=false. Returns {started,pid,log,mp4,...}. Poll every ~2–5s with render_status until finished, then run_media_qa. Not for NLE handoff (export_otio), cover-only (render_thumbnail), or paid cloud oneshot (cinema_oneshot).",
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
                "dry_run": {
                    "type": "boolean",
                    "default": False,
                    "description": "When true, run deck_doctor and return estimates only — do not start the background render",
                },
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_status",
        "description": "Poll a render_deck job by slug. status=not_started|running|finished; exit_code null while running; includes mp4_exists/bytes and last ~12 log lines. Safe to poll every 2–5s (full decks often take many minutes). Unknown/never-started slug → not_started, not isError. Between render_deck and run_media_qa only — does not start renders.",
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
        "description": "Render still PNGs into out/<slug>_stills/ before a long MP4 (multi-angle look). Synchronous — full decks can take up to ~15 minutes; only_slide=sN is much faster. Re-run overwrites stills for that slug/slide. If Remotion fails mid-batch, expect isError / incomplete folder (no silent partial-success claim). include_images inlines ≤8 downscaled PNGs (rest images_omitted). Video → render_deck; cover → render_thumbnail.",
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
        "description": "Read one slide by id (e.g. s5) from a decks/*.json path. isError if path outside decks/, unreadable, or unknown slide_id. When-not: not for PNG/MP4 extraction — use preview_stills / render_slide_clip / render_deck. Call before update_slide to inspect fields.",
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
        "description": "Shallow-merge patch into one existing slide. A null value removes that field (destructiveHint); id cannot change. write=false dry-run; write=true atomic save after validate_deck (missing assets → refuse, no write). Sisters: insert_slide add, remove_slide delete, move_slide reorder. Prefer get_slide first. Patch must be non-empty and must not include id.",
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
        "description": "Insert a complete slide object. after_id=\"\" inserts first; otherwise insert after that id. Slide needs unique id + type-required fields; validate_deck failure → no write. write=false dry-run; write=true atomic save. Not for edits (update_slide) or reorder (move_slide).",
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
        "description": "Delete one slide by id; refuses removing the last slide. write=false dry-run returns removed_slide for restore via insert_slide; write=true atomic save. Prefer update_slide to edit fields or move_slide to reorder without deleting.",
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
        "description": "Reorder one slide: to_index is the final 0-based index (0..slide_count-1). Content unchanged. slide_id format matches deck ids (usually s1, s2, …). isError on unknown id or out-of-range index. write=false dry-run; write=true atomic. Alternative delete+insert loses neighbors' relative intent — prefer this tool for reorder only.",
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
        "description": "Inventory public/ media as relative paths for slide fields (model3d.model, image, clip, audio). kind filters all|glb|image|video|audio; limit caps rows (truncated=true if more). Skips public/tts/. Empty kind match → empty list. When-not: not a stock/Coverr search (media catalog / broll APIs). Call before insert_slide/update_slide so paths validate.",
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
        "description": "Convert Markdown (YAML front matter + ## [hero_3d|outro_3d|kpi|timeline] headings) into a validated deck JSON. write=false dry-run; write=true → decks/<slug>.json. Refuses unsafe slug, unknown keys/types (with line #), >300KB, or existing file unless overwrite=true. markdown param carries the full document — grammar is fail-closed at parse time. For JSON ideas use idea_to_deck instead.",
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
        "description": "Translate one deck RU↔EN (preserves slide ids, metrics, numbers, schema). EN output with leftover Cyrillic → fail-closed. offline_only=true forces local Ollama only (no cloud LLM). write=false dry-run; write=true → decks/<base>-<target_lang>.json (needs overwrite=true to replace). When-not: multi-lang Short+.otio matrix → run_batch_factory; planning without writes → plan_video_pack.",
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
                "target_lang": {
                    "type": "string",
                    "enum": ["en", "ru", "de", "es", "fr", "pt", "zh"],
                    "description": "Target language: en/ru primary; de/es/fr/pt/zh via Edge TTS (egress)",
                },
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
        "description": "Inspect SHA-256 storyboard publish gate for slug (= decks/<slug>.json stem). Reports whether a draft build exists, whether storyboard hash matches the current deck, and whether master render is approved. Missing gate artifacts → not-approved / absent fields (not a silent pass). Call before master renders when storyboard gating is enabled; not a substitute for deck_doctor.",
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
        "description": "FFmpeg-concat already-rendered out/<slug>.mp4 clips (ordered clip_slugs, ≥2) into out/<out_slug>.mp4; shifts sidecar .srt/.vtt when present. Use when stitching finished masters — not instead of render_deck, make_short_cutdown, or cinema_oneshot. Fails if any input MP4 missing, bad slug, no FFmpeg, or out exists and overwrite=false. Re-run with overwrite=true replaces the merged MP4.",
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
        "description": "Render one slide as animated MP4 or GIF to inspect motion/karaoke without a full deck render. format=gif uses gif_fps/gif_width (ignored for mp4); draft=true (default) faster lower-res; skip_tts reuses WAVs. Overwrites out/<slug>_<slide_id>[_draft].mp4|.gif. Needs Node/Remotion (+FFmpeg for GIF). Faster static check → preview_stills; full film → render_deck.",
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
        "description": "Export an OpenTimelineIO .otio timeline for Resolve/Premiere/Kdenlive/FCP (clips, dissolves, chapter markers, narration WAVs, optional music). Use for NLE handoff — not a substitute for render_deck master MP4. Frame-exact timing only if deck_resolved.json matches this deck; else timing_source=estimated, or refuse when require_resolved=true. overwrite=false refuses existing .otio.",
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
        "description": "List Brand Kits from config/brands/*.json (id, name, theme, aspect, caption_style, …), sorted by id. Empty catalog → []. When-not: does not mutate decks — call apply_brand_kit to apply. Use before branding a new or existing deck.",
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
        "description": "Apply config/brands/<brand_kit>.json onto a decks/*.json file. dry_run=true (default) or write=false reports planned field diffs; dry_run=false / write=true atomic save. override_existing=false only fills missing keys; true overwrites explicit deck fields with kit values. Unknown brand_kit / schema fail → no write. Call list_brands first. When-not: not for creative critique or render.",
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
                "write": {"type": "boolean", "default": False, "description": "When true, atomically save the updated deck; when false (default), dry-run only. Prefer dry_run for new clients."},
                "dry_run": {"type": "boolean", "default": True, "description": "When true (default), plan only; when false, write. If both dry_run and write are set, write=true wins only when dry_run=false."},
            },
            "required": ["deck", "brand_kit"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_actors",
        "description": "List registered 3D actors/stages from config/actor_catalog.json (GLB paths, capability tiers full_rig_morph|rigged|morph_actor|static_actor, clips, morphs, default voices). Empty catalog → empty lists. When-not: does not export/render — use before authoring cinema_stage dialogue, or read dup://catalog/actors. For Blender Cycles export use export_blender_stage.",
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
        "description": "Export one cinema_stage slide to a headless Blender EEVEE/Cycles package (scene.py + scene_manifest.json under work/blender/<slug>_<slide>/). Use for photoreal Cycles/EEVEE stills or Blender MP4 — not a Remotion render_deck substitute. Cross-params: render=true requires write=true; master=true requires render=true (broadcast H.264+LUFS+QA). write=true overwrites scene files in that work/blender folder. still_frame and frame_range are mutually exclusive. Fails closed if Blender missing when render=true. Prefer list_actors first.",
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
        "description": "Multi-lang/format matrix for ONE source deck → work/batch/<slug>/ (RU/EN variants, Shorts, .otio, cover PNGs, SHA-256 batch_manifest.json). dry_run=true (default) plans only. dry_run=false writes/reuses that batch folder (re-run refreshes artifacts in place; destructiveHint because it rewrites batch outputs, idempotent for the same inputs). render=true requires dry_run=false. Not plan_video_pack (no writes). Not build_publish_pack (out/ social after one render). Single RU↔EN file → translate_deck; one MP4 → render_deck.",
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
        "description": "List local assets/music tracks with DSP passports (duration_sec, bpm_est, energy, drop_sec, mood, license) plus procedural slide.sfx names and valid music_cue actions (continue|mute|boost|switch). Optional mood filters server-side to matching passport mood (epic|calm|cyber|comedy|tension|corporate|cinematic); omit mood to return the full catalog. Empty match → empty tracks list. Call before setting per-slide music_cue / sfx.",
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
                    "description": "Optional server-side mood filter against each track's passport.mood (epic|calm|cyber|comedy|tension|corporate|cinematic). Omit to return all tracks; unknown mood → empty tracks list.",
                },
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "import_office",
        "description": "Import a local .pptx (stdlib zip/XML) or .pdf (optional pypdf) into a validated Presenter deck. write=false dry-run returns slug/slides; write=true saves decks/<slug>.json and refuses existing files unless overwrite=true. Layout is text-only hero_3d conversion — not a pixel-perfect PowerPoint port. When-not: Markdown → import_markdown; JSON ideas → idea_to_deck. Always review before render_deck.",
        "annotations": {
            "title": "Import PPTX/PDF Deck",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "source": {"type": "string", "minLength": 1, "description": "Path to .pptx or .pdf (absolute or repo-relative)"},
                "slug": {"type": "string", "description": "Optional deck slug; default derived from filename stem"},
                "lang": {"type": "string", "enum": ["en", "ru"], "default": "en", "description": "Deck language for default voice"},
                "write": {"type": "boolean", "default": False, "description": "When true, write decks/<slug>.json"},
                "overwrite": {"type": "boolean", "default": False, "description": "Allow replacing an existing deck when write=true"},
            },
            "required": ["source"],
            "additionalProperties": False,
        },
    },
    {
        "name": "export_pptx",
        "description": "Export a Presenter deck to an editable PPTX twin (stdlib OOXML). Title/subtitle/bullets on slides; voice_text in speaker notes. Text twin only — not Remotion layout parity. Default out/out/<slug>.pptx; refuses existing unless overwrite=true. Inverse of import_office. When-not: NLE timeline → export_otio; SCORM zip → scorm pack path.",
        "annotations": {
            "title": "Export PPTX Twin",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "deck": {"type": "string", "minLength": 1, "description": "Deck slug or path to decks/<slug>.json"},
                "out": {"type": "string", "description": "Optional output .pptx path (default out/<slug>.pptx)"},
                "overwrite": {"type": "boolean", "default": False, "description": "Allow replacing an existing PPTX"},
            },
            "required": ["deck"],
            "additionalProperties": False,
        },
    },
    {
        "name": "draft_from_prompt",
        "description": "One-line prompt or .md/.txt file → validated Presenter deck + deck_doctor duration/render estimates. Default mode=template (offline deterministic). LLM modes (ollama/cloud/deepseek) fail closed — never silent template fallback. write=true saves decks/<slug>.json. When-not: existing JSON ideas → idea_to_deck; Office → import_office; full project facts plan → plan_deck.",
        "annotations": {
            "title": "Draft Deck From Prompt",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "One-line brief / topic"},
                "file": {"type": "string", "description": "Optional .md/.txt path instead of prompt"},
                "lang": {"type": "string", "enum": ["en", "ru"], "default": "en", "description": "Deck/VO language"},
                "genre": {
                    "type": "string",
                    "default": "investor_pitch",
                    "description": "Idea Engine genre id (e.g. investor_pitch, short_60s, tech_explainer)",
                },
                "mode": {
                    "type": "string",
                    "enum": ["template", "ollama", "cloud", "deepseek"],
                    "default": "template",
                    "description": "template=offline deterministic; LLM modes fail closed",
                },
                "slug": {"type": "string", "description": "Optional deck slug when write=true"},
                "write": {"type": "boolean", "default": False, "description": "Write decks/<slug>.json when true"},
                "overwrite": {"type": "boolean", "default": False, "description": "Allow replacing an existing deck file"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "course_pack",
        "description": "Build a course/lesson pack manifest from one or more decks (VideoASCode-style). Writes out/courses/<course_id>/course_manifest.json + lesson JSON copies. split_slides=true turns each body slide into a mini-deck lesson. render_lessons=true opt-in runs build_deck --render per lesson (slow). Does not claim masters exist unless out/<slug>.mp4 is on disk. When-not: SCORM zip → scorm pack; single MP4 → render_deck.",
        "annotations": {
            "title": "Course Lesson Pack",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "course_id": {"type": "string", "minLength": 1, "description": "Course slug id under out/courses/"},
                "decks": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 1,
                    "description": "Deck slugs or paths",
                },
                "title": {"type": "string", "description": "Human course title (default: prettified course_id)"},
                "split_slides": {
                    "type": "boolean",
                    "default": False,
                    "description": "When true, split each deck into per-slide mini-lessons",
                },
                "overwrite": {
                    "type": "boolean",
                    "default": False,
                    "description": "Allow overwriting existing lesson deck JSON files",
                },
                "render_lessons": {
                    "type": "boolean",
                    "default": False,
                    "description": "Opt-in: run build_deck --render for each lesson (slow)",
                },
            },
            "required": ["course_id", "decks"],
            "additionalProperties": False,
        },
    },
    {
        "name": "transcript_cut",
        "description": "Descript-like cut: mode=subsequence (default) deletes words from caption timings that remain a keep-order subsequence; mode=asr_realign uses faster-whisper word timestamps (lab-grade phonetic). dry_run=true returns keep intervals only; dry_run=false requires src+dest and ffmpeg concat (audio|video). Refuses reorder/insert. When-not: caption retime/warp_audio → build_deck path; full Short → make_short_cutdown; energy windows → find_semantic_shorts.",
        "annotations": {
            "title": "Transcript Word-Delete Cut",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "captions": {"type": "array", "description": "Caption cues with words[{w,start,end}] or start_sec/end_sec/text (required for mode=subsequence)"},
                "edited_text": {"type": "string", "minLength": 1, "description": "Edited transcript (deletions only; keep order)"},
                "mode": {"type": "string", "enum": ["subsequence", "asr_realign"], "default": "subsequence", "description": "subsequence=caption timings; asr_realign=faster-whisper (requires src)"},
                "dry_run": {"type": "boolean", "default": True, "description": "When true (default), return intervals only"},
                "src": {"type": "string", "description": "Source media (required for asr_realign and when dry_run=false)"},
                "dest": {"type": "string", "description": "Output media path when dry_run=false"},
                "kind": {"type": "string", "enum": ["audio", "video"], "default": "audio", "description": "Cut audio-only or A/V"},
                "asr_model": {"type": "string", "default": "base", "description": "faster-whisper model size when mode=asr_realign"},
                "asr_language": {"type": "string", "description": "Optional language hint for ASR"},
            },
            "required": ["edited_text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "screen_reframe",
        "description": "Screen-demo saliency plan or 9:16 render for UI recordings (motion energy + optional cursor-bright blob proxy). render=false (default) returns focus_x plan; render=true writes 1080x1920 via static crop at median motion focus. Face tracking stays in reframe_viral — this tool disables face track for honesty. Source must be 16:9. When-not: talking-head face track → external reframe_viral CLI; semantic Short windows → find_semantic_shorts.",
        "annotations": {
            "title": "Screen Saliency Reframe",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "src": {"type": "string", "minLength": 1, "description": "Path to 16:9 screen-demo MP4"},
                "start": {"type": "number", "default": 0, "description": "Window start seconds"},
                "duration": {"type": "number", "description": "Window duration seconds (default: full remaining, capped 180)"},
                "cursor_boost": {"type": "boolean", "default": True, "description": "Boost small bright motion blobs as cursor proxy"},
                "render": {"type": "boolean", "default": False, "description": "When true, render 9:16 MP4; when false, plan only"},
                "out": {"type": "string", "description": "Optional output path when render=true"},
            },
            "required": ["src"],
            "additionalProperties": False,
        },
    },
    {
        "name": "find_semantic_shorts",
        "description": "Hybrid Short window finder: RMS energy + caption keyword density (EN/RU CTA cues). Requires captions list or captions_path — refuses silent energy-only (use reframe_viral CLI for that). Returns top non-overlapping 30–60s windows with score/keyword_density. Honesty: proxy, not LLM semantics. When-not: transcript word-delete → transcript_cut; screen UI crop → screen_reframe; validated Short deck JSON → make_short_cutdown.",
        "annotations": {
            "title": "Find Semantic Short Windows",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "src": {"type": "string", "minLength": 1, "description": "Path to 16:9 master MP4"},
                "captions": {"type": "array", "description": "Inline caption cues with timings/words"},
                "captions_path": {"type": "string", "description": "Path to captions JSON (list or {captions:[...]})"},
                "length": {"type": "number", "default": 45, "description": "Clip length seconds (30..60)"},
                "clips": {"type": "integer", "default": 3, "minimum": 1, "maximum": 10, "description": "Top windows to return"},
            },
            "required": ["src"],
            "additionalProperties": False,
        },
    },
    {
        "name": "write_provenance_sidecar",
        "description": "Write <media>.provenance.json sidecar bound to SHA-256 of the file (C2PA-style provenance without binary Content Credentials embed). dry_run=true plans the sidecar payload without writing. overwrite=false refuses existing sidecar. claims are operator strings only — secrets keys in extra are refused. Honesty: c2pa_binary_embedded=false always. When-not: does not replace Media QA or render_deck; call after a finished out/<slug>.mp4.",
        "annotations": {
            "title": "Write Provenance Sidecar",
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "media": {"type": "string", "minLength": 1, "description": "Path to media file (e.g. out/slug.mp4)"},
                "claims": {"type": "array", "items": {"type": "string"}, "description": "Optional human claims to record"},
                "action": {"type": "string", "default": "render", "description": "Action label (render|cut|reframe|…)"},
                "overwrite": {"type": "boolean", "default": False, "description": "Replace existing sidecar"},
                "dry_run": {
                    "type": "boolean",
                    "default": False,
                    "description": "When true, return planned sidecar fields without writing the file",
                },
            },
            "required": ["media"],
            "additionalProperties": False,
        },
    },
    {
        "name": "avatar_lab_status",
        "description": "Read-only HeyGen BYO avatar lab readiness + last redacted receipt + cinema budget honesty (15×duration_sec vs daily cap). Does not call vendors or print API keys. verified_live follows on-disk evidence pack only. When-not: does not generate talking-heads — use scripts/heygen_phase2_lab.py after egress APPROVE; default hosts remain cinema_stage (docs/CINEMA_STAGE_HOSTS.md).",
        "annotations": {
            "title": "Avatar Lab Status",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        },
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_health",
        "description": "Read-only status of the 07 montage studio compute: power mode (local/free_cloud/paid_confirm), this PC (CPU/RAM, Intel QuickSync, rembg), the optional GPU worker (/health/ready → READY / BUSY / NOT_READY / UNAUTHORIZED / UNREACHABLE / DISCONNECTED; never probed in local mode), paid lock, result-cache size and recipe ids. Never prints the worker token. Call before studio_image_to_3d or studio_run_recipe. When-not: not a render/QA gate (use run_media_qa).",
        "annotations": {
            "title": "Studio Health",
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "studio_image_to_3d",
        "description": "Turn one picture of a 07 project into a GLB 3D model (TRELLIS when installed on the worker, else TripoSR) on the connected GPU worker and add it to the project media bin. GPU-only: no local fallback — refuses (isError) when the worker is not READY or power mode is local. Same picture again → result cache hit (no worker call) unless fresh=true. Give media (id from the bin) or image (repo-relative path; it is imported first). Next step: studio_run_recipe photo_3d_orbit or the 07 UI 3D tab. When-not: not for text-to-3D or deck slides (export_blender_stage).",
        "annotations": {
            "title": "Studio Image → 3D",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "07 project slug (lowercase letters, digits, hyphens), e.g. cmp-test"},
                "media": {"type": "string", "description": "Image media id already in the project bin, e.g. m_100bd895f0"},
                "image": {"type": "string", "description": "Alternative to media: repo-relative image path to import first, e.g. public/cinema/frame.png"},
                "fresh": {"type": "boolean", "default": False, "description": "Skip the result cache and recompute on the worker"},
            },
            "required": ["slug"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_run_recipe",
        "description": "Run a one-click 07 studio recipe and write the result into the project: photo_3d_orbit (picture → 3D on GPU worker → Blender orbit → Silero voice + subtitle), cutout_over_bg (remove background, lay object over a second picture), vertical_short (outpaint pictures to 9:16, one text line per scene → storyboard cards). A step that cannot run refuses before any work (no fake output). apply=false returns the plan only. Long recipes: prefer MCP Tasks. When-not: deck slides (render_deck) or final MP4 export (07 UI Export).",
        "annotations": {
            "title": "Studio Run Recipe",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "07 project slug, e.g. cmp-test"},
                "recipe": {"type": "string", "enum": ["photo_3d_orbit", "cutout_over_bg", "vertical_short"], "description": "Recipe id (see studio_health.recipes)"},
                "media": {"type": "array", "items": {"type": "string"}, "description": "Image media ids from the project bin, in order (object first for cutout_over_bg)"},
                "text": {"type": "string", "default": "", "description": "Voice-over/subtitle text; for vertical_short one line per scene"},
                "voice": {"type": "string", "default": "xenia", "description": "Silero voice id (xenia, baya, kseniya, aidar, eugene)"},
                "route": {"type": "string", "enum": ["auto", "local", "worker"], "default": "auto", "description": "Where to compute background removal: auto, this PC, or GPU worker"},
                "apply": {"type": "boolean", "default": True, "description": "Write clips/storyboard into the project (false = plan only)"},
                "at": {"type": "number", "description": "Timeline second to place clips at (default: end of the edit)"},
            },
            "required": ["slug", "recipe", "media"],
            "additionalProperties": False,
        },
    },
    {
        "name": "studio_run_graph",
        "description": "Run a 07 studio node graph (schema dup-presenter.studio-graph.v1) in topological order and write the result into the project. Give workflow (name of workflows/<name>.studio.json, e.g. default-photo-to-3d, photo-widescreen) or graph (inline object with nodes [{id,type,in,params}]). Node types: input, remove-bg, upscale, outpaint, image-to-3d, gen-video, gen-2d (text to picture: GPU worker FLUX.1-schnell with HF_TOKEN else SDXL-Turbo, or the free FLUX.1-schnell Hugging Face Space), model-to-clip, smooth, tts, timeline; params may use $1..$n (media ids), $text, $voice. The whole graph is validated first (cycles, dangling links, input kinds, GPU worker) and refuses before any work; each step reuses the SHA-256 result cache. apply=false returns the plan only. When-not: deck slides (render_deck) or final MP4 export (07 UI Export).",
        "annotations": {
            "title": "Studio Run Graph",
            "readOnlyHint": False,
            "destructiveHint": False,
            "idempotentHint": False,
            "openWorldHint": True,
        },
        "inputSchema": {
            "type": "object",
            "properties": {
                "slug": {"type": "string", "description": "07 project slug, e.g. cmp-test"},
                "workflow": {"type": "string", "description": "Workflow name in workflows/ (without .studio.json)"},
                "graph": {"type": "object", "description": "Inline graph {schema, title, nodes:[{id,type,in,params}]} instead of workflow"},
                "media": {"type": "array", "items": {"type": "string"}, "default": [], "description": "Media ids from the project bin for $1..$n, in order"},
                "text": {"type": "string", "default": "", "description": "Value for $text (voice-over / caption)"},
                "voice": {"type": "string", "default": "xenia", "description": "Value for $voice: Silero voice id (xenia, baya, kseniya, aidar, eugene)"},
                "route": {"type": "string", "enum": ["auto", "local", "worker"], "default": "auto", "description": "Where remove-bg/upscale compute: auto, this PC, or GPU worker"},
                "apply": {"type": "boolean", "default": True, "description": "Write clips into the project (false = plan only)"},
                "at": {"type": "number", "description": "Timeline second to place clips at (default: end of the edit)"},
            },
            "required": ["slug"],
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
            "dry_run": _BOOL,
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
    "import_office": {
        "type": "object",
        "properties": {"ok": _BOOL, "written": _BOOL, "slug": _STR, "slides": _INT, "path": _STR},
        "required": ["ok", "written", "slug", "slides"],
    },
    "export_pptx": {
        "type": "object",
        "properties": {"ok": _BOOL, "slug": _STR, "slides": _INT, "path": _STR, "bytes": _INT, "honesty": _STR},
        "required": ["ok", "slug", "slides", "path"],
    },
    "draft_from_prompt": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "slug": _STR,
            "slides": _INT,
            "written": _BOOL,
            "doctor": {"type": "object"},
            "honesty": _STR,
        },
        "required": ["ok", "slug", "slides"],
    },
    "course_pack": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "course_id": _STR,
            "lesson_count": _INT,
            "path": _STR,
            "honesty": _STR,
        },
        "required": ["ok", "course_id", "lesson_count", "path"],
    },
    "transcript_cut": {
        "type": "object",
        "properties": {"ok": _BOOL, "dry_run": _BOOL, "intervals": {"type": "array"}, "kept_sec": {"type": "number"}},
        "required": ["ok"],
    },
    "screen_reframe": {
        "type": "object",
        "properties": {"ok": _BOOL, "focus_x": {"type": "number"}, "mode": _STR, "honesty": _STR},
        "required": ["ok"],
    },
    "find_semantic_shorts": {
        "type": "object",
        "properties": {"ok": _BOOL, "method": _STR, "windows": {"type": "array"}, "honesty": _STR},
        "required": ["ok", "windows"],
    },
    "write_provenance_sidecar": {
        "type": "object",
        "properties": {"ok": _BOOL, "sidecar": _STR, "sha256": _STR, "c2pa_binary_embedded": _BOOL},
        "required": ["ok", "sidecar", "sha256", "c2pa_binary_embedded"],
    },
    "avatar_lab_status": {
        "type": "object",
        "properties": {
            "ok": _BOOL,
            "verified_live": _BOOL,
            "default": _BOOL,
            "honesty": _STR,
            "budget_honesty": _OBJ,
            "last_receipt": {"type": ["object", "null"]},
        },
        "required": ["ok", "verified_live", "default", "honesty"],
    },
    "studio_health": {
        "type": "object",
        "properties": {"ok": _BOOL, "mode": _STR, "local": _OBJ, "worker": _OBJ, "paid": _OBJ, "cache": _OBJ, "recipes": _STR_LIST, "workflows": _STR_LIST},
        "required": ["ok", "mode", "local", "worker", "paid"],
    },
    "studio_image_to_3d": {
        "type": "object",
        "properties": {"ok": _BOOL, "media": _STR, "file": _STR, "method": _STR, "cache": _STR},
        "required": ["ok", "media", "file"],
    },
    "studio_run_recipe": {
        "type": "object",
        "properties": {"ok": _BOOL, "recipe": _STR, "media": {"type": "array"}, "applied": {"type": ["object", "null"]}},
        "required": ["ok", "recipe", "media"],
    },
    "studio_run_graph": {
        "type": "object",
        "properties": {"ok": _BOOL, "graph": _STR, "order": {"type": "array"}, "media": {"type": "array"},
                       "outputs": {"type": "object"}, "applied": {"type": ["object", "null"]}},
        "required": ["ok", "order", "media"],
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


def _tool_list_decks(arguments: dict) -> dict:
    """MCP tool: list_decks."""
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


def _tool_audit_deck_claims(arguments: dict) -> dict:
    """MCP tool: audit_deck_claims."""
    dp = _resolve_path(arguments["deck"])
    deck = json.loads(dp.read_text(encoding="utf-8"))
    _lazy_import("build_deck", feature="audit_deck_claims").validate_deck(deck)
    return audit_deck(deck, repo_root=Path(arguments["repo"]))


def _tool_make_short_cutdown(arguments: dict) -> dict:
    """MCP tool: make_short_cutdown."""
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


def _tool_run_media_qa(arguments: dict) -> dict:
    """MCP tool: run_media_qa."""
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


def _tool_pronunciation_dictionary(arguments: dict) -> dict:
    """MCP tool: pronunciation_dictionary."""
    add_map = arguments.get("add")
    if isinstance(add_map, dict) and add_map:
        cur = load_pronunciation_overrides()
        cur.update({str(k).strip().lower(): str(v).strip() for k, v in add_map.items()})
        save_pronunciation_overrides(cur)
    return {"overrides": load_pronunciation_overrides(), "total_entries": len(get_latin_ru())}


def _tool_build_publish_pack(arguments: dict) -> dict:
    """MCP tool: build_publish_pack."""
    rp = _resolve_path(arguments.get("resolved") or "src/generated/deck_resolved.json")
    resolved = json.loads(rp.read_text(encoding="utf-8"))
    mp4 = ROOT / "out" / f"{resolved['slug']}.mp4"
    pack = build_publish_pack(resolved, mp4_path=mp4 if mp4.is_file() else None)
    return {k: str(v) for k, v in pack.items()}


def _tool_deck_doctor(arguments: dict) -> dict:
    """MCP tool: deck_doctor."""
    dp = _resolve_path(arguments["deck"])
    return load_and_diagnose(dp, overwrite=bool(arguments.get("overwrite", False)))


def _tool_render_deck(arguments: dict) -> dict:
    """MCP tool: render_deck."""
    return _start_render(
        _resolve_path(arguments["deck"]),
        skip_tts=bool(arguments.get("skip_tts", False)),
        overwrite=bool(arguments.get("overwrite", False)),
        dry_run=bool(arguments.get("dry_run", False)),
    )


def _tool_render_status(arguments: dict) -> dict:
    """MCP tool: render_status."""
    return _render_status(str(arguments["slug"]))


def _tool_preview_stills(arguments: dict) -> dict:
    """MCP tool: preview_stills."""
    return _preview_stills(
        _resolve_path(arguments["deck"]),
        only_slide=str(arguments.get("only_slide") or "").strip(),
        skip_tts=bool(arguments.get("skip_tts", False)),
        include_images=bool(arguments.get("include_images", False)),
    )


def _tool_slide_ops(arguments: dict, name: str) -> dict:
    """MCP tool: slide edit tools (get/update/insert/remove/move)."""
    return _handle_slide_tool(name, arguments)


def _tool_skeleton_cinema_direct(arguments: dict) -> dict:
    """MCP tool: skeleton_cinema_direct."""
    scd = _lazy_import("skeleton_cinema_director", feature="skeleton_cinema_direct")
    mc = _lazy_import("mcp_contract", feature="skeleton_cinema_direct")
    estimate_only = bool(arguments.get("estimate_only", False))
    llm = str(arguments.get("llm") or "auto")
    plan = scd.art_direct(llm)
    gen = str(arguments.get("gen") or "").strip()
    plan["generation"] = None
    # Rough credit estimate: 1 per shot when gen requested (honesty: not vendor invoice)
    shot_n = len(plan.get("shots") or [])
    estimate = max(1, shot_n) if gen else 0
    budget = arguments.get("budget")
    if gen and budget is not None:
        mc.paid_preflight("skeleton_cinema_direct", estimate=estimate, budget=int(budget))
    if gen and not estimate_only:
        plan["generation"] = scd.maybe_generate(plan, gen.lower(), str(arguments.get("tier") or "previs"))
    elif gen and estimate_only:
        plan["generation"] = {
            "skipped": True,
            "estimate_only": True,
            "estimate_credits": estimate,
            "provider": gen.lower(),
        }
    if arguments.get("apply_deck") and not estimate_only:
        plan["deck_patched_slides"] = scd.apply_plan_to_deck(plan)
    if (arguments.get("handoff_comfy", True) or scd._control_pack().get("ready")) and not estimate_only:
        hp = scd.write_comfy_handoff(plan)
        plan["comfy_handoff"] = str(hp)
    if not estimate_only:
        scd.OUT_PLAN.parent.mkdir(parents=True, exist_ok=True)
        scd.OUT_PLAN.write_text(
            __import__("json").dumps(plan, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    return {
        "ok": True,
        "estimate_only": estimate_only,
        "estimate_credits": estimate,
        "budget": budget,
        "title_ru": plan.get("title_ru"),
        "shots": shot_n,
        "llm_backend": plan.get("llm_backend"),
        "plan": str(scd.OUT_PLAN) if not estimate_only else None,
        "generation": plan.get("generation"),
        "comfy_handoff": plan.get("comfy_handoff"),
        "control_ready": (plan.get("control") or {}).get("ready"),
    }


def _tool_cinema_oneshot(arguments: dict) -> dict:
    """MCP tool: cinema_oneshot."""
    co = _lazy_import("cinema_oneshot", feature="cinema_oneshot")
    mc = _lazy_import("mcp_contract", feature="cinema_oneshot")
    if arguments.get("budget") is None:
        raise ValueError("cinema_oneshot requires budget (credit limit)")
    estimate_only = bool(arguments.get("estimate_only", False))
    idem_key = str(arguments.get("idempotency_key") or "").strip()
    args_fp = mc.args_fingerprint("cinema_oneshot", dict(arguments))
    if idem_key:
        cached = mc.lookup_idempotency(idem_key, tool="cinema_oneshot", args_fp=args_fp)
        if cached is not None:
            out = dict(cached.get("result") or {})
            out["idempotency_replay"] = True
            out["error_code"] = "MCP_IDEMPOTENCY_REPLAY"
            return out
    result = co.run_oneshot(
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
        plan_source=str(arguments.get("plan_source") or "llm"),
        plan_script=arguments.get("plan_script"),
        ref_pack=str(arguments.get("ref_pack") or "").strip() or None,
        claim_identity_lock=bool(arguments.get("claim_identity_lock", False)),
        estimate_only=estimate_only,
    )
    if idem_key and isinstance(result, dict):
        mc.store_idempotency(idem_key, tool="cinema_oneshot", args_fp=args_fp, result=result)
        result = {**result, "idempotency_stored": True}
    return result


def _tool_generate_ideas(arguments: dict) -> dict:
    """MCP tool: generate_ideas."""
    ie = _lazy_import("idea_engine", feature="generate_ideas")
    return ie.generate_ideas(
        str(arguments["topic"]),
        lang=str(arguments.get("lang") or "ru"),
        genre=str(arguments.get("genre") or "all"),
        count=int(arguments.get("count") or 5),
        mode=str(arguments.get("mode") or "template"),
        multi_agent=bool(arguments.get("multi_agent", False)),
    )


def _tool_idea_to_deck(arguments: dict) -> dict:
    """MCP tool: idea_to_deck."""
    ie = _lazy_import("idea_engine", feature="idea_to_deck")
    deck, deck_path = ie.write_idea_deck(
        arguments["idea"],
        ROOT / "decks",
        slug=str(arguments.get("slug") or ""),
        overwrite=bool(arguments.get("overwrite", False)),
    )
    return {"ok": True, "slug": deck["slug"], "path": str(deck_path), "slides": len(deck["slides"])}


def _tool_critique_deck(arguments: dict) -> dict:
    """MCP tool: critique_deck."""
    ie = _lazy_import("idea_engine", feature="critique_deck")
    deck = json.loads(_resolve_path(arguments["deck"]).read_text(encoding="utf-8"))
    return ie.critique_deck(deck, lang=str(arguments.get("lang") or ""))


def _tool_auto_fix_deck(arguments: dict) -> dict:
    """MCP tool: auto_fix_deck."""
    ie = _lazy_import("idea_engine", feature="auto_fix_deck")
    dp = _resolve_path(arguments["deck"])
    deck = json.loads(dp.read_text(encoding="utf-8"))
    fixed, changes = ie.auto_fix_deck(deck)
    if bool(arguments.get("write", False)):
        dp.write_text(json.dumps(fixed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "changes": changes, "critique": ie.critique_deck(fixed), "written": bool(arguments.get("write", False))}


def _tool_plan_video_pack(arguments: dict) -> dict:
    """MCP tool: plan_video_pack."""
    vp = _lazy_import("video_pack", feature="plan_video_pack")
    return vp.plan_video_pack(
        _resolve_path(arguments["deck"]),
        include_short=bool(arguments.get("include_short", True)),
        include_thumbnail=bool(arguments.get("include_thumbnail", True)),
        translate_to=str(arguments.get("translate_to") or ""),
        preset=str(arguments.get("preset") or ""),
    )


def _tool_render_thumbnail(arguments: dict) -> dict:
    """MCP tool: render_thumbnail."""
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


def _tool_list_assets(arguments: dict) -> dict:
    """MCP tool: list_assets."""
    return _list_assets(
        kind=str(arguments.get("kind") or "all"),
        limit=int(arguments.get("limit") or 100),
    )


def _tool_import_markdown(arguments: dict) -> dict:
    """MCP tool: import_markdown."""
    return _import_markdown(
        markdown=str(arguments.get("markdown") or ""),
        write=bool(arguments.get("write", False)),
        overwrite=bool(arguments.get("overwrite", False)),
    )


def _tool_translate_deck(arguments: dict) -> dict:
    """MCP tool: translate_deck."""
    return _translate_deck(
        deck_arg=str(arguments.get("deck") or ""),
        target_lang=str(arguments.get("target_lang") or ""),
        write=bool(arguments.get("write", False)),
        overwrite=bool(arguments.get("overwrite", False)),
        offline_only=bool(arguments.get("offline_only", False)),
    )


def _tool_storyboard_status(arguments: dict) -> dict:
    """MCP tool: storyboard_status."""
    return _storyboard_status(str(arguments.get("slug") or ""))


def _tool_merge_videos(arguments: dict) -> dict:
    """MCP tool: merge_videos."""
    return _merge_videos(
        out_slug=str(arguments.get("out_slug") or ""),
        clip_slugs=list(arguments.get("clip_slugs") or []),
        overwrite=bool(arguments.get("overwrite", False)),
    )


def _tool_render_slide_clip(arguments: dict) -> dict:
    """MCP tool: render_slide_clip."""
    return _render_slide_clip(
        _resolve_path(arguments["deck"]),
        slide_id=str(arguments.get("slide_id") or "").strip(),
        fmt=str(arguments.get("format") or "mp4").strip().lower(),
        draft=bool(arguments.get("draft", True)),
        skip_tts=bool(arguments.get("skip_tts", False)),
        gif_fps=int(arguments.get("gif_fps") or 12),
        gif_width=int(arguments.get("gif_width") or 640),
    )


def _tool_export_otio(arguments: dict) -> dict:
    """MCP tool: export_otio."""
    return _export_otio(
        deck_arg=str(arguments.get("deck") or ""),
        out_arg=str(arguments.get("out") or "").strip(),
        overwrite=bool(arguments.get("overwrite", False)),
        require_resolved=bool(arguments.get("require_resolved", False)),
        include_music=bool(arguments.get("include_music", True)),
    )


def _tool_list_brands(arguments: dict) -> dict:
    """MCP tool: list_brands."""
    return _list_brands()


def _tool_apply_brand_kit(arguments: dict) -> dict:
    """MCP tool: apply_brand_kit."""
    # Prefer dry_run when present; else legacy write=true. Default: dry (no write).
    if "dry_run" in arguments:
        do_write = not bool(arguments.get("dry_run"))
    else:
        do_write = bool(arguments.get("write", False))
    return _apply_brand_kit(
        deck_arg=str(arguments.get("deck") or ""),
        brand_kit=str(arguments.get("brand_kit") or "").strip(),
        override_existing=bool(arguments.get("override_existing", False)),
        write=do_write,
        dry_run=not do_write,
    )


def _tool_import_office(arguments: dict) -> dict:
    """MCP tool: import_office."""
    return _import_office(
        source=str(arguments.get("source") or ""),
        slug=str(arguments.get("slug") or "").strip() or None,
        lang=str(arguments.get("lang") or "en"),
        write=bool(arguments.get("write", False)),
        overwrite=bool(arguments.get("overwrite", False)),
    )


def _tool_export_pptx(arguments: dict) -> dict:
    """MCP tool: export_pptx."""
    return _export_pptx(
        deck=str(arguments.get("deck") or ""),
        out=str(arguments.get("out") or ""),
        overwrite=bool(arguments.get("overwrite", False)),
    )


def _tool_draft_from_prompt(arguments: dict) -> dict:
    """MCP tool: draft_from_prompt."""
    return _draft_from_prompt(
        prompt=str(arguments.get("prompt") or ""),
        file=str(arguments.get("file") or ""),
        lang=str(arguments.get("lang") or "en"),
        genre=str(arguments.get("genre") or "investor_pitch"),
        mode=str(arguments.get("mode") or "template"),
        slug=str(arguments.get("slug") or ""),
        write=bool(arguments.get("write", False)),
        overwrite=bool(arguments.get("overwrite", False)),
    )


def _tool_course_pack(arguments: dict) -> dict:
    """MCP tool: course_pack."""
    decks_arg = arguments.get("decks") or []
    if not isinstance(decks_arg, list):
        raise ValueError("decks must be an array of strings")
    return _course_pack(
        course_id=str(arguments.get("course_id") or ""),
        decks=[str(x) for x in decks_arg],
        title=str(arguments.get("title") or ""),
        split_slides=bool(arguments.get("split_slides", False)),
        overwrite=bool(arguments.get("overwrite", False)),
        render_lessons=bool(arguments.get("render_lessons", False)),
    )


def _tool_transcript_cut(arguments: dict) -> dict:
    """MCP tool: transcript_cut."""
    return _transcript_cut(
        captions=arguments.get("captions"),
        edited_text=str(arguments.get("edited_text") or ""),
        dry_run=bool(arguments.get("dry_run", True)),
        src=str(arguments.get("src") or "").strip(),
        dest=str(arguments.get("dest") or "").strip(),
        kind=str(arguments.get("kind") or "audio"),
        mode=str(arguments.get("mode") or "subsequence"),
        asr_model=str(arguments.get("asr_model") or "base"),
        asr_language=str(arguments.get("asr_language") or "").strip() or None,
    )


def _tool_screen_reframe(arguments: dict) -> dict:
    """MCP tool: screen_reframe."""
    return _screen_reframe(
        src=str(arguments.get("src") or ""),
        start=float(arguments.get("start", 0) or 0),
        duration=arguments.get("duration"),
        cursor_boost=bool(arguments.get("cursor_boost", True)),
        render=bool(arguments.get("render", False)),
        out=str(arguments.get("out") or "").strip() or None,
    )


def _tool_find_semantic_shorts(arguments: dict) -> dict:
    """MCP tool: find_semantic_shorts."""
    return _find_semantic_shorts(
        src=str(arguments.get("src") or ""),
        captions=arguments.get("captions"),
        captions_path=str(arguments.get("captions_path") or "").strip() or None,
        length=float(arguments.get("length") or 45),
        clips=int(arguments.get("clips") or 3),
    )


def _tool_write_provenance_sidecar(arguments: dict) -> dict:
    """MCP tool: write_provenance_sidecar."""
    return _write_provenance_sidecar(
        media=str(arguments.get("media") or ""),
        claims=arguments.get("claims") if isinstance(arguments.get("claims"), list) else [],
        action=str(arguments.get("action") or "render"),
        overwrite=bool(arguments.get("overwrite", False)),
        dry_run=bool(arguments.get("dry_run", False)),
    )


def _tool_avatar_lab_status(arguments: dict) -> dict:
    """MCP tool: avatar_lab_status."""
    lab = _lazy_import("avatar_lab", feature="avatar_lab_status")
    return lab.avatar_lab_status()


def _tool_studio_health(arguments: dict) -> dict:
    """MCP tool: studio_health."""
    tl = _lazy_import("timeline_studio", feature="studio_health")
    recipes = _lazy_import("studio_recipes", feature="studio_health")
    sg = _lazy_import("studio_graph", feature="studio_health")
    return {"ok": True, **tl.workers_status(), "cache": tl.result_cache.stats(), "recipes": list(recipes.RECIPES),
            "workflows": [w["id"] for w in sg.list_workflows()]}


def _tool_studio_image_to_3d(arguments: dict) -> dict:
    """MCP tool: studio_image_to_3d."""
    tl = _lazy_import("timeline_studio", feature="studio_image_to_3d")
    slug = tl.valid_slug(str(arguments.get("slug") or ""))
    mid = str(arguments.get("media") or "")
    if not mid:
        image = str(arguments.get("image") or "")
        if not image:
            raise ValueError("Give media (bin id) or image (repo-relative path)")
        tl.load_project(slug, create=True)
        mid = tl.import_media_path(slug, image)["id"]
    out = tl.fx_gpu(slug, mid, "image-to-3d", route="worker", fresh=bool(arguments.get("fresh", False)))
    return {"ok": True, "media": out["id"], "file": out["file"], "method": out.get("fx_method", ""),
            "cache": out.get("cache", ""), "project_dir": str(tl.TL_ROOT / slug)}


def _tool_studio_run_recipe(arguments: dict) -> dict:
    """MCP tool: studio_run_recipe."""
    tl = _lazy_import("timeline_studio", feature="studio_run_recipe")
    recipes = _lazy_import("studio_recipes", feature="studio_run_recipe")
    slug = tl.valid_slug(str(arguments.get("slug") or ""))
    ids = [str(x) for x in (arguments.get("media") or []) if isinstance(x, str)][:20]
    res = recipes.run_recipe(slug, str(arguments.get("recipe") or ""), ids, text=str(arguments.get("text") or "")[:4000],
                             voice=str(arguments.get("voice") or "xenia"), route=str(arguments.get("route") or "auto"))
    applied = None
    if arguments.get("apply", True):
        at = arguments.get("at")
        applied = recipes.apply_plan(slug, res, float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) else None)
    return {"ok": True, "recipe": res["recipe"],
            "media": [{"id": m["id"], "name": m.get("name", ""), "file": m.get("file", "")} for m in res.get("media", [])],
            "place": res.get("place"), "storyboard": res.get("storyboard"), "applied": applied}


def _tool_studio_run_graph(arguments: dict) -> dict:
    """MCP tool: studio_run_graph."""
    tl = _lazy_import("timeline_studio", feature="studio_run_graph")
    sg = _lazy_import("studio_graph", feature="studio_run_graph")
    recipes = _lazy_import("studio_recipes", feature="studio_run_graph")
    slug = tl.valid_slug(str(arguments.get("slug") or ""))
    if isinstance(arguments.get("graph"), dict):
        graph = arguments["graph"]
    elif arguments.get("workflow"):
        graph = sg.load_workflow(str(arguments["workflow"]))
    else:
        raise ValueError("give workflow (name in workflows/) or graph (inline object)")
    ids = [str(x) for x in (arguments.get("media") or []) if isinstance(x, str)][:20]
    res = sg.run_graph(slug, graph, ids, text=str(arguments.get("text") or "")[:4000],
                       voice=str(arguments.get("voice") or "xenia"), route=str(arguments.get("route") or "auto"))
    applied = None
    if arguments.get("apply", True):
        at = arguments.get("at")
        applied = recipes.apply_plan(slug, res, float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) else None)
    return {"ok": True, "graph": res["graph"], "order": res["order"],
            "media": [{"id": m["id"], "name": m.get("name", ""), "file": m.get("file", "")} for m in res.get("media", [])],
            "outputs": res["outputs"], "place": res["place"], "applied": applied}


def _tool_list_actors(arguments: dict) -> dict:
    """MCP tool: list_actors."""
    return _list_actors()


def _tool_export_blender_stage(arguments: dict) -> dict:
    """MCP tool: export_blender_stage."""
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


def _tool_run_batch_factory(arguments: dict) -> dict:
    """MCP tool: run_batch_factory."""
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


def _tool_list_music_catalog(arguments: dict) -> dict:
    """MCP tool: list_music_catalog."""
    raw_mood = arguments.get("mood")
    return _list_music_catalog(mood=str(raw_mood).strip().lower() if raw_mood else None)


_TOOL_HANDLERS: dict[str, Callable[[dict], dict]] = {
    "list_decks": _tool_list_decks,
    "audit_deck_claims": _tool_audit_deck_claims,
    "make_short_cutdown": _tool_make_short_cutdown,
    "run_media_qa": _tool_run_media_qa,
    "pronunciation_dictionary": _tool_pronunciation_dictionary,
    "build_publish_pack": _tool_build_publish_pack,
    "deck_doctor": _tool_deck_doctor,
    "render_deck": _tool_render_deck,
    "render_status": _tool_render_status,
    "preview_stills": _tool_preview_stills,
    "get_slide": functools.partial(_tool_slide_ops, name="get_slide"),
    "update_slide": functools.partial(_tool_slide_ops, name="update_slide"),
    "insert_slide": functools.partial(_tool_slide_ops, name="insert_slide"),
    "remove_slide": functools.partial(_tool_slide_ops, name="remove_slide"),
    "move_slide": functools.partial(_tool_slide_ops, name="move_slide"),
    "skeleton_cinema_direct": _tool_skeleton_cinema_direct,
    "cinema_oneshot": _tool_cinema_oneshot,
    "generate_ideas": _tool_generate_ideas,
    "idea_to_deck": _tool_idea_to_deck,
    "critique_deck": _tool_critique_deck,
    "auto_fix_deck": _tool_auto_fix_deck,
    "plan_video_pack": _tool_plan_video_pack,
    "render_thumbnail": _tool_render_thumbnail,
    "list_assets": _tool_list_assets,
    "import_markdown": _tool_import_markdown,
    "translate_deck": _tool_translate_deck,
    "storyboard_status": _tool_storyboard_status,
    "merge_videos": _tool_merge_videos,
    "render_slide_clip": _tool_render_slide_clip,
    "export_otio": _tool_export_otio,
    "list_brands": _tool_list_brands,
    "apply_brand_kit": _tool_apply_brand_kit,
    "import_office": _tool_import_office,
    "export_pptx": _tool_export_pptx,
    "draft_from_prompt": _tool_draft_from_prompt,
    "course_pack": _tool_course_pack,
    "transcript_cut": _tool_transcript_cut,
    "screen_reframe": _tool_screen_reframe,
    "find_semantic_shorts": _tool_find_semantic_shorts,
    "write_provenance_sidecar": _tool_write_provenance_sidecar,
    "avatar_lab_status": _tool_avatar_lab_status,
    "studio_health": _tool_studio_health,
    "studio_image_to_3d": _tool_studio_image_to_3d,
    "studio_run_recipe": _tool_studio_run_recipe,
    "studio_run_graph": _tool_studio_run_graph,
    "list_actors": _tool_list_actors,
    "export_blender_stage": _tool_export_blender_stage,
    "run_batch_factory": _tool_run_batch_factory,
    "list_music_catalog": _tool_list_music_catalog,
}


def handle_tool_call(name: str, arguments: dict) -> dict:
    handler = _TOOL_HANDLERS.get(name)
    if handler is None:
        raise ValueError(f"Unknown tool: {name}")
    return handler(arguments)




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
        "description": "Agent Video Factory path: brief/deck → draft_from_prompt → deck_doctor → preview_stills → render_deck → Media QA → publish pack. See docs/guides/AGENT_VIDEO_FACTORY.md.",
        "arguments": [
            {"name": "deck", "description": "Deck file inside decks/ (optional; empty means start from list_decks or draft_from_prompt)", "required": False},
            {"name": "brief", "description": "Optional one-line brief when no deck yet (Agent Video Factory)", "required": False},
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
        brief = args.get("brief", "").strip()
        if deck:
            start = f"Deck: {deck}."
        elif brief:
            start = (
                f"No deck yet. Brief: {brief!r}. "
                "Call draft_from_prompt (write:false first) or "
                "`python scripts/agent_video_factory.py` with a profile "
                "(product|pitch|changelog|short|lesson), then write after review."
            )
        else:
            start = (
                "No deck given: call list_decks, or start Agent Video Factory "
                "with draft_from_prompt / scripts/agent_video_factory.py from a brief."
            )
        return (
            f"Produce a DUP Presenter video via Agent Video Factory. {start}\n"
            "Follow docs/guides/AGENT_VIDEO_FACTORY.md and skills/.../rules/agent-video-factory.md.\n"
            "1. Ensure a deck exists (factory CLI --write applies Brand Kit + re-doctor; "
            "or draft_from_prompt write:true then apply_brand_kit).\n"
            "2. Run deck_doctor. Do not continue while ok=false.\n"
            "3. Run preview_stills (spot-check) before a long master render.\n"
            "4. Run render_deck (draft:true first), poll render_status until finished.\n"
            "5. Run run_media_qa. Publish only when ok=true and hard_fails=0.\n"
            "6. Optional: build_publish_pack / export_pptx / make_short_cutdown.\n"
            "Never claim ready without Media QA hard_fails=0 on that exact MP4. "
            "out/factory/<slug>/plan.json is planner evidence only — not QA PASS."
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
        {"uri": RESOURCE_DECK_SCHEMA_JSON, "name": "deck-schema-json", "title": "Deck JSON Schema v1", "mimeType": "application/schema+json",
         "description": "schemas/deck.v1.schema.json — machine schema for constrained decoding; validate_deck remains authority."},
        {"uri": RESOURCE_HELP_GALLERY, "name": "help-gallery", "title": "Help Gallery", "mimeType": "text/markdown",
         "description": "docs/HELP_GALLERY.md — slide types, themes, presets, MCP core/full, honesty."},
        {"uri": RESOURCE_HELP_GALLERY_INDEX, "name": "help-gallery-index", "title": "Help Gallery index", "mimeType": "application/json",
         "description": "docs/help_gallery_index.json — machine index for agents."},
        {"uri": RESOURCE_MCP_PROFILES, "name": "mcp-profiles", "title": "MCP core vs full", "mimeType": "application/json",
         "description": "Core (18) vs full (49) tool names for agent discoverability."},
        {"uri": RESOURCE_MCP_CONTRACT, "name": "mcp-contract", "title": "MCP contract audit", "mimeType": "application/json",
         "description": "Paid/dry_run/idempotency contract audit + error taxonomy (mcp_contract.audit_tools)."},
        {"uri": RESOURCE_MCP_SCORE, "name": "mcp-score", "title": "MCP scorecard", "mimeType": "application/json",
         "description": "Declared-contract scorecard (mcp_score.build_score) — not Glama/PASS/soak."},
        {"uri": RESOURCE_EXPLAIN, "name": "reason-codes-explain", "title": "Reason code explain registry", "mimeType": "application/json",
         "description": "config/reason_codes.explain.json — cause/fix/doc for doctor & QA codes."},
        {"uri": RESOURCE_NLE_BOUNDARY, "name": "nle-boundary", "title": "NLE preview boundary", "mimeType": "text/markdown",
         "description": "docs/NLE_PREVIEW.md — allowed scene ops vs CapCut non-goals."},
        {"uri": RESOURCE_SHOT_RECIPES, "name": "shot-recipes", "title": "Shot recipe cards", "mimeType": "application/json",
         "description": "config/shot_recipes/index.json — markdown recipe cards mapped to existing slide types (no new ALLOWED_TYPES)."},
        {"uri": RESOURCE_CONTACT_SHEET_SCHEMA, "name": "contact-sheet-review-schema", "title": "Contact-sheet review schema", "mimeType": "application/schema+json",
         "description": "schemas/contact_sheet_review.v1.schema.json — pin frame + note pack for Visual QA stills."},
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
    elif uri == RESOURCE_DECK_SCHEMA_JSON:
        if not DECK_SCHEMA_JSON.is_file():
            raise ResourceNotFound(uri)
        text = DECK_SCHEMA_JSON.read_text(encoding="utf-8")
        mime = "application/schema+json"
    elif uri == RESOURCE_HELP_GALLERY:
        if not HELP_GALLERY_DOC.is_file():
            raise ResourceNotFound(uri)
        text = HELP_GALLERY_DOC.read_text(encoding="utf-8")
        mime = "text/markdown"
    elif uri == RESOURCE_HELP_GALLERY_INDEX:
        if not HELP_GALLERY_INDEX.is_file():
            raise ResourceNotFound(uri)
        text = HELP_GALLERY_INDEX.read_text(encoding="utf-8")
        mime = "application/json"
    elif uri == RESOURCE_MCP_PROFILES:
        full_names = sorted(t["name"] for t in TOOLS)
        core = sorted(CORE_TOOL_NAMES)
        text = json.dumps(
            {
                "schema": "dup-presenter.mcp_profiles.v1",
                "core": core,
                "full": full_names,
                "full_only": sorted(set(full_names) - set(core)),
                "counts": {"core": len(core), "full": len(full_names)},
                "hint": "CLI default --profile core; --profile full for cinema/batch/OTIO extras",
                "ready": False,
            },
            ensure_ascii=False,
            indent=2,
        )
        mime = "application/json"
    elif uri == RESOURCE_MCP_CONTRACT:
        mc = _lazy_import("mcp_contract", feature=RESOURCE_MCP_CONTRACT)
        text = json.dumps(mc.audit_tools(TOOLS), ensure_ascii=False, indent=2)
        mime = "application/json"
    elif uri == RESOURCE_MCP_SCORE:
        ms = _lazy_import("mcp_score", feature=RESOURCE_MCP_SCORE)
        text = json.dumps(ms.build_score(), ensure_ascii=False, indent=2)
        mime = "application/json"
    elif uri == RESOURCE_EXPLAIN:
        explain_path = ROOT / "config" / "reason_codes.explain.json"
        if not explain_path.is_file():
            raise ResourceNotFound(uri)
        text = explain_path.read_text(encoding="utf-8")
        mime = "application/json"
    elif uri == RESOURCE_NLE_BOUNDARY:
        if not NLE_BOUNDARY_DOC.is_file():
            raise ResourceNotFound(uri)
        text = NLE_BOUNDARY_DOC.read_text(encoding="utf-8")
        mime = "text/markdown"
    elif uri == RESOURCE_SHOT_RECIPES:
        if not SHOT_RECIPES_INDEX.is_file():
            raise ResourceNotFound(uri)
        text = SHOT_RECIPES_INDEX.read_text(encoding="utf-8")
        mime = "application/json"
    elif uri == RESOURCE_CONTACT_SHEET_SCHEMA:
        if not CONTACT_SHEET_SCHEMA.is_file():
            raise ResourceNotFound(uri)
        text = CONTACT_SHEET_SCHEMA.read_text(encoding="utf-8")
        mime = "application/schema+json"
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


def _start_render(deck_path: Path, *, skip_tts: bool, overwrite: bool, dry_run: bool = False) -> dict:
    report = load_and_diagnose(deck_path, overwrite=overwrite)
    if not report["ok"]:
        raise ValueError("deck doctor refused to render: " + "; ".join(report["errors"]))
    slug = _safe_slug(str(json.loads(deck_path.read_text(encoding="utf-8"))["slug"]))
    out_dir = ROOT / "out"
    mp4_path = out_dir / f"{slug}.mp4"
    if dry_run:
        return {
            "started": False,
            "dry_run": True,
            "pid": None,
            "log": None,
            "mp4": str(mp4_path),
            "slug": slug,
            "warnings": report["warnings"],
            "estimates": report["estimates"],
            "note": "dry_run: deck_doctor ok — no background render started",
        }
    _require_render_toolchain()
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / f"{slug}_build.log"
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
        "dry_run": False,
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


def _import_office(
    *,
    source: str,
    slug: str | None = None,
    lang: str = "en",
    write: bool = False,
    overwrite: bool = False,
) -> dict:
    od = _lazy_import("office_deck", feature="import_office")
    res = od.import_office_file(source, slug=slug, lang=lang, write=write, overwrite=overwrite)
    return {k: v for k, v in res.items() if k != "deck"}


def _export_pptx(*, deck: str, out: str = "", overwrite: bool = False) -> dict:
    xp = _lazy_import("export_pptx", feature="export_pptx")
    deck_arg = str(deck or "").strip()
    if not deck_arg:
        raise ValueError("deck is required")
    deck_path = Path(deck_arg)
    if not deck_path.suffix:
        deck_path = DECKS_DIR / f"{deck_arg}.json"
    elif not deck_path.is_absolute():
        deck_path = (ROOT / deck_path).resolve()
    return xp.export_deck_pptx(
        deck_path,
        out=(out.strip() or None),
        overwrite=overwrite,
    )


def _draft_from_prompt(
    *,
    prompt: str = "",
    file: str = "",
    lang: str = "en",
    genre: str = "investor_pitch",
    mode: str = "template",
    slug: str = "",
    write: bool = False,
    overwrite: bool = False,
) -> dict:
    dfp = _lazy_import("draft_from_prompt", feature="draft_from_prompt")
    res = dfp.draft_from_prompt(
        prompt,
        file_path=(file.strip() or None),
        lang=lang,
        genre=genre,
        mode=mode,
        slug=slug,
        write=write,
        overwrite=overwrite,
    )
    return {k: v for k, v in res.items() if k != "deck"}


def _course_pack(
    *,
    course_id: str,
    decks: list[str],
    title: str = "",
    split_slides: bool = False,
    overwrite: bool = False,
    render_lessons: bool = False,
) -> dict:
    cp = _lazy_import("course_pack", feature="course_pack")
    return cp.build_course_pack(
        course_id,
        decks,
        title=title,
        split_slides=split_slides,
        overwrite=overwrite,
        render_lessons=render_lessons,
    )


def _transcript_cut(
    *,
    captions: object = None,
    edited_text: str,
    dry_run: bool = True,
    src: str = "",
    dest: str = "",
    kind: str = "audio",
    mode: str = "subsequence",
    asr_model: str = "base",
    asr_language: str | None = None,
) -> dict:
    tc = _lazy_import("transcript_cut", feature="transcript_cut")
    mode_l = str(mode or "subsequence").strip().lower()
    if mode_l == "asr_realign":
        if not src:
            raise ValueError("asr_realign requires src")
        words = tc.asr_words_from_media(src, model_size=asr_model, language=asr_language)
        honesty = "ASR phonetic plan via faster-whisper"
    else:
        if not isinstance(captions, list):
            raise ValueError("subsequence mode requires captions list")
        words = tc.extract_words_from_captions(captions)
        honesty = "subsequence deletion plan; not phonetic realign"
    intervals = tc.plan_keep_intervals(words, edited_text)
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "mode": mode_l,
            "intervals": [{"start": s, "end": e} for s, e in intervals],
            "kept_sec": round(sum(e - s for s, e in intervals), 3),
            "honesty": honesty,
        }
    if not src or not dest:
        raise ValueError("src and dest required when dry_run=false")
    caps = captions if isinstance(captions, list) else None
    return tc.cut_from_captions(
        caps,
        edited_text,
        src,
        dest,
        kind=kind,
        mode=mode_l,
        asr_model=asr_model,
        asr_language=asr_language,
    )


def _screen_reframe(
    *,
    src: str,
    start: float = 0.0,
    duration: object = None,
    cursor_boost: bool = True,
    render: bool = False,
    out: str | None = None,
) -> dict:
    sr = _lazy_import("screen_reframe", feature="screen_reframe")
    dur = float(duration) if duration is not None else None
    if render:
        return sr.reframe_screen_demo(src, out, start=start, duration=dur, cursor_boost=cursor_boost)
    return sr.plan_screen_focus(src, start=start, duration=dur, cursor_boost=cursor_boost)


def _find_semantic_shorts(
    *,
    src: str,
    captions: object = None,
    captions_path: str | None = None,
    length: float = 45.0,
    clips: int = 3,
) -> dict:
    ss = _lazy_import("semantic_shorts", feature="find_semantic_shorts")
    return ss.find_semantic_windows(
        src,
        captions=captions if isinstance(captions, list) else None,
        captions_path=captions_path,
        clip_sec=length,
        top_n=clips,
    )


def _write_provenance_sidecar(
    *,
    media: str,
    claims: list | None = None,
    action: str = "render",
    overwrite: bool = False,
    dry_run: bool = False,
) -> dict:
    cp = _lazy_import("c2pa_sidecar", feature="write_provenance_sidecar")
    return cp.write_provenance_sidecar(
        media,
        action=action,
        claims=[str(c) for c in (claims or [])],
        overwrite=overwrite,
        dry_run=dry_run,
    )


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
    """Translate a deck via translate_deck.py; fails closed before LLM on overwrite conflict."""
    td = _lazy_import("translate_deck", feature="translate_deck")
    allowed = getattr(td, "SUPPORTED_TARGET_LANGS", {"en", "ru"})
    if target_lang not in allowed:
        raise ValueError(f"unsupported target_lang {target_lang!r}; allowed: {sorted(allowed)}")
    se = _lazy_import("slide_edit", feature="translate_deck")
    src_path = se.resolve_deck_file(DECKS_DIR, deck_arg)
    deck = se.load_deck_file(src_path)
    base_slug = re.sub(r"-(en|ru|de|es|fr|pt|zh)$", "", str(deck["slug"]))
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
    dry_run: bool | None = None,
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
    is_dry = (not write) if dry_run is None else bool(dry_run)
    return {
        "ok": True,
        "written": write,
        "dry_run": is_dry,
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


def _all_tool_names() -> frozenset[str]:
    return frozenset(t["name"] for t in TOOLS)


def _active_tool_names() -> frozenset[str]:
    if _PROFILE == "full":
        return _all_tool_names()
    return CORE_TOOL_NAMES


def _tools_for_session() -> list[dict]:
    """Tool list for the negotiated protocol + active --profile. outputSchema only where the spec defines it."""
    allowed = _active_tool_names()
    tools = [t for t in TOOLS if t["name"] in allowed]
    if _structured_enabled():
        return tools
    return [{k: v for k, v in t.items() if k != "outputSchema"} for t in tools]


def _profile_gate_error(name: str) -> dict | None:
    """Refuse hidden tools explicitly (no silent no-op). Unknown names stay unknown."""
    if name in _active_tool_names():
        return None
    if name in _all_tool_names():
        return {
            "content": [{
                "type": "text",
                "text": (
                    f"Error: tool '{name}' is available only with --profile full "
                    f"(current profile={_PROFILE}). Restart mcp_server with --profile full, "
                    f"or call a core tool. Core has {len(CORE_TOOL_NAMES)} tools; full has {len(TOOLS)}."
                ),
            }],
            "isError": True,
        }
    return {
        "content": [{"type": "text", "text": f"Error: unknown tool '{name}'"}],
        "isError": True,
    }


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
        gated = _profile_gate_error(name)
        if gated is not None:
            return {"jsonrpc": "2.0", "id": req_id, "result": gated}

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
    import argparse

    global _PROFILE
    args = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description="DUP Presenter MCP 2025-11-25 Server (stdio or Streamable HTTP)")
    ap.add_argument(
        "--profile",
        choices=("core", "full"),
        default="core",
        help="Tool surface: core (~18 happy-path tools, default) or full (all 49). Hidden tools refuse with isError.",
    )
    ap.add_argument("--http", action="store_true", help="Serve MCP 2025-11-25 Streamable HTTP transport")
    ap.add_argument("--host", default="127.0.0.1", help="Bind host (default 127.0.0.1; non-loopback requires --bearer-token)")
    ap.add_argument("--port", type=int, default=8795, help="Bind port (default 8795)")
    ap.add_argument("--bearer-token", default="", help="Optional Bearer token (or set DUP_MCP_HTTP_TOKEN)")
    ap.add_argument("--allow-origin", action="append", default=[], help="Additional explicit CORS Origin to allow")
    ap.add_argument(
        "--selftest",
        action="store_true",
        help="Load tool catalog for the selected profile and exit 0 (no stdio loop). Not PASS / soak.",
    )
    parsed = ap.parse_args(args)
    prev_profile = _PROFILE
    _PROFILE = parsed.profile
    sys.stderr.write(
        f"[dup-presenter-mcp] profile={_PROFILE} tools={len(_active_tool_names())}/{len(TOOLS)}\n"
    )

    if parsed.selftest:
        names = sorted(_active_tool_names())
        sys.stdout.write(
            json.dumps(
                {
                    "ok": True,
                    "ready": False,
                    "profile": _PROFILE,
                    "tools": len(names),
                    "tools_total": len(TOOLS),
                    "sample": names[:8],
                    "honesty": "MCP selftest - catalog load only; not PASS/soak.",
                },
                ensure_ascii=False,
            )
            + "\n"
        )
        # Programmatic --selftest must not leave import-time default poisoned for other tests/callers.
        _PROFILE = prev_profile
        return 0

    if parsed.http:
        try:
            return serve_mcp_http(
                handle_rpc_fn=handle_rpc,
                server_info=SERVER_INFO,
                tools_count=len(_active_tool_names()),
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
