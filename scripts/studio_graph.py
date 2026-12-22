"""Node graphs for the montage studio: a JSON chain of existing 07 steps, run in topological order.

A graph file lives in workflows/<name>.studio.json (schema dup-presenter.studio-graph.v1). Every node maps to a
real 07 function (GPU worker, rembg, OpenCV, Blender, Silero, ffmpeg); each of those already caches its result
by SHA-256 of inputs + settings (result_cache). The whole graph is validated before any work starts: unknown
node types, dangling links, cycles, wrong input kinds and a missing GPU worker are refused up front.

The result has the same shape as a recipe (`media` + `place`), so the UI places it at the playhead and MCP
writes it with studio_recipes.apply_plan.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable

import timeline_studio as tl

Progress = Callable[[float, str], None]
SCHEMA = "dup-presenter.studio-graph.v1"
WORKFLOWS_DIR = tl.ROOT / "workflows"
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
MAX_NODES = 40

# type: (input kinds accepted per input, number of inputs (lo, hi), output kind, needs GPU worker, title)
NODE_TYPES: dict[str, dict[str, Any]] = {
    "input": {"in": (), "n": (0, 0), "out": "any", "worker": False, "title": "Файл из медиатеки или public/"},
    "remove-bg": {"in": ("image",), "n": (1, 1), "out": "image", "worker": False, "title": "Убрать фон"},
    "upscale": {"in": ("image",), "n": (1, 1), "out": "image", "worker": False, "title": "Увеличить ×2"},
    "outpaint": {"in": ("image",), "n": (1, 1), "out": "image", "worker": False, "title": "Дорисовать края до формата"},
    "image-to-3d": {"in": ("image",), "n": (1, 1), "out": "model", "worker": True, "title": "Фото → 3D-модель"},
    "gen-video": {"in": ("image",), "n": (1, 1), "out": "video", "worker": True, "title": "Оживить фото (ИИ-видео)"},
    "gen-2d": {"in": (), "n": (0, 0), "out": "image", "worker": False, "title": "Картинка по тексту (воркер или HF Space)"},
    "model-to-clip": {"in": ("model",), "n": (1, 1), "out": "video", "worker": False, "title": "3D-модель → клип (Blender)"},
    "smooth": {"in": ("video",), "n": (1, 1), "out": "video", "worker": False, "title": "Плавность кадров"},
    "tts": {"in": (), "n": (0, 0), "out": "audio", "worker": False, "title": "Озвучка (Silero)"},
    "timeline": {"in": ("image", "video", "audio"), "n": (1, 12), "out": "place", "worker": False,
                 "title": "Положить на таймлайн"},
}


class GraphError(tl.TimelineError):
    """The graph is malformed or cannot run; raised before any step does work."""


def node_schema() -> list[dict[str, Any]]:
    return [{"type": k, "title": v["title"], "inputs": list(v["in"]), "n_inputs": list(v["n"]), "output": v["out"],
             "needs_worker": v["worker"]} for k, v in NODE_TYPES.items()]


def list_workflows() -> list[dict[str, Any]]:
    out = []
    for p in sorted(WORKFLOWS_DIR.glob("*.studio.json")):
        name = p.name[: -len(".studio.json")]
        if not NAME_RE.match(name):
            continue
        try:
            g = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        nodes = g.get("nodes") if isinstance(g.get("nodes"), list) else []
        worker = any(NODE_TYPES.get((n or {}).get("type"), {}).get("worker") for n in nodes)
        out.append({"id": name, "title": str(g.get("title") or name), "desc": str(g.get("desc") or ""),
                    "images": int(g.get("images") or 0), "text": bool(g.get("text")), "needs_worker": worker,
                    "nodes": len(nodes)})
    return out


def as_recipes() -> list[dict[str, Any]]:
    """Workflows shaped like studio_recipes.list_recipes() entries so tab 07 lists them next to recipes."""
    return [{"id": f"wf:{w['id']}", "title": w["title"], "desc": w["desc"], "images": [w["images"], w["images"] or 20],
             "text": "optional" if w["text"] else "none", "needs_worker": w["needs_worker"], "graph": True,
             "nodes": w["nodes"]} for w in list_workflows()]


def load_workflow(name: str) -> dict[str, Any]:
    if not NAME_RE.match(str(name or "")):
        raise GraphError("Имя графа: латиница, цифры, - и _")
    p = WORKFLOWS_DIR / f"{name}.studio.json"
    if not p.is_file():
        raise GraphError(f"Граф не найден: workflows/{name}.studio.json")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise GraphError(f"workflows/{name}.studio.json — битый JSON: {exc}") from exc


def save_workflow(name: str, graph: dict[str, Any]) -> str:
    if not NAME_RE.match(str(name or "")):
        raise GraphError("Имя графа: латиница, цифры, - и _")
    topo_order(graph)
    WORKFLOWS_DIR.mkdir(parents=True, exist_ok=True)
    p = WORKFLOWS_DIR / f"{name}.studio.json"
    p.write_text(json.dumps({**graph, "schema": SCHEMA}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return f"workflows/{p.name}"


def _nodes(graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(graph, dict) or graph.get("schema", SCHEMA) != SCHEMA:
        raise GraphError(f"Нужен граф со schema={SCHEMA}")
    raw = graph.get("nodes")
    if not isinstance(raw, list) or not raw:
        raise GraphError("В графе нет нод")
    if len(raw) > MAX_NODES:
        raise GraphError(f"Слишком много нод (максимум {MAX_NODES})")
    nodes: dict[str, dict[str, Any]] = {}
    for n in raw:
        nid = str((n or {}).get("id") or "")
        if not tl.ID_RE.match(nid):
            raise GraphError(f"Плохой id ноды: {nid!r}")
        if nid in nodes:
            raise GraphError(f"Повтор id ноды: {nid}")
        if n.get("type") not in NODE_TYPES:
            raise GraphError(f"Нода {nid}: неизвестный тип {n.get('type')!r}")
        ins = n.get("in") or []
        if not isinstance(ins, list):
            raise GraphError(f"Нода {nid}: «in» должен быть списком")
        lo, hi = NODE_TYPES[n["type"]]["n"]
        if not lo <= len(ins) <= hi:
            raise GraphError(f"Нода {nid} ({n['type']}): входов {len(ins)}, нужно {lo}" + (f"–{hi}" if hi != lo else ""))
        nodes[nid] = {"id": nid, "type": n["type"], "in": [str(x) for x in ins], "params": dict(n.get("params") or {})}
    for n in nodes.values():
        for src in n["in"]:
            if src not in nodes:
                raise GraphError(f"Нода {n['id']}: вход {src!r} не найден")
    return nodes


def topo_order(graph: dict[str, Any]) -> list[str]:
    """Kahn's topological sort; refuses cycles. Ties keep the file order so runs are reproducible."""
    nodes = _nodes(graph)
    indeg = {k: len(v["in"]) for k, v in nodes.items()}
    users: dict[str, list[str]] = {k: [] for k in nodes}
    for k, v in nodes.items():
        for src in v["in"]:
            users[src].append(k)
    ready = [k for k in nodes if indeg[k] == 0]
    order: list[str] = []
    while ready:
        k = ready.pop(0)
        order.append(k)
        for u in users[k]:
            indeg[u] -= 1
            if indeg[u] == 0:
                ready.append(u)
    if len(order) != len(nodes):
        stuck = sorted(k for k in nodes if k not in order)
        raise GraphError("В графе цикл: " + ", ".join(stuck))
    return order


def _subst(val: Any, media_ids: list[str], text: str, voice: str) -> Any:
    if isinstance(val, str):
        if val == "$text":
            return text
        if val == "$voice":
            return voice
        m = re.fullmatch(r"\$(\d{1,2})", val)
        if m:
            i = int(m.group(1)) - 1
            if not 0 <= i < len(media_ids):
                raise GraphError(f"Графу нужен выделенный файл №{i + 1} — выдели в медиатеке больше файлов")
            return media_ids[i]
    return val


def _input_file(slug: str, params: dict[str, Any], proj: dict[str, Any]) -> Path:
    """Resolve an input node to a file already on disk. Plan must not copy media."""
    if params.get("media"):
        m = next((x for x in proj["media"] if x["id"] == params["media"]), None)
        if m is None:
            raise GraphError(f"Файл {params['media']} не найден в медиатеке")
        return tl.media_file_path(slug, m["file"])
    raw = str(params.get("path") or "").replace("\\", "/").strip()
    if raw.startswith("/"):
        raw = raw.lstrip("/")
    if raw.startswith("video/"):
        raw = "out/" + raw[len("video/"):]
    if not re.match(r"^(public|out|work)/[A-Za-z0-9_./-]{1,240}$", raw) or ".." in raw.split("/"):
        raise GraphError("Можно брать файлы только из public/, out/ или work/")
    src = tl.ROOT / raw
    if not src.is_file():
        raise GraphError(f"Файл не найден: {raw}")
    return src


def _input_kind(slug: str, params: dict[str, Any], proj: dict[str, Any]) -> str:
    if params.get("media"):
        m = next((x for x in proj["media"] if x["id"] == params["media"]), None)
        if m is None:
            raise GraphError(f"Файл {params['media']} не найден в медиатеке")
        return m["kind"]
    path = str(params.get("path") or "")
    if not path:
        raise GraphError("Нода input: укажи media (id из медиатеки, $1…) или path (public/…)")
    return tl.media_kind_for(path)


def plan(slug: str, graph: dict[str, Any], media_ids: list[str] | None = None, *, text: str = "",
         voice: str = "xenia") -> list[dict[str, Any]]:
    """Validate the whole graph against the project (kinds, worker) and return nodes in run order."""
    import worker_mesh

    order = topo_order(graph)
    nodes = _nodes(graph)
    proj = tl.load_project(slug)
    ids = list(media_ids or [])
    kinds: dict[str, str] = {}
    steps = []
    for nid in order:
        n = nodes[nid]
        spec = NODE_TYPES[n["type"]]
        params = {k: _subst(v, ids, text, voice) for k, v in n["params"].items()}
        for src in n["in"]:
            if kinds[src] not in spec["in"]:
                raise GraphError(f"Нода {nid} ({n['type']}) не принимает «{kinds[src]}» от {src}")
        if n["type"] == "tts" and len(" ".join(str(params.get("text") or "").split())) < 2:
            raise GraphError(f"Нода {nid} (tts): пустой текст")
        if n["type"] == "gen-2d":
            if len(" ".join(str(params.get("prompt") or "").split())) < 3:
                raise GraphError(f"Нода {nid} (gen-2d): опиши картинку (prompt, можно $text)")
            if str(params.get("aspect") or "16:9") not in tl.GEN2D_SIZES:
                raise GraphError(f"Нода {nid} (gen-2d): aspect 16:9, 9:16 или 1:1")
            if tl.power_mode.get_mode() == "local":
                raise GraphError(f"Нода {nid} (gen-2d): режим «Локально» — картинка по тексту рисуется только в сети")
            if params.get("route") == "worker":
                try:
                    worker_mesh.choose("gen-2d", "worker")
                except worker_mesh.SoftRefuse as exc:
                    raise GraphError(f"Нода {nid} (gen-2d) требует GPU-воркер: {exc}") from exc
        kinds[nid] = _input_kind(slug, params, proj) if n["type"] == "input" else spec["out"]
        if n["type"] == "gen-video":
            try:
                profile, model = tl.parse_gen_video_profile(params)
            except tl.TimelineError as exc:
                raise GraphError(f"Нода {nid} (gen-video): {exc}") from exc
            if profile == "cinema":
                still = None
                prev = next((s for s in steps if s["id"] == n["in"][0]), None)
                if prev and prev["type"] == "input":
                    still = _input_file(slug, prev["params"], proj)
                try:
                    tl.refuse_cinema_gen_video(still, model=model, params=params)
                except tl.TimelineError as exc:
                    raise GraphError(f"Нода {nid} (gen-video): {exc}") from exc
        if spec["worker"]:
            try:
                worker_mesh.choose(n["type"], "worker")
            except worker_mesh.SoftRefuse as exc:
                raise GraphError(f"Нода {nid} ({spec['title']}) требует GPU-воркер: {exc}") from exc
        steps.append({**n, "params": params, "kind": kinds[nid]})
    if not any(s["type"] == "timeline" for s in steps):
        raise GraphError("В графе нет ноды timeline — результат некуда положить")
    return steps


def _sub(progress: Progress, lo: float, hi: float) -> Progress:
    return lambda p, msg: progress(lo + (hi - lo) * max(0.0, min(1.0, p)), msg)


def _place(inputs: list[dict[str, Any]], params: dict[str, Any]) -> list[dict[str, Any]]:
    place: list[dict[str, Any]] = []
    t = 0.0
    hold = float(tl._num(params.get("image_seconds"), 3.0, 0.2, 60.0))
    for m in inputs:
        if m["kind"] in {"image", "video"}:
            dur = hold if m["kind"] == "image" else float(m.get("duration") or hold)
            place.append({"kind": "video", "media": m["id"], "at": round(t, 4), "dur": round(dur, 4), "layer": 0,
                          "fit": "cover" if params.get("fit") == "cover" else "contain"})
            t += dur
    audio_end = 0.0
    for m in inputs:
        if m["kind"] == "audio":
            dur = float(m.get("duration") or 1.0)
            place.append({"kind": "audio", "media": m["id"], "at": 0.0, "dur": round(dur, 4)})
            audio_end = max(audio_end, dur)
    total = max(t, audio_end)
    if place and t and audio_end > t:
        place[sum(1 for p in place if p["kind"] == "video") - 1]["dur"] += round(audio_end - t, 4)
    caption = " ".join(str(params.get("text") or "").split())
    if len(caption) >= 2 and total > 0:
        place.append({"kind": "text", "text": caption[:2000], "at": 0.0, "dur": round(total, 4)})
    return place


def run_graph(slug: str, graph: dict[str, Any], media_ids: list[str] | None = None, *, text: str = "",
              voice: str = "xenia", route: str = "auto", progress: Progress | None = None) -> dict[str, Any]:
    p = progress or (lambda _p, _m: None)
    steps = plan(slug, graph, media_ids, text=text, voice=voice)
    out: dict[str, dict[str, Any]] = {}
    made: list[dict[str, Any]] = []
    place: list[dict[str, Any]] = []
    n = len(steps)
    for i, s in enumerate(steps):
        sp = _sub(p, i / n, (i + 1) / n)
        prm = s["params"]
        src = out[s["in"][0]] if s["in"] else None
        sp(0.0, f"Нода {i + 1} из {n}: {NODE_TYPES[s['type']]['title']}")
        t = s["type"]
        if t == "input":
            if prm.get("media"):
                entry = next(x for x in tl.load_project(slug)["media"] if x["id"] == prm["media"])
            else:
                entry = tl.import_media_path(slug, str(prm["path"]))
                made.append(entry)
        elif t in {"remove-bg", "upscale", "image-to-3d", "gen-video"}:
            entry = tl.fx_gpu(slug, src["id"], t, route="worker" if NODE_TYPES[t]["worker"] else str(prm.get("route") or route),
                              params=prm, progress=sp)
            made.append(entry)
        elif t == "outpaint":
            aspect = str(prm.get("aspect") or "16:9")
            aw, ah = (int(x) for x in aspect.split(":")) if re.fullmatch(r"\d{1,2}:\d{1,2}", aspect) else (0, 1)
            w, h = int(src.get("width") or 0), int(src.get("height") or 0)
            if aw and w and h and abs(w / h - aw / ah) <= 0.01:
                entry = src
            else:
                with tl.heavy_section(sp):
                    entry = tl.fx_outpaint(slug, src["id"], aspect)
                made.append(entry)
        elif t == "smooth":
            with tl.heavy_section(sp):
                entry = tl.fx_smooth(slug, src["id"], str(prm.get("mode") or "fps60"), sp)
            made.append(entry)
        elif t == "model-to-clip":
            with tl.heavy_section(sp):
                entry = tl.model_to_clip(slug, src["file"], seconds=float(prm.get("seconds") or 5.0),
                                         mode=str(prm.get("mode") or "spin"), transparent=bool(prm.get("transparent")),
                                         progress=sp)
            made.append(entry)
        elif t == "tts":
            entry = tl.tts_to_media(slug, str(prm.get("text") or ""), str(prm.get("voice") or voice))
            made.append(entry)
        elif t == "gen-2d":
            entry = tl.gen_image(slug, str(prm.get("prompt") or ""), aspect=str(prm.get("aspect") or "16:9"),
                                 seed=prm.get("seed") or 0, route=str(prm.get("route") or "auto"), progress=sp)
            made.append(entry)
        else:
            entry = {"kind": "place"}
            place += _place([out[x] for x in s["in"]], prm)
        if entry.get("kind") != "place" and entry.get("kind") != s["kind"]:
            raise GraphError(f"Нода {s['id']} вернула «{entry.get('kind')}», ожидалось «{s['kind']}»")
        out[s["id"]] = entry
    p(1.0, "Граф выполнен")
    return {
        "graph": str(graph.get("title") or ""),
        "order": [s["id"] for s in steps],
        "media": made,
        "outputs": {k: {"id": v.get("id"), "kind": v.get("kind"), "name": v.get("name"), "file": v.get("file"),
                        "where": v.get("where")} for k, v in out.items() if v.get("kind") != "place"},
        "place": place,
    }


def run_named(slug: str, name: str, media_ids: list[str] | None = None, **kw: Any) -> dict[str, Any]:
    return run_graph(slug, load_workflow(name), media_ids, **kw)


def default_workflows() -> dict[str, dict[str, Any]]:
    return {
        "default-photo-to-3d": {
            "schema": SCHEMA, "title": "Фото → 3D-облёт с озвучкой", "images": 1, "text": True,
            "desc": "Картинка → 3D-модель на GPU-воркере → облёт камерой в Blender → голос Silero → таймлайн с субтитром.",
            "nodes": [
                {"id": "photo", "type": "input", "params": {"media": "$1"}},
                {"id": "mesh", "type": "image-to-3d", "in": ["photo"]},
                {"id": "orbit", "type": "model-to-clip", "in": ["mesh"], "params": {"seconds": 5, "mode": "spin"}},
                {"id": "voice", "type": "tts", "params": {"text": "$text", "voice": "$voice"}},
                {"id": "out", "type": "timeline", "in": ["orbit", "voice"], "params": {"text": "$text"}},
            ],
        },
        "photo-widescreen": {
            "schema": SCHEMA, "title": "Фото на широкий кадр с подписью", "images": 1, "text": True,
            "desc": "Дорисовать края картинки до 16:9 без обрезки (OpenCV, офлайн) → таймлайн с подписью на 4 с.",
            "nodes": [
                {"id": "photo", "type": "input", "params": {"media": "$1"}},
                {"id": "wide", "type": "outpaint", "in": ["photo"], "params": {"aspect": "16:9"}},
                {"id": "out", "type": "timeline", "in": ["wide"], "params": {"text": "$text", "image_seconds": 4}},
            ],
        },
        "text-to-picture": {
            "schema": SCHEMA, "title": "Картинка по тексту → кадр", "images": 0, "text": True,
            "desc": "Текст → картинка 16:9 (FLUX.1-schnell или SDXL-Turbo на GPU-воркере, либо бесплатный Hugging Face Space FLUX.1-schnell) → таймлайн на 4 с.",
            "nodes": [
                {"id": "pic", "type": "gen-2d", "params": {"prompt": "$text", "aspect": "16:9"}},
                {"id": "out", "type": "timeline", "in": ["pic"], "params": {"image_seconds": 4}},
            ],
        },
    }


def ensure_default_workflows() -> list[str]:
    written = []
    for name, g in default_workflows().items():
        p = WORKFLOWS_DIR / f"{name}.studio.json"
        if not p.is_file():
            save_workflow(name, g)
            written.append(f"workflows/{p.name}")
    return written


if __name__ == "__main__":
    print(ensure_default_workflows() or "workflows already present")
    print(json.dumps([w["id"] for w in list_workflows()], ensure_ascii=False))
