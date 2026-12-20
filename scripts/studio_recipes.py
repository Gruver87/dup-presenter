"""One-click recipes for the montage studio: chains of existing steps (GPU worker, Blender, Silero, OpenCV).

A recipe never fakes a step: if a step cannot run (no GPU worker for photo -> 3D), the recipe refuses
before doing any work. The result is a placement plan the UI applies at the playhead (or a storyboard).
"""

from __future__ import annotations

from typing import Any, Callable

import timeline_studio as tl

Progress = Callable[[float, str], None]

RECIPES: dict[str, dict[str, Any]] = {
    "photo_3d_orbit": {
        "title": "Фото → 3D-облёт с озвучкой",
        "desc": "Картинка → 3D-модель на GPU-воркере (TRELLIS или TripoSR) → облёт камерой в Blender → голос Silero и субтитр.",
        "images": (1, 1), "text": "optional", "needs_worker": True,
    },
    "cutout_over_bg": {
        "title": "Объект без фона поверх фона",
        "desc": "Первая выделенная картинка — объект (фон вырежется), вторая — новый фон. Объект ложится сверху с лёгким наездом.",
        "images": (1, 2), "text": "optional", "needs_worker": False,
    },
    "vertical_short": {
        "title": "Вертикальный ролик 9:16 с субтитрами",
        "desc": "Картинки дорисовываются до 9:16, каждая строка текста — субтитр и реплика своей сцены. Откроется раскадровка: проверь и нажми «→ На таймлайн».",
        "images": (1, 20), "text": "lines", "needs_worker": False,
    },
}


def list_recipes() -> list[dict[str, Any]]:
    return [{"id": k, **{kk: (list(vv) if isinstance(vv, tuple) else vv) for kk, vv in v.items()}} for k, v in RECIPES.items()]


def apply_plan(slug: str, res: dict[str, Any], at: float | None = None) -> dict[str, Any]:
    """Write a recipe result into the project without a UI: new tracks at `at` (default: end of the edit)."""
    import secrets

    proj = tl.load_project(slug)
    if res.get("storyboard"):
        for card in res["storyboard"]:
            proj["storyboard"].append({"id": "rc" + secrets.token_hex(5), "trans": "none", **card})
        if res.get("aspect"):
            proj["aspect"] = res["aspect"]
        saved = tl.save_project(slug, proj)
        return {"storyboard_cards": len(res["storyboard"]), "aspect": saved["aspect"]}

    place = res.get("place") or []
    if at is None:
        at = max((float(c["start"]) + float(c["dur"]) for c in proj["clips"]), default=0.0)
    at = round(max(0.0, float(at)), 4)
    tracks = proj["tracks"]
    kinds_needed = [p["kind"] for p in place]
    if len(tracks) + len(kinds_needed) > tl.MAX_TRACKS:
        raise tl.TimelineError(f"В проекте слишком много дорожек (максимум {tl.MAX_TRACKS})")

    def _new_track(kind: str) -> str:
        prefix = {"video": "V", "audio": "A", "text": "T"}[kind]
        n = 1
        while any(t["id"] == f"{prefix}{n}" for t in tracks):
            n += 1
        names = {"video": "Видео", "audio": "Звук", "text": "Текст"}
        t = {"id": f"{prefix}{n}", "kind": kind, "name": f"{names[kind]} {n}", "muted": False, "hidden": False,
             "locked": False, "voice": kind == "audio"}
        if kind == "video":
            first = next((i for i, x in enumerate(tracks) if x["kind"] == "video"), 0)
            tracks.insert(first, t)
        elif kind == "text":
            last = max((i for i, x in enumerate(tracks) if x["kind"] == "text"), default=-1)
            first_audio = next((i for i, x in enumerate(tracks) if x["kind"] == "audio"), len(tracks))
            tracks.insert(last + 1 if last >= 0 else first_audio, t)
        else:
            tracks.append(t)
        return t["id"]

    added: list[str] = []
    for p in sorted(place, key=lambda x: (x["kind"] != "video", x.get("layer", 0))):
        clip: dict[str, Any] = {"id": "rc" + secrets.token_hex(5), "track": _new_track(p["kind"]),
                                "start": round(at + float(p["at"]), 4), "dur": round(float(p["dur"]), 4)}
        if p["kind"] == "text":
            clip.update(text=p["text"], font_size=42, box=True, text_y=0.88, fade_in=0.2, fade_out=0.2)
        else:
            clip["media"] = p["media"]
            for k in ("fit", "kb_from", "kb_to"):
                if k in p:
                    clip[k] = p[k]
        proj["clips"].append(clip)
        added.append(clip["id"])
    saved = tl.save_project(slug, proj)
    kept = {c["id"] for c in saved["clips"]}
    return {"clips": [c for c in added if c in kept], "at": at}


def _sub(progress: Progress | None, lo: float, hi: float) -> Progress:
    def _p(p: float, msg: str) -> None:
        if progress:
            progress(lo + (hi - lo) * max(0.0, min(1.0, p)), msg)
    return _p


def run_recipe(slug: str, recipe: str, media_ids: list[str], *, text: str = "", voice: str = "xenia",
               route: str = "auto", progress: Progress | None = None) -> dict[str, Any]:
    import worker_mesh

    spec = RECIPES.get(recipe)
    if spec is None:
        raise tl.TimelineError("Неизвестный рецепт")
    proj = tl.load_project(slug)
    by_id = {m["id"]: m for m in proj["media"]}
    images = [by_id[i] for i in media_ids if i in by_id and by_id[i]["kind"] == "image"]
    lo, hi = spec["images"]
    if not lo <= len(images) <= hi:
        raise tl.TimelineError(f"Для рецепта «{spec['title']}» выдели в медиатеке картинок: {lo}" + (f"–{hi}" if hi != lo else ""))
    text = " ".join(str(text or "").split()) if spec["text"] != "lines" else str(text or "")
    p = progress or (lambda _p, _m: None)

    if recipe == "photo_3d_orbit":
        try:
            worker_mesh.choose("image-to-3d", "worker")
        except worker_mesh.SoftRefuse as exc:
            raise tl.TimelineError(f"Рецепту нужен GPU-воркер для шага «Фото → 3D»: {exc}") from exc
        glb = tl.fx_gpu(slug, images[0]["id"], "image-to-3d", route="worker", progress=_sub(p, 0.0, 0.45))
        with tl.heavy_section(p):
            clip = tl.model_to_clip(slug, glb["file"], seconds=5.0, mode="spin", progress=_sub(p, 0.45, 0.9))
        place: list[dict[str, Any]] = [{"kind": "video", "media": clip["id"], "at": 0.0, "dur": clip["duration"]}]
        made = [glb, clip]
        if len(text) >= 2:
            p(0.92, "Озвучиваю текст (Silero)…")
            vo = tl.tts_to_media(slug, text, voice)
            made.append(vo)
            dur = max(clip["duration"], vo["duration"] + 0.3)
            place[0]["dur"] = dur
            place += [{"kind": "audio", "media": vo["id"], "at": 0.0, "dur": vo["duration"]},
                      {"kind": "text", "text": text, "at": 0.0, "dur": dur}]
        return {"recipe": recipe, "media": made, "place": place}

    if recipe == "cutout_over_bg":
        cut = tl.fx_gpu(slug, images[0]["id"], "remove-bg", route=route, progress=_sub(p, 0.0, 0.9))
        dur = 4.0
        place = []
        if len(images) > 1:
            place.append({"kind": "video", "media": images[1]["id"], "at": 0.0, "dur": dur, "layer": 0, "fit": "cover"})
        place.append({"kind": "video", "media": cut["id"], "at": 0.0, "dur": dur, "layer": 1, "kb_from": 1.0, "kb_to": 1.08})
        if len(text) >= 2:
            place.append({"kind": "text", "text": text, "at": 0.0, "dur": dur})
        return {"recipe": recipe, "media": [cut], "place": place}

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    cards: list[dict[str, Any]] = []
    made = []
    for i, m in enumerate(images):
        p(i / max(1, len(images)) * 0.95, f"Готовлю кадр {i + 1} из {len(images)} под 9:16…")
        w, h = int(m.get("width") or 0), int(m.get("height") or 0)
        src = m
        if w and h and abs(w / h - 9 / 16) > 0.01:
            with tl.heavy_section(p):
                src = tl.fx_outpaint(slug, m["id"], "9:16")
            made.append(src)
        line = lines[i] if i < len(lines) else ""
        cards.append({"media": src["id"], "title": m["name"][:60], "text": line[:600], "voice": line[:1200], "dur": 3.0})
    return {"recipe": recipe, "media": made, "storyboard": cards, "aspect": "9:16"}
