"""OpenTimelineIO (.otio) exporter for DUP Presenter decks (fail-closed, zero external dependencies).

Produces standard OpenTimelineIO ``Timeline.1`` JSON timelines compatible with DaVinci Resolve,
Adobe Premiere Pro (OTIO plugin), Kdenlive, Final Cut workflows, and the Python ``opentimelineio``
library.

Timing source honesty:
  - ``resolved``: uses exact frame counts, narration WAV paths, captions, and music from
    ``src/generated/deck_resolved.json`` ONLY when that file matches the requested deck (matching
    ``source_deck_sha256`` or ``slug``). Stale resolved data from another deck is never silently mixed in.
  - ``estimated``: falls back to explicit ``slide.duration_sec`` or ``deck_doctor.estimate_speech_sec``
    when no matching resolved file exists (unless ``require_resolved=True``, which fails closed).

CLI:
    python scripts/export_otio.py decks/<slug>.json [--out out/<slug>.otio] [--overwrite] [--require-resolved]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

OUT_DIR = ROOT / "out"
PUBLIC_DIR = ROOT / "public"
RESOLVED_JSON = ROOT / "src" / "generated" / "deck_resolved.json"

DEFAULT_FPS = 30.0
MARKER_COLORS: dict[str, str] = {
    "hero_3d": "CYAN",
    "outro_3d": "MAGENTA",
    "kpi": "GREEN",
    "timeline": "BLUE",
    "cinema_clip": "ORANGE",
    "model_3d": "PURPLE",
    "code": "YELLOW",
    "ui_recording": "RED",
    "bento_grid": "CYAN",
    "device_showcase": "BLUE",
    "animated_chart": "GREEN",
    "cinema_stage": "MAGENTA",
    "before_after": "ORANGE",
    "brain_graph_3d": "YELLOW",
    "silicon_inside_3d": "GREEN",
}


class OTIOExportError(ValueError):
    """Raised when a deck cannot be safely exported to OpenTimelineIO."""


def _rational_time(value: float, rate: float) -> dict[str, Any]:
    if rate <= 0:
        raise OTIOExportError(f"Invalid OTIO frame rate: {rate}")
    return {
        "OTIO_SCHEMA": "RationalTime.1",
        "rate": float(rate),
        "value": float(value),
    }


def _time_range(start: float, duration: float, rate: float) -> dict[str, Any]:
    if duration <= 0:
        raise OTIOExportError(f"OTIO TimeRange duration must be > 0, got {duration}")
    return {
        "OTIO_SCHEMA": "TimeRange.1",
        "duration": _rational_time(duration, rate),
        "start_time": _rational_time(start, rate),
    }


def _external_ref(path: Path, available_duration_frames: float, rate: float, *, name: str = "") -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "ExternalReference.1",
        "metadata": {},
        "name": name or path.name,
        "available_range": _time_range(0.0, max(1.0, available_duration_frames), rate),
        "target_url": path.resolve().as_uri(),
    }


def _missing_ref(name: str, *, metadata: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "MissingReference.1",
        "metadata": metadata or {},
        "name": name,
        "available_range": None,
    }


def _marker(
    name: str,
    start_frame: float,
    duration_frames: float,
    rate: float,
    *,
    color: str = "CYAN",
    comment: str = "",
    metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "Marker.2",
        "color": color,
        "comment": comment,
        "marked_range": _time_range(start_frame, max(1.0, duration_frames), rate),
        "metadata": metadata or {},
        "name": name,
    }


def _gap(duration_frames: float, rate: float, *, name: str = "") -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "Gap.1",
        "effects": [],
        "enabled": True,
        "markers": [],
        "metadata": {},
        "name": name,
        "source_range": _time_range(0.0, duration_frames, rate),
    }


def _transition(in_frames: int, out_frames: int, rate: float, *, style: str = "fade") -> dict[str, Any]:
    return {
        "OTIO_SCHEMA": "Transition.1",
        "in_offset": _rational_time(float(in_frames), rate),
        "out_offset": _rational_time(float(out_frames), rate),
        "metadata": {"dup_presenter": {"transition_style": style}},
        "name": f"Transition ({style})",
        "transition_type": "SMPTE_Dissolve",
    }


def _load_matching_resolved(deck_path: Path, deck: dict[str, Any], resolved_path: Path) -> dict[str, Any] | None:
    """Return per-slug or shared deck_resolved.json ONLY if it belongs to this exact deck."""
    candidates: list[Path] = []
    slug = str(deck.get("slug") or "").strip()
    if resolved_path == RESOLVED_JSON and slug and all(c.isalnum() or c in ("-", "_") for c in slug):
        candidates.append(resolved_path.parent / "resolved" / f"{slug}.json")
    candidates.append(resolved_path)

    raw_sha = hashlib.sha256(deck_path.read_bytes()).hexdigest()
    deck_ids = [s.get("id") for s in (deck.get("slides") or []) if isinstance(s, dict)]
    for cand in candidates:
        if not cand.is_file():
            continue
        try:
            resolved = json.loads(cand.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(resolved, dict) or not isinstance(resolved.get("slides"), list):
            continue
        recorded_sha = resolved.get("source_deck_sha256")
        if isinstance(recorded_sha, str) and recorded_sha:
            if recorded_sha == raw_sha:
                return resolved
            continue
        if resolved.get("slug") != deck.get("slug"):
            continue
        res_ids = [s.get("id") for s in (resolved.get("slides") or []) if isinstance(s, dict)]
        if deck_ids == res_ids:
            return resolved
    return None


def _estimate_slide_frames(slide: dict[str, Any], lang: str, fps: float) -> int:
    from deck_doctor import estimate_speech_sec

    dur = slide.get("duration_sec")
    if isinstance(dur, (int, float)) and dur > 0:
        sec = float(dur)
    else:
        text = str(slide.get("voice_text") or "").strip()
        if not text and slide.get("type") == "cinema_stage":
            turns = (slide.get("cinema_stage") or {}).get("turns") or []
            text = " ".join(str(t.get("text") or "") for t in turns if isinstance(t, dict)).strip()
        words = len(text.split()) if text else 8
        sec = float(math.ceil(estimate_speech_sec(words, lang)) + 1)
    return max(int(round(fps)), int(round(sec * fps)))


def validate_otio_document(doc: dict[str, Any]) -> None:
    """Fail-closed structural validation of an OpenTimelineIO Timeline.1 dictionary."""
    if not isinstance(doc, dict) or doc.get("OTIO_SCHEMA") != "Timeline.1":
        raise OTIOExportError("OTIO root must have OTIO_SCHEMA == 'Timeline.1'")
    gst = doc.get("global_start_time")
    if not isinstance(gst, dict) or gst.get("OTIO_SCHEMA") != "RationalTime.1" or float(gst.get("rate", 0)) <= 0:
        raise OTIOExportError("OTIO global_start_time must be a valid RationalTime.1 with rate > 0")
    tracks = doc.get("tracks")
    if not isinstance(tracks, dict) or tracks.get("OTIO_SCHEMA") != "Stack.1":
        raise OTIOExportError("OTIO tracks must be a Stack.1")
    children = tracks.get("children")
    if not isinstance(children, list) or not children:
        raise OTIOExportError("OTIO timeline must contain at least one Track.1")
    for idx, tr in enumerate(children):
        if not isinstance(tr, dict) or tr.get("OTIO_SCHEMA") != "Track.1":
            raise OTIOExportError(f"tracks.children[{idx}] is not a Track.1")
        if tr.get("kind") not in {"Video", "Audio"}:
            raise OTIOExportError(f"tracks.children[{idx}] has invalid kind {tr.get('kind')!r}")
        for item in tr.get("children") or []:
            schema = item.get("OTIO_SCHEMA") if isinstance(item, dict) else None
            if schema not in {"Clip.2", "Gap.1", "Transition.1"}:
                raise OTIOExportError(f"Unsupported OTIO track item schema: {schema!r}")
            if schema in {"Clip.2", "Gap.1"}:
                sr = item.get("source_range")
                if not isinstance(sr, dict) or sr.get("OTIO_SCHEMA") != "TimeRange.1":
                    raise OTIOExportError(f"{schema} missing valid TimeRange.1 source_range")
                dur = float((sr.get("duration") or {}).get("value", 0))
                if dur <= 0:
                    raise OTIOExportError(f"{schema} has non-positive duration: {dur}")


def build_otio_timeline(
    deck_path: Path,
    *,
    resolved_path: Path | None = None,
    out_dir: Path | None = None,
    public_dir: Path | None = None,
    require_resolved: bool = False,
    include_music: bool = True,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build an OpenTimelineIO ``Timeline.1`` document and summary metadata for a deck.

    Returns ``(otio_doc, summary)``. Never writes to disk.
    """
    deck_path = Path(deck_path).resolve()
    if not deck_path.is_file():
        raise OTIOExportError(f"Deck file not found: {deck_path}")
    try:
        deck = json.loads(deck_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise OTIOExportError(f"Cannot parse deck JSON {deck_path}: {exc}") from exc
    if not isinstance(deck, dict) or not isinstance(deck.get("slides"), list) or not deck["slides"]:
        raise OTIOExportError("Deck must be a JSON object with a non-empty 'slides' list")

    slug = str(deck.get("slug") or deck_path.stem).strip()
    if not slug:
        raise OTIOExportError("Deck slug cannot be empty")

    res_path = Path(resolved_path) if resolved_path is not None else RESOLVED_JSON
    o_dir = Path(out_dir) if out_dir is not None else OUT_DIR
    p_dir = Path(public_dir) if public_dir is not None else PUBLIC_DIR

    resolved = _load_matching_resolved(deck_path, deck, res_path)
    if resolved is None and require_resolved:
        raise OTIOExportError(
            f"require_resolved=True, but {res_path} does not exist or does not match deck {slug!r}; "
            "run build_deck.py first."
        )

    timing_source = "resolved" if resolved is not None else "estimated"
    source = resolved if resolved is not None else deck
    fps = float(source.get("fps", DEFAULT_FPS))
    lang = str(source.get("lang", "en"))
    slides = source.get("slides") or []

    tr_cfg = source.get("transition") or {}
    tr_style = str(source.get("transition_style") or tr_cfg.get("style", "fade"))
    tr_frames = int(source.get("transition_frames") or tr_cfg.get("frames", 12))
    if tr_style == "none":
        tr_frames = 0

    rendered_mp4 = o_dir / f"{slug}.mp4"
    has_rendered_mp4 = rendered_mp4.is_file()

    # Compute exact frame spans per slide.
    slide_spans: list[tuple[dict[str, Any], int, int]] = []
    cursor = 0
    for idx, slide in enumerate(slides):
        if not isinstance(slide, dict):
            raise OTIOExportError(f"Slide at index {idx} is not an object")
        if timing_source == "resolved" and isinstance(slide.get("duration_sec"), (int, float)):
            dur_frames = max(1, int(round(float(slide["duration_sec"]) * fps)))
            start_frame = (
                int(round(float(slide["start_sec"]) * fps))
                if isinstance(slide.get("start_sec"), (int, float))
                else cursor
            )
        else:
            dur_frames = _estimate_slide_frames(slide, lang, fps)
            start_frame = cursor
        slide_spans.append((slide, start_frame, dur_frames))
        cursor = max(cursor + dur_frames, start_frame + dur_frames)

    total_frames = int(source.get("total_frames") or cursor)
    total_frames = max(total_frames, cursor, 1)

    video_children: list[dict[str, Any]] = []
    audio_children: list[dict[str, Any]] = []
    timeline_markers: list[dict[str, Any]] = []
    audio_cursor = 0
    video_clip_count = 0
    audio_clip_count = 0

    for idx, (slide, start_frame, dur_frames) in enumerate(slide_spans):
        sid = str(slide.get("id") or f"s{idx + 1}")
        stype = str(slide.get("type") or "slide")
        title = str(slide.get("title") or sid).strip()
        clip_name = f"{sid} · {title}" if title != sid else sid
        color = MARKER_COLORS.get(stype, "CYAN")
        voice_text = str(slide.get("voice_text") or "").strip()

        # Chapter marker on timeline Stack.1
        timeline_markers.append(
            _marker(
                clip_name,
                float(start_frame),
                1.0,
                fps,
                color=color,
                comment=voice_text[:280],
                metadata={"dup_presenter": {"slide_id": sid, "slide_type": stype}},
            )
        )

        # Video clip (V1): references rendered MP4 slice when available, else MissingReference with slide metadata.
        if has_rendered_mp4:
            v_ref = _external_ref(rendered_mp4, float(total_frames), fps, name=rendered_mp4.name)
            v_source_range = _time_range(float(start_frame), float(dur_frames), fps)
        else:
            v_ref = _missing_ref(
                f"{slug}/{sid}",
                metadata={"dup_presenter": {"slide_id": sid, "slide_type": stype, "title": title}},
            )
            v_source_range = _time_range(0.0, float(dur_frames), fps)

        v_clip = {
            "OTIO_SCHEMA": "Clip.2",
            "active_media_reference_key": "DEFAULT_MEDIA",
            "effects": [],
            "enabled": True,
            "markers": [
                _marker(
                    f"[{stype}] {title}",
                    0.0,
                    1.0,
                    fps,
                    color=color,
                    comment=voice_text[:280],
                )
            ],
            "media_references": {"DEFAULT_MEDIA": v_ref},
            "metadata": {
                "dup_presenter": {
                    "slide_id": sid,
                    "slide_type": stype,
                    "title": title,
                    "theme": source.get("theme", "neon_cyber"),
                }
            },
            "name": clip_name,
            "source_range": v_source_range,
        }
        video_children.append(v_clip)
        video_clip_count += 1

        # Add dissolve transition between slides when enabled and fits inside both clips
        if tr_frames >= 2 and idx < len(slide_spans) - 1:
            half = min(tr_frames // 2, dur_frames // 2, slide_spans[idx + 1][2] // 2)
            if half >= 1:
                video_children.append(_transition(half, half, fps, style=tr_style))

        # Audio track (A1): align with slide start + voice_delay_sec, applying J-cut / L-cut overlaps
        delay_frames = int(round(float(slide.get("voice_delay_sec") or 0.0) * fps))
        j_lead_sec = max(0.0, min(1.5, float(slide.get("audio_lead_sec") or 0.0)))
        l_lag_sec = max(0.0, min(1.5, float(slide.get("audio_lag_sec") or 0.0)))
        lead_frames = int(round(j_lead_sec * fps))
        lag_frames = int(round(l_lag_sec * fps))
        target_audio_start = max(audio_cursor, start_frame + max(0, delay_frames) - lead_frames)
        eff_lead_frames = max(0, (start_frame + max(0, delay_frames)) - target_audio_start)
        if target_audio_start > audio_cursor:
            audio_children.append(_gap(float(target_audio_start - audio_cursor), fps, name=f"gap_before_{sid}"))
            audio_cursor = target_audio_start

        voice_rel = str(slide.get("voice_file") or "").strip()
        voice_abs = (p_dir / voice_rel) if voice_rel else None
        a_dur = max(1, dur_frames - max(0, delay_frames) + eff_lead_frames + lag_frames)
        if voice_abs is not None and voice_abs.is_file():
            a_ref = _external_ref(voice_abs, float(a_dur), fps, name=voice_abs.name)
        else:
            a_ref = _missing_ref(
                voice_rel or f"voice/{slug}_{sid}.wav",
                metadata={"dup_presenter": {"slide_id": sid, "voice_text": voice_text[:280]}},
            )
        audio_children.append(
            {
                "OTIO_SCHEMA": "Clip.2",
                "active_media_reference_key": "DEFAULT_MEDIA",
                "effects": [],
                "enabled": True,
                "markers": [],
                "media_references": {"DEFAULT_MEDIA": a_ref},
                "metadata": {
                    "dup_presenter": {
                        "slide_id": sid,
                        "voice_file": voice_rel or None,
                        "j_cut_lead_sec": round(eff_lead_frames / fps, 3),
                        "l_cut_lag_sec": round(lag_frames / fps, 3),
                    }
                },
                "name": f"VO · {sid}",
                "source_range": _time_range(0.0, float(a_dur), fps),
            }
        )
        audio_clip_count += 1
        audio_cursor += a_dur

    tracks_list: list[dict[str, Any]] = [
        {
            "OTIO_SCHEMA": "Track.1",
            "children": video_children,
            "effects": [],
            "enabled": True,
            "kind": "Video",
            "markers": [],
            "metadata": {"dup_presenter": {"role": "slides"}},
            "name": "V1 · Slides",
            "source_range": None,
        },
        {
            "OTIO_SCHEMA": "Track.1",
            "children": audio_children,
            "effects": [],
            "enabled": True,
            "kind": "Audio",
            "markers": [],
            "metadata": {"dup_presenter": {"role": "voiceover"}},
            "name": "A1 · Voiceover",
            "source_range": None,
        },
    ]

    # Optional A2 music / ambient track
    if include_music:
        bed_rel = str(source.get("music_file") or source.get("ambient_file") or "").strip()
        if bed_rel:
            bed_abs = p_dir / bed_rel
            bed_ref = (
                _external_ref(bed_abs, float(total_frames), fps, name=bed_abs.name)
                if bed_abs.is_file()
                else _missing_ref(bed_rel)
            )
            tracks_list.append(
                {
                    "OTIO_SCHEMA": "Track.1",
                    "children": [
                        {
                            "OTIO_SCHEMA": "Clip.2",
                            "active_media_reference_key": "DEFAULT_MEDIA",
                            "effects": [],
                            "enabled": True,
                            "markers": [],
                            "media_references": {"DEFAULT_MEDIA": bed_ref},
                            "metadata": {"dup_presenter": {"bed_file": bed_rel}},
                            "name": "Music / Ambient Bed",
                            "source_range": _time_range(0.0, float(total_frames), fps),
                        }
                    ],
                    "effects": [],
                    "enabled": True,
                    "kind": "Audio",
                    "markers": [],
                    "metadata": {"dup_presenter": {"role": "music_bed"}},
                    "name": "A2 · Music & Ambient",
                    "source_range": None,
                }
            )

    doc: dict[str, Any] = {
        "OTIO_SCHEMA": "Timeline.1",
        "global_start_time": _rational_time(0.0, fps),
        "metadata": {
            "dup_presenter": {
                "slug": slug,
                "deck_file": str(deck_path),
                "timing_source": timing_source,
                "aspect": source.get("aspect", "16:9"),
                "theme": source.get("theme", "neon_cyber"),
                "rendered_mp4_linked": has_rendered_mp4,
            }
        },
        "name": str(source.get("title") or slug),
        "tracks": {
            "OTIO_SCHEMA": "Stack.1",
            "children": tracks_list,
            "effects": [],
            "enabled": True,
            "markers": timeline_markers,
            "metadata": {},
            "name": "tracks",
            "source_range": None,
        },
    }
    validate_otio_document(doc)

    summary = {
        "slug": slug,
        "fps": fps,
        "total_frames": total_frames,
        "total_seconds": round(total_frames / fps, 3),
        "timing_source": timing_source,
        "rendered_mp4_linked": has_rendered_mp4,
        "video_clips": video_clip_count,
        "audio_clips": audio_clip_count,
        "markers": len(timeline_markers),
        "tracks": len(tracks_list),
    }
    return doc, summary


def export_otio(
    deck_path: Path,
    out_path: Path | None = None,
    *,
    overwrite: bool = False,
    require_resolved: bool = False,
    include_music: bool = True,
    resolved_path: Path | None = None,
    out_dir: Path | None = None,
    public_dir: Path | None = None,
) -> dict[str, Any]:
    """Export a DUP Presenter deck to a validated OpenTimelineIO ``.otio`` file."""
    doc, summary = build_otio_timeline(
        deck_path,
        resolved_path=resolved_path,
        out_dir=out_dir,
        public_dir=public_dir,
        require_resolved=require_resolved,
        include_music=include_music,
    )
    o_dir = Path(out_dir) if out_dir is not None else OUT_DIR
    target = Path(out_path) if out_path is not None else (o_dir / f"{summary['slug']}.otio")
    if target.suffix.lower() != ".otio":
        raise OTIOExportError(f"Output path must end with .otio, got {target.name!r}")
    if target.exists() and not overwrite:
        raise OTIOExportError(f"Refusing to overwrite existing OTIO file: {target} (pass overwrite=True)")

    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(doc, ensure_ascii=False, indent=2) + "\n"
    tmp = target.with_suffix(".otio.tmp")
    tmp.write_text(payload, encoding="utf-8")
    tmp.replace(target)

    return {
        "ok": True,
        "path": str(target.resolve()),
        "bytes": target.stat().st_size,
        **summary,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export a DUP Presenter deck to OpenTimelineIO (.otio)")
    parser.add_argument("deck", help="Path to deck JSON (e.g. decks/dup-protocol.json)")
    parser.add_argument("--out", default=None, help="Output .otio path (default: out/<slug>.otio)")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite an existing .otio file")
    parser.add_argument(
        "--require-resolved",
        action="store_true",
        help="Fail closed unless src/generated/deck_resolved.json matches this deck",
    )
    parser.add_argument("--no-music", action="store_true", help="Omit A2 music/ambient track")
    args = parser.parse_args(argv)

    try:
        res = export_otio(
            Path(args.deck),
            Path(args.out) if args.out else None,
            overwrite=args.overwrite,
            require_resolved=args.require_resolved,
            include_music=not args.no_music,
        )
    except OTIOExportError as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 2
    print(
        f"[otio] wrote {res['path']} ({res['tracks']} tracks, {res['video_clips']} video clips, "
        f"{res['markers']} markers, timing={res['timing_source']}, {res['total_seconds']}s @ {res['fps']}fps)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
