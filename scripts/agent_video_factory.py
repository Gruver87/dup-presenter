"""Agent Video Factory — one brief → ordered MCP/CLI steps (fail-closed overlay).

Does **not** replace Remotion/Cred Manager/MCP tools. It plans the golden path:

  brief → draft_from_prompt → deck_doctor → (optional write) → next MCP steps
  … → render_deck → render_status → run_media_qa (never claim ready without PASS)

Default is dry-run (no deck write, no render). Use --write only after reviewing the plan.

Usage:
  python scripts/agent_video_factory.py "SaaS launch in 90 seconds"
  python scripts/agent_video_factory.py --file brief.md --profile pitch --lang en
  python scripts/agent_video_factory.py "Radar paper mode" --profile short --write
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
DECKS_DIR = ROOT / "decks"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from draft_from_prompt import DraftFromPromptError, draft_from_prompt  # noqa: E402

# Friendly factory profiles → idea_engine genres (existing; no new slide types).
PROFILES: dict[str, dict[str, str]] = {
    "pitch": {
        "genre": "investor_pitch",
        "label": "Investor / product pitch (16:9)",
    },
    "product": {
        "genre": "tech_explainer",
        "label": "Product / tech explainer (16:9)",
    },
    "changelog": {
        "genre": "news_digest",
        "label": "Changelog / release digest (16:9)",
    },
    "short": {
        "genre": "short_60s",
        "label": "Vertical Short-style (~60s)",
    },
    "lesson": {
        "genre": "tutorial",
        "label": "Lesson / tutorial (16:9)",
    },
}


class AgentVideoFactoryError(ValueError):
    """Fail-closed factory planner error."""


def plan_agent_video(
    prompt: str = "",
    *,
    file_path: str | None = None,
    profile: str = "product",
    lang: str = "en",
    mode: str = "template",
    model: str = "",
    slug: str = "",
    brand: str = "DUP LABS",
    write: bool = False,
    overwrite: bool = False,
) -> dict[str, Any]:
    """Build a fail-closed plan + draft estimate. Never claims Media QA PASS."""
    key = str(profile or "product").strip().lower()
    if key not in PROFILES:
        raise AgentVideoFactoryError(
            f"unknown profile {profile!r}; allowed: {', '.join(sorted(PROFILES))}"
        )
    meta = PROFILES[key]
    try:
        draft = draft_from_prompt(
            prompt,
            file_path=file_path,
            lang=lang,
            genre=meta["genre"],
            mode=mode,
            model=model,
            slug=slug,
            brand=brand,
            write=write,
            overwrite=overwrite,
        )
    except DraftFromPromptError as exc:
        raise AgentVideoFactoryError(str(exc)) from exc

    doctor = draft.get("doctor") or {}
    errors = list(doctor.get("errors") or [])
    deck_path = draft.get("path") or (
        f"decks/{draft.get('slug')}.json" if draft.get("slug") else ""
    )
    doctor_ok = len(errors) == 0
    written = bool(draft.get("written"))

    mcp_steps: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "draft_from_prompt",
            "status": "done" if written or draft.get("ok") else "failed",
            "note": "Brief → deck estimate (this factory step)",
        },
        {
            "step": 2,
            "tool": "deck_doctor",
            "status": "pass" if doctor_ok else "blocked",
            "args": {"deck": deck_path} if deck_path else {},
            "note": "Refuse render while ok=false",
        },
        {
            "step": 3,
            "tool": "preview_stills",
            "status": "ready" if doctor_ok and written else "pending_write",
            "args": {"deck": deck_path, "only_slide": True} if deck_path else {},
            "note": "Spot-check before long MP4",
        },
        {
            "step": 4,
            "tool": "render_deck",
            "status": "ready" if doctor_ok and written else "pending_write",
            "args": {"deck": deck_path, "draft": True} if deck_path else {},
            "note": "draft=true first; then draft=false for master",
        },
        {
            "step": 5,
            "tool": "render_status",
            "status": "after_render",
            "args": {"slug": draft.get("slug") or ""},
            "note": "Poll until status=finished and exit_code=0",
        },
        {
            "step": 6,
            "tool": "run_media_qa",
            "status": "after_render",
            "args": {"slug": draft.get("slug") or ""},
            "note": "Publish ONLY when ok=true and hard_fails=0",
        },
        {
            "step": 7,
            "tool": "build_publish_pack",
            "status": "after_qa_pass",
            "args": {"deck": deck_path} if deck_path else {},
            "note": "Chapters / social copy under out/ — not a substitute for Media QA",
        },
    ]

    stop_reason = None
    if not doctor_ok:
        stop_reason = "deck_doctor errors present — fix before render"
    elif not written:
        stop_reason = "dry-run only — re-run with write=true after review (or MCP draft_from_prompt write:true)"

    return {
        "ok": True,
        "schema": "dup-agent-video-factory/1",
        "profile": key,
        "profile_label": meta["label"],
        "genre": meta["genre"],
        "topic": draft.get("topic"),
        "slug": draft.get("slug"),
        "path": deck_path,
        "written": written,
        "doctor_ok": doctor_ok,
        "doctor": doctor,
        "idea": draft.get("idea"),
        "estimates": doctor.get("estimates") or {},
        "mcp_steps": mcp_steps,
        "stop_reason": stop_reason,
        "honesty": (
            "Planner only: does not render, does not claim Media QA PASS, "
            "does not touch Windows Credential Manager. "
            "Render needs git checkout + Remotion or Docker full image."
        ),
        "guide": "docs/guides/AGENT_VIDEO_FACTORY.md",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Agent Video Factory — brief → fail-closed MCP step plan"
    )
    ap.add_argument("prompt", nargs="?", default="", help="One-line brief / topic")
    ap.add_argument("--file", default="", help="Optional .md/.txt brief")
    ap.add_argument(
        "--profile",
        choices=sorted(PROFILES.keys()),
        default="product",
        help="Factory profile (maps to idea genre)",
    )
    ap.add_argument("--lang", choices=["en", "ru"], default="en")
    ap.add_argument("--mode", choices=["template", "ollama", "cloud", "deepseek"], default="template")
    ap.add_argument("--model", default="")
    ap.add_argument("--slug", default="")
    ap.add_argument("--brand", default="DUP LABS")
    ap.add_argument("--write", action="store_true", help="Write decks/<slug>.json")
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)
    try:
        res = plan_agent_video(
            args.prompt,
            file_path=args.file or None,
            profile=args.profile,
            lang=args.lang,
            mode=args.mode,
            model=args.model,
            slug=args.slug,
            brand=args.brand,
            write=args.write,
            overwrite=args.overwrite,
        )
    except AgentVideoFactoryError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("doctor_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
