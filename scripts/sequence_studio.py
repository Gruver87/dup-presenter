"""Sequence studio backend (console tab 07): сюжет из кадров картинок -> видео.

Flow a user follows in the UI:
  1. Upload ordered story frames (images). Stored under work/sequence/<slug>/.
  2. Optionally turn each frame into a 3D model (Tripo/Fal via studio_3d, paid/no-key fail-closed).
  3. Build a video either as an image slideshow (ffmpeg, offline, no key) or as a
     stop-motion from the per-frame GLB models in headless Blender.

Fail-closed: unknown slugs, missing frames/models, no ffmpeg/Blender/API key all raise
SequenceError with a user-readable message. Nothing is silently dropped or reordered.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

SEQ_ROOT = ROOT / "work" / "sequence"
OUT_DIR = ROOT / "out"
MODELS_DIR = ROOT / "public" / "models3d"

MAX_FRAMES = 60
MAX_FRAME_BYTES = 20 * 1024 * 1024
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")


class SequenceError(RuntimeError):
    """Fail-closed sequence error with a user-readable message."""


def valid_slug(raw: str) -> str:
    slug = str(raw or "").strip()
    if not SLUG_RE.match(slug):
        raise SequenceError("Задай короткое имя сюжета латинскими буквами, цифрами, - или _ (например: utki)")
    return slug


def _seq_dir(slug: str) -> Path:
    d = (SEQ_ROOT / valid_slug(slug)).resolve()
    if SEQ_ROOT.resolve() not in d.parents and d != SEQ_ROOT.resolve():
        raise SequenceError("Недопустимый путь сюжета")
    return d


def _manifest_path(slug: str) -> Path:
    return _seq_dir(slug) / "manifest.json"


def _load(slug: str) -> dict[str, Any]:
    p = _manifest_path(slug)
    if not p.is_file():
        raise SequenceError(f"Сюжет {slug!r} не найден. Сначала загрузи кадры.")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SequenceError(f"manifest сюжета повреждён: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("frames"), list):
        raise SequenceError("manifest сюжета повреждён: нет списка кадров")
    return data


def _save(manifest: dict[str, Any]) -> dict[str, Any]:
    d = _seq_dir(str(manifest.get("slug") or ""))
    d.mkdir(parents=True, exist_ok=True)
    manifest["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    tmp = d / "manifest.json.tmp"
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(d / "manifest.json")
    return manifest


def list_sequences() -> list[str]:
    if not SEQ_ROOT.is_dir():
        return []
    return sorted(p.name for p in SEQ_ROOT.iterdir() if p.is_dir() and (p / "manifest.json").is_file())


def get_sequence(slug: str) -> dict[str, Any] | None:
    slug = valid_slug(slug)
    if not _manifest_path(slug).is_file():
        return None
    return _load(slug)


def add_frame(slug: str, filename: str, raw: bytes, *, title: str = "") -> dict[str, Any]:
    from asset_store import sniff_media

    slug = valid_slug(slug)
    if not raw:
        raise SequenceError("Пустой файл картинки")
    if len(raw) > MAX_FRAME_BYTES:
        raise SequenceError(f"Картинка превышает лимит {MAX_FRAME_BYTES // (1024 * 1024)} МБ")
    sn = sniff_media(raw[:32])
    if sn is None or sn[0] != "image":
        raise SequenceError("Файл не похож на картинку (нужны JPG, PNG или WebP)")
    ext = sn[1]
    manifest = get_sequence(slug) or {"slug": slug, "title": title or slug, "frames": []}
    if len(manifest["frames"]) >= MAX_FRAMES:
        raise SequenceError(f"В сюжете уже {MAX_FRAMES} кадров — это максимум")
    nums = []
    for f in manifest["frames"]:
        m = re.match(r"frame_(\d+)\.", str(f.get("file") or ""))
        if m:
            nums.append(int(m.group(1)))
    n = (max(nums) + 1) if nums else 1
    fname = f"frame_{n:02d}{ext}"
    d = _seq_dir(slug)
    d.mkdir(parents=True, exist_ok=True)
    dest = d / fname
    if dest.exists():
        raise SequenceError(f"Кадр {fname} уже существует — загрузи ещё раз")
    tmp = dest.with_suffix(ext + ".tmp")
    tmp.write_bytes(raw)
    tmp.replace(dest)
    manifest["frames"].append(
        {"file": fname, "source_name": Path(filename or fname).name, "model": None}
    )
    if title:
        manifest["title"] = title
    return _save(manifest)


def reorder_frames(slug: str, order: list[str]) -> dict[str, Any]:
    manifest = _load(slug)
    by_file = {str(f.get("file")): f for f in manifest["frames"]}
    wanted = [str(x) for x in (order or [])]
    if sorted(wanted) != sorted(by_file.keys()):
        raise SequenceError("Порядок кадров не совпадает с загруженными файлами")
    manifest["frames"] = [by_file[f] for f in wanted]
    return _save(manifest)


def remove_frame(slug: str, filename: str) -> dict[str, Any]:
    manifest = _load(slug)
    fname = str(filename or "")
    frames = [f for f in manifest["frames"] if str(f.get("file")) != fname]
    if len(frames) == len(manifest["frames"]):
        raise SequenceError(f"Кадр {fname!r} не найден в сюжете")
    target = _seq_dir(slug) / fname
    if target.is_file():
        target.unlink()
    manifest["frames"] = frames
    return _save(manifest)


def set_frame_model(slug: str, filename: str, model_rel: str) -> dict[str, Any]:
    manifest = _load(slug)
    rel = str(model_rel or "").strip().replace("\\", "/")
    p = (ROOT / "public" / rel).resolve()
    if (
        not rel.startswith("models3d/")
        or not rel.lower().endswith(".glb")
        or ".." in rel.split("/")
        or MODELS_DIR.resolve() not in p.parents
        or not p.is_file()
    ):
        raise SequenceError(f"Модель не найдена в public/models3d/: {model_rel!r}")
    for f in manifest["frames"]:
        if str(f.get("file")) == str(filename):
            f["model"] = rel
            return _save(manifest)
    raise SequenceError(f"Кадр {filename!r} не найден в сюжете")


def _ffmpeg() -> str:
    from merge_videos import MergeError, find_bin

    try:
        return find_bin("ffmpeg")
    except MergeError as exc:
        raise SequenceError(str(exc)) from exc


def build_slideshow(slug: str, *, seconds_per_frame: float = 1.0, zoom: bool = False) -> dict[str, Any]:
    """Ordered frames -> MP4 slideshow (ffmpeg). Zoom = slow push-in on each still."""
    manifest = _load(slug)
    frames = manifest["frames"]
    if not frames:
        raise SequenceError("В сюжете нет кадров")
    sec = float(seconds_per_frame or 1.0)
    if not (0.3 <= sec <= 10.0):
        raise SequenceError("Длительность кадра должна быть от 0.3 до 10 секунд")
    ffmpeg = _ffmpeg()
    slug = valid_slug(slug)
    d = _seq_dir(slug)
    segdir = d / "segments"
    segdir.mkdir(parents=True, exist_ok=True)
    fps = 30
    nframes = max(1, int(round(sec * fps)))
    pad = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2"
    seg_files: list[Path] = []
    for i, f in enumerate(frames, start=1):
        img = d / str(f.get("file") or "")
        if not img.is_file():
            raise SequenceError(f"Файл кадра потерян: {img.name}")
        vf = pad
        if zoom:
            vf = (
                f"zoompan=z='1+0.12*on/{nframes}':d={nframes}:"
                "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1280x720:fps=30,"
                + pad
            )
        vf += ",setsar=1,fps=30,format=yuv420p"
        if sec > 0.7:
            vf += f",fade=t=in:st=0:d=0.25,fade=t=out:st={max(0.0, sec - 0.25):.2f}:d=0.25"
        seg = segdir / f"seg_{i:02d}.mp4"
        cmd = [
            ffmpeg, "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-i", str(img),
            "-vf", vf, "-frames:v", str(nframes), "-t", f"{sec:.3f}", "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", str(seg),
        ]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
        except subprocess.TimeoutExpired as exc:
            raise SequenceError(f"ffmpeg завис на кадре {i} ({img.name}) — файл картинки битый?") from exc
        if proc.returncode != 0:
            raise SequenceError(f"ffmpeg не собрал кадр {i} ({img.name}): {(proc.stderr or '')[-500:]}")
        seg_files.append(seg)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_name = f"{slug}-slideshow.mp4"
    out_path = OUT_DIR / out_name
    listfile = d / "concat.txt"
    listfile.write_text("".join(f"file '{s.as_posix()}'\n" for s in seg_files), encoding="utf-8")

    def _run_ffmpeg(args: list[str]) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        except subprocess.TimeoutExpired as exc:
            raise SequenceError("ffmpeg завис при склейке видео") from exc

    cmd = [
        ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listfile),
        "-c", "copy", str(out_path),
    ]
    proc = _run_ffmpeg(cmd)
    if proc.returncode != 0:
        # Re-encode fallback when stream-copy concat refuses (timestamp quirks).
        cmd2 = [
            ffmpeg, "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(listfile),
            "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", str(out_path),
        ]
        proc = _run_ffmpeg(cmd2)
        if proc.returncode != 0:
            raise SequenceError(f"ffmpeg не склеил видео: {(proc.stderr or '')[-500:]}")
    return {
        "ok": True,
        "file": f"out/{out_name}",
        "url": f"/video/{out_name}",
        "frames": len(frames),
        "seconds_per_frame": sec,
        "duration_sec": round(sec * len(frames), 2),
    }


def convert_frames_to_models(slug: str) -> dict[str, Any]:
    """Turn every frame image into a GLB via studio_3d (Tripo/Fal). Paid APIs: fail-closed without a key."""
    from studio_3d import Studio3DError, configured_provider, generate_glb

    manifest = _load(slug)
    if not manifest["frames"]:
        raise SequenceError("В сюжете нет кадров")
    if configured_provider() is None:
        raise SequenceError(
            "3D API не настроен: задай TRIPO_API_KEY или FAL_KEY в окружении. "
            "Без ключа картинки в 3D превратить не могу (fail-closed, ничего не потеряно)."
        )
    d = _seq_dir(slug)
    done = 0
    for f in manifest["frames"]:
        if f.get("model"):
            continue
        img = d / str(f.get("file") or "")
        if not img.is_file():
            raise SequenceError(f"Файл кадра потерян: {img.name}")
        stem = f"{valid_slug(slug)}-{Path(img.name).stem}"
        try:
            model = generate_glb(img.read_bytes(), name=stem, provider="auto")
        except Studio3DError as exc:
            _save(manifest)
            raise SequenceError(f"Кадр {img.name}: {exc}") from exc
        f["model"] = model["file"]
        done += 1
        _save(manifest)
    return {"ok": True, "converted": done, "sequence": manifest}


_STOPMOTION_SCRIPT = r"""
import bpy, json, math, sys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
MODELS = json.loads(argv[0])
FPS_STEP = int(argv[1]); ENGINE = argv[2]; YAW = float(argv[3]); OUT = argv[4]

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = 30
sc.render.resolution_x = 1280
sc.render.resolution_y = 720
sc.render.resolution_percentage = 100
sc.frame_start = 1
sc.frame_end = max(1, len(MODELS) * FPS_STEP)
if ENGINE == "cycles":
    sc.render.engine = "CYCLES"
    sc.cycles.samples = 16
    sc.cycles.device = "CPU"
else:
    _avail = [e.identifier for e in sc.render.bl_rna.properties["engine"].enum_items]
    sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in _avail else "BLENDER_EEVEE"
if hasattr(sc.render.image_settings, "media_type"):
    sc.render.image_settings.media_type = "VIDEO"
sc.render.image_settings.file_format = "FFMPEG"
sc.render.ffmpeg.format = "MPEG4"
sc.render.ffmpeg.codec = "H264"
sc.render.filepath = OUT
world = bpy.data.worlds.new("W")
sc.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.02, 0.05, 1.0)
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
floor = bpy.context.active_object
fm = bpy.data.materials.new("Floor"); fm.use_nodes = True
fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.02, 0.03, 0.08, 1.0)
floor.data.materials.append(fm)

def add_light(name, typ, loc):
    ld = bpy.data.lights.new(name, typ)
    ld.energy = 3.0
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    sc.collection.objects.link(ob)
    ob.rotation_euler = (math.radians(55), 0, 0)
    return ob

add_light("Key", "SUN", (0, -2.0, 4.0))

def bbox(objs):
    mins = Vector((1e9, 1e9, 1e9)); maxs = Vector((-1e9, -1e9, -1e9))
    for o in objs:
        if o.type != "MESH":
            continue
        for c in o.bound_box:
            w = o.matrix_world @ Vector(c)
            mins.x = min(mins.x, w.x); mins.y = min(mins.y, w.y); mins.z = min(mins.z, w.z)
            maxs.x = max(maxs.x, w.x); maxs.y = max(maxs.y, w.y); maxs.z = max(maxs.z, w.z)
    return mins, maxs

groups = []
for path in MODELS:
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    objs = [o for o in bpy.data.objects if o not in before]
    bpy.context.view_layer.update()
    mins, maxs = bbox(objs)
    fit = 1.72 / max(maxs.z - mins.z, 0.01)
    cx = 0.5 * (mins.x + maxs.x); cy = 0.5 * (mins.y + maxs.y)
    pivot = bpy.data.objects.new("StepPivot", None)
    sc.collection.objects.link(pivot)
    for o in [o for o in objs if o.parent not in objs]:
        o.parent = pivot
        o.scale = (o.scale.x * fit, o.scale.y * fit, o.scale.z * fit)
        o.location = ((o.location.x - cx) * fit, (o.location.y - cy) * fit, (o.location.z - mins.z) * fit)
    pivot.rotation_euler = (0.0, 0.0, math.radians(YAW))
    groups.append(objs + [pivot])

for idx, objs in enumerate(groups):
    start = idx * FPS_STEP + 1
    for o in objs:
        for fr, hide in ((1, True), (start, False), (start + FPS_STEP - 1, False), (start + FPS_STEP, True)):
            if fr > sc.frame_end:
                continue
            o.hide_render = hide
            o.keyframe_insert(data_path="hide_render", frame=fr)

cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 38.0
cam = bpy.data.objects.new("Cam", cam_data)
cam.location = (0.0, -4.4, 1.5)
cam.rotation_euler = (math.radians(84), 0, 0)
sc.collection.objects.link(cam)
sc.camera = cam
bpy.ops.render.render(animation=True)
print("[stopmotion] ok", OUT)
"""


def build_stopmotion(
    slug: str, *, frames_per_step: int = 15, engine: str = "eevee", yaw_deg: float = 0.0
) -> dict[str, Any]:
    """Per-frame GLB models -> stop-motion MP4 in headless Blender (one model visible per step)."""
    from blender_stage_export import find_blender_executable

    manifest = _load(slug)
    frames = manifest["frames"]
    if not frames:
        raise SequenceError("В сюжете нет кадров")
    missing = [str(f.get("file")) for f in frames if not f.get("model")]
    if missing:
        raise SequenceError(
            "Сначала преврати кадры в 3D (Шаг 2) — у кадров " + ", ".join(missing) + " модели ещё нет."
        )
    fps_step = int(frames_per_step or 15)
    if not (1 <= fps_step <= 150):
        raise SequenceError("Кадров на шаг должно быть от 1 до 150")
    eng = str(engine or "eevee").strip().lower()
    if eng not in {"eevee", "cycles"}:
        raise SequenceError("Движок должен быть eevee или cycles")
    exe = find_blender_executable()
    if exe is None:
        raise SequenceError("Blender не найден — стоп-моушн невозможен (задай DUP_BLENDER_BIN или установи Blender)")
    model_paths: list[str] = []
    for f in frames:
        p = (ROOT / "public" / str(f["model"])).resolve()
        if not p.is_file():
            raise SequenceError(f"Файл модели кадра потерян: {f['model']}")
        model_paths.append(str(p))
    slug = valid_slug(slug)
    d = _seq_dir(slug)
    script = d / "stopmotion_scene.py"
    script.write_text(_STOPMOTION_SCRIPT, encoding="utf-8")
    raw_out = d / "stopmotion_raw.mp4"
    cmd = [
        str(exe), "-b", "--factory-startup", "--python", str(script), "--",
        json.dumps(model_paths), str(fps_step), eng, str(float(yaw_deg or 0.0)), str(raw_out),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1800)
    if proc.returncode != 0 or not raw_out.is_file():
        tail = (proc.stderr or proc.stdout or "")[-800:]
        raise SequenceError(f"Blender стоп-моушн не удался (code={proc.returncode}): {tail}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_name = f"{slug}-3d.mp4"
    shutil.copyfile(raw_out, OUT_DIR / out_name)
    return {
        "ok": True,
        "file": f"out/{out_name}",
        "url": f"/video/{out_name}",
        "frames": len(frames),
        "frames_per_step": fps_step,
        "engine": eng,
    }
