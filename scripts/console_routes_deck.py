"""Deck build, render, storyboard and export routes for the local DUP Presenter console.

Handlers receive the shared ConsoleCtx explicitly
(see console_context.py); this module owns no mutable global state.
"""

from __future__ import annotations



import json
import re
import subprocess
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
    bind_asset_to_slide,
    save_from_url,
    update_asset_meta,
)
from batch_factory import (  # noqa: E402
    BatchFactoryError,
    run_batch_factory,
)
from build_deck import (  # noqa: E402
    DeckValidationError,
    validate_deck,
)
from deck_constants import (  # noqa: E402
    ALLOWED_CAPTION_STYLES,
    ALLOWED_SPEAKERS,
    ALLOWED_SPEAKERS_BY_LANG,
    ALLOWED_THEMES,
    ASPECT_DIMS,
)
from console_system import (  # noqa: E402
    _valid_slug,
    build_timeline,
)
from director_presets import (  # noqa: E402
    DirectorPresetError,
    apply_director_preset,
)
from director_engine import ARCHETYPES  # noqa: E402
from fetch_repo import (  # noqa: E402
    RepoFetchError,
    looks_like_remote,
    normalize_git_url,
)
from idea_engine import (  # noqa: E402
    IdeaDeckExistsError,
    IdeaEngineError,
    generate_ideas,
    slugify_topic,
    write_idea_deck,
)
from md_deck import (  # noqa: E402
    MarkdownDeckError,
    MarkdownDeckExists,
    MarkdownImportError,
    write_deck_from_markdown,
)
from plan_deck import voice_ssml  # noqa: E402
from storyboard_gate import (  # noqa: E402
    StoryboardGateError,
    gate_status,
    approve as sb_approve,
    revoke as sb_revoke,
)
from thumbnail_studio import (  # noqa: E402
    ThumbnailError,
    build_thumbnail_props,
    render_thumbnail,
)
from tts_engines import KOKORO_DEFAULT  # noqa: E402
from video_pack import (  # noqa: E402
    VideoPackError,
    pack_cli_args,
    plan_video_pack,
)
from workspace_tools import (  # noqa: E402
    WorkspaceGuardError,
    list_project_dirs,
    project_browse_roots,
)

def _post_slides_reorder(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/slides/reorder."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    order = body.get("order")
    if not isinstance(order, list) or not order:
        h._json(400, {"ok": False, "error": "Передай непустой список id слайдов в поле 'order'"})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    slides = deck.get("slides") or []
    by_id = {str(s.get("id")): s for s in slides}
    req_ids = [str(x) for x in order]
    if len(req_ids) != len(slides) or set(req_ids) != set(by_id.keys()):
        h._json(400, {"ok": False, "error": "Список 'order' должен точно совпадать с текущими id слайдов"})
        return
    deck["slides"] = [by_id[sid] for sid in req_ids]
    try:
        validate_deck(deck)
    except DeckValidationError as exc:
        h._json(400, {"ok": False, "error": f"Валидация не прошла: {exc}"})
        return
    deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    h._json(200, {"ok": True, "slug": slug, "order": req_ids, "timeline": build_timeline(slug, deck)})
    return


def _post_assets_upload(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/assets/upload."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    slide_id = str(body.get("slide_id") or "").strip()
    url = str(body.get("url") or "").strip()
    meta = body.get("meta") if isinstance(body.get("meta"), dict) else {}
    if not url:
        h._json(400, {"ok": False, "error": "Укажи https:// ссылку (url) или отправь файл бинарно"})
        return
    try:
        asset = save_from_url(slug, url, meta=meta)
        if slide_id:
            deck_path = ctx.decks_dir / f"{slug}.json"
            if not deck_path.is_file():
                h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
                return
            deck = json.loads(deck_path.read_text(encoding="utf-8"))
            updated = bind_asset_to_slide(deck, slide_id, asset)
            deck_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except AssetStoreError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "asset": asset, "bound_slide": slide_id or None})
    return


def _post_assets_meta(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/assets/meta."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    rel_file = str(body.get("file") or "").strip()
    patch = body.get("meta") if isinstance(body.get("meta"), dict) else body
    try:
        updated = update_asset_meta(slug, rel_file, patch)
    except AssetStoreError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "asset": updated})
    return


def _post_browse_projects(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/browse-projects."""
    # In-dashboard folder browser (no WinForms focus steal).
    try:
        res = list_project_dirs(str(body.get("path") or ""))
    except WorkspaceGuardError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_pick_folder(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/pick-folder."""
    # Legacy native dialog — optional fallback only (steals focus to WinForms).
    # Prefer /api/browse-projects + in-page modal.
    mode = str(body.get("mode") or "native").strip().lower()
    if mode == "roots":
        h._json(
            200,
            {
                "ok": True,
                "roots": [str(p) for p in project_browse_roots()],
                "prefer": "browse-projects",
                "honesty": "Native FolderBrowserDialog steals focus — use in-dashboard browse.",
            },
        )
        return
    picker = ctx.scripts / "pick_folder.ps1"
    res = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-STA",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(picker),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    chosen = (res.stdout or "").strip().splitlines()
    path_out = next((ln.strip() for ln in chosen if ln.strip()), "")
    h._json(
        200,
        {
            "ok": bool(path_out),
            "path": path_out,
            "native": True,
            "honesty": "Native dialog — focus may leave the browser; prefer in-dashboard picker.",
        },
    )
    return


def _post_generate(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/generate."""
    source = str(body.get("folder") or "").strip()
    if not source:
        h._json(400, {"ok": False, "error": "Укажи локальную папку проекта или ссылку GitHub."})
        return
    suggested_slug = ""
    if looks_like_remote(source):
        try:
            source, suggested_slug = normalize_git_url(source)
        except RepoFetchError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
    elif not Path(source).is_dir():
        h._json(400, {"ok": False, "error": f"Папка проекта не найдена: {source!r}"})
        return
    else:
        suggested_slug = Path(source).name
    try:
        slug = _valid_slug(str(body.get("slug") or suggested_slug))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    provider = "cloud" if body.get("provider") == "cloud" else "ollama"
    lang = "en" if body.get("lang") == "en" else "ru"
    speaker = str(body.get("speaker") or (KOKORO_DEFAULT if lang == "en" else "eugene")).strip()
    if speaker not in ALLOWED_SPEAKERS_BY_LANG[lang]:
        h._json(400, {"ok": False, "error": f"Голос {speaker!r} не подходит для языка {lang!r}"})
        return
    theme = str(body.get("theme") or "neon_cyber").strip()
    if theme not in ALLOWED_THEMES:
        h._json(400, {"ok": False, "error": f"Неизвестная тема: {theme}"})
        return
    aspect = str(body.get("aspect") or "16:9")
    if aspect not in ASPECT_DIMS:
        aspect = "16:9"
    voice_mode = "podcast" if body.get("voice_mode") == "podcast" else "single"
    burn_captions = body.get("burn_captions", True) is not False
    model = str(body.get("model") or "").strip()
    slides = int(body.get("slides") or 6)
    slides = max(3, min(12, slides))
    cmd = [
        sys.executable, str(ctx.scripts / "make_project_deck.py"),
        source, "--slug", slug, "--provider", provider, "--slides", str(slides),
        "--lang", lang, "--speaker", speaker, "--theme", theme,
        "--aspect", aspect, "--voice-mode", voice_mode, "--render", "--draft",
    ]
    if not burn_captions:
        cmd.append("--no-captions")
    if model:
        cmd += ["--model", model]
    if body.get("real_media"):
        if body.get("offline_only"):
            h._json(400, {"ok": False, "error": "--real-media refused under offline_only"})
            return
        cmd.append("--real-media")
        src = str(body.get("real_media_source") or "all").strip().lower()
        if src:
            cmd += ["--real-media-source", src]
        if body.get("real_media_count") is not None:
            try:
                cnt = int(body["real_media_count"])
            except (TypeError, ValueError):
                h._json(400, {"ok": False, "error": "real_media_count must be int"})
                return
            if not (1 <= cnt <= 24):
                h._json(400, {"ok": False, "error": "real_media_count must be in 1..24"})
                return
            cmd += ["--real-media-count", str(cnt)]
        if body.get("real_media_consensus") or body.get("consensus") or body.get("multi_agent"):
            cmd.append("--consensus")
    if not srv.JOBS.start("generate", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "generate"})
    return


def _post_feedback(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/feedback."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    feedback = str(body.get("feedback") or "").strip()
    if not feedback:
        h._json(400, {"ok": False, "error": "Напиши, что нужно поменять в ролике."})
        return
    provider = "cloud" if body.get("provider") == "cloud" else "ollama"
    lang = "en" if body.get("lang") == "en" else "ru"
    speaker = str(body.get("speaker") or "").strip()
    theme = str(body.get("theme") or "neon_cyber").strip()
    aspect = str(body.get("aspect") or "16:9")
    if aspect not in ASPECT_DIMS:
        aspect = "16:9"
    voice_mode = "podcast" if body.get("voice_mode") == "podcast" else "single"
    burn_captions = body.get("burn_captions", True) is not False
    model = str(body.get("model") or "").strip()
    cmd = [
        sys.executable, str(ctx.scripts / "make_project_deck.py"),
        "--slug", slug, "--feedback", feedback, "--provider", provider, "--lang", lang,
        "--theme", theme, "--aspect", aspect, "--voice-mode", voice_mode, "--render", "--draft",
    ]
    if speaker:
        cmd += ["--speaker", speaker]
    if not burn_captions:
        cmd.append("--no-captions")
    if model:
        cmd += ["--model", model]
    if not srv.JOBS.start("feedback", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "feedback"})
    return


def _post_import_md(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/import-md."""
    markdown = str(body.get("markdown") or "")
    if not markdown.strip():
        h._json(400, {"ok": False, "error": "Вставь Markdown-текст с блоком front matter (slug, lang и слайды)."})
        return
    try:
        deck = write_deck_from_markdown(markdown, ctx.decks_dir)
    except MarkdownDeckExists as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    except MarkdownImportError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except MarkdownDeckError as exc:
        h._json(400, {"ok": False, "error": f"Markdown не разобран: {exc}"})
        return
    h._json(200, {"ok": True, "slug": deck["slug"]})
    return


def _post_ideas(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/ideas."""
    ctx.load_user_env_into_os()
    topic = str(body.get("topic") or "").strip()
    lang = str(body.get("lang") or "ru").strip().lower()
    genre = str(body.get("genre") or "all").strip().lower()
    mode = str(body.get("mode") or "template").strip().lower()
    model = str(body.get("model") or "").strip()
    try:
        count = int(body.get("count") or 5)
    except (TypeError, ValueError):
        h._json(400, {"ok": False, "error": "count должен быть числом от 1 до 7"})
        return
    web_search = bool(body.get("web_search", False))
    multi_agent = bool(body.get("multi_agent", False))
    ma_models = None
    raw_models = str(body.get("multi_agent_models") or "").strip()
    if raw_models:
        ma_models = [p.strip().lower() for p in raw_models.split(",") if p.strip()]
    ma_judge = str(body.get("multi_agent_judge") or "").strip() or None
    try:
        res = generate_ideas(
            topic,
            lang=lang,
            genre=genre,
            count=count,
            mode=mode,
            model=model,
            web_search=web_search,
            multi_agent=multi_agent,
            multi_agent_models=ma_models,
            multi_agent_judge=ma_judge,
            multi_agent_slug=slugify_topic(topic) if topic else "ideas",
        )
    except IdeaEngineError as exc:
        h._json(
            400 if (mode == "template" or web_search or multi_agent) else 502,
            {"ok": False, "error": str(exc)},
        )
        return
    h._json(200, res)
    return


def _post_ideas_to_deck(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/ideas/to-deck."""
    idea = body.get("idea")
    slug = str(body.get("slug") or "").strip()
    overwrite = bool(body.get("overwrite", False))
    try:
        deck, deck_path = write_idea_deck(idea, ctx.decks_dir, slug=slug, overwrite=overwrite)
    except IdeaDeckExistsError as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    except (IdeaEngineError, DeckValidationError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "slug": deck["slug"], "path": str(deck_path)})
    return


def _wizard_base_slug(topic: str, archetype: str, explicit: str) -> str:
    if explicit:
        return explicit
    genre = str(ARCHETYPES[archetype]["genre"])
    return slugify_topic(f"{topic}-{genre}")


def _wizard_free_slug(ctx: ConsoleCtx, base: str) -> str:
    candidate = base[:63]
    if not (ctx.decks_dir / f"{candidate}.json").is_file():
        return candidate
    for index in range(2, 100):
        suffix = f"-{index}"
        candidate = f"{base[: 63 - len(suffix)]}{suffix}"
        if not (ctx.decks_dir / f"{candidate}.json").is_file():
            return candidate
    raise ValueError("Не удалось подобрать свободное имя для новой раскадровки.")


def _post_wizard_draft(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/wizard/draft: create an archetype-directed deck for the Simple Wizard."""
    from draft_from_prompt import DraftFromPromptError, draft_from_prompt
    from env_doctor import pick_local_planner

    topic = str(body.get("topic") or "").strip()
    archetype = str(body.get("archetype") or "storytelling").strip()
    aspect = str(body.get("aspect") or "16:9").strip()
    lang = "en" if body.get("lang") == "en" else "ru"
    speaker = str(body.get("speaker") or ("am_michael" if lang == "en" else "eugene")).strip()
    force_new = body.get("force_new") is True
    if len(topic) < 2:
        h._json(400, {"ok": False, "error": "Введите тему длиной не менее двух символов."})
        return
    if archetype not in ARCHETYPES:
        h._json(400, {"ok": False, "error": f"Неизвестный режиссёрский архетип: {archetype}"})
        return
    if aspect not in ASPECT_DIMS:
        h._json(400, {"ok": False, "error": "aspect должен быть 16:9, 9:16 или 1:1"})
        return
    try:
        base_slug = _wizard_base_slug(topic, archetype, str(body.get("slug") or "").strip())
        existing_path = ctx.decks_dir / f"{base_slug}.json"
        if existing_path.is_file() and not force_new and not str(body.get("slug") or "").strip():
            deck = json.loads(existing_path.read_text(encoding="utf-8"))
            h._json(
                200,
                {
                    "ok": True,
                    "slug": base_slug,
                    "deck": deck,
                    "idea": {
                        "title": deck.get("title") or topic,
                        "genre": str(ARCHETYPES[archetype]["genre"]),
                        "hook": "",
                        "director_archetype": str(deck.get("director_archetype") or archetype),
                    },
                    "source": "existing",
                    "model": "",
                    "fallback": False,
                    "reused": True,
                    "fallback_reason": "",
                    "planner_note": (
                        f"По этой теме уже есть раскадровка «{base_slug}». Открыта сохранённая версия. "
                        "Чтобы собрать новую, нажмите «Сделать новую раскадровку»."
                    ),
                },
            )
            return
        slug = _wizard_free_slug(ctx, base_slug) if force_new or existing_path.is_file() else base_slug
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return

    planner = pick_local_planner()
    draft_kwargs = {
        "lang": lang,
        "genre": str(ARCHETYPES[archetype]["genre"]),
        "slug": slug,
        "write": True,
        "overwrite": False,
        "count": 1,
        "director_archetype": archetype,
        "aspect": aspect,
        "speaker": speaker,
    }
    fallback_reason = ""
    try:
        if planner["mode"] == "ollama":
            try:
                result = draft_from_prompt(
                    topic,
                    mode="ollama",
                    model=str(planner["model"]),
                    **draft_kwargs,
                )
            except DraftFromPromptError as local_exc:
                result = draft_from_prompt(topic, mode="template", **draft_kwargs)
                fallback_reason = (
                    f"{planner['note']} Модель не ответила, поэтому раскадровка собрана офлайн-шаблоном. "
                    f"Причина: {local_exc}"
                )
        else:
            result = draft_from_prompt(topic, mode="template", **draft_kwargs)
            fallback_reason = planner["note"]
        if fallback_reason:
            result["fallback"] = True
            result["fallback_reason"] = fallback_reason
        deck_path = ctx.decks_dir / f"{result['slug']}.json"
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
    except (DraftFromPromptError, OSError, json.JSONDecodeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    source = "template" if result.get("fallback") else (result.get("source") or planner["mode"])
    h._json(
        200,
        {
            "ok": True,
            "slug": result["slug"],
            "deck": deck,
            "idea": result["idea"],
            "source": source,
            "model": "" if result.get("fallback") else str(planner.get("model") or ""),
            "fallback": bool(result.get("fallback")),
            "reused": False,
            "fallback_reason": str(result.get("fallback_reason") or ""),
            "planner_note": str(result.get("fallback_reason") or planner.get("note") or ""),
        },
    )
    return


def _post_wizard_render(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/wizard/render: CPU-only, offline draft → reviewed storyboard → final MP4/QA."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    cmd = [sys.executable, str(ctx.scripts / "wizard_build.py"), slug]
    if not srv.JOBS.start("wizard-build", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождитесь её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "wizard-build", "quality": "standard", "hw_accel": "cpu", "offline_only": True})
    return


def _post_save_deck(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/save-deck."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    deck = json.loads(deck_path.read_text(encoding="utf-8"))
    if "theme" in body and body["theme"] in ALLOWED_THEMES:
        deck["theme"] = body["theme"]
    if "aspect" in body and body["aspect"] in ASPECT_DIMS:
        # A format change rewrites the master's dimensions. Refuse unless explicitly confirmed, and
        # refuse before writing anything, so a stale console selector cannot silently re-aspect a deck.
        old_aspect = str(deck.get("aspect") or "16:9")
        if body["aspect"] != old_aspect and not bool(body.get("confirm_aspect_change")):
            h._json(409, {
                "ok": False,
                "error": f"Смена формата {old_aspect} → {body['aspect']} не подтверждена. "
                         "Сохранение отменено, файл не изменён.",
            })
            return
        deck["aspect"] = body["aspect"]
        deck["width"], deck["height"] = ASPECT_DIMS[body["aspect"]]
    if "burn_captions" in body:
        deck["burn_captions"] = bool(body["burn_captions"])
    if "caption_style" in body:
        style = str(body.get("caption_style") or "").strip()
        if style not in ALLOWED_CAPTION_STYLES:
            h._json(400, {"ok": False, "error": f"Стиль субтитров {style!r} не поддерживается; допустимо: {sorted(ALLOWED_CAPTION_STYLES)}"})
            return
        deck["caption_style"] = style
    if "background_enabled" in body:
        existing_bg = deck.get("background") if isinstance(deck.get("background"), dict) else {}
        prov = str(body.get("background_provider") or existing_bg.get("provider") or "pixabay")
        deck["background"] = {
            **existing_bg,
            "enabled": bool(body["background_enabled"]),
            "provider": prov if prov in {"pexels", "pixabay"} else "pixabay",
        }
    if "music_enabled" in body:
        existing_music = deck.get("music") if isinstance(deck.get("music"), dict) else {}
        deck["music"] = {
            **existing_music,
            "enabled": bool(body["music_enabled"]),
            "volume": existing_music.get("volume", 0.12),
        }
    voice = deck.setdefault("voice", {})
    if body.get("speaker"):
        voice["speaker"] = str(body["speaker"])
    if body.get("voice_mode") in {"single", "podcast"}:
        voice["mode"] = body["voice_mode"]

    edits = body.get("slides")
    if isinstance(edits, list):
        by_id = {s.get("id"): s for s in deck.get("slides") or []}
        for ed in edits:
            target = by_id.get(ed.get("id"))
            if not target:
                continue
            if "title" in ed:
                target["title"] = str(ed["title"]).strip()
            if "subtitle" in ed:
                target["subtitle"] = str(ed["subtitle"]).strip()
            if "background_query" in ed:
                bq = str(ed["background_query"] or "").strip()
                if bq:
                    target["background_query"] = bq
                else:
                    target.pop("background_query", None)
            if "voice_text" in ed:
                vt = str(ed["voice_text"]).strip()
                if vt:
                    target["voice_text"] = vt
                    target["voice_ssml"] = voice_ssml(vt, rate=voice.get("rate", "95%"))
            if "camera_variant" in ed:
                camera_variant = str(ed["camera_variant"] or "").strip()
                if camera_variant not in {"center_push", "left_orbit", "right_orbit", "low_drift"}:
                    h._json(400, {"ok": False, "error": f"Slide {target.get('id')}: unsupported camera_variant"})
                    return
                target["camera_variant"] = camera_variant
            if isinstance(ed.get("bullets"), list) and "bullets" in target:
                for i, b_ed in enumerate(ed["bullets"]):
                    if i < len(target["bullets"]):
                        target["bullets"][i]["title"] = str(b_ed.get("title", "")).strip()
                        target["bullets"][i]["desc"] = str(b_ed.get("desc", "")).strip()
            if isinstance(ed.get("kpis"), list) and target.get("type") == "kpi":
                kpis_new = []
                for k_ed in ed["kpis"]:
                    value = str(k_ed.get("value", "")).strip()
                    label = str(k_ed.get("label", "")).strip()
                    if not (1 <= len(value) <= 12) or not label:
                        h._json(400, {"ok": False, "error": f"Slide {target.get('id')}: kpi value must be 1..12 chars and label required"})
                        return
                    kpis_new.append({"value": value, "label": label})
                target["kpis"] = kpis_new

    try:
        validate_deck(deck)
    except DeckValidationError as exc:
        h._json(400, {"ok": False, "error": f"Валидация не прошла: {exc}"})
        return
    deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2), encoding="utf-8")

    if body.get("render", True):
        # Saving edits changes the deck, which invalidates any storyboard approval:
        # the save path builds a DRAFT only. Master MP4 needs a new approval (/api/render).
        cmd = [sys.executable, str(ctx.scripts / "build_deck.py"), str(deck_path), "--render", "--draft"]
        if not srv.JOBS.start("save-render", slug, cmd):
            h._json(409, {"ok": False, "error": "Сохранено, но уже идёт другая сборка."})
            return
        h._json(202, {"ok": True, "slug": slug, "step": "save-render"})
        return
    h._json(200, {"ok": True, "slug": slug, "saved": True})
    return


def _post_render(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/render."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    speaker = str(body.get("speaker") or "").strip()
    if speaker:
        if speaker not in ALLOWED_SPEAKERS:
            h._json(400, {"ok": False, "error": f"Неизвестный голос: {speaker}"})
            return
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        deck.setdefault("voice", {})["speaker"] = speaker
        try:
            validate_deck(deck)
        except DeckValidationError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2), encoding="utf-8")

    is_draft = bool(body.get("draft"))
    cmd = [sys.executable, str(ctx.scripts / "build_deck.py"), str(deck_path), "--render"]
    if is_draft:
        cmd.append("--draft")
    elif str(body.get("only_slide") or "").strip():
        h._json(400, {"ok": False, "error": "Мастер-сборка по одному слайду не допускается: для проверки собери черновик"})
        return
    else:
        # Fail-closed: master MP4 only for a storyboard-approved deck + draft (build_deck re-checks).
        try:
            sb_status = gate_status(slug)
        except StoryboardGateError as exc:
            h._json(409, {"ok": False, "error": str(exc)})
            return
        if not sb_status["can_master"]:
            h._json(409, {"ok": False, "error": f"Мастер заблокирован: {sb_status['reason']}", "storyboard": sb_status})
            return
        cmd.append("--require-storyboard")
    only_slide = str(body.get("only_slide") or "").strip()
    if only_slide:
        if not re.match(r"^[A-Za-z0-9_-]+$", only_slide):
            h._json(400, {"ok": False, "error": "Invalid only_slide id"})
            return
        cmd += ["--only-slide", only_slide]
    if body.get("offline_only"):
        cmd.append("--offline-only")
    if body.get("real_media"):
        if body.get("offline_only"):
            h._json(400, {"ok": False, "error": "--real-media refused under offline_only"})
            return
        cmd.append("--real-media")
        src = str(body.get("real_media_source") or "all").strip().lower()
        if src:
            cmd += ["--real-media-source", src]
        if body.get("real_media_count") is not None:
            try:
                cnt = int(body["real_media_count"])
            except (TypeError, ValueError):
                h._json(400, {"ok": False, "error": "real_media_count must be int"})
                return
            if not (1 <= cnt <= 24):
                h._json(400, {"ok": False, "error": "real_media_count must be in 1..24"})
                return
            cmd += ["--real-media-count", str(cnt)]
        if body.get("multi_agent") or body.get("consensus") or body.get("real_media_consensus"):
            cmd.append("--consensus")
    elif body.get("multi_agent") or body.get("consensus"):
        h._json(
            400,
            {
                "ok": False,
                "error": "multi_agent/consensus on /api/render requires real_media=true "
                "(Idea Engine has its own multi_agent flag)",
            },
        )
        return
    quality = str(body.get("quality") or "standard").strip().lower()
    if quality not in ("standard", "high", "uhd"):
        h._json(400, {"ok": False, "error": "quality must be 'standard', 'high', or 'uhd'"})
        return
    if quality == "uhd":
        cmd.append("--uhd")
    elif quality == "high":
        # build_deck refuses --hq with --no-sharpen/--legacy-reencode; the console sends neither.
        cmd.append("--hq")
    if body.get("crf") is not None:
        try:
            crf_val = int(body["crf"])
        except (TypeError, ValueError):
            h._json(400, {"ok": False, "error": "Invalid crf integer"})
            return
        if not (14 <= crf_val <= 32):
            h._json(400, {"ok": False, "error": "crf must be in [14, 32]"})
            return
        cmd += ["--crf", str(crf_val)]
    hw_accel = str(body.get("hw_accel") or "auto").strip().lower()
    if hw_accel not in ("auto", "qsv", "cpu"):
        h._json(400, {"ok": False, "error": "hw_accel must be 'auto', 'qsv', or 'cpu'"})
        return
    cmd += ["--hw-accel", hw_accel]
    if not srv.JOBS.start("render", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "render", "only_slide": only_slide or None, "draft": is_draft,
                  "quality": quality})
    return


def _post_storyboard_build(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/storyboard/build."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    try:
        sb_status = gate_status(slug)
    except StoryboardGateError as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    if not sb_status["draft_fresh"]:
        h._json(409, {"ok": False, "error": f"Нельзя собрать раскадровку: {sb_status['reason']}", "storyboard": sb_status})
        return
    cmd = [sys.executable, str(ctx.scripts / "storyboard_gate.py"), "build", slug]
    if not srv.JOBS.start("storyboard", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "storyboard"})
    return


def _post_storyboard_decision(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/storyboard/approve, /api/storyboard/revoke."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    try:
        sb_status = sb_approve(slug) if path.endswith("/approve") else sb_revoke(slug)
    except StoryboardGateError as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "status": sb_status})
    return


def _post_pronunciation(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/pronunciation."""
    from ru_speech import get_latin_ru, save_pronunciation_overrides  # noqa: E402

    raw = body.get("overrides")
    if not isinstance(raw, dict):
        h._json(400, {"ok": False, "error": "Expected JSON object 'overrides'"})
        return
    save_pronunciation_overrides({str(k): str(v) for k, v in raw.items()})
    h._json(200, {"ok": True, "overrides": raw, "total_entries": len(get_latin_ru())})
    return


def _post_doctor(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/doctor."""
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
        from deck_doctor import load_and_diagnose

        report = load_and_diagnose(deck_path, overwrite=bool(body.get("overwrite", False)))
    except Exception as exc:  # noqa: BLE001 — surface doctor failures honestly
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, {"ok": bool(report.get("ok")), "slug": slug, **report})
    return


def _post_claim_audit(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/claim-audit."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    repo_raw = str(body.get("repo") or "").strip()
    if not repo_raw:
        h._json(400, {"ok": False, "error": "repo path is required"})
        return
    repo_path = Path(repo_raw)
    if not repo_path.is_absolute():
        repo_path = (ctx.root / repo_path).resolve()
    if not repo_path.is_dir():
        h._json(400, {"ok": False, "error": f"repo is not a directory: {repo_path}"})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        from claim_audit import audit_deck

        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        report = audit_deck(deck, repo_root=repo_path)
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, {"ok": bool(report.get("ok")), "slug": slug, "repo": str(repo_path), **report})
    return


def _post_translate_deck(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/translate-deck."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    target_lang = str(body.get("target_lang") or "").strip().lower()
    write = bool(body.get("write", False))
    overwrite = bool(body.get("overwrite", False))
    offline_only = bool(body.get("offline_only", False))
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        from translate_deck import SUPPORTED_TARGET_LANGS, DeckTranslationError, translate_deck

        if target_lang not in SUPPORTED_TARGET_LANGS:
            h._json(
                400,
                {"ok": False, "error": f"target_lang must be one of {sorted(SUPPORTED_TARGET_LANGS)}"},
            )
            return
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        translated = translate_deck(deck, target_lang=target_lang, offline_only=offline_only)
        out_slug = str(translated.get("slug") or f"{slug}-{target_lang}")
        out_path = ctx.decks_dir / f"{out_slug}.json"
        written = False
        if write:
            if out_path.is_file() and not overwrite:
                h._json(409, {"ok": False, "error": f"exists: {out_path.name}; pass overwrite=true"})
                return
            validate_deck(translated)
            out_path.write_text(json.dumps(translated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            written = True
    except (DeckTranslationError, DeckValidationError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(
        200,
        {
            "ok": True,
            "written": written,
            "source_slug": slug,
            "slug": out_slug,
            "target_lang": target_lang,
            "slides": len(translated.get("slides") or []),
            "path": str(out_path.relative_to(ctx.root)).replace("\\", "/") if written else "",
        },
    )
    return


def _post_brands_apply(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/brands/apply."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    kit_id = str(body.get("brand_kit") or body.get("kit_id") or "").strip()
    if not kit_id:
        h._json(400, {"ok": False, "error": "brand_kit is required"})
        return
    write = bool(body.get("write", False))
    override_existing = bool(body.get("override_existing", False))
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        from brand_kits import BrandKitError, apply_brand_kit

        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        updated, changes = apply_brand_kit(deck, kit_id, override_existing=override_existing)
        validate_deck(updated)
        written = False
        if write:
            deck_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            written = True
    except (BrandKitError, DeckValidationError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "written": written, "slug": slug, "brand_kit": kit_id, "changes": changes})
    return


def _post_apply_preset(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/apply-preset."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    preset_id = str(body.get("preset") or "").strip()
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
        updated = apply_director_preset(deck, preset_id, override_existing=True)
        validate_deck(updated)
        deck_path.write_text(json.dumps(updated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except (DirectorPresetError, DeckValidationError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, {"ok": True, "slug": slug, "preset": preset_id})
    return


def _post_thumbnail(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/thumbnail."""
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
        props = build_thumbnail_props(
            deck=deck,
            accent_badge=str(body.get("badge") or ""),
        )
        out_png = ctx.out_dir / f"{slug}_cover.png"
        res = render_thumbnail(out_png, props, dry_run=False)
    except ThumbnailError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_video_pack_plan(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/video-pack/plan."""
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
        plan = plan_video_pack(
            deck_path,
            include_short=bool(body.get("include_short", True)),
            include_thumbnail=bool(body.get("include_thumbnail", True)),
            translate_to=str(body.get("translate_to") or ""),
            preset=str(body.get("preset") or ""),
        )
    except (VideoPackError, DirectorPresetError, DeckValidationError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, plan)
    return


def _post_video_pack_build(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/video-pack/build."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_path = ctx.decks_dir / f"{slug}.json"
    if not deck_path.is_file():
        h._json(404, {"ok": False, "error": f"Колода не найдена: {slug}"})
        return
    # Fail-closed: video_pack renders master with --require-storyboard, so check the gate up front.
    try:
        sb_status = gate_status(slug)
    except StoryboardGateError as exc:
        h._json(409, {"ok": False, "error": str(exc)})
        return
    if not sb_status["can_master"]:
        h._json(409, {"ok": False, "error": f"Video Pack заблокирован: {sb_status['reason']}", "storyboard": sb_status})
        return
    # Never replace existing MP4s implicitly: overwrite only on explicit opt-in.
    cmd = [
        sys.executable,
        str(ctx.scripts / "video_pack.py"),
        *pack_cli_args(
            deck_path,
            include_short=bool(body.get("include_short", True)),
            include_thumbnail=bool(body.get("include_thumbnail", True)),
            translate_to=str(body.get("translate_to") or "").strip(),
            overwrite=body.get("overwrite") is True,
        ),
    ]
    if not srv.JOBS.start("video_pack", slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт сборка. Дождись окончания в «Логах»."})
        return
    h._json(202, {"ok": True, "slug": slug, "step": "video_pack"})
    return


def _post_scorm_pack(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/scorm/pack."""
    try:
        from scorm_pack import ScormPackError, build_scorm_pack

        slug = _valid_slug(str(body.get("slug") or ""))
        mp4 = ctx.root / "out" / f"{slug}.mp4"
        title = str(body.get("title") or slug)
        res = build_scorm_pack(mp4, title=title, zip_pack=bool(body.get("zip", True)))
    except (ScormPackError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _resolved_for_qa(ctx: ConsoleCtx, slug: str) -> dict | None:
    """Load the resolved deck that belongs to this slug. A foreign last-build file is ignored."""
    candidates = (
        ctx.root / "src" / "generated" / "resolved" / f"{slug}.json",
        ctx.root / "src" / "generated" / "deck_resolved.json",
        ctx.root / "work" / slug / "resolved_deck.json",
    )
    for path in candidates:
        if not path.is_file():
            continue
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(loaded, dict):
            continue
        if isinstance(loaded.get("resolved"), dict) and "slides" not in loaded:
            loaded = loaded["resolved"]
        if str(loaded.get("slug") or "") == slug:
            return loaded
    return None


def _post_qa(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/qa."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    mp4 = ctx.out_dir / f"{slug}.mp4"
    if not mp4.is_file():
        h._json(404, {"ok": False, "error": f"MP4 not found: out/{slug}.mp4"})
        return
    from media_qa import qa_report_path, run_media_qa  # noqa: E402

    qa_quality = str(body.get("quality") or "").strip().lower() or None
    if qa_quality is not None and qa_quality not in ("standard", "high", "uhd"):
        h._json(400, {"ok": False, "error": "quality must be 'standard', 'high', or 'uhd'"})
        return
    resolved = _resolved_for_qa(ctx, slug)
    try:
        rep = run_media_qa(
            mp4,
            resolved=resolved,
            expect_loudnorm=bool(body.get("expect_loudnorm", True)),
            quality=qa_quality,
        )
    except Exception as exc:
        h._json(500, {"ok": False, "error": str(exc)})
        return
    qa_path = qa_report_path(mp4)
    qa_path.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    h._json(200 if rep["ok"] else 422, rep)
    return


def _post_qa_contact_sheet_init(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/qa/contact-sheet/init."""
    try:
        from contact_sheet_review import ContactSheetReviewError, init_from_frames

        slug = _valid_slug(str(body.get("slug") or ""))
        limit = int(body.get("limit") or 8)
        res = init_from_frames(slug, out_dir=ctx.out_dir, work_dir=ctx.work_dir, max_frames=limit)
        h._json(200, {k: v for k, v in res.items() if k != "review"})
        return
    except (ContactSheetReviewError, ValueError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_qa_contact_sheet_pin(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/qa/contact-sheet/pin."""
    try:
        from contact_sheet_review import ContactSheetReviewError, add_pin

        slug = _valid_slug(str(body.get("slug") or ""))
        res = add_pin(
            slug,
            sec=float(body.get("sec")),
            note=str(body.get("note") or ""),
            severity=str(body.get("severity") or "info"),
            frame_file=str(body.get("frame_file") or "").strip() or None,
            work_dir=ctx.work_dir,
        )
        h._json(200, res)
        return
    except (ContactSheetReviewError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return


def _post_merge(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/merge."""
    try:
        out_slug = _valid_slug(str(body.get("out_slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    raw_clips = body.get("clips")
    if not isinstance(raw_clips, list) or len(raw_clips) < 2:
        h._json(400, {"ok": False, "error": "Выбери минимум 2 видео для склейки."})
        return
    clips: list[str] = []
    for c in raw_clips:
        try:
            cs = _valid_slug(str(c))
        except ValueError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        if not (ctx.out_dir / f"{cs}.mp4").is_file():
            h._json(404, {"ok": False, "error": f"Видео не найдено: out/{cs}.mp4"})
            return
        clips.append(cs)
    cmd = [sys.executable, str(ctx.scripts / "merge_videos.py"), "--out", out_slug, *clips]
    if not srv.JOBS.start("merge", out_slug, cmd):
        h._json(409, {"ok": False, "error": "Уже идёт другая сборка. Дождись её завершения."})
        return
    h._json(202, {"ok": True, "slug": out_slug, "step": "merge"})
    return


def _post_batch_factory(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/batch-factory."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_file = ctx.decks_dir / f"{slug}.json"
    if not deck_file.is_file():
        h._json(404, {"ok": False, "error": f"Дека не найдена: decks/{slug}.json"})
        return
    raw_langs = body.get("langs")
    langs = [str(x).strip().lower() for x in raw_langs if str(x).strip()] if isinstance(raw_langs, list) else None
    try:
        res = run_batch_factory(
            deck_file,
            langs=langs,
            include_short=bool(body.get("include_short", True)),
            include_otio=bool(body.get("include_otio", True)),
            include_thumbnails=bool(body.get("include_thumbnails", True)),
            translate=bool(body.get("translate", False)),
            offline_only=bool(body.get("offline_only", False)),
            render=False,
            dry_run=bool(body.get("dry_run", True)),
            decks_dir=ctx.decks_dir,
        )
    except BatchFactoryError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_export_otio(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/export/otio."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_file = ctx.decks_dir / f"{slug}.json"
    if not deck_file.is_file():
        h._json(404, {"ok": False, "error": f"Дека не найдена: decks/{slug}.json"})
        return
    try:
        from export_otio import OTIOExportError, export_otio
        res = export_otio(
            deck_file,
            overwrite=True,
            require_resolved=bool(body.get("require_resolved", False)),
            include_music=bool(body.get("include_music", True)),
            out_dir=ctx.out_dir,
        )
        res["rel_path"] = f"out/{slug}.otio"
    except OTIOExportError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_export_pptx(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/export/pptx."""
    try:
        slug = _valid_slug(str(body.get("slug") or ""))
    except ValueError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    deck_file = ctx.decks_dir / f"{slug}.json"
    if not deck_file.is_file():
        h._json(404, {"ok": False, "error": f"Дека не найдена: decks/{slug}.json"})
        return
    try:
        from export_pptx import PptxExportError, export_deck_pptx

        res = export_deck_pptx(
            deck_file,
            out=str(body.get("out") or "").strip() or None,
            overwrite=bool(body.get("overwrite", True)),
        )
        res["rel_path"] = f"out/{slug}.pptx"
    except PptxExportError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return


def _post_import_office(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/import-office."""
    source = str(body.get("source") or "").strip()
    if not source:
        h._json(400, {"ok": False, "error": "source path required (or POST binary to /api/import-office)"})
        return
    try:
        from office_deck import OfficeDeckError, import_office_file

        res = import_office_file(
            source,
            slug=str(body.get("slug") or "").strip() or None,
            lang=str(body.get("lang") or "en").strip().lower() or "en",
            write=bool(body.get("write", True)),
            overwrite=bool(body.get("overwrite", False)),
        )
    except OfficeDeckError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, {k: v for k, v in res.items() if k != "deck"})
    return


def _post_media_insert_slide(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/media/insert-slide."""
    try:
        from media_hub_insert import MediaInsertError, insert_media_into_slide
        res = insert_media_into_slide(
            slug=str(body.get("slug") or ""),
            slide_id=str(body.get("slide_id") or "").strip(),
            slide_index=int(body["slide_index"]) if body.get("slide_index") is not None else None,
            asset_url=str(body.get("asset_url") or "").strip(),
            local_path=str(body.get("local_path") or "").strip(),
            kind_hint=str(body.get("kind") or "image").strip().lower(),
            title=str(body.get("title") or "").strip(),
            creator=str(body.get("creator") or "").strip(),
            license_name=str(body.get("license") or "").strip(),
            source=str(body.get("source") or "").strip(),
            page_url=str(body.get("page_url") or "").strip(),
        )
    except (MediaInsertError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:
        h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return
    h._json(200, res)
    return

ROUTES_JSON: dict[str, Callable[[Any, Any, str, dict], None]] = {
    "/api/slides/reorder": _post_slides_reorder,
    "/api/assets/upload": _post_assets_upload,
    "/api/assets/meta": _post_assets_meta,
    "/api/browse-projects": _post_browse_projects,
    "/api/pick-folder": _post_pick_folder,
    "/api/generate": _post_generate,
    "/api/feedback": _post_feedback,
    "/api/import-md": _post_import_md,
    "/api/ideas": _post_ideas,
    "/api/ideas/to-deck": _post_ideas_to_deck,
    "/api/wizard/draft": _post_wizard_draft,
    "/api/wizard/render": _post_wizard_render,
    "/api/scorm/pack": _post_scorm_pack,
    "/api/doctor": _post_doctor,
    "/api/claim-audit": _post_claim_audit,
    "/api/translate-deck": _post_translate_deck,
    "/api/brands/apply": _post_brands_apply,
    "/api/apply-preset": _post_apply_preset,
    "/api/thumbnail": _post_thumbnail,
    "/api/video-pack/plan": _post_video_pack_plan,
    "/api/video-pack/build": _post_video_pack_build,
    "/api/save-deck": _post_save_deck,
    "/api/render": _post_render,
    "/api/storyboard/build": _post_storyboard_build,
    "/api/storyboard/approve": _post_storyboard_decision,
    "/api/storyboard/revoke": _post_storyboard_decision,
    "/api/pronunciation": _post_pronunciation,
    "/api/qa": _post_qa,
    "/api/merge": _post_merge,
    "/api/batch-factory": _post_batch_factory,
    "/api/media/insert-slide": _post_media_insert_slide,
    "/api/export/otio": _post_export_otio,
    "/api/export/pptx": _post_export_pptx,
    "/api/import-office": _post_import_office,
    "/api/qa/contact-sheet/init": _post_qa_contact_sheet_init,
    "/api/qa/contact-sheet/pin": _post_qa_contact_sheet_pin,
}
