"""Agent Video Factory — one brief → ordered MCP/CLI steps (fail-closed overlay).

Does **not** replace Remotion/Cred Manager/MCP tools. It plans the golden path:

  brief → draft_from_prompt → apply_brand_kit → deck_doctor → …
  → render_deck → render_status → run_media_qa (never claim ready without PASS)

Default is dry-run (no deck write, no render). ``--write`` also applies the profile
brand kit (``override_existing=False``) and re-runs deck_doctor. Use ``--skip-brand-kit``
to write the draft only. Optional ``--preview-stills`` runs a Remotion still of ``s1``
(not a master MP4, not Media QA).

Usage:
  python scripts/agent_video_factory.py "SaaS launch in 90 seconds"
  python scripts/agent_video_factory.py --use-sample-brief --profile pitch
  python scripts/agent_video_factory.py --file docs/guides/factory_briefs/product.md --write
  python scripts/agent_video_factory.py --use-sample-brief --profile product --write --preview-stills
  python scripts/agent_video_factory.py --use-sample-brief --profile product --write --render-draft
  python scripts/agent_video_factory.py --render-status <slug>
  python scripts/agent_video_factory.py --media-qa <slug>
  python scripts/agent_video_factory.py --list-briefs
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
DECKS_DIR = ROOT / "decks"
BRIEFS_DIR = ROOT / "docs" / "guides" / "factory_briefs"
BRANDS_DIR = ROOT / "config" / "brands"
FACTORY_OUT_DIR = ROOT / "out" / "factory"
PREVIEW_TIMEOUT_SEC = 900
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from brand_kits import BrandKitError, apply_brand_kit  # noqa: E402
from build_deck import DeckValidationError, validate_deck  # noqa: E402
from deck_doctor import DeckDoctorError, diagnose_deck  # noqa: E402
from draft_from_prompt import DraftFromPromptError, draft_from_prompt  # noqa: E402
from export_pptx import PptxExportError, export_deck_pptx  # noqa: E402
from media_qa import MediaQAError, run_media_qa  # noqa: E402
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


def _agent_cli_commands(deck_path: str, slug: str) -> list[dict[str, str]]:
    """Exact local CLI recipes for agent_next steps (never claims Media QA PASS)."""
    deck = deck_path or f"decks/{slug}.json"
    safe = slug or Path(deck).stem
    return [
        {
            "tool": "preview_stills",
            "cli": f"python scripts/build_deck.py {deck} --preview-stills --skip-tts",
        },
        {
            "tool": "render_deck",
            "cli": f"python scripts/build_deck.py {deck} --render --draft --skip-tts",
        },
        {
            "tool": "render_status",
            "cli": f"python scripts/agent_video_factory.py --render-status {safe}",
        },
        {
            "tool": "render_deck_master",
            "cli": f"python scripts/build_deck.py {deck} --render",
        },
        {
            "tool": "run_media_qa",
            "cli": f"python scripts/agent_video_factory.py --media-qa {safe}",
        },
        {
            "tool": "build_publish_pack",
            "cli": f"python scripts/publish_pack.py {deck}",
        },
    ]


def _require_preview_toolchain() -> None:
    if shutil.which("node") is None:
        raise AgentVideoFactoryError(
            "preview/render needs Node.js + Remotion; no `node` on PATH "
            "(use Docker full image or install Node 22 + npm ci)"
        )
    if not (ROOT / "node_modules").is_dir():
        raise AgentVideoFactoryError(
            "preview/render needs Remotion deps; run `npm ci` in the project root first"
        )


def _safe_factory_slug(slug: str) -> str:
    s = str(slug or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,80}", s):
        raise AgentVideoFactoryError(f"invalid slug {slug!r}")
    return s


def render_draft_status(slug: str) -> dict[str, Any]:
    """Poll a factory draft render log. Never claims Media QA PASS."""
    safe = _safe_factory_slug(slug)
    log_path = ROOT / "out" / f"{safe}_draft_build.log"
    mp4_path = ROOT / "out" / f"{safe}_draft.mp4"
    if not log_path.is_file():
        return {
            "ok": True,
            "slug": safe,
            "status": "not_started",
            "mp4": f"out/{safe}_draft.mp4",
            "honesty": "Status only — not Media QA PASS",
        }
    text = log_path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"BUILD_EXIT=(\d+)", text)
    lines = [ln for ln in text.splitlines() if ln.strip()]
    finished = m is not None
    exit_code = int(m.group(1)) if m else None
    return {
        "ok": True,
        "slug": safe,
        "status": "finished" if finished else "running",
        "exit_code": exit_code,
        "mp4_exists": mp4_path.is_file(),
        "mp4_bytes": mp4_path.stat().st_size if mp4_path.is_file() else 0,
        "mp4": f"out/{safe}_draft.mp4",
        "log": f"out/{safe}_draft_build.log",
        "tail": lines[-12:],
        "honesty": (
            "Draft render finished — run Media QA before any ready/PASS claim"
            if finished and exit_code == 0
            else "Status only — not Media QA PASS"
        ),
    }


def run_factory_media_qa(slug: str) -> dict[str, Any]:
    """Run Media QA on ``out/<slug>_draft.mp4`` after a finished draft render.

    Fail-closed: refuses if render is not finished with exit 0 or MP4 missing.
    Returns the real QA report — never invents PASS. Exit semantics for CLI:
    process exit 0 only when ``ok`` and ``hard_fails==0``.
    """
    safe = _safe_factory_slug(slug)
    st = render_draft_status(safe)
    if st.get("status") == "running":
        raise AgentVideoFactoryError(
            f"draft render still running for {safe!r}; poll --render-status first"
        )
    if st.get("status") != "finished" or st.get("exit_code") != 0:
        raise AgentVideoFactoryError(
            f"draft render not finished ok for {safe!r} "
            f"(status={st.get('status')!r}, exit_code={st.get('exit_code')!r})"
        )
    mp4 = ROOT / "out" / f"{safe}_draft.mp4"
    if not mp4.is_file():
        raise AgentVideoFactoryError(f"missing draft MP4: out/{safe}_draft.mp4")

    resolved = None
    resolved_path = ROOT / "src" / "generated" / "deck_resolved.json"
    if resolved_path.is_file():
        try:
            resolved = json.loads(resolved_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            resolved = None

    try:
        report = run_media_qa(mp4, resolved=resolved, draft=True)
    except MediaQAError as exc:
        raise AgentVideoFactoryError(f"media_qa failed: {exc}") from exc

    hard = int(report.get("hard_fails") or 0)
    passed = bool(report.get("ok")) and hard == 0
    out_dir = FACTORY_OUT_DIR / safe
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "media_qa.json"
    payload = {
        "ok": passed,
        "slug": safe,
        "mp4": f"out/{safe}_draft.mp4",
        "report_path": f"out/factory/{safe}/media_qa.json",
        "hard_fails": hard,
        "qa": report,
        "honesty": (
            "Media QA PASS for this draft MP4 only — not soak, not master, not mainnet"
            if passed
            else "Media QA FAIL — do not publish; fix then re-render draft"
        ),
    }
    report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return payload


def _start_render_draft(deck_rel: str, *, overwrite: bool = True) -> dict[str, Any]:
    """Background ``--render --draft --skip-tts``. Does not wait; does not run Media QA."""
    _require_preview_toolchain()
    deck_path = resolve_deck_file(DECKS_DIR, deck_rel)
    deck = load_deck_file(deck_path)
    slug = _safe_factory_slug(str(deck.get("slug") or deck_path.stem))
    out_dir = ROOT / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / f"{slug}_draft_build.log"
    mp4_path = out_dir / f"{slug}_draft.mp4"
    if log_path.is_file() and "BUILD_EXIT=" not in log_path.read_text(
        encoding="utf-8", errors="replace"
    ):
        raise AgentVideoFactoryError(
            f"draft render already running for slug {slug!r}; "
            f"poll: python scripts/agent_video_factory.py --render-status {slug}"
        )
    if mp4_path.is_file() and not overwrite:
        raise AgentVideoFactoryError(
            f"exists: out/{slug}_draft.mp4 — pass overwrite or delete first"
        )

    cmd = [
        sys.executable,
        str(SCRIPTS / "build_deck.py"),
        str(deck_path),
        "--render",
        "--draft",
        "--skip-tts",
    ]
    if overwrite:
        cmd.append("--overwrite")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    logf = open(log_path, "w", encoding="utf-8")
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(ROOT),
            stdout=logf,
            stderr=subprocess.STDOUT,
            env=env,
        )
    except OSError as exc:
        logf.close()
        raise AgentVideoFactoryError(f"failed to start draft render: {exc}") from exc

    def _finish() -> None:
        rc = proc.wait()
        try:
            logf.write(f"\nBUILD_EXIT={rc}\n")
        finally:
            logf.close()

    threading.Thread(target=_finish, daemon=True).start()
    return {
        "started": True,
        "pid": proc.pid,
        "slug": slug,
        "draft": True,
        "skip_tts": True,
        "log": f"out/{slug}_draft_build.log",
        "mp4": f"out/{slug}_draft.mp4",
        "poll": f"python scripts/agent_video_factory.py --render-status {slug}",
        "note": (
            "Background draft render started. Poll --render-status until finished; "
            "then run Media QA. Never treat started=true as PASS."
        ),
    }


def _run_preview_stills(deck_rel: str, *, slide_id: str = "s1") -> dict[str, Any]:
    """Spot-check one slide still via build_deck (not master MP4, not Media QA)."""
    _require_preview_toolchain()
    deck_path = resolve_deck_file(DECKS_DIR, deck_rel)
    cmd = [
        sys.executable,
        str(SCRIPTS / "build_deck.py"),
        str(deck_path),
        "--preview-stills",
        "--only-slide",
        slide_id,
        "--skip-tts",
    ]
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=PREVIEW_TIMEOUT_SEC,
            env=env,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise AgentVideoFactoryError(
            f"preview-stills timed out after {PREVIEW_TIMEOUT_SEC}s"
        ) from exc
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "")[-800:]
        raise AgentVideoFactoryError(f"preview-stills failed (exit {proc.returncode}): {err}")
    deck = load_deck_file(deck_path)
    slug = str(deck.get("slug") or deck_path.stem)
    stills_dir = ROOT / "out" / f"{slug}_{slide_id}_stills"
    if not stills_dir.is_dir():
        # Fallback when --only-slide keeps base slug naming.
        alt = ROOT / "out" / f"{slug}_stills"
        stills_dir = alt if alt.is_dir() else stills_dir
    pngs = sorted(p.name for p in stills_dir.glob("*.png")) if stills_dir.is_dir() else []
    if not pngs:
        raise AgentVideoFactoryError(
            f"preview-stills reported ok but no PNGs under {stills_dir}"
        )
    rel = str(stills_dir.relative_to(ROOT)).replace("\\", "/")
    return {"stills_dir": rel, "pngs": pngs, "slide_id": slide_id}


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
    preview_stills: bool = False,
    render_draft: bool = False,
) -> dict[str, Any]:
    """Build a fail-closed plan + draft estimate. Never claims Media QA PASS.

    On ``write=True`` the factory **executes** steps 1–3 (draft → brand kit → doctor)
    and optionally PPTX / s1 stills / background ``--render --draft``. Media QA and
    master render stay agent / MCP — never claimed PASS here.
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
    preview_info: dict[str, Any] | None = None
    render_info: dict[str, Any] | None = None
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

    if preview_stills and written and doctor_ok and deck_path:
        preview_info = _run_preview_stills(deck_path, slide_id="s1")
    elif preview_stills and not written:
        raise AgentVideoFactoryError("--preview-stills requires --write")
    elif preview_stills and not doctor_ok:
        raise AgentVideoFactoryError("--preview-stills refused while deck_doctor has errors")

    if render_draft and written and doctor_ok and deck_path:
        render_info = _start_render_draft(deck_path, overwrite=True)
    elif render_draft and not written:
        raise AgentVideoFactoryError("--render-draft requires --write")
    elif render_draft and not doctor_ok:
        raise AgentVideoFactoryError("--render-draft refused while deck_doctor has errors")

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
            "status": (
                "done"
                if preview_info
                else ("ready" if doctor_ok and written else "pending_write")
            ),
            "executor": "factory" if preview_info else "agent_mcp",
            "args": (
                {"deck": deck_path, "only_slide": "s1", "skip_tts": True}
                if deck_path
                else {}
            ),
            "note": (
                f"Factory stills: {preview_info.get('stills_dir')} ({len(preview_info.get('pngs') or [])} png)"
                if preview_info
                else "Agent next (or factory --preview-stills): spot-check before long MP4"
            ),
        },
        {
            "step": 5,
            "tool": "render_deck",
            "status": (
                "started"
                if render_info
                else ("ready" if doctor_ok and written else "pending_write")
            ),
            "executor": "factory" if render_info else "agent_mcp",
            "args": (
                {"deck": deck_path, "draft": True, "skip_tts": True}
                if deck_path
                else {}
            ),
            "note": (
                f"Background draft started pid={render_info.get('pid')}; "
                f"poll --render-status {render_info.get('slug')} (not Media QA)"
                if render_info
                else "Agent next (or factory --render-draft): draft=true first; then master"
            ),
        },
        {
            "step": 6,
            "tool": "render_status",
            "status": "poll" if render_info else "after_render",
            "executor": "agent_mcp",
            "args": {"slug": draft.get("slug") or ""},
            "note": (
                f"Poll: python scripts/agent_video_factory.py --render-status {draft.get('slug')}"
                if render_info
                else "Agent next: poll until status=finished and exit_code=0"
            ),
        },
        {
            "step": 7,
            "tool": "run_media_qa",
            "status": "after_render",
            "executor": "agent_mcp",
            "args": {"slug": draft.get("slug") or "", "mp4": f"out/{draft.get('slug')}_draft.mp4"},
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
    elif written and doctor_ok and render_info:
        stop_reason = (
            "draft render started — poll --render-status, then run_media_qa "
            "(started≠PASS)"
        )
    elif written and doctor_ok and preview_info:
        stop_reason = (
            "factory steps 1–4 done (incl. s1 stills) — agent next: render_deck → run_media_qa"
        )
    elif written and doctor_ok:
        stop_reason = (
            "factory steps 1–3 done — agent next: preview_stills → render_deck → run_media_qa"
        )

    factory_ran = [
        s["tool"]
        for s in mcp_steps
        if s.get("executor") == "factory"
        and s.get("status") in {"done", "pass", "skipped", "started"}
    ]
    agent_next = [
        s["tool"]
        for s in mcp_steps
        if s.get("executor") == "agent_mcp"
        and s.get("status")
        in {"ready", "pending_write", "after_render", "after_qa_pass", "poll"}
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
        "preview_stills": preview_info,
        "render_draft": render_info,
        "estimates": doctor.get("estimates") or {},
        "mcp_steps": mcp_steps,
        "factory_ran": factory_ran,
        "agent_next": agent_next,
        "agent_cli": _agent_cli_commands(deck_path, str(draft.get("slug") or "")),
        "stop_reason": stop_reason,
        "manifest_path": "",
        "honesty": (
            "Factory executes draft → brand_kit → deck_doctor "
            "(+ optional PPTX / s1 stills / background draft render). "
            "started≠PASS. Never claims Media QA PASS. Master + QA stay agent/MCP. "
            "Cred Manager untouched. Needs Remotion or Docker full for preview/render."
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
    ap.add_argument(
        "--preview-stills",
        action="store_true",
        help="With --write: Remotion still for slide s1 only (needs Node/npm ci; not Media QA)",
    )
    ap.add_argument(
        "--render-draft",
        action="store_true",
        help="With --write: start background --render --draft --skip-tts (poll --render-status; not PASS)",
    )
    ap.add_argument(
        "--render-status",
        default="",
        metavar="SLUG",
        help="Poll out/<slug>_draft_build.log / _draft.mp4 and exit (0=finished ok, 1=running/fail)",
    )
    ap.add_argument(
        "--media-qa",
        default="",
        metavar="SLUG",
        help="Run Media QA on out/<slug>_draft.mp4 after finished draft (exit 0 only on real PASS)",
    )
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args(argv)

    if args.list_briefs:
        print(json.dumps({"ok": True, "briefs": list_factory_briefs()}, ensure_ascii=False, indent=2))
        return 0

    if args.render_status:
        try:
            st = render_draft_status(args.render_status)
        except AgentVideoFactoryError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
            return 2
        print(json.dumps(st, ensure_ascii=False, indent=2))
        if st.get("status") == "finished" and st.get("exit_code") == 0:
            return 0
        if st.get("status") == "running":
            return 1
        if st.get("status") == "finished":
            return 2
        return 1

    if args.media_qa:
        try:
            qa = run_factory_media_qa(args.media_qa)
        except AgentVideoFactoryError as exc:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
            return 2
        print(json.dumps(qa, ensure_ascii=False, indent=2))
        return 0 if qa.get("ok") and int(qa.get("hard_fails") or 0) == 0 else 1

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
            preview_stills=bool(args.preview_stills),
            render_draft=bool(args.render_draft),
        )
    except AgentVideoFactoryError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("doctor_ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
