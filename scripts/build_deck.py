"""DUP Presenter — fail-closed deck validator, local Silero TTS builder (RU v5 / EN v3),
SRT/VTT caption generator, podcast 2-voice mixer, thumbnail & MP4 renderer.

Usage:
    python scripts/build_deck.py decks/dup_labs.json
    python scripts/build_deck.py decks/dup_labs.json --render
"""

from __future__ import annotations

import argparse
import copy
import html
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, NoReturn
from xml.sax.saxutils import escape

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SILERO_MODELS = {
    "ru": ("https://models.silero.ai/models/tts/ru/v5_ru.pt", ROOT / "models" / "silero" / "v5_ru.pt"),
    "en": ("https://models.silero.ai/models/tts/en/v3_en.pt", ROOT / "models" / "silero" / "v3_en.pt"),
}
VOICE_PEAK_CEILING_DBFS = -1.0
VOICE_TARGET_RMS_DBFS = -18.0
VOICE_HIGHPASS_HZ = 70.0
PUBLIC_DIR = ROOT / "public"
VOICE_DIR = PUBLIC_DIR / "voice"
RESOLVED_JSON = ROOT / "src" / "generated" / "deck_resolved.json"
SR = 48000

ALLOWED_TYPES = {
    "hero_3d",
    "code_split",
    "screen_split",
    "ui_recording",
    "arch_flow",
    "outro_3d",
    "timeline",
    "terminal",
    "kpi",
    "quote",
    "ledger_layers",
    "tx_journey",
    "mesh_network",
    "protocol_cosmos",
    "versus_split",
    "chart_story",
    "stat_burst",
    "broll_cinematic",
    "cinema_clip",
    "radar_arena",
    "radar_heart_3d",
    "model_3d",
    "bento_grid",
    "device_showcase",
    "animated_chart",
    "cinema_stage",
    "before_after",
    "universe_inside_3d",
    "brain_graph_3d",
    "silicon_inside_3d",
}
ALLOWED_UNIVERSE_3D_SCENES = frozenset({
    "u0_genesis_universe",
    "u1_protocol_l1",
    "u2_presenter_studio",
    "u3_market_radar",
    "u4_trust_plane",
    "u5_dup_lab",
    "u6_policy_gate",
    "u7_experimental_lab",
    "u8_evidence_graph",
    "u9_convergence",
    "u10_constellation_15",
    "u11_presenter_finale",
})
ALLOWED_DECK_FLOOR_STYLES = frozenset({
    "obsidian_plinth",
    "glass_deck",
    "techno_circuit",
    "reactor_pit",
    "cinema_live",
})
ALLOWED_RADAR_ARENA_MODES = frozenset({"core_army", "live_candles", "trap_gauntlet", "integer_vault"})
ALLOWED_RADAR_HEART_SCENES = frozenset({
    "core_birth",
    "emblem_ingest",
    "emblem_mtf_score",
    "emblem_runners",
    "emblem_stop_cut",
    "emblem_traps",
    "emblem_integer",
    "emblem_recovery",
    "constellation_radar",
    "presenter_core",
})
QUOTE_MAX_CHARS = 220
# ui_recording clips come from scripts/record_ui.py and live in public/ui_recordings/ (gitignored).
UI_RECORDING_SRC_RE = re.compile(r"ui_recordings/[a-z0-9][a-z0-9_-]{0,60}\.mp4")

ALLOWED_CINEMA_VIDEO_EXTS = frozenset({".mp4", ".webm", ".mov"})
ALLOWED_CINEMA_IMAGE_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp"})
ALLOWED_SFX_EXTS = frozenset({".wav", ".mp3", ".ogg", ".m4a", ".flac"})
ALLOWED_CINEMA_GRADES = frozenset({"none", "cinema_warm", "cinema_cold", "noir", "vivid"})
ALLOWED_AUDIO_VIZ = frozenset({"off", "bars"})
DEFAULT_RENDER_CRF = 16
DRAFT_RENDER_CRF = 26
DRAFT_RENDER_SCALE = 0.5
SCALE_MIN = 1.0
SCALE_MAX = 2.0
CRF_MIN = 14
CRF_MAX = 32


def _media_duration_sec(path: Path) -> float:
    """Duration of a media file via ffprobe. Fail-closed: a missing file or unreadable duration raises."""
    from audio_fx import find_ffprobe

    if not path.is_file():
        raise DeckValidationError(f"media file not found: {path}")
    cmd = [str(find_ffprobe()), "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        duration = float(proc.stdout.strip())
    except ValueError as exc:
        raise DeckValidationError(f"ffprobe could not read duration of {path}: {proc.stderr[-300:]}") from exc
    if proc.returncode != 0 or duration <= 0:
        raise DeckValidationError(f"ffprobe failed on {path} (exit {proc.returncode})")
    return duration


def _media_has_audio(path: Path) -> bool:
    """Check via ffprobe whether a media file contains at least one audio stream (fail-closed on unreadable file)."""
    from audio_fx import find_ffprobe

    if not path.is_file():
        raise DeckValidationError(f"media file not found: {path}")
    cmd = [
        str(find_ffprobe()),
        "-v", "error",
        "-select_streams", "a",
        "-show_entries", "stream=codec_type",
        "-of", "default=nw=1:nk=1",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise DeckValidationError(f"ffprobe failed checking audio stream on {path} (exit {proc.returncode})")
    return bool(proc.stdout.strip())


def _is_number(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _validate_safe_public_rel(value: object, field: str, sid: str) -> str:
    if (
        not isinstance(value, str)
        or not value.strip()
        or ".." in value
        or ":" in value
        or value.startswith(("/", "\\"))
    ):
        raise DeckValidationError(f"Slide {sid}: {field} must be a safe relative path under public/")
    rel = value.strip().replace("\\", "/")
    public_root = PUBLIC_DIR.resolve()
    full = (PUBLIC_DIR / rel).resolve()
    try:
        full.relative_to(public_root)
    except ValueError as exc:
        raise DeckValidationError(
            f"Slide {sid}: {field} escapes public/ after resolve ({rel!r})"
        ) from exc
    return rel


def _validate_cinema_media_params(
    obj: dict,
    field_prefix: str,
    sid: str,
    *,
    kind: str,
    clip_dur: float | None,
    clip_path: Path | None,
    check_assets: bool,
) -> None:
    if "zoom" in obj and obj["zoom"] is not None:
        z = obj["zoom"]
        if not _is_number(z) or not (1.0 <= float(z) <= 1.5):
            raise DeckValidationError(f"Slide {sid}: {field_prefix}.zoom must be in [1.0, 1.5]")
    for pan_key in ("pan_x", "pan_y"):
        if pan_key in obj and obj[pan_key] is not None:
            pv = obj[pan_key]
            if not _is_number(pv) or not (-160.0 <= float(pv) <= 160.0):
                raise DeckValidationError(f"Slide {sid}: {field_prefix}.{pan_key} must be in [-160, 160]")

    if kind == "image":
        for bad_k in ("start_sec", "end_sec", "playback_rate"):
            if obj.get(bad_k) is not None:
                raise DeckValidationError(f"Slide {sid}: {field_prefix}.{bad_k} is only valid for video shots")
        av = obj.get("audio_volume")
        if av is not None and (not _is_number(av) or float(av) != 0.0):
            raise DeckValidationError(f"Slide {sid}: {field_prefix}.audio_volume cannot be non-zero for an image shot")
        return

    start_sec = 0.0
    if obj.get("start_sec") is not None:
        if not _is_number(obj["start_sec"]) or float(obj["start_sec"]) < 0.0:
            raise DeckValidationError(f"Slide {sid}: {field_prefix}.start_sec must be >= 0")
        start_sec = float(obj["start_sec"])
        if clip_dur is not None and start_sec >= clip_dur:
            raise DeckValidationError(
                f"Slide {sid}: {field_prefix}.start_sec ({start_sec}s) must be < clip duration ({clip_dur}s)"
            )
    if obj.get("end_sec") is not None:
        if not _is_number(obj["end_sec"]) or float(obj["end_sec"]) <= start_sec:
            raise DeckValidationError(f"Slide {sid}: {field_prefix}.end_sec must be > start_sec ({start_sec})")
        end_sec = float(obj["end_sec"])
        if clip_dur is not None and end_sec > clip_dur + 0.15:
            raise DeckValidationError(
                f"Slide {sid}: {field_prefix}.end_sec ({end_sec}s) exceeds clip duration ({clip_dur}s)"
            )
    if obj.get("playback_rate") is not None:
        pr = obj["playback_rate"]
        if not _is_number(pr) or not (0.25 <= float(pr) <= 2.0):
            raise DeckValidationError(f"Slide {sid}: {field_prefix}.playback_rate must be in [0.25, 2.0]")
    if obj.get("audio_volume") is not None:
        av = obj["audio_volume"]
        if not _is_number(av) or not (0.0 <= float(av) <= 1.0):
            raise DeckValidationError(f"Slide {sid}: {field_prefix}.audio_volume must be in [0.0, 1.0]")
        if float(av) > 0.0 and check_assets and clip_path is not None:
            if not _media_has_audio(clip_path):
                raise DeckValidationError(
                    f"Slide {sid}: {field_prefix}.audio_volume={av} requested, but clip has no audio stream: {clip_path}"
                )
from theme_catalog import THEME_IDS  # noqa: E402
from broadcast_encode import UHD_H264_LEVEL  # noqa: E402
from hw_accel import (  # noqa: E402
    HW_ACCEL_ENV,
    HW_ACCEL_MODES,
    auto_remotion_concurrency,
    default_hw_accel_mode,
)
from render_quality import (  # noqa: E402
    HQ_BUFSIZE,
    HQ_CAS_STRENGTH,
    HQ_DEBAND_FILTER,
    HQ_FINAL_CRF,
    HQ_FINAL_PRESET,
    HQ_MAXRATE,
    UHD_BUFSIZE,
    UHD_MAXRATE,
    RenderQualityError,
    assert_hq_disk_budget,
    assert_hq_filters,
    hq_intermediate_job_fields,
    resolve_render_quality,
    uhd_frame_size,
    validate_render_block,
)
from edge_engine import (  # noqa: E402
    EDGE_RU_VOICES,
    EDGE_VOICES,
    EdgeEngineError,
    edge_allowed,
    edge_available,
    synth_edge_with_timings,
)
from tts_adapters import (  # noqa: E402
    TTSAdapterError,
    is_adapter_speaker,
    is_cloud_speaker,
    parse_speaker,
    synth_adapter_speaker,
)
from audio_fx import (  # noqa: E402
    WordTimingUnavailable,
    build_word_captions,
    transcribe_word_events,
    detect_speech_windows,
    ensure_sfx_files,
    normalize_mp4_loudness,
)
from sfx_library import LIBRARY_NAMES as SFX_LIBRARY_NAMES, SfxLibraryError, resolve_deck_sfx  # noqa: E402
from music_director import MusicDirectorError, render_music_score, validate_music_cue  # noqa: E402
from actor_catalog import (  # noqa: E402
    ALLOWED_STAGE_CAMERAS,
    ALLOWED_STAGE_EMOTIONS,
    ALLOWED_STAGE_GAZE,
    ALLOWED_STAGE_LIGHTING,
    ALLOWED_STAGE_SLOTS,
    DEFAULT_SLOTS_BY_COUNT,
    ActorCatalogError,
    compute_lip_envelope,
    ensure_starter_assets,
    resolve_actor_entry,
    resolve_stage_entry,
)
from viseme_engine import compute_viseme_tracks, shift_viseme_tracks
from spring_bones import (  # noqa: E402
    SpringBoneError,
    attach_actor_spring_tracks,
    resolve_physics_mode,
)
from audio_profiles import (  # noqa: E402
    AudioProfileError,
    effective_sfx_volume,
    resolve_loudness_profile,
    resolve_sfx_profile,
)
from voice_clean import deess  # noqa: E402
from ru_speech import get_latin_ru, normalize_ru_ssml  # noqa: E402
from tts_cache import (  # noqa: E402
    SlideTTSCache,
    asr_state_tag,
    build_cache_key,
    pronunciation_digest,
    shift_captions,
    shift_speech_windows,
)
from speech_phrasing import assemble, split_phrases  # noqa: E402
from pacing import (  # noqa: E402
    ISO_MAX_RATE_FACTOR,
    ISO_MIN_RATE_FACTOR,
    MAX_PASSES,
    PacingError,
    PacingSpec,
    format_rate,
    isochronous_rate,
    next_rate,
    parse_pacing,
    rate_pct,
    words_per_minute,
)
from tts_engines import (  # noqa: E402
    KOKORO_DEFAULT,
    KOKORO_PARTNERS,
    KOKORO_VOICE_IDS,
    SILERO_EN_VOICE_IDS,
    KokoroEngine,
    speaker_engine,
    speaker_lang,
)

ALLOWED_THEMES = set(THEME_IDS)
ALLOWED_TRANSITIONS = {"fade", "slide", "wipe", "none", "whip-pan", "light-leak", "zoom-blur", "flash-cut", "glitch-cut"}
CINEMATIC_TRANSITION_SFX: dict[str, str] = {
    "whip-pan": "whoosh",
    "zoom-blur": "whoosh",
    "light-leak": "riser",
    "flash-cut": "impact",
    "glitch-cut": "impact",
}
# box: boxed cue; karaoke: word glow; bold: large no-box; minimal: clean strip; highlight: viral active-word pill.
ALLOWED_CAPTION_STYLES = {"box", "karaoke", "bold", "minimal", "highlight"}
ALLOWED_MEDIA_ENGINES = frozenset({"offthread", "media"})
ASPECT_DIMS = {"16:9": (1920, 1080), "9:16": (1080, 1920)}
_EDGE_BY_LANG = {
    "ru": {"dmitry", "svetlana"},
    "de": {"de_conrad", "de_katja"},
    "es": {"es_alonso", "es_elvira"},
    "fr": {"fr_henri", "fr_denise"},
    "pt": {"pt_duarte", "pt_fernanda"},
    "zh": {"zh_yunxi", "zh_xiaoxiao"},
}
ALLOWED_SPEAKERS_BY_LANG = {
    "ru": {"xenia", "eugene", "aidar", "baya", "kseniya"} | _EDGE_BY_LANG["ru"],
    "en": set(SILERO_EN_VOICE_IDS) | set(KOKORO_VOICE_IDS),
    "de": set(_EDGE_BY_LANG["de"]),
    "es": set(_EDGE_BY_LANG["es"]),
    "fr": set(_EDGE_BY_LANG["fr"]),
    "pt": set(_EDGE_BY_LANG["pt"]),
    "zh": set(_EDGE_BY_LANG["zh"]),
}
ALLOWED_SPEAKERS = set().union(*ALLOWED_SPEAKERS_BY_LANG.values())
DEFAULT_PARTNER = {
    "eugene": "xenia", "xenia": "eugene", "aidar": "xenia", "baya": "eugene", "kseniya": "eugene",
    "dmitry": "eugene", "svetlana": "eugene",
    "de_conrad": "de_katja", "de_katja": "de_conrad",
    "es_alonso": "es_elvira", "es_elvira": "es_alonso",
    "fr_henri": "fr_denise", "fr_denise": "fr_henri",
    "pt_duarte": "pt_fernanda", "pt_fernanda": "pt_duarte",
    "zh_yunxi": "zh_xiaoxiao", "zh_xiaoxiao": "zh_yunxi",
    "en_1": "en_0", "en_0": "en_1", "en_5": "en_2", "en_2": "en_5", "en_10": "en_21", "en_21": "en_10",
    **KOKORO_PARTNERS,
}
DEFAULT_SPEAKER_BY_LANG = {
    "ru": "dmitry",
    "en": KOKORO_DEFAULT,
    "de": "de_conrad",
    "es": "es_alonso",
    "fr": "fr_henri",
    "pt": "pt_duarte",
    "zh": "zh_yunxi",
}
# Offline voice used for the whole deck when the online voice is unavailable (no internet / Edge error).
# Non-RU Edge langs have no offline Silero twin — Privacy Lock / Edge failure refuses the deck.
OFFLINE_FALLBACK_BY_LANG = {"ru": "eugene"}
EDGE_DECK_RETRY_PAUSE_SEC = 20


MAX_STAGE_PROPS = 8
_PROP_DIRS = ("models3d/", "actors/", "stages/")


def _resolve_cinema_props(raw_props: object, sid: str, *, check_assets: bool) -> list[dict]:
    """Validate `cinema_stage.props`: static 3D objects (any GLB) placed on the stage. Fail-closed."""
    if raw_props is None:
        return []
    if not isinstance(raw_props, list) or len(raw_props) > MAX_STAGE_PROPS:
        raise DeckValidationError(f"Slide {sid}: cinema_stage.props must be a list of 0..{MAX_STAGE_PROPS} objects")
    out: list[dict] = []
    seen: set[str] = set()
    for idx, raw in enumerate(raw_props):
        where = f"Slide {sid}: cinema_stage.props[{idx}]"
        if not isinstance(raw, dict):
            raise DeckValidationError(f"{where} must be an object")
        model = str(raw.get("model") or "").strip().replace("\\", "/")
        if (
            not model.lower().endswith((".glb", ".vrm"))
            or not model.startswith(_PROP_DIRS)
            or ".." in model.split("/")
            or ":" in model
        ):
            raise DeckValidationError(f"{where}.model must be models3d/|actors/|stages/<name>.glb, got {model!r}")
        pid = str(raw.get("id") or f"prop_{idx}").strip()
        if pid in seen:
            raise DeckValidationError(f"{where}: duplicate prop id {pid!r}")
        seen.add(pid)
        vals: dict[str, float] = {}
        for key, default, lo, hi in (
            ("x", 0.0, -8.0, 8.0),
            ("z", 0.0, -8.0, 8.0),
            ("y", 0.0, -2.0, 6.0),
            ("height", 1.0, 0.05, 8.0),
            ("yaw_deg", 0.0, -360.0, 360.0),
        ):
            v = raw.get(key, default)
            if not _is_number(v) or not (lo <= float(v) <= hi):
                raise DeckValidationError(f"{where}.{key} must be a number in [{lo}, {hi}]")
            vals[key] = float(v)
        if check_assets:
            p = PUBLIC_DIR / model
            if not p.is_file():
                raise DeckValidationError(f"{where}: GLB not found: {p}")
            with p.open("rb") as fh:
                if fh.read(4) != b"glTF":
                    raise DeckValidationError(f"{where}: GLB invalid magic: {p}")
        out.append({"id": pid, "label": str(raw.get("label") or Path(model).stem)[:64], "model": model, **vals})
    return out


def _resolve_actor_physics(raw_actor: dict, sid: str) -> str:
    """Validate a cinema_stage actor's optional `physics` flag (`auto` | `off`). Fail-closed."""
    try:
        return resolve_physics_mode(raw_actor.get("physics"))
    except SpringBoneError as exc:
        raise DeckValidationError(f"Slide {sid}: cinema_stage actor physics invalid: {exc}") from exc


class DeckValidationError(RuntimeError):
    """Raised when a presentation deck fails fail-closed validation."""


CHART_RENDER_MODES = frozenset({"2d", "3d"})


def _validate_render_mode(raw: object, where: str) -> None:
    """Optional chart `render_mode` ("2d" default | "3d" Three.js). Anything else is refused (fail-closed)."""
    if raw is None:
        return
    if not isinstance(raw, str) or raw not in CHART_RENDER_MODES:
        raise DeckValidationError(f"{where}.render_mode must be '2d' or '3d', got {raw!r}")


def deck_lang(deck: dict) -> str:
    voice = deck.get("voice") or {}
    return voice.get("lang") or deck.get("lang") or speaker_lang(voice.get("speaker", ""))


def _speaker_allowed(speaker: str, lang: str) -> bool:
    """Built-in offline/Edge voice for the deck language, or a well-formed adapter id (openai:/elevenlabs:/qwen3:)."""
    if speaker in ALLOWED_SPEAKERS_BY_LANG.get(lang, set()):
        return True
    if not is_adapter_speaker(speaker):
        return False
    try:
        parse_speaker(speaker)
    except TTSAdapterError:
        return False
    return True


def validate_deck(deck: dict, *, check_assets: bool = True) -> None:
    """Fail-closed schema validation. Pure: never mutates `deck`.

    Writers (console save, asset binding, plan/idea generators) validate then persist the deck, so this
    function must not add derived fields (kind, clip_duration_sec) that would leak into source decks.
    Use `prepare_deck` for the build pipeline, which needs those annotations in its resolved copy.
    """
    prepare_deck(deck, check_assets=check_assets)


def prepare_deck(deck: dict, *, check_assets: bool = True) -> dict:
    """Validate and annotate a COPY of the deck (inferred shot kind, probed clip durations).

    The input is never modified. The returned copy is what the build pipeline renders from; the source
    file under decks/ stays exactly as the author (or console) saved it.
    """
    work = copy.deepcopy(deck)
    _validate_and_annotate(work, check_assets=check_assets)
    return work


def _check_screen_split_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    screens = slide.get("screens") or []
    if not screens:
        raise DeckValidationError(f"Slide {sid}: screen_split requires at least one screen")
    for sc in screens:
        rel = sc.get("src", "")
        full = PUBLIC_DIR / rel
        if check_assets and not full.is_file():
            raise DeckValidationError(f"Slide {sid}: missing screen file {full}")


def _check_ui_recording_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    rec = slide.get("recording")
    if not isinstance(rec, dict):
        raise DeckValidationError(f"Slide {sid}: ui_recording requires a recording object")
    src = rec.get("src")
    # Strict shape: only ui_recordings/<slug>.mp4 under public/ (no traversal, no absolute paths).
    if not isinstance(src, str) or not UI_RECORDING_SRC_RE.fullmatch(src):
        raise DeckValidationError(
            f"Slide {sid}: recording.src must match ui_recordings/<slug>.mp4, got {src!r}"
        )
    if "caption" in rec and not isinstance(rec["caption"], str):
        raise DeckValidationError(f"Slide {sid}: recording.caption must be a string")
    if check_assets and not (PUBLIC_DIR / src).is_file():
        raise DeckValidationError(f"Slide {sid}: missing recording file public/{src}")


def _check_arch_flow_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    arch = slide.get("arch") or {}
    nodes = arch.get("nodes") or []
    if not nodes:
        raise DeckValidationError(f"Slide {sid}: arch_flow requires arch.nodes")
    node_ids = {n.get("id") for n in nodes if n.get("id")}
    for edge in arch.get("edges") or []:
        if edge.get("from") not in node_ids or edge.get("to") not in node_ids:
            raise DeckValidationError(f"Slide {sid}: arch edge references unknown node {edge!r}")


def _check_timeline_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    steps = slide.get("bullets") or []
    if not (2 <= len(steps) <= 6):
        raise DeckValidationError(f"Slide {sid}: timeline needs 2..6 bullets (steps), got {len(steps)}")


def _check_terminal_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    code = slide.get("code") or {}
    if not code.get("lines"):
        raise DeckValidationError(f"Slide {sid}: terminal requires code.lines from a real symbol")


def _check_quote_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    quote = str(slide.get("title", "")).strip()
    if not quote or len(quote) > QUOTE_MAX_CHARS:
        raise DeckValidationError(f"Slide {sid}: quote title must be 1..{QUOTE_MAX_CHARS} chars")
    if "subtitle" in slide and not isinstance(slide["subtitle"], str):
        raise DeckValidationError(f"Slide {sid}: quote subtitle (attribution) must be a string")


def _check_ledger_layers_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    layers = slide.get("layers")
    if not isinstance(layers, list) or not (3 <= len(layers) <= 6):
        raise DeckValidationError(f"Slide {sid}: ledger_layers requires 3..6 layer objects")
    layer_ids: set[str] = set()
    for l_idx, layer in enumerate(layers):
        if not isinstance(layer, dict):
            raise DeckValidationError(f"Slide {sid}: layer #{l_idx} must be an object")
        lid = layer.get("id")
        if not isinstance(lid, str) or not lid.strip() or lid in layer_ids:
            raise DeckValidationError(f"Slide {sid}: layer #{l_idx} has missing or duplicate id {lid!r}")
        layer_ids.add(lid)
        for req in ("name", "tech", "desc", "guarantee"):
            if not isinstance(layer.get(req), str) or not layer[req].strip():
                raise DeckValidationError(f"Slide {sid}: layer {lid!r} missing non-empty string {req!r}")


def _check_tx_journey_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    journey = slide.get("journey")
    if not isinstance(journey, dict):
        raise DeckValidationError(f"Slide {sid}: tx_journey requires a journey object")
    for req in ("tx_label", "amount_label", "signature_label"):
        if not isinstance(journey.get(req), str) or not journey[req].strip():
            raise DeckValidationError(f"Slide {sid}: journey missing non-empty string {req!r}")
    blocks = journey.get("blocks")
    if not isinstance(blocks, list) or not (3 <= len(blocks) <= 5):
        raise DeckValidationError(f"Slide {sid}: journey.blocks must have 3..5 items")
    for b_idx, blk in enumerate(blocks):
        if not isinstance(blk, dict):
            raise DeckValidationError(f"Slide {sid}: journey.blocks[{b_idx}] must be an object")
        for req in ("height", "hash", "tx_count"):
            if not isinstance(blk.get(req), str) or not blk[req].strip():
                raise DeckValidationError(f"Slide {sid}: journey.blocks[{b_idx}] missing {req!r}")
    j_steps = journey.get("steps")
    if not isinstance(j_steps, list) or not (3 <= len(j_steps) <= 5):
        raise DeckValidationError(f"Slide {sid}: journey.steps must have 3..5 items")
    for s_idx, st in enumerate(j_steps):
        if not isinstance(st, dict):
            raise DeckValidationError(f"Slide {sid}: journey.steps[{s_idx}] must be an object")
        for req in ("title", "badge", "detail"):
            if not isinstance(st.get(req), str) or not st[req].strip():
                raise DeckValidationError(f"Slide {sid}: journey.steps[{s_idx}] missing {req!r}")
    leaves = journey.get("merkle_leaves")
    if leaves is not None:
        if not isinstance(leaves, list) or not (2 <= len(leaves) <= 4) or not all(
            isinstance(x, str) and x.strip() for x in leaves
        ):
            raise DeckValidationError(f"Slide {sid}: journey.merkle_leaves must be 2..4 non-empty strings")


def _check_mesh_network_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    mesh = slide.get("mesh")
    if not isinstance(mesh, dict):
        raise DeckValidationError(f"Slide {sid}: mesh_network requires a mesh object")
    for req in ("protocol_label", "chain_id", "probe_label"):
        if not isinstance(mesh.get(req), str) or not mesh[req].strip():
            raise DeckValidationError(f"Slide {sid}: mesh missing non-empty string {req!r}")
    m_nodes = mesh.get("nodes")
    if not isinstance(m_nodes, list) or not (3 <= len(m_nodes) <= 4):
        raise DeckValidationError(f"Slide {sid}: mesh.nodes must have 3..4 items")
    m_ids: set[str] = set()
    for n_idx, node in enumerate(m_nodes):
        if not isinstance(node, dict):
            raise DeckValidationError(f"Slide {sid}: mesh.nodes[{n_idx}] must be an object")
        nid = node.get("id")
        if not isinstance(nid, str) or not nid.strip() or nid in m_ids:
            raise DeckValidationError(f"Slide {sid}: mesh.nodes[{n_idx}] missing or duplicate id {nid!r}")
        m_ids.add(nid)
        for req in ("role", "endpoint", "status"):
            if not isinstance(node.get(req), str) or not node[req].strip():
                raise DeckValidationError(f"Slide {sid}: mesh node {nid!r} missing {req!r}")
    rec_steps = mesh.get("recovery_steps")
    if not isinstance(rec_steps, list) or not (2 <= len(rec_steps) <= 3):
        raise DeckValidationError(f"Slide {sid}: mesh.recovery_steps must have 2..3 items")
    for r_idx, rs in enumerate(rec_steps):
        if not isinstance(rs, dict) or not str(rs.get("title", "")).strip() or not str(rs.get("desc", "")).strip():
            raise DeckValidationError(f"Slide {sid}: mesh.recovery_steps[{r_idx}] needs title and desc")


def _check_protocol_cosmos_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    cosmos = slide.get("cosmos")
    if not isinstance(cosmos, dict):
        raise DeckValidationError(f"Slide {sid}: protocol_cosmos requires a cosmos object")
    for req in ("core_title", "core_subtitle"):
        if not isinstance(cosmos.get(req), str) or not cosmos[req].strip():
            raise DeckValidationError(f"Slide {sid}: cosmos missing non-empty string {req!r}")
    c_badges = cosmos.get("core_badges")
    if not isinstance(c_badges, list) or not (2 <= len(c_badges) <= 4) or not all(
        isinstance(b, str) and b.strip() for b in c_badges
    ):
        raise DeckValidationError(f"Slide {sid}: cosmos.core_badges must be 2..4 non-empty strings")
    stations = cosmos.get("stations")
    if not isinstance(stations, list) or len(stations) != 6:
        raise DeckValidationError(f"Slide {sid}: cosmos.stations must have exactly 6 items (3 left, 3 right)")
    left_n = sum(1 for st in stations if isinstance(st, dict) and st.get("side") == "left")
    right_n = sum(1 for st in stations if isinstance(st, dict) and st.get("side") == "right")
    if left_n != 3 or right_n != 3:
        raise DeckValidationError(f"Slide {sid}: cosmos.stations must have 3 'left' and 3 'right' items")
    st_ids: set[str] = set()
    for st_idx, st in enumerate(stations):
        if not isinstance(st, dict):
            raise DeckValidationError(f"Slide {sid}: cosmos.stations[{st_idx}] must be an object")
        stid = st.get("id")
        if not isinstance(stid, str) or not stid.strip() or stid in st_ids:
            raise DeckValidationError(f"Slide {sid}: cosmos station #{st_idx} missing or duplicate id {stid!r}")
        st_ids.add(stid)
        for req in ("badge", "title", "detail", "metric", "color"):
            if not isinstance(st.get(req), str) or not st[req].strip():
                raise DeckValidationError(f"Slide {sid}: cosmos station {stid!r} missing {req!r}")


def _check_versus_split_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    vs = slide.get("versus")
    if not isinstance(vs, dict):
        raise DeckValidationError(f"Slide {sid}: versus_split requires a versus object")
    for side_key in ("left", "right"):
        side = vs.get(side_key)
        if not isinstance(side, dict):
            raise DeckValidationError(f"Slide {sid}: versus.{side_key} must be an object")
        if not isinstance(side.get("label"), str) or not side["label"].strip():
            raise DeckValidationError(f"Slide {sid}: versus.{side_key}.label must be a non-empty string")
        pts = side.get("points")
        if not isinstance(pts, list) or not (2 <= len(pts) <= 5) or not all(
            isinstance(p, str) and p.strip() for p in pts
        ):
            raise DeckValidationError(f"Slide {sid}: versus.{side_key}.points must be 2..5 non-empty strings")


def _check_chart_story_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    ch = slide.get("chart")
    if not isinstance(ch, dict):
        raise DeckValidationError(f"Slide {sid}: chart_story requires a chart object")
    if ch.get("kind") not in {"bar", "line", "donut"}:
        raise DeckValidationError(f"Slide {sid}: chart.kind must be 'bar', 'line', or 'donut'")
    _validate_render_mode(ch.get("render_mode"), f"Slide {sid}: chart")
    series = ch.get("series")
    if not isinstance(series, list) or not (2 <= len(series) <= 8):
        raise DeckValidationError(f"Slide {sid}: chart.series must contain 2..8 items")
    for c_idx, pt in enumerate(series):
        if not isinstance(pt, dict) or not isinstance(pt.get("label"), str) or not pt["label"].strip():
            raise DeckValidationError(f"Slide {sid}: chart.series[{c_idx}] requires a non-empty label")
        val = pt.get("value")
        if isinstance(val, bool) or not isinstance(val, (int, float)) or val < 0:
            raise DeckValidationError(f"Slide {sid}: chart.series[{c_idx}].value must be a non-negative number")


def _check_stat_burst_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    sb = slide.get("stat_burst")
    if not isinstance(sb, dict):
        raise DeckValidationError(f"Slide {sid}: stat_burst requires a stat_burst object")
    if not isinstance(sb.get("headline"), str) or not (1 <= len(sb["headline"].strip()) <= 24):
        raise DeckValidationError(f"Slide {sid}: stat_burst.headline must be 1..24 chars")
    if not isinstance(sb.get("caption"), str) or not sb["caption"].strip():
        raise DeckValidationError(f"Slide {sid}: stat_burst.caption must be a non-empty string")
    chips = sb.get("chips")
    if chips is not None:
        if not isinstance(chips, list) or len(chips) > 3:
            raise DeckValidationError(f"Slide {sid}: stat_burst.chips must have at most 3 items")


def _check_broll_cinematic_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    br = slide.get("broll")
    if not isinstance(br, dict):
        raise DeckValidationError(f"Slide {sid}: broll_cinematic requires a broll object")
    img = br.get("image")
    if img is not None:
        if not isinstance(img, str) or not img.strip() or ".." in img:
            raise DeckValidationError(f"Slide {sid}: broll.image must be a safe relative path")
    callouts = br.get("callouts")
    if callouts is not None:
        if not isinstance(callouts, list) or len(callouts) > 3 or not all(
            isinstance(c, str) and c.strip() for c in callouts
        ):
            raise DeckValidationError(f"Slide {sid}: broll.callouts must be 0..3 non-empty strings")


def _check_cinema_clip_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    cc = slide.get("cinema")
    if not isinstance(cc, dict):
        raise DeckValidationError(f"Slide {sid}: cinema_clip requires a cinema object")
    grade = cc.get("grade")
    if grade is not None and grade not in ALLOWED_CINEMA_GRADES:
        raise DeckValidationError(
            f"Slide {sid}: cinema.grade {grade!r} unsupported; allowed: {sorted(ALLOWED_CINEMA_GRADES)}"
        )
    if cc.get("crossfade_frames") is not None:
        cf = cc["crossfade_frames"]
        if isinstance(cf, bool) or not isinstance(cf, int) or not (0 <= cf <= 30):
            raise DeckValidationError(f"Slide {sid}: cinema.crossfade_frames must be an int in [0, 30]")
    if cc.get("cut_style") is not None:
        cs = str(cc["cut_style"]).strip().lower()
        if cs not in {"hard", "dissolve", "beat_sync"}:
            raise DeckValidationError(
                f"Slide {sid}: cinema.cut_style {cc['cut_style']!r} unsupported; allowed: ['beat_sync', 'dissolve', 'hard']"
            )
        cc["cut_style"] = cs
        if cc.get("crossfade_frames") is None and cs in {"hard", "beat_sync"}:
            cc["crossfade_frames"] = 0
    if cc.get("letterbox") is not None and not isinstance(cc["letterbox"], bool):
        raise DeckValidationError(f"Slide {sid}: cinema.letterbox must be a boolean")

    src = cc.get("src")
    shots = cc.get("shots")
    if src is not None and shots is not None:
        raise DeckValidationError(f"Slide {sid}: cinema_clip cannot set both cinema.src and cinema.shots")

    if shots is not None:
        if not isinstance(shots, list) or not (1 <= len(shots) <= 16):
            raise DeckValidationError(f"Slide {sid}: cinema.shots must contain 1..16 shot objects")
        for sh_idx, sh in enumerate(shots):
            if not isinstance(sh, dict):
                raise DeckValidationError(f"Slide {sid}: cinema.shots[{sh_idx}] must be an object")
            sh_src = _validate_safe_public_rel(sh.get("src"), f"cinema.shots[{sh_idx}].src", sid)
            ext = Path(sh_src).suffix.lower()
            if ext in ALLOWED_CINEMA_VIDEO_EXTS:
                inferred_kind = "video"
            elif ext in ALLOWED_CINEMA_IMAGE_EXTS:
                inferred_kind = "image"
            else:
                raise DeckValidationError(
                    f"Slide {sid}: cinema.shots[{sh_idx}].src unsupported extension {ext!r}"
                )
            if sh.get("kind") is not None and sh["kind"] != inferred_kind:
                raise DeckValidationError(
                    f"Slide {sid}: cinema.shots[{sh_idx}].kind={sh['kind']!r} conflicts with extension {ext!r}"
                )
            sh["kind"] = inferred_kind
            if sh.get("duration_sec") is not None:
                if not _is_number(sh["duration_sec"]) or float(sh["duration_sec"]) < 0.5:
                    raise DeckValidationError(f"Slide {sid}: cinema.shots[{sh_idx}].duration_sec must be >= 0.5")
            clip_path = PUBLIC_DIR / sh_src
            clip_dur: float | None = None
            if check_assets:
                if not clip_path.is_file():
                    raise DeckValidationError(f"Slide {sid}: cinema.shots[{sh_idx}].src file not found: {clip_path}")
                if inferred_kind == "video":
                    clip_dur = round(_media_duration_sec(clip_path), 2)
                    sh["clip_duration_sec"] = clip_dur
            _validate_cinema_media_params(
                sh,
                f"cinema.shots[{sh_idx}]",
                sid,
                kind=inferred_kind,
                clip_dur=clip_dur,
                clip_path=clip_path if check_assets else None,
                check_assets=check_assets,
            )
    elif src is not None:
        clean_src = _validate_safe_public_rel(src, "cinema.src", sid)
        ext = Path(clean_src).suffix.lower()
        if ext in ALLOWED_CINEMA_IMAGE_EXTS:
            inferred_kind = "image"
        elif ext in ALLOWED_CINEMA_VIDEO_EXTS:
            inferred_kind = "video"
        else:
            raise DeckValidationError(f"Slide {sid}: cinema.src unsupported extension {ext!r}")
        clip_path = PUBLIC_DIR / clean_src
        clip_dur = None
        if check_assets:
            if not clip_path.is_file():
                raise DeckValidationError(f"Slide {sid}: cinema.src file not found: {clip_path}")
            if inferred_kind == "video":
                clip_dur = round(_media_duration_sec(clip_path), 2)
                cc["clip_duration_sec"] = clip_dur
        _validate_cinema_media_params(
            cc,
            "cinema",
            sid,
            kind=inferred_kind,
            clip_dur=clip_dur,
            clip_path=clip_path if check_assets else None,
            check_assets=check_assets,
        )
    elif not slide.get("background_query"):
        raise DeckValidationError(f"Slide {sid}: cinema_clip requires cinema.src or background_query (or cinema.shots)")

    # Plate contract (cinema_cosmos): hero must include at least one living video plate.
    # Pure image / Ken Burns-only chapters are refused unless cinema.allow_still_hero=true.
    preset = str(deck.get("director_preset") or "").strip()
    if preset == "cinema_cosmos" and not bool(cc.get("allow_still_hero")):
        kinds: list[str] = []
        if isinstance(cc.get("shots"), list) and cc["shots"]:
            kinds = [str(sh.get("kind") or "") for sh in cc["shots"] if isinstance(sh, dict)]
        elif cc.get("src"):
            ext = Path(str(cc["src"])).suffix.lower()
            kinds = ["image" if ext in ALLOWED_CINEMA_IMAGE_EXTS else "video"]
        if kinds and all(k == "image" for k in kinds):
            raise DeckValidationError(
                f"Slide {sid}: cinema_cosmos refuses still-only / Ken Burns hero "
                f"(all cinema shots are images). Use living .mp4 plates, or set "
                f"cinema.allow_still_hero=true for an explicit still chapter."
            )


def _check_radar_arena_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    ar = slide.get("arena")
    if not isinstance(ar, dict):
        raise DeckValidationError(f"Slide {sid}: radar_arena requires an arena object")
    mode = ar.get("mode")
    if mode not in ALLOWED_RADAR_ARENA_MODES:
        raise DeckValidationError(
            f"Slide {sid}: arena.mode must be one of {sorted(ALLOWED_RADAR_ARENA_MODES)}"
        )
    for opt_key in ("badge", "headline", "subline", "footer_note"):
        val = ar.get(opt_key)
        if val is not None and (not isinstance(val, str) or not val.strip()):
            raise DeckValidationError(f"Slide {sid}: arena.{opt_key} must be a non-empty string")


def _check_radar_heart_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    h3 = slide.get("heart3d")
    if not isinstance(h3, dict):
        raise DeckValidationError(f"Slide {sid}: radar_heart_3d requires a heart3d object")
    scene = h3.get("scene")
    if scene not in ALLOWED_RADAR_HEART_SCENES:
        raise DeckValidationError(
            f"Slide {sid}: heart3d.scene must be one of {sorted(ALLOWED_RADAR_HEART_SCENES)}"
        )
    for opt_key in ("emblem_label", "headline", "repo_url", "repo_caption", "disclaimer", "bg_tint", "world_title"):
        val = h3.get(opt_key)
        if val is not None and (not isinstance(val, str) or not val.strip()):
            raise DeckValidationError(f"Slide {sid}: heart3d.{opt_key} must be a non-empty string")
    bg_video = h3.get("bg_video")
    if bg_video is not None:
        if not isinstance(bg_video, str) or not bg_video.strip():
            raise DeckValidationError(f"Slide {sid}: heart3d.bg_video must be a non-empty string")
        if bg_video.startswith("/") or bg_video.startswith("\\") or ".." in Path(bg_video).parts:
            raise DeckValidationError(f"Slide {sid}: heart3d.bg_video must be a safe relative path under public/")
        if check_assets and not (PUBLIC_DIR / bg_video).is_file():
            raise DeckValidationError(f"Slide {sid}: heart3d.bg_video asset not found: {PUBLIC_DIR / bg_video}")
    bg_opacity = h3.get("bg_opacity")
    if bg_opacity is not None:
        if not isinstance(bg_opacity, (int, float)) or isinstance(bg_opacity, bool) or not (0.1 <= float(bg_opacity) <= 1.0):
            raise DeckValidationError(f"Slide {sid}: heart3d.bg_opacity must be a number between 0.1 and 1.0")
    chips = h3.get("chips")
    if chips is not None:
        if not isinstance(chips, list) or len(chips) > 4 or not all(isinstance(c, str) and c.strip() for c in chips):
            raise DeckValidationError(f"Slide {sid}: heart3d.chips must be 0..4 non-empty strings")


def _check_model_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    m3 = slide.get("model3d")
    if not isinstance(m3, dict):
        raise DeckValidationError(f"Slide {sid}: model_3d requires a model3d object")
    model_rel = _validate_safe_public_rel(m3.get("model"), "model3d.model", sid)
    if Path(model_rel).suffix.lower() != ".glb":
        raise DeckValidationError(f"Slide {sid}: model3d.model must be a .glb file")
    if check_assets:
        model_path = PUBLIC_DIR / model_rel
        if not model_path.is_file():
            raise DeckValidationError(f"Slide {sid}: model3d.model asset not found: {model_path}")
        with model_path.open("rb") as fh:
            if fh.read(4) != b"glTF":
                raise DeckValidationError(f"Slide {sid}: model3d.model is not a valid GLB (missing glTF magic)")
    scale = m3.get("scale", 1.0)
    if not _is_number(scale) or not (0.1 <= float(scale) <= 5.0):
        raise DeckValidationError(f"Slide {sid}: model3d.scale must be a number between 0.1 and 5.0")
    spin = m3.get("rotate_deg_per_sec", 20.0)
    if not _is_number(spin) or not (-360.0 <= float(spin) <= 360.0):
        raise DeckValidationError(f"Slide {sid}: model3d.rotate_deg_per_sec must be between -360 and 360")
    for opt_key in ("headline", "caption"):
        val = m3.get(opt_key)
        if val is not None and (not isinstance(val, str) or not val.strip()):
            raise DeckValidationError(f"Slide {sid}: model3d.{opt_key} must be a non-empty string")
    look = m3.get("look")
    if look is not None and look not in ("studio", "cinema_nexus"):
        raise DeckValidationError(
            f"Slide {sid}: model3d.look must be studio|cinema_nexus when set"
        )
    mat_preset = m3.get("material_preset", "raw")
    if mat_preset not in ("cyber_crystal", "liquid_chrome", "neon_glass", "raw"):
        raise DeckValidationError(
            f"Slide {sid}: model3d.material_preset must be "
            "cyber_crystal|liquid_chrome|neon_glass|raw"
        )


def _check_bento_grid_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    bg_cfg = slide.get("bento")
    if not isinstance(bg_cfg, dict):
        raise DeckValidationError(f"Slide {sid}: bento_grid requires a bento object")
    cols = bg_cfg.get("columns")
    if cols is not None and (isinstance(cols, bool) or cols not in (2, 3)):
        raise DeckValidationError(f"Slide {sid}: bento.columns must be 2 or 3")
    cards = bg_cfg.get("cards")
    if not isinstance(cards, list) or not (2 <= len(cards) <= 6):
        raise DeckValidationError(f"Slide {sid}: bento.cards must be a list of 2..6 cards")
    for c_idx, card in enumerate(cards):
        if not isinstance(card, dict) or not isinstance(card.get("title"), str) or not card["title"].strip():
            raise DeckValidationError(f"Slide {sid}: bento.cards[{c_idx}] requires a non-empty title")
        span = card.get("span")
        if span is not None and (isinstance(span, bool) or span not in (1, 2)):
            raise DeckValidationError(f"Slide {sid}: bento.cards[{c_idx}].span must be 1 or 2")


def _check_device_showcase_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    dev = slide.get("device")
    if not isinstance(dev, dict):
        raise DeckValidationError(f"Slide {sid}: device_showcase requires a device object")
    dkind = dev.get("kind")
    if dkind not in {"laptop", "phone", "browser"}:
        raise DeckValidationError(
            f"Slide {sid}: device.kind must be 'laptop', 'phone', or 'browser', got {dkind!r}"
        )
    media_rel = _validate_safe_public_rel(dev.get("media_src"), "device.media_src", sid)
    ext = Path(media_rel).suffix.lower()
    allowed_dev_exts = ALLOWED_CINEMA_IMAGE_EXTS | ALLOWED_CINEMA_VIDEO_EXTS
    if ext not in allowed_dev_exts:
        raise DeckValidationError(
            f"Slide {sid}: device.media_src unsupported extension {ext!r}; allowed: {sorted(allowed_dev_exts)}"
        )
    if check_assets:
        m_path = PUBLIC_DIR / media_rel
        if not m_path.is_file():
            raise DeckValidationError(f"Slide {sid}: device.media_src asset not found: {m_path}")
    tilt = dev.get("tilt_deg")
    if tilt is not None and (not _is_number(tilt) or not (-25.0 <= float(tilt) <= 25.0)):
        raise DeckValidationError(f"Slide {sid}: device.tilt_deg must be a number in [-25, 25]")
    callouts = dev.get("callouts")
    if callouts is not None:
        if not isinstance(callouts, list) or len(callouts) > 4:
            raise DeckValidationError(f"Slide {sid}: device.callouts must be a list of 0..4 items")
        for c_idx, co in enumerate(callouts):
            if not isinstance(co, dict) or not isinstance(co.get("label"), str) or not co["label"].strip():
                raise DeckValidationError(f"Slide {sid}: device.callouts[{c_idx}] requires a non-empty label")


def _check_animated_chart_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    ac = slide.get("animated_chart")
    if not isinstance(ac, dict):
        raise DeckValidationError(f"Slide {sid}: animated_chart requires an animated_chart object")
    akind = ac.get("kind")
    if akind not in {"area", "grouped_bar"}:
        raise DeckValidationError(
            f"Slide {sid}: animated_chart.kind must be 'area' or 'grouped_bar', got {akind!r}"
        )
    _validate_render_mode(ac.get("render_mode"), f"Slide {sid}: animated_chart")
    x_labels = ac.get("x_labels")
    if (
        not isinstance(x_labels, list)
        or not (2 <= len(x_labels) <= 10)
        or not all(isinstance(x, str) and x.strip() for x in x_labels)
    ):
        raise DeckValidationError(f"Slide {sid}: animated_chart.x_labels must be 2..10 non-empty strings")
    series = ac.get("series")
    if not isinstance(series, list) or not (1 <= len(series) <= 4):
        raise DeckValidationError(f"Slide {sid}: animated_chart.series must be a list of 1..4 series")
    for s_idx, ser in enumerate(series):
        if not isinstance(ser, dict) or not isinstance(ser.get("name"), str) or not ser["name"].strip():
            raise DeckValidationError(f"Slide {sid}: animated_chart.series[{s_idx}] requires a non-empty name")
        vals = ser.get("values")
        if not isinstance(vals, list) or len(vals) != len(x_labels) or not all(_is_number(v) for v in vals):
            raise DeckValidationError(
                f"Slide {sid}: animated_chart.series[{s_idx}].values must be {len(x_labels)} numbers matching x_labels"
            )
    hi = ac.get("highlight_index")
    if hi is not None:
        if isinstance(hi, bool) or not isinstance(hi, int) or not (0 <= hi < len(x_labels)):
            raise DeckValidationError(
                f"Slide {sid}: animated_chart.highlight_index must be an int in [0, {len(x_labels) - 1}]"
            )


def _check_cinema_stage_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    cs = slide.get("cinema_stage")
    if not isinstance(cs, dict):
        raise DeckValidationError(f"Slide {sid}: cinema_stage requires a cinema_stage object")
    lighting = str(cs.get("lighting") or "studio_3point")
    if lighting not in ALLOWED_STAGE_LIGHTING:
        raise DeckValidationError(
            f"Slide {sid}: cinema_stage.lighting must be one of {sorted(ALLOWED_STAGE_LIGHTING)}, got {lighting!r}"
        )
    raw_actors = cs.get("actors")
    if not isinstance(raw_actors, list) or not (1 <= len(raw_actors) <= 3):
        raise DeckValidationError(f"Slide {sid}: cinema_stage.actors must be a list of 1..3 actors")
    default_slots = DEFAULT_SLOTS_BY_COUNT[len(raw_actors)]
    seen_actor_ids: set[str] = set()
    seen_slots: set[str] = set()
    resolved_actors: list[dict] = []
    for a_idx, raw_a in enumerate(raw_actors):
        if not isinstance(raw_a, dict):
            raise DeckValidationError(f"Slide {sid}: cinema_stage.actors[{a_idx}] must be an object")
        ref = str(raw_a.get("id") or raw_a.get("model") or "").strip()
        if not ref:
            raise DeckValidationError(f"Slide {sid}: cinema_stage.actors[{a_idx}] requires id or model")
        try:
            entry = resolve_actor_entry(ref)
        except ActorCatalogError as exc:
            raise DeckValidationError(f"Slide {sid}: cinema_stage.actors[{a_idx}]: {exc}") from exc
        aid = str(raw_a.get("id") or entry["id"]).strip()
        if aid in seen_actor_ids:
            raise DeckValidationError(f"Slide {sid}: duplicate actor id {aid!r} in cinema_stage.actors")
        seen_actor_ids.add(aid)
        slot = str(raw_a.get("slot") or default_slots[a_idx])
        if slot not in ALLOWED_STAGE_SLOTS:
            raise DeckValidationError(
                f"Slide {sid}: cinema_stage.actors[{a_idx}].slot must be one of {sorted(ALLOWED_STAGE_SLOTS)}, got {slot!r}"
            )
        if slot in seen_slots:
            raise DeckValidationError(f"Slide {sid}: duplicate slot {slot!r} in cinema_stage.actors")
        seen_slots.add(slot)
        scale = raw_a.get("scale", entry.get("default_scale", 1.0))
        if not _is_number(scale) or not (0.3 <= float(scale) <= 3.0):
            raise DeckValidationError(f"Slide {sid}: cinema_stage.actors[{a_idx}].scale must be in [0.3, 3.0]")
        yaw_deg = raw_a.get("yaw_deg", 0.0)
        if not _is_number(yaw_deg) or not (-360.0 <= float(yaw_deg) <= 360.0):
            raise DeckValidationError(
                f"Slide {sid}: cinema_stage.actors[{a_idx}].yaw_deg must be in [-360, 360]"
            )
        actor_voice = raw_a.get("voice")
        if actor_voice is not None:
            av = str(actor_voice).strip()
            if not av or not _speaker_allowed(av, lang):
                raise DeckValidationError(
                    f"Slide {sid}: cinema_stage.actors[{a_idx}].voice {av!r} is not supported for lang={lang!r}"
                )
        else:
            default_key = "default_voice_en" if lang == "en" else "default_voice_ru"
            cand_v = str(entry.get(default_key) or "").strip()
            av = cand_v if (cand_v and _speaker_allowed(cand_v, lang)) else default_speaker
        model_rel = str(entry["file"])
        if check_assets:
            model_path = PUBLIC_DIR / model_rel
            if not model_path.is_file() and entry.get("origin") == "starter-procedural":
                ensure_starter_assets()
            if not model_path.is_file():
                raise DeckValidationError(f"Slide {sid}: cinema_stage actor GLB not found: {model_path}")
            with model_path.open("rb") as fh:
                if fh.read(4) != b"glTF":
                    raise DeckValidationError(f"Slide {sid}: cinema_stage actor GLB invalid magic: {model_path}")
        resolved_actors.append({
            "id": aid,
            "label": str(raw_a.get("label") or entry.get("label") or aid),
            "model": model_rel,
            "slot": slot,
            "scale": float(scale),
            "yaw_deg": float(yaw_deg),
            "voice": av,
            "tier": entry.get("tier", "static_actor"),
            "vrm_version": entry.get("vrm_version"),
            "humanoid_bones": dict(entry.get("humanoid_bones") or {}),
            "physics": _resolve_actor_physics(raw_a, sid),
            "capabilities": list(entry.get("capabilities") or ["static_actor"]),
            "animations": list(entry.get("animations") or []),
            "morph_targets": list(entry.get("morph_targets") or []),
        })

    stage_ref = cs.get("stage", "neon-studio-stage")
    stage_file: str | None = None
    stage_id_resolved: str | None = None
    if stage_ref is not None and str(stage_ref).strip():
        try:
            st_entry = resolve_stage_entry(str(stage_ref).strip())
        except ActorCatalogError as exc:
            raise DeckValidationError(f"Slide {sid}: cinema_stage.stage: {exc}") from exc
        stage_file = str(st_entry["file"])
        stage_id_resolved = str(st_entry["id"])
        if check_assets:
            st_path = PUBLIC_DIR / stage_file
            if not st_path.is_file() and st_entry.get("origin") == "starter-procedural":
                ensure_starter_assets()
            if not st_path.is_file():
                raise DeckValidationError(f"Slide {sid}: cinema_stage stage GLB not found: {st_path}")
            with st_path.open("rb") as fh:
                if fh.read(4) != b"glTF":
                    raise DeckValidationError(f"Slide {sid}: cinema_stage stage GLB invalid magic: {st_path}")

    raw_turns = cs.get("turns")
    if not isinstance(raw_turns, list) or not (1 <= len(raw_turns) <= 20):
        raise DeckValidationError(f"Slide {sid}: cinema_stage.turns must be a list of 1..20 dialogue turns")
    norm_turns: list[dict] = []
    for t_idx, raw_t in enumerate(raw_turns):
        if not isinstance(raw_t, dict):
            raise DeckValidationError(f"Slide {sid}: cinema_stage.turns[{t_idx}] must be an object")
        t_actor = str(raw_t.get("actor") or "").strip()
        if t_actor not in seen_actor_ids:
            raise DeckValidationError(
                f"Slide {sid}: cinema_stage.turns[{t_idx}].actor {t_actor!r} not in actors {sorted(seen_actor_ids)}"
            )
        t_text = " ".join(str(raw_t.get("text") or "").split())
        if not t_text:
            raise DeckValidationError(f"Slide {sid}: cinema_stage.turns[{t_idx}].text must be non-empty")
        t_cam = str(raw_t.get("camera") or "auto")
        if t_cam not in ALLOWED_STAGE_CAMERAS:
            raise DeckValidationError(
                f"Slide {sid}: cinema_stage.turns[{t_idx}].camera must be one of {sorted(ALLOWED_STAGE_CAMERAS)}, got {t_cam!r}"
            )
        t_emo = str(raw_t.get("emotion") or "neutral")
        if t_emo not in ALLOWED_STAGE_EMOTIONS:
            raise DeckValidationError(
                f"Slide {sid}: cinema_stage.turns[{t_idx}].emotion must be one of {sorted(ALLOWED_STAGE_EMOTIONS)}, got {t_emo!r}"
            )
        t_gaze = str(raw_t.get("gaze") or "auto")
        if t_gaze not in ALLOWED_STAGE_GAZE:
            raise DeckValidationError(
                f"Slide {sid}: cinema_stage.turns[{t_idx}].gaze must be one of {sorted(ALLOWED_STAGE_GAZE)}, got {t_gaze!r}"
            )
        norm_turns.append({
            "actor": t_actor,
            "text": t_text,
            "camera": t_cam,
            "emotion": t_emo,
            "gaze": t_gaze,
        })
    for opt_key in ("headline", "caption"):
        val = cs.get(opt_key)
        if val is not None and (not isinstance(val, str) or not val.strip()):
            raise DeckValidationError(f"Slide {sid}: cinema_stage.{opt_key} must be a non-empty string")
    resolved_props = _resolve_cinema_props(cs.get("props"), sid, check_assets=check_assets)
    slide["cinema_stage"] = {
        **cs,
        "stage": stage_id_resolved,
        "stage_file": stage_file,
        "lighting": lighting,
        "actors": resolved_actors,
        "turns": norm_turns,
        "props": resolved_props,
    }


def _check_before_after_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    ba = slide.get("before_after")
    if not isinstance(ba, dict):
        raise DeckValidationError(f"Slide {sid}: before_after slide requires a before_after object")
    if not str(ba.get("before_label") or "").strip() or not str(ba.get("after_label") or "").strip():
        raise DeckValidationError(f"Slide {sid}: before_after requires non-empty before_label and after_label")
    for img_key in ("before_image", "after_image"):
        rel = ba.get(img_key)
        if rel is not None:
            clean_rel = _validate_safe_public_rel(rel, f"before_after.{img_key}", sid)
            if check_assets and not (PUBLIC_DIR / clean_rel).is_file():
                raise DeckValidationError(f"Slide {sid}: before_after.{img_key} not found: {PUBLIC_DIR / clean_rel}")
    has_imgs = bool(ba.get("before_image") and ba.get("after_image"))
    has_pts = bool(ba.get("before_points") or ba.get("after_points"))
    if not has_imgs and not has_pts:
        raise DeckValidationError(
            f"Slide {sid}: before_after requires either before_image+after_image or before_points/after_points"
        )


def _check_universe_inside_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    u3 = slide.get("universe3d")
    if not isinstance(u3, dict):
        raise DeckValidationError(f"Slide {sid}: universe_inside_3d requires a universe3d object")
    u_scene = u3.get("scene")
    if u_scene not in ALLOWED_UNIVERSE_3D_SCENES:
        raise DeckValidationError(
            f"Slide {sid}: universe3d.scene must be one of {sorted(ALLOWED_UNIVERSE_3D_SCENES)}"
        )
    u_badge = u3.get("badge")
    if u_badge is not None and not isinstance(u_badge, str):
        raise DeckValidationError(f"Slide {sid}: universe3d.badge must be a string")
    u_mode = u3.get("overlay_mode")
    if u_mode is not None and u_mode not in ("cinema_dominant", "spatial_3d"):
        raise DeckValidationError(
            f"Slide {sid}: universe3d.overlay_mode must be 'cinema_dominant' or 'spatial_3d'"
        )
    u_shots = u3.get("shots")
    if not isinstance(u_shots, list) or not (1 <= len(u_shots) <= 2):
        raise DeckValidationError(f"Slide {sid}: universe3d.shots must be a list of 1..2 video shots")
    for sh_idx, sh in enumerate(u_shots):
        if not isinstance(sh, dict):
            raise DeckValidationError(f"Slide {sid}: universe3d.shots[{sh_idx}] must be an object")
        sh_rel = _validate_safe_public_rel(sh.get("src"), f"universe3d.shots[{sh_idx}].src", sid)
        if Path(sh_rel).suffix.lower() not in ALLOWED_CINEMA_VIDEO_EXTS:
            raise DeckValidationError(f"Slide {sid}: universe3d.shots[{sh_idx}].src must be a video file")
        if check_assets and not (PUBLIC_DIR / sh_rel).is_file():
            raise DeckValidationError(f"Slide {sid}: universe3d.shots[{sh_idx}].src not found: {PUBLIC_DIR / sh_rel}")
    g_frames = u3.get("gallery_frames")
    if g_frames is not None:
        if not isinstance(g_frames, list) or len(g_frames) > 4:
            raise DeckValidationError(f"Slide {sid}: universe3d.gallery_frames must be a list of 0..4 image paths")
        for g_idx, g_rel in enumerate(g_frames):
            clean_g = _validate_safe_public_rel(g_rel, f"universe3d.gallery_frames[{g_idx}]", sid)
            if Path(clean_g).suffix.lower() not in ALLOWED_CINEMA_IMAGE_EXTS:
                raise DeckValidationError(f"Slide {sid}: universe3d.gallery_frames[{g_idx}] must be an image")
            if check_assets and not (PUBLIC_DIR / clean_g).is_file():
                raise DeckValidationError(f"Slide {sid}: universe3d.gallery_frames[{g_idx}] not found: {PUBLIC_DIR / clean_g}")
    deck_floor = u3.get("deck_floor")
    if deck_floor is not None:
        if deck_floor not in ALLOWED_DECK_FLOOR_STYLES:
            raise DeckValidationError(
                f"Slide {sid}: universe3d.deck_floor must be one of {sorted(ALLOWED_DECK_FLOOR_STYLES)}"
            )
        if deck_floor == "cinema_live":
            floor_vid = u3.get("deck_floor_video")
            if floor_vid is not None:
                fv = _validate_safe_public_rel(floor_vid, "universe3d.deck_floor_video", sid)
                if Path(fv).suffix.lower() not in ALLOWED_CINEMA_VIDEO_EXTS:
                    raise DeckValidationError(
                        f"Slide {sid}: universe3d.deck_floor_video must be a video file"
                    )
                if check_assets and not (PUBLIC_DIR / fv).is_file():
                    raise DeckValidationError(
                        f"Slide {sid}: universe3d.deck_floor_video not found: {PUBLIC_DIR / fv}"
                    )
            clip_sec = u3.get("deck_floor_clip_sec")
            if clip_sec is not None and (
                not _is_number(clip_sec) or not (1.0 <= float(clip_sec) <= 120.0)
            ):
                raise DeckValidationError(
                    f"Slide {sid}: universe3d.deck_floor_clip_sec must be in 1..120"
                )
    mat_preset = u3.get("material_preset", "raw")
    if mat_preset not in ("cyber_crystal", "liquid_chrome", "neon_glass", "raw"):
        raise DeckValidationError(
            f"Slide {sid}: universe3d.material_preset must be "
            "cyber_crystal|liquid_chrome|neon_glass|raw"
        )
    if check_assets and not (PUBLIC_DIR / "cinema" / "universe3d_skybox_360.jpg").is_file():
        raise DeckValidationError(
            f"Slide {sid}: universe_inside_3d requires public/cinema/universe3d_skybox_360.jpg"
        )


def _check_brain_graph_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    brain = slide.get("brain")
    if not isinstance(brain, dict):
        raise DeckValidationError(f"Slide {sid}: brain_graph_3d requires a brain object")
    hub_label = brain.get("hub_label")
    if not isinstance(hub_label, str) or not hub_label.strip():
        raise DeckValidationError(f"Slide {sid}: brain.hub_label must be a non-empty string")
    nodes = brain.get("nodes")
    if not isinstance(nodes, list) or not (4 <= len(nodes) <= 14):
        raise DeckValidationError(f"Slide {sid}: brain.nodes must have 4..14 items")
    n_ids: set[str] = set()
    hub_count = 0
    for n_idx, node in enumerate(nodes):
        if not isinstance(node, dict):
            raise DeckValidationError(f"Slide {sid}: brain.nodes[{n_idx}] must be an object")
        nid = node.get("id")
        if not isinstance(nid, str) or not nid.strip() or nid in n_ids:
            raise DeckValidationError(f"Slide {sid}: brain.nodes[{n_idx}] missing or duplicate id")
        n_ids.add(nid)
        for req in ("label", "color"):
            if not isinstance(node.get(req), str) or not str(node.get(req)).strip():
                raise DeckValidationError(f"Slide {sid}: brain.nodes[{n_idx}] missing {req!r}")
        for axis in ("x", "y"):
            if not _is_number(node.get(axis)) or not (0.0 <= float(node[axis]) <= 1.0):
                raise DeckValidationError(f"Slide {sid}: brain.nodes[{n_idx}].{axis} must be in [0,1]")
        if node.get("z") is not None and (
            not _is_number(node["z"]) or not (0.0 <= float(node["z"]) <= 1.0)
        ):
            raise DeckValidationError(f"Slide {sid}: brain.nodes[{n_idx}].z must be in [0,1]")
        role = node.get("role")
        if role is not None and role not in ("hub", "cluster", "leaf"):
            raise DeckValidationError(
                f"Slide {sid}: brain.nodes[{n_idx}].role must be hub|cluster|leaf"
            )
        if role == "hub" or nid == "hub":
            hub_count += 1
    if hub_count < 1:
        raise DeckValidationError(f"Slide {sid}: brain.nodes needs exactly one hub (role=hub or id=hub)")
    edges = brain.get("edges")
    if not isinstance(edges, list) or not (3 <= len(edges) <= 24):
        raise DeckValidationError(f"Slide {sid}: brain.edges must have 3..24 items")
    for e_idx, edge in enumerate(edges):
        if not isinstance(edge, dict):
            raise DeckValidationError(f"Slide {sid}: brain.edges[{e_idx}] must be an object")
        fr, to = edge.get("from"), edge.get("to")
        if fr not in n_ids or to not in n_ids:
            raise DeckValidationError(
                f"Slide {sid}: brain.edges[{e_idx}] endpoints must reference node ids"
            )
    ticker = brain.get("ticker_lines")
    if not isinstance(ticker, list) or not (1 <= len(ticker) <= 8) or not all(
        isinstance(x, str) and x.strip() for x in ticker
    ):
        raise DeckValidationError(f"Slide {sid}: brain.ticker_lines must be 1..8 non-empty strings")
    if brain.get("focus_id") is not None and brain["focus_id"] not in n_ids:
        raise DeckValidationError(f"Slide {sid}: brain.focus_id must match a node id")
    if brain.get("particle_count") is not None:
        pc = brain["particle_count"]
        if isinstance(pc, bool) or not isinstance(pc, int) or not (200 <= pc <= 8000):
            raise DeckValidationError(f"Slide {sid}: brain.particle_count must be int in 200..8000")
    if brain.get("beam_palette") is not None:
        bp = brain["beam_palette"]
        if not isinstance(bp, list) or not (1 <= len(bp) <= 8) or not all(
            isinstance(x, str) and x.strip() for x in bp
        ):
            raise DeckValidationError(f"Slide {sid}: brain.beam_palette must be 1..8 hex strings")
    for opt_f, lo, hi in (
        ("camera_orbit_deg_per_sec", 0.5, 40.0),
        ("camera_radius", 4.0, 24.0),
        ("aurora_intensity", 0.0, 2.0),
        ("bloom_hint", 0.0, 3.0),
    ):
        if brain.get(opt_f) is not None:
            fv = brain[opt_f]
            if not _is_number(fv) or not (lo <= float(fv) <= hi):
                raise DeckValidationError(f"Slide {sid}: brain.{opt_f} must be in [{lo}, {hi}]")
    if brain.get("hub_color") is not None and (
        not isinstance(brain["hub_color"], str) or not str(brain["hub_color"]).strip()
    ):
        raise DeckValidationError(f"Slide {sid}: brain.hub_color must be a non-empty string")


def _check_silicon_inside_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    silicon = slide.get("silicon")
    if not isinstance(silicon, dict):
        raise DeckValidationError(f"Slide {sid}: silicon_inside_3d requires a silicon object")
    for req in ("stage_label", "chip_focus"):
        if not isinstance(silicon.get(req), str) or not str(silicon.get(req)).strip():
            raise DeckValidationError(f"Slide {sid}: silicon.{req} must be a non-empty string")
    model = silicon.get("model") or "cinema/silicon_inside/motherboard.glb"
    model_rel = _validate_safe_public_rel(model, "silicon.model", sid)
    if Path(model_rel).suffix.lower() not in {".glb", ".gltf"}:
        raise DeckValidationError(f"Slide {sid}: silicon.model must be .glb/.gltf")
    if check_assets and not (PUBLIC_DIR / model_rel).is_file():
        raise DeckValidationError(f"Slide {sid}: silicon.model not found: {PUBLIC_DIR / model_rel}")
    silicon["model"] = model_rel
    if silicon.get("plate") is not None:
        plate_rel = _validate_safe_public_rel(silicon.get("plate"), "silicon.plate", sid)
        if Path(plate_rel).suffix.lower() not in ALLOWED_CINEMA_IMAGE_EXTS:
            raise DeckValidationError(f"Slide {sid}: silicon.plate must be an image")
        if check_assets and not (PUBLIC_DIR / plate_rel).is_file():
            raise DeckValidationError(f"Slide {sid}: silicon.plate not found: {PUBLIC_DIR / plate_rel}")
        silicon["plate"] = plate_rel
    cam = silicon.get("camera_mode")
    if cam is not None and cam not in ("fly", "macro", "top", "orbit"):
        raise DeckValidationError(
            f"Slide {sid}: silicon.camera_mode must be fly|macro|top|orbit"
        )
    ticks = silicon.get("ticker_lines")
    if ticks is not None:
        if not isinstance(ticks, list) or not (1 <= len(ticks) <= 8) or not all(
            isinstance(x, str) and x.strip() for x in ticks
        ):
            raise DeckValidationError(f"Slide {sid}: silicon.ticker_lines must be 1..8 non-empty strings")
    wrap_layers = silicon.get("wrap_layers")
    if wrap_layers is not None:
        if not isinstance(wrap_layers, list) or not (2 <= len(wrap_layers) <= 8):
            raise DeckValidationError(f"Slide {sid}: silicon.wrap_layers must be 2..8 layer objects")
        for w_idx, layer in enumerate(wrap_layers):
            if not isinstance(layer, dict):
                raise DeckValidationError(f"Slide {sid}: silicon.wrap_layers[{w_idx}] must be an object")
            w_file = _validate_safe_public_rel(layer.get("file"), f"silicon.wrap_layers[{w_idx}].file", sid)
            if Path(w_file).suffix.lower() not in ALLOWED_CINEMA_IMAGE_EXTS:
                raise DeckValidationError(
                    f"Slide {sid}: silicon.wrap_layers[{w_idx}].file must be an image"
                )
            if check_assets and not (PUBLIC_DIR / w_file).is_file():
                raise DeckValidationError(
                    f"Slide {sid}: silicon.wrap_layers[{w_idx}].file not found: {PUBLIC_DIR / w_file}"
                )
            layer["file"] = w_file
            if layer.get("at") is not None:
                atv = layer["at"]
                if not _is_number(atv) or not (0.0 <= float(atv) <= 1.0):
                    raise DeckValidationError(
                        f"Slide {sid}: silicon.wrap_layers[{w_idx}].at must be in [0,1]"
                    )
    if silicon.get("wrap_mask") is not None:
        wm = _validate_safe_public_rel(silicon.get("wrap_mask"), "silicon.wrap_mask", sid)
        if Path(wm).suffix.lower() not in ALLOWED_CINEMA_IMAGE_EXTS:
            raise DeckValidationError(f"Slide {sid}: silicon.wrap_mask must be an image")
        if check_assets and not (PUBLIC_DIR / wm).is_file():
            raise DeckValidationError(f"Slide {sid}: silicon.wrap_mask not found: {PUBLIC_DIR / wm}")
        silicon["wrap_mask"] = wm


def _check_kpi_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str) -> None:
    kpis = slide.get("kpis") or []
    if not (1 <= len(kpis) <= 4):
        raise DeckValidationError(f"Slide {sid}: kpi needs 1..4 kpis, got {len(kpis)}")
    for k in kpis:
        if not isinstance(k, dict):
            raise DeckValidationError(f"Slide {sid}: each kpi must be an object with value and label")
        value = str(k.get("value", "")).strip()
        label = str(k.get("label", "")).strip()
        if not value or len(value) > 12 or not label:
            raise DeckValidationError(f"Slide {sid}: each kpi needs value (1..12 chars) and label")



# Per-type slide checks. Phase = position in _validate_and_annotate relative to the shared
# per-slide checks, kept so the first error reported for a slide with several faults is unchanged.
_SLIDE_TYPE_CHECKS: dict[str, tuple[int, Callable[..., None]]] = {
    "screen_split": (0, _check_screen_split_slide),
    "ui_recording": (0, _check_ui_recording_slide),
    "arch_flow": (0, _check_arch_flow_slide),
    "timeline": (0, _check_timeline_slide),
    "terminal": (0, _check_terminal_slide),
    "quote": (0, _check_quote_slide),
    "ledger_layers": (0, _check_ledger_layers_slide),
    "tx_journey": (0, _check_tx_journey_slide),
    "mesh_network": (0, _check_mesh_network_slide),
    "protocol_cosmos": (0, _check_protocol_cosmos_slide),
    "versus_split": (0, _check_versus_split_slide),
    "chart_story": (0, _check_chart_story_slide),
    "stat_burst": (0, _check_stat_burst_slide),
    "broll_cinematic": (0, _check_broll_cinematic_slide),
    "cinema_clip": (0, _check_cinema_clip_slide),
    "radar_arena": (0, _check_radar_arena_slide),
    "radar_heart_3d": (0, _check_radar_heart_3d_slide),
    "model_3d": (0, _check_model_3d_slide),
    "bento_grid": (0, _check_bento_grid_slide),
    "device_showcase": (0, _check_device_showcase_slide),
    "animated_chart": (0, _check_animated_chart_slide),
    "cinema_stage": (0, _check_cinema_stage_slide),
    "before_after": (1, _check_before_after_slide),
    "universe_inside_3d": (1, _check_universe_inside_3d_slide),
    "brain_graph_3d": (1, _check_brain_graph_3d_slide),
    "silicon_inside_3d": (1, _check_silicon_inside_3d_slide),
    "kpi": (2, _check_kpi_slide),
}


def _validate_and_annotate(deck: dict, *, check_assets: bool = True) -> None:
    """Fail-closed schema validation that also annotates `deck` in place. Internal: use prepare_deck/validate_deck."""
    if not isinstance(deck.get("slug"), str) or not deck["slug"].strip():
        raise DeckValidationError("deck.slug must be a non-empty string")
    slides = deck.get("slides")
    if not isinstance(slides, list) or not slides:
        raise DeckValidationError("deck.slides must be a non-empty list")

    theme = deck.get("theme", "neon_cyber")
    if theme not in ALLOWED_THEMES:
        raise DeckValidationError(f"Unsupported theme {theme!r}; allowed: {sorted(ALLOWED_THEMES)}")

    caption_style = deck.get("caption_style", "box")
    if not isinstance(caption_style, str) or caption_style not in ALLOWED_CAPTION_STYLES:
        raise DeckValidationError(
            f"Unsupported caption_style {caption_style!r}; allowed: {sorted(ALLOWED_CAPTION_STYLES)}"
        )

    aspect = deck.get("aspect", "16:9")
    if aspect not in ASPECT_DIMS:
        raise DeckValidationError(f"Unsupported aspect {aspect!r}; allowed: {sorted(ASPECT_DIMS)}")

    try:
        validate_render_block(deck.get("render"))
    except RenderQualityError as exc:
        raise DeckValidationError(f"render: {exc}") from exc

    try:
        parse_pacing(deck.get("pacing"))
    except PacingError as exc:
        raise DeckValidationError(f"pacing: {exc}") from exc

    dubbing = deck.get("dubbing")
    if dubbing is not None:
        if not isinstance(dubbing, dict):
            raise DeckValidationError("dubbing must be an object")
        min_f = float(dubbing.get("min_rate_factor", ISO_MIN_RATE_FACTOR))
        max_f = float(dubbing.get("max_rate_factor", ISO_MAX_RATE_FACTOR))
        if not (0.75 <= min_f <= 1.0 <= max_f <= 1.35):
            raise DeckValidationError(
                f"dubbing rate bounds must satisfy 0.75 <= min <= 1.0 <= max <= 1.35, got {min_f}..{max_f}"
            )

    bg = deck.get("background") or {}
    if bg.get("enabled"):
        if bg.get("provider", "pixabay") not in {"pexels", "pixabay", "coverr"}:
            raise DeckValidationError(
                f"background.provider must be pexels, pixabay, or coverr, got {bg.get('provider')!r}"
            )
    music = deck.get("music") or {}
    if music.get("enabled"):
        vol = float(music.get("volume", 0.12))
        if not 0.0 < vol <= 0.3:
            raise DeckValidationError(f"music.volume must be in (0, 0.3], got {vol}")
        if music.get("file") and Path(str(music["file"])).name != str(music["file"]):
            raise DeckValidationError("music.file must be a plain file name inside assets/music")
    if "duck_db" in music:
        duck_db = float(music["duck_db"])
        if not -24.0 <= duck_db <= 0.0:
            raise DeckValidationError(f"music.duck_db must be in [-24, 0], got {duck_db}")
    if "spectral_carve_db" in music:
        # Opt-in Phase 3 stem carve: 1-4 kHz presence band is cut from the music score during speech.
        carve_db = float(music["spectral_carve_db"])
        if not -24.0 <= carve_db <= 0.0:
            raise DeckValidationError(f"music.spectral_carve_db must be in [-24, 0], got {carve_db}")

    if "brand_kit" in deck and deck["brand_kit"] is not None:
        from brand_kits import BrandKitError, enforce_brand_kit_or_raise, load_brand_kit

        bk_id = str(deck["brand_kit"]).strip()
        try:
            load_brand_kit(bk_id)
            enforce_brand_kit_or_raise(deck)
        except BrandKitError as exc:
            raise DeckValidationError(str(exc)) from exc

    if "director_preset" in deck and deck["director_preset"] is not None:
        from director_presets import DIRECTOR_PRESETS

        dp_id = str(deck["director_preset"]).strip()
        if dp_id not in DIRECTOR_PRESETS:
            raise DeckValidationError(
                f"Unsupported director_preset {dp_id!r}; allowed: {sorted(DIRECTOR_PRESETS)}"
            )

    transition = deck.get("transition") or {}
    tr_style = str(transition.get("style", "fade"))
    if tr_style not in ALLOWED_TRANSITIONS:
        raise DeckValidationError(f"Unsupported transition.style {tr_style!r}; allowed: {sorted(ALLOWED_TRANSITIONS)}")
    tr_frames = int(transition.get("frames", 12))
    if tr_style != "none" and not (6 <= tr_frames <= 24):
        raise DeckValidationError(f"transition.frames must be in [6, 24], got {tr_frames}")

    sfx = deck.get("sfx") or {}
    if "volume" in sfx:
        sv = float(sfx["volume"])
        if not 0.0 <= sv <= 0.5:
            raise DeckValidationError(f"sfx.volume must be in [0, 0.5], got {sv}")
    # Wave 4D: named SFX gain preset and loudness target. Unknown names fail closed.
    try:
        resolve_sfx_profile(sfx)
        effective_sfx_volume(sfx, float(sfx.get("volume", 0.22)))
        resolve_loudness_profile(deck.get("audio") or {})
    except AudioProfileError as exc:
        raise DeckValidationError(str(exc)) from exc

    # Video engine for cinema clips. "offthread" (default, unchanged) or "media" (@remotion/media, opt-in).
    media_engine = deck.get("media_engine")
    if media_engine is not None and media_engine not in ALLOWED_MEDIA_ENGINES:
        raise DeckValidationError(f"media_engine must be one of {sorted(ALLOWED_MEDIA_ENGINES)}, got {media_engine!r}")

    voice = deck.get("voice") or {}
    lang = deck_lang(deck)
    if lang not in ALLOWED_SPEAKERS_BY_LANG:
        raise DeckValidationError(f"Unsupported language {lang!r}; allowed: {sorted(ALLOWED_SPEAKERS_BY_LANG)}")
    default_speaker = DEFAULT_SPEAKER_BY_LANG[lang]
    speaker = voice.get("speaker", default_speaker)
    if not _speaker_allowed(speaker, lang):
        raise DeckValidationError(
            f"Unsupported speaker {speaker!r} for lang={lang!r}; allowed: {sorted(ALLOWED_SPEAKERS_BY_LANG[lang])} "
            "or an adapter id (openai:<voice>, elevenlabs:<voice_id>, qwen3:<name>)"
        )
    if voice.get("mode") == "podcast":
        sp_b = voice.get("speaker_b") or DEFAULT_PARTNER.get(speaker, default_speaker)
        if not _speaker_allowed(sp_b, lang):
            raise DeckValidationError(f"Unsupported podcast speaker_b {sp_b!r} for lang={lang!r}")
    fallback = voice.get("fallback_speaker")
    if fallback is not None:
        # The fallback must be an offline voice: otherwise "offline" would still need the network.
        if fallback not in ALLOWED_SPEAKERS_BY_LANG[lang] or fallback in EDGE_RU_VOICES or is_adapter_speaker(fallback):
            raise DeckValidationError(
                f"fallback_speaker {fallback!r} must be an offline {lang!r} voice (e.g. eugene)"
            )

    seen_ids: set[str] = set()
    for idx, slide in enumerate(slides):
        sid = slide.get("id")
        stype = slide.get("type")
        if not isinstance(sid, str) or not sid or sid in seen_ids:
            raise DeckValidationError(f"Slide #{idx} has missing or duplicate id: {sid!r}")
        seen_ids.add(sid)
        if slide.get("min_duration_sec") is not None:
            md = slide["min_duration_sec"]
            if not _is_number(md) or not (1 <= float(md) <= 120):
                raise DeckValidationError(f"Slide {sid}: min_duration_sec must be a number in 1..120")
        if slide.get("target_duration_sec") is not None:
            td = slide["target_duration_sec"]
            if not _is_number(td) or not (1 <= float(td) <= 120):
                raise DeckValidationError(f"Slide {sid}: target_duration_sec must be a number in 1..120")
        if slide.get("background_query") is not None:
            from stock_media import StockMediaError, validate_query  # noqa: E402

            try:
                validate_query(str(slide["background_query"]))
            except StockMediaError as exc:
                raise DeckValidationError(f"Slide {sid}: {exc}") from exc
        if stype not in ALLOWED_TYPES:
            raise DeckValidationError(f"Slide {sid}: unsupported type {stype!r}")
        has_stage_turns = (
            stype == "cinema_stage"
            and isinstance(slide.get("cinema_stage"), dict)
            and bool(slide["cinema_stage"].get("turns"))
        )
        has_live_audio = isinstance(slide.get("voice_audio"), str) and bool(slide["voice_audio"].strip())
        if slide.get("voice_audio") is not None:
            va_rel = _validate_safe_public_rel(slide["voice_audio"], "voice_audio", sid)
            if Path(va_rel).suffix.lower() not in {".wav", ".mp3", ".m4a", ".flac", ".ogg"}:
                raise DeckValidationError(f"Slide {sid}: voice_audio unsupported extension: {va_rel}")
            if check_assets and not (PUBLIC_DIR / va_rel).is_file():
                raise DeckValidationError(f"Slide {sid}: voice_audio asset not found: {PUBLIC_DIR / va_rel}")
        if (
            not slide.get("voice_ssml")
            and not slide.get("voice_text")
            and not slide.get("dialogue")
            and not has_stage_turns
            and not has_live_audio
        ):
            raise DeckValidationError(f"Slide {sid}: missing voice_ssml, voice_text, voice_audio, or dialogue")
        type_phase, type_check = _SLIDE_TYPE_CHECKS.get(stype, (-1, None))
        if type_phase == 0:
            type_check(slide, sid, stype, deck=deck, check_assets=check_assets, lang=lang,
                       default_speaker=default_speaker)

        # Audio-reactive overlay driven by the slide's own narration WAV (see src/composition/voiceBars.tsx).
        if slide.get("audio_viz") is not None and slide.get("audio_viz") not in ALLOWED_AUDIO_VIZ:
            raise DeckValidationError(
                f"Slide {sid}: audio_viz must be one of {sorted(ALLOWED_AUDIO_VIZ)}, got {slide.get('audio_viz')!r}"
            )

        if slide.get("transition") is not None and slide.get("transition") not in ALLOWED_TRANSITIONS:
            raise DeckValidationError(
                f"Slide {sid}: transition must be one of {sorted(ALLOWED_TRANSITIONS)}, got {slide.get('transition')!r}"
            )

        if type_phase == 1:
            type_check(slide, sid, stype, deck=deck, check_assets=check_assets, lang=lang,
                       default_speaker=default_speaker)

        for jl_key in ("audio_lead_sec", "audio_lag_sec"):
            if slide.get(jl_key) is not None:
                jv = slide[jl_key]
                if not _is_number(jv) or not (0.0 <= float(jv) <= 1.5):
                    raise DeckValidationError(f"Slide {sid}: {jl_key} must be in [0.0, 1.5]")
        if slide.get("lower_third") is not None:
            lt = slide["lower_third"]
            if not isinstance(lt, dict) or not str(lt.get("name") or "").strip():
                raise DeckValidationError(f"Slide {sid}: lower_third must be an object with non-empty 'name'")
            if lt.get("duration_sec") is not None:
                if not _is_number(lt["duration_sec"]) or not (1.0 <= float(lt["duration_sec"]) <= 30.0):
                    raise DeckValidationError(f"Slide {sid}: lower_third.duration_sec must be in 1..30")

        if slide.get("sfx") is not None:
            slide_sfx = slide["sfx"]
            if not isinstance(slide_sfx, list) or len(slide_sfx) > 8:
                raise DeckValidationError(f"Slide {sid}: sfx must be a list of 0..8 cues")
            for q_idx, cue in enumerate(slide_sfx):
                if not isinstance(cue, dict):
                    raise DeckValidationError(f"Slide {sid}: sfx[{q_idx}] must be an object")
                has_src = cue.get("src") is not None
                has_name = cue.get("name") is not None
                if has_src == has_name:
                    raise DeckValidationError(f"Slide {sid}: sfx[{q_idx}] needs exactly one of src (file) or name (library)")
                if has_name:
                    if cue["name"] not in SFX_LIBRARY_NAMES:
                        raise DeckValidationError(
                            f"Slide {sid}: sfx[{q_idx}].name {cue['name']!r} is not in the SFX library: {sorted(SFX_LIBRARY_NAMES)}"
                        )
                    # Library files are generated by resolve_deck_sfx() before rendering (not checked here).
                    cue_src = f"sfx/library/{cue['name']}.wav"
                else:
                    cue_src = _validate_safe_public_rel(cue.get("src"), f"sfx[{q_idx}].src", sid)
                ext = Path(cue_src).suffix.lower()
                if ext not in ALLOWED_SFX_EXTS:
                    raise DeckValidationError(
                        f"Slide {sid}: sfx[{q_idx}].src unsupported audio extension {ext!r}; allowed: {sorted(ALLOWED_SFX_EXTS)}"
                    )
                if check_assets and has_src:
                    cue_path = PUBLIC_DIR / cue_src
                    if not cue_path.is_file():
                        raise DeckValidationError(f"Slide {sid}: sfx[{q_idx}].src file not found: {cue_path}")
                at_sec = cue.get("at_sec")
                if not _is_number(at_sec) or float(at_sec) < 0.0:
                    raise DeckValidationError(f"Slide {sid}: sfx[{q_idx}].at_sec must be a number >= 0")
                if cue.get("volume") is not None:
                    cv = cue["volume"]
                    if not _is_number(cv) or not (0.0 < float(cv) <= 1.0):
                        raise DeckValidationError(f"Slide {sid}: sfx[{q_idx}].volume must be in (0, 1.0]")
                if cue.get("duration_sec") is not None:
                    cd = cue["duration_sec"]
                    if not _is_number(cd) or float(cd) <= 0.0:
                        raise DeckValidationError(f"Slide {sid}: sfx[{q_idx}].duration_sec must be > 0")
        if slide.get("music_cue") is not None:
            if not music.get("enabled"):
                raise DeckValidationError(
                    f"Slide {sid}: music_cue requires deck.music.enabled=true (refusing silently ignored cue)"
                )
            try:
                validate_music_cue(
                    slide["music_cue"],
                    f"Slide {sid}",
                    music_dir=MUSIC_DIR,
                    check_files=check_assets,
                )
            except MusicDirectorError as exc:
                raise DeckValidationError(str(exc)) from exc
        if type_phase == 2:
            type_check(slide, sid, stype, deck=deck, check_assets=check_assets, lang=lang,
                       default_speaker=default_speaker)


def build_ambient_bed(duration_sec: int, sr: int) -> bytes:
    n = duration_sec * sr
    t = np.linspace(0, duration_sec, n, endpoint=False, dtype=np.float32)
    chords = [
        [146.83, 220.00, 261.63, 329.63],
        [116.54, 174.61, 220.00, 293.66],
        [130.81, 196.00, 293.66, 329.63],
        [110.00, 164.81, 220.00, 261.63],
    ]
    pad = np.zeros(n, dtype=np.float32)
    chord_len = 8.0
    for i in range(int(math.ceil(duration_sec / chord_len))):
        s_idx = int(i * chord_len * sr)
        e_idx = int(min((i + 1) * chord_len, float(duration_sec)) * sr)
        seg_t = t[s_idx:e_idx]
        seg_len = e_idx - s_idx
        if seg_len <= 0:
            continue
        env = np.ones(seg_len, dtype=np.float32)
        xf = min(int(1.2 * sr), seg_len // 3)
        if xf > 0:
            env[:xf] = np.linspace(0, 1, xf, dtype=np.float32)
            env[-xf:] = np.linspace(1, 0, xf, dtype=np.float32)
        seg = np.zeros(seg_len, dtype=np.float32)
        for j, f in enumerate(chords[i % len(chords)]):
            lfo = 0.78 + 0.22 * np.sin(2 * np.pi * (0.12 + j * 0.03) * seg_t)
            seg += lfo * (0.55 * np.sin(2 * np.pi * f * seg_t) + 0.2 * np.sin(2 * np.pi * f * 0.5 * seg_t))
        pad[s_idx:e_idx] += seg * env

    pad *= 0.88 + 0.12 * np.sin(2 * np.pi * 1.0 * t)
    pad = pad / (np.max(np.abs(pad)) + 1e-6) * 0.34
    fi, fo = int(1.5 * sr), int(2.5 * sr)
    pad[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)
    pad[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)
    return (np.clip(pad, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()


def postprocess_voice(x: np.ndarray) -> np.ndarray:
    """Clean a Silero clip for production. Float32 in, float32 out, peak <= -1 dBFS."""
    from scipy.signal import butter, sosfiltfilt

    sos = butter(2, VOICE_HIGHPASS_HZ, btype="highpass", fs=SR, output="sos")
    y = x.astype(np.float64)
    y = y - y.mean()
    y = sosfiltfilt(sos, y)
    fade = int(0.02 * SR)
    if len(y) > 2 * fade:
        y[:fade] *= np.linspace(0.0, 1.0, fade)
        y[-fade:] *= np.linspace(1.0, 0.0, fade)
    rms = float(np.sqrt(np.mean(y ** 2))) + 1e-12
    y = y * (10 ** (VOICE_TARGET_RMS_DBFS / 20) / rms)
    ceiling = 10 ** (VOICE_PEAK_CEILING_DBFS / 20)
    peak = float(np.max(np.abs(y))) or 1.0
    if peak > ceiling:
        y = y * (ceiling / peak)
    return y.astype(np.float32)


def ensure_silero(lang: str = "ru", *, allow_download: bool = True) -> Path:
    url, path = SILERO_MODELS[lang]
    if path.is_file():
        return path
    if not allow_download:
        raise DeckValidationError(
            f"--offline-only / Privacy Lock: Silero model missing at {path} "
            f"(refusing network download of {url})"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f"[tts] downloading Silero ({lang}) model -> {path}")
    urllib.request.urlretrieve(url, path)
    return path


def _plain_spoken_text(slide: dict) -> str:
    raw = slide.get("voice_text") or slide.get("voice_ssml") or ""
    if not raw and slide.get("type") == "cinema_stage":
        turns = (slide.get("cinema_stage") or {}).get("turns") or []
        raw = " ".join(str(t.get("text") or "") for t in turns if isinstance(t, dict))
    text = re.sub(r"<[^>]+>", " ", raw)
    text = html.unescape(text)
    text = text.replace("+", "")
    return " ".join(text.split())


def _split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text) if p.strip()]
    return parts or ([text] if text else [])


def _fmt_ts(sec: float, sep: str) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def write_subtitles(resolved: dict) -> tuple[Path, Path]:
    out_dir = ROOT / "out"
    out_dir.mkdir(parents=True, exist_ok=True)
    slug = resolved["slug"]
    srt_path = out_dir / f"{slug}.srt"
    vtt_path = out_dir / f"{slug}.vtt"

    srt_lines: list[str] = []
    vtt_lines: list[str] = ["WEBVTT", ""]
    idx = 1
    running_offset = 0.0
    for slide in resolved["slides"]:
        offset = float(slide.get("start_sec", running_offset))
        for cue in slide.get("captions") or []:
            start = offset + float(cue["start_sec"])
            end = offset + float(cue["end_sec"])
            prefix = f"[{cue['speaker']}] " if cue.get("speaker") else ""
            text = prefix + cue["text"]
            srt_lines += [str(idx), f"{_fmt_ts(start, ',')} --> {_fmt_ts(end, ',')}", text, ""]
            vtt_lines += [f"{_fmt_ts(start, '.')} --> {_fmt_ts(end, '.')}", text, ""]
            idx += 1
        running_offset = offset + float(slide["duration_sec"])

    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")
    vtt_path.write_text("\n".join(vtt_lines), encoding="utf-8")
    print(f"[subs] wrote {srt_path.name} & {vtt_path.name} ({idx - 1} cues)")
    return srt_path, vtt_path


MUSIC_DIR = ROOT / "assets" / "music"
MUSIC_EXTS = {".mp3", ".wav", ".m4a", ".ogg"}


def attach_stock_media(deck: dict, resolved_slides: list[dict]) -> list[dict]:
    """Fetch a free stock clip for each slide that has background_query (only when background.enabled)."""
    bg = deck.get("background") or {}
    if not bg.get("enabled"):
        return []
    from stock_media import StockMediaError, fetch_background  # noqa: E402

    provider = bg.get("provider", "pixabay")
    aspect = deck.get("aspect", "16:9")
    credits: list[dict] = []
    for s in resolved_slides:
        query = s.get("background_query")
        if not query:
            continue
        try:
            media = fetch_background(provider, str(query), aspect, deck["slug"], s["id"])
        except StockMediaError as exc:
            raise DeckValidationError(f"Slide {s['id']}: {exc}") from exc
        s["media"] = media
        credits.append({"slide": s["id"], "credit": media["credit"], "credit_url": media["credit_url"]})
        print(f"[media] {s['id']}: {media['credit']} ({provider}, query={media['query']!r})")
    return credits


def attach_music(deck: dict, resolved: dict) -> None:
    """Attach background music or render a pre-mixed per-slide score WAV; fail closed if missing."""
    import shutil

    m = deck.get("music") or {}
    if not m.get("enabled"):
        return
    files = sorted(p for p in MUSIC_DIR.glob("*") if p.is_file() and p.suffix.lower() in MUSIC_EXTS)
    if m.get("file"):
        chosen = MUSIC_DIR / Path(str(m["file"])).name
        if not chosen.is_file():
            raise DeckValidationError(f"music.file {m['file']!r} not found in assets/music")
    else:
        if not files:
            raise DeckValidationError("music.enabled is true but assets/music has no audio files (mp3/wav/m4a/ogg)")
        chosen = files[0]
    dest_dir = PUBLIC_DIR / "music"
    dest_dir.mkdir(parents=True, exist_ok=True)
    resolved_slides = resolved.get("slides") or []
    has_cues = any(isinstance(sl, dict) and sl.get("music_cue") is not None for sl in resolved_slides)
    carve_db = m.get("spectral_carve_db")
    # The carve lives in the directed-score path; if requested it must run there (never silently skipped).
    needs_score = has_cues or carve_db is not None
    if needs_score and float(resolved.get("total_seconds") or 0.0) > 0.0:
        dest = dest_dir / f"{deck['slug']}_score.wav"
        # Global speech windows (slide start + slide-local window) for the 1-4 kHz vocal-pocket carve.
        global_speech: list[tuple[float, float]] = []
        if carve_db is not None:
            for sl in resolved_slides:
                base = float(sl.get("start_sec") or 0.0)
                for win in sl.get("speech_windows") or []:
                    if isinstance(win, (list, tuple)) and len(win) >= 2:
                        global_speech.append((base + float(win[0]), base + float(win[1])))
        try:
            score_info = render_music_score(
                resolved_slides,
                float(resolved["total_seconds"]),
                chosen,
                dest,
                music_dir=MUSIC_DIR,
                speech_windows_global=global_speech if carve_db is not None else None,
                spectral_carve_db=float(carve_db) if carve_db is not None else None,
            )
        except MusicDirectorError as exc:
            raise DeckValidationError(f"music_director: {exc}") from exc
        resolved["music_spectral_carve_db"] = float(carve_db) if carve_db is not None else None
        resolved["music_speech_windows_count"] = len(global_speech)
        resolved["music_file"] = f"music/{dest.name}"
        resolved["music_volume"] = float(m.get("volume", 0.12))
        resolved["music_tracks_used"] = score_info["tracks_used"]
        resolved["music_score_sha256"] = score_info["sha256"]
        print(
            f"[music] directed score -> {dest.name} (tracks={len(score_info['tracks_used'])}, "
            f"cues={len(score_info['cues_applied'])}, volume={resolved['music_volume']})"
        )
        return
    dest = dest_dir / f"{deck['slug']}{chosen.suffix.lower()}"
    shutil.copyfile(chosen, dest)
    resolved["music_file"] = f"music/{dest.name}"
    resolved["music_volume"] = float(m.get("volume", 0.12))
    resolved["music_tracks_used"] = [chosen.name]
    print(f"[music] {chosen.name} -> {dest.name} (volume={resolved['music_volume']})")


class VoiceSynth:
    """Routes each speaker to its engine (Silero RU/EN or Kokoro EN). Engines load lazily; no fallback."""

    def __init__(self, rate: str, *, allow_network_model_download: bool = True) -> None:
        self.rate = rate
        self.allow_network_model_download = allow_network_model_download
        self._silero: dict[str, object] = {}
        self._kokoro: KokoroEngine | None = None

    def _silero_model(self, lang: str):
        if lang not in self._silero:
            # torch is imported lazily: only the offline Silero fallback needs it, and importing it at
            # module level made every deck/MCP/gate test (and CI without torch) fail at import time.
            import torch

            model = torch.package.PackageImporter(
                str(ensure_silero(lang, allow_download=self.allow_network_model_download))
            ).load_pickle("tts_models", "model")
            model.to(torch.device("cpu"))
            self._silero[lang] = model
        return self._silero[lang]

    def synth_with_timings(
        self, speaker: str, plain: str, ssml: str | None = None
    ) -> tuple[np.ndarray, list[dict]]:
        """Return (mono float32 audio at SR, word timing events) for one utterance. Events are empty when the engine gives none."""
        if is_adapter_speaker(speaker):
            # Optional OpenAI / ElevenLabs / Qwen3 adapters. They take plain text only: an SSML prosody
            # request is refused rather than silently ignored.
            if ssml:
                raise TTSAdapterError(f"voice_ssml is not supported by adapter voice {speaker!r}")
            return synth_adapter_speaker(speaker, plain, SR, rate=self.rate), []
        if speaker in EDGE_VOICES:
            # Edge reads plain text; apply the same Latin->Cyrillic respelling as Silero so brand names are voiced.
            audio, boundaries = synth_edge_with_timings(speaker, normalize_ru_ssml(plain), SR, rate=self.rate)
            # Edge voices measured -10..-13 dB sibilance/speech (Silero -19..-20 dB). Gentle de-essing:
            # only peaks above the file's 75th percentile are reduced, by at most 4 dB; loudness unchanged.
            return deess(audio, SR, max_cut_db=4.0, over_db=3.0, ratio=2.0), boundaries
        engine = speaker_engine(speaker)
        if engine == "kokoro_v1":
            if self._kokoro is None:
                self._kokoro = KokoroEngine()
            return self._kokoro.synth(plain, speaker, self.rate, SR), []
        model = self._silero_model("en" if engine == "silero_v3_en" else "ru")
        payload = ssml or f'<speak><prosody rate="{self.rate}">{escape(plain)}</prosody></speak>'
        if engine == "silero_v5_ru":
            # Silero v5 RU cannot voice Latin letters; respell them (tags and entities untouched).
            payload = normalize_ru_ssml(payload)
        raw = model.apply_tts(ssml_text=payload, speaker=speaker, sample_rate=SR).detach().cpu().numpy()
        return raw.astype(np.float32), []

    def synth(self, speaker: str, plain: str, ssml: str | None = None) -> np.ndarray:
        """Return mono float32 audio at SR for one utterance."""
        audio, _ = self.synth_with_timings(speaker, plain, ssml)
        return audio


def _load_live_voice_mono(path: Path, sr: int = SR) -> np.ndarray:
    """Load a user live-voice recording as mono float32 at ``sr`` Hz (fail-closed)."""
    if not path.is_file():
        raise DeckValidationError(f"Live voice audio not found: {path}")
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wf:
            if wf.getsampwidth() == 2 and wf.getframerate() == sr:
                raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
                if wf.getnchannels() > 1:
                    raw = raw.reshape(-1, wf.getnchannels()).mean(axis=1)
                if raw.size > 0:
                    return raw
    from media_qa import MediaQAError, _find_video_qa_ffmpeg
    try:
        ffmpeg = _find_video_qa_ffmpeg()
    except MediaQAError as exc:
        raise DeckValidationError(f"ffmpeg required to decode live audio {path.name}: {exc}") from exc
    r = subprocess.run(
        [ffmpeg, "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(sr), "-f", "s16le", "-"],
        capture_output=True, timeout=60,
    )
    if r.returncode != 0 or not r.stdout:
        raise DeckValidationError(f"Failed to decode live audio {path.name}: {r.stderr.decode('utf-8', 'replace')[:200]}")
    return np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0


def _captions_from_live_words(words: list[dict], *, chunk_words: int = 8) -> list[dict]:
    """Group slide-local word timings [{w, start, end}] into CaptionCue dicts for karaoke/highlight."""
    clean = [
        {"w": str(w.get("w") or w.get("word") or "").strip(), "start": float(w["start"]), "end": float(w["end"])}
        for w in words
        if isinstance(w, dict) and str(w.get("w") or w.get("word") or "").strip()
    ]
    cues: list[dict] = []
    for i in range(0, len(clean), chunk_words):
        grp = clean[i : i + chunk_words]
        cues.append({
            "start_sec": round(grp[0]["start"], 3),
            "end_sec": round(max(grp[-1]["end"], grp[0]["start"] + 0.2), 3),
            "text": " ".join(w["w"] for w in grp),
            "words": grp,
        })
    return cues


def _paced_synth(
    synther: "VoiceSynth",
    speaker: str,
    plain: str,
    slide: dict,
    spec: "PacingSpec | None",
    base_rate: str,
    sid: str,
    *,
    dubbing: dict | None = None,
) -> tuple[np.ndarray, list[dict], str, float | None]:
    """Synthesize one single-speaker slide; with pacing or isochronous dubbing, adjust rate in bounded passes.

    Returns (audio, bounds, rate_used, measured_wpm). Slides with voice_ssml keep their own prosody rate.
    The synther rate is restored to the deck base rate on return, so other slides are unaffected.
    """
    synther.rate = base_rate
    if slide.get("phrasing"):
        # Explicit phrase-level synthesis with measured silences (see scripts/speech_phrasing.py).
        # SSML <break> is not used here: the measured Silero effect on pauses was negligible.
        phrases = split_phrases(plain)
        raw = assemble(phrases, lambda t: synther.synth(speaker, t, None), SR)
        print(f"[phrasing] {sid}: {len(phrases)} phrases, {len(raw) / float(SR):.2f}s")
        return raw, [], base_rate, None
    raw, bounds = synther.synth_with_timings(speaker, plain, slide.get("voice_ssml") or None)
    target_dur_raw = slide.get("target_duration_sec")
    use_iso = target_dur_raw is not None and (dubbing is None or dubbing.get("isochronous", True))
    if spec is None and not use_iso:
        return raw, bounds, base_rate, None
    if slide.get("voice_ssml"):
        print(f"[pacing] {sid}: voice_ssml fixes its own prosody rate; automatic pacing not applied")
        return raw, bounds, base_rate, None

    base_pct = rate_pct(base_rate)
    cur = base_pct
    dur_sec = len(raw) / float(SR)
    wpm = words_per_minute(plain, dur_sec) if dur_sec > 0 else 0.0
    if use_iso:
        target_speech = max(0.8, float(target_dur_raw) - 1.3)
        min_f = float((dubbing or {}).get("min_rate_factor", ISO_MIN_RATE_FACTOR))
        max_f = float((dubbing or {}).get("max_rate_factor", ISO_MAX_RATE_FACTOR))
        print(f"[iso-dub] {sid}: {dur_sec:.2f}s at rate {format_rate(cur)} (target speech {target_speech:.2f}s)")
        for pass_no in range(1, MAX_PASSES + 1):
            new_pct = isochronous_rate(
                cur, dur_sec, target_speech, base_pct=base_pct, min_factor=min_f, max_factor=max_f,
            )
            if new_pct is None:
                break
            synther.rate = format_rate(new_pct)
            raw, bounds = synther.synth_with_timings(speaker, plain)
            cur = float(round(new_pct))
            dur_sec = len(raw) / float(SR)
            wpm = words_per_minute(plain, dur_sec) if dur_sec > 0 else 0.0
            print(f"[iso-dub] {sid}: pass {pass_no} -> rate {format_rate(cur)}, {dur_sec:.2f}s")
    else:
        assert spec is not None
        print(f"[pacing] {sid}: {wpm:.0f} wpm at rate {format_rate(cur)} (target {spec.target_wpm:g})")
        for pass_no in range(1, MAX_PASSES + 1):
            new_pct = next_rate(cur, wpm, spec)
            if new_pct is None:
                break
            synther.rate = format_rate(new_pct)
            raw, bounds = synther.synth_with_timings(speaker, plain)
            cur = float(round(new_pct))
            wpm = words_per_minute(plain, len(raw) / float(SR))
            print(f"[pacing] {sid}: pass {pass_no} -> rate {format_rate(cur)}, {wpm:.0f} wpm")
    synther.rate = base_rate
    return raw, bounds, format_rate(cur), wpm


def _word_events_for_clip(audio: np.ndarray, lang: str, tag: str, engine_events: list[dict]) -> list[dict]:
    """Word timing events for one voiced clip.

    Engine events win (Edge WordBoundary). English clips without engine events get local ASR word timestamps
    (faster-whisper) on the exact audio written to disk. If ASR is unavailable, returns [] and the caption
    builder uses the length-based estimate; the build log says which source was used.
    """
    if engine_events:
        return engine_events
    if lang != "en":
        return []
    try:
        events = transcribe_word_events(audio, SR)
    except WordTimingUnavailable as exc:
        print(f"[captions] {tag}: ASR word timing unavailable ({exc}); estimated timing used")
        return []
    print(f"[captions] {tag}: ASR word timing, {len(events)} words")
    return events


def skip_tts_source_error(resolved: dict, raw_deck_sha: str) -> str | None:
    """Return why --skip-tts must not reuse the shared deck_resolved.json, or None when it may.

    --skip-tts reuses one shared file for every deck, so its timeline, voice and text can belong to another
    deck (a Russian timeline was once rendered under the English slug). It is allowed only when that file
    records the fingerprint of this exact deck, which a full synthesis run writes.
    """
    recorded = resolved.get("source_deck_sha256")
    if not recorded:
        return ("deck_resolved.json does not record its source deck (source_deck_sha256 missing); "
                "run without --skip-tts so the narration is synthesized for this deck")
    if recorded != raw_deck_sha:
        return ("deck_resolved.json was synthesized from a different deck; "
                "run without --skip-tts so the narration is synthesized for this deck")
    return None


def collect_credits_lines(slug: str, resolved: dict) -> list[str]:
    """Collect deduplicated CC BY / CC BY-SA visual and music attribution lines for on-screen closing overlay."""
    lines: list[str] = []
    seen: set[str] = set()
    for raw in (resolved.get("credits_lines") or []):
        line = str(raw).strip()
        if line and line not in seen:
            seen.add(line)
            lines.append(line)
    credits_file = ROOT / "out" / f"{slug}_visual_credits.txt"
    if credits_file.is_file():
        for raw in credits_file.read_text(encoding="utf-8", errors="replace").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or line.startswith("Visual credits"):
                continue
            if line not in seen:
                seen.add(line)
                lines.append(line)
    from music_library import MusicLibraryError
    from publish_pack import music_credit_lines

    try:
        music_lines = music_credit_lines(resolved)
    except (MusicLibraryError, OSError, ValueError) as exc:
        uses_music = bool(
            resolved.get("music_file")
            or resolved.get("music_tracks_used")
            or (isinstance(resolved.get("music"), dict) and resolved["music"].get("file"))
            or any(isinstance(s, dict) and s.get("music_cue") for s in resolved.get("slides") or [])
        )
        if uses_music:
            raise RuntimeError(
                f"music catalog unreadable, CC BY attribution cannot be proven for this deck's music: {exc}"
            ) from exc
        music_lines = []
    for line in music_lines:
        clean = line.strip()
        if clean and clean not in seen:
            seen.add(clean)
            lines.append(clean)
    return lines


def bind_resolved_to_deck(resolved: dict, raw_deck_sha: str, *, only_slide: str) -> None:
    """Record (or clear) the deck fingerprint on a timeline before it is written to the shared file.

    A full-deck timeline records raw_deck_sha. A --only-slide timeline covers one slide, so it records nothing
    and cannot later be reused as the full deck by --skip-tts.
    """
    if only_slide.strip():
        resolved.pop("source_deck_sha256", None)
    else:
        resolved["source_deck_sha256"] = raw_deck_sha


def synthesize_deck(
    deck: dict,
    offline_only: bool = False,
    *,
    use_tts_cache: bool = True,
    tts_cache_dir: Path | None = None,
) -> dict:
    """Synthesize with the deck's online voice when Edge TTS is reachable; otherwise the offline fallback.

    The engine is chosen once for the WHOLE deck (never mixes voices). If Edge fails mid-deck, the deck is
    re-synthesized with the fallback. When offline_only=True, no network calls are made (Privacy Lock).
    The voice actually used is recorded as resolved["voice_used"].
    """
    cache_enabled = bool(use_tts_cache) and os.environ.get("DUP_NO_TTS_CACHE", "").strip() not in ("1", "true", "yes")
    extra_kw: dict[str, object] = {
        "allow_network_model_download": not offline_only,
    }
    if not cache_enabled:
        extra_kw["use_tts_cache"] = False
    if tts_cache_dir is not None:
        extra_kw["tts_cache_dir"] = tts_cache_dir

    voice = deck.get("voice") or {}
    lang = deck_lang(deck)
    default_speaker = DEFAULT_SPEAKER_BY_LANG[lang]
    speaker_a = voice.get("speaker", default_speaker)
    voice_mode = str(voice.get("mode") or "single").strip().lower()
    use_partner = voice_mode in ("dialogue", "alternating")
    speaker_b = (
        (voice.get("speaker_b") or DEFAULT_PARTNER.get(speaker_a, default_speaker))
        if use_partner
        else speaker_a
    )
    fallback = voice.get("fallback_speaker") or OFFLINE_FALLBACK_BY_LANG.get(lang, speaker_a)
    stage_voices: list[str] = [
        str(a.get("voice") or "")
        for sl in deck.get("slides") or []
        if sl.get("type") == "cinema_stage"
        for a in ((sl.get("cinema_stage") or {}).get("actors") or [])
        if isinstance(a, dict) and a.get("voice")
    ]
    online = (
        speaker_a in EDGE_VOICES
        or (use_partner and speaker_b in EDGE_VOICES)
        or any(v in EDGE_VOICES for v in stage_voices)
    )
    has_stage_edge = any(v in EDGE_VOICES for v in stage_voices)
    fallback_kw = {**extra_kw, "force_edge_fallback": fallback} if has_stage_edge else extra_kw

    if offline_only and (
        is_cloud_speaker(speaker_a)
        or is_cloud_speaker(speaker_b)
        or any(is_cloud_speaker(v) for v in stage_voices)
    ):
        # Privacy Lock: cloud voices send narration text to a third party, so they are refused outright.
        raise DeckValidationError(
            "--offline-only (Privacy Lock) forbids cloud TTS voices (openai:, elevenlabs:); use a local voice"
        )
    if offline_only:
        if (deck.get("background") or {}).get("enabled"):
            raise DeckValidationError("--offline-only forbids online stock background downloads (background.enabled=true)")
        if (deck.get("render") or {}).get("real_media") is True:
            raise DeckValidationError("--offline-only forbids render.real_media / Smart Real-Media sourcing")
        if online and lang not in OFFLINE_FALLBACK_BY_LANG:
            raise DeckValidationError(
                f"--offline-only forbids Edge TTS for lang={lang!r} (no offline Silero twin; use en/ru local voices)"
            )
        if online:
            print(f"[offline-only] skipping online Edge TTS -> local offline voice '{fallback}'")
            return _synthesize_deck_with(deck, fallback, fallback, voice_used=fallback, **fallback_kw)
        return _synthesize_deck_with(deck, speaker_a, speaker_b, voice_used=speaker_a, **extra_kw)
    if not online:
        return _synthesize_deck_with(deck, speaker_a, speaker_b, voice_used=speaker_a, **extra_kw)

    def _edge_offline_or_refuse(reason: str) -> dict:
        if lang not in OFFLINE_FALLBACK_BY_LANG:
            raise DeckValidationError(
                f"Edge TTS unavailable ({reason}) for lang={lang!r}; no offline Silero twin — refuse"
            )
        print(f"[voice] {reason} -> offline fallback '{fallback}' for the whole deck")
        return _synthesize_deck_with(deck, fallback, fallback, voice_used=fallback, **fallback_kw)

    if not edge_allowed():
        return _edge_offline_or_refuse("no egress grant for Edge TTS (internet off or not approved)")
    if not edge_available():
        return _edge_offline_or_refuse("no connection to Edge TTS")
    try:
        return _synthesize_deck_with(deck, speaker_a, speaker_b, voice_used=speaker_a, **extra_kw)
    except EdgeEngineError as exc:
        # Edge is intermittently unavailable: give the online voice one more full pass before falling back.
        print(f"[voice] Edge TTS failed ({exc}); pausing {EDGE_DECK_RETRY_PAUSE_SEC}s, then one more full pass")
        time.sleep(EDGE_DECK_RETRY_PAUSE_SEC)
    try:
        return _synthesize_deck_with(deck, speaker_a, speaker_b, voice_used=speaker_a, **extra_kw)
    except EdgeEngineError as exc:
        return _edge_offline_or_refuse(f"Edge TTS failed again ({exc})")


@dataclass(frozen=True)
class _VoiceCtx:
    """Deck-wide voicing settings shared by every slide of one synthesis pass."""

    deck: dict
    lang: str
    mode: str
    rate: str
    speaker_a: str
    speaker_b: str
    force_edge_fallback: str | None
    pacing_spec: "PacingSpec | None"
    fps: int
    synther: "VoiceSynth"
    cache: "SlideTTSCache"
    dsp_sig: str
    pron_sha: str
    asr_tag: str


@dataclass
class _SlideVoice:
    """One voiced slide: narration length, scene length and the timings the renderer needs."""

    dur: float
    scene_s: int
    captions: list[dict]
    speech_windows: list
    slide_rate_used: str
    slide_wpm: float | None
    stage_resolved_turns: list[dict] | None = None
    stage_lip_envelope: list[float] | None = None
    stage_viseme_frames: dict[str, list[float]] | None = None


def _scene_seconds(voice_delay_sec: float, dur: float) -> int:
    return max(2, math.ceil(voice_delay_sec + dur) + 1)


def _delay_frames(voice_delay_sec: float, fps: int) -> int:
    return max(0, int(round(voice_delay_sec * fps)))


def _pcm16(audio: np.ndarray) -> bytes:
    return (np.clip(audio, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()


def _write_mono_wav(path: Path, pcm: bytes) -> None:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm)


def _shift_stage_turns(turns: list[dict], voice_delay_sec: float) -> list[dict]:
    return [
        {
            **t,
            "start_sec": round(float(t["start_sec"]) + voice_delay_sec, 3),
            "end_sec": round(float(t["end_sec"]) + voice_delay_sec, 3),
        }
        for t in turns
    ]


def _voice_live_slide(
    ctx: _VoiceCtx, slide: dict, *, sid: str, plain: str, voice_delay_sec: float, wav_path: Path, live_voice_rel: str
) -> _SlideVoice:
    """A recorded narration (voice_audio): normalise, write the WAV, take word timings from the deck or ASR."""
    raw_live = _load_live_voice_mono(PUBLIC_DIR / live_voice_rel, SR)
    audio = postprocess_voice(raw_live)
    dur = len(audio) / float(SR)
    if dur <= 0.1:
        raise DeckValidationError(f"Slide {sid}: live voice_audio is empty ({live_voice_rel})")
    _write_mono_wav(wav_path, _pcm16(audio))
    speech_windows_zero = detect_speech_windows(audio, SR)
    raw_words = slide.get("voice_words") if isinstance(slide.get("voice_words"), list) else []
    if raw_words:
        captions_zero = _captions_from_live_words(raw_words)
    else:
        events = _word_events_for_clip(audio, ctx.lang, sid, [])
        captions_zero = build_word_captions(plain or slide.get("title") or "", dur, boundaries=events, offset_sec=0.0)
    voiced = _SlideVoice(
        dur=dur,
        scene_s=_scene_seconds(voice_delay_sec, dur),
        captions=shift_captions(captions_zero, voice_delay_sec),
        speech_windows=shift_speech_windows(speech_windows_zero, voice_delay_sec),
        slide_rate_used="live",
        slide_wpm=words_per_minute(plain, dur) if plain else None,
    )
    print(f"[live-voice] {sid} ({live_voice_rel}): {dur:.2f}s -> slide {voiced.scene_s}s")
    return voiced


def _stage_turn_jobs(ctx: _VoiceCtx, slide: dict) -> list[dict]:
    cs = slide.get("cinema_stage") or {}
    actor_map = {str(a["id"]): a for a in (cs.get("actors") or []) if isinstance(a, dict)}
    jobs = []
    for raw_t in cs.get("turns") or []:
        aid = str(raw_t["actor"])
        act = actor_map[aid]
        eff_voice = str(act.get("voice") or ctx.speaker_a)
        if ctx.force_edge_fallback and eff_voice in EDGE_VOICES:
            eff_voice = ctx.force_edge_fallback
        jobs.append({
            "actor": aid,
            "label": str(act.get("label") or aid),
            "voice": eff_voice,
            "text": str(raw_t["text"]),
            "camera": str(raw_t.get("camera") or "auto"),
            "emotion": str(raw_t.get("emotion") or "neutral"),
            "gaze": str(raw_t.get("gaze") or "auto"),
        })
    return jobs


def _podcast_turns(slide: dict, plain: str) -> list[tuple[str, str]]:
    raw_turns = slide.get("dialogue") or [
        {"speaker": "A" if i % 2 == 0 else "B", "text": s}
        for i, s in enumerate(_split_sentences(plain))
    ]
    return [
        ("B" if str(t.get("speaker", "A")).upper() == "B" else "A", " ".join(str(t.get("text", "")).split()))
        for t in raw_turns
        if " ".join(str(t.get("text", "")).split())
    ]


def _slide_tts_plan(
    ctx: _VoiceCtx, slide: dict, plain: str, is_cinema_stage: bool
) -> tuple[str, list[dict] | None, list[tuple[str, str]] | None]:
    """(cache key, cinema_stage turn jobs, podcast turns) for a synthesized slide."""
    if is_cinema_stage:
        stage_turn_jobs = _stage_turn_jobs(ctx, slide)
        cache_key = build_cache_key(
            mode="cinema_stage",
            lang=ctx.lang,
            speaker_a=ctx.speaker_a,
            speaker_b=",".join(sorted({j["voice"] for j in stage_turn_jobs})),
            base_rate=ctx.rate,
            sample_rate=SR,
            dsp_signature=f"{ctx.dsp_sig}:fps={ctx.fps}",
            pronunciation_sha=ctx.pron_sha,
            asr_tag=ctx.asr_tag,
            turns=[(j["voice"] + ":" + j["actor"], j["text"]) for j in stage_turn_jobs],
        )
        return cache_key, stage_turn_jobs, None
    if ctx.mode == "podcast":
        podcast_turns = _podcast_turns(slide, plain)
        cache_key = build_cache_key(
            mode="podcast",
            lang=ctx.lang,
            speaker_a=ctx.speaker_a,
            speaker_b=ctx.speaker_b,
            base_rate=ctx.rate,
            sample_rate=SR,
            dsp_signature=ctx.dsp_sig,
            pronunciation_sha=ctx.pron_sha,
            asr_tag=ctx.asr_tag,
            turns=podcast_turns,
        )
        return cache_key, None, podcast_turns
    cache_key = build_cache_key(
        mode="single",
        lang=ctx.lang,
        speaker_a=ctx.speaker_a,
        speaker_b="",
        base_rate=ctx.rate,
        sample_rate=SR,
        dsp_signature=ctx.dsp_sig,
        pronunciation_sha=ctx.pron_sha,
        asr_tag=ctx.asr_tag,
        plain=plain,
        voice_ssml=slide.get("voice_ssml") or None,
        phrasing=bool(slide.get("phrasing")),
        pacing_spec=ctx.pacing_spec,
    )
    return cache_key, None, None


def _stage_cache_complete(cached: tuple) -> bool:
    extra_c = (cached[1].get("extra") or {}) if isinstance(cached[1], dict) else {}
    return (
        isinstance(extra_c.get("stage_turns"), list)
        and isinstance(extra_c.get("lip_envelope_zero"), list)
        and isinstance(extra_c.get("viseme_frames_zero"), dict)
    )


def _voice_from_cache(
    ctx: _VoiceCtx, cached: tuple, *, sid: str, voice_delay_sec: float, wav_path: Path, is_cinema_stage: bool,
    cache_key: str,
) -> _SlideVoice:
    cached_wav, meta = cached
    shutil.copyfile(cached_wav, wav_path)
    dur = float(meta["dur"])
    voiced = _SlideVoice(
        dur=dur,
        scene_s=_scene_seconds(voice_delay_sec, dur),
        captions=shift_captions(meta["captions"], voice_delay_sec),
        speech_windows=shift_speech_windows(meta["speech_windows"], voice_delay_sec),
        slide_rate_used=str(meta["slide_rate_used"]),
        slide_wpm=float(meta["slide_wpm"]) if meta.get("slide_wpm") is not None else None,
    )
    if is_cinema_stage:
        extra_c = meta.get("extra") or {}
        delay_frames = _delay_frames(voice_delay_sec, ctx.fps)
        voiced.stage_resolved_turns = _shift_stage_turns(extra_c.get("stage_turns") or [], voice_delay_sec)
        voiced.stage_lip_envelope = ([0.0] * delay_frames) + list(extra_c.get("lip_envelope_zero") or [])
        voiced.stage_viseme_frames = shift_viseme_tracks(extra_c.get("viseme_frames_zero"), delay_frames)
    print(
        f"[tts:cache] {sid} ({ctx.speaker_a}{'+' + ctx.speaker_b if ctx.mode == 'podcast' else ''}): "
        f"{dur:.2f}s -> slide {voiced.scene_s}s (hit {cache_key[:10]})"
    )
    return voiced


def _synth_stage_turns(ctx: _VoiceCtx, sid: str, jobs: list[dict]) -> tuple[np.ndarray, list[dict], list[dict]]:
    """Voice each cinema_stage turn with its actor's voice: (audio, captions at offset 0, turns at offset 0)."""
    stage_gap = np.zeros(int(0.24 * SR), dtype=np.float32)
    chunks = []
    captions_zero = []
    stage_turns_zero: list[dict] = []
    cur_t = 0.0
    for t_i, job in enumerate(jobs):
        sp_id = job["voice"]
        txt = job["text"]
        raw_clip, bounds = ctx.synther.synth_with_timings(sp_id, txt)
        clip = postprocess_voice(raw_clip)
        seg_dur = len(clip) / float(SR)
        if seg_dur < 0.35 and len(txt) > 30:
            raise DeckValidationError(f"Slide {sid}: TTS produced {seg_dur:.2f}s for {len(txt)} chars ({sp_id})")
        turn_events = _word_events_for_clip(clip, ctx.lang, f"{sid} turn {t_i + 1}", bounds)
        captions_zero.extend(
            build_word_captions(
                txt, seg_dur, boundaries=turn_events, offset_sec=cur_t, speaker=job["label"],
                spoken=normalize_ru_ssml(txt) if bounds else None,
            )
        )
        stage_turns_zero.append({
            "actor": job["actor"],
            "label": job["label"],
            "voice": sp_id,
            "camera": job["camera"],
            "emotion": job["emotion"],
            "gaze": job.get("gaze", "auto"),
            "text": txt,
            "start_sec": round(cur_t, 3),
            "end_sec": round(cur_t + seg_dur, 3),
        })
        chunks.append(clip)
        cur_t += seg_dur
        if t_i + 1 < len(jobs):
            chunks.append(stage_gap)
            cur_t += len(stage_gap) / float(SR)
    audio = np.concatenate(chunks) if chunks else np.zeros(SR, dtype=np.float32)
    return audio, captions_zero, stage_turns_zero


def _synth_podcast_turns(ctx: _VoiceCtx, sid: str, turns: list[tuple[str, str]]) -> tuple[np.ndarray, list[dict]]:
    """Voice A/B podcast turns with a short gap between them: (audio, captions at offset 0)."""
    gap = np.zeros(int(0.18 * SR), dtype=np.float32)
    chunks = []
    captions_zero = []
    cur_t = 0.0
    for t_i, (sp_tag, txt) in enumerate(turns):
        sp_id = ctx.speaker_b if sp_tag == "B" else ctx.speaker_a
        raw_clip, bounds = ctx.synther.synth_with_timings(sp_id, txt)
        clip = postprocess_voice(raw_clip)
        seg_dur = len(clip) / float(SR)
        if seg_dur < 0.4 and len(txt) > 30:
            raise DeckValidationError(f"Slide {sid}: TTS produced {seg_dur:.2f}s for {len(txt)} chars ({sp_id})")
        turn_events = _word_events_for_clip(clip, ctx.lang, f"{sid} turn {t_i + 1}", bounds)
        captions_zero.extend(
            build_word_captions(
                txt, seg_dur, boundaries=turn_events, offset_sec=cur_t, speaker=sp_tag,
                spoken=normalize_ru_ssml(txt) if bounds else None,
            )
        )
        chunks.append(clip)
        cur_t += seg_dur
        if t_i + 1 < len(turns):
            chunks.append(gap)
            cur_t += len(gap) / float(SR)
    audio = np.concatenate(chunks) if chunks else np.zeros(SR, dtype=np.float32)
    return audio, captions_zero


def _voice_by_synthesis(
    ctx: _VoiceCtx, slide: dict, *, sid: str, plain: str, voice_delay_sec: float, wav_path: Path,
    is_cinema_stage: bool, cache_key: str, stage_turn_jobs: list[dict] | None,
    podcast_turns: list[tuple[str, str]] | None,
) -> _SlideVoice:
    """Cache miss: synthesize the slide, write its WAV and store it in the TTS cache."""
    slide_rate_used, slide_wpm = ctx.rate, None  # podcast slides keep the deck rate; single slides may be paced
    extra_cache_meta: dict | None = None
    stage_fields: dict = {}
    if is_cinema_stage:
        audio, captions_zero, stage_turns_zero = _synth_stage_turns(ctx, sid, stage_turn_jobs or [])
        dur = len(audio) / float(SR)
        scene_s = _scene_seconds(voice_delay_sec, dur)
        lip_env_zero = compute_lip_envelope(audio, SR, fps=ctx.fps, voice_delay_sec=0.0)
        viseme_zero = compute_viseme_tracks(captions_zero, lip_env_zero, fps=ctx.fps)
        delay_frames = _delay_frames(voice_delay_sec, ctx.fps)
        stage_fields = {
            "stage_lip_envelope": ([0.0] * delay_frames) + lip_env_zero,
            "stage_viseme_frames": shift_viseme_tracks(viseme_zero, delay_frames),
            "stage_resolved_turns": _shift_stage_turns(stage_turns_zero, voice_delay_sec),
        }
        extra_cache_meta = {
            "stage_turns": stage_turns_zero,
            "lip_envelope_zero": lip_env_zero,
            "viseme_frames_zero": viseme_zero,
        }
        voices_str = "+".join(sorted({j["voice"] for j in (stage_turn_jobs or [])}))
        print(f"[tts] {sid} (cinema_stage {voices_str}): {dur:.2f}s ({len(stage_turns_zero)} turns) -> slide {scene_s}s")
    elif ctx.mode == "podcast":
        audio, captions_zero = _synth_podcast_turns(ctx, sid, podcast_turns or [])
        dur = len(audio) / float(SR)
        scene_s = _scene_seconds(voice_delay_sec, dur)
        print(f"[tts] {sid} (podcast {ctx.speaker_a}+{ctx.speaker_b}): {dur:.2f}s -> slide {scene_s}s")
    else:
        deck = ctx.deck
        raw_audio, bounds, slide_rate_used, slide_wpm = _paced_synth(
            ctx.synther, ctx.speaker_a, plain, slide, ctx.pacing_spec, ctx.rate, sid,
            dubbing=deck.get("dubbing") if isinstance(deck.get("dubbing"), dict) else None,
        )
        audio = postprocess_voice(raw_audio)
        dur = len(audio) / float(SR)
        if dur < 1.0 and len(plain) > 40:
            raise DeckValidationError(
                f"Slide {sid}: TTS produced {dur:.2f}s for {len(plain)} chars; text is not voiceable by {ctx.speaker_a}"
            )
        events = _word_events_for_clip(audio, ctx.lang, sid, bounds)
        captions_zero = build_word_captions(
            plain, dur, boundaries=events, offset_sec=0.0,
            spoken=normalize_ru_ssml(plain) if bounds else None,
        )
        scene_s = _scene_seconds(voice_delay_sec, dur)
        b_tag = f" ({len(bounds)} real bounds)" if bounds else ""
        print(f"[tts] {sid} ({ctx.speaker_a}): {dur:.2f}s{b_tag} -> slide {scene_s}s")

    speech_windows_zero = detect_speech_windows(audio, SR, offset_sec=0.0)
    pcm = _pcm16(audio)
    _write_mono_wav(wav_path, pcm)
    ctx.cache.put(
        cache_key,
        pcm_bytes=pcm,
        sample_rate=SR,
        dur=dur,
        captions_zero_offset=captions_zero,
        speech_windows_zero_offset=speech_windows_zero,
        slide_rate_used=slide_rate_used,
        slide_wpm=slide_wpm,
        extra_meta=extra_cache_meta,
    )
    return _SlideVoice(
        dur=dur,
        scene_s=scene_s,
        captions=shift_captions(captions_zero, voice_delay_sec),
        speech_windows=shift_speech_windows(speech_windows_zero, voice_delay_sec),
        slide_rate_used=slide_rate_used,
        slide_wpm=slide_wpm,
        **stage_fields,
    )


def _voice_slide(ctx: _VoiceCtx, slide: dict, *, sid: str, plain: str, voice_delay_sec: float, wav_path: Path) -> _SlideVoice:
    """Voice one slide: live recording, TTS cache hit, or fresh synthesis."""
    is_cinema_stage = slide.get("type") == "cinema_stage"
    live_voice_rel = str(slide.get("voice_audio") or "").strip()
    if live_voice_rel:
        return _voice_live_slide(
            ctx, slide, sid=sid, plain=plain, voice_delay_sec=voice_delay_sec, wav_path=wav_path,
            live_voice_rel=live_voice_rel,
        )
    cache_key, stage_turn_jobs, podcast_turns = _slide_tts_plan(ctx, slide, plain, is_cinema_stage)
    cached = ctx.cache.get(cache_key, expected_sr=SR)
    if cached is not None and is_cinema_stage and not _stage_cache_complete(cached):
        cached = None
    if cached is not None:
        return _voice_from_cache(
            ctx, cached, sid=sid, voice_delay_sec=voice_delay_sec, wav_path=wav_path,
            is_cinema_stage=is_cinema_stage, cache_key=cache_key,
        )
    return _voice_by_synthesis(
        ctx, slide, sid=sid, plain=plain, voice_delay_sec=voice_delay_sec, wav_path=wav_path,
        is_cinema_stage=is_cinema_stage, cache_key=cache_key, stage_turn_jobs=stage_turn_jobs,
        podcast_turns=podcast_turns,
    )


def _apply_scene_floors(slide: dict, sid: str, scene_s: int) -> tuple[dict, int]:
    """Lengthen the scene for a UI recording or a storyboard min_duration_sec."""
    if slide.get("type") == "ui_recording":
        # The clip must fit in the slide: never cut the recording, extend the slide to its length (+1 s).
        rec_sec = _media_duration_sec(PUBLIC_DIR / slide["recording"]["src"])
        if math.ceil(rec_sec) + 1 > scene_s:
            print(f"[ui] {sid}: recording {rec_sec:.2f}s is longer than narration -> slide {math.ceil(rec_sec) + 1}s")
        scene_s = max(scene_s, math.ceil(rec_sec) + 1)
        # Renderer needs the clip length to freeze its last frame after the clip ends.
        slide = {**slide, "recording": {**slide["recording"], "duration_sec": round(rec_sec, 3)}}

    # Optional floor from the storyboard: a scene keeps its planned length even if narration is shorter.
    if slide.get("min_duration_sec") is not None:
        scene_s = max(scene_s, int(math.ceil(float(slide["min_duration_sec"]))))
    return slide, scene_s


def _resolved_slide_item(
    slide: dict, voiced: _SlideVoice, *, sid: str, idx: int, total_slides: int, scene_s: int, start_sec: float,
    fps: int, voice_delay_sec: float, wav_name: str, is_cinema_stage: bool,
) -> dict:
    item = dict(slide)
    item["duration_sec"] = scene_s
    if is_cinema_stage and isinstance(item.get("cinema_stage"), dict) and item["cinema_stage"].get("actors"):
        # Spring-bone (hair / cloth) tracks are baked against the FINAL slide length (after min_duration floor).
        try:
            item["cinema_stage"] = {
                **item["cinema_stage"],
                "actors": attach_actor_spring_tracks(
                    list(item["cinema_stage"]["actors"]),
                    public_dir=PUBLIC_DIR,
                    frames=max(1, int(round(float(scene_s) * fps))),
                    fps=fps,
                ),
            }
        except SpringBoneError as exc:
            raise DeckValidationError(f"Slide {sid}: cinema_stage spring-bone bake failed: {exc}") from exc
    item["start_sec"] = start_sec
    item["voice_delay_sec"] = voice_delay_sec
    item["voice_rate_used"] = voiced.slide_rate_used  # audit trail for automatic pacing (item 5)
    item["measured_wpm"] = round(voiced.slide_wpm, 1) if voiced.slide_wpm is not None else None
    if slide.get("target_duration_sec") is not None:
        item["target_duration_sec"] = round(float(slide["target_duration_sec"]), 2)
        item["dub_drift_sec"] = round(float(scene_s) - float(slide["target_duration_sec"]), 2)
    item["speech_windows"] = voiced.speech_windows
    item["num"] = slide.get("_override_num") or f"{idx:02d} / {total_slides:02d}"
    item.pop("_override_num", None)
    item["voice_file"] = f"voice/{wav_name}"
    item["captions"] = voiced.captions
    # Auto-pair a procedural transition SFX when a slide selects a cinematic transition without explicit SFX.
    slide_tr = str(item.get("transition") or "")
    if slide_tr in CINEMATIC_TRANSITION_SFX and not item.get("sfx") and idx < total_slides:
        auto_sfx_name = CINEMATIC_TRANSITION_SFX[slide_tr]
        from sfx_library import ensure_library_sfx  # noqa: E402
        sfx_rel = ensure_library_sfx(auto_sfx_name, PUBLIC_DIR)
        item["sfx"] = [{
            "src": sfx_rel,
            "at_sec": round(max(0.0, float(scene_s) - 0.35), 2),
            "volume": 0.28,
        }]
    return item


def _write_style_cache_artifacts(deck: dict) -> None:
    """Best-effort DX artifacts under work/<slug>/ (resolved styles, scene-cache plan) — never fail the build."""
    try:
        from scene_cache import build_plan as build_scene_cache_plan  # noqa: E402
        from scene_cache import plan_path_for as scene_cache_plan_path  # noqa: E402
        from style_resolve import resolve_styles  # noqa: E402

        style_rep = resolve_styles(deck)
        slug_s = str(style_rep.get("slug") or deck.get("slug") or "deck")
        work_dir = ROOT / "work" / slug_s
        work_dir.mkdir(parents=True, exist_ok=True)
        style_path = work_dir / "resolved_deck.json"
        style_path.write_text(json.dumps(style_rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[style] resolved_deck -> {style_path.name}")
        cache_plan = build_scene_cache_plan(deck)
        store = {
            **cache_plan,
            "slides": {
                r["id"]: {"hash": r["hash"], "type": r["type"], "index": r["index"]}
                for r in cache_plan["slides"]
            },
            "slides_list": cache_plan["slides"],
        }
        cpp = scene_cache_plan_path(slug_s)
        cpp.parent.mkdir(parents=True, exist_ok=True)
        cpp.write_text(json.dumps(store, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(
            f"[cache] scene plan dirty={cache_plan.get('dirty_count')}/"
            f"{cache_plan.get('total')} (fingerprint only; not Remotion skip)"
        )
    except Exception as exc:  # noqa: BLE001
        print(f"[style] style/cache artifacts skipped: {exc}")


def _synthesize_deck_with(
    deck: dict,
    speaker_a: str,
    speaker_b: str,
    voice_used: str,
    *,
    use_tts_cache: bool = True,
    tts_cache_dir: Path | None = None,
    force_edge_fallback: str | None = None,
    allow_network_model_download: bool = True,
) -> dict:
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    RESOLVED_JSON.parent.mkdir(parents=True, exist_ok=True)
    lang = deck_lang(deck)  # the fallback voice always shares the deck language

    voice = deck.get("voice") or {}
    mode = voice.get("mode", "single")
    rate = voice.get("rate", "95%")
    try:
        pacing_spec = parse_pacing(deck.get("pacing"))
        if pacing_spec is not None:
            rate_pct(rate)  # pacing starts from a percent base rate such as '86%'
    except PacingError as exc:
        raise DeckValidationError(f"pacing: {exc}") from exc
    if pacing_spec is not None and mode == "podcast":
        print("[pacing] podcast mode: automatic pacing is not applied (per-turn rates are not measured)")
        pacing_spec = None
    fps = int(deck.get("fps", 30))
    transition = deck.get("transition") or {}
    tr_style = str(transition.get("style", "fade"))
    total_slides = len(deck["slides"])
    tr_frames = 0 if (tr_style == "none" or total_slides < 2) else int(transition.get("frames", 12))
    sfx_cfg = deck.get("sfx") or {}
    sfx_enabled = bool(sfx_cfg.get("enabled", True))
    sfx_volume = effective_sfx_volume(sfx_cfg, float(sfx_cfg.get("volume", 0.22)))
    sfx_files = ensure_sfx_files(SR) if sfx_enabled else {}

    ctx = _VoiceCtx(
        deck=deck,
        lang=lang,
        mode=mode,
        rate=rate,
        speaker_a=speaker_a,
        speaker_b=speaker_b,
        force_edge_fallback=force_edge_fallback,
        pacing_spec=pacing_spec,
        fps=fps,
        synther=VoiceSynth(rate, allow_network_model_download=allow_network_model_download),
        cache=SlideTTSCache(tts_cache_dir, enabled=use_tts_cache),
        dsp_sig=f"hp={VOICE_HIGHPASS_HZ}:rms={VOICE_TARGET_RMS_DBFS}:pk={VOICE_PEAK_CEILING_DBFS}",
        pron_sha=pronunciation_digest(get_latin_ru()) if lang == "ru" else "en",
        asr_tag=asr_state_tag(lang),
    )

    cursor_frames = 0
    resolved_slides = []
    for idx, slide in enumerate(deck["slides"], start=1):
        sid = slide["id"]
        plain = _plain_spoken_text(slide)
        voice_delay_sec = round((tr_frames / float(fps)) * 0.55, 3) if (idx > 1 and tr_frames > 0) else 0.0
        wav_name = f"{deck['slug']}_{sid}.wav"
        is_cinema_stage = slide.get("type") == "cinema_stage"
        voiced = _voice_slide(ctx, slide, sid=sid, plain=plain, voice_delay_sec=voice_delay_sec, wav_path=VOICE_DIR / wav_name)

        if is_cinema_stage and voiced.stage_resolved_turns is not None:
            slide = {
                **slide,
                "cinema_stage": {
                    **(slide.get("cinema_stage") or {}),
                    "resolved_turns": voiced.stage_resolved_turns,
                    "lip_envelope": voiced.stage_lip_envelope or [],
                    "viseme_frames": voiced.stage_viseme_frames or {},
                },
            }
        slide, scene_s = _apply_scene_floors(slide, sid, voiced.scene_s)

        start_sec = round(cursor_frames / float(fps), 3)
        slide_frames = max(tr_frames * 2 + 1, int(round(scene_s * fps)))
        cursor_frames += slide_frames - (tr_frames if idx < total_slides else 0)
        resolved_slides.append(_resolved_slide_item(
            slide, voiced, sid=sid, idx=idx, total_slides=total_slides, scene_s=scene_s, start_sec=start_sec,
            fps=fps, voice_delay_sec=voice_delay_sec, wav_name=wav_name, is_cinema_stage=is_cinema_stage,
        ))

    # Pre-render heuristic on REAL slide lengths (narration-derived scene_s). It is a warning, not a gate:
    # the authoritative black-tail gate is media_qa `no_black_frames` on the rendered MP4 (blackdetect).
    # Coverage is only a proxy: the approved universe-imax film has 0.5-1.5 s of shot-coverage deficit on
    # some slides but no black in the output, so a hard error here would reject a valid film.
    from deck_doctor import cinema_coverage_errors  # noqa: E402  (lazy: deck_doctor imports this module)

    for msg in cinema_coverage_errors(
        resolved_slides, [float(it["duration_sec"]) for it in resolved_slides], _media_duration_sec
    ):
        print(f"[coverage] WARN {msg}")

    total_frames = max(1, cursor_frames)
    total_sec = round(total_frames / float(fps), 3)
    pad_sec = int(math.ceil(total_sec)) + 2

    pad_name = f"{deck['slug']}_bg_pad.wav"
    _write_mono_wav(VOICE_DIR / pad_name, build_ambient_bed(pad_sec, SR))

    aspect = deck.get("aspect", "16:9")
    w, h = ASPECT_DIMS[aspect]
    music_cfg = deck.get("music") or {}
    duck_db = float(music_cfg.get("duck_db", -9.0))
    resolved = dict(deck)
    resolved["aspect"] = aspect
    resolved["fps"] = fps
    resolved["width"] = w
    resolved["height"] = h
    resolved["theme"] = deck.get("theme", "neon_cyber")
    resolved["burn_captions"] = deck.get("burn_captions", True)
    resolved["caption_style"] = deck.get("caption_style", "box")
    resolved["media_engine"] = deck.get("media_engine", "offthread")
    resolved["transition_style"] = tr_style
    resolved["transition_frames"] = tr_frames
    resolved["sfx_enabled"] = sfx_enabled
    resolved["sfx_volume"] = sfx_volume
    if sfx_files:
        resolved["sfx_transition_file"] = sfx_files["transition"]
        resolved["sfx_pop_file"] = sfx_files["pop"]
    resolved["music_duck_ratio"] = round(10.0 ** (duck_db / 20.0), 4)
    resolved["slides"] = resolved_slides
    resolved["total_frames"] = total_frames
    resolved["total_seconds"] = total_sec
    resolved["ambient_file"] = f"voice/{pad_name}"
    resolved["voice_used"] = voice_used
    cache = ctx.cache
    print(
        f"[voice] deck voiced by '{voice_used}' | transition={tr_style}({tr_frames}f) "
        f"| sfx={'on' if sfx_enabled else 'off'} | duck={duck_db:+.1f}dB"
        f"{f' | tts_cache={cache.hits}hit/{cache.misses}miss' if cache.enabled else ' | tts_cache=off'}"
    )
    credits = attach_stock_media(deck, resolved_slides)
    attach_music(deck, resolved)
    if credits:
        from stock_media import write_credits  # noqa: E402

        cpath = write_credits(deck["slug"], credits)
        print(f"[media] credits -> {cpath}")
    RESOLVED_JSON.write_text(json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[deck] wrote {RESOLVED_JSON} (total={total_sec:.2f}s / {total_frames}f, {w}x{h}, theme={resolved['theme']})")
    _write_style_cache_artifacts(deck)
    write_subtitles(resolved)
    return resolved


def run_cmd(args: list[str]) -> None:
    if not args:
        raise ValueError("run_cmd requires at least one argument")
    exe = shutil.which(args[0])
    if exe is None:
        raise RuntimeError(f"Executable not found on PATH: {args[0]}")
    resolved_args = [exe, *args[1:]]
    print(f"[run] {' '.join(args)}")
    res = subprocess.run(resolved_args, cwd=str(ROOT), shell=False)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed (exit={res.returncode}): {' '.join(args)}")


def resolve_brand_kit(deck: dict) -> dict:
    """If deck declares `brand_kit`, apply its defaults without overwriting explicit keys."""
    bk_id = deck.get("brand_kit")
    if bk_id is None or not str(bk_id).strip():
        return deck
    from brand_kits import BrandKitError, apply_brand_kit

    try:
        updated, _changes = apply_brand_kit(deck, str(bk_id).strip(), override_existing=False)
        return updated
    except BrandKitError as exc:
        raise DeckValidationError(str(exc)) from exc


def resolve_director_preset(deck: dict) -> dict:
    """If deck declares `director_preset`, apply its defaults without overwriting explicit keys."""
    dp_id = deck.get("director_preset")
    if dp_id is None or not str(dp_id).strip():
        return deck
    from director_presets import DirectorPresetError, apply_director_preset

    try:
        return apply_director_preset(deck, str(dp_id).strip(), override_existing=False)
    except DirectorPresetError as exc:
        raise DeckValidationError(str(exc)) from exc


def _render_hq_master(
    *,
    out_mp4: Path,
    out_stem: str,
    resolved: dict,
    scale: float,
    hwaccel: str,
    thumb_frame: int,
    out_thumb: Path,
    resolved_w: int,
    resolved_h: int,
    run_job,
    quality: str = "high",
    hw_accel: str = "cpu",
) -> dict:
    """High-quality / UHD master: near-lossless 4:4:4 Remotion intermediate, then ONE final encode.

    Final chain: Lanczos scale (only when supersampling) -> deband -> cas, libx264 medium CRF 15 with the
    quality maxrate (22M high / 45M uhd). Intermediate removed only after final MP4 is written.
    """
    from broadcast_encode import _find_encoder_ffmpeg, broadcast_encode  # noqa: E402

    use_uhd = str(quality) == "uhd"
    maxrate = UHD_MAXRATE if use_uhd else HQ_MAXRATE
    bufsize = UHD_BUFSIZE if use_uhd else HQ_BUFSIZE
    h264_level = UHD_H264_LEVEL if use_uhd else "4.1"
    # Native 4K ≈ 4× pixels vs 1080p; inflate disk budget when quality=uhd even at scale=1.
    disk_scale = max(float(scale), 2.0) if use_uhd else float(scale)

    assert_hq_filters(str(_find_encoder_ffmpeg()))
    need = assert_hq_disk_budget(out_mp4.parent, float(resolved["total_seconds"]), scale=disk_scale)
    tag = "uhd" if use_uhd else "hq"
    print(f"[{tag}] disk ok: >= {need / 1024 ** 3:.1f} GiB free on {out_mp4.parent} for the near-lossless intermediate")
    if use_uhd:
        print(f"[uhd] H.264 High@{h264_level} (4.1 cannot legally carry 3840x2160@30)")
    intermediate = out_mp4.with_name(f"{out_stem}_{tag}_intermediate.mp4")
    intermediate.unlink(missing_ok=True)
    job = {
        "mode": "render",
        "compositionId": "DupPresenter",
        "output": str(intermediate),
        **hq_intermediate_job_fields(scale=scale, hardware_acceleration=hwaccel),
        "thumb": {"frame": thumb_frame, "output": str(out_thumb)},
        "h264Level": h264_level,
    }
    run_job(job)
    try:
        bc = broadcast_encode(
            intermediate,
            dst_path=out_mp4,
            crf=HQ_FINAL_CRF,
            preset=HQ_FINAL_PRESET,
            maxrate=maxrate,
            bufsize=bufsize,
            sharpen_cas=HQ_CAS_STRENGTH,
            deband=HQ_DEBAND_FILTER,
            target_width=(resolved_w if scale > 1.0 else None),
            target_height=(resolved_h if scale > 1.0 else None),
            h264_level=h264_level,
            hw_accel=hw_accel,
        )
    except Exception:
        print(f"[{tag}] final encode failed; near-lossless intermediate kept for inspection: {intermediate}", file=sys.stderr)
        raise
    intermediate.unlink(missing_ok=True)
    lanczos = f"/lanczos->{resolved_w}x{resolved_h}" if scale > 1.0 else ""
    print(f"[hw] encoder={bc['encoder']} ({bc['encoder_reason']})")
    print(
        f"[encode] {tag.upper()} single final pass (yuv420p/bt709; {HQ_DEBAND_FILTER},cas={HQ_CAS_STRENGTH:g}; "
        f"{bc['encoder']} {HQ_FINAL_PRESET}/crf={HQ_FINAL_CRF}/maxrate={bc['maxrate']}{lanczos}): "
        f"{bc['bytes_before'] / 1_048_576:.1f} MB -> {bc['bytes_after'] / 1_048_576:.1f} MB"
    )
    return bc


def build_arg_parser() -> argparse.ArgumentParser:
    """CLI parser for build_deck.py (a separate function so the flags are unit-testable)."""
    parser = argparse.ArgumentParser(description="DUP Presenter deck builder")
    parser.add_argument("deck", help="Path to deck JSON (e.g. decks/dup_labs.json)")
    parser.add_argument("--render", action="store_true", help="Also type-check, render MP4, QA & publish pack")
    parser.add_argument("--skip-tts", action="store_true", help="Reuse existing WAV files")
    parser.add_argument("--no-tts-cache", action="store_true", help="Disable per-slide TTS cache and synthesize every slide fresh")
    parser.add_argument("--only-slide", default="", help="Fast preview: build/render only this slide id (e.g. s5)")
    parser.add_argument("--preview-stills", action="store_true", help="Render 1 PNG frame per slide to out/<slug>_stills/")
    parser.add_argument("--no-loudnorm", action="store_true", help="Skip -16 LUFS broadcast loudness normalization")
    parser.add_argument("--no-qa", action="store_true", help="Skip post-render Media QA Gate")
    parser.add_argument("--offline-only", action="store_true", help="Privacy Lock: block all network TTS/stock calls")
    parser.add_argument(
        "--real-media",
        action="store_true",
        help=(
            "Smart Real-Media: for cinema_clip/broll_cinematic slides with background_query, search Pexels/"
            "archives, LLM-rank metadata, download into public/visual/<slug>/ (fail-closed; refused with --offline-only)"
        ),
    )
    parser.add_argument(
        "--real-media-source",
        default="all",
        help="Source set for --real-media: pexels|pixabay|wikimedia|openverse|nasa|all (default all)",
    )
    parser.add_argument(
        "--real-media-count",
        type=int,
        default=24,
        help="Max candidates per slide for --real-media (1..24, default 24)",
    )
    parser.add_argument(
        "--multi-agent",
        action="store_true",
        help=(
            "With --real-media: enable multi-agent metadata consensus for asset ranking "
            "(same as --consensus). Does not invoke idea_engine."
        ),
    )
    parser.add_argument(
        "--consensus",
        action="store_true",
        help="Alias for multi-agent image rank with --real-media (MULTI_AGENT_MODELS)",
    )
    parser.add_argument("--audit-repo", default="", help="Run Claim Audit against this source repo before build")
    parser.add_argument("--strict-audit", action="store_true", help="Fail build on any unverified number in Claim Audit")
    parser.add_argument("--overwrite", action="store_true", help="Allow --render to replace an existing out/<slug>.mp4")
    parser.add_argument("--crf", type=int, default=None, help=f"H.264 CRF quality ({CRF_MIN}..{CRF_MAX}, default {DEFAULT_RENDER_CRF}; draft default {DRAFT_RENDER_CRF})")
    parser.add_argument(
        "--scale",
        type=float,
        default=1.0,
        help=f"Master render supersampling factor ({SCALE_MIN}..{SCALE_MAX}, e.g. 2 for 2x supersampled Lanczos downscale to 1080p)",
    )
    parser.add_argument("--no-sharpen", action="store_true", help="Disable final Contrast Adaptive Sharpening (cas=0.35) master pass")
    parser.add_argument("--no-auto-upscale", action="store_true", help="Disable automatic Lanczos+CAS upscaling of sub-1080p slide media")
    parser.add_argument("--draft", action="store_true", help="Fast 0.5x draft preview -> out/<slug>_draft.mp4 (never overwrites master MP4)")
    parser.add_argument(
        "--require-storyboard",
        action="store_true",
        help="Master render (no --draft) only if the storyboard is approved for this exact deck + draft (fail-closed)",
    )
    parser.add_argument(
        "--hwaccel",
        choices=("disable", "if-possible", "required"),
        default="disable",
        help="Remotion hardware video encoding mode (default: disable for deterministic software x264)",
    )
    parser.add_argument(
        "--hq",
        action="store_true",
        help=(
            "High quality (1080p Sharp) master: near-lossless 4:4:4 intermediate, then one final pass "
            f"(deband, cas={HQ_CAS_STRENGTH:g}, libx264 medium crf {HQ_FINAL_CRF}). Needs free disk for the intermediate. "
            "Ignored for --draft. Default is standard"
        ),
    )
    parser.add_argument(
        "--uhd",
        action="store_true",
        help=(
            "4K UHD master (3840x2160 / 2160x3840): same HQ intermediate chain at native 4K frame size; "
            f"Media QA ceiling 50 Mbps (encode maxrate {UHD_MAXRATE}). Implies HQ filters. Ignored for --draft. "
            "Mutually exclusive with --hq"
        ),
    )
    parser.add_argument(
        "--legacy-reencode",
        action="store_true",
        help="Run the legacy second-pass broadcast_encode.py after Remotion instead of single-pass broadcast encoding",
    )
    parser.add_argument(
        "--triage-shots",
        action="store_true",
        help="Run Phase 1 Shot Ingest Triage & Motion Gate on cinema_clip video shots before TTS/render (fail-closed)",
    )
    parser.add_argument(
        "--triage-profile",
        default="cinema",
        choices=["cinema", "standard"],
        help="Profile for --triage-shots (default: cinema)",
    )
    parser.add_argument(
        "--montage",
        default=None,
        choices=["cinematic", "action", "contemplative"],
        help=(
            "Phase 2 montage: rebuild cinema_clip shots as beat/speech-aligned hard cuts (planner from the deck's "
            "music track) and apply J/L-cut voice offsets. Writes out/<slug>_montage_plan.json."
        ),
    )
    parser.add_argument(
        "--cinema-grade",
        default=None,
        metavar="LUT",
        help=(
            "Phase 3 post step: apply the 2-stage cinema grade (auto match + 3D .cube LUT + grain + BT.709) "
            "to the finished master MP4 before loudness normalization. LUT name from assets/luts "
            "(dup_obsidian_cyan | dup_kodak_2383 | dup_neutral_filmic). Not applied to --draft."
        ),
    )
    parser.add_argument(
        "--hw-accel",
        choices=HW_ACCEL_MODES,
        default=default_hw_accel_mode(),
        help=(
            "Encoder for the ffmpeg broadcast pass (master post-pass and HQ/UHD final encode): "
            "auto = Intel Quick Sync (h264_qsv) when it passes a 1-frame test encode, else libx264; "
            "qsv = require Quick Sync (fail-closed); cpu = libx264. Same maxrate/bufsize ceiling as libx264. "
            f"Default from {HW_ACCEL_ENV} or auto. Remotion's own in-process encode stays libx264"
        ),
    )
    parser.add_argument(
        "--concurrency",
        default="auto",
        help=(
            "Remotion parallel workers: auto = cap by free RAM and absence of a discrete GPU "
            "(budget 1.5 GB per worker for 3D slides, 0.75 GB for 2D), or a positive integer. "
            "DUP_REMOTION_CONCURRENCY still overrides inside remotion_runner"
        ),
    )
    return parser


def resolve_remotion_concurrency(value: str, slides: list[dict]) -> dict:
    """``--concurrency`` -> ``{"concurrency": int | None, "reason": str}``."""
    raw = str(value or "auto").strip().lower()
    if raw == "auto":
        return auto_remotion_concurrency(slides)
    try:
        n = int(raw)
    except ValueError as exc:
        raise ValueError(f"--concurrency must be 'auto' or a positive integer, got {value!r}") from exc
    if n < 1:
        raise ValueError(f"--concurrency must be >= 1, got {n}")
    return {"concurrency": n, "reason": "--concurrency explicit"}


def _render_stage(
    args: argparse.Namespace,
    deck: dict,
    deck_path: Path,
    resolved: dict,
    *,
    _run_remotion_job: Callable[[dict], None],
    effective_crf: int,
    effective_scale: float,
    render_quality: str,
    raw_deck_sha: str,
    storyboard_target: bool,
) -> int:
    """Render the MP4 (draft / standard / HQ / UHD), post-process, Media QA, record the draft. Exit code."""
    from storyboard_gate import record_draft_build  # noqa: E402

    out_stem = f"{resolved['slug']}_draft" if args.draft else resolved["slug"]
    out_mp4 = ROOT / "out" / f"{out_stem}.mp4"
    out_thumb = ROOT / "out" / f"{resolved['slug']}_thumb.png"
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    if render_quality == "uhd" and not args.draft:
        try:
            uw, uh = uhd_frame_size(str(resolved.get("aspect") or "16:9"))
        except RenderQualityError as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 2
        resolved["width"], resolved["height"] = uw, uh
        RESOLVED_JSON.write_text(json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[uhd] frame size {uw}x{uh}")
    resolved_w = int(resolved.get("width") or 1920)
    resolved_h = int(resolved.get("height") or 1080)
    if not args.draft and not args.no_auto_upscale:
        from media_upscale import upscale_deck_weak_sources  # noqa: E402

        up_actions = upscale_deck_weak_sources(
            resolved,
            public_dir=PUBLIC_DIR,
            target_w=resolved_w,
            target_h=resolved_h,
        )
        for act in up_actions:
            tag = "cache" if act["cached"] else "upscaled"
            print(
                f"[upscale:{tag}] {act.get('slide_id')}: {act['src']} "
                f"({act['from']} -> {act['to']}, lanczos+cas) -> {act['upscaled_src']}"
            )
        if up_actions:
            RESOLVED_JSON.write_text(json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")
    run_cmd(["npx", "tsc", "--noEmit"])
    total_frames = int(resolved.get("total_frames") or round(resolved["total_seconds"] * resolved.get("fps", 30)))
    thumb_frame = min(45, max(0, total_frames - 1))
    is_hq = render_quality in ("high", "uhd") and not args.draft
    if is_hq:
        _render_hq_master(
            out_mp4=out_mp4,
            out_stem=out_stem,
            resolved=resolved,
            scale=effective_scale,
            hwaccel=args.hwaccel,
            hw_accel=args.hw_accel,
            thumb_frame=thumb_frame,
            out_thumb=out_thumb,
            resolved_w=resolved_w,
            resolved_h=resolved_h,
            run_job=_run_remotion_job,
            quality=render_quality,
        )
    else:
        need_master_post = (not args.draft) and (
            args.legacy_reencode or (not args.no_sharpen) or effective_scale > 1.0
        )
        render_job: dict = {
            "mode": "render",
            "compositionId": "DupPresenter",
            "output": str(out_mp4),
            "crf": effective_crf,
            "scale": DRAFT_RENDER_SCALE if args.draft else effective_scale,
            "imageFormat": "jpeg" if args.draft else "png",
            "x264Preset": "fast" if args.draft else "slow",
            "broadcastProfile": not need_master_post,
            "hardwareAcceleration": args.hwaccel,
        }
        if not args.draft:
            render_job["thumb"] = {"frame": thumb_frame, "output": str(out_thumb)}
        _run_remotion_job(render_job)

        if need_master_post:
            from broadcast_encode import DEFAULT_CAS_STRENGTH, broadcast_encode  # noqa: E402

            cas_val = None if args.no_sharpen else DEFAULT_CAS_STRENGTH
            bc = broadcast_encode(
                out_mp4,
                crf=effective_crf,
                preset="slow",
                sharpen_cas=cas_val,
                target_width=(resolved_w if effective_scale > 1.0 else None),
                target_height=(resolved_h if effective_scale > 1.0 else None),
                hw_accel=args.hw_accel,
            )
            print(f"[hw] encoder={bc['encoder']} ({bc['encoder_reason']})")
            print(
                f"[encode] master broadcast pass ({bc['encoder']}/slow/crf={bc['crf']}/maxrate={bc['maxrate']}"
                f"{f'/cas={cas_val:g}' if cas_val else ''}"
                f"{f'/lanczos->{resolved_w}x{resolved_h}' if effective_scale > 1.0 else ''}): "
                f"{bc['bytes_before'] / 1_048_576:.1f} MB -> {bc['bytes_after'] / 1_048_576:.1f} MB"
            )
        else:
            print(f"[encode] single-pass broadcast profile (yuv420p/bt709/High@4.1/14M, crf={effective_crf})")
            if args.hw_accel != "cpu":
                print("[hw] no ffmpeg post-pass in this mode: Remotion encoded in-process with libx264")
    if args.cinema_grade and not args.draft:
        from color_pipeline import ColorPipelineError, grade_master_in_place  # noqa: E402

        try:
            grade_rep = grade_master_in_place(out_mp4, lut=str(args.cinema_grade))
        except ColorPipelineError as exc:
            raise RuntimeError(f"--cinema-grade failed (master left untouched): {exc}") from exc
        print(
            f"[grade] cinema grade lut={args.cinema_grade} -> {out_mp4.name} "
            f"(match={grade_rep.get('match_params')}, cached={grade_rep.get('cached')})"
        )
    loudnorm_applied = False
    loudness_profile = resolve_loudness_profile(deck.get("audio") or {})
    if not args.no_loudnorm and (deck.get("audio") or {}).get("loudnorm", True):
        lufs = normalize_mp4_loudness(
            out_mp4,
            target_lufs=loudness_profile.target_lufs,
            true_peak=loudness_profile.true_peak_dbtp,
        )
        loudnorm_applied = True
        print(
            f"[audio] loudnorm: {lufs['input_lufs']} LUFS (TP {lufs['input_tp_db']} dB) "
            f"-> {lufs['output_lufs']} LUFS (TP {lufs['output_tp_db']} dB)"
        )

    qa_report = None
    if not args.no_qa:
        from media_qa import run_media_qa  # noqa: E402

        qa_report = run_media_qa(
            out_mp4,
            resolved=resolved,
            expect_loudnorm=loudnorm_applied,
            expected_scale=(DRAFT_RENDER_SCALE if args.draft else 1.0),
            draft=args.draft,
            target_lufs=loudness_profile.target_lufs,
            quality=render_quality,
        )
        qa_path = out_mp4.parent / f"{out_stem}_qa.json"
        qa_path.write_text(json.dumps(qa_report, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"[qa] {'PASS' if qa_report['ok'] else 'FAIL'} | "
            f"{qa_report['width']}x{qa_report['height']} {qa_report['duration_sec']}s | "
            f"LUFS={qa_report['audio'].get('integrated_lufs')} TP={qa_report['audio'].get('true_peak_dbtp')} dBTP | "
            f"max_silence={qa_report['audio'].get('max_interior_silence_sec')}s"
        )
        if not qa_report["ok"]:
            raise RuntimeError(f"Media QA Gate FAILED ({qa_report['hard_fails']} hard fail(s)); see {qa_path}")

    if args.draft:
        if storyboard_target and resolved.get("slug") == deck.get("slug"):
            record_draft_build(deck["slug"], raw_deck_sha, list(resolved["slides"]))
            print(f"[storyboard] draft bound to deck sha256={raw_deck_sha[:12]} (approve in console before master)")
        try:
            from render_lock import write_render_lock  # noqa: E402
            from scene_cache import style_fingerprint  # noqa: E402
            from style_resolve import resolve_styles  # noqa: E402

            style_fp = None
            try:
                style_fp = style_fingerprint(resolve_styles(deck))
            except Exception:  # noqa: BLE001
                style_fp = None
            draft_lock = write_render_lock(
                out_mp4,
                deck_path=deck_path,
                deck_sha256=raw_deck_sha,
                slug=str(deck.get("slug") or out_stem),
                qa_report=qa_report,
                resolved=resolved,
                draft=True,
                style_fp=style_fp,
            )
            print(f"[lock] draft render lock -> {Path(draft_lock['_lock_path']).name} (not master)")
        except Exception as exc:  # noqa: BLE001 — lock must not kill a successful draft
            print(f"[lock] draft lock skipped: {exc}")
        print(
            f"[OK] Draft rendered ({DRAFT_RENDER_SCALE}x, crf={effective_crf}): "
            f"{out_mp4} ({out_mp4.stat().st_size / 1_048_576:.2f} MB) — master MP4 untouched"
        )
        return 0

    from publish_pack import build_publish_pack  # noqa: E402

    pack = build_publish_pack(resolved, mp4_path=out_mp4, qa_report=qa_report, out_dir=out_mp4.parent)
    print(
        f"[pack] wrote {pack['chapters'].name}, {pack['post_copy'].name}, {pack['metadata'].name}"
    )
    try:
        from render_lock import write_render_lock  # noqa: E402
        from scene_cache import style_fingerprint  # noqa: E402
        from style_resolve import resolve_styles  # noqa: E402

        style_fp = None
        try:
            style_fp = style_fingerprint(resolve_styles(deck))
        except Exception:  # noqa: BLE001
            style_fp = None
        lock = write_render_lock(
            out_mp4,
            deck_path=deck_path,
            deck_sha256=raw_deck_sha,
            slug=str(resolved.get("slug") or deck.get("slug") or out_stem),
            qa_report=qa_report,
            resolved=resolved,
            draft=False,
            style_fp=style_fp,
        )
        print(
            f"[lock] render lock -> {Path(lock['_lock_path']).name} "
            f"sha256={lock['media']['sha256'][:12]}… (replay verify)"
        )
    except Exception as exc:  # noqa: BLE001 — lock is additive; master already QA-green
        print(f"[lock] render lock skipped: {exc}")
    final_crf = HQ_FINAL_CRF if is_hq else effective_crf
    print(f"[OK] Rendered (quality={render_quality}, crf={final_crf}): {out_mp4} ({out_mp4.stat().st_size / 1_048_576:.2f} MB) + {out_thumb.name}")
    return 0


class _BuildExit(Exception):
    """A build stage refused after printing its reason; main() returns ``code``."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code


def _refuse(message: str, code: int = 2) -> NoReturn:
    print(f"[ERROR] {message}", file=sys.stderr)
    raise _BuildExit(code)


def _check_cli_args(args: argparse.Namespace) -> tuple[int, float]:
    """Validate flag combinations before any work. Returns (effective CRF, effective scale)."""
    if str(args.concurrency).strip().lower() != "auto":
        try:
            resolve_remotion_concurrency(args.concurrency, [])
        except ValueError as exc:
            _refuse(str(exc))
    if args.hw_accel == "qsv" and args.render:
        from broadcast_encode import BroadcastEncodeError, _find_encoder_ffmpeg  # noqa: E402
        from hw_accel import HwAccelError, resolve_video_encoder  # noqa: E402

        try:
            resolve_video_encoder("qsv", str(_find_encoder_ffmpeg()))
        except (HwAccelError, BroadcastEncodeError) as exc:
            _refuse(str(exc))

    effective_crf = args.crf if args.crf is not None else (DRAFT_RENDER_CRF if args.draft else DEFAULT_RENDER_CRF)
    if not (CRF_MIN <= effective_crf <= CRF_MAX):
        _refuse(f"--crf must be in [{CRF_MIN}, {CRF_MAX}], got {effective_crf}")
    effective_scale = float(args.scale)
    if not (SCALE_MIN <= effective_scale <= SCALE_MAX):
        _refuse(f"--scale must be in [{SCALE_MIN}, {SCALE_MAX}], got {effective_scale}")
    if args.hq and args.uhd:
        _refuse("--hq and --uhd are mutually exclusive")
    if (args.hq or args.uhd) and (args.no_sharpen or args.legacy_reencode):
        _refuse("--hq/--uhd cannot be combined with --no-sharpen or --legacy-reencode (the HQ chain sets both)")
    return effective_crf, effective_scale


def _load_deck(args: argparse.Namespace) -> tuple[Path, dict]:
    deck_path = Path(args.deck)
    if not deck_path.is_absolute():
        deck_path = ROOT / deck_path
    if not deck_path.is_file():
        _refuse(f"Deck not found: {deck_path}")
    return deck_path, json.loads(deck_path.read_text(encoding="utf-8"))


def _apply_real_media(args: argparse.Namespace, deck: dict, deck_path: Path) -> dict:
    """Smart Real-Media: wire sourced pictures into the deck file on disk (fail-closed)."""
    want_real_media = bool(args.real_media) or bool((deck.get("render") or {}).get("real_media") is True)
    want_consensus = bool(args.multi_agent) or bool(args.consensus) or bool(
        (deck.get("render") or {}).get("real_media_consensus") is True
    )
    if want_consensus and not want_real_media:
        _refuse("--multi-agent/--consensus on build_deck requires --real-media (idea_engine has its own --multi-agent)")
    if not want_real_media:
        return deck
    if args.offline_only:
        _refuse("--real-media is refused under --offline-only (Privacy Lock)")
    if not (1 <= int(args.real_media_count) <= 24):
        _refuse("--real-media-count must be in 1..24")
    try:
        from real_media_sourcing import RealMediaError, apply_real_media_to_deck  # noqa: E402

        rm = apply_real_media_to_deck(
            deck,
            source=str(args.real_media_source),
            count=int(args.real_media_count),
            consensus=want_consensus,
        )
        deck = rm["deck"]
        deck_path.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[real-media] wired slides={rm['wired']} consensus={want_consensus} -> {deck_path}")
        if want_consensus:
            print(
                f"[multi-agent] pictures ranked by consensus; log=out/{deck.get('slug')}_multi_agent.jsonl",
                file=sys.stderr,
            )
    except RealMediaError as exc:
        _refuse(f"real-media failed: {exc}", 1)
    except Exception as exc:  # noqa: BLE001 — unexpected fail-closed surface
        _refuse(f"real-media failed: {exc}", 1)
    return deck


def _storyboard_gate(args: argparse.Namespace, deck: dict, deck_path: Path) -> tuple[str, bool]:
    """Fingerprint the source deck and enforce --require-storyboard. Returns (deck sha, storyboard target)."""
    from storyboard_gate import (  # noqa: E402  (storyboard_gate has no build_deck dependency)
        StoryboardGateError,
        assert_master_allowed,
        deck_fingerprint,
    )

    raw_deck_sha = deck_fingerprint(deck)
    # Only decks stored under decks/<slug>.json are gated/recorded: the console and the storyboard
    # reader both address the deck by slug. A deck file elsewhere cannot satisfy the gate.
    # --skip-tts reuses the shared src/generated/deck_resolved.json (not necessarily this deck), so such
    # a render cannot be bound to the deck content: it is never recorded and never gated-through.
    storyboard_target = (
        deck_path.resolve() == (ROOT / "decks" / f"{deck.get('slug')}.json").resolve()
        and not args.only_slide.strip()
        and not args.skip_tts
    )
    if args.render and not args.draft and args.require_storyboard:
        if not storyboard_target:
            _refuse("storyboard gate: master render requires decks/<slug>.json, no --only-slide and no --skip-tts; refusing")
        try:
            assert_master_allowed(str(deck.get("slug")), deck_sha256=raw_deck_sha)
        except StoryboardGateError as exc:
            _refuse(str(exc))
    return raw_deck_sha, storyboard_target


def _apply_montage(args: argparse.Namespace, deck: dict) -> dict:
    """Phase 2 wiring: rebuild cinema_clip shots as beat/speech-aligned hard cuts with J/L-cut offsets."""
    # The storyboard gate approves the ORIGINAL deck fingerprint, so an edit it did not see is refused.
    if args.require_storyboard and args.render and not args.draft:
        _refuse(
            "--montage rewrites cinema shots after the storyboard fingerprint; "
            "combine it with --draft or drop --require-storyboard. Refusing."
        )
    from montage_planner import MontagePlannerError, apply_montage_plan_to_deck  # noqa: E402

    music_cfg_m = deck.get("music") or {}
    montage_music: Path | None = None
    if music_cfg_m.get("enabled"):
        if music_cfg_m.get("file"):
            montage_music = MUSIC_DIR / Path(str(music_cfg_m["file"])).name
        else:
            _mf = sorted(p for p in MUSIC_DIR.glob("*") if p.is_file() and p.suffix.lower() in MUSIC_EXTS)
            montage_music = _mf[0] if _mf else None
        if montage_music is not None and not montage_music.is_file():
            _refuse(f"--montage: music track not found: {montage_music}")
    try:
        deck, montage_report = apply_montage_plan_to_deck(
            deck, music_path=montage_music, mode=str(args.montage), enable_jl_cuts=True
        )
    except MontagePlannerError as exc:
        _refuse(f"--montage: {exc}")
    montage_out = ROOT / "out" / f"{deck.get('slug')}_montage_plan.json"
    montage_out.parent.mkdir(parents=True, exist_ok=True)
    montage_out.write_text(json.dumps(montage_report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[montage] mode={montage_report['mode']} bpm={montage_report['music_bpm']} "
        f"chapters={montage_report['chapters_planned']} shots={montage_report['total_shots']} "
        f"-> {montage_out.name}"
    )
    return deck


def _run_shot_triage(args: argparse.Namespace, deck: dict) -> None:
    """Phase 1 Shot Ingest Triage when enabled by --triage-shots or deck.shot_triage (fail-closed)."""
    triage_cfg = deck.get("shot_triage")
    triage_enabled = bool(args.triage_shots)
    triage_profile = str(args.triage_profile or "cinema")
    if isinstance(triage_cfg, bool):
        triage_enabled = triage_enabled or triage_cfg
    elif isinstance(triage_cfg, dict):
        if triage_cfg.get("enabled", True):
            triage_enabled = True
        if triage_cfg.get("profile"):
            triage_profile = str(triage_cfg["profile"])
    elif triage_cfg is not None:
        _refuse("deck.shot_triage must be a boolean or object")

    if not triage_enabled:
        return
    from shot_triage import ShotTriageError, triage_deck_shots  # noqa: E402

    try:
        triage_res = triage_deck_shots(
            deck,
            public_dir=PUBLIC_DIR,
            profile=triage_profile,
            write_strips=True,
            enforce=True,
        )
        print(
            f"[triage] ok | profile={triage_profile} checked={triage_res['checked_shots']} "
            f"PASS={triage_res['passed']} TRIM={triage_res['trimmed']} REJECT={triage_res['rejected']}"
        )
        for tr in triage_res["shots"]:
            if tr["verdict"] == "TRIM" and tr.get("recommended_trim"):
                print(
                    f"[triage:trim] {tr['slide_ref']} ({tr['rel_path']}): "
                    f"recommended start_sec={tr['recommended_trim']['start_sec']} "
                    f"end_sec={tr['recommended_trim']['end_sec']}"
                )
    except ShotTriageError as exc:
        _refuse(str(exc))


def _resolve_quality(args: argparse.Namespace, deck: dict) -> str:
    try:
        render_quality, quality_note = resolve_render_quality(
            deck, cli_hq=args.hq, cli_uhd=args.uhd, draft=args.draft
        )
    except RenderQualityError as exc:
        _refuse(str(exc))
    if quality_note:
        print(f"[quality] {quality_note}")
    if args.render:
        print(f"[quality] render quality: {render_quality}{' (draft preview)' if args.draft else ''}")
    return render_quality


def _run_deck_doctor(args: argparse.Namespace, deck: dict, render_quality: str, effective_scale: float) -> None:
    from deck_doctor import diagnose_deck  # noqa: E402  (lazy import: deck_doctor imports this module)

    report = diagnose_deck(deck, overwrite=args.overwrite, draft=args.draft, quality=render_quality, render_scale=effective_scale)
    for w in report["warnings"]:
        print(f"[doctor:warn] {w}")
    if not report["ok"]:
        for e in report["errors"]:
            print(f"[doctor:error] {e}", file=sys.stderr)
        _refuse("deck doctor refused to render; fix the errors above")
    print(f"[doctor] ok | ~{report['estimates']['estimated_length_sec']:.0f}s video, "
          f"~{report['estimates']['estimated_render_sec']/60:.1f} min render estimate")


def _run_claim_audit(args: argparse.Namespace, deck: dict) -> None:
    from claim_audit import audit_deck  # noqa: E402

    audit = audit_deck(deck, repo_root=Path(args.audit_repo))
    print(
        f"[audit] verified={audit['verified_hits']} "
        f"evidence_err={len(audit['evidence_errors'])} "
        f"safety_warn={len(audit['safety_warnings'])} "
        f"unverified_sym={len(audit['unverified_symbols'])} "
        f"unverified_num={len(audit['unverified_numbers'])}"
    )
    passed = audit["ok"] if args.strict_audit else audit["hard_ok"]
    if not passed:
        print(json.dumps(audit, ensure_ascii=False, indent=2), file=sys.stderr)
        _refuse("Claim Audit failed — fix unverified claims before rendering", 3)


def _isolate_only_slide(deck: dict, only_sid: str) -> dict:
    all_slides = deck["slides"]
    match_idx = next((i for i, s in enumerate(all_slides, start=1) if s.get("id") == only_sid), None)
    if match_idx is None:
        ids = [s.get("id") for s in all_slides]
        _refuse(f"--only-slide {only_sid!r} not found; available: {ids}")
    slide_copy = dict(all_slides[match_idx - 1])
    slide_copy["_override_num"] = f"{match_idx:02d} / {len(all_slides):02d}"
    deck = dict(deck)
    deck["slug"] = f"{deck['slug']}_{only_sid}"
    deck["slides"] = [slide_copy]
    deck["transition"] = {"style": "none", "frames": 0}
    print(f"[only-slide] isolated slide {only_sid!r} ({slide_copy['_override_num']}) -> slug={deck['slug']}")
    return deck


def _resolve_with_tts(args: argparse.Namespace, deck: dict, raw_deck_sha: str) -> dict:
    """Voice the deck, attach visual credits and write deck_resolved.json."""
    resolved = synthesize_deck(deck, offline_only=args.offline_only, use_tts_cache=not args.no_tts_cache)
    if deck.get("credits_lines"):
        resolved["credits_lines"] = list(deck.get("credits_lines") or [])
    credits_lines = collect_credits_lines(str(deck["slug"]), resolved)
    if credits_lines:
        resolved["credits_lines"] = credits_lines
        try:
            out_dir = ROOT / "out"
            out_dir.mkdir(parents=True, exist_ok=True)
            credits_file = out_dir / f"{deck['slug']}_visual_credits.txt"
            credits_file.write_text(
                "Visual credits (CC0 / Public Domain / CC BY):\n" + "\n".join(credits_lines) + "\n",
                encoding="utf-8",
            )
        except OSError as exc:
            print(f"[credits] WARNING: could not write {deck['slug']}_visual_credits.txt: {exc}", file=sys.stderr)
    bind_resolved_to_deck(resolved, raw_deck_sha, only_slide=args.only_slide)
    RESOLVED_JSON.write_text(json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")
    return resolved


def _resolve_from_previous(args: argparse.Namespace, deck: dict, raw_deck_sha: str) -> dict:
    """--skip-tts: reuse deck_resolved.json of the same deck and re-apply the deck's look switches."""
    if not RESOLVED_JSON.is_file():
        _refuse("--skip-tts used but deck_resolved.json does not exist")
    resolved = json.loads(RESOLVED_JSON.read_text(encoding="utf-8"))
    # Fail closed: refuse a timeline that was synthesized from another deck, before anything is overwritten.
    skip_err = skip_tts_source_error(resolved, raw_deck_sha)
    if skip_err:
        _refuse(f"--skip-tts refused: {skip_err}")
    # Apply slug/theme/aspect/caption/transition/sfx switches from deck even on --skip-tts.
    # slug must come from the deck: it names the output MP4/SRT/pack, and a stale cached slug
    # silently overwrote a previous render.
    resolved["slug"] = deck["slug"]
    aspect = deck.get("aspect", resolved.get("aspect", "16:9"))
    resolved["aspect"] = aspect
    resolved["width"], resolved["height"] = ASPECT_DIMS[aspect]
    resolved["theme"] = deck.get("theme", resolved.get("theme", "neon_cyber"))
    resolved["burn_captions"] = deck.get("burn_captions", resolved.get("burn_captions", True))
    resolved["caption_style"] = deck.get("caption_style", "box")
    resolved["media_engine"] = deck.get("media_engine", "offthread")
    tr = deck.get("transition") or {}
    if tr:
        resolved["transition_style"] = tr.get("style", resolved.get("transition_style", "fade"))
        resolved["transition_frames"] = 0 if resolved["transition_style"] == "none" else int(tr.get("frames", 12))
    sfx_cfg = deck.get("sfx") or {}
    if sfx_cfg:
        resolved["sfx_enabled"] = bool(sfx_cfg.get("enabled", True))
        resolved["sfx_volume"] = effective_sfx_volume(sfx_cfg, float(sfx_cfg.get("volume", 0.22)))
        if resolved["sfx_enabled"]:
            sf = ensure_sfx_files(SR)
            resolved["sfx_transition_file"] = sf["transition"]
            resolved["sfx_pop_file"] = sf["pop"]
    music_cfg = deck.get("music") or {}
    if music_cfg.get("enabled"):
        attach_music(deck, resolved)
    else:
        resolved.pop("music_file", None)
    bind_resolved_to_deck(resolved, raw_deck_sha, only_slide=args.only_slide)
    RESOLVED_JSON.write_text(json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")
    write_subtitles(resolved)
    return resolved


def _remotion_job_runner(args: argparse.Namespace, resolved: dict) -> Callable[[dict], None]:
    """Runner for remotion_runner.mjs jobs; the worker count is resolved once, on the first job."""
    conc_choice: dict = {}

    def _run_remotion_job(job: dict) -> None:
        if not conc_choice:
            conc_choice.update(resolve_remotion_concurrency(args.concurrency, resolved.get("slides") or []))
            shown = conc_choice["concurrency"] if conc_choice["concurrency"] else "Remotion default"
            print(f"[hw] Remotion concurrency={shown} ({conc_choice['reason']})")
        if conc_choice["concurrency"] and "concurrency" not in job:
            job = {**job, "concurrency": conc_choice["concurrency"]}
        jobs_dir = ROOT / "work" / "jobs"
        jobs_dir.mkdir(parents=True, exist_ok=True)
        pid = os.getpid()
        props_path = jobs_dir / f"{resolved['slug']}_{pid}_resolved.json"
        job_path = jobs_dir / f"{resolved['slug']}_{pid}_job.json"
        props_path.write_text(json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")
        full_job = {**job, "propsFile": str(props_path)}
        job_path.write_text(json.dumps(full_job, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            run_cmd(["node", str(ROOT / "scripts" / "remotion_runner.mjs"), "--job", str(job_path)])
        finally:
            job_path.unlink(missing_ok=True)
            props_path.unlink(missing_ok=True)

    return _run_remotion_job


def _render_preview_stills(
    resolved: dict, run_remotion_job: Callable[[dict], None], effective_scale: float
) -> None:
    """One PNG per slide (mid-slide frame) -> out/<slug>_stills/."""
    stills_dir = ROOT / "out" / f"{resolved['slug']}_stills"
    stills_dir.mkdir(parents=True, exist_ok=True)
    run_cmd(["npx", "tsc", "--noEmit"])
    fps = int(resolved.get("fps", 30))
    total_frames = int(resolved.get("total_frames") or round(resolved["total_seconds"] * fps))
    stills_spec = []
    for s in resolved["slides"]:
        mid_sec = float(s.get("start_sec", 0.0)) + min(2.5, float(s["duration_sec"]) * 0.4)
        frame = min(max(0, total_frames - 1), max(0, int(round(mid_sec * fps))))
        out_png = stills_dir / f"{s['id']}.png"
        stills_spec.append({"frame": frame, "output": str(out_png)})
    still_scale = max(1.0, float(effective_scale))
    run_remotion_job({
        "mode": "stills",
        "compositionId": "DupPresenter",
        "stills": stills_spec,
        "scale": still_scale,
    })
    print(
        f"[OK] Rendered {len(resolved['slides'])} slide stills "
        f"(scale={still_scale:g}) -> {stills_dir}"
    )


def _build(args: argparse.Namespace) -> int:
    effective_crf, effective_scale = _check_cli_args(args)
    deck_path, deck = _load_deck(args)
    deck = _apply_real_media(args, deck, deck_path)
    raw_deck_sha, storyboard_target = _storyboard_gate(args, deck, deck_path)
    deck = resolve_brand_kit(deck)
    deck = resolve_director_preset(deck)
    if args.montage:
        deck = _apply_montage(args, deck)
    try:
        resolve_deck_sfx(deck)  # named SFX cues -> src (generates public/sfx/library/ if needed)
    except SfxLibraryError as exc:
        _refuse(str(exc))
    # Annotated COPY: the source file on disk is never written by the build (pipeline item 4).
    deck = prepare_deck(deck)
    _run_shot_triage(args, deck)
    render_quality = _resolve_quality(args, deck)
    if args.render:
        _run_deck_doctor(args, deck, render_quality, effective_scale)
    if args.audit_repo:
        _run_claim_audit(args, deck)

    only_sid = args.only_slide.strip()
    if only_sid:
        deck = _isolate_only_slide(deck, only_sid)

    if not args.skip_tts:
        resolved = _resolve_with_tts(args, deck, raw_deck_sha)
    else:
        resolved = _resolve_from_previous(args, deck, raw_deck_sha)

    run_remotion_job = _remotion_job_runner(args, resolved)
    if args.preview_stills:
        _render_preview_stills(resolved, run_remotion_job, effective_scale)

    if args.render:
        return _render_stage(
            args,
            deck,
            deck_path,
            resolved,
            _run_remotion_job=run_remotion_job,
            effective_crf=effective_crf,
            effective_scale=effective_scale,
            render_quality=render_quality,
            raw_deck_sha=raw_deck_sha,
            storyboard_target=storyboard_target,
        )
    return 0


def main() -> int:
    args = build_arg_parser().parse_args()
    try:
        return _build(args)
    except _BuildExit as exc:
        return exc.code


if __name__ == "__main__":
    raise SystemExit(main())



