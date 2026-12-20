"""File-serving GET routes (video, QA frames, storyboard, out/, work/, voice, public media) for the local DUP Presenter console.

Each route validates its path against an allow-list pattern and stays inside its root directory.
Handlers receive the shared ConsoleCtx explicitly; console_get_routes.py assembles the route table.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any, Callable

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from console_context import ConsoleCtx  # noqa: E402
from asset_store import PUBLIC_DIR as ASSETS_PUBLIC_DIR  # noqa: E402
from console_system import _valid_slug  # noqa: E402
import timeline_studio as tl  # noqa: E402

_TL_CTYPES = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
    ".gif": "image/gif", ".bmp": "image/bmp",
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm",
    ".mkv": "video/x-matroska", ".avi": "video/x-msvideo",
    ".wav": "audio/wav", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".ogg": "audio/ogg",
    ".opus": "audio/ogg", ".flac": "audio/flac", ".aac": "audio/aac",
    ".glb": "model/gltf-binary", ".vrm": "model/gltf-binary",
}

_QA_FRAME_RE = re.compile(r"^/qa-frame/([A-Za-z0-9_-]{1,80})/((?:frame_\d{2}|full_\d{8})\.jpg)$")
_STORYBOARD_FRAME_RE = re.compile(r"^/storyboard/([A-Za-z0-9][A-Za-z0-9_-]{0,63})/([A-Za-z0-9_-]{1,64}\.jpg)$")
_OUT_ASSET_RE = re.compile(
    r"^[A-Za-z0-9_-]+(?:\.srt|\.vtt|_thumb\.png|_cover\.png|_chapters\.txt|_post_copy\.md|_metadata\.json|_qa\.json|_visual_credits\.txt)$"
)


def _send_bytes(h: Any, data: bytes, ctype: str) -> None:
    h.send_response(200)
    h.send_header("Content-Type", ctype)
    h.send_header("Content-Length", str(len(data)))
    h.send_header("Cache-Control", "no-store")
    h.end_headers()
    h.wfile.write(data)


def _serve_file_range(h, fpath, ctype: str) -> None:
    """Serve a file with HTTP Range support (needed for <video>/<audio> seeking in the editor)."""
    size = fpath.stat().st_size
    rng = h.headers.get("Range")
    start, end, status = 0, size - 1, 200
    if rng and rng.startswith("bytes=") and size > 0:
        part = rng[6:].split(",")[0].strip()
        s_str, _, e_str = part.partition("-")
        try:
            if s_str:
                start = int(s_str)
                if e_str:
                    end = min(int(e_str), size - 1)
            elif e_str:
                start = max(0, size - int(e_str))
        except ValueError:
            start, end = 0, size - 1
        if start > end or start >= size:
            h.send_response(416)
            h.send_header("Content-Range", f"bytes */{size}")
            h.end_headers()
            return
        status = 206
    length = end - start + 1 if size > 0 else 0
    h.send_response(status)
    h.send_header("Content-Type", ctype)
    h.send_header("Accept-Ranges", "bytes")
    h.send_header("Content-Length", str(length))
    h.send_header("Cache-Control", "no-store")
    if status == 206:
        h.send_header("Content-Range", f"bytes {start}-{end}/{size}")
    h.end_headers()
    try:
        with fpath.open("rb") as fh:
            fh.seek(start)
            left = length
            while left > 0:
                chunk = fh.read(min(262_144, left))
                if not chunk:
                    break
                h.wfile.write(chunk)
                left -= len(chunk)
    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
        return


def _get_qa_frame(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /qa-frame/<slug>/<frame>.jpg"""
    m = _QA_FRAME_RE.match(parsed.path)
    fpath = ctx.work_dir / m.group(1) / "qa_frames" / m.group(2)
    if not fpath.is_file():
        h._json(404, {"ok": False, "error": "QA frame not found"})
        return
    _send_bytes(h, fpath.read_bytes(), "image/jpeg")


def _get_storyboard_frame(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /storyboard/<slug>/<frame>.jpg"""
    m = _STORYBOARD_FRAME_RE.match(parsed.path)
    fpath = ctx.work_dir / m.group(1) / "storyboard" / m.group(2)
    if not fpath.is_file():
        h._json(404, {"ok": False, "error": "Frame not found"})
        return
    _send_bytes(h, fpath.read_bytes(), "image/jpeg")


def _get_video(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /video/<slug>.mp4"""
    h._serve_video(parsed.path[len("/video/"):-4])


def _get_out_asset(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /out/<allow-listed sidecar>"""
    fname = parsed.path[len("/out/"):]
    if not _OUT_ASSET_RE.match(fname):
        h._json(400, {"ok": False, "error": "Invalid asset name"})
        return
    fpath = ctx.out_dir / fname
    if not fpath.is_file():
        h._json(404, {"ok": False, "error": "Asset not found"})
        return
    ct = "image/png" if fname.endswith(".png") else ("text/vtt; charset=utf-8" if fname.endswith(".vtt") else "text/plain; charset=utf-8")
    _send_bytes(h, fpath.read_bytes(), ct)


def _get_timeline_media(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /work/timeline/<slug>/media/<file> (Range-capable)"""
    rel = parsed.path[len("/work/timeline/"):]
    m = re.match(r"^([A-Za-z0-9][A-Za-z0-9_-]{0,63})/(media/[A-Za-z0-9_.-]{1,140})$", rel)
    if not m:
        h._json(400, {"ok": False, "error": "Invalid timeline media path"})
        return
    try:
        fpath = tl.media_file_path(m.group(1), m.group(2))
    except tl.TimelineError as exc:
        h._json(400, {"ok": False, "error": str(exc)})
        return
    if not fpath.is_file():
        h._json(404, {"ok": False, "error": "Media file not found"})
        return
    _serve_file_range(h, fpath, _TL_CTYPES.get(fpath.suffix.lower(), "application/octet-stream"))


def _get_sequence_file(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /work/sequence/<slug>/<file>"""
    rel = parsed.path[len("/work/sequence/"):]
    if not re.match(r"^[A-Za-z0-9_-]{1,64}/[A-Za-z0-9_.-]{1,120}\.(?:png|jpg|jpeg|webp|mp4|json)$", rel, re.IGNORECASE) or ".." in rel.split("/"):
        h._json(400, {"ok": False, "error": "Invalid sequence path"})
        return
    seq_root = (ctx.work_dir / "sequence").resolve()
    fpath = (seq_root / rel).resolve()
    if seq_root not in fpath.parents or not fpath.is_file():
        h._json(404, {"ok": False, "error": "Sequence file not found"})
        return
    ext = fpath.suffix.lower()
    ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".mp4": "video/mp4", ".json": "application/json; charset=utf-8"}.get(ext, "application/octet-stream")
    _send_bytes(h, fpath.read_bytes(), ctype)


def _get_voice_wav(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /voice/<slug>/<slide id>.wav"""
    parts = parsed.path[len("/voice/"):-4].split("/")
    if len(parts) != 2:
        h._json(400, {"ok": False, "error": "Invalid voice path"})
        return
    try:
        v_slug = _valid_slug(parts[0])
    except ValueError:
        h._json(400, {"ok": False, "error": "Invalid slug"})
        return
    sid = parts[1]
    if not re.match(r"^[A-Za-z0-9_-]{1,64}$", sid):
        h._json(400, {"ok": False, "error": "Invalid slide id"})
        return
    wpath = ASSETS_PUBLIC_DIR / "voice" / f"{v_slug}_{sid}.wav"
    if not wpath.is_file():
        h._json(404, {"ok": False, "error": "Voice WAV not found"})
        return
    _send_bytes(h, wpath.read_bytes(), "audio/wav")


def _get_blender_file(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /work/blender/<job>/<file>"""
    rel = parsed.path[len("/work/blender/"):]
    if not re.match(r"^[A-Za-z0-9_-]{1,80}/[A-Za-z0-9_.-]{1,120}\.(?:png|mp4|json)$", rel, re.IGNORECASE) or ".." in rel.split("/"):
        h._json(400, {"ok": False, "error": "Invalid blender output path"})
        return
    blender_root = (ctx.work_dir / "blender").resolve()
    fpath = (blender_root / rel).resolve()
    if blender_root not in fpath.parents or not fpath.is_file():
        h._json(404, {"ok": False, "error": "Blender output file not found"})
        return
    ext = fpath.suffix.lower()
    ctype = {".png": "image/png", ".mp4": "video/mp4", ".json": "application/json; charset=utf-8"}.get(ext, "application/octet-stream")
    _send_bytes(h, fpath.read_bytes(), ctype)


def _get_public_media(ctx: ConsoleCtx, h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """GET /public/<allow-listed folder>/<media file>"""
    rel = parsed.path[len("/public/"):]
    if not re.match(r"^(?:uploads|visual|cinema|screens|models3d|actors|stages|voice|sfx|music|stock|ui_recordings)/[A-Za-z0-9_./-]+\.(?:jpg|jpeg|png|webp|mp4|webm|glb|vrm|wav|mp3|ogg|m4a|flac)$", rel, re.IGNORECASE) or ".." in rel.split("/"):
        h._json(400, {"ok": False, "error": "Invalid public media path"})
        return
    fpath = (ASSETS_PUBLIC_DIR / rel).resolve()
    if ASSETS_PUBLIC_DIR.resolve() not in fpath.parents or not fpath.is_file():
        h._json(404, {"ok": False, "error": "Media not found"})
        return
    ext = fpath.suffix.lower()
    ct_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
        ".webm": "video/webm",
        ".glb": "model/gltf-binary",
        ".vrm": "model/gltf-binary",
    }
    _send_bytes(h, fpath.read_bytes(), ct_map.get(ext, "application/octet-stream"))


# Checked in order after the exact-path table; patterns are mutually exclusive.
PATTERN_ROUTES: list[tuple[Callable[[str], Any], Callable[[ConsoleCtx, Any, Any, dict, Any], None]]] = [
    (_QA_FRAME_RE.match, _get_qa_frame),
    (_STORYBOARD_FRAME_RE.match, _get_storyboard_frame),
    (lambda p: p.startswith("/video/") and p.endswith(".mp4"), _get_video),
    (lambda p: p.startswith("/out/"), _get_out_asset),
    (lambda p: p.startswith("/work/timeline/"), _get_timeline_media),
    (lambda p: p.startswith("/work/sequence/"), _get_sequence_file),
    (lambda p: p.startswith("/voice/") and p.endswith(".wav"), _get_voice_wav),
    (lambda p: p.startswith("/work/blender/"), _get_blender_file),
    (lambda p: p.startswith("/public/"), _get_public_media),
]
