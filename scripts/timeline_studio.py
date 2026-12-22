"""Tab 07 — multitrack montage studio (media bin + timeline + inspector + export).

A project lives in work/timeline/<slug>/:
  project.json   — settings, media bin, tracks, clips, markers
  media/         — imported files (+ thumbnails / waveforms)
  render/        — temp files for the last export (text files, font copy, Blender scripts)

Export is a single ffmpeg filter graph: colour base -> video tracks bottom-up (crop, flip, colour,
fit, Ken Burns, transform, opacity, fades, transitions) -> text overlays -> mixed audio. Output goes to
out/<slug>-montage.mp4 and is served by the console at /video/<name>.

Long work (export, 3D turntable, TTS) runs in a background thread; the UI polls job status.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
import wave
from pathlib import Path
from typing import Any, Callable, Iterator

import power_mode
import result_cache
from ken_burns import push_in, zoom_filter

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

TL_ROOT = ROOT / "work" / "timeline"
OUT_DIR = ROOT / "out"
PUBLIC_DIR = ROOT / "public"

SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
COLOR_RE = re.compile(r"^#[0-9A-Fa-f]{6}$")
TAG_RE = re.compile(r"[^\w \-]+", re.UNICODE)
MAX_TAGS = 12
MAX_CARDS = 200
MAX_TAKES = 12

IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
VIDEO_EXT = {".mp4", ".mov", ".webm", ".mkv", ".m4v", ".avi"}
AUDIO_EXT = {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac", ".opus"}
MODEL_EXT = {".glb", ".vrm"}
MAX_MEDIA_BYTES = 1024 * 1024 * 1024
MAX_MEDIA = 400
MAX_CLIPS = 600
MAX_TRACKS = 12
MAX_DURATION = 60 * 60.0

TRANSITIONS = ("none", "dissolve", "fadeblack", "slide_left", "slide_right", "slide_up", "slide_down")
RESOLUTIONS = {
    "16:9": {"720": (1280, 720), "1080": (1920, 1080)},
    "9:16": {"720": (720, 1280), "1080": (1080, 1920)},
    "1:1": {"720": (720, 720), "1080": (1080, 1080)},
    "4:5": {"720": (720, 900), "1080": (1080, 1350)},
}
FPS_CHOICES = (24, 25, 30, 60)
RU_VOICES = ("xenia", "baya", "kseniya", "aidar", "eugene")

DEFAULT_TRACKS = [
    {"id": "V2", "kind": "video", "name": "Видео 2"},
    {"id": "V1", "kind": "video", "name": "Видео 1"},
    {"id": "T1", "kind": "text", "name": "Текст"},
    {"id": "A1", "kind": "audio", "name": "Голос"},
    {"id": "A2", "kind": "audio", "name": "Музыка"},
]

CLIP_NUM = {
    # name: (default, min, max)
    "start": (0.0, 0.0, MAX_DURATION),
    "dur": (3.0, 0.04, MAX_DURATION),
    "in": (0.0, 0.0, MAX_DURATION),
    "speed": (1.0, 0.25, 4.0),
    "volume": (1.0, 0.0, 4.0),
    "fade_in": (0.0, 0.0, 30.0),
    "fade_out": (0.0, 0.0, 30.0),
    "opacity": (1.0, 0.0, 1.0),
    "scale": (1.0, 0.05, 5.0),
    "x": (0.0, -2.0, 2.0),
    "y": (0.0, -2.0, 2.0),
    "rotation": (0.0, -360.0, 360.0),
    "crop_l": (0.0, 0.0, 0.45),
    "crop_r": (0.0, 0.0, 0.45),
    "crop_t": (0.0, 0.0, 0.45),
    "crop_b": (0.0, 0.0, 0.45),
    "kb_from": (1.0, 1.0, 3.0),
    "kb_to": (1.0, 1.0, 3.0),
    "brightness": (0.0, -1.0, 1.0),
    "contrast": (1.0, 0.0, 3.0),
    "saturation": (1.0, 0.0, 3.0),
    "trans_dur": (0.5, 0.05, 5.0),
    "font_size": (64.0, 8.0, 400.0),
    "text_x": (0.5, 0.0, 1.0),
    "text_y": (0.85, 0.0, 1.0),
}
CLIP_NUM["lut_mix"] = (1.0, 0.0, 1.0)
CLIP_BOOL = ("reverse", "flip_h", "flip_v", "box", "bold", "disabled")
# sidechaincompress settings per ducking strength; "preview" is the gain the browser preview applies.
DUCK_LEVELS = {
    "light": {"threshold": 0.05, "ratio": 4, "preview": 0.8},
    "medium": {"threshold": 0.03, "ratio": 8, "preview": 0.5},
    "strong": {"threshold": 0.02, "ratio": 16, "preview": 0.35},
}
LUT_LABELS = {
    "dup_neutral_filmic": "Мягкое кино (нейтральный)",
    "dup_kodak_2383": "Плёнка Kodak 2383 (тёплые света, холодные тени)",
    "dup_obsidian_cyan": "Обсидиан (бирюзовые тени)",
}
LUT_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class TimelineError(Exception):
    """User-facing error (Russian text, shown as-is in the UI)."""


# ---------------------------------------------------------------- helpers


def valid_slug(raw: str) -> str:
    slug = str(raw or "").strip()
    if not SLUG_RE.match(slug):
        raise TimelineError("Имя проекта: латиница, цифры, - и _, до 64 символов (например: utki)")
    return slug


def _project_dir(slug: str) -> Path:
    return TL_ROOT / valid_slug(slug)


def _project_path(slug: str) -> Path:
    return _project_dir(slug) / "project.json"


def _bin(name: str) -> str:
    from merge_videos import find_bin

    try:
        return find_bin(name)
    except Exception as exc:  # noqa: BLE001 — MergeError is a plain Exception subclass
        raise TimelineError(f"{name} не найден — установи ffmpeg (нужен и {name})") from exc


def _num(value: Any, default: float, lo: float, hi: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if math.isnan(v) or math.isinf(v):
        return default
    return max(lo, min(hi, v))


def _even(v: float) -> int:
    return max(2, int(round(v / 2.0)) * 2)


def media_kind_for(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext in IMAGE_EXT:
        return "image"
    if ext in VIDEO_EXT:
        return "video"
    if ext in AUDIO_EXT:
        return "audio"
    if ext in MODEL_EXT:
        return "model"
    raise TimelineError(
        f"Формат {ext or '(без расширения)'} не поддерживается. Можно: картинки "
        + ", ".join(sorted(IMAGE_EXT)) + "; видео " + ", ".join(sorted(VIDEO_EXT))
        + "; звук " + ", ".join(sorted(AUDIO_EXT)) + "; 3D " + ", ".join(sorted(MODEL_EXT))
    )


def _safe_name(filename: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(filename).stem).strip("_")[:48] or "file"
    return stem


# ---------------------------------------------------------------- project model


def new_project(slug: str, title: str = "") -> dict[str, Any]:
    return {
        "slug": valid_slug(slug),
        "title": str(title or slug)[:120],
        "aspect": "16:9",
        "resolution": "720",
        "fps": 30,
        "bg": "#000000",
        "media": [],
        "tracks": [dict(t, muted=False, hidden=False, locked=False) for t in DEFAULT_TRACKS],
        "clips": [],
        "markers": [],
        "storyboard": [],
        "updated_at": "",
    }


def _luts_dir() -> Path:
    return ROOT / "assets" / "luts"


def lut_catalog() -> dict[str, Path]:
    """Built-in DUP looks plus any user .cube dropped into assets/luts (safe file names only)."""
    d = _luts_dir()
    if not d.is_dir():
        return {}
    return {p.stem: p for p in sorted(d.glob("*.cube")) if LUT_NAME_RE.match(p.stem) and p.is_file()}


def list_luts() -> list[dict[str, str]]:
    return [{"id": k, "label": LUT_LABELS.get(k, k.replace("_", " "))} for k in lut_catalog()]


def _parse_cube(path: Path) -> tuple[int, list[tuple[float, float, float]], list[str]]:
    size = 0
    rows: list[tuple[float, float, float]] = []
    header: list[str] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s or s.startswith("#"):
            continue
        if s.upper().startswith("LUT_3D_SIZE"):
            size = int(s.split()[1])
            header.append(s)
            continue
        if s[0].isalpha():
            if not s.upper().startswith("TITLE"):
                header.append(s)
            continue
        parts = s.split()
        if len(parts) != 3:
            raise TimelineError(f"LUT {path.name}: строка не из трёх чисел")
        rows.append((float(parts[0]), float(parts[1]), float(parts[2])))
    if not (2 <= size <= 129) or len(rows) != size ** 3:
        raise TimelineError(f"LUT {path.name}: битый файл (размер {size}, строк {len(rows)})")
    return size, rows, header


def materialize_lut(name: str, mix: float, dst_dir: Path) -> Path:
    """Write the LUT blended with identity at `mix` strength (0..1) into dst_dir; returns the file."""
    src = lut_catalog().get(name)
    if src is None:
        raise TimelineError(f"LUT «{name}» не найден в assets/luts")
    mix = _num(mix, 1.0, 0.0, 1.0)
    pct = int(round(mix * 100))
    dst = dst_dir / f"lut_{name}_{pct}.cube"
    if dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime:
        return dst
    size, rows, header = _parse_cube(src)
    n1 = size - 1
    out = [f'TITLE "{name} {pct}%"', *header]
    for i, (r, g, b) in enumerate(rows):
        ir, ig, ib = (i % size) / n1, ((i // size) % size) / n1, (i // (size * size)) / n1
        out.append(f"{ir + (r - ir) * mix:.6f} {ig + (g - ig) * mix:.6f} {ib + (b - ib) * mix:.6f}")
    dst_dir.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    tmp.replace(dst)
    return dst


def lut_preview(slug: str, media_id: str, at: float, lut: str, mix: float) -> dict[str, Any]:
    """Render one source frame with and without the LUT so the UI can wipe-compare the real result."""
    proj = load_project(slug)
    m = next((x for x in proj["media"] if x["id"] == media_id), None)
    if m is None or m["kind"] not in {"image", "video"}:
        raise TimelineError("Для LUT нужен клип с картинкой или видео")
    src = media_file_path(slug, m["file"])
    prev_dir = _project_dir(slug) / "media"
    cube = materialize_lut(lut, mix, _project_dir(slug) / "render")
    cube_rel = cube.resolve().relative_to(TL_ROOT.resolve()).as_posix()
    tag = secrets.token_hex(3)
    outs = {}
    for key, vf in (("before", "scale='min(960,iw)':-2"), ("after", f"scale='min(960,iw)':-2,format=rgb24,lut3d=file={cube_rel}:interp=tetrahedral")):
        dst = prev_dir / f"_lutprev_{media_id}_{key}.jpg"
        cmd = [_bin("ffmpeg"), "-y", "-v", "error"]
        if m["kind"] == "video":
            cmd += ["-ss", f"{_num(at, 0.0, 0.0, max(0.0, float(m.get('duration') or 0) - 0.05)):.3f}"]
        cmd += ["-i", str(src), "-frames:v", "1", "-vf", vf, "-q:v", "3", str(dst)]
        run = subprocess.run(cmd, cwd=str(TL_ROOT), capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=60)
        if run.returncode != 0 or not dst.is_file():
            raise TimelineError("ffmpeg не применил LUT: " + (run.stderr or "")[-300:])
        outs[key] = f"/work/timeline/{slug}/media/{dst.name}?t={tag}"
    return {"ok": True, **outs}


def clean_tags(raw: Any) -> list[str]:
    if isinstance(raw, str):
        raw = raw.split(",")
    out: list[str] = []
    for t in raw if isinstance(raw, list) else []:
        tag = " ".join(TAG_RE.sub(" ", str(t)).split()).lower()[:24]
        if tag and tag not in out:
            out.append(tag)
        if len(out) >= MAX_TAGS:
            break
    return out


def _sanitize_clip(raw: dict[str, Any], tracks: dict[str, str], media: dict[str, dict]) -> dict[str, Any] | None:
    cid = str(raw.get("id") or "")
    track = str(raw.get("track") or "")
    if not ID_RE.match(cid) or track not in tracks:
        return None
    kind = tracks[track]
    clip: dict[str, Any] = {"id": cid, "track": track}
    for name, (default, lo, hi) in CLIP_NUM.items():
        clip[name] = round(_num(raw.get(name), default, lo, hi), 4)
    for name in CLIP_BOOL:
        clip[name] = bool(raw.get(name))
    trans = str(raw.get("trans") or "none")
    clip["trans"] = trans if trans in TRANSITIONS else "none"
    clip["fit"] = "cover" if raw.get("fit") == "cover" else "contain"
    for name, default in (("color", "#ffffff"), ("box_color", "#000000")):
        val = str(raw.get(name) or default)
        clip[name] = val if COLOR_RE.match(val) else default
    clip["label"] = str(raw.get("label") or "")[:80]
    lut = str(raw.get("lut") or "")
    clip["lut"] = lut if kind == "video" and lut in lut_catalog() else ""
    if kind == "text":
        clip["media"] = None
        clip["text"] = str(raw.get("text") or "")[:2000]
        return clip
    mid = str(raw.get("media") or "")
    m = media.get(mid)
    if m is None:
        return None
    if kind == "audio" and m["kind"] not in {"audio", "video"}:
        return None
    if kind == "video" and m["kind"] not in {"image", "video"}:
        return None
    clip["media"] = mid
    clip["text"] = ""
    allowed = {"audio", "video"} if kind == "audio" else {"image", "video"}
    takes: list[str] = []
    for tid in raw.get("takes") or []:
        tid = str(tid)
        tm = media.get(tid)
        if tm is not None and tm["kind"] in allowed and tid not in takes:
            takes.append(tid)
        if len(takes) >= MAX_TAKES:
            break
    if takes:
        if mid not in takes:
            takes = [*takes[: MAX_TAKES - 1], mid]
        clip["takes"] = takes
    src_dur = float(m.get("duration") or 0.0)
    if m["kind"] in {"video", "audio"} and src_dur > 0:
        clip["in"] = round(min(clip["in"], max(0.0, src_dur - 0.04)), 4)
        max_dur = max(0.04, (src_dur - clip["in"]) / clip["speed"])
        clip["dur"] = round(min(clip["dur"], max_dur), 4)
    return clip


def sanitize_project(raw: dict[str, Any], slug: str) -> dict[str, Any]:
    """Normalize a project coming from the UI: clamp numbers, drop unknown fields and dangling refs."""
    if not isinstance(raw, dict):
        raise TimelineError("Проект должен быть JSON-объектом")
    proj = new_project(slug, str(raw.get("title") or slug))
    aspect = str(raw.get("aspect") or "16:9")
    proj["aspect"] = aspect if aspect in RESOLUTIONS else "16:9"
    res = str(raw.get("resolution") or "720")
    proj["resolution"] = res if res in {"720", "1080"} else "720"
    try:
        fps = int(raw.get("fps") or 30)
    except (TypeError, ValueError):
        fps = 30
    proj["fps"] = fps if fps in FPS_CHOICES else 30
    bg = str(raw.get("bg") or "#000000")
    proj["bg"] = bg if COLOR_RE.match(bg) else "#000000"

    media: list[dict[str, Any]] = []
    for m in (raw.get("media") or [])[:MAX_MEDIA]:
        if not isinstance(m, dict) or not ID_RE.match(str(m.get("id") or "")):
            continue
        f = str(m.get("file") or "")
        if not re.match(r"^media/[A-Za-z0-9_.-]{1,140}$", f):
            continue
        if not (_project_dir(slug) / f).is_file():
            continue
        kind = str(m.get("kind") or "")
        if kind not in {"image", "video", "audio", "model"}:
            continue
        entry = {
            "id": str(m["id"]),
            "kind": kind,
            "file": f,
            "name": str(m.get("name") or Path(f).name)[:140],
            "duration": round(_num(m.get("duration"), 0.0, 0.0, MAX_DURATION * 4), 4),
            "width": int(_num(m.get("width"), 0, 0, 16384)),
            "height": int(_num(m.get("height"), 0, 0, 16384)),
            "has_audio": bool(m.get("has_audio")),
            "alpha": bool(m.get("alpha")),
        }
        for opt in ("thumb", "wave", "source_model"):
            val = str(m.get(opt) or "")
            if val and re.match(r"^(media/[A-Za-z0-9_.-]{1,140}|models3d/[A-Za-z0-9_.-]{1,160})$", val):
                entry[opt] = val
        tags = clean_tags(m.get("tags"))
        if tags:
            entry["tags"] = tags
        media.append(entry)
    proj["media"] = media
    media_by_id = {m["id"]: m for m in media}

    tracks: list[dict[str, Any]] = []
    seen: set[str] = set()
    for t in (raw.get("tracks") or [])[:MAX_TRACKS]:
        if not isinstance(t, dict):
            continue
        tid = str(t.get("id") or "")
        kind = str(t.get("kind") or "")
        if not ID_RE.match(tid) or tid in seen or kind not in {"video", "audio", "text"}:
            continue
        seen.add(tid)
        tracks.append({
            "id": tid,
            "kind": kind,
            "name": str(t.get("name") or tid)[:40],
            "muted": bool(t.get("muted")),
            "hidden": bool(t.get("hidden")),
            "locked": bool(t.get("locked")),
            "volume": round(_num(t.get("volume"), 1.0, 0.0, 2.0), 3),
            "voice": bool(t.get("voice", tid == "A1")),
            "duck": bool(t.get("duck")),
        })
    if not tracks:
        tracks = [dict(t, muted=False, hidden=False, locked=False) for t in DEFAULT_TRACKS]
    for t in tracks:
        t.setdefault("volume", 1.0)
        t.setdefault("voice", t["id"] == "A1")
        t.setdefault("duck", False)
        if t["voice"]:
            t["duck"] = False
    proj["tracks"] = tracks
    duck = str(raw.get("duck_strength") or "medium")
    proj["duck_strength"] = duck if duck in DUCK_LEVELS else "medium"
    track_kinds = {t["id"]: t["kind"] for t in tracks}

    clips: list[dict[str, Any]] = []
    for c in (raw.get("clips") or [])[:MAX_CLIPS]:
        if isinstance(c, dict):
            clip = _sanitize_clip(c, track_kinds, media_by_id)
            if clip is not None:
                clips.append(clip)
    proj["clips"] = clips

    markers: list[dict[str, Any]] = []
    for mk in (raw.get("markers") or [])[:200]:
        if isinstance(mk, dict):
            markers.append({
                "t": round(_num(mk.get("t"), 0.0, 0.0, MAX_DURATION), 4),
                "label": str(mk.get("label") or "")[:60],
            })
    proj["markers"] = markers

    board: list[dict[str, Any]] = []
    seen_cards: set[str] = set()
    for card in (raw.get("storyboard") or [])[:MAX_CARDS]:
        if not isinstance(card, dict):
            continue
        cid = str(card.get("id") or "")
        if not ID_RE.match(cid) or cid in seen_cards:
            continue
        seen_cards.add(cid)
        mid = str(card.get("media") or "")
        mm = media_by_id.get(mid)
        trans = str(card.get("trans") or "none")
        board.append({
            "id": cid,
            "media": mid if mm is not None and mm["kind"] in {"image", "video"} else None,
            "title": str(card.get("title") or "")[:120],
            "text": str(card.get("text") or "")[:600],
            "voice": str(card.get("voice") or "")[:1200],
            "dur": round(_num(card.get("dur"), 3.0, 0.5, 60.0), 3),
            "trans": trans if trans in TRANSITIONS else "none",
        })
    proj["storyboard"] = board
    return proj


def list_projects() -> list[dict[str, Any]]:
    if not TL_ROOT.is_dir():
        return []
    out = []
    for d in sorted(TL_ROOT.iterdir()):
        p = d / "project.json"
        if d.is_dir() and SLUG_RE.match(d.name) and p.is_file():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            out.append({
                "slug": d.name,
                "title": str(data.get("title") or d.name),
                "clips": len(data.get("clips") or []),
                "updated_at": str(data.get("updated_at") or ""),
            })
    return out


def load_project(slug: str, *, create: bool = False) -> dict[str, Any]:
    p = _project_path(slug)
    if not p.is_file():
        if not create:
            raise TimelineError(f"Проект «{slug}» не найден")
        proj = new_project(slug)
        return save_project(slug, proj)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TimelineError(f"project.json повреждён: {exc}") from exc
    return sanitize_project(data, slug)


def save_project(slug: str, raw: dict[str, Any]) -> dict[str, Any]:
    proj = sanitize_project(raw, slug)
    proj["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    d = _project_dir(slug)
    (d / "media").mkdir(parents=True, exist_ok=True)
    tmp = d / "project.json.tmp"
    tmp.write_text(json.dumps(proj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(d / "project.json")
    return proj


def media_file_path(slug: str, rel: str) -> Path:
    """Resolve media/<file> inside a project; refuses traversal."""
    if not re.match(r"^media/[A-Za-z0-9_.-]{1,140}$", rel or ""):
        raise TimelineError("Неверный путь к медиа")
    base = (_project_dir(slug) / "media").resolve()
    p = (_project_dir(slug) / rel).resolve()
    if base not in p.parents:
        raise TimelineError("Неверный путь к медиа")
    return p


# ---------------------------------------------------------------- media import


def probe_media(path: Path) -> dict[str, Any]:
    proc = subprocess.run(
        [_bin("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
    )
    if proc.returncode != 0:
        raise TimelineError(f"Файл не читается ffprobe: {(proc.stderr or '')[-300:]}")
    data = json.loads(proc.stdout or "{}")
    info: dict[str, Any] = {"duration": 0.0, "width": 0, "height": 0, "has_audio": False, "has_video": False, "alpha": False}
    try:
        info["duration"] = float((data.get("format") or {}).get("duration") or 0.0)
    except (TypeError, ValueError):
        info["duration"] = 0.0
    for s in data.get("streams") or []:
        if s.get("codec_type") == "video" and not info["has_video"]:
            info["has_video"] = True
            info["width"] = int(s.get("width") or 0)
            info["height"] = int(s.get("height") or 0)
            tags = {str(k).lower(): v for k, v in (s.get("tags") or {}).items()}
            pix = str(s.get("pix_fmt") or "")
            info["alpha"] = pix.startswith(("yuva", "rgba", "bgra", "argb", "abgr")) or str(tags.get("alpha_mode") or "") == "1"
        elif s.get("codec_type") == "audio":
            info["has_audio"] = True
    return info


def _make_thumb(src: Path, dst: Path, *, at: float = 0.0) -> bool:
    cmd = [_bin("ffmpeg"), "-y", "-v", "error"]
    if at > 0:
        cmd += ["-ss", f"{at:.3f}"]
    cmd += ["-i", str(src), "-frames:v", "1", "-vf", "scale=320:-2", str(dst)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60)
    return proc.returncode == 0 and dst.is_file()


def _make_wave(src: Path, dst: Path) -> bool:
    cmd = [
        _bin("ffmpeg"), "-y", "-v", "error", "-i", str(src),
        "-filter_complex", "aformat=channel_layouts=mono,showwavespic=s=800x80:colors=#5eead4",
        "-frames:v", "1", str(dst),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    return proc.returncode == 0 and dst.is_file()


def _register_media(slug: str, path: Path, display_name: str, *, source_model: str = "") -> dict[str, Any]:
    proj = load_project(slug, create=True)
    if len(proj["media"]) >= MAX_MEDIA:
        raise TimelineError(f"В проекте уже {MAX_MEDIA} файлов — удали лишние")
    kind = media_kind_for(path.name)
    mid = "m_" + secrets.token_hex(5)
    entry: dict[str, Any] = {
        "id": mid, "kind": kind, "file": f"media/{path.name}", "name": display_name[:140],
        "duration": 0.0, "width": 0, "height": 0, "has_audio": False, "alpha": False,
    }
    if source_model:
        entry["source_model"] = source_model
    if kind in {"image", "video", "audio"}:
        info = probe_media(path)
        if kind in {"image", "video"} and (not info["has_video"] or info["width"] <= 0 or info["height"] <= 0):
            raise TimelineError(f"В файле {display_name} нет изображения (файл битый или это не картинка/видео)")
        if kind == "audio" and not info["has_audio"]:
            raise TimelineError(f"В файле {display_name} нет звука")
        entry.update(width=info["width"], height=info["height"], has_audio=info["has_audio"], alpha=info["alpha"])
        if kind != "image":
            entry["duration"] = round(info["duration"], 4)
            if entry["duration"] <= 0:
                raise TimelineError(f"Не удалось узнать длительность {display_name}")
        if kind in {"image", "video"}:
            thumb = path.with_name(path.stem + "_thumb.jpg")
            if _make_thumb(path, thumb, at=min(0.5, entry["duration"] / 2) if kind == "video" else 0.0):
                entry["thumb"] = f"media/{thumb.name}"
        if kind == "audio" or (kind == "video" and info["has_audio"]):
            wav = path.with_name(path.stem + "_wave.png")
            if _make_wave(path, wav):
                entry["wave"] = f"media/{wav.name}"
    proj["media"].append(entry)
    save_project(slug, proj)
    return entry


def import_media_bytes(slug: str, filename: str, raw: bytes) -> dict[str, Any]:
    if not raw:
        raise TimelineError("Пустой файл")
    if len(raw) > MAX_MEDIA_BYTES:
        raise TimelineError("Файл больше 1 ГБ")
    media_kind_for(filename)
    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix.lower()
    dst = d / f"{_safe_name(filename)}_{secrets.token_hex(3)}{ext}"
    dst.write_bytes(raw)
    try:
        return _register_media(slug, dst, Path(filename).name)
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise


# ---------------------------------------------------------------- local image/video fixes (no network)

FX_ASPECTS = {"16:9": (16, 9), "9:16": (9, 16), "1:1": (1, 1), "4:5": (4, 5)}
KIND_RU = {"image": "картинки", "video": "видео", "audio": "звук", "model": "3D"}
SMOOTH_MODES = {
    "fps60": ("Плавно 60 к/с", 1.0, 60),
    "slow2": ("Замедление ×2 плавно", 2.0, 0),
    "slow4": ("Замедление ×4 плавно", 4.0, 0),
}


CACHE_SKIP_KEYS = {"id", "file", "thumb", "wave", "kind", "name", "duration", "width", "height", "has_audio", "alpha", "tags"}


def _cache_hit(slug: str, key: str, progress: Callable[[float, str], None] | None = None) -> dict[str, Any] | None:
    """Serve a result from the content-addressed cache as a fresh media entry of this project."""
    found = result_cache.lookup(key)
    if found is None:
        return None
    path, man = found
    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"cached_{key[:10]}_{secrets.token_hex(3)}{path.suffix}"
    shutil.copyfile(path, dst)
    extra = {k: v for k, v in (man.get("extra") or {}).items() if k not in CACHE_SKIP_KEYS and not k.startswith("cache")}
    try:
        entry = _register_media(slug, dst, str(man.get("label") or "результат из кэша")[:140],
                                source_model=str(extra.get("source_model") or ""))
    except TimelineError:
        dst.unlink(missing_ok=True)
        return None
    entry.update(extra)
    entry["cache"] = "hit"
    entry["cache_key"] = key
    if progress:
        progress(0.99, "Взято из кэша — такой результат уже считался")
    return entry


def _cache_put(slug: str, key: str, op: str, entry: dict[str, Any], worker: str = "intel_local") -> dict[str, Any]:
    src = media_file_path(slug, entry["file"])
    extra = {k: v for k, v in entry.items() if k not in CACHE_SKIP_KEYS and not k.startswith("cache")}
    try:
        result_cache.store(key, src, op=op, label=entry["name"], worker=worker, extra=extra)
        entry["cache"] = "stored"
    except OSError as exc:
        entry["cache"] = "store_failed"
        entry["cache_note"] = str(exc)[:200]
    entry["cache_key"] = key
    return entry


def _media_entry(slug: str, media_id: str, kinds: set[str]) -> tuple[dict[str, Any], Path]:
    proj = load_project(slug)
    m = next((x for x in proj["media"] if x["id"] == str(media_id or "")), None)
    if m is None:
        raise TimelineError("Файл не найден в медиатеке")
    if m["kind"] not in kinds:
        raise TimelineError("Эта операция для: " + ", ".join(sorted(KIND_RU.get(k, k) for k in kinds)))
    return m, media_file_path(slug, m["file"])


def _read_image(path: Path) -> Any:
    import cv2
    import numpy as np

    img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise TimelineError("OpenCV не смог прочитать картинку")
    return img


def _save_fx_image(slug: str, img: Any, stem: str, label: str) -> dict[str, Any]:
    import cv2

    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{_safe_name(stem)[:40]}_{secrets.token_hex(3)}.png"
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise TimelineError("Не удалось записать PNG")
    dst.write_bytes(buf.tobytes())
    try:
        return _register_media(slug, dst, label)
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise


def fx_remove_object(slug: str, media_id: str, mask_png: bytes, *, fresh: bool = False) -> dict[str, Any]:
    """Erase the painted area with OpenCV inpainting (Telea). Good for small objects, wires, text, dust."""
    import hashlib

    import cv2
    import numpy as np

    m, src = _media_entry(slug, media_id, {"image"})
    key = result_cache.make_key("fx_remove", {"v": 1, "mask": hashlib.sha256(mask_png or b"").hexdigest()}, [src])
    if not fresh and (hit := _cache_hit(slug, key)):
        return hit
    img = _read_image(src)
    mask = cv2.imdecode(np.frombuffer(mask_png or b"", dtype=np.uint8), cv2.IMREAD_UNCHANGED)
    if mask is None:
        raise TimelineError("Маска не читается — закрась объект кистью ещё раз")
    if mask.ndim == 3:
        mask = mask[:, :, 3] if mask.shape[2] == 4 else cv2.cvtColor(mask, cv2.COLOR_BGR2GRAY)
    mask = cv2.resize(mask, (img.shape[1], img.shape[0]), interpolation=cv2.INTER_NEAREST)
    mask = (mask > 16).astype(np.uint8) * 255
    area = float(mask.mean() / 255.0)
    if area < 0.0005:
        raise TimelineError("Ничего не закрашено — проведи кистью по объекту")
    if area > 0.35:
        raise TimelineError("Закрашено больше трети кадра — локальная ретушь так не справится, отметь меньше")
    mask = cv2.dilate(mask, np.ones((5, 5), np.uint8), iterations=2)
    radius = max(3, int(round(min(img.shape[:2]) * 0.012)))
    out = cv2.inpaint(img, mask, radius, cv2.INPAINT_TELEA)
    entry = _save_fx_image(slug, out, Path(m["file"]).stem + "_clean", f"{m['name'][:60]} · без объекта")
    entry["fx_area"] = round(area, 4)
    return _cache_put(slug, key, "fx_remove", entry)


def fx_outpaint(slug: str, media_id: str, aspect: str, *, fresh: bool = False) -> dict[str, Any]:
    """Extend the picture to a new aspect without cropping: mirrored continuation, blurred and feathered."""
    import cv2
    import numpy as np

    if aspect not in FX_ASPECTS:
        raise TimelineError("Формат: 16:9, 9:16, 1:1 или 4:5")
    m, src = _media_entry(slug, media_id, {"image"})
    key = result_cache.make_key("fx_outpaint", {"v": 1, "aspect": aspect}, [src])
    if not fresh and (hit := _cache_hit(slug, key)):
        return hit
    img = _read_image(src)
    h, w = img.shape[:2]
    aw, ah = FX_ASPECTS[aspect]
    if abs(w / h - aw / ah) < 0.01:
        raise TimelineError(f"Картинка уже в формате {aspect}")
    if w / h > aw / ah:
        nw, nh = w, int(round(w * ah / aw))
    else:
        nw, nh = int(round(h * aw / ah)), h
    if nw * nh > 40_000_000:
        raise TimelineError("Слишком большая картинка для дорисовки (больше 40 Мп)")
    top, left = (nh - h) // 2, (nw - w) // 2
    padded = np.pad(img, ((top, nh - h - top), (left, nw - w - left), (0, 0)), mode="symmetric")
    k = max(31, int(max(nw, nh) * 0.06) | 1)
    blurred = cv2.GaussianBlur(padded, (k, k), 0)
    feather = max(8, int(min(w, h) * 0.04))
    alpha = np.zeros((nh, nw), np.float32)
    alpha[top:top + h, left:left + w] = 1.0
    alpha = cv2.GaussianBlur(alpha, (feather * 2 + 1, feather * 2 + 1), 0)
    alpha[top + feather:top + h - feather, left + feather:left + w - feather] = 1.0
    yy, xx = np.mgrid[0:nh, 0:nw].astype(np.float32)
    dy = np.clip(np.maximum(top - yy, yy - (top + h)) / max(1, top, nh - h - top), 0, 1)
    dx = np.clip(np.maximum(left - xx, xx - (left + w)) / max(1, left, nw - w - left), 0, 1)
    shade = 1.0 - 0.35 * np.maximum(dx, dy)
    border = blurred.astype(np.float32) * shade[..., None]
    out = padded.astype(np.float32) * alpha[..., None] + border * (1.0 - alpha[..., None])
    label = f"{m['name'][:60]} · края до {aspect}"
    entry = _save_fx_image(slug, np.clip(out, 0, 255).astype(np.uint8), Path(m["file"]).stem + f"_ext{aw}x{ah}", label)
    return _cache_put(slug, key, "fx_outpaint", entry)


def fx_upscale(slug: str, media_id: str, *, fresh: bool = False) -> dict[str, Any]:
    from upscale_images import ImageUpscaleError, upscale_image

    m, src = _media_entry(slug, media_id, {"image"})
    w, h = int(m.get("width") or 0), int(m.get("height") or 0)
    if w <= 0 or h <= 0:
        raise TimelineError("Неизвестен размер картинки")
    k = min(2.0, 3840 / max(w, h))
    if k < 1.2:
        raise TimelineError(f"Картинка уже {w}×{h} — больше 4K не увеличиваю")
    tw, th = _even(w * k), _even(h * k)
    key = result_cache.make_key("fx_upscale", {"v": 1, "w": tw, "h": th}, [src])
    if not fresh and (hit := _cache_hit(slug, key)):
        return hit
    try:
        res = upscale_image(src, target_w=tw, target_h=th, cache_dir=_project_dir(slug) / "render" / "upscale")
    except ImageUpscaleError as exc:
        raise TimelineError(f"Увеличение не получилось: {exc}") from exc
    d = _project_dir(slug) / "media"
    dst = d / f"{_safe_name(Path(m['file']).stem)[:40]}_x2_{secrets.token_hex(3)}.png"
    shutil.copyfile(res.path, dst)
    method = "Real-ESRGAN" if "realesrgan" in res.method else "Lanczos"
    try:
        entry = _register_media(slug, dst, f"{m['name'][:60]} · {tw}×{th} ({method})")
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise
    entry["fx_method"] = res.method
    if res.fallback_reason:
        entry["fx_note"] = res.fallback_reason[:200]
        return entry
    return _cache_put(slug, key, "fx_upscale", entry)


def fx_depth_parallax(slug: str, media_id: str, progress: Callable[[float, str], None] | None = None,
                      *, seconds: Any = 5, fresh: bool = False) -> dict[str, Any]:
    """2.5D parallax clip (16:9) from one picture: local Depth Anything V2 depth map + ffmpeg displace, on the CPU.

    The ~95 MB ONNX model is downloaded once from Hugging Face; in «Локально» mode only a cached model is used.
    """
    import depth_map
    import nexus_depth_parallax

    m, src = _media_entry(slug, media_id, {"image"})
    secs = round(_num(seconds, 5.0, 2.0, 12.0), 1)
    key = result_cache.make_key("fx_depth_parallax", {"v": 1, "seconds": secs}, [src])
    if not fresh and (hit := _cache_hit(slug, key, progress)):
        return hit
    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    stem = f"{_safe_name(Path(m['file']).stem)[:40]}_parallax_{secrets.token_hex(3)}"
    dst = d / f"{stem}.mp4"
    depth_png = d / f"{stem}_depth.png"
    t0 = time.time()
    with heavy_section(progress):
        if progress:
            progress(0.1, "Строю карту глубины (Depth Anything V2, на этом компьютере)…")
        try:
            depth_map.estimate_depth(src, depth_png, allow_download=power_mode.get_mode() != "local")
        except depth_map.DepthMapError as exc:
            raise TimelineError(f"Карта глубины не построена: {exc}. Модель скачивается один раз (~95 МБ) "
                                "в режиме «Бесплатно», дальше работает без интернета") from exc
        _check_cancel()
        if progress:
            progress(0.45, f"Собираю параллакс {secs:g} с (ffmpeg displace)…")
        try:
            nexus_depth_parallax.main(["--plate", str(src), "--depth", str(depth_png), "--out", str(dst),
                                       "--seconds", f"{secs:g}"])
        except SystemExit as exc:
            dst.unlink(missing_ok=True)
            raise TimelineError(f"Параллакс не собран: {exc}") from exc
        finally:
            depth_png.unlink(missing_ok=True)
    try:
        entry = _register_media(slug, dst, f"{m['name'][:60]} · параллакс по глубине", source_model="Depth Anything V2 Small")
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise
    entry["fx_method"] = f"Depth Anything V2 + ffmpeg displace · этот компьютер · {time.time() - t0:.1f} с"
    entry["where"] = "local"
    return _cache_put(slug, key, "fx_depth_parallax", entry)


def fx_smooth(slug: str, media_id: str, mode: str, progress: Callable[[float, str], None] | None = None,
              *, fresh: bool = False) -> dict[str, Any]:
    """Motion-interpolate a video (ffmpeg minterpolate, motion-compensated): smoother fps or smooth slow motion."""
    if mode not in SMOOTH_MODES:
        raise TimelineError("Режим: fps60, slow2 или slow4")
    m, src = _media_entry(slug, media_id, {"video"})
    label, slow, target = SMOOTH_MODES[mode]
    proj = load_project(slug)
    fps = int(target or proj["fps"])
    key = result_cache.make_key("fx_smooth", {"v": 1, "mode": mode, "fps": fps}, [src])
    if not fresh and (hit := _cache_hit(slug, key, progress)):
        return hit
    dur = float(m.get("duration") or 0.0)
    out_len = dur * slow
    if out_len <= 0 or out_len > 120:
        raise TimelineError("Для плавности бери видео, которое после обработки будет не длиннее 2 минут")
    d = _project_dir(slug) / "media"
    dst = d / f"{_safe_name(Path(m['file']).stem)[:40]}_{mode}_{secrets.token_hex(3)}.mp4"
    tmp = dst.with_suffix(".part.mp4")
    vf = "tpad=stop_mode=clone:stop_duration=0.5," + (f"setpts={slow:.3f}*PTS," if slow != 1.0 else "") + \
        f"minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1,format=yuv420p"
    prof = power_mode.light_profile()
    cmd = [_bin("ffmpeg"), "-y", "-hide_banner", "-v", "error", "-progress", "pipe:1", "-nostats",
           "-i", str(src), "-vf", vf, "-t", f"{out_len:.4f}", "-an", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast"]
    if int(prof["ffmpeg_threads"]) > 0:
        cmd += ["-threads", str(prof["ffmpeg_threads"])]
    cmd.append(str(tmp))
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    _track_proc(proc)
    err: list[str] = []
    th = threading.Thread(target=lambda: err.extend(proc.stderr or []), daemon=True)
    th.start()
    try:
        assert proc.stdout is not None
        for line in proc.stdout:
            if line.startswith("out_time_us="):
                try:
                    done = int(line.split("=", 1)[1]) / 1_000_000.0
                except ValueError:
                    continue
                if progress:
                    progress(min(0.98, done / out_len), f"{label}: {done:.1f} из {out_len:.1f} с")
        proc.wait()
        _check_cancel()
    except JobCancelled:
        _kill_tree(proc.pid)
        proc.wait(timeout=10)
        tmp.unlink(missing_ok=True)
        raise
    finally:
        th.join(timeout=5)
        if proc.stdout:
            proc.stdout.close()
        if proc.stderr:
            proc.stderr.close()
    if proc.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        raise TimelineError("ffmpeg не сделал плавность: " + "".join(err)[-400:])
    tmp.replace(dst)
    try:
        entry = _register_media(slug, dst, f"{m['name'][:60]} · {label.lower()}")
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise
    return _cache_put(slug, key, "fx_smooth", entry)


_REMBG: dict[str, Any] = {}


def rembg_available() -> bool:
    import importlib.util

    return importlib.util.find_spec("rembg") is not None


def fx_remove_bg(slug: str, media_id: str, *, fresh: bool = False) -> dict[str, Any]:
    """Cut the subject out on this computer (rembg isnet-general-use, ONNX on CPU) -> PNG with alpha."""
    if not rembg_available():
        raise TimelineError("Для удаления фона на этом компьютере нужен пакет rembg: pip install rembg")
    m, src = _media_entry(slug, media_id, {"image"})
    key = result_cache.make_key("fx_remove_bg", {"v": 1, "model": "isnet-general-use"}, [src])
    if not fresh and (hit := _cache_hit(slug, key)):
        return hit
    from PIL import Image
    from rembg import new_session, remove

    if "session" not in _REMBG:
        _REMBG["session"] = new_session("isnet-general-use")
    with Image.open(src) as im:
        out = remove(im.convert("RGBA"), session=_REMBG["session"])
    d = _project_dir(slug) / "media"
    dst = d / f"{_safe_name(Path(m['file']).stem)[:40]}_nobg_{secrets.token_hex(3)}.png"
    out.save(dst, format="PNG")
    try:
        entry = _register_media(slug, dst, f"{m['name'][:60]} · без фона")
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise
    entry["fx_method"] = "rembg (этот компьютер)"
    return _cache_put(slug, key, "fx_remove_bg", entry)


_QSV: dict[str, Any] = {}


def qsv_available() -> bool:
    """Intel Quick Sync H.264 really encodes on this machine (a 5-frame test, cached per process)."""
    if "ok" not in _QSV:
        try:
            run = subprocess.run(
                [_bin("ffmpeg"), "-hide_banner", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=320x240:r=30",
                 "-frames:v", "5", "-c:v", "h264_qsv", "-f", "null", "-"],
                capture_output=True, text=True, timeout=30,
            )
            _QSV["ok"] = run.returncode == 0
            _QSV["error"] = (run.stderr or "")[-200:]
        except (OSError, subprocess.TimeoutExpired) as exc:
            _QSV["ok"] = False
            _QSV["error"] = str(exc)[:200]
    return bool(_QSV["ok"])


def workers_status() -> dict[str, Any]:
    """Where heavy work can run right now: this computer, the GPU worker, paid APIs."""
    import worker_mesh

    sysinfo = system_stats()
    mode = power_mode.get_mode()
    return {
        "mode": mode,
        "local": {
            "state": "READY",
            "cpu_percent": sysinfo.get("cpu_percent"),
            "ram_percent": sysinfo.get("ram_percent"),
            "quicksync": qsv_available(),
            "rembg": rembg_available(),
            "light": power_mode.light_profile(mode)["light"],
        },
        "worker": worker_mesh.probe_ready() if mode != "local" else {"state": "LOCAL_MODE", "reason": "режим «Локально»", "url": worker_mesh.worker_url()},
        "paid": {"state": "CONFIRM" if mode == "paid_confirm" else "LOCKED"},
    }


GPU_TASK_RU = {"remove-bg": "Удаление фона", "upscale": "Увеличение", "image-to-3d": "Фото → 3D", "gen-video": "Оживить фото (ИИ-видео)"}
GPU_OUT = {"remove-bg": (".png", "image"), "upscale": (".png", "image"), "image-to-3d": (".glb", "model"), "gen-video": (".mp4", "video")}


def parse_gen_video_profile(params: dict[str, Any] | None) -> tuple[str, str]:
    """Return (profile, model) for studio gen-video. Unknown values refuse."""
    profile = str((params or {}).get("profile") or "draft").strip().lower()
    if profile not in ("draft", "cinema"):
        raise TimelineError("profile: draft или cinema")
    model = str((params or {}).get("model") or "ltx").strip().lower()
    if model not in ("ltx", "svd"):
        raise TimelineError("model: ltx или svd")
    return profile, model


def refuse_cinema_gen_video(still: Path | None, *, model: str = "ltx",
                            params: dict[str, Any] | None = None) -> None:
    """Refuse cinema gen-video before any worker call. LTX/SVD on this worker are draft sizes."""
    import cinema_preflight
    import still_brief_gate

    reasons: list[str] = []
    if still is not None:
        try:
            brief = still_brief_gate.check_still(still)
        except still_brief_gate.StillBriefError as exc:
            raise TimelineError(f"кино отменено до счёта: {exc}") from exc
        if not brief["ok"]:
            reasons.extend(str(r) for r in brief["reasons"])
    out_w, out_h = cinema_preflight.DRAFT_SIZES[model]
    kw: dict[str, Any] = {}
    raw = params or {}
    if any(raw.get(k) is not None for k in ("hourly", "hours", "budget")):
        try:
            kw = {
                "hourly_usd": float(raw["hourly"]),
                "hours": float(raw["hours"]),
                "budget_usd": float(raw["budget"]),
            }
        except (KeyError, TypeError, ValueError) as exc:
            raise TimelineError("кино отменено до счёта: оценка цены требует hourly, hours и budget вместе") from exc
    try:
        report = cinema_preflight.preflight(
            profile="cinema", model=model, width=int(out_w), height=int(out_h), **kw,
        )
    except cinema_preflight.CinemaPreflightError as exc:
        raise TimelineError(f"кино отменено до счёта: {exc}") from exc
    reasons.extend(str(r) for r in report["reasons"])
    if reasons:
        raise TimelineError("кино отменено до счёта: " + "; ".join(reasons))


def assert_clip_identity(still: Path, clip: Path) -> dict[str, Any]:
    """Refuse a gen-video clip whose first frame does not match the source still."""
    import clip_identity_gate

    try:
        report = clip_identity_gate.gate_clip(still, clip)
    except clip_identity_gate.IdentityGateError as exc:
        raise TimelineError(f"клип отклонён: первый кадр не проверен: {exc}") from exc
    if not report["ok"]:
        raise TimelineError("клип отклонён: " + "; ".join(str(r) for r in report["reasons"]))
    return report


def fx_gpu(slug: str, media_id: str, task: str, *, route: str = "auto", params: dict[str, Any] | None = None,
           progress: Callable[[float, str], None] | None = None, fresh: bool = False) -> dict[str, Any]:
    """Run a heavy image task on the GPU worker when it is ready; otherwise fall back to the local path or refuse honestly."""
    import worker_mesh

    if task not in GPU_TASK_RU:
        raise TimelineError("Неизвестная задача для GPU-воркера")
    label = GPU_TASK_RU[task]
    m, src = _media_entry(slug, media_id, {"image"})
    clean: dict[str, Any] = {}
    if task == "upscale":
        clean["scale"] = "4" if str((params or {}).get("scale")) == "4" else "2"
    if task == "gen-video":
        clean["frames"] = (int(_num((params or {}).get("frames"), 49, 9, 121)) - 1) // 8 * 8 + 1
        clean["fps"] = 24
        profile, model = parse_gen_video_profile(params)
        clean["profile"] = profile
        if (params or {}).get("model"):
            clean["model"] = model
        prompt = " ".join(str((params or {}).get("prompt") or "").split())[:400]
        if prompt:
            clean["prompt"] = prompt
        if profile == "cinema":
            refuse_cinema_gen_video(src, model=model, params=params)
    local_fns = {"upscale": lambda: fx_upscale(slug, media_id, fresh=fresh), "remove-bg": lambda: fx_remove_bg(slug, media_id, fresh=fresh)}

    def _local(reason: str) -> dict[str, Any]:
        fn = local_fns.get(task)
        if fn is None:
            raise TimelineError(f"«{label}» делается только на GPU-воркере. {reason}")
        with heavy_section(progress):
            if progress:
                progress(0.15, reason)
            entry = fn()
        entry["where"] = "local"
        entry["route_note"] = reason
        return entry

    try:
        decision = worker_mesh.choose(task, route)
    except worker_mesh.SoftRefuse as exc:
        raise TimelineError(str(exc)) from exc
    if decision["where"] == "local":
        return _local(decision["reason"])
    key = result_cache.make_key(f"gpu_{task}", {"v": 3, **clean}, [src])
    if not fresh and (hit := _cache_hit(slug, key, progress)):
        hit["where"] = "worker"
        if task == "gen-video":
            clip = media_file_path(slug, hit["file"])
            try:
                ident = assert_clip_identity(src, clip)
            except TimelineError:
                remove_media(slug, hit["id"])
                raise
            hit["identity_mae"] = ident["mae"]
            hit["identity_sharpness_ratio"] = ident["sharpness_ratio"]
        return hit
    gpu = (decision.get("ready") or {}).get("gpu") or "без видеокарты (CPU)"
    if progress:
        progress(0.1, f"{label}: отправляю на воркер ({gpu})…")
    t0 = time.time()
    try:
        data, headers = worker_mesh.run_task(task, src.read_bytes(), {k: str(v) for k, v in clean.items()})
    except worker_mesh.SoftRefuse as exc:
        if route == "auto" and task in local_fns:
            return _local(f"{exc} — посчитал на этом компьютере")
        raise TimelineError(str(exc)) from exc
    _check_cancel()
    ext, kind = GPU_OUT[task]
    if kind == "model" and data[:4] != b"glTF":
        raise TimelineError("Воркер вернул не GLB-модель")
    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    suffix = {"remove-bg": "nobg", "upscale": f"x{clean.get('scale', '2')}", "image-to-3d": "3d", "gen-video": "ai"}[task]
    dst = d / f"{_safe_name(Path(m['file']).stem)[:40]}_{suffix}_gpu_{secrets.token_hex(3)}{ext}"
    dst.write_bytes(data)
    ident: dict[str, Any] | None = None
    if task == "gen-video":
        try:
            ident = assert_clip_identity(src, dst)
        except TimelineError:
            dst.unlink(missing_ok=True)
            raise
    try:
        entry = _register_media(slug, dst, f"{m['name'][:60]} · {label.lower()} (воркер)")
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise
    secs = headers.get("X-Worker-Seconds") or f"{time.time() - t0:.1f}"
    used = headers.get("X-Worker-Model") or ""
    entry["fx_method"] = f"воркер · {gpu} · {used + ' · ' if used else ''}{secs} с"
    entry["where"] = "worker"
    if ident is not None:
        entry["identity_mae"] = ident["mae"]
        entry["identity_sharpness_ratio"] = ident["sharpness_ratio"]
    return _cache_put(slug, key, f"gpu_{task}", entry, worker="free_net")


GEN2D_SIZES = {"16:9": (1024, 576), "9:16": (576, 1024), "1:1": (768, 768)}
GEN2D_ROUTES = ("auto", "worker", "space")


def gen_image(slug: str, prompt: str, *, aspect: str = "16:9", seed: int = 0, route: str = "auto",
              progress: Callable[[float, str], None] | None = None, fresh: bool = False) -> dict[str, Any]:
    """Text to picture: the user's GPU worker (FLUX.1-schnell with HF_TOKEN, else SDXL-Turbo), else the free FLUX.1-schnell Space.

    There is no local generator on an Intel laptop, so «Локально» refuses instead of faking a picture.
    """
    import worker_mesh
    from PIL import Image

    prompt = " ".join(str(prompt or "").split())
    if not 3 <= len(prompt) <= 1000:
        raise TimelineError("Опиши картинку: от 3 до 1000 символов (лучше по-английски)")
    if aspect not in GEN2D_SIZES:
        raise TimelineError("Формат картинки: 16:9, 9:16 или 1:1")
    route = route if route in GEN2D_ROUTES else "auto"
    seed = int(_num(seed, 0, 0, 2**31 - 1))
    w, h = GEN2D_SIZES[aspect]
    if power_mode.get_mode() == "local":
        raise TimelineError("Картинка по тексту считается в сети (GPU-воркер или Hugging Face Space). "
                            "Включён режим «Локально» — переключи на «Бесплатно»")
    load_project(slug)
    engine, why_space = "space", ""
    if route in {"auto", "worker"}:
        ready = worker_mesh.probe_ready()
        task_state = str((ready.get("tasks") or {}).get("gen-2d") or "")
        if ready["state"] == "READY" and task_state == "ok":
            engine = "worker"
        else:
            why_space = ready.get("reason") or (f"на воркере: {task_state}" if task_state else ready["state"])
            if route == "worker":
                raise TimelineError(f"GPU-воркер не готов: {why_space}")
    model = "GPU-воркер" if engine == "worker" else worker_mesh.SPACE_MODEL
    key = result_cache.make_key("gen_2d", {"v": 2, "prompt": prompt, "aspect": aspect, "seed": seed, "model": model})
    if not fresh and (hit := _cache_hit(slug, key, progress)):
        hit["where"] = engine
        return hit
    t0 = time.time()
    if engine == "worker":
        gpu = (ready.get("gpu") or "GPU")
        if progress:
            progress(0.1, f"Картинка по тексту: рисую на воркере ({gpu})…")
        try:
            data, headers = worker_mesh.run_task("gen-2d", json.dumps({"prompt": prompt}).encode("utf-8"),
                                                 {"aspect": aspect, "seed": str(seed), "steps": "4"}, ctype="application/json")
        except worker_mesh.SoftRefuse as exc:
            raise TimelineError(str(exc)) from exc
        model = headers.get("X-Worker-Model") or "модель не указана воркером"
        method = f"воркер · {gpu} · {model} · {headers.get('X-Worker-Seconds') or f'{time.time() - t0:.1f}'} с"
    else:
        if progress:
            note = f"GPU-воркер не готов ({why_space}) — " if why_space else ""
            progress(0.1, f"{note}рисую на Hugging Face Space {model} (бесплатная общая очередь)…")
        try:
            data = worker_mesh.space_gen_2d(prompt, w, h, seed)
        except worker_mesh.SoftRefuse as exc:
            raise TimelineError(str(exc)) from exc
        method = f"Hugging Face Space · {model} · {time.time() - t0:.1f} с"
    _check_cancel()
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:
        raise TimelineError(f"Генератор вернул не картинку: {exc}") from exc
    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"gen_{_safe_name(prompt)[:32]}_{secrets.token_hex(3)}.png"
    img.convert("RGB").save(dst, format="PNG")
    try:
        entry = _register_media(slug, dst, f"ИИ-картинка: {prompt[:80]}", source_model=model)
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise
    entry["fx_method"] = method
    entry["where"] = engine
    if why_space and engine == "space":
        entry["route_note"] = f"GPU-воркер не готов ({why_space}) — нарисовал Hugging Face Space"
    return _cache_put(slug, key, "gen_2d", entry, worker="free_net")


def import_media_stream(slug: str, filename: str, stream: Any, length: int) -> dict[str, Any]:
    """Stream an upload straight to disk (videos can be large)."""
    if length <= 0:
        raise TimelineError("Пустой файл")
    if length > MAX_MEDIA_BYTES:
        raise TimelineError("Файл больше 1 ГБ")
    media_kind_for(filename)
    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    ext = Path(filename).suffix.lower()
    dst = d / f"{_safe_name(filename)}_{secrets.token_hex(3)}{ext}"
    left = length
    with dst.open("wb") as fh:
        while left > 0:
            chunk = stream.read(min(1024 * 1024, left))
            if not chunk:
                break
            fh.write(chunk)
            left -= len(chunk)
    if left > 0:
        dst.unlink(missing_ok=True)
        raise TimelineError("Загрузка оборвалась — файл пришёл не целиком")
    try:
        return _register_media(slug, dst, Path(filename).name)
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise


def import_media_path(slug: str, rel_path: str) -> dict[str, Any]:
    """Copy an existing repo file (public/, out/, work/) into the project media bin."""
    raw = str(rel_path or "").replace("\\", "/").strip()
    if raw.startswith("/"):
        raw = raw.lstrip("/")
    if raw.startswith("video/"):
        raw = "out/" + raw[len("video/"):]
    if not re.match(r"^(public|out|work)/[A-Za-z0-9_./-]{1,240}$", raw) or ".." in raw.split("/"):
        raise TimelineError("Можно брать файлы только из public/, out/ или work/")
    src = ROOT / raw
    if not src.is_file():
        raise TimelineError(f"Файл не найден: {raw}")
    media_kind_for(src.name)
    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{_safe_name(src.name)}_{secrets.token_hex(3)}{src.suffix.lower()}"
    shutil.copyfile(src, dst)
    try:
        return _register_media(slug, dst, src.name)
    except TimelineError:
        dst.unlink(missing_ok=True)
        raise


def remove_media(slug: str, media_id: str) -> dict[str, Any]:
    proj = load_project(slug)
    m = next((x for x in proj["media"] if x["id"] == media_id), None)
    if m is None:
        raise TimelineError("Файл не найден в медиатеке")
    used = [c for c in proj["clips"] if c.get("media") == media_id]
    if used:
        raise TimelineError(f"Файл стоит на таймлайне ({len(used)} клип.) — сначала удали клипы")
    in_takes = [c for c in proj["clips"] if media_id in (c.get("takes") or [])]
    if in_takes:
        raise TimelineError(f"Файл лежит в версиях клипа ({len(in_takes)} шт.) — сначала убери его из версий")
    on_board = [c for c in proj.get("storyboard") or [] if c.get("media") == media_id]
    if on_board:
        raise TimelineError(f"Файл стоит в раскадровке ({len(on_board)} карт.) — сначала убери его с карточек")
    for key in ("file", "thumb", "wave"):
        if m.get(key) and str(m[key]).startswith("media/"):
            media_file_path(slug, m[key]).unlink(missing_ok=True)
    proj["media"] = [x for x in proj["media"] if x["id"] != media_id]
    return save_project(slug, proj)


# ---------------------------------------------------------------- voice-over (local Silero)


def tts_to_media(slug: str, text: str, voice: str = "xenia", *, fresh: bool = False) -> dict[str, Any]:
    text = " ".join(str(text or "").split())
    if len(text) < 2:
        raise TimelineError("Напиши текст для озвучки")
    if len(text) > 2000:
        raise TimelineError("Текст длиннее 2000 символов — раздели на части")
    voice = str(voice or "xenia").strip().lower()
    if voice not in RU_VOICES:
        raise TimelineError("Голос: " + ", ".join(RU_VOICES))
    key = result_cache.make_key("tts_silero", {"v": 1, "text": text, "voice": voice, "rate": "95%"})
    if not fresh and (hit := _cache_hit(slug, key)):
        return hit
    import numpy as np

    import build_deck as bd
    import plan_deck as pd

    vs = bd.VoiceSynth("95%")
    audio = bd.postprocess_voice(vs.synth(voice, text, pd.voice_ssml(text, rate="95%")))
    pcm = (np.clip(np.asarray(audio, dtype=np.float32), -1.0, 1.0) * 32767.0).astype("<i2")
    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"voice_{voice}_{secrets.token_hex(3)}.wav"
    with wave.open(str(dst), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(int(bd.SR))
        w.writeframes(pcm.tobytes())
    short = text if len(text) <= 40 else text[:38] + "…"
    entry = _register_media(slug, dst, f"Озвучка ({voice}): {short}")
    entry["text"] = text
    return _cache_put(slug, key, "tts_silero", entry)


# ---------------------------------------------------------------- 3D model -> video clip (Blender)


_TURNTABLE_SCRIPT = r"""
import bpy, json, math, sys
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
MODEL = argv[0]; OUT = argv[1]; SECONDS = float(argv[2]); FPS = int(argv[3])
W = int(argv[4]); H = int(argv[5]); MODE = argv[6]; YAW = float(argv[7]); TRANSPARENT = argv[8] == "1"
SAMPLES = int(argv[9]) if len(argv) > 9 else 16
SCENE = json.loads(argv[10]) if len(argv) > 10 else {}

def _lin(hexcol, default):
    try:
        h = hexcol.lstrip("#")
        rgb = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
    except (AttributeError, ValueError):
        return default
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb) + (1.0,)

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS
sc.render.resolution_x = W
sc.render.resolution_y = H
sc.render.resolution_percentage = 100
sc.frame_start = 1
sc.frame_end = max(1, int(round(SECONDS * FPS)))
_avail = [e.identifier for e in sc.render.bl_rna.properties["engine"].enum_items]
sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in _avail else "BLENDER_EEVEE"
sc.render.film_transparent = TRANSPARENT
if hasattr(sc, "eevee") and hasattr(sc.eevee, "taa_render_samples"):
    sc.eevee.taa_render_samples = SAMPLES
if hasattr(sc.render.image_settings, "media_type"):
    sc.render.image_settings.media_type = "IMAGE"
sc.render.image_settings.file_format = "PNG"
sc.render.image_settings.color_mode = "RGBA" if TRANSPARENT else "RGB"
sc.render.filepath = OUT
world = bpy.data.worlds.new("W")
sc.world = world
world.use_nodes = True
BG = _lin(SCENE.get("bg"), (0.015, 0.022, 0.05, 1.0))
world.node_tree.nodes["Background"].inputs[0].default_value = BG
world.node_tree.nodes["Background"].inputs[1].default_value = 1.0

if not TRANSPARENT and SCENE.get("floor", True):
    bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
    floor = bpy.context.active_object
    fm = bpy.data.materials.new("Floor"); fm.use_nodes = True
    fm.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = _lin(SCENE.get("floor_color"), (0.03, 0.04, 0.09, 1.0))
    floor.data.materials.append(fm)

def light(name, typ, loc, energy, rot, color=(1.0, 1.0, 1.0)):
    ld = bpy.data.lights.new(name, typ)
    ld.energy = energy
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    ob.rotation_euler = rot
    sc.collection.objects.link(ob)

POWER = float(SCENE.get("light_power", 1.0))
KEY_AZ = float(SCENE.get("light_az", 30.0)); KEY_EL = float(SCENE.get("light_el", 40.0))
KEY_COL = _lin(SCENE.get("light_color"), (1.0, 1.0, 1.0, 1.0))[:3]
light("Key", "SUN", (2.0, -3.0, 5.0), 3.0 * POWER, (math.radians(90.0 - KEY_EL), 0, math.radians(KEY_AZ)), KEY_COL)
light("Fill", "SUN", (-3.0, -2.0, 3.0), 1.2 * POWER, (math.radians(60), 0, math.radians(KEY_AZ - 70.0)))
light("Rim", "SUN", (0.0, 4.0, 4.0), 2.0 * POWER, (math.radians(-55), 0, math.radians(KEY_AZ - 30.0)))

before = set(bpy.data.objects)
if MODEL.lower().endswith(".vrm"):
    try:
        bpy.ops.import_scene.vrm(filepath=MODEL)
    except Exception:
        bpy.ops.import_scene.gltf(filepath=MODEL)
else:
    bpy.ops.import_scene.gltf(filepath=MODEL)
objs = [o for o in bpy.data.objects if o not in before]
bpy.context.view_layer.update()
mins = Vector((1e9, 1e9, 1e9)); maxs = Vector((-1e9, -1e9, -1e9))
for o in objs:
    if o.type != "MESH":
        continue
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        mins.x = min(mins.x, w.x); mins.y = min(mins.y, w.y); mins.z = min(mins.z, w.z)
        maxs.x = max(maxs.x, w.x); maxs.y = max(maxs.y, w.y); maxs.z = max(maxs.z, w.z)
size = max(maxs.x - mins.x, maxs.y - mins.y, maxs.z - mins.z, 0.01)
fit = 1.7 / size
cx = 0.5 * (mins.x + maxs.x); cy = 0.5 * (mins.y + maxs.y)
pivot = bpy.data.objects.new("Pivot", None)
sc.collection.objects.link(pivot)
for o in [o for o in objs if o.parent not in objs]:
    o.parent = pivot
    o.scale = (o.scale.x * fit, o.scale.y * fit, o.scale.z * fit)
    o.location = ((o.location.x - cx) * fit, (o.location.y - cy) * fit, (o.location.z - mins.z) * fit)
pivot.rotation_euler = (0.0, 0.0, math.radians(YAW))
pivot.keyframe_insert(data_path="rotation_euler", frame=1)
if MODE == "spin":
    pivot.rotation_euler = (0.0, 0.0, math.radians(YAW + 360.0))
    pivot.keyframe_insert(data_path="rotation_euler", frame=sc.frame_end + 1)
elif MODE == "sway":
    for fr, d in ((1, -20), (sc.frame_end // 2 + 1, 20), (sc.frame_end + 1, -20)):
        pivot.rotation_euler = (0.0, 0.0, math.radians(YAW + d))
        pivot.keyframe_insert(data_path="rotation_euler", frame=fr)
if pivot.animation_data and pivot.animation_data.action:
    try:
        for fc in pivot.animation_data.action.fcurves:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR" if MODE == "spin" else "BEZIER"
    except (AttributeError, TypeError) as exc:
        print("[turntable] interpolation left default:", exc)
height = 1.7 * (maxs.z - mins.z) / size
cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 35.0
cam_data.sensor_fit = "HORIZONTAL" if W >= H else "VERTICAL"
cam_data.sensor_width = 36.0
cam_data.sensor_height = 36.0
cam = bpy.data.objects.new("Cam", cam_data)
dist = (4.4 + 0.6 * max(0.0, 1.7 - height)) * float(SCENE.get("cam_dist", 1.0))
cam_z = max(0.6, height * 0.62) * float(SCENE.get("cam_height", 1.0))
rig = bpy.data.objects.new("CamRig", None)
sc.collection.objects.link(rig)
cam.parent = rig
cam.location = (0.0, -dist, cam_z)
sc.collection.objects.link(cam)
CAM_FROM = float(SCENE.get("cam_from", 0.0)); CAM_TO = float(SCENE.get("cam_to", CAM_FROM))
DOLLY = float(SCENE.get("dolly", 1.0))
rig.rotation_euler = (0.0, 0.0, math.radians(CAM_FROM))
rig.keyframe_insert(data_path="rotation_euler", frame=1)
cam.keyframe_insert(data_path="location", frame=1)
if abs(CAM_TO - CAM_FROM) > 1e-3:
    rig.rotation_euler = (0.0, 0.0, math.radians(CAM_TO))
    rig.keyframe_insert(data_path="rotation_euler", frame=sc.frame_end)
if abs(DOLLY - 1.0) > 1e-3:
    cam.location = (0.0, -dist * DOLLY, cam_z + (height * 0.5 - cam_z) * (1.0 - DOLLY) * 0.5)
    cam.keyframe_insert(data_path="location", frame=sc.frame_end)
target = bpy.data.objects.new("Target", None)
target.location = (0.0, 0.0, height * 0.5)
sc.collection.objects.link(target)
con = cam.constraints.new("TRACK_TO")
con.target = target
con.track_axis = "TRACK_NEGATIVE_Z"
con.up_axis = "UP_Y"
sc.camera = cam
bpy.ops.render.render(animation=True)
print("[turntable] ok")
"""


SCENE3D_NUM = {
    # name: (default, min, max) — must match the Three.js preview in timeline_app.js
    "light_az": (30.0, -180.0, 180.0),
    "light_el": (40.0, 5.0, 89.0),
    "light_power": (1.0, 0.0, 4.0),
    "cam_from": (0.0, -360.0, 360.0),
    "cam_to": (0.0, -360.0, 360.0),
    "cam_dist": (1.0, 0.4, 3.0),
    "cam_height": (1.0, 0.2, 3.0),
    "dolly": (1.0, 0.4, 1.6),
}


def clean_scene3d(raw: Any) -> dict[str, Any]:
    raw = raw if isinstance(raw, dict) else {}
    out: dict[str, Any] = {k: round(_num(raw.get(k), d, lo, hi), 3) for k, (d, lo, hi) in SCENE3D_NUM.items()}
    for key, default in (("bg", "#21293f"), ("floor_color", "#303855"), ("light_color", "#ffffff")):
        val = str(raw.get(key) or default)
        out[key] = val if COLOR_RE.match(val) else default
    out["floor"] = bool(raw.get("floor", True))
    return out


def model_to_clip(
    slug: str,
    model_rel: str,
    *,
    seconds: float = 4.0,
    mode: str = "spin",
    yaw_deg: float = 0.0,
    transparent: bool = False,
    scene: dict[str, Any] | None = None,
    progress: Callable[[float, str], None] | None = None,
    fresh: bool = False,
) -> dict[str, Any]:
    """Render a 3D model (public/models3d|actors|stages or project media) into a video clip via Blender."""
    from blender_stage_export import find_blender_executable

    rel = str(model_rel or "").replace("\\", "/").strip().lstrip("/")
    if rel.startswith("media/"):
        src = media_file_path(slug, rel)
    elif re.match(r"^(models3d|actors|stages)/[A-Za-z0-9_.-]{1,160}$", rel):
        src = (PUBLIC_DIR / rel).resolve()
    else:
        raise TimelineError("Модель берётся из public/models3d, public/actors, public/stages или медиатеки проекта")
    if not src.is_file() or src.suffix.lower() not in MODEL_EXT:
        raise TimelineError(f"Модель не найдена: {rel}")
    seconds = _num(seconds, 4.0, 1.0, 20.0)
    mode = mode if mode in {"spin", "sway", "still"} else "spin"
    exe = find_blender_executable()
    if exe is None:
        raise TimelineError("Blender не найден — 3D в видео не отрендерить (установи Blender или задай DUP_BLENDER_BIN)")
    proj = load_project(slug, create=True)
    w, h = RESOLUTIONS[proj["aspect"]]["720"]
    fps = int(proj["fps"])
    import hashlib

    samples = int(power_mode.light_profile()["eevee_samples"])
    key = result_cache.make_key("turntable", {
        "v": 1, "script": hashlib.sha256(_TURNTABLE_SCRIPT.encode("utf-8")).hexdigest(),
        "seconds": round(seconds, 3), "mode": mode, "yaw": round(float(yaw_deg or 0.0), 2),
        "transparent": bool(transparent), "scene": clean_scene3d(scene), "w": w, "h": h, "fps": fps,
        "samples": samples, "src_tag": rel if not rel.startswith("media/") else "",
    }, [src])
    if not fresh and (hit := _cache_hit(slug, key, progress)):
        return hit
    work = _project_dir(slug) / "render" / f"turntable_{secrets.token_hex(3)}"
    work.mkdir(parents=True, exist_ok=True)
    script = work / "turntable.py"
    script.write_text(_TURNTABLE_SCRIPT, encoding="utf-8")
    frames_pattern = work / "f_"
    total_frames = max(1, int(round(seconds * fps)))
    cmd = [
        str(exe), "-b", "--factory-startup", "--python", str(script), "--",
        str(src), str(frames_pattern), f"{seconds:.3f}", str(fps), str(w), str(h), mode,
        f"{float(yaw_deg or 0.0):.2f}", "1" if transparent else "0",
        str(samples),
        json.dumps(clean_scene3d(scene)),
    ]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    _track_proc(proc)
    tail: list[str] = []

    def _drain() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            tail.append(line)
            del tail[:-40]

    reader = threading.Thread(target=_drain, daemon=True)
    reader.start()
    start = time.time()
    done_frames = -1
    while proc.poll() is None:
        try:
            _check_cancel()
        except JobCancelled:
            _kill_tree(proc.pid)
            proc.wait(timeout=10)
            reader.join(timeout=5)
            shutil.rmtree(work, ignore_errors=True)
            raise
        n = len(list(work.glob("f_*.png")))
        if progress and n != done_frames:
            done_frames = n
            progress(0.03 + min(0.92, n / total_frames * 0.92), f"3D рендер: кадр {n} из {total_frames}")
        if time.time() - start > 1800:
            proc.kill()
            raise TimelineError("Blender рендерит дольше 30 минут — останавливаю (уменьши длительность)")
        time.sleep(0.5)
    reader.join(timeout=5)
    if proc.stdout is not None:
        proc.stdout.close()
    pngs = sorted(work.glob("f_*.png"))
    if proc.returncode != 0:
        try:
            _check_cancel()
        except JobCancelled:
            shutil.rmtree(work, ignore_errors=True)
            raise
    if proc.returncode != 0 or not pngs:
        raise TimelineError("Blender не отрендерил модель: " + "".join(tail)[-600:])
    d = _project_dir(slug) / "media"
    d.mkdir(parents=True, exist_ok=True)
    stem = f"{_safe_name(src.name)}_{mode}_{secrets.token_hex(3)}"
    if progress:
        progress(0.96, "Склеиваю кадры 3D в видео")
    if transparent:
        dst = d / f"{stem}.webm"
        enc = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "30", "-auto-alt-ref", "0"]
    else:
        dst = d / f"{stem}.mp4"
        enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "veryfast"]
    first_num = re.search(r"(\d+)", pngs[0].stem)
    start_no = int(first_num.group(1)) if first_num else 1
    run = subprocess.run(
        [_bin("ffmpeg"), "-y", "-v", "error", "-framerate", str(fps), "-start_number", str(start_no),
         "-i", str(work / "f_%04d.png"), *enc, str(dst)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
    )
    if run.returncode != 0 or not dst.is_file():
        raise TimelineError("ffmpeg не склеил кадры 3D: " + (run.stderr or "")[-400:])
    shutil.rmtree(work, ignore_errors=True)
    label = {"spin": "оборот 360°", "sway": "покачивание", "still": "статично"}[mode]
    src_tag = rel if not rel.startswith("media/") else ""
    entry = _register_media(slug, dst, f"3D {src.stem[:40]} · {label}", source_model=src_tag)
    return _cache_put(slug, key, "turntable", entry)


# ---------------------------------------------------------------- export (ffmpeg filter graph)


def _find_font(bold: bool) -> Path | None:
    names = ["arialbd.ttf", "segoeuib.ttf"] if bold else ["arial.ttf", "segoeui.ttf"]
    dirs = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu"), Path("/Library/Fonts")]
    linux = ["DejaVuSans-Bold.ttf"] if bold else ["DejaVuSans.ttf"]
    for d in dirs:
        for n in names + linux:
            p = d / n
            if p.is_file():
                return p
    return None


def _hex_ff(color: str) -> str:
    return "0x" + color.lstrip("#")


def project_duration(proj: dict[str, Any]) -> float:
    end = 0.0
    for c in proj["clips"]:
        if not c.get("disabled"):
            end = max(end, float(c["start"]) + float(c["dur"]))
    return end


def _atempo_chain(speed: float) -> list[str]:
    parts: list[str] = []
    s = speed
    while s > 2.0:
        parts.append("atempo=2.0")
        s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5")
        s /= 0.5
    if abs(s - 1.0) > 1e-3:
        parts.append(f"atempo={s:.5f}")
    return parts


def build_render_plan(proj: dict[str, Any], slug: str, render_dir: Path) -> tuple[list[str], str, float, int]:
    """Return (input args, filter graph, duration, number of audio streams). Paths are relative to TL_ROOT (ffmpeg cwd)."""
    render_rel = render_dir.resolve().relative_to(TL_ROOT.resolve()).as_posix()
    W, H = RESOLUTIONS[proj["aspect"]][proj["resolution"]]
    fps = int(proj["fps"])
    total = project_duration(proj)
    if total <= 0:
        raise TimelineError("Таймлайн пустой — перетащи файлы из медиатеки вниз на дорожки")
    tracks = proj["tracks"]
    media = {m["id"]: m for m in proj["media"]}
    track_by_id = {t["id"]: t for t in tracks}
    frame = 1.0 / fps

    inputs: list[str] = []
    graph: list[str] = []
    audio_labels: list[str] = []
    audio_by_track: dict[str, list[str]] = {}
    n_in = 0

    # Composite in RGB and convert to YUV once at the end with an explicit BT.709 matrix: an RGBA clip
    # overlaid on a yuv420p base is converted by ffmpeg's default BT.601 matrix, which a BT.709 tag would misstate.
    graph.append(f"color=c={_hex_ff(proj['bg'])}:s={W}x{H}:r={fps}:d={total:.4f},format=rgba[base0]")
    cur = "base0"

    # Video tracks: the top row in the UI is the top layer, so composite bottom-up.
    video_tracks = [t for t in tracks if t["kind"] == "video" and not t["hidden"]]
    layer_order = list(reversed(video_tracks))
    step = 0
    for t in layer_order:
        clips = sorted(
            [c for c in proj["clips"] if c["track"] == t["id"] and not c["disabled"]],
            key=lambda c: c["start"],
        )
        for idx, c in enumerate(clips):
            m = media[c["media"]]
            nxt = clips[idx + 1] if idx + 1 < len(clips) else None
            ext = 0.0
            if nxt is not None and nxt["trans"] in {"dissolve", "slide_left", "slide_right", "slide_up", "slide_down"}:
                if abs(nxt["start"] - (c["start"] + c["dur"])) <= frame * 1.5:
                    ext = min(nxt["trans_dur"], nxt["dur"])
            prev = clips[idx - 1] if idx > 0 else None
            adjacent_prev = prev is not None and abs(c["start"] - (prev["start"] + prev["dur"])) <= frame * 1.5
            dur = c["dur"]
            vis_len = dur + ext
            src_file = f"{slug}/{m['file']}"
            if m["kind"] == "image":
                inputs += ["-loop", "1", "-framerate", str(fps), "-t", f"{vis_len:.4f}", "-i", src_file]
            else:
                src_len = vis_len * c["speed"]
                if m.get("alpha"):
                    inputs += ["-c:v", "libvpx-vp9"]
                inputs += ["-ss", f"{c['in']:.4f}", "-t", f"{src_len:.4f}", "-i", src_file]
            k = n_in
            n_in += 1

            f: list[str] = []
            if m["kind"] == "video":
                f.append(f"setpts=(PTS-STARTPTS)/{c['speed']:.5f}")
                if c["reverse"]:
                    f.append("reverse")
                f.append(f"fps={fps}")
                f.append(f"tpad=stop_mode=clone:stop_duration={vis_len:.4f}")
                f.append(f"trim=duration={vis_len:.4f}")
            f.append("setpts=PTS-STARTPTS")
            f.append("format=rgba")
            sw0 = max(1, int(m.get("width") or W))
            sh0 = max(1, int(m.get("height") or H))
            cl, cr, ct, cb = c["crop_l"], c["crop_r"], c["crop_t"], c["crop_b"]
            if cl or cr or ct or cb:
                f.append(f"crop=iw*{1 - cl - cr:.4f}:ih*{1 - ct - cb:.4f}:iw*{cl:.4f}:ih*{ct:.4f}")
                sw0 = max(2, int(sw0 * (1 - cl - cr)))
                sh0 = max(2, int(sh0 * (1 - ct - cb)))
            if c["flip_h"]:
                f.append("hflip")
            if c["flip_v"]:
                f.append("vflip")
            if abs(c["brightness"]) > 1e-3 or abs(c["contrast"] - 1) > 1e-3 or abs(c["saturation"] - 1) > 1e-3:
                f.append(f"eq=brightness={c['brightness']:.3f}:contrast={c['contrast']:.3f}:saturation={c['saturation']:.3f}")
            if c.get("lut") and c.get("lut_mix", 1.0) > 0.005:
                cube = materialize_lut(c["lut"], c["lut_mix"], render_dir)
                f.append(f"lut3d=file={render_rel}/{cube.name}:interp=tetrahedral")
            if c["fit"] == "cover":
                fac = max(W / sw0, H / sh0)
                fw, fh = _even(sw0 * fac), _even(sh0 * fac)
                f.append(f"scale={fw}:{fh}:flags=lanczos")
                f.append(f"crop={W}:{H}")
                fw, fh = W, H
            else:
                fac = min(W / sw0, H / sh0)
                fw, fh = _even(sw0 * fac), _even(sh0 * fac)
                f.append(f"scale={fw}:{fh}:flags=lanczos")
            if abs(c["kb_from"] - 1) > 1e-3 or abs(c["kb_to"] - 1) > 1e-3:
                n_frames = max(1, int(round(vis_len * fps)))
                f.append(zoom_filter(push_in(c["kb_from"], c["kb_to"], n_frames)))
                f.append("format=rgba")
            if abs(c["scale"] - 1) > 1e-3:
                f.append(f"scale={_even(fw * c['scale'])}:{_even(fh * c['scale'])}:flags=lanczos")
            if abs(c["rotation"]) > 1e-3:
                rad = math.radians(c["rotation"])
                f.append(f"rotate=a={rad:.5f}:ow='rotw({rad:.5f})':oh='roth({rad:.5f})':c=0x00000000")
            if c["opacity"] < 0.999:
                f.append(f"colorchannelmixer=aa={c['opacity']:.3f}")
            fade_in = c["fade_in"]
            if c["trans"] == "dissolve" and adjacent_prev:
                fade_in = max(fade_in, c["trans_dur"])
            if c["trans"] == "fadeblack":
                d = min(c["trans_dur"], dur / 2)
                f.append(f"fade=t=in:st=0:d={d:.3f}:color=black")
            if fade_in > 0:
                f.append(f"fade=t=in:st=0:d={min(fade_in, dur):.3f}:alpha=1")
            if nxt is not None and nxt["trans"] == "fadeblack" and abs(nxt["start"] - (c["start"] + c["dur"])) <= frame * 1.5:
                d = min(nxt["trans_dur"], dur / 2)
                f.append(f"fade=t=out:st={max(0.0, dur - d):.3f}:d={d:.3f}:color=black")
            if c["fade_out"] > 0:
                fo = min(c["fade_out"], dur)
                f.append(f"fade=t=out:st={max(0.0, dur - fo):.3f}:d={fo:.3f}:alpha=1")
            f.append(f"setpts=PTS+{c['start']:.4f}/TB")
            lab = f"v{k}"
            graph.append(f"[{k}:v]" + ",".join(f) + f"[{lab}]")

            x_expr = f"(main_w-overlay_w)/2+{c['x']:.4f}*main_w"
            y_expr = f"(main_h-overlay_h)/2+{c['y']:.4f}*main_h"
            if c["trans"].startswith("slide_") and adjacent_prev:
                d = c["trans_dur"]
                p = f"(1-min(1\\,max(0\\,(t-{c['start']:.4f})/{d:.4f})))"
                if c["trans"] == "slide_left":
                    x_expr += f"+main_w*{p}"
                elif c["trans"] == "slide_right":
                    x_expr += f"-main_w*{p}"
                elif c["trans"] == "slide_up":
                    y_expr += f"+main_h*{p}"
                else:
                    y_expr += f"-main_h*{p}"
            step += 1
            out = f"base{step}"
            end = c["start"] + vis_len
            graph.append(
                f"[{cur}][{lab}]overlay=x='{x_expr}':y='{y_expr}':eval=frame:eof_action=pass:format=rgb:"
                f"enable='between(t\\,{c['start']:.4f}\\,{end:.4f})'[{out}]"
            )
            cur = out

    # Text clips (drawtext reads a UTF-8 text file — no escaping trouble with quotes/colons).
    text_tracks = [t for t in tracks if t["kind"] == "text" and not t["hidden"]]
    text_idx = 0
    fonts: dict[bool, str] = {}
    for t in text_tracks:
        for c in sorted([c for c in proj["clips"] if c["track"] == t["id"] and not c["disabled"]], key=lambda c: c["start"]):
            if not c["text"].strip():
                continue
            if c["bold"] not in fonts:
                font = _find_font(c["bold"])
                if font is None:
                    raise TimelineError("Не найден шрифт с кириллицей (Arial/Segoe/DejaVu) для текста")
                dst = render_dir / ("font_bold.ttf" if c["bold"] else "font.ttf")
                if not dst.is_file():
                    shutil.copyfile(font, dst)
                fonts[c["bold"]] = f"{render_rel}/{dst.name}"
            text_idx += 1
            tf = render_dir / f"text_{text_idx}.txt"
            tf.write_text(c["text"], encoding="utf-8")
            s, e = c["start"], c["start"] + c["dur"]
            fi = max(c["fade_in"], 0.0)
            fo = max(c["fade_out"], 0.0)
            alpha = "1"
            if fi > 0 or fo > 0:
                parts_in = f"min(1\\,(t-{s:.4f})/{fi:.4f})" if fi > 0 else "1"
                parts_out = f"min(1\\,({e:.4f}-t)/{fo:.4f})" if fo > 0 else "1"
                alpha = f"max(0\\,min({parts_in}\\,{parts_out}))*{c['opacity']:.3f}"
            elif c["opacity"] < 0.999:
                alpha = f"{c['opacity']:.3f}"
            fs = int(round(c["font_size"] * (H / 720.0)))
            opts = [
                f"fontfile='{fonts[c['bold']]}'",
                f"textfile='{render_rel}/{tf.name}'",
                "expansion=none",
                f"fontsize={fs}",
                f"fontcolor={_hex_ff(c['color'])}",
                f"alpha='{alpha}'",
                f"x='w*{c['text_x']:.4f}-text_w/2'",
                f"y='h*{c['text_y']:.4f}-text_h/2'",
                "line_spacing=8",
                "borderw=2:bordercolor=0x000000",
                f"enable='between(t\\,{s:.4f}\\,{e:.4f})'",
            ]
            if c["box"]:
                opts.append(f"box=1:boxcolor={_hex_ff(c['box_color'])}@0.65:boxborderw=18")
            step += 1
            out = f"base{step}"
            graph.append(f"[{cur}]drawtext=" + ":".join(opts) + f"[{out}]")
            cur = out
    graph.append(f"[{cur}]scale=out_color_matrix=bt709:out_range=tv,format=yuv420p[vout]")

    # Audio: audio tracks + sound of video clips on unmuted video tracks.
    for c in proj["clips"]:
        if c["disabled"] or c["volume"] <= 0:
            continue
        t = track_by_id[c["track"]]
        if t["muted"] or t["kind"] == "text":
            continue
        m = media[c["media"]]
        if m["kind"] == "image" or not m.get("has_audio"):
            continue
        src_len = c["dur"] * c["speed"]
        inputs += ["-ss", f"{c['in']:.4f}", "-t", f"{src_len:.4f}", "-i", f"{slug}/{m['file']}"]
        k = n_in
        n_in += 1
        a = ["asetpts=PTS-STARTPTS", "aresample=48000", "aformat=channel_layouts=stereo"]
        if c["reverse"]:
            a.append("areverse")
        a += _atempo_chain(c["speed"])
        if abs(c["volume"] - 1) > 1e-3:
            a.append(f"volume={c['volume']:.3f}")
        if c["fade_in"] > 0:
            a.append(f"afade=t=in:st=0:d={min(c['fade_in'], c['dur']):.3f}")
        if c["fade_out"] > 0:
            fo = min(c["fade_out"], c["dur"])
            a.append(f"afade=t=out:st={max(0.0, c['dur'] - fo):.3f}:d={fo:.3f}")
        ms = int(round(c["start"] * 1000))
        if ms > 0:
            a.append(f"adelay=delays={ms}:all=1")
        lab = f"a{k}"
        graph.append(f"[{k}:a]" + ",".join(a) + f"[{lab}]")
        audio_labels.append(lab)
        audio_by_track.setdefault(c["track"], []).append(lab)
    if audio_labels:
        # Per-track bus: sum the track's clips, pad to full length, apply the mixer fader.
        buses: dict[str, str] = {}
        for tid, labs in audio_by_track.items():
            t = track_by_id[tid]
            chain = [f"apad=whole_dur={total:.4f}", f"atrim=0:{total:.4f}"]
            if abs(float(t.get("volume", 1.0)) - 1) > 1e-3:
                chain.append(f"volume={float(t['volume']):.3f}")
            head = "".join(f"[{x}]" for x in labs)
            mix = f"amix=inputs={len(labs)}:normalize=0:dropout_transition=0," if len(labs) > 1 else ""
            graph.append(f"{head}{mix}{','.join(chain)}[bus_{tid}]")
            buses[tid] = f"bus_{tid}"
        voice_ids = [tid for tid in buses if track_by_id[tid].get("voice")]
        duck_ids = [tid for tid in buses if track_by_id[tid].get("duck") and not track_by_id[tid].get("voice")]
        if voice_ids and duck_ids:
            lvl = DUCK_LEVELS[proj.get("duck_strength") or "medium"]
            n_sc = len(duck_ids)
            for tid in voice_ids:
                graph.append(f"[{buses[tid]}]asplit={n_sc + 1}[{buses[tid]}_m]" + "".join(f"[{buses[tid]}_s{i}]" for i in range(n_sc)))
            for i, tid in enumerate(duck_ids):
                sc_parts = [f"[{buses[v]}_s{i}]" for v in voice_ids]
                if len(sc_parts) > 1:
                    graph.append("".join(sc_parts) + f"amix=inputs={len(sc_parts)}:normalize=0[sc{i}]")
                    sc = f"sc{i}"
                else:
                    sc = f"{buses[voice_ids[0]]}_s{i}"
                graph.append(
                    f"[{buses[tid]}][{sc}]sidechaincompress=threshold={lvl['threshold']}:ratio={lvl['ratio']}"
                    f":attack=20:release=400:makeup=1[{buses[tid]}_d]"
                )
                buses[tid] = f"{buses[tid]}_d"
            for tid in voice_ids:
                buses[tid] = f"{buses[tid]}_m"
        finals = list(buses.values())
        graph.append(
            "".join(f"[{x}]" for x in finals)
            + (f"amix=inputs={len(finals)}:normalize=0:dropout_transition=0," if len(finals) > 1 else "")
            + f"apad=whole_dur={total:.4f},atrim=0:{total:.4f},alimiter=limit=0.95[aout]"
        )
    else:
        graph.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{total:.4f}[aout]")
    return inputs, ";\n".join(graph), total, len(audio_labels)


def render_project(
    slug: str,
    *,
    quality: str = "high",
    range_in: float | None = None,
    range_out: float | None = None,
    progress: Callable[[float, str], None] | None = None,
    encoder: str = "x264",
) -> dict[str, Any]:
    note = ""
    if encoder == "qsv" and not qsv_available():
        note = "QuickSync недоступен на этом компьютере — собрал обычным кодировщиком (x264)"
        encoder = "x264"
    try:
        res = _render_once(slug, quality=quality, range_in=range_in, range_out=range_out, progress=progress,
                           encoder="qsv" if encoder == "qsv" else "x264")
    except JobCancelled:
        raise
    except TimelineError as exc:
        if encoder != "qsv":
            raise
        note = f"QuickSync не справился ({str(exc)[-160:]}) — пересобрал обычным кодировщиком (x264)"
        res = _render_once(slug, quality=quality, range_in=range_in, range_out=range_out, progress=progress, encoder="x264")
    if note:
        res["encoder_note"] = note
    if quality == "master":
        out = ROOT / res["file"]
        if progress:
            progress(0.97, f"Выравниваю громкость до {MASTER_LUFS:g} LUFS…")
        res["master"] = master_loudness(out)
        if progress:
            progress(0.985, "Проверка качества (Media QA)…")
        res["qa"] = master_qa(out, fps=float(load_project(slug)["fps"]))
        info = probe_media(out)
        res.update(duration=round(info["duration"], 3), bytes=out.stat().st_size, has_audio=info["has_audio"])
    return res


MASTER_LUFS = -16.0
MASTER_TP = -1.5
MASTER_MAXRATE = "20M"


def master_loudness(out: Path) -> dict[str, Any]:
    """Two-pass EBU R128 loudnorm of the MP4 audio to MASTER_LUFS; the video stream is copied untouched."""
    ff = _bin("ffmpeg")
    target = f"I={MASTER_LUFS:g}:TP={MASTER_TP:g}:LRA=11"
    meas = subprocess.run(
        [ff, "-hide_banner", "-nostats", "-i", str(out), "-vn", "-af", f"loudnorm={target}:print_format=json", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
    )
    m = re.search(r"\{\s*\"input_i\"[\s\S]*?\}", meas.stderr or "")
    if meas.returncode != 0 or not m:
        raise TimelineError("ffmpeg не измерил громкость: " + (meas.stderr or "")[-400:])
    j = json.loads(m.group(0))
    if str(j.get("input_i")) in {"-inf", "inf", "nan"}:
        raise TimelineError(f"В ролике тишина — мастер {MASTER_LUFS:g} LUFS делать не из чего. Добавь музыку или голос.")
    af = (f"loudnorm={target}:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}"
          f":measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true,aresample=48000")
    tmp = out.with_name(f".{out.stem}.master.part.mp4")
    run = subprocess.run(
        [ff, "-y", "-hide_banner", "-v", "error", "-i", str(out), "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
         "-af", af, "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(tmp)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
    )
    if run.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        raise TimelineError("ffmpeg не выровнял громкость: " + (run.stderr or "")[-400:])
    tmp.replace(out)
    return {"target_lufs": MASTER_LUFS, "target_tp": MASTER_TP, "input_lufs": float(j["input_i"]), "input_tp": float(j["input_tp"])}


def master_qa(out: Path, *, fps: float) -> dict[str, Any]:
    """Run the fail-closed Media QA gate on a master MP4 and write the hash-bound report next to it."""
    import media_qa

    rep = media_qa.run_media_qa(out, expect_loudnorm=True, draft=False, target_lufs=MASTER_LUFS, quality="high",
                                expected_fps=fps)
    report = media_qa.qa_report_path(out)
    report.write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    audio = rep.get("audio") or {}
    return {
        "ok": bool(rep["ok"]),
        "hard_fails": int(rep["hard_fails"]),
        "lufs": audio.get("integrated_lufs"),
        "true_peak": audio.get("true_peak_dbtp"),
        "failed": [f"{c['name']}: {c['detail']}" for c in rep["checks"] if not c["ok"]],
        "report": f"out/{report.name}",
        "checks": len(rep["checks"]),
    }


def _render_once(
    slug: str,
    *,
    quality: str,
    range_in: float | None,
    range_out: float | None,
    progress: Callable[[float, str], None] | None,
    encoder: str,
) -> dict[str, Any]:
    proj = load_project(slug)
    render_dir = _project_dir(slug) / "render"
    render_dir.mkdir(parents=True, exist_ok=True)
    inputs, graph, total, n_audio = build_render_plan(proj, slug, render_dir)
    script = render_dir / "graph.txt"
    script.write_text(graph, encoding="utf-8")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_name = f"{valid_slug(slug)}-montage.mp4"
    tmp_out = OUT_DIR / f".{out_name}.part.mp4"
    out = OUT_DIR / out_name
    prof = power_mode.light_profile()
    crf, preset = ("28", "veryfast") if quality == "draft" else ("18", str(prof["x264_preset_high"]))
    from broadcast_encode import bt709_vui_args
    from hw_accel import qsv_target_bitrate

    if encoder == "qsv":
        video_enc = ["-c:v", "h264_qsv", "-preset", "veryfast" if quality == "draft" else "medium",
                     "-global_quality", "28" if quality == "draft" else "21", "-pix_fmt", "nv12",
                     *bt709_vui_args("h264_qsv")]
    else:
        video_enc = ["-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p",
                     *bt709_vui_args("libx264")]
    if quality == "master":
        if encoder == "qsv":
            video_enc += ["-b:v", qsv_target_bitrate(MASTER_MAXRATE)]
        video_enc += ["-maxrate", MASTER_MAXRATE, "-bufsize", "40M"]
    out_opts: list[str] = []
    if int(prof["ffmpeg_threads"]) > 0:
        out_opts += ["-threads", str(prof["ffmpeg_threads"])]
    seg_start, seg_end = 0.0, total
    if range_in is not None or range_out is not None:
        seg_start = _num(range_in, 0.0, 0.0, total)
        seg_end = _num(range_out, total, 0.0, total)
        if seg_end - seg_start < 0.1:
            raise TimelineError("Отрезок I–O слишком короткий")
        out_opts += ["-ss", f"{seg_start:.4f}", "-to", f"{seg_end:.4f}"]
    cmd = [
        _bin("ffmpeg"), "-y", "-hide_banner", "-v", "error", "-progress", "pipe:1", "-nostats",
        *inputs,
        "-/filter_complex", script.resolve().relative_to(TL_ROOT.resolve()).as_posix(),
        "-map", "[vout]", "-map", "[aout]",
        *out_opts,
        *video_enc,
        "-r", str(proj["fps"]),
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
        str(tmp_out),
    ]
    span = max(0.1, seg_end - seg_start)
    proc = subprocess.Popen(
        cmd, cwd=str(TL_ROOT), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True, encoding="utf-8", errors="replace",
    )
    _track_proc(proc)
    err_lines: list[str] = []

    def _drain_err() -> None:
        assert proc.stderr is not None
        for line in proc.stderr:
            err_lines.append(line)
            del err_lines[:-60]

    th = threading.Thread(target=_drain_err, daemon=True)
    th.start()
    started = time.time()
    assert proc.stdout is not None
    try:
        for line in proc.stdout:
            if line.startswith("out_time_us=") or line.startswith("out_time_ms="):
                try:
                    us = int(line.split("=", 1)[1].strip())
                except ValueError:
                    continue
                done = us / 1_000_000.0
                if progress:
                    progress(min(0.99, done / span), f"Экспорт: {done:.1f} из {span:.1f} сек")
            if time.time() - started > 3600:
                proc.kill()
                raise TimelineError("Экспорт идёт дольше часа — остановил")
        proc.wait()
        _check_cancel()
    except JobCancelled:
        _kill_tree(proc.pid)
        proc.wait(timeout=10)
        th.join(timeout=5)
        proc.stdout.close()
        if proc.stderr is not None:
            proc.stderr.close()
        tmp_out.unlink(missing_ok=True)
        raise
    th.join(timeout=5)
    proc.stdout.close()
    if proc.stderr is not None:
        proc.stderr.close()
    if proc.returncode != 0 or not tmp_out.is_file():
        tmp_out.unlink(missing_ok=True)
        raise TimelineError("ffmpeg не собрал видео: " + "".join(err_lines)[-900:])
    tmp_out.replace(out)
    info = probe_media(out)
    return {
        "ok": True,
        "file": f"out/{out_name}",
        "url": f"/video/{out_name}?t={int(time.time())}",
        "duration": round(info["duration"], 3),
        "width": info["width"],
        "height": info["height"],
        "has_audio": info["has_audio"],
        "audio_streams_mixed": n_audio,
        "bytes": out.stat().st_size,
        "encoder": "Intel QuickSync (h264_qsv)" if encoder == "qsv" else "x264 (процессор)",
        "seconds": round(time.time() - started, 1),
    }


# ---------------------------------------------------------------- background jobs

class JobCancelled(TimelineError):
    pass


JOB_KIND_LABELS = {"render": "Экспорт видео", "model": "3D → клип", "tts": "Озвучка", "fx": "Ретушь / плавность",
                   "gpu": "GPU-воркер / фон", "recipe": "Рецепт"}
HEAVY_KINDS = frozenset({"render", "model", "fx"})
_HEAVY_SLOT = threading.Semaphore(1)
_JOBS: dict[str, dict[str, Any]] = {}
_JOB_PROCS: dict[str, list[subprocess.Popen]] = {}
_JOB_CANCEL: dict[str, threading.Event] = {}
_JOBS_LOCK = threading.Lock()
_CTX = threading.local()
_PS_CACHE: dict[int, Any] = {}
_CPU_SAMPLE: dict[str, Any] = {}


def _job_update(job_id: str, **kw: Any) -> None:
    with _JOBS_LOCK:
        if job_id in _JOBS:
            _JOBS[job_id].update(kw)


def _track_proc(proc: subprocess.Popen) -> None:
    """Attach a child process to the job running on this thread so cancel/pause can reach it."""
    job_id = getattr(_CTX, "job_id", "")
    if not job_id:
        return
    with _JOBS_LOCK:
        _JOB_PROCS.setdefault(job_id, []).append(proc)
        cancelled = _JOB_CANCEL.get(job_id)
    if cancelled is not None and cancelled.is_set():
        _kill_tree(proc.pid)


def _check_cancel() -> None:
    job_id = getattr(_CTX, "job_id", "")
    ev = _JOB_CANCEL.get(job_id) if job_id else None
    if ev is not None and ev.is_set():
        raise JobCancelled("Отменено пользователем")


def _tree(pid: int) -> list[Any]:
    try:
        import psutil
    except ImportError:
        return []
    try:
        root = psutil.Process(pid)
        found = [root, *root.children(recursive=True)]
    except psutil.Error:
        return []
    out = []
    for p in found:
        cached = _PS_CACHE.get(p.pid)
        if cached is None or not cached.is_running():
            _PS_CACHE[p.pid] = cached = p
        out.append(cached)
    if len(_PS_CACHE) > 256:
        for k in [k for k, v in list(_PS_CACHE.items()) if not v.is_running()]:
            _PS_CACHE.pop(k, None)
    return out


def _kill_tree(pid: int) -> None:
    try:
        import psutil
    except ImportError:
        psutil = None  # type: ignore[assignment]
    procs = _tree(pid)
    for p in reversed(procs):
        try:
            p.resume()
            p.kill()
        except Exception as exc:  # noqa: BLE001 — process may already be gone; keep killing the rest
            if psutil is not None and not isinstance(exc, psutil.Error):
                raise
    if not procs:
        try:
            os.kill(pid, 9)
        except OSError as exc:
            print(f"[timeline] kill {pid}: {exc}")


def _live_procs(job_id: str) -> list[subprocess.Popen]:
    with _JOBS_LOCK:
        return [p for p in _JOB_PROCS.get(job_id, []) if p.poll() is None]


def start_job(kind: str, fn: Callable[[Callable[[float, str], None]], dict[str, Any]]) -> str:
    job_id = secrets.token_hex(6)
    heavy = kind in HEAVY_KINDS
    with _JOBS_LOCK:
        for old in [k for k, v in _JOBS.items()
                    if v["status"] in {"done", "error", "cancelled"} and time.time() - v["started"] > 3600]:
            _JOBS.pop(old, None)
            _JOB_PROCS.pop(old, None)
            _JOB_CANCEL.pop(old, None)
        _JOBS[job_id] = {"id": job_id, "kind": kind, "label": JOB_KIND_LABELS.get(kind, kind),
                         "status": "queued" if heavy else "running", "progress": 0.0,
                         "message": "В очереди…" if heavy else "Запуск…",
                         "result": None, "error": "", "started": time.time(), "finished": 0.0}
        _JOB_CANCEL[job_id] = threading.Event()
    cancel_ev = _JOB_CANCEL[job_id]

    def _progress(p: float, msg: str) -> None:
        if cancel_ev.is_set():
            raise JobCancelled("Отменено пользователем")
        with _JOBS_LOCK:
            job = _JOBS.get(job_id)
            if job is not None:
                job["progress"] = round(float(p), 3)
                job["message"] = msg

    def _run() -> None:
        _CTX.job_id = job_id
        acquired = False
        try:
            if heavy:
                while not _HEAVY_SLOT.acquire(timeout=0.5):
                    if cancel_ev.is_set():
                        raise JobCancelled("Отменено, пока ждала в очереди")
                acquired = True
                _CTX.heavy = True
                with _JOBS_LOCK:
                    if _JOBS[job_id]["status"] == "queued":
                        _JOBS[job_id].update(status="running", message="Запуск…", started=time.time())
            _check_cancel()
            res = fn(_progress)
            _check_cancel()
            _job_update(job_id, status="done", progress=1.0, message="Готово", result=res, finished=time.time())
        except JobCancelled as exc:
            _job_update(job_id, status="cancelled", error=str(exc), message="Отменено", finished=time.time())
        except TimelineError as exc:
            if cancel_ev.is_set():
                _job_update(job_id, status="cancelled", error="Отменено пользователем", message="Отменено",
                            finished=time.time())
            else:
                _job_update(job_id, status="error", error=str(exc), message="Ошибка", finished=time.time())
        except Exception as exc:  # noqa: BLE001 — surface unexpected failures to the UI instead of hanging
            _job_update(job_id, status="error", error=f"{type(exc).__name__}: {exc}", message="Ошибка",
                        finished=time.time())
        finally:
            _CTX.job_id = ""
            _CTX.heavy = False
            if acquired:
                _HEAVY_SLOT.release()

    threading.Thread(target=_run, daemon=True, name=f"tl-{kind}-{job_id}").start()
    return job_id


@contextlib.contextmanager
def heavy_section(progress: Callable[[float, str], None] | None = None) -> Iterator[None]:
    """Take the single CPU-heavy slot from inside a light job (GPU fallback, recipe steps). Re-entrant per thread."""
    if getattr(_CTX, "heavy", False):
        yield
        return
    cancel_ev = _JOB_CANCEL.get(getattr(_CTX, "job_id", ""))
    if not _HEAVY_SLOT.acquire(blocking=False):
        if progress:
            progress(0.02, "Жду, пока закончится другая тяжёлая задача…")
        while not _HEAVY_SLOT.acquire(timeout=0.5):
            if cancel_ev is not None and cancel_ev.is_set():
                raise JobCancelled("Отменено, пока ждала в очереди")
    _CTX.heavy = True
    try:
        yield
    finally:
        _CTX.heavy = False
        _HEAVY_SLOT.release()


def get_job(job_id: str) -> dict[str, Any]:
    with _JOBS_LOCK:
        job = _JOBS.get(str(job_id or ""))
        if job is None:
            raise TimelineError("Задача не найдена (сервер перезапускали?)")
        return dict(job)


def cancel_job(job_id: str) -> dict[str, Any]:
    job = get_job(job_id)
    if job["status"] not in {"queued", "running", "paused"}:
        raise TimelineError("Задача уже закончилась — отменять нечего")
    _JOB_CANCEL[job["id"]].set()
    for proc in _live_procs(job["id"]):
        _kill_tree(proc.pid)
    _job_update(job["id"], message="Отменяю…")
    return get_job(job["id"])


def pause_job(job_id: str, pause: bool) -> dict[str, Any]:
    job = get_job(job_id)
    want_from = "running" if pause else "paused"
    if job["status"] != want_from:
        raise TimelineError("Пауза возможна только у идущей задачи" if pause else "Задача не на паузе")
    procs = _live_procs(job["id"])
    if not procs:
        raise TimelineError("Сейчас у задачи нет внешнего процесса (ffmpeg/Blender) — паузу поставить нельзя")
    touched = 0
    for proc in procs:
        for p in _tree(proc.pid):
            try:
                if pause:
                    p.suspend()
                else:
                    p.resume()
                touched += 1
            except Exception as exc:  # noqa: BLE001 — a child may exit between listing and suspending
                print(f"[timeline] {'suspend' if pause else 'resume'} {p.pid}: {exc}")
    if not touched:
        raise TimelineError("psutil не смог остановить процесс — пауза недоступна")
    _job_update(job["id"], status="paused" if pause else "running",
                message="Пауза" if pause else "Продолжаю…")
    return get_job(job["id"])


def list_jobs() -> list[dict[str, Any]]:
    with _JOBS_LOCK:
        jobs = [dict(j) for j in _JOBS.values()]
    for j in jobs:
        cpu = 0.0
        rss = 0
        for proc in _live_procs(j["id"]):
            for p in _tree(proc.pid):
                try:
                    cpu += p.cpu_percent(interval=None)
                    rss += p.memory_info().rss
                except Exception as exc:  # noqa: BLE001 — process exited while sampling
                    print(f"[timeline] sample {p.pid}: {exc}")
        j["cpu_percent"] = round(cpu, 1)
        j["rss_mb"] = round(rss / 1_048_576, 1)
        j.pop("result", None)
    jobs.sort(key=lambda j: j["started"], reverse=True)
    return jobs[:30]


def system_stats() -> dict[str, Any]:
    try:
        import psutil
    except ImportError:
        return {"available": False, "error": "psutil не установлен (pip install psutil)"}
    vm = psutil.virtual_memory()
    ct = psutil.cpu_times()
    total = float(sum(ct))
    idle = float(ct.idle)
    with _JOBS_LOCK:
        prev = _CPU_SAMPLE.get("t")
        if prev is None or total - prev[0] >= 0.5 * (psutil.cpu_count() or 1):
            if prev is not None:
                _CPU_SAMPLE["pct"] = max(0.0, min(100.0, 100.0 * (1.0 - (idle - prev[1]) / (total - prev[0]))))
            _CPU_SAMPLE["t"] = (total, idle)
        cpu_pct = round(float(_CPU_SAMPLE.get("pct", 0.0)), 1)
    return {
        "available": True,
        "cpu_percent": cpu_pct,
        "cpu_count": psutil.cpu_count(logical=True),
        "ram_used_gb": round((vm.total - vm.available) / 1_073_741_824, 1),
        "ram_total_gb": round(vm.total / 1_073_741_824, 1),
        "ram_percent": vm.percent,
    }


def list_models3d() -> list[dict[str, Any]]:
    out = []
    for sub in ("models3d", "actors", "stages"):
        d = PUBLIC_DIR / sub
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if p.is_file() and p.suffix.lower() in MODEL_EXT:
                out.append({"path": f"{sub}/{p.name}", "name": p.name, "folder": sub, "bytes": p.stat().st_size})
    return out
