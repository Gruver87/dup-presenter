"""Agent Video Factory — one brief → ordered MCP/CLI steps (fail-closed overlay).

Does **not** replace Remotion/Cred Manager/MCP tools. It plans the golden path:

  brief → draft_from_prompt → apply_brand_kit → deck_doctor → …
  → render_deck → render_status → run_media_qa (never claim ready without PASS)

Default is dry-run (no deck write, no render). ``--write`` also applies the profile
brand kit (``override_existing=False``) and re-runs deck_doctor. Use ``--skip-brand-kit``
to write the draft only.

Usage:
  python scripts/agent_video_factory.py "SaaS launch in 90 seconds"
  python scripts/agent_video_factory.py --use-sample-brief --profile pitch
  python scripts/agent_video_factory.py --file docs/guides/factory_briefs/product.md --write
  python scripts/agent_video_factory.py --list-briefs
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
DECKS_DIR = ROOT / "decks"
BRIEFS_DIR = ROOT / "docs" / "guides" / "factory_briefs"
BRANDS_DIR = ROOT / "config" / "brands"
FACTORY_OUT_DIR = ROOT / "out" / "factory"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from brand_kits import BrandKitError, apply_brand_kit  # noqa: E402
from build_deck import DeckValidationError, validate_deck  # noqa: E402
from deck_doctor import DeckDoctorError, diagnose_deck  # noqa: E402
from draft_from_prompt import DraftFromPromptError, draft_from_prompt  # noqa: E402
from export_pptx import PptxExportError, export_deck_pptx  # noqa: E402
from slide_edit import load_deck_file, resolve_deck_file, write_deck_atomic  # noqa: E402

# Friendly factory profiles → idea_engine genres + default Brand Kit + sample brief.
PROFILES: dict[str, dict[str, str]] = {
    "pitch": {
        "genre": "investor_pitch",
        "label": "Investor / product pitch (16:9)",
        "default_brand_kit": "investor-clean",
        "sample_brief": "pitch.md",
    },
    "product": {
        "genre": "tech_explainer",
        "label": "Product / tech explainer (16:9)",
        "default_brand_kit": "dup-labs",
        "sample_brief": "product.md",
    },
    "changelog": {
        "genre": "news_digest",
        "label": "Changelog / release digest (16:9)",
        "default_brand_kit": "dev-launch",
        "sample_brief": "changelog.md",
    },
    "short": {
        "genre": "short_60s",
        "label": "Vertical Short-style (~60s)",
        "default_brand_kit": "saas-clean",
        "sample_brief": "short.md",
    },
    "lesson": {
        "genre": "tutorial",
        "label": "Lesson / tutorial (16:9)",
        "default_brand_kit": "dup-labs",
        "sample_brief": "lesson.md",
    },
}


class AgentVideoFactoryError(ValueError):
    """Fail-closed factory planner error."""


def list_factory_briefs() -> list[dict[str, str]]:
    """Return profile → sample brief paths that exist on disk."""
    rows: list[dict[str, str]] = []
    for name, meta in sorted(PROFILES.items()):
        rel = f"docs/guides/factory_briefs/{meta['sample_brief']}"
        path = ROOT / rel
        rows.append(
            {
                "profile": name,
                "genre": meta["genre"],
                "brand_kit": meta["default_brand_kit"],
                "brief": rel if path.is_file() else "",
                "label": meta["label"],
            }
        )
    return rows


def _resolve_brand_kit(profile_key: str, brand_kit: str | None) -> str:
    meta = PROFILES[profile_key]
    kit = (brand_kit or meta["default_brand_kit"] or "").strip()
    if not kit:
        raise AgentVideoFactoryError("brand_kit is empty")
    kit_path = BRANDS_DIR / f"{kit}.json"
    if not kit_path.is_file():
        available = sorted(p.stem for p in BRANDS_DIR.glob("*.json"))
        raise AgentVideoFactoryError(
            f"unknown brand_kit {kit!r}; available: {', '.join(available)}"
        )
    return kit


def _resolve_file_path(
    *,
    file_path: str | None,
    use_sample_brief: bool,
    profile_key: str,
) -> str | None:
    if file_path:
        return file_path
    if not use_sample_brief:
        return None
    sample = PROFILES[profile_key]["sample_brief"]
    rel = BRIEFS_DIR / sample
    if not rel.is_file():
        raise AgentVideoFactoryError(f"sample brief missing: docs/guides/factory_briefs/{sample}")
    return str(rel.relative_to(ROOT)).replace("\\", "/")


def _apply_brand_after_write(
    deck_rel: str,
    kit_id: str,
) -> dict[str, Any]:
    """Apply Brand Kit to a written deck and re-diagnose. Fail-closed on schema/kit errors."""
    try:
        path = resolve_deck_file(DECKS_DIR, deck_rel)
        deck = load_deck_file(path)
        updated, changes = apply_brand_kit(
            deck,
            kit_id,
            override_existing=False,
            brands_dir=BRANDS_DIR,
        )
        validate_deck(updated, check_assets=False)
        write_deck_atomic(path, updated)
        doctor = diagnose_deck(
            updated,
            overwrite=True,
            draft=True,
            quality="standard",
            check_assets=False,
        )
    except (BrandKitError, DeckValidationError, DeckDoctorError, OSError, ValueError) as exc:
        raise AgentVideoFactoryError(f"apply_brand_kit failed: {exc}") from exc
    return {
        "path": f"decks/{path.name}",
        "changes": changes,
        "doctor": {
            "errors": doctor.get("errors") or [],
            "warnings": doctor.get("warnings") or [],
            "estimates": doctor.get("estimates") or {},
        },
        "deck": updated,
    }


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
    brand_kit: str | None = None,
    use_sample_brief: bool = False,
    write: bool = False,
    overwrite: bool = False,
    skip_brand_kit: bool = False,
    pptx: bool = False,
) -> dict[str, Any]:
    """Build a fail-closed plan + draft estimate. Never claims Media QA PASS.

    On ``write=True`` the factory **executes** steps 1–3 (draft → brand kit → doctor)
    and optionally PPTX. Steps 4–7 (preview_stills → render → Media QA) stay for the
    agent / MCP — Remotion is not invoked here.
    """
    key = str(profile or "product").strip().lower()
    if key not in PROFILES:
        raise AgentVideoFactoryError(
            f"unknown profile {profile!r}; allowed: {', '.join(sorted(PROFILES))}"
        )
    meta = PROFILES[key]
    resolved_file = _resolve_file_path(
        file_path=file_path,
        use_sample_brief=use_sample_brief,
        profile_key=key,
    )
    if not (prompt or "").strip() and not resolved_file:
        raise AgentVideoFactoryError(
            "prompt, --file, or --use-sample-brief is required"
        )
    kit_id = _resolve_brand_kit(key, brand_kit)

    try:
        draft = draft_from_prompt(
            prompt,
            file_path=resolved_file,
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
    brand_changes: list[str] = []
    brand_applied = False
    pptx_path = ""
    deck_out = draft.get("deck") if not written else None

    if written and deck_path and not skip_brand_kit:
        branded = _apply_brand_after_write(deck_path, kit_id)
        deck_path = branded["path"]
        brand_changes = list(branded.get("changes") or [])
        brand_applied = True
        doctor = branded["doctor"]
        errors = list(doctor.get("errors") or [])
        doctor_ok = len(errors) == 0
        deck_out = None  # keep write responses compact
    elif written and skip_brand_kit:
        brand_applied = False

    if pptx and written and doctor_ok and deck_path:
        slug_name = str(draft.get("slug") or Path(deck_path).stem)
        pptx_out = FACTORY_OUT_DIR / slug_name / f"{slug_name}.pptx"
        pptx_out.parent.mkdir(parents=True, exist_ok=True)
        try:
            pptx_res = export_deck_pptx(deck_path, out=pptx_out, overwrite=True)
            raw_pptx = str(pptx_res.get("path") or pptx_out)
            try:
                pptx_path = str(Path(raw_pptx).resolve().relative_to(ROOT)).replace("\\", "/")
            except ValueError:
                pptx_path = raw_pptx.replace("\\", "/")
        except PptxExportError as exc:
            raise AgentVideoFactoryError(f"export_pptx failed: {exc}") from exc
    elif pptx and not written:
        raise AgentVideoFactoryError("--pptx requires --write")
    elif pptx and not doctor_ok:
        raise AgentVideoFactoryError("--pptx refused while deck_doctor has errors")

    if brand_applied:
        brand_status = "done"
        brand_note = (
            f"Applied {kit_id} (override_existing=false); changes={len(brand_changes)}"
        )
    elif written and skip_brand_kit:
        brand_status = "skipped"
        brand_note = "Skipped via --skip-brand-kit; apply manually before render"
    else:
        brand_status = "pending_write"
        brand_note = (
            "On --write, factory applies this kit (override_existing=false) "
            "then re-runs deck_doctor"
        )

    doctor_status = "done" if doctor_ok else "blocked"
    doctor_note = (
        "Factory ran diagnose_deck (schema/timing). Refuse render while blocked."
        if written or draft.get("ok")
        else "deck_doctor not run"
    )

    mcp_steps: list[dict[str, Any]] = [
        {
            "step": 1,
            "tool": "draft_from_prompt",
            "status": "done" if written or draft.get("ok") else "failed",
            "executor": "factory",
            "note": "Brief → deck estimate (this factory step)",
        },
        {
            "step": 2,
            "tool": "apply_brand_kit",
            "status": brand_status,
            "executor": "factory",
            "args": {
                "deck": deck_path,
                "brand_kit": kit_id,
                "write": brand_applied,
                "override_existing": False,
            },
            "note": brand_note,
            "changes": brand_changes,
        },
        {
            "step": 3,
            "tool": "deck_doctor",
            "status": doctor_status,
            "executor": "factory",
            "args": {"deck": deck_path} if deck_path else {},
            "note": doctor_note,
        },
        {
            "step": 4,
            "tool": "preview_stills",
            "status": "ready" if doctor_ok and written else "pending_write",
            "executor": "agent_mcp",
            "args": {"deck": deck_path, "only_slide": True} if deck_path else {},
            "note": "Agent next: spot-check stills before long MP4 (factory does not Remotion-render)",
        },
        {
            "step": 5,
            "tool": "render_deck",
            "status": "ready" if doctor_ok and written else "pending_write",
            "executor": "agent_mcp",
            "args": {"deck": deck_path, "draft": True} if deck_path else {},
            "note": "Agent next: draft=true first; then draft=false for master",
        },
        {
            "step": 6,
            "tool": "render_status",
            "status": "after_render",
            "executor": "agent_mcp",
            "args": {"slug": draft.get("slug") or ""},
            "note": "Agent next: poll until status=finished and exit_code=0",
        },
        {
            "step": 7,
            "tool": "run_media_qa",
            "status": "after_render",
            "executor": "agent_mcp",
            "args": {"slug": draft.get("slug") or ""},
            "note": "Agent next: publish ONLY when ok=true and hard_fails=0",
        },
        {
            "step": 8,
            "tool": "build_publish_pack",
            "status": "after_qa_pass",
            "executor": "agent_mcp",
            "args": {"deck": deck_path} if deck_path else {},
            "note": "Agent next after QA PASS — not a substitute for Media QA",
        },
    ]
    if pptx_path:
        mcp_steps.append(
            {
                "step": 9,
                "tool": "export_pptx",
                "status": "done",
                "executor": "factory",
                "args": {"deck": deck_path, "out": pptx_path},
                "note": "Office twin for review (not Media QA / not Remotion)",
            }
        )

    stop_reason = None
    if not doctor_ok:
        stop_reason = "deck_doctor errors present — fix before render"
    elif not written:
        stop_reason = (
            "dry-run only — re-run with write=true after review "
            "(applies brand kit unless --skip-brand-kit)"
        )
    elif written and doctor_ok:
        stop_reason = (
            "factory steps 1–3 done — agent next: preview_stills → render_deck → run_media_qa"
        )

    factory_ran = [
        s["tool"]
        for s in mcp_steps
        if s.get("executor") == "factory" and s.get("status") in {"done", "pass", "skipped"}
    ]
    agent_next = [
        s["tool"]
        for s in mcp_steps
        if s.get("executor") == "agent_mcp"
        and s.get("status") in {"ready", "pending_write", "after_render", "after_qa_pass"}
    ]

    result: dict[str, Any] = {
        "ok": True,
        "schema": "dup-agent-video-factory/1",
        "profile": key,
        "profile_label": meta["label"],
        "genre": meta["genre"],
        "brand_kit": kit_id,
        "brand_applied": brand_applied,
        "brand_changes": brand_changes,
        "sample_brief": (
            f"docs/guides/factory_briefs/{meta['sample_brief']}"
            if use_sample_brief or resolved_file
            else ""
        ),
        "brief_path": resolved_file or "",
        "topic": draft.get("topic"),
        "slug": draft.get("slug"),
        "path": deck_path,
        "written": written,
        "doctor_ok": doctor_ok,
        "doctor": doctor,
        "idea": draft.get("idea"),
        # Dry-run only: full deck for inspection (omitted after write to keep JSON small).
        "deck": deck_out,
        "pptx_path": pptx_path,
        "estimates": doctor.get("estimates") or {},
        "mcp_steps": mcp_steps,
        "factory_ran": factory_ran,
        "agent_next": agent_next,
        "stop_reason": stop_reason,
        "manifest_path": "",
        "honesty": (
            "Factory executes draft → brand_kit → deck_doctor (+ optional PPTX). "
            "Does NOT Remotion-render and never claims Media QA PASS. "
            "Agent/MCP continues: preview_stills → render_deck → run_media_qa. "
            "Cred Manager untouched. Needs git checkout + Remotion or Docker full for MP4."
        ),
        "guide": "docs/guides/AGENT_VIDEO_FACTORY.md",
        "briefs_dir": "docs/guides/factory_briefs/",
    }
    if written and draft.get("slug"):
        result["manifest_path"] = _write_factory_manifest(str(draft.get("slug")), result)
    return result


def _write_factory_manifest(slug: str, plan: dict[str, Any]) -> str:
    """Persist planner evidence under out/factory/<slug>/plan.json (not a Media QA claim)."""
    safe = re.sub(r"[^a-z0-9_-]+", "-", str(slug).strip().lower()).strip("-")[:62]
    if len(safe) < 2:
        raise AgentVideoFactoryError(f"cannot write factory manifest for slug {slug!r}")
    target_dir = FACTORY_OUT_DIR / safe
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / "plan.json"
    payload = {k: v for k, v in plan.items() if k != "deck"}
    payload["manifest_note"] = (
        "Factory planner artifact only. Not Media QA PASS. Not soak evidence."
    )
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return str(path.relative_to(ROOT)).replace("\\", "/")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Agent Video Factory — brief → fail-closed MCP step plan"
    )
    ap.add_argument("prompt", nargs="?", default="", help="One-line brief / topic")
    ap.add_argument("--file", default="", help="Optional .md/.txt brief")
    ap.add_argument(
        "--use-sample-brief",
        action="store_true",
        help="Use docs/guides/factory_briefs/<profile>.md for this profile",
    )
    ap.add_argument(
        "--list-briefs",
        action="store_true",
        help="Print profile → sample brief table as JSON and exit",
    )
    ap.add_argument(
        "--profile",
        choices=sorted(PROFILES.keys()),
        default="product",
        help="Factory profile (maps to idea genre + default brand kit)",
    )
    ap.add_argument(
        "--brand-kit",
        default="",
        help="Brand kit id from config/brands (default: profile default)",
    )
    ap.add_argument("--lang", choices=["en", "ru"], default="en")
    ap.add_argument("--mode", choices=["template", "ollama", "cloud", "deepseek"], default="template")
    ap.add_argument("--model", default="")
    ap.add_argument("--slug", default="")
    ap.add_argument("--brand", default="DUP LABS")
    ap.add_argument(
        "--write",
        action="store_true",
        help="Write decks/<slug>.json and apply profile brand kit (unless --skip-brand-kit)",
    )
    ap.add_argument(
        "--skip-brand-kit",
        action="store_true",
        help="With --write: do not apply brand kit (draft file only)",
    )
    ap.add_argument(
        "--pptx",
        action="store_true",
        help="With --write: also export office twin under out/factory/<slug>/",
    )
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    if args.list_briefs:
        print(json.dumps({"ok": True, "briefs": list_factory_briefs()}, ensure_ascii=False, indent=2))
        return 0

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
            brand_kit=args.brand_kit or None,
            use_sample_brief=bool(args.use_sample_brief),
            write=args.write,
            overwrite=args.overwrite,
            skip_brand_kit=bool(args.skip_brand_kit),
            pptx=bool(args.pptx),
        )
    except AgentVideoFactoryError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("doctor_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
