"""Workspace, power, research, TikTok and misc operations routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); this module owns no mutable global state.
"""

from __future__ import annotations



import json
import sys
from pathlib import Path
from typing import Any
from typing import Callable



_SCRIPTS_DIR = Path(__file__).resolve().parent

if str(_SCRIPTS_DIR) not in sys.path:

    sys.path.insert(0, str(_SCRIPTS_DIR))



from console_context import ConsoleCtx  # noqa: E402

from asset_store import (  # noqa: E402
    AssetStoreError,
    unlicensed_deck_assets,
)
from build_deck import (  # noqa: E402
    DeckValidationError,
    validate_deck,
)
from console_system import (  # noqa: E402
    _valid_slug,
    bootstrap_environment,
    provider_info,
)
from idea_engine import (  # noqa: E402
    IdeaEngineError,
    auto_fix_deck,
    critique_deck,
)
from research_agent import (  # noqa: E402
    ResearchAgentError,
    analyze_topic,
    solve_problem,
)
from secret_guard import SecretLeakError  # noqa: E402
from storyboard_gate import (  # noqa: E402
    StoryboardGateError,
    gate_status,
)
from tiktok_uploader import (  # noqa: E402
    refresh_access_token as tiktok_refresh,
    tiktok_status,
)
from workspace_tools import (  # noqa: E402
    WorkspaceGuardError,
    allowed_roots,
    create_dir,
    find_files,
    list_dir,
    read_text_file,
)

def _post_workspace_list(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/workspace/list."""
    try:
        res = list_dir(str(body.get("path") or ""))
        res["allowed_roots"] = [str(p) for p in allowed_roots()]
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_workspace_find(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/workspace/find."""
    try:
        res = find_files(str(body.get("pattern") or ""), str(body.get("root") or ""))
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_workspace_read(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/workspace/read."""
    try:
        res = read_text_file(str(body.get("path") or ""))
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_workspace_mkdir(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/workspace/mkdir."""
    try:
        res = create_dir(str(body.get("path") or ""))
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_internet(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/internet."""
    enabled = bool(body.get("enabled", True))
    current = srv.power_mode.get_mode()
    target = "local" if not enabled else (current if current != "local" else "free_cloud")
    res = srv.apply_power_mode(target)
    payload = dict(res["internet_state"])
    payload["power_mode"] = res["mode"]
    if res.get("sync_errors"):
        payload["sync_errors"] = res["sync_errors"]
    h._json(200, payload)
    return


def _post_power_mode(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/power/mode."""
    try:
        h._json(200, srv.apply_power_mode(str(body.get("mode") or "")))
    except srv.power_mode.PowerModeError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
    return


def _post_power_quote(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/power/quote."""
    try:
        q = srv.power_mode.quote(str(body.get("action") or ""), body.get("qty") or 1)
    except srv.power_mode.PowerModeError as exc:
        h._json(403, {"ok": False, "error": str(exc), "mode": srv.power_mode.get_mode()})
        return
    h._json(200, {"ok": True, "quote": q})
    return


def _post_power_confirm(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/power/confirm."""
    try:
        confirmed = srv.power_mode.confirm(str(body.get("quote_id") or ""))
    except srv.power_mode.PowerModeError as exc:
        h._json(403, {"ok": False, "error": str(exc)})
        return
    ids = srv.open_paid_window(confirmed)
    srv.power_mode.attach_approvals(confirmed["paid_token"], ids)
    h._json(200, {"ok": True, "paid_token": confirmed["paid_token"], "action": confirmed["action"],
                  "window_min": confirmed["window_min"], "total_usd": confirmed["total_usd"],
                  "hosts_opened": len(ids)})
    return


def _post_research_solve(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/research/solve."""
    ctx.load_user_env_into_os()
    try:
        res = solve_problem(
            str(body.get("question") or ""),
            num_results=int(body.get("num_results") or 6),
            pages_to_read=int(body.get("pages_to_read") or 5),
            save_report=bool(body.get("save_report", True)),
        )
    except (ResearchAgentError, SecretLeakError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_research_analyze(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/research/analyze."""
    ctx.load_user_env_into_os()
    try:
        res = analyze_topic(
            str(body.get("query") or ""),
            num_results=int(body.get("num_results") or 6),
            inspect_github=bool(body.get("inspect_github", True)),
            save_report=bool(body.get("save_report", False)),
        )
    except (ResearchAgentError, SecretLeakError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_critique(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/critique."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        report = critique_deck(deck, lang=str(body.get("lang") or ""))
    except IdeaEngineError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, report)
    return


def _post_critique_autofix(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/critique/autofix."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        fixed, changes = auto_fix_deck(deck)
        deck_path.write_text(json.dumps(fixed, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (IdeaEngineError, DeckValidationError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "slug": slug, "changes": changes, "critique": critique_deck(fixed)})
    return


def _post_github_release(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/github-release."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    mp4 = ctx.out_dir / f"{slug}.mp4"
    if not mp4.is_file():
        h._json(404, {"ok": False, "error": f"MP4 not found: out/{slug}.mp4"})
        return
    cmd = [sys.executable, str(ctx.scripts / "github_release_uploader.py"), "--mp4", str(mp4)]
    repo = str(body.get("repo") or "").strip()
    tag = str(body.get("tag") or "").strip()
    if repo:
        cmd += ["--repo", repo]
    if tag:
        cmd += ["--tag", tag]
    if body.get("dry_run", True):
        cmd.append("--dry-run")
    if not srv.JOBS.start("github-release", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая задача. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "github-release", "dry_run": bool(body.get("dry_run", True))})
    return


def _post_bootstrap(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/bootstrap."""
    status = bootstrap_environment(start_ollama=True)
    h._json(200, {"ok": True, "system": status, "provider": provider_info()})
    return


def _post_tiktok_refresh(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/tiktok/refresh."""
    res = tiktok_refresh(persist=True)
    h._json(200 if res.get("ok") else 400, {**res, "tiktok": tiktok_status()})
    return


def _post_tiktok_recheck(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/tiktok/recheck."""
    # Re-query uploads TikTok accepted but has not confirmed yet (audit log). Runs as a job.
    cmd = [sys.executable, str(ctx.scripts / "tiktok_uploader.py"), "--recheck-pending", "--verify-wait-sec", "120"]
    if not srv.JOBS.start("tiktok_recheck", "", cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая задача. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "step": "tiktok_recheck"})
    return


def _post_tiktok_upload(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/tiktok/upload."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    mp4 = ctx.out_dir / f"{slug}.mp4"
    if not mp4.is_file():
        h._json(404, {"ok": False, "error": f"MP4 не найден: out/{slug}.mp4"})
        return
    # Fail-closed: if this slug has a deck, refuse upload unless storyboard is approved for current deck.
    # Merged videos from Tab 03 have no decks/<slug>.json and remain uploadable.
    if (ctx.decks_dir / f"{slug}.json").is_file():
        # Fail-closed: any uploaded asset in the deck without a licence blocks publishing.
        try:
            deck_obj = json.loads((ctx.decks_dir / f"{slug}.json").read_text(encoding="utf-8"))
            unlicensed = unlicensed_deck_assets(slug, deck_obj)
        except (OSError, json.JSONDecodeError, AssetStoreError) as exc:
            h._json(409, {"ok": False, "error": f"Проверка лицензий не пройдена: {exc}"})
            return
        if unlicensed:
            h._json(
                409,
                {
                    "ok": False,
                    "error": (
                        "Отправка в TikTok заблокирована: у ассетов не указана лицензия. "
                        "Откройте инспектор ассета, выберите лицензию (CC0, own, PDM, CC BY…) и сохраните: "
                        + ", ".join(unlicensed)
                    ),
                    "unlicensed": unlicensed,
                },
            )
            return
        try:
            sb_status = gate_status(slug)
        except StoryboardGateError as exc:
            h._json(409, {"ok": False, "error": str(exc)})
            return
        if not sb_status["can_master"]:
            h._json(
                409,
                {
                    "ok": False,
                    "error": f"Отправка в TikTok заблокирована: {sb_status['reason']}",
                    "storyboard": sb_status,
                },
            )
            return
    mode = str(body.get("mode") or "inbox").strip().lower()
    if mode not in {"inbox", "direct"}:
        mode = "inbox"
    caption = str(body.get("caption") or "").strip()[:2200]
    dry_run = bool(body.get("dry_run", False))
    cmd = [
        sys.executable,
        str(ctx.scripts / "tiktok_uploader.py"),
        "--mp4", str(mp4),
        "--mode", mode,
    ]
    if caption:
        cmd += ["--caption", caption]
    if dry_run:
        cmd.append("--dry-run")
    if not srv.JOBS.start("tiktok", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая задача. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "tiktok", "mode": mode})
    return


def _post_music_fetch(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/music/fetch."""
    try:
        from music_hub import MusicHubError, fetch_music_track
        res = fetch_music_track(
            str(body.get("asset_url") or ""),
            filename=str(body.get("filename") or ""),
            source=str(body.get("source") or "freepd"),
            license_name=str(body.get("license") or "CC0-1.0"),
            creator=str(body.get("creator") or ""),
            title=str(body.get("title") or ""),
        )
    except (MusicHubError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_real_media_run(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/real-media/run."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    if body.get("offline_only"):
        h._json(400, {"ok": False, "error": "real-media refused under offline_only"})
        return
    try:
        from real_media_sourcing import RealMediaError, apply_real_media_to_deck

        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        source = str(body.get("source") or "all").strip().lower()
        count = int(body.get("count") or 24)
        if not (1 <= count <= 24):
            raise ValueError("count must be in 1..24")
        consensus = bool(
            body.get("consensus") or body.get("multi_agent") or body.get("real_media_consensus")
        )
        result = apply_real_media_to_deck(
            deck, source=source, count=count, consensus=consensus
        )
        validate_deck(result["deck"], check_assets=True)
        if not body.get("dry_run"):
            deck_path.write_text(
                json.dumps(result["deck"], ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
        h._json(
            200,
            {
                "ok": True,
                "slug": slug,
                "wired": result["wired"],
                "scenes": [
                    {
                        "id": s["id"],
                        "file": (s.get("asset") or {}).get("file"),
                        "title": (s.get("asset") or {}).get("title"),
                        "source": (s.get("asset") or {}).get("source"),
                        "reason": s.get("reason"),
                        "alternates": [
                            {"file": a.get("file"), "title": a.get("title"), "source": a.get("source")}
                            for a in (s.get("alternates") or [])
                        ],
                    }
                    for s in result["scenes"]
                ],
                "written": not bool(body.get("dry_run")),
            },
        )
    except (RealMediaError, DeckValidationError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    return


def _post_real_media_override(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/real-media/override."""
    """Replace a slide's primary real-media pick with alternate index from last run scenes payload."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
        slide_id = str(body.get("slide_id") or "").strip()
        alt_index = int(body.get("alt_index"))
    except (ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": f"bad override args: {exc}"})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    scenes = body.get("scenes")
    if not isinstance(scenes, list):
        h._json(400, {"ok": False, "error": "scenes from last /api/real-media/run required"})
        return
    scene = next((s for s in scenes if isinstance(s, dict) and s.get("id") == slide_id), None)
    if scene is None:
        h._json(404, {"ok": False, "error": f"slide {slide_id} not in scenes"})
        return
    alts = list(scene.get("alternates") or [])
    primary = {"file": scene.get("file"), "title": scene.get("title"), "source": scene.get("source")}
    choices = [primary] + alts
    if alt_index < 0 or alt_index >= len(choices) or not choices[alt_index].get("file"):
        h._json(400, {"ok": False, "error": f"alt_index out of range 0..{len(choices)-1}"})
        return
    pick = choices[alt_index]
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        slide = next((s for s in deck.get("slides") or [] if s.get("id") == slide_id), None)
        if slide is None:
            raise ValueError(f"slide {slide_id} missing in deck")
        st = slide.get("type")
        if st == "cinema_clip":
            slide.setdefault("cinema", {})["src"] = pick["file"]
            slide.pop("background_query", None)
        elif st == "broll_cinematic":
            slide.setdefault("broll", {})["image"] = pick["file"]
            slide.pop("background_query", None)
        else:
            raise ValueError(f"slide type {st!r} not eligible")
        validate_deck(deck, check_assets=True)
        deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        h._json(200, {"ok": True, "slug": slug, "slide_id": slide_id, "file": pick["file"], "alt_index": alt_index})
    except (DeckValidationError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    return


def _post_provenance_write(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/provenance/write."""
    try:
        from c2pa_sidecar import C2PASidecarError, write_provenance_sidecar

        media = str(body.get("media") or "").strip()
        if not media:
            slug = _valid_slug(str(body.get("slug") or ""))
            media = str(ctx.out_dir / f"{slug}.mp4")
        claims = body.get("claims") if isinstance(body.get("claims"), list) else []
        res = write_provenance_sidecar(
            media,
            tool=str(body.get("tool") or "dup-presenter"),
            action=str(body.get("action") or "render"),
            claims=[str(c) for c in claims],
            overwrite=bool(body.get("overwrite", False)),
        )
        h._json(200, res)
        return
    except (C2PASidecarError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_voice_trim(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/voice/trim."""
    try:
        from voice_trim import VoiceTrimError, plan_voice_trim

        script = str(body.get("script") or "")
        words = body.get("words")
        captions = body.get("captions")
        if isinstance(words, list):
            raw_words = words
        elif isinstance(captions, list):
            from transcript_cut import extract_words_from_captions

            raw_words = extract_words_from_captions(captions)
        else:
            h._json(400, {"ok": False, "error": "provide words[] or captions[]"})
            return
        extra = body.get("extra_fillers")
        extras = [str(x) for x in extra] if isinstance(extra, list) else []
        res = plan_voice_trim(script, raw_words, extra_fillers=extras)
        h._json(200, res)
        return
    except VoiceTrimError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

ROUTES_JSON: dict[str, Callable[[Any, Any, str, dict], None]] = {
    "/api/workspace/list": _post_workspace_list,
    "/api/workspace/find": _post_workspace_find,
    "/api/workspace/read": _post_workspace_read,
    "/api/workspace/mkdir": _post_workspace_mkdir,
    "/api/internet": _post_internet,
    "/api/power/mode": _post_power_mode,
    "/api/power/quote": _post_power_quote,
    "/api/power/confirm": _post_power_confirm,
    "/api/research/solve": _post_research_solve,
    "/api/research/analyze": _post_research_analyze,
    "/api/critique": _post_critique,
    "/api/critique/autofix": _post_critique_autofix,
    "/api/github-release": _post_github_release,
    "/api/bootstrap": _post_bootstrap,
    "/api/tiktok/refresh": _post_tiktok_refresh,
    "/api/tiktok/recheck": _post_tiktok_recheck,
    "/api/tiktok/upload": _post_tiktok_upload,
    "/api/music/fetch": _post_music_fetch,
    "/api/real-media/run": _post_real_media_run,
    "/api/real-media/override": _post_real_media_override,
    "/api/voice/trim": _post_voice_trim,
    "/api/provenance/write": _post_provenance_write,
}
