"""GET API route dispatcher for the local DUP Presenter console (split from console_server.py)."""

from __future__ import annotations

import json
import logging
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
DECKS_DIR = ROOT / "decks"
OUT_DIR = ROOT / "out"
WORK_DIR = ROOT / "work"

if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from urllib.parse import parse_qs

from asset_store import AssetStoreError, PUBLIC_DIR as ASSETS_PUBLIC_DIR, inspect_asset, search_free_archives  # noqa: E402
from cloud_llm import cloud_llm_config  # noqa: E402
from console_system import (  # noqa: E402
    _load_user_env_into_os,
    _valid_slug,
    list_decks,
    list_videos,
    provider_info,
    read_deck_detail,
)
from director_presets import PRESET_CATALOG  # noqa: E402
from idea_engine import GENRE_CATALOG  # noqa: E402
from storyboard_gate import StoryboardGateError, storyboard_view  # noqa: E402
from studio_3d import configured_provider as studio_3d_provider, list_models as studio_3d_list  # noqa: E402
from actor_catalog import ActorCatalogError, list_catalog_with_status as actors_catalog_list  # noqa: E402
from blender_stage_export import probe_blender as blender_probe_host  # noqa: E402
from sequence_studio import SequenceError, get_sequence, list_sequences  # noqa: E402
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


def _safe_router_status() -> dict[str, Any]:
    try:
        from cinema_router import router_status
        return router_status()
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def dispatch_get(h: Any, parsed: Any, qs: dict[str, list[str]], srv: Any) -> None:
    """Handle all non-static GET API routes for ConsoleHandler."""
    path = parsed.path
    if path == "/api/live":
        h._json(200, {
            "ok": True,
            "live": True,
            "product": "DUP Presenter Console",
            "ready": False,
        })
        return

    if path == "/api/health":
        h._json(200, {
            "ok": True,
            "live": True,
            "product": "DUP Presenter Console",
            "version": getattr(srv, "CONSOLE_VERSION", "unknown"),
            "git_head": getattr(srv, "CONSOLE_GIT_HEAD", ""),
            "pid": os.getpid(),
            "started_ts": getattr(srv, "STARTED_TS", 0),
            "routes_v2": True,
            "ready": False,
            "honesty": "local studio · localhost Host + Origin guard",
        })
        return

    if path == "/api/scratch":
        h._json(200, {
            "ok": True,
            "ready": False,
            "root": str(ROOT),
            "decks": str(DECKS_DIR),
            "out": str(OUT_DIR),
            "work": str(WORK_DIR),
            "note": "Presenter scratch = repo decks/out/work — ",
        })
        return

    if path == "/api/studio/status":
        realesrgan_info: dict = {"available": False, "reason": "not_checked"}
        try:
            from upscale_images import find_realesrgan
            re_bin, re_reason = find_realesrgan()
            realesrgan_info = {
                "available": re_bin is not None,
                "binary": str(re_bin) if re_bin else "",
                "reason": re_reason or "ready",
            }
        except Exception as exc:
            realesrgan_info = {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
        blender_info: dict = {"available": False}
        try:
            from blender_stage_export import probe_blender
            blender_info = probe_blender()
        except Exception as exc:
            blender_info = {"available": False, "error": str(exc)}
        comfy_info: dict = {"available": False}
        try:
            from comfyui_adapter import probe_comfyui
            comfy_info = probe_comfyui(timeout_sec=1.0)
        except Exception as exc:
            comfy_info = {"available": False, "reason": str(exc)}
        whisper_info: dict = {"available": False}
        try:
            from voice_to_deck import probe_faster_whisper
            whisper_info = probe_faster_whisper()
        except Exception as exc:
            whisper_info = {"available": False, "reason": str(exc)}
        h._json(200, {
            "ok": True,
            "version": getattr(srv, "CONSOLE_VERSION", "unknown"),
            "qa_ceilings": {"standard_mbps": 16, "high_mbps": 24},
            "realesrgan": realesrgan_info,
            "blender": blender_info,
            "comfyui": comfy_info,
            "faster_whisper": whisper_info,
            "anti_reuse": True,
            "ai_router": _safe_router_status(),
        })
        return

    if path == "/api/media/catalog":
        try:
            from media_catalog import media_catalog_status

            offline = (qs.get("offline_only") or ["0"])[0].strip().lower() in {"1", "true", "yes"}
            h._json(200, media_catalog_status(offline_only=offline))
        except Exception as exc:  # noqa: BLE001 — surface catalog errors honestly
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/qa/videos":
        videos = sorted(p.stem for p in OUT_DIR.glob("*.mp4") if p.is_file())
        h._json(200, {"ok": True, "videos": videos})
        return

    if path == "/api/reframe/windows":
        slug = (qs.get("slug") or [""])[0]
        try:
            clean = _valid_slug(slug)
            length = float((qs.get("length") or ["45"])[0])
            clips = int((qs.get("clips") or ["3"])[0])
        except (ValueError, TypeError) as exc:
            h._json(400, {"ok": False, "error": f"invalid reframe query: {exc}"})
            return
        try:
            from reframe_viral import ReframeError, find_viral_windows
            h._json(200, find_viral_windows(OUT_DIR / f"{clean}.mp4", clip_sec=length, top_n=clips))
        except ReframeError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/qa/flags":
        slug = (qs.get("slug") or [""])[0]
        try:
            from visual_qa_frames import VisualQAError, analyze_video_flags
            h._json(200, analyze_video_flags(slug, out_dir=OUT_DIR, work_dir=WORK_DIR))
        except VisualQAError as exc:
            h._json(404, {"ok": False, "error": str(exc)})
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/qa/frames":
        slug = (qs.get("slug") or [""])[0]
        max_f = int((qs.get("limit") or ["8"])[0] or 8)
        try:
            from visual_qa_frames import VisualQAError, extract_qa_frames
            h._json(200, extract_qa_frames(slug, out_dir=OUT_DIR, work_dir=WORK_DIR, max_frames=max_f))
        except VisualQAError as exc:
            h._json(404, {"ok": False, "error": str(exc)})
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/qa/frame-full":
        slug = (qs.get("slug") or [""])[0]
        sec_raw = (qs.get("sec") or [""])[0]
        try:
            from visual_qa_frames import VisualQAError, extract_full_frame
            h._json(200, extract_full_frame(slug, float(sec_raw), out_dir=OUT_DIR, work_dir=WORK_DIR))
        except (VisualQAError, ValueError) as exc:
            h._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/qa/compare":
        before_slug = (qs.get("before") or [""])[0]
        after_slug = (qs.get("after") or [""])[0]
        sec_raw = (qs.get("sec") or ["1.0"])[0]
        try:
            from visual_qa_frames import VisualQAError, compare_qa_videos
            h._json(200, compare_qa_videos(before_slug, after_slug, float(sec_raw), out_dir=OUT_DIR, work_dir=WORK_DIR))
        except (VisualQAError, ValueError) as exc:
            h._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/qa/contact-sheet":
        slug = (qs.get("slug") or [""])[0]
        try:
            from contact_sheet_review import ContactSheetReviewError, load_review

            review = load_review(slug, work_dir=WORK_DIR)
            h._json(200, {"ok": True, **review})
        except ContactSheetReviewError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    qa_frame = re.match(r"^/qa-frame/([A-Za-z0-9_-]{1,80})/((?:frame_\d{2}|full_\d{8})\.jpg)$", path)
    if qa_frame:
        fpath = WORK_DIR / qa_frame.group(1) / "qa_frames" / qa_frame.group(2)
        if not fpath.is_file():
            h._json(404, {"ok": False, "error": "QA frame not found"})
            return
        data = fpath.read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", "image/jpeg")
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return

    if path == "/api/avatar/lab":
        try:
            from avatar_lab import avatar_lab_status

            h._json(200, avatar_lab_status())
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/vendor/schema":
        try:
            from vendor_schema import vendor_schema_status

            h._json(200, vendor_schema_status())
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/cinema/budget":
        try:
            from cinema_api import CinemaApiError, budget_audit

            limit = int((qs.get("limit") or ["40"])[0] or 40)
            h._json(200, budget_audit(limit=limit))
        except (CinemaApiError, ValueError, TypeError) as exc:
            h._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/brands":
        try:
            from brand_kits import BrandKitError, list_brand_kits

            kits = list_brand_kits()
        except BrandKitError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        except Exception as exc:  # noqa: BLE001
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
            return
        h._json(
            200,
            {
                "ok": True,
                "kits": [
                    {
                        "id": k.get("id"),
                        "name": k.get("name"),
                        "theme": k.get("theme"),
                        "aspect": k.get("aspect"),
                    }
                    for k in kits
                ],
            },
        )
        return

    if path == "/api/media/hub":
        query = (qs.get("q") or [""])[0].strip()
        source = (qs.get("source") or ["wikimedia"])[0].strip().lower()
        kind = (qs.get("kind") or ["image"])[0].strip().lower()
        limit = max(1, min(12, int((qs.get("limit") or ["8"])[0] or 8)))
        if not query:
            h._json(400, {"ok": False, "error": "Query parameter 'q' is required"})
            return
        try:
            if source in {"pexels", "pixabay"}:
                from stock_media import StockMediaError, search_stock_items
                try:
                    items = search_stock_items(source, query, kind=kind, limit=limit)
                except StockMediaError as exc:
                    h._json(400, {"ok": False, "error": str(exc)})
                    return
                h._json(200, {"ok": True, "source": source, "kind": kind, "items": items})
                return
            import archive_sources as arch
            fn_map = {
                "nasa": arch.search_nasa,
                "wikimedia": arch.search_wikimedia,
                "openverse": arch.search_openverse,
                "archive_org": arch.search_archive_org,
                "smithsonian": arch.search_smithsonian,
            }
            if source not in fn_map:
                h._json(400, {"ok": False, "error": f"Unknown source {source!r}; allowed: {sorted(list(fn_map) + ['pexels', 'pixabay'])}"})
                return
            items = fn_map[source](query, kind, limit)
            h._json(200, {"ok": True, "source": source, "kind": kind, "items": items})
        except Exception as exc:
            h._json(502, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/music/hub":
        query = (qs.get("q") or [""])[0].strip()
        source = (qs.get("source") or ["freepd"])[0].strip().lower()
        limit = max(1, min(16, int((qs.get("limit") or ["8"])[0] or 8)))
        try:
            from music_hub import MusicHubError, search_freepd, search_freesound
            if source == "freepd":
                items = search_freepd(query, limit=limit)
            elif source == "freesound":
                items = search_freesound(query, limit=limit)
            else:
                h._json(400, {"ok": False, "error": f"Unknown music source {source!r}; allowed: ['freepd', 'freesound']"})
                return
            h._json(200, {"ok": True, "source": source, "items": items})
        except MusicHubError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            h._json(502, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/polyhaven/search":
        query = (qs.get("q") or [""])[0].strip()
        kind = (qs.get("kind") or ["hdris"])[0].strip().lower()
        limit = max(1, min(16, int((qs.get("limit") or ["8"])[0] or 8)))
        try:
            from polyhaven_catalog import PolyHavenError, list_local_polyhaven, search_polyhaven
            items = search_polyhaven(query, kind=kind, limit=limit)
            h._json(200, {"ok": True, "kind": kind, "items": items, "local": list_local_polyhaven()})
        except PolyHavenError as exc:
            h._json(502, {"ok": False, "error": str(exc)})
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/polyhaven/local":
        try:
            from polyhaven_catalog import list_local_polyhaven
            h._json(200, {"ok": True, "items": list_local_polyhaven()})
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/music/catalog":
        try:
            from music_director import MUSIC_CUE_ACTIONS
            from music_library import ALLOWED_MOODS, MUSIC_DIR, scan_music_library
            from sfx_library import LIBRARY_NAMES
            cat = scan_music_library(MUSIC_DIR, write=False)
            h._json(200, {
                "ok": True,
                "tracks": list(cat.get("tracks") or []),
                "allowed_moods": sorted(ALLOWED_MOODS),
                "music_cue_actions": sorted(MUSIC_CUE_ACTIONS),
                "sfx_library": sorted(LIBRARY_NAMES),
            })
        except Exception as exc:
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/preview/resolved":
        # Live preview source: per-slug resolved deck when ?slug= is given, else Studio fallback.
        slug_q = (qs.get("slug", [""])[0] or "").strip()
        per_slug = (
            ROOT / "src" / "generated" / "resolved" / f"{slug_q}.json"
            if slug_q and all(c.isalnum() or c in ("-", "_") for c in slug_q) and len(slug_q) <= 64
            else None
        )
        resolved = per_slug if (per_slug is not None and per_slug.is_file()) else (ROOT / "src" / "generated" / "deck_resolved.json")
        if not resolved.is_file():
            h._json(404, {
                "ok": False,
                "error": "no resolved deck yet: run python scripts/build_deck.py <deck> --skip-tts first",
            })
            return
        try:
            resolved_deck = json.loads(resolved.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            h._json(500, {"ok": False, "error": f"resolved deck unreadable: {type(exc).__name__}"})
            return
        h._json(200, {"ok": True, "deck": resolved_deck})
        return

    if path == "/api/state":
        h._json(200, {
            "ok": True,
            "decks": list_decks(),
            "videos": list_videos(),
            "provider": provider_info(),
            "genres": GENRE_CATALOG,
            "presets": PRESET_CATALOG,
            "job": srv.JOBS.snapshot(),
        })
        return

    if path == "/api/storyboard":
        slug = (qs.get("slug") or [""])[0]
        try:
            slug = _valid_slug(slug)
            view = storyboard_view(slug)
        except (ValueError, StoryboardGateError) as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        h._json(200, {"ok": True, **view, "frames_base": f"/storyboard/{slug}/"})
        return

    sb_frame = re.match(r"^/storyboard/([A-Za-z0-9][A-Za-z0-9_-]{0,63})/([A-Za-z0-9_-]{1,64}\.jpg)$", path)
    if sb_frame:
        fpath = WORK_DIR / sb_frame.group(1) / "storyboard" / sb_frame.group(2)
        if not fpath.is_file():
            h._json(404, {"ok": False, "error": "Frame not found"})
            return
        data = fpath.read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", "image/jpeg")
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return

    if path == "/api/deck":
        slug = (qs.get("slug") or [""])[0]
        try:
            h._json(200, read_deck_detail(slug))
        except (ValueError, FileNotFoundError) as exc:
            h._json(404, {"ok": False, "error": str(exc)})
        return

    if path == "/api/pronunciation":
        from ru_speech import get_latin_ru, load_pronunciation_overrides  # noqa: E402

        h._json(200, {
            "ok": True,
            "overrides": load_pronunciation_overrides(),
            "merged": get_latin_ru(),
        })
        return

    if path.startswith("/video/") and path.endswith(".mp4"):
        slug = path[len("/video/"):-4]
        h._serve_video(slug)
        return

    if path.startswith("/out/"):
        fname = path[len("/out/"):]
        if not re.match(r"^[A-Za-z0-9_-]+(?:\.srt|\.vtt|_thumb\.png|_cover\.png|_chapters\.txt|_post_copy\.md|_metadata\.json|_qa\.json|_visual_credits\.txt)$", fname):
            h._json(400, {"ok": False, "error": "Invalid asset name"})
            return
        fpath = OUT_DIR / fname
        if not fpath.is_file():
            h._json(404, {"ok": False, "error": "Asset not found"})
            return
        ct = "image/png" if fname.endswith(".png") else ("text/vtt; charset=utf-8" if fname.endswith(".vtt") else "text/plain; charset=utf-8")
        data = fpath.read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", ct)
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return

    if path == "/api/assets/inspect":
        qs = parse_qs(parsed.query)
        raw_slug = (qs.get("slug") or [""])[0]
        rel_file = (qs.get("file") or [""])[0]
        try:
            slug = _valid_slug(raw_slug)
            info = inspect_asset(slug, rel_file)
        except (ValueError, AssetStoreError) as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        h._json(200, {"ok": True, "asset": info})
        return

    if path == "/api/assets/search":
        qs = parse_qs(parsed.query)
        q = (qs.get("q") or [""])[0].strip()
        kind = (qs.get("kind") or ["any"])[0]
        try:
            lim = int((qs.get("limit") or ["8"])[0])
        except ValueError:
            lim = 8
        translated_q = q
        translate_warning: str | None = None
        if srv.INTERNET_ENABLED and re.search(r"[а-яА-ЯёЁ]", q):
            _load_user_env_into_os()
            cloud = cloud_llm_config()
            if cloud:
                srv._sync_internet_approvals(True)
                api_key, base_url, cloud_model = cloud
                try:
                    req_body = json.dumps(
                        {
                            "model": cloud_model,
                            "temperature": 0.0,
                            "max_tokens": 30,
                            "messages": [
                                {
                                    "role": "system",
                                    "content": "Translate the user's Russian image search request into 2-4 concise English keywords for Wikimedia/NASA/Openverse. Output ONLY the English keywords, no quotes, no punctuation.",
                                },
                                {"role": "user", "content": q},
                            ],
                        }
                    ).encode("utf-8")
                    req = urllib.request.Request(
                        f"{base_url}/chat/completions",
                        data=req_body,
                        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=12.0) as resp:
                        raw = json.loads(resp.read().decode("utf-8", errors="replace"))
                    cand = str((((raw.get("choices") or [{}])[0].get("message") or {}).get("content")) or "").strip().strip('"\'.,')
                    if cand and len(cand) <= 80:
                        translated_q = cand
                except (OSError, ValueError, KeyError, urllib.error.URLError) as exc:
                    translate_warning = f"{type(exc).__name__}: {exc}"
                    logging.getLogger(__name__).warning(
                        "Archive search query translation failed; using original query: %s",
                        translate_warning,
                    )
        try:
            res = search_free_archives(translated_q, kind=kind, limit=lim)
            if translated_q != q and isinstance(res, dict):
                res["translated_query"] = translated_q
            if translate_warning and isinstance(res, dict):
                res["translate_warning"] = translate_warning
        except AssetStoreError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        h._json(200, res)
        return

    if path == "/api/3d/models":
        h._json(200, {"ok": True, "provider": studio_3d_provider(), "models": studio_3d_list()})
        return

    if path == "/api/sequence":
        slug = (qs.get("slug") or [""])[0].strip()
        try:
            seq = get_sequence(slug) if slug else None
        except SequenceError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        h._json(200, {"ok": True, "sequences": list_sequences(), "sequence": seq})
        return

    if path == "/api/tl/projects":
        h._json(200, {"ok": True, "projects": tl.list_projects()})
        return

    if path == "/api/tl/project":
        slug = (qs.get("slug") or [""])[0].strip()
        try:
            proj = tl.load_project(slug, create=True)
        except tl.TimelineError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        h._json(200, {"ok": True, "project": proj, "projects": tl.list_projects()})
        return

    if path == "/api/tl/job":
        try:
            job = tl.get_job((qs.get("id") or [""])[0])
        except tl.TimelineError as exc:
            h._json(404, {"ok": False, "error": str(exc)})
            return
        h._json(200, {"ok": True, "job": job})
        return

    if path == "/api/tl/recipes":
        import studio_graph
        import studio_recipes

        h._json(200, {"ok": True, "recipes": studio_recipes.list_recipes() + studio_graph.as_recipes(),
                      "node_types": studio_graph.node_schema()})
        return

    if path == "/api/tl/workers":
        h._json(200, {"ok": True, **tl.workers_status()})
        return

    if path == "/api/tl/jobs":
        h._json(200, {"ok": True, "jobs": tl.list_jobs(), "system": tl.system_stats(), "cache": tl.result_cache.stats()})
        return

    if path == "/api/tl/models":
        h._json(200, {"ok": True, "models": tl.list_models3d(), "voices": list(tl.RU_VOICES), "luts": tl.list_luts()})
        return

    if path.startswith("/work/timeline/"):
        rel = path[len("/work/timeline/"):]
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
        return

    if path.startswith("/work/sequence/"):
        rel = path[len("/work/sequence/"):]
        if not re.match(r"^[A-Za-z0-9_-]{1,64}/[A-Za-z0-9_.-]{1,120}\.(?:png|jpg|jpeg|webp|mp4|json)$", rel, re.IGNORECASE) or ".." in rel.split("/"):
            h._json(400, {"ok": False, "error": "Invalid sequence path"})
            return
        seq_root = (WORK_DIR / "sequence").resolve()
        fpath = (seq_root / rel).resolve()
        if seq_root not in fpath.parents or not fpath.is_file():
            h._json(404, {"ok": False, "error": "Sequence file not found"})
            return
        ext = fpath.suffix.lower()
        ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".mp4": "video/mp4", ".json": "application/json; charset=utf-8"}.get(ext, "application/octet-stream")
        data = fpath.read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return

    if path == "/api/3d/export-fbx":
        from studio_3d import Studio3DError, export_glb_as_fbx

        try:
            data, fname = export_glb_as_fbx((qs.get("file") or [""])[0])
        except Studio3DError as exc:
            h._json(400, {"ok": False, "error": str(exc)})
            return
        safe_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", fname)
        h.send_response(200)
        h.send_header("Content-Type", "application/octet-stream")
        h.send_header("Content-Disposition", f'attachment; filename="{safe_name}"')
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return

    if path == "/api/art/gallery":
        try:
            from art_studio import list_art_gallery

            lim = 40
            try:
                lim = int((qs.get("limit") or ["40"])[0])
            except (TypeError, ValueError):
                lim = 40
            h._json(200, list_art_gallery(limit=lim))
        except Exception as exc:  # noqa: BLE001
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/art/styles":
        try:
            from art_restyler import STYLE_PRESETS

            h._json(
                200,
                {
                    "ok": True,
                    "styles": sorted(STYLE_PRESETS.keys()),
                    "count": len(STYLE_PRESETS),
                    "ready": False,
                },
            )
        except Exception as exc:  # noqa: BLE001
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/art/ui-presets":
        try:
            from art_studio import list_ui_design_presets

            h._json(200, list_ui_design_presets())
        except Exception as exc:  # noqa: BLE001
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/art/studio":
        try:
            from image_studio_ops import list_studio_catalog
            from task_router import probe_capabilities

            _load_user_env_into_os()
            caps = probe_capabilities()
            h._json(200, list_studio_catalog(caps=caps))
        except Exception as exc:  # noqa: BLE001
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/art/status":
        try:
            from stock_media import load_media_keys
            from task_router import probe_capabilities

            _load_user_env_into_os()
            keys = load_media_keys()
            pexels = bool(keys.get("PEXELS_API_KEY"))
            pixabay = bool(keys.get("PIXABAY_API_KEY"))
            default_provider = "pexels" if pexels else ("pixabay" if pixabay else "pexels")
            caps = probe_capabilities()
            h._json(
                200,
                {
                    "ok": True,
                    "ready": False,
                    "keys": {
                        "PEXELS_API_KEY": pexels,
                        "PIXABAY_API_KEY": pixabay,
                        "COVERR_API_KEY": bool(keys.get("COVERR_API_KEY")),
                        "FAL_KEY": bool((os.environ.get("FAL_KEY") or "").strip()),
                        "OPENAI_API_KEY": bool((os.environ.get("OPENAI_API_KEY") or "").strip()),
                        "POLLINATIONS_API_KEY": bool(
                            (
                                os.environ.get("POLLINATIONS_API_KEY")
                                or os.environ.get("POLLINATIONS_KEY")
                                or ""
                            ).strip()
                        ),
                        "HF_TOKEN": bool(
                            (
                                os.environ.get("HF_TOKEN")
                                or os.environ.get("HUGGINGFACE_HUB_TOKEN")
                                or ""
                            ).strip()
                        ),
                        "TRIPO_API_KEY": bool((os.environ.get("TRIPO_API_KEY") or "").strip()),
                    },
                    "features": {
                        "edit": True,
                        "smart_router": True,
                        "compose_multi": True,
                        "compose_backend": "fal-ai/flux-pro/kontext/multi",
                        "upscale": True,
                        "restyle": True,
                        "save_delete": True,
                        "max_compose_images": 4,
                    },
                    "capabilities": caps,
                    "default_stock_provider": default_provider,
                    "honesty": (
                        "Key + capability probe only — not PASS / soak. "
                        "Smart router picks one path; Imagine never auto-runs."
                    ),
                },
            )
        except Exception as exc:  # noqa: BLE001
            h._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})
        return

    if path == "/api/actors/catalog":
        try:
            cat = actors_catalog_list(ensure_starters=True)
        except ActorCatalogError as exc:
            h._json(500, {"ok": False, "error": str(exc)})
            return
        h._json(200, {"ok": True, **cat, "blender": blender_probe_host()})
        return

    if path == "/api/internet":
        h._json(200, srv._internet_status_payload(force_probe=("force" in parsed.query)))
        return

    if path == "/api/power":
        payload = srv.power_mode.status()
        payload["internet_state"] = srv._internet_status_payload(force_probe=("force" in parsed.query))
        h._json(200, payload)
        return

    if path.startswith("/voice/") and path.endswith(".wav"):
        parts = path[len("/voice/"):-4].split("/")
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
        data = wpath.read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", "audio/wav")
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return

    if path.startswith("/work/blender/"):
        rel = path[len("/work/blender/"):]
        if not re.match(r"^[A-Za-z0-9_-]{1,80}/[A-Za-z0-9_.-]{1,120}\.(?:png|mp4|json)$", rel, re.IGNORECASE) or ".." in rel.split("/"):
            h._json(400, {"ok": False, "error": "Invalid blender output path"})
            return
        blender_root = (WORK_DIR / "blender").resolve()
        fpath = (blender_root / rel).resolve()
        if blender_root not in fpath.parents or not fpath.is_file():
            h._json(404, {"ok": False, "error": "Blender output file not found"})
            return
        ext = fpath.suffix.lower()
        ctype = {".png": "image/png", ".mp4": "video/mp4", ".json": "application/json; charset=utf-8"}.get(ext, "application/octet-stream")
        data = fpath.read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return

    if path.startswith("/public/"):
        rel = path[len("/public/"):]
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
        data = fpath.read_bytes()
        h.send_response(200)
        h.send_header("Content-Type", ct_map.get(ext, "application/octet-stream"))
        h.send_header("Content-Length", str(len(data)))
        h.send_header("Cache-Control", "no-store")
        h.end_headers()
        h.wfile.write(data)
        return

    h._json(404, {"ok": False, "error": "Not found"})
