"""JSON POST routes of tab 07 (montage studio): /api/tl/*.

The binary upload (/api/tl/upload) lives in console_post_routes because it must run before the
JSON body is parsed. Long operations return a job id; the UI polls GET /api/tl/job?id=...
"""

from __future__ import annotations

from typing import Any

import timeline_studio as tl


def _str(body: dict[str, Any], key: str, default: str = "") -> str:
    return str(body.get(key) or default).strip()


def handle_timeline_post(h: Any, path: str, body: dict[str, Any]) -> None:
    slug = _str(body, "slug")
    fresh = bool(body.get("fresh"))
    try:
        if path == "/api/tl/cache-clear":
            h._json(200, {"ok": True, **tl.result_cache.clear(), "cache": tl.result_cache.stats()})
            return

        if path == "/api/tl/job-cancel":
            h._json(200, {"ok": True, "job": tl.cancel_job(_str(body, "id"))})
            return

        if path in ("/api/tl/job-pause", "/api/tl/job-resume"):
            job = tl.pause_job(_str(body, "id"), path.endswith("pause"))
            h._json(200, {"ok": True, "job": job})
            return

        if path == "/api/tl/fx":
            op = _str(body, "op")
            mid = _str(body, "media")
            tl.valid_slug(slug)
            if op == "remove":
                import base64

                raw = _str(body, "mask")
                if not raw.startswith("data:image/png;base64,"):
                    raise tl.TimelineError("Маска должна быть PNG")
                mask = base64.b64decode(raw.split(",", 1)[1], validate=True)
                if len(mask) > 30_000_000:
                    raise tl.TimelineError("Маска слишком большая")

                def _fx(progress):
                    progress(0.2, "Убираю объект (OpenCV, локально)…")
                    return {"media": tl.fx_remove_object(slug, mid, mask, fresh=fresh)}
            elif op == "outpaint":
                aspect = _str(body, "aspect", "16:9")

                def _fx(progress):
                    progress(0.2, f"Дорисовываю края до {aspect}…")
                    return {"media": tl.fx_outpaint(slug, mid, aspect, fresh=fresh)}
            elif op == "upscale":
                def _fx(progress):
                    progress(0.1, "Увеличиваю (Real-ESRGAN, если есть)…")
                    return {"media": tl.fx_upscale(slug, mid, fresh=fresh)}
            elif op == "smooth":
                mode = _str(body, "mode", "fps60")

                def _fx(progress):
                    progress(0.01, "Считаю промежуточные кадры…")
                    return {"media": tl.fx_smooth(slug, mid, mode, progress, fresh=fresh)}
            elif op == "parallax":
                seconds = body.get("seconds", 5)

                def _fx(progress):
                    progress(0.02, "Параллакс по глубине…")
                    return {"media": tl.fx_depth_parallax(slug, mid, progress, seconds=seconds, fresh=fresh)}
            else:
                raise tl.TimelineError("Неизвестная операция")
            h._json(200, {"ok": True, "job": tl.start_job("fx", _fx)})
            return

        if path == "/api/tl/gpu":
            task = _str(body, "task")
            mid = _str(body, "media")
            route = _str(body, "route", "auto")
            params = body.get("params") if isinstance(body.get("params"), dict) else {}
            tl.valid_slug(slug)
            if task not in tl.GPU_TASK_RU:
                raise tl.TimelineError("Неизвестная задача")

            def _gpu(progress):
                progress(0.03, "Проверяю GPU-воркер (до 3 с)…")
                return {"media": tl.fx_gpu(slug, mid, task, route=route, params=params, progress=progress, fresh=fresh)}

            h._json(200, {"ok": True, "job": tl.start_job("gpu", _gpu)})
            return

        if path == "/api/tl/gen2d":
            prompt = str(body.get("prompt") or "")[:2000]
            aspect = _str(body, "aspect", "16:9")
            route = _str(body, "route", "auto")
            seed = body.get("seed") or 0
            tl.valid_slug(slug)

            def _gen(progress):
                progress(0.03, "Проверяю GPU-воркер (до 3 с)…")
                return {"media": tl.gen_image(slug, prompt, aspect=aspect, seed=seed, route=route, progress=progress, fresh=fresh)}

            h._json(200, {"ok": True, "job": tl.start_job("gpu", _gen)})
            return

        if path == "/api/tl/recipe":
            import studio_recipes

            recipe = _str(body, "recipe")
            ids = [str(x) for x in (body.get("media") or []) if isinstance(x, str)][:20]
            text = str(body.get("text") or "")[:4000]
            voice = _str(body, "voice", "xenia")
            route = _str(body, "route", "auto")
            tl.valid_slug(slug)
            if recipe.startswith("wf:"):
                import studio_graph

                graph = studio_graph.load_workflow(recipe[3:])
                studio_graph.plan(slug, graph, ids, text=text, voice=voice)

                def _recipe(progress):
                    return studio_graph.run_graph(slug, graph, ids, text=text, voice=voice, route=route, progress=progress)
            elif recipe not in studio_recipes.RECIPES:
                raise tl.TimelineError("Неизвестный рецепт")
            else:
                def _recipe(progress):
                    return studio_recipes.run_recipe(slug, recipe, ids, text=text, voice=voice, route=route, progress=progress)

            h._json(200, {"ok": True, "job": tl.start_job("recipe", _recipe)})
            return

        if path == "/api/tl/worker-config":
            import worker_mesh

            if body.get("disconnect"):
                h._json(200, {"ok": True, **worker_mesh.disconnect(), "workers": tl.workers_status()})
                return
            try:
                res = worker_mesh.configure(_str(body, "url"), _str(body, "token"))
            except ValueError as exc:
                raise tl.TimelineError(str(exc)) from exc
            h._json(200, {"ok": True, "url": res["url"], "token_saved": res["token_saved"], "workers": tl.workers_status()})
            return

        if path == "/api/tl/lut-preview":
            h._json(200, tl.lut_preview(slug, _str(body, "media"), float(body.get("at") or 0),
                                        _str(body, "lut"), float(body.get("mix", 1.0))))
            return

        if path == "/api/tl/save":
            proj = tl.save_project(slug, body.get("project") or {})
            h._json(200, {"ok": True, "project": proj})
            return

        if path == "/api/tl/new":
            if tl._project_path(slug).is_file():
                raise tl.TimelineError(f"Проект «{slug}» уже есть — открой его из списка")
            proj = tl.save_project(slug, tl.new_project(slug, _str(body, "title", slug)))
            h._json(200, {"ok": True, "project": proj, "projects": tl.list_projects()})
            return

        if path == "/api/tl/import-path":
            entry = tl.import_media_path(slug, _str(body, "path"))
            h._json(200, {"ok": True, "media": entry, "project": tl.load_project(slug)})
            return

        if path == "/api/tl/remove-media":
            proj = tl.remove_media(slug, _str(body, "id"))
            h._json(200, {"ok": True, "project": proj})
            return

        if path == "/api/tl/tts":
            text = _str(body, "text")
            voice = _str(body, "voice", "xenia")
            tl.valid_slug(slug)

            def _tts(progress):
                progress(0.1, "Синтез голоса (Silero, локально)…")
                return {"media": tl.tts_to_media(slug, text, voice, fresh=fresh)}

            h._json(200, {"ok": True, "job": tl.start_job("tts", _tts)})
            return

        if path == "/api/tl/model-clip":
            model = _str(body, "model")
            seconds = body.get("seconds") or 4
            mode = _str(body, "mode", "spin")
            yaw = body.get("yaw_deg") or 0
            transparent = bool(body.get("transparent"))
            tl.valid_slug(slug)

            def _model(progress):
                progress(0.02, "Запускаю Blender…")
                return {"media": tl.model_to_clip(
                    slug, model, seconds=float(seconds), mode=mode, yaw_deg=float(yaw),
                    transparent=transparent, scene=body.get("scene"), progress=progress, fresh=fresh,
                )}

            h._json(200, {"ok": True, "job": tl.start_job("model", _model)})
            return

        if path == "/api/tl/render":
            if body.get("project"):
                tl.save_project(slug, body["project"])
            quality = _str(body, "quality") if _str(body, "quality") in {"draft", "master"} else "high"
            rin = body.get("range_in")
            rout = body.get("range_out")

            seal = bool(body.get("seal"))

            def _render(progress):
                progress(0.01, "Готовлю граф ffmpeg…")
                res = tl.render_project(
                    slug, quality=quality,
                    range_in=float(rin) if rin is not None else None,
                    range_out=float(rout) if rout is not None else None,
                    progress=progress,
                    encoder="qsv" if _str(body, "encoder") == "qsv" else "x264",
                )
                if seal:
                    import seal_render_with_proofpack as spp

                    progress(0.99, "Ставлю печать ProofPack…")
                    try:
                        res["seal"] = spp.seal_montage(tl.ROOT / res["file"])
                    except spp.SealRenderError as exc:
                        res["seal"] = {"ok": False, "error": str(exc)}
                return res

            h._json(200, {"ok": True, "job": tl.start_job("render", _render)})
            return

        if path == "/api/tl/seal-verify":
            import seal_render_with_proofpack as spp

            tl.valid_slug(slug)
            try:
                h._json(200, {"ok": True, **{"result": spp.verify_montage(tl.OUT_DIR / f"{slug}-montage.mp4")}})
            except spp.SealRenderError as exc:
                h._json(400, {"ok": False, "error": str(exc)})
            return
    except tl.TimelineError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    except (TypeError, ValueError) as exc:
        h._json(400, {"ok": False, "error": f"Неверные параметры: {exc}"})
        return
    h._json(404, {"ok": False, "error": f"Нет такого действия: {path}"})
