"""Cinema, NLE, cutdown and transcript routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); this module owns no mutable global state.
"""

from __future__ import annotations



import json
import re
import sys
from pathlib import Path
from typing import Any
from typing import Callable



_SCRIPTS_DIR = Path(__file__).resolve().parent

if str(_SCRIPTS_DIR) not in sys.path:

    sys.path.insert(0, str(_SCRIPTS_DIR))



from console_context import ConsoleCtx, _paid_required  # noqa: E402

from build_deck import (  # noqa: E402
    DeckValidationError,
    prepare_deck,
    validate_deck,
)
from cinema_api import (  # noqa: E402
    CinemaApiError,
    build_cinema_prompts,
    cinema_api_status,
    generate_batch_runway,
)
from console_system import (  # noqa: E402
    _valid_slug,
    build_timeline,
)
from secret_guard import SecretLeakError  # noqa: E402
from workspace_tools import allowed_roots  # noqa: E402

def _post_cinema_stage_save_slide(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema-stage/save-slide."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    slide_id = str(body.get("slide_id") or "").strip()
    cs_payload = body.get("cinema_stage")
    if not slide_id or not isinstance(cs_payload, dict):
        h._json(400, {"ok": False, "error": "Нужны slide_id и объект cinema_stage"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        h._json(500, {"ok": False, "error": f"Ошибка чтения колоды: {exc}"})
        return
    slides = deck.get("slides") or []
    target = next((s for s in slides if isinstance(s, dict) and str(s.get("id") or "") == slide_id), None)
    if target is None:
        h._json(404, {"ok": False, "error": f"Слайд {slide_id!r} не найден в {slug}"})
        return
    if target.get("type") != "cinema_stage":
        h._json(400, {"ok": False, "error": f"Слайд {slide_id!r} имеет тип {target.get('type')!r}, ожидается cinema_stage"})
        return
    target["cinema_stage"] = cs_payload
    if isinstance(body.get("title"), str) and body["title"].strip():
        target["title"] = body["title"].strip()
    try:
        prepare_deck(deck, check_assets=True)
    except DeckValidationError as exc:
        h._json(400, {"ok": False, "error": f"Валидация cinema_stage не пройдена: {exc}"})
        return
    tmp = deck_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(deck_path)
    h._json(200, {"ok": True, "slug": slug, "slide_id": slide_id, "cinema_stage": target["cinema_stage"]})
    return


def _post_cinema_clip_edit(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/clip_edit."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    slide_id = str(body.get("slide_id") or "").strip()
    action = str(body.get("action") or "").strip().lower()
    if not slide_id:
        h._json(400, {"ok": False, "error": "slide_id is required"})
        return
    if action not in {"trim", "split"}:
        h._json(400, {"ok": False, "error": "action must be trim|split"})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        from cinema_clip_edit import CinemaClipEditError, split_cinema_clip, trim_cinema_clip

        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        if action == "trim":
            if body.get("start_sec") is None:
                h._json(400, {"ok": False, "error": "trim requires start_sec"})
                return
            end_raw = body.get("end_sec")
            end_sec = None if end_raw is None or str(end_raw).strip() == "" else float(end_raw)
            deck = trim_cinema_clip(
                deck,
                slide_id,
                start_sec=float(body.get("start_sec")),
                end_sec=end_sec,
            )
        else:
            if body.get("at_sec") is None:
                h._json(400, {"ok": False, "error": "split requires at_sec"})
                return
            deck = split_cinema_clip(deck, slide_id, at_sec=float(body.get("at_sec")))
        validate_deck(deck, check_assets=False)
    except (CinemaClipEditError, DeckValidationError, ValueError, TypeError, json.JSONDecodeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    tmp = deck_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(deck_path)
    h._json(
        200,
        {
            "ok": True,
            "slug": slug,
            "action": action,
            "slide_id": slide_id,
            "slide_count": len(deck.get("slides") or []),
            "timeline": build_timeline(slug, deck),
        },
    )
    return


def _post_nle(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/nle/op, /api/nle/preview."""
    # Bounded scene ops only — CapCut clone is an explicit non-goal.
    try:
        from nle_preview import ALLOWED_OPS, NlePreviewError, apply_op, boundary_doc, inspect_deck
    except ImportError as exc:
        h._json(500, {"ok": False, "error": f"nle_preview unavailable: {exc}"})
        return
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
    except (OSError, json.JSONDecodeError) as exc:
        h._json(400, {"ok": False, "error": f"deck unreadable: {exc}"})
        return
    if path == "/api/nle/preview":
        h._json(200, {**inspect_deck(deck, slug=slug), "boundary": boundary_doc()})
        return
    op = str(body.get("op") or "").strip().lower()
    if op not in ALLOWED_OPS:
        h._json(
            400,
            {
                "ok": False,
                "error": f"op must be one of {sorted(ALLOWED_OPS)}",
                "boundary": boundary_doc(),
            },
        )
        return
    write = bool(body.get("write", False))
    try:
        result = apply_op(
            deck,
            op,
            slide_id=str(body.get("slide_id") or "").strip() or None,
            start_sec=float(body["start_sec"]) if body.get("start_sec") is not None else None,
            end_sec=float(body["end_sec"]) if body.get("end_sec") is not None else None,
            duration_sec=float(body["duration_sec"]) if body.get("duration_sec") is not None else None,
            src=str(body.get("src") or "").strip() or None,
        )
        if result["changed"]:
            validate_deck(result["deck"], check_assets=False)
        if result["changed"] and write:
            tmp = deck_path.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(result["deck"], ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            tmp.replace(deck_path)
        report = result["report"]
        report["written"] = bool(result["changed"] and write)
        report["boundary"] = boundary_doc()
        h._json(200, report)
    except (NlePreviewError, DeckValidationError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc), "boundary": boundary_doc()})
    return


def _post_cinema_prompts(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/prompts."""
    topic = str(body.get("topic") or "").strip()
    raw_scenes = body.get("scenes")
    if isinstance(raw_scenes, str):
        scenes = [line.strip() for line in raw_scenes.splitlines() if line.strip()]
    elif isinstance(raw_scenes, list):
        scenes = [str(x).strip() for x in raw_scenes if str(x).strip()]
    else:
        scenes = []
    style = str(body.get("style") or "").strip()
    try:
        prompts = build_cinema_prompts(topic, scenes, style=style) if style else build_cinema_prompts(topic, scenes)
    except CinemaApiError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "prompts": prompts, "cinema_api": cinema_api_status()})
    return


def _post_cinema_generate(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/generate."""
    ctx.load_user_env_into_os()
    provider = str(body.get("provider") or "runway").strip().lower()
    kind = str(body.get("kind") or "image").strip().lower()
    prompt = str(body.get("prompt") or "").strip()
    ratio = str(body.get("ratio") or "1280:720").strip()
    try:
        slug = _valid_slug(str(body.get("slug") or "cinema-gen"))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    name = re.sub(r"[^a-zA-Z0-9_-]", "_", str(body.get("name") or "scene_00"))[:48] or "scene_00"
    out_dir = ctx.root / "public" / "cinema" / "generated" / slug
    try:
        from cinema_router import CinemaRouterError, route_generate
        img_path: Path | None = None
        if kind == "video":
            image_rel = str(body.get("image_path") or "").strip()
            if not image_rel:
                raise CinemaApiError("image_path is required for image-to-video")
            img_path = Path(image_rel).resolve()
            allowed_root = (ctx.root / "public" / "cinema").resolve()
            if allowed_root not in img_path.parents:
                raise CinemaApiError("image_path must be inside public/cinema")
        ext = ".mp4" if kind == "video" else ".png"
        res = route_generate(
            provider,
            kind,
            prompt=prompt,
            out_path=out_dir / f"{name}{ext}",
            ratio=ratio,
            model=str(body.get("model") or "").strip(),
            duration=int(body.get("duration") or 5),
            image_path=img_path,
            workflow=body.get("workflow") if isinstance(body.get("workflow"), dict) else None,
        )
    except (CinemaApiError, CinemaRouterError, SecretLeakError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_cinema_batch(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/batch."""
    ctx.load_user_env_into_os()
    raw_scenes = body.get("scenes")
    if isinstance(raw_scenes, str):
        scenes = [line.strip() for line in raw_scenes.splitlines() if line.strip()]
    elif isinstance(raw_scenes, list):
        scenes = [str(x).strip() for x in raw_scenes if str(x).strip()]
    else:
        scenes = []
    topic = str(body.get("topic") or "").strip()
    make_video = bool(body.get("make_video", False))
    try:
        duration = int(body.get("duration") or 5)
        slug = _valid_slug(str(body.get("slug") or "cinema-batch"))
    except (TypeError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    out_dir = ctx.root / "public" / "cinema" / "generated" / slug
    try:
        res = generate_batch_runway(
            scenes, topic=topic, out_dir=out_dir, make_video=make_video, duration=duration
        )
    except (CinemaApiError, SecretLeakError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200 if res.get("ok") else 502, res)
    return


def _post_cinema_oneshot(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/oneshot."""
    # Async via JobRunner (same pattern as /api/generate) — oneshot can take minutes.
    ctx.load_user_env_into_os()
    topic = str(body.get("topic") or "").strip()
    if len(topic) < 8:
        h._json(400, {"ok": False, "error": "topic must be at least 8 characters"})
        return
    try:
        slug = _valid_slug(str(body.get("slug") or "cinema-oneshot"))
        duration = int(body.get("duration") or 20)
        if not (10 <= duration <= 40):
            h._json(400, {"ok": False, "error": "duration must be 10..40"})
            return
        tier = str(body.get("tier") or "previs").strip().lower()
        provider = str(body.get("provider") or "auto").strip().lower()
        mode = str(body.get("mode") or "stitched").strip().lower()
        if body.get("budget") is None or str(body.get("budget")).strip() == "":
            h._json(400, {"ok": False, "error": "budget is required (credit limit for this run)"})
            return
        budget = int(body.get("budget"))
        if budget < 1:
            h._json(400, {"ok": False, "error": "budget must be >= 1"})
            return
        if tier == "hero" and not bool(body.get("approve_all", False)):
            h._json(400, {"ok": False, "error": "tier=hero requires approve_all"})
            return
        lang = "en" if str(body.get("lang") or "ru").strip().lower() == "en" else "ru"
        voice_text = str(body.get("voice_text") or "").strip()
        hq = bool(body.get("hq", False))
        render = bool(body.get("render", False)) or hq
        cmd = [
            sys.executable,
            str(ctx.scripts / "cinema_oneshot.py"),
            "--topic",
            topic,
            "--slug",
            slug,
            "--duration",
            str(duration),
            "--budget",
            str(budget),
            "--provider",
            provider,
            "--tier",
            tier,
            "--mode",
            mode,
            "--lang",
            lang,
        ]
        if bool(body.get("keep_native_audio", False)):
            cmd.append("--keep-native-audio")
        if bool(body.get("approve_all", False)):
            cmd.append("--approve-all")
        if bool(body.get("offline_only", False)):
            cmd.append("--offline-only")
        if render:
            cmd.append("--render")
        if hq:
            cmd.append("--hq")
        if voice_text:
            cmd += ["--voice-text", voice_text]
        plan_source = str(body.get("plan_source") or "llm").strip().lower()
        if plan_source not in {"template", "script", "llm"}:
            h._json(400, {"ok": False, "error": "plan_source must be template|script|llm"})
            return
        cmd += ["--plan-source", plan_source]
        plan_script = str(body.get("plan_script") or "").strip()
        if plan_source == "script":
            if not plan_script:
                h._json(400, {"ok": False, "error": "plan_source=script requires plan_script path"})
                return
            script_path = Path(plan_script)
            if not script_path.is_absolute():
                script_path = (ctx.root / script_path).resolve()
            if not script_path.is_file():
                h._json(400, {"ok": False, "error": f"plan_script not found: {script_path}"})
                return
            try:
                roots = list(allowed_roots())
            except Exception:  # noqa: BLE001
                roots = [ctx.root]
            under_root = False
            for root in roots:
                try:
                    script_path.resolve().relative_to(Path(root).resolve())
                    under_root = True
                    break
                except ValueError:
                    continue
            if not under_root:
                h._json(400, {"ok": False, "error": "plan_script must be under allowed workspace roots"})
                return
            cmd += ["--plan-script", str(script_path)]
        elif plan_script:
            h._json(400, {"ok": False, "error": "plan_script is only valid with plan_source=script"})
            return
        ref_pack = str(body.get("ref_pack") or "").strip()
        claim_lock = bool(body.get("claim_identity_lock", False))
        if claim_lock and not ref_pack:
            h._json(400, {"ok": False, "error": "claim_identity_lock requires ref_pack"})
            return
        if ref_pack:
            cmd += ["--ref-pack", ref_pack]
        if claim_lock:
            cmd.append("--claim-identity-lock")
    except (ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    if not bool(body.get("offline_only", False)):
        if srv.power_mode.consume(str(body.get("paid_token") or ""), "cloud_video_job") is None:
            _paid_required(h, srv, "cloud_video_job", qty=duration)
            return
    if not srv.JOBS.start("cinema_oneshot", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "cinema_oneshot", "async": True})
    return


def _post_cinema_budget_release(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cinema/budget/release."""
    try:
        from cinema_api import budget_release

        res = budget_release(
            int(body.get("cost") or 0),
            reason=str(body.get("reason") or ""),
            task_id=str(body.get("task_id") or "").strip() or None,
            confirm=bool(body.get("confirm", False)),
        )
        h._json(200, res)
        return
    except (CinemaApiError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_broll_search(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/broll/search."""
    try:
        from broll_media import BrollMediaError, search_broll

        query = str(body.get("query") or "").strip()
        if len(query) < 2:
            h._json(400, {"ok": False, "error": "query too short"})
            return
        provider = str(body.get("provider") or "pexels").strip().lower()
        offline_only = bool(body.get("offline_only", False))
        limit = int(body.get("limit") or 6)
        items = search_broll(
            query,
            provider=provider,
            aspect=str(body.get("aspect") or "16:9"),
            limit=limit,
            offline_only=offline_only,
        )
    except (BrollMediaError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "provider": provider, "query": query, "items": items})
    return


def _post_transcript_retime(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/transcript/retime."""
    try:
        from transcript_retime import (
            TranscriptRetimeError,
            apply_retime_to_slide,
            apply_retime_with_audio,
        )

        slug = _valid_slug(str(body.get("slug") or ""))
        slide_id = str(body.get("slide_id") or "").strip()
        edited = str(body.get("edited_text") or "")
        warp_audio = bool(body.get("warp_audio", False))
        if not slide_id:
            h._json(400, {"ok": False, "error": "slide_id is required"})
            return
        deck_path = ctx.decks_dir / f"{slug}.json"
        if not deck_path.is_file():
            h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
            return
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        slides = deck.get("slides") or []
        idx = next((i for i, s in enumerate(slides) if str(s.get("id")) == slide_id), -1)
        if idx < 0:
            h._json(400, {"ok": False, "error": f"slide_id {slide_id!r} not found"})
            return
        warnings: list[str] = []
        slide0 = slides[idx]
        if slide0.get("voice_ssml"):
            warnings.append("voice_ssml dropped by retime (plain voice_text wins)")
        if slide0.get("dialogue"):
            warnings.append("dialogue field present; retime does not rewrite dialogue turns")
        warnings.append(
            "build_deck TTS alignment may overwrite captions at render unless voice_audio is bound"
        )
        if warp_audio or slide0.get("voice_audio"):
            slides[idx], audio_warn = apply_retime_with_audio(
                slides[idx],
                edited,
                public_root=ctx.root / "public",
                warp_audio=warp_audio,
            )
            warnings.extend(audio_warn)
        else:
            slides[idx] = apply_retime_to_slide(slides[idx], edited)
        validate_deck(deck, check_assets=False)
        tmp = deck_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp.replace(deck_path)
    except (TranscriptRetimeError, DeckValidationError, ValueError, TypeError, json.JSONDecodeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(
        200,
        {
            "ok": True,
            "slug": slug,
            "slide_id": slide_id,
            "captions": slides[idx].get("captions"),
            "voice_audio": slides[idx].get("voice_audio"),
            "warp_audio": warp_audio,
            "warnings": warnings,
        },
    )
    return


def _post_transcript_cut(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/transcript/cut."""
    try:
        from transcript_cut import (
            TranscriptCutError,
            asr_words_from_media,
            cut_from_captions,
            extract_words_from_captions,
            plan_keep_intervals,
        )

        mode = str(body.get("mode") or "subsequence").strip().lower()
        edited = str(body.get("edited_text") or "")
        dry = bool(body.get("dry_run", True))
        src = str(body.get("src") or "").strip()
        if mode == "asr_realign":
            if not src:
                h._json(400, {"ok": False, "error": "asr_realign requires src media path"})
                return
            words = asr_words_from_media(
                src,
                model_size=str(body.get("asr_model") or "base"),
                language=str(body.get("asr_language") or "").strip() or None,
            )
            honesty = "ASR phonetic plan via faster-whisper"
        else:
            captions = body.get("captions")
            if not isinstance(captions, list):
                h._json(400, {"ok": False, "error": "subsequence mode requires captions list"})
                return
            words = extract_words_from_captions(captions)
            honesty = "subsequence deletion plan; pass dry_run=false + src/dest to cut"
        intervals = plan_keep_intervals(words, edited)
        if dry:
            h._json(
                200,
                {
                    "ok": True,
                    "dry_run": True,
                    "mode": mode,
                    "intervals": [{"start": s, "end": e} for s, e in intervals],
                    "kept_sec": round(sum(e - s for s, e in intervals), 3),
                    "honesty": honesty,
                },
            )
            return
        dest = str(body.get("dest") or "").strip()
        if not src or not dest:
            h._json(400, {"ok": False, "error": "src and dest required when dry_run=false"})
            return
        kind = str(body.get("kind") or "audio").strip().lower()
        caps = body.get("captions") if isinstance(body.get("captions"), list) else None
        res = cut_from_captions(
            caps,
            edited,
            src,
            dest,
            kind=kind,
            mode=mode,
            asr_model=str(body.get("asr_model") or "base"),
            asr_language=str(body.get("asr_language") or "").strip() or None,
        )
        h._json(200, res)
        return
    except TranscriptCutError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_cutdown(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/cutdown."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    src_deck = ctx.decks_dir / f"{slug}.json"
    if not src_deck.is_file():
        h._json(404, {"ok": False, "error": f"Deck not found: {slug}"})
        return
    from make_cutdown import build_short_cutdown  # noqa: E402

    try:
        deck_data = json.loads(src_deck.read_text(encoding="utf-8"))
        short = build_short_cutdown(deck_data, max_slides=int(body.get("max_slides") or 4))
        out_p = ctx.decks_dir / f"{short['slug']}.json"
        out_p.write_text(json.dumps(short, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except Exception as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "slug": short["slug"], "slides": len(short["slides"]), "aspect": short["aspect"]})
    return


def _post_reframe_render(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/reframe/render."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
        start = float(body.get("start"))
        duration = float(body.get("duration"))
        focus_x = float(body.get("focus_x", 0.5))
        track = bool(body.get("track", False))
    except (TypeError, ValueError) as exc:
        h._json(400, {"ok": False, "error": f"invalid reframe parameters: {exc}"})
        return
    try:
        from reframe_viral import ReframeError, reframe_to_vertical
        src = ctx.out_dir / f"{slug}.mp4"
        res = reframe_to_vertical(src, start=start, duration=duration, focus_x=focus_x, track=track)
    except ReframeError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_reframe_screen(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/reframe/screen."""
    try:
        from screen_reframe import ScreenReframeError, plan_screen_focus, reframe_screen_demo

        src = str(body.get("src") or "").strip()
        if not src:
            slug = _valid_slug(str(body.get("slug") or ""))
            src = str(ctx.out_dir / f"{slug}.mp4")
        start = float(body.get("start", 0.0))
        duration = body.get("duration")
        duration_f = float(duration) if duration is not None else None
        cursor_boost = bool(body.get("cursor_boost", True))
        if bool(body.get("render", False)):
            res = reframe_screen_demo(
                src,
                body.get("out") or None,
                start=start,
                duration=duration_f,
                cursor_boost=cursor_boost,
            )
        else:
            res = plan_screen_focus(src, start=start, duration=duration_f, cursor_boost=cursor_boost)
        h._json(200, res)
        return
    except (ScreenReframeError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_shorts_semantic(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/shorts/semantic."""
    try:
        from semantic_shorts import SemanticShortsError, find_semantic_windows

        src = str(body.get("src") or "").strip()
        if not src:
            slug = _valid_slug(str(body.get("slug") or ""))
            src = str(ctx.out_dir / f"{slug}.mp4")
        caps = body.get("captions")
        caps_path = str(body.get("captions_path") or "").strip() or None
        res = find_semantic_windows(
            src,
            captions=caps if isinstance(caps, list) else None,
            captions_path=caps_path,
            clip_sec=float(body.get("length") or 45),
            top_n=int(body.get("clips") or 3),
        )
        h._json(200, res)
        return
    except (SemanticShortsError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

ROUTES_JSON: dict[str, Callable[[Any, Any, str, dict], None]] = {
    "/api/cinema-stage/save-slide": _post_cinema_stage_save_slide,
    "/api/cinema/clip_edit": _post_cinema_clip_edit,
    "/api/nle/op": _post_nle,
    "/api/nle/preview": _post_nle,
    "/api/cinema/prompts": _post_cinema_prompts,
    "/api/cinema/generate": _post_cinema_generate,
    "/api/cinema/batch": _post_cinema_batch,
    "/api/transcript/retime": _post_transcript_retime,
    "/api/broll/search": _post_broll_search,
    "/api/cinema/oneshot": _post_cinema_oneshot,
    "/api/cutdown": _post_cutdown,
    "/api/reframe/render": _post_reframe_render,
    "/api/transcript/cut": _post_transcript_cut,
    "/api/reframe/screen": _post_reframe_screen,
    "/api/shorts/semantic": _post_shorts_semantic,
    "/api/cinema/budget/release": _post_cinema_budget_release,
}
