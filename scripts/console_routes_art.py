"""Art studio routes for the local DUP Presenter console.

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



from console_context import ConsoleCtx, _paid_required, _sync_internet_logged  # noqa: E402

from secret_guard import SecretLeakError  # noqa: E402

def _post_art_restyle(ctx: ConsoleCtx, h: Any, srv: Any, parsed: Any) -> None:
    """POST /api/art/restyle."""
    try:
        body = h._read_json()
    except json.JSONDecodeError as exc:
        h._json(400, {"ok": False, "error": f"Invalid JSON: {exc}"})
        return
    try:
        from art_restyler import (
            ArtRestylerError,
            UPLOADS,
            clamp_image_dims,
            resolve_path,
            run_image,
            run_video,
            slugify,
            validate_hf_space,
        )
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"art_restyler import failed: {exc}"})
        return
    mode = str(body.get("mode") or "image").strip().lower()
    if mode not in {"image", "video"}:
        h._json(400, {"ok": False, "error": f"mode must be image|video, got {mode!r}"})
        return
    # Default local: comfyui. Cloud providers require offline_only=false explicitly.
    provider = str(body.get("provider") or "comfyui").strip().lower()
    if provider not in {"pollinations", "hf_space", "comfyui"}:
        h._json(400, {"ok": False, "error": f"provider must be pollinations|hf_space|comfyui, got {provider!r}"})
        return
    style = body.get("style") or None
    prompt = body.get("prompt") or None
    # Fail-closed: offline unless client explicitly sets offline_only=false.
    if "offline_only" not in body:
        offline_only = True
    else:
        offline_only = bool(body.get("offline_only"))
    try:
        slug = slugify(str(body.get("slug") or "nexus"))
        space = validate_hf_space(str(body["space"]) if body.get("space") is not None else None)
        width, height = clamp_image_dims(
            int(body.get("width") or 1920),
            int(body.get("height") or 1080),
        )
        inp = resolve_path(str(body.get("input") or "").strip() or None, purpose="read")
        out_raw = str(body.get("out") or "").strip() or None
        if mode == "video":
            if inp is None:
                h._json(400, {"ok": False, "error": "video mode requires input image path"})
                return
            out = resolve_path(out_raw, purpose="write") or (UPLOADS / f"clip_{slug}.mp4")
            path_out = run_video(
                provider=provider,
                input_image=inp,
                out=out,
                space=space,
                prompt=str(prompt) if prompt else None,
                offline_only=offline_only,
            )
        else:
            out = resolve_path(out_raw, purpose="write") or (UPLOADS / f"art_{slug}.png")
            seed_val = None
            if body.get("seed") is not None:
                seed_val = int(body["seed"])
                if seed_val < 0 or seed_val > 2_147_483_647:
                    raise ArtRestylerError(f"seed out of range: {seed_val}")
            path_out = run_image(
                provider=provider,
                style=str(style) if style else None,
                prompt=str(prompt) if prompt else None,
                input_image=inp,
                out=out,
                slug=slug,
                space=space,
                offline_only=offline_only,
                width=width,
                height=height,
                seed=seed_val,
            )
    except ArtRestylerError as exc:
        h._json(400 if "refused" in str(exc).lower() or "invalid" in str(exc).lower() or "out of range" in str(exc).lower() else 503, {"ok": False, "error": str(exc)})
        return
    except (TypeError, ValueError) as exc:
        h._json(400, {"ok": False, "error": f"invalid field: {exc}"})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"art restyle failed: {exc}"})
        return
    rel = path_out.relative_to(ctx.root).as_posix() if path_out.is_relative_to(ctx.root) else str(path_out)
    h._json(200, {"ok": True, "file": rel, "mode": mode, "provider": provider, "slug": slug, "offline_only": offline_only})
    return


def _post_art_stock_search(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/stock-search."""
    try:
        from stock_media import StockMediaError, load_media_keys, search_stock_items

        query = str(body.get("query") or "").strip()
        if len(query) < 2:
            h._json(400, {"ok": False, "error": "query too short"})
            return
        if "offline_only" not in body:
            offline_only = True
        else:
            offline_only = bool(body.get("offline_only"))
        if offline_only:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "offline_only refuses stock search — turn Internet ON in sidebar",
                },
            )
            return
        keys = load_media_keys()
        provider = str(body.get("provider") or "").strip().lower()
        if not provider:
            # Prefer whichever key is actually present on this PC.
            if keys.get("PEXELS_API_KEY"):
                provider = "pexels"
            elif keys.get("PIXABAY_API_KEY"):
                provider = "pixabay"
            else:
                provider = "pexels"
        elif provider == "pexels" and not keys.get("PEXELS_API_KEY") and keys.get("PIXABAY_API_KEY"):
            provider = "pixabay"
        limit = int(body.get("limit") or 8)
        search_q = query
        translated_q = None
        # Cyrillic → short English keywords (Pixabay/Pexels expect latin).
        if re.search(r"[а-яА-ЯёЁ]", query):
            ctx.load_user_env_into_os()
            from cloud_llm import cloud_llm_config

            cloud = cloud_llm_config()
            if cloud:
                api_key, base_url, cloud_model = cloud
                try:
                    import urllib.request as _ur

                    req_body = json.dumps(
                        {
                            "model": cloud_model,
                            "temperature": 0.0,
                            "max_tokens": 40,
                            "messages": [
                                {
                                    "role": "system",
                                    "content": (
                                        "Translate the user's Russian stock-photo request into "
                                        "2-5 concise English keywords for Pexels/Pixabay. "
                                        "Output ONLY the English keywords, no quotes."
                                    ),
                                },
                                {"role": "user", "content": query},
                            ],
                        }
                    ).encode("utf-8")
                    req = _ur.Request(
                        f"{base_url.rstrip('/')}/chat/completions",
                        data=req_body,
                        headers={
                            "Authorization": f"Bearer {api_key}",
                            "Content-Type": "application/json",
                        },
                        method="POST",
                    )
                    with _ur.urlopen(req, timeout=15.0) as resp:
                        raw = json.loads(resp.read().decode("utf-8", errors="replace"))
                    cand = str(
                        (((raw.get("choices") or [{}])[0].get("message") or {}).get("content")) or ""
                    ).strip().strip("\"'.,")
                    # Keep only latin words for validate_query.
                    cand_clean = re.sub(r"[^A-Za-z \-]+", " ", cand).strip()
                    cand_clean = re.sub(r"\s+", " ", cand_clean)
                    if len(cand_clean) >= 2:
                        search_q = cand_clean[:60]
                        translated_q = search_q
                except Exception:  # noqa: BLE001
                    # Fail-closed fallback for common RU intents (no silent wrong cloud).
                    low = query.lower()
                    if "четч" in low or "резк" in low or "ясн" in low:
                        search_q = "sharp clear detailed"
                        translated_q = search_q
                    elif "сервер" in low:
                        search_q = "server room"
                        translated_q = search_q
                    elif "дашборд" in low or "интерфейс" in low:
                        search_q = "dashboard ui neon"
                        translated_q = search_q
                    else:
                        search_q = "cinematic abstract neon"
                        translated_q = search_q
            else:
                low = query.lower()
                if "четч" in low or "резк" in low:
                    search_q = "sharp clear detailed"
                else:
                    search_q = "cinematic neon abstract"
                translated_q = search_q
        items = search_stock_items(provider, search_q, kind="image", limit=limit)
    except (StockMediaError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    payload = {
        "ok": True,
        "provider": provider,
        "query": query,
        "items": items,
        "ready": False,
        "honesty": "Stock search is not PASS / soak.",
        "keys": {
            "PEXELS_API_KEY": bool(keys.get("PEXELS_API_KEY")),
            "PIXABAY_API_KEY": bool(keys.get("PIXABAY_API_KEY")),
        },
    }
    if translated_q:
        payload["translated_query"] = translated_q
    h._json(200, payload)
    return


def _post_art_import_url(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/import-url."""
    try:
        from art_studio import ArtStudioError, import_image_url

        url = str(body.get("url") or "").strip()
        slug = str(body.get("slug") or "web").strip() or "web"
        if "offline_only" not in body:
            offline_only = True
        else:
            offline_only = bool(body.get("offline_only"))
        res = import_image_url(url, slug=slug, offline_only=offline_only)
    except (ArtStudioError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_art_smart(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/smart."""
    paid = None
    try:
        from art_restyler import resolve_path, slugify
        from task_router import TaskRouterError, run_smart

        ctx.load_user_env_into_os()
        instruction = str(body.get("instruction") or body.get("prompt") or "").strip()
        input_raw = str(body.get("input") or "").strip()
        plan_only = bool(body.get("plan_only"))
        paid = None if plan_only else srv.power_mode.consume(str(body.get("paid_token") or ""), "fal_image_edit")
        allow_paid = paid is not None or (plan_only and srv.power_mode.get_mode() == "paid_confirm")
        if "offline_only" not in body:
            offline_only = False
        else:
            offline_only = bool(body.get("offline_only"))
        if srv.power_mode.get_mode() == "local":
            offline_only = True
            if not body.get("preferred_provider") and not body.get("provider"):
                body["preferred_provider"] = "comfyui"
        if "use_llm" in body:
            use_llm = bool(body.get("use_llm"))
        else:
            use_llm = True
        if len(instruction) < 3:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "напиши задачу: например «сделай более насыщенную fantasy-модель»",
                },
            )
            return
        src = None
        if input_raw:
            src = resolve_path(input_raw, purpose="read")
            if src is None or not src.is_file():
                h._json(400, {"ok": False, "error": f"input not found: {input_raw}"})
                return
        if not plan_only and not offline_only:
            _sync_internet_logged(srv)
        slug = slugify(str(body.get("slug") or "smart"))
        ui_preset = str(body.get("ui_preset") or body.get("preset") or "").strip() or None
        ui_intensity = (
            str(body.get("ui_intensity") or body.get("intensity") or "").strip() or None
        )
        studio_job = str(body.get("studio_job") or body.get("job") or "").strip().lower() or None
        preferred_provider = (
            str(body.get("preferred_provider") or body.get("provider") or "").strip().lower()
            or None
        )
        if preferred_provider in {"auto", "smart"}:
            preferred_provider = None
        style_ref = None
        style_raw = str(body.get("style_ref") or body.get("moodboard") or "").strip()
        if style_raw:
            style_ref = resolve_path(style_raw, purpose="read")
            if style_ref is None or not style_ref.is_file():
                h._json(400, {"ok": False, "error": f"style_ref not found: {style_raw}"})
                return
        res = run_smart(
            instruction,
            source=src,
            slug=slug,
            allow_paid=allow_paid,
            offline_only=offline_only,
            plan_only=plan_only,
            use_llm=use_llm,
            ui_preset=ui_preset,
            ui_intensity=ui_intensity,
            style_ref=style_ref,
            studio_job=studio_job,
            preferred_provider=preferred_provider,
        )
    except (TaskRouterError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"smart failed: {type(exc).__name__}: {exc}"})
        return
    finally:
        srv.close_paid_window(paid)
    h._json(200, res)
    return


def _post_art_edit(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/edit."""
    paid = None
    try:
        from art_restyler import resolve_path, slugify
        from art_studio import ArtStudioError, edit_image_auto

        ctx.load_user_env_into_os()
        input_raw = str(body.get("input") or "").strip()
        instruction = str(body.get("instruction") or body.get("prompt") or "").strip()
        provider = str(body.get("provider") or "auto").strip().lower() or "auto"
        paid = srv.power_mode.consume(str(body.get("paid_token") or ""), "fal_image_edit")
        allow_paid = paid is not None
        if provider in {"fal", "openai"} and not allow_paid:
            _paid_required(h, srv, "openai_image_edit" if provider == "openai" else "fal_image_edit")
            return
        if srv.power_mode.get_mode() == "local" and provider not in {"comfyui", "comfy"}:
            provider = "comfyui"
        if "refine" in body:
            refine = bool(body.get("refine"))
        else:
            refine = True
        if not input_raw:
            h._json(400, {"ok": False, "error": "нужен исходник (input) — та картинка, которую правим"})
            return
        if len(instruction) < 3:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "напиши что хочешь: например «сделай современный тёмный дашборд SaaS»",
                },
            )
            return
        if "offline_only" not in body:
            offline_only = True
        else:
            offline_only = bool(body.get("offline_only"))
        local_comfy = provider in {"comfyui", "comfy", "free"}
        if offline_only and not local_comfy:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "offline_only refuses cloud edit — включи Интернет ON или выбери ComfyUI",
                },
            )
            return
        if not local_comfy:
            _sync_internet_logged(srv)
        src = resolve_path(input_raw, purpose="read")
        if src is None or not src.is_file():
            h._json(400, {"ok": False, "error": f"input not found: {input_raw}"})
            return
        slug = slugify(str(body.get("slug") or "edit"))
        # Default auto provider → smart router (best path + paid_better).
        if provider in {"auto", "smart", "free", "comfyui", "comfy"}:
            from task_router import TaskRouterError, run_smart

            try:
                res = run_smart(
                    instruction,
                    source=src,
                    slug=slug,
                    allow_paid=False if local_comfy else allow_paid,
                    offline_only=False,
                    plan_only=False,
                    use_llm=refine,
                    preferred_provider=(
                        "comfyui"
                        if provider in {"comfyui", "comfy"}
                        else ("free" if provider == "free" else None)
                    ),
                )
            except TaskRouterError as exc:
                h._json(400, {"ok": False, "error": str(exc)})
                return
        else:
            res = edit_image_auto(
                src,
                instruction,
                slug=slug,
                provider=provider,
                offline_only=False,
                allow_paid=allow_paid,
                refine=refine,
            )
    except (ArtStudioError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"edit failed: {type(exc).__name__}: {exc}"})
        return
    finally:
        srv.close_paid_window(paid)
    h._json(200, res)
    return


def _post_art_save(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/save."""
    try:
        from art_studio import ArtStudioError, save_art_named

        rel = str(body.get("file") or body.get("input") or "").strip()
        name = str(body.get("name") or "").strip()
        res = save_art_named(rel, name=name)
    except (ArtStudioError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_art_delete(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/delete."""
    try:
        from art_studio import ArtStudioError, delete_art_file

        rel = str(body.get("file") or "").strip()
        res = delete_art_file(rel)
    except (ArtStudioError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    h._json(200, res)
    return


def _post_art_compose(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/compose."""
    paid = None
    try:
        from art_restyler import resolve_path, slugify
        from art_studio import ArtStudioError, compose_images_fal

        ctx.load_user_env_into_os()
        raw_files = body.get("files") or body.get("images") or []
        if isinstance(raw_files, str):
            raw_files = [x.strip() for x in raw_files.split(",") if x.strip()]
        if not isinstance(raw_files, list):
            h._json(400, {"ok": False, "error": "files: нужен список путей (персонаж + референсы)"})
            return
        instruction = str(body.get("instruction") or body.get("prompt") or "").strip()
        labels_raw = body.get("labels") or []
        if isinstance(labels_raw, str):
            labels = [x.strip() for x in labels_raw.split(",") if x.strip()]
        elif isinstance(labels_raw, list):
            labels = [str(x).strip() for x in labels_raw if str(x).strip()]
        else:
            labels = []
        if "offline_only" not in body:
            offline_only = True
        else:
            offline_only = bool(body.get("offline_only"))
        if offline_only:
            h._json(
                400,
                {
                    "ok": False,
                    "error": "offline_only refuses compose — включи Интернет ON (нужен FAL_KEY)",
                },
            )
            return
        paid = srv.power_mode.consume(str(body.get("paid_token") or ""), "fal_compose")
        if paid is None:
            _paid_required(h, srv, "fal_compose")
            return
        _sync_internet_logged(srv)
        paths = []
        for item in raw_files:
            rel = str(item or "").strip()
            if not rel:
                continue
            src = resolve_path(rel, purpose="read")
            if src is None or not src.is_file():
                h._json(400, {"ok": False, "error": f"file not found: {rel}"})
                return
            paths.append(src)
        slug = slugify(str(body.get("slug") or "compose"))
        res = compose_images_fal(
            paths,
            instruction,
            labels=labels,
            slug=slug,
            offline_only=False,
        )
    except (ArtStudioError, ValueError, TypeError, SecretLeakError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"compose failed: {type(exc).__name__}: {exc}"})
        return
    finally:
        srv.close_paid_window(paid)
    h._json(200, res)
    return


def _post_art_upscale(ctx: ConsoleCtx, h: Any, srv: Any, path: str, body: dict) -> None:
    """POST /api/art/upscale."""
    try:
        from art_restyler import ArtRestylerError, resolve_path, slugify
        from upscale_images import ImageUpscaleError, upscale_image
        import shutil

        input_raw = str(body.get("input") or "").strip()
        if not input_raw:
            h._json(400, {"ok": False, "error": "upscale requires input path (public/uploads/...)"})
            return
        src = resolve_path(input_raw, purpose="read")
        if src is None or not src.is_file():
            h._json(400, {"ok": False, "error": f"input not found: {input_raw}"})
            return
        slug = slugify(str(body.get("slug") or "upscale"))
        width = int(body.get("width") or 1920)
        height = int(body.get("height") or 1080)
        width = max(640, min(width, 3840))
        height = max(360, min(height, 2160))
        result = upscale_image(src, target_w=width, target_h=height)
        uploads = ctx.root / "public" / "uploads"
        uploads.mkdir(parents=True, exist_ok=True)
        out = uploads / f"art_up_{slug}_{width}x{height}.png"
        shutil.copy2(result.path, out)
        rel = out.relative_to(ctx.root).as_posix()
    except (ArtRestylerError, ImageUpscaleError, ValueError, TypeError) as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001
        h._json(500, {"ok": False, "error": f"upscale failed: {type(exc).__name__}: {exc}"})
        return
    h._json(
        200,
        {
            "ok": True,
            "file": rel,
            "url": "/" + rel,
            "method": result.method,
            "cached": result.cached,
            "fallback_reason": result.fallback_reason,
            "ready": False,
            "honesty": "Upscale is not PASS / soak.",
        },
    )
    return

ROUTES_RAW: dict[str, Callable[[Any, Any, Any], None]] = {
    "/api/art/restyle": _post_art_restyle,
}

ROUTES_JSON: dict[str, Callable[[Any, Any, str, dict], None]] = {
    "/api/art/stock-search": _post_art_stock_search,
    "/api/art/import-url": _post_art_import_url,
    "/api/art/smart": _post_art_smart,
    "/api/art/edit": _post_art_edit,
    "/api/art/save": _post_art_save,
    "/api/art/delete": _post_art_delete,
    "/api/art/compose": _post_art_compose,
    "/api/art/upscale": _post_art_upscale,
}
