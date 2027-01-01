"""Fail-closed deck validation: schema checks and build annotations for every slide type.

Moved out of build_deck.py. Validators take an explicit ValidationCtx (public/music dirs
and media probes); build_deck.prepare_deck/validate_deck build it from build_deck's globals.
"""

from __future__ import annotations

import copy
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

_SCRIPTS_DIR = Path(__file__).resolve().parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from actor_catalog import (  # noqa: E402
    ALLOWED_STAGE_CAMERAS,
    ALLOWED_STAGE_EMOTIONS,
    ALLOWED_STAGE_GAZE,
    ALLOWED_STAGE_LIGHTING,
    ALLOWED_STAGE_SLOTS,
    ActorCatalogError,
    DEFAULT_SLOTS_BY_COUNT,
    ensure_starter_assets,
    resolve_actor_entry,
    resolve_stage_entry,
)
from audio_profiles import (  # noqa: E402
    AudioProfileError,
    effective_sfx_volume,
    resolve_loudness_profile,
    resolve_sfx_profile,
)
from deck_constants import (  # noqa: E402
    ALLOWED_TYPES,
    ALLOWED_UNIVERSE_3D_SCENES,
    ALLOWED_DECK_FLOOR_STYLES,
    ALLOWED_RADAR_ARENA_MODES,
    ALLOWED_RADAR_HEART_SCENES,
    QUOTE_MAX_CHARS,
    UI_RECORDING_SRC_RE,
    ALLOWED_CINEMA_VIDEO_EXTS,
    ALLOWED_CINEMA_IMAGE_EXTS,
    ALLOWED_SFX_EXTS,
    ALLOWED_CINEMA_GRADES,
    ALLOWED_AUDIO_VIZ,
    ALLOWED_THEMES,
    ALLOWED_TRANSITIONS,
    ALLOWED_CAPTION_STYLES,
    ALLOWED_MEDIA_ENGINES,
    ASPECT_DIMS,
    ALLOWED_SPEAKERS_BY_LANG,
    DEFAULT_PARTNER,
    DEFAULT_SPEAKER_BY_LANG,
    MAX_STAGE_PROPS,
    _PROP_DIRS,
    CHART_RENDER_MODES,
)
from edge_engine import EDGE_RU_VOICES  # noqa: E402
from music_director import (  # noqa: E402
    MusicDirectorError,
    validate_music_cue,
)
from pacing import (  # noqa: E402
    ISO_MAX_RATE_FACTOR,
    ISO_MIN_RATE_FACTOR,
    PacingError,
    parse_pacing,
)
from render_quality import (  # noqa: E402
    RenderQualityError,
    validate_render_block,
)
from sfx_library import LIBRARY_NAMES as SFX_LIBRARY_NAMES  # noqa: E402
from spring_bones import (  # noqa: E402
    SpringBoneError,
    resolve_physics_mode,
)
from tts_adapters import (  # noqa: E402
    TTSAdapterError,
    is_adapter_speaker,
    parse_speaker,
)
from tts_engines import speaker_lang  # noqa: E402


@dataclass
class ValidationCtx:
    """Where validators look for assets: public dir, music dir and media probes.

    build_deck.prepare_deck/validate_deck build this from build_deck's current module
    globals, so patching build_deck.PUBLIC_DIR / _media_duration_sec / _media_has_audio
    in tests keeps working. Direct calls into this module get _default_ctx().
    """

    public_dir: Path
    music_dir: Path
    media_duration_sec: Callable[[Path], float]
    media_has_audio: Callable[[Path], bool]


def _default_ctx() -> ValidationCtx:
    root = Path(__file__).resolve().parent.parent
    return ValidationCtx(
        public_dir=root / "public",
        music_dir=root / "assets" / "music",
        media_duration_sec=_media_duration_sec,
        media_has_audio=_media_has_audio,
    )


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


def _validate_safe_public_rel(value: object, field: str, sid: str, ctx: ValidationCtx | None = None) -> str:
    ctx = _default_ctx() if ctx is None else ctx
    if (
        not isinstance(value, str)
        or not value.strip()
        or ".." in value
        or ":" in value
        or value.startswith(("/", "\\"))
    ):
        raise DeckValidationError(f"Slide {sid}: {field} must be a safe relative path under public/")
    rel = value.strip().replace("\\", "/")
    public_root = ctx.public_dir.resolve()
    full = (ctx.public_dir / rel).resolve()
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
    ctx: ValidationCtx | None = None,
) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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
            if not ctx.media_has_audio(clip_path):
                raise DeckValidationError(
                    f"Slide {sid}: {field_prefix}.audio_volume={av} requested, but clip has no audio stream: {clip_path}"
                )


def _resolve_cinema_props(raw_props: object, sid: str, *, check_assets: bool, ctx: ValidationCtx | None = None) -> list[dict]:
    """Validate `cinema_stage.props`: static 3D objects (any GLB) placed on the stage. Fail-closed."""
    ctx = _default_ctx() if ctx is None else ctx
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
            p = ctx.public_dir / model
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


def validate_deck(deck: dict, *, check_assets: bool = True, ctx: ValidationCtx | None = None) -> None:
    """Fail-closed schema validation. Pure: never mutates `deck`.

    Writers (console save, asset binding, plan/idea generators) validate then persist the deck, so this
    function must not add derived fields (kind, clip_duration_sec) that would leak into source decks.
    Use `prepare_deck` for the build pipeline, which needs those annotations in its resolved copy.
    """
    ctx = _default_ctx() if ctx is None else ctx
    prepare_deck(deck, ctx=ctx, check_assets=check_assets)


def prepare_deck(deck: dict, *, check_assets: bool = True, ctx: ValidationCtx | None = None) -> dict:
    """Validate and annotate a COPY of the deck (inferred shot kind, probed clip durations).

    The input is never modified. The returned copy is what the build pipeline renders from; the source
    file under decks/ stays exactly as the author (or console) saved it.
    """
    ctx = _default_ctx() if ctx is None else ctx
    work = copy.deepcopy(deck)
    _validate_and_annotate(work, ctx=ctx, check_assets=check_assets)
    return work


def _check_screen_split_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
    screens = slide.get("screens") or []
    if not screens:
        raise DeckValidationError(f"Slide {sid}: screen_split requires at least one screen")
    for sc in screens:
        rel = sc.get("src", "")
        full = ctx.public_dir / rel
        if check_assets and not full.is_file():
            raise DeckValidationError(f"Slide {sid}: missing screen file {full}")


def _check_ui_recording_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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
    if check_assets and not (ctx.public_dir / src).is_file():
        raise DeckValidationError(f"Slide {sid}: missing recording file public/{src}")


def _check_arch_flow_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
    arch = slide.get("arch") or {}
    nodes = arch.get("nodes") or []
    if not nodes:
        raise DeckValidationError(f"Slide {sid}: arch_flow requires arch.nodes")
    node_ids = {n.get("id") for n in nodes if n.get("id")}
    for edge in arch.get("edges") or []:
        if edge.get("from") not in node_ids or edge.get("to") not in node_ids:
            raise DeckValidationError(f"Slide {sid}: arch edge references unknown node {edge!r}")


def _check_timeline_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
    steps = slide.get("bullets") or []
    if not (2 <= len(steps) <= 6):
        raise DeckValidationError(f"Slide {sid}: timeline needs 2..6 bullets (steps), got {len(steps)}")


def _check_terminal_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
    code = slide.get("code") or {}
    if not code.get("lines"):
        raise DeckValidationError(f"Slide {sid}: terminal requires code.lines from a real symbol")


def _check_quote_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
    quote = str(slide.get("title", "")).strip()
    if not quote or len(quote) > QUOTE_MAX_CHARS:
        raise DeckValidationError(f"Slide {sid}: quote title must be 1..{QUOTE_MAX_CHARS} chars")
    if "subtitle" in slide and not isinstance(slide["subtitle"], str):
        raise DeckValidationError(f"Slide {sid}: quote subtitle (attribution) must be a string")


def _check_ledger_layers_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_tx_journey_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_mesh_network_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_protocol_cosmos_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_versus_split_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_chart_story_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_stat_burst_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_broll_cinematic_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_cinema_clip_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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
            sh_src = _validate_safe_public_rel(sh.get("src"), f"cinema.shots[{sh_idx}].src", sid, ctx=ctx)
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
            clip_path = ctx.public_dir / sh_src
            clip_dur: float | None = None
            if check_assets:
                if not clip_path.is_file():
                    raise DeckValidationError(f"Slide {sid}: cinema.shots[{sh_idx}].src file not found: {clip_path}")
                if inferred_kind == "video":
                    clip_dur = round(ctx.media_duration_sec(clip_path), 2)
                    sh["clip_duration_sec"] = clip_dur
            _validate_cinema_media_params(
                sh,
                f"cinema.shots[{sh_idx}]",
                sid, ctx=ctx,
                kind=inferred_kind,
                clip_dur=clip_dur,
                clip_path=clip_path if check_assets else None,
                check_assets=check_assets,
            )
    elif src is not None:
        clean_src = _validate_safe_public_rel(src, "cinema.src", sid, ctx=ctx)
        ext = Path(clean_src).suffix.lower()
        if ext in ALLOWED_CINEMA_IMAGE_EXTS:
            inferred_kind = "image"
        elif ext in ALLOWED_CINEMA_VIDEO_EXTS:
            inferred_kind = "video"
        else:
            raise DeckValidationError(f"Slide {sid}: cinema.src unsupported extension {ext!r}")
        clip_path = ctx.public_dir / clean_src
        clip_dur = None
        if check_assets:
            if not clip_path.is_file():
                raise DeckValidationError(f"Slide {sid}: cinema.src file not found: {clip_path}")
            if inferred_kind == "video":
                clip_dur = round(ctx.media_duration_sec(clip_path), 2)
                cc["clip_duration_sec"] = clip_dur
        _validate_cinema_media_params(
            cc,
            "cinema",
            sid, ctx=ctx,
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


def _check_radar_arena_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_radar_heart_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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
        if check_assets and not (ctx.public_dir / bg_video).is_file():
            raise DeckValidationError(f"Slide {sid}: heart3d.bg_video asset not found: {ctx.public_dir / bg_video}")
    bg_opacity = h3.get("bg_opacity")
    if bg_opacity is not None:
        if not isinstance(bg_opacity, (int, float)) or isinstance(bg_opacity, bool) or not (0.1 <= float(bg_opacity) <= 1.0):
            raise DeckValidationError(f"Slide {sid}: heart3d.bg_opacity must be a number between 0.1 and 1.0")
    chips = h3.get("chips")
    if chips is not None:
        if not isinstance(chips, list) or len(chips) > 4 or not all(isinstance(c, str) and c.strip() for c in chips):
            raise DeckValidationError(f"Slide {sid}: heart3d.chips must be 0..4 non-empty strings")


def _check_model_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
    m3 = slide.get("model3d")
    if not isinstance(m3, dict):
        raise DeckValidationError(f"Slide {sid}: model_3d requires a model3d object")
    model_rel = _validate_safe_public_rel(m3.get("model"), "model3d.model", sid, ctx=ctx)
    if Path(model_rel).suffix.lower() != ".glb":
        raise DeckValidationError(f"Slide {sid}: model3d.model must be a .glb file")
    if check_assets:
        model_path = ctx.public_dir / model_rel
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


def _check_bento_grid_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_device_showcase_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
    dev = slide.get("device")
    if not isinstance(dev, dict):
        raise DeckValidationError(f"Slide {sid}: device_showcase requires a device object")
    dkind = dev.get("kind")
    if dkind not in {"laptop", "phone", "browser"}:
        raise DeckValidationError(
            f"Slide {sid}: device.kind must be 'laptop', 'phone', or 'browser', got {dkind!r}"
        )
    media_rel = _validate_safe_public_rel(dev.get("media_src"), "device.media_src", sid, ctx=ctx)
    ext = Path(media_rel).suffix.lower()
    allowed_dev_exts = ALLOWED_CINEMA_IMAGE_EXTS | ALLOWED_CINEMA_VIDEO_EXTS
    if ext not in allowed_dev_exts:
        raise DeckValidationError(
            f"Slide {sid}: device.media_src unsupported extension {ext!r}; allowed: {sorted(allowed_dev_exts)}"
        )
    if check_assets:
        m_path = ctx.public_dir / media_rel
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


def _check_animated_chart_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_cinema_stage_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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
            model_path = ctx.public_dir / model_rel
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
            st_path = ctx.public_dir / stage_file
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
    resolved_props = _resolve_cinema_props(cs.get("props"), sid, ctx=ctx, check_assets=check_assets)
    slide["cinema_stage"] = {
        **cs,
        "stage": stage_id_resolved,
        "stage_file": stage_file,
        "lighting": lighting,
        "actors": resolved_actors,
        "turns": norm_turns,
        "props": resolved_props,
    }


def _check_before_after_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
    ba = slide.get("before_after")
    if not isinstance(ba, dict):
        raise DeckValidationError(f"Slide {sid}: before_after slide requires a before_after object")
    if not str(ba.get("before_label") or "").strip() or not str(ba.get("after_label") or "").strip():
        raise DeckValidationError(f"Slide {sid}: before_after requires non-empty before_label and after_label")
    for img_key in ("before_image", "after_image"):
        rel = ba.get(img_key)
        if rel is not None:
            clean_rel = _validate_safe_public_rel(rel, f"before_after.{img_key}", sid, ctx=ctx)
            if check_assets and not (ctx.public_dir / clean_rel).is_file():
                raise DeckValidationError(f"Slide {sid}: before_after.{img_key} not found: {ctx.public_dir / clean_rel}")
    has_imgs = bool(ba.get("before_image") and ba.get("after_image"))
    has_pts = bool(ba.get("before_points") or ba.get("after_points"))
    if not has_imgs and not has_pts:
        raise DeckValidationError(
            f"Slide {sid}: before_after requires either before_image+after_image or before_points/after_points"
        )


def _check_universe_inside_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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
        sh_rel = _validate_safe_public_rel(sh.get("src"), f"universe3d.shots[{sh_idx}].src", sid, ctx=ctx)
        if Path(sh_rel).suffix.lower() not in ALLOWED_CINEMA_VIDEO_EXTS:
            raise DeckValidationError(f"Slide {sid}: universe3d.shots[{sh_idx}].src must be a video file")
        if check_assets and not (ctx.public_dir / sh_rel).is_file():
            raise DeckValidationError(f"Slide {sid}: universe3d.shots[{sh_idx}].src not found: {ctx.public_dir / sh_rel}")
    g_frames = u3.get("gallery_frames")
    if g_frames is not None:
        if not isinstance(g_frames, list) or len(g_frames) > 4:
            raise DeckValidationError(f"Slide {sid}: universe3d.gallery_frames must be a list of 0..4 image paths")
        for g_idx, g_rel in enumerate(g_frames):
            clean_g = _validate_safe_public_rel(g_rel, f"universe3d.gallery_frames[{g_idx}]", sid, ctx=ctx)
            if Path(clean_g).suffix.lower() not in ALLOWED_CINEMA_IMAGE_EXTS:
                raise DeckValidationError(f"Slide {sid}: universe3d.gallery_frames[{g_idx}] must be an image")
            if check_assets and not (ctx.public_dir / clean_g).is_file():
                raise DeckValidationError(f"Slide {sid}: universe3d.gallery_frames[{g_idx}] not found: {ctx.public_dir / clean_g}")
    deck_floor = u3.get("deck_floor")
    if deck_floor is not None:
        if deck_floor not in ALLOWED_DECK_FLOOR_STYLES:
            raise DeckValidationError(
                f"Slide {sid}: universe3d.deck_floor must be one of {sorted(ALLOWED_DECK_FLOOR_STYLES)}"
            )
        if deck_floor == "cinema_live":
            floor_vid = u3.get("deck_floor_video")
            if floor_vid is not None:
                fv = _validate_safe_public_rel(floor_vid, "universe3d.deck_floor_video", sid, ctx=ctx)
                if Path(fv).suffix.lower() not in ALLOWED_CINEMA_VIDEO_EXTS:
                    raise DeckValidationError(
                        f"Slide {sid}: universe3d.deck_floor_video must be a video file"
                    )
                if check_assets and not (ctx.public_dir / fv).is_file():
                    raise DeckValidationError(
                        f"Slide {sid}: universe3d.deck_floor_video not found: {ctx.public_dir / fv}"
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
    if check_assets and not (ctx.public_dir / "cinema" / "universe3d_skybox_360.jpg").is_file():
        raise DeckValidationError(
            f"Slide {sid}: universe_inside_3d requires public/cinema/universe3d_skybox_360.jpg"
        )


def _check_brain_graph_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _check_silicon_inside_3d_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
    silicon = slide.get("silicon")
    if not isinstance(silicon, dict):
        raise DeckValidationError(f"Slide {sid}: silicon_inside_3d requires a silicon object")
    for req in ("stage_label", "chip_focus"):
        if not isinstance(silicon.get(req), str) or not str(silicon.get(req)).strip():
            raise DeckValidationError(f"Slide {sid}: silicon.{req} must be a non-empty string")
    model = silicon.get("model") or "cinema/silicon_inside/motherboard.glb"
    model_rel = _validate_safe_public_rel(model, "silicon.model", sid, ctx=ctx)
    if Path(model_rel).suffix.lower() not in {".glb", ".gltf"}:
        raise DeckValidationError(f"Slide {sid}: silicon.model must be .glb/.gltf")
    if check_assets and not (ctx.public_dir / model_rel).is_file():
        raise DeckValidationError(f"Slide {sid}: silicon.model not found: {ctx.public_dir / model_rel}")
    silicon["model"] = model_rel
    if silicon.get("plate") is not None:
        plate_rel = _validate_safe_public_rel(silicon.get("plate"), "silicon.plate", sid, ctx=ctx)
        if Path(plate_rel).suffix.lower() not in ALLOWED_CINEMA_IMAGE_EXTS:
            raise DeckValidationError(f"Slide {sid}: silicon.plate must be an image")
        if check_assets and not (ctx.public_dir / plate_rel).is_file():
            raise DeckValidationError(f"Slide {sid}: silicon.plate not found: {ctx.public_dir / plate_rel}")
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
            w_file = _validate_safe_public_rel(layer.get("file"), f"silicon.wrap_layers[{w_idx}].file", sid, ctx=ctx)
            if Path(w_file).suffix.lower() not in ALLOWED_CINEMA_IMAGE_EXTS:
                raise DeckValidationError(
                    f"Slide {sid}: silicon.wrap_layers[{w_idx}].file must be an image"
                )
            if check_assets and not (ctx.public_dir / w_file).is_file():
                raise DeckValidationError(
                    f"Slide {sid}: silicon.wrap_layers[{w_idx}].file not found: {ctx.public_dir / w_file}"
                )
            layer["file"] = w_file
            if layer.get("at") is not None:
                atv = layer["at"]
                if not _is_number(atv) or not (0.0 <= float(atv) <= 1.0):
                    raise DeckValidationError(
                        f"Slide {sid}: silicon.wrap_layers[{w_idx}].at must be in [0,1]"
                    )
    if silicon.get("wrap_mask") is not None:
        wm = _validate_safe_public_rel(silicon.get("wrap_mask"), "silicon.wrap_mask", sid, ctx=ctx)
        if Path(wm).suffix.lower() not in ALLOWED_CINEMA_IMAGE_EXTS:
            raise DeckValidationError(f"Slide {sid}: silicon.wrap_mask must be an image")
        if check_assets and not (ctx.public_dir / wm).is_file():
            raise DeckValidationError(f"Slide {sid}: silicon.wrap_mask not found: {ctx.public_dir / wm}")
        silicon["wrap_mask"] = wm


def _check_kpi_slide(slide: dict, sid: str, stype: str, *, deck: dict, check_assets: bool, lang: str, default_speaker: str, ctx: ValidationCtx | None = None) -> None:
    ctx = _default_ctx() if ctx is None else ctx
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


def _validate_and_annotate(deck: dict, *, check_assets: bool = True, ctx: ValidationCtx | None = None) -> None:
    """Fail-closed schema validation that also annotates `deck` in place. Internal: use prepare_deck/validate_deck."""
    ctx = _default_ctx() if ctx is None else ctx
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
    archetype = deck.get("director_archetype")
    if archetype is not None:
        from director_engine import ARCHETYPES, CAMERA_VARIANTS

        if archetype not in ARCHETYPES:
            raise DeckValidationError(f"Unsupported director_archetype {archetype!r}; allowed: {sorted(ARCHETYPES)}")
    previous_template = ""
    previous_camera = ""
    previous_dense = False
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
        if archetype is not None:
            template_id = str(slide.get("template_id") or stype)
            camera_variant = str(slide.get("camera_variant") or "")
            dense = stype in {"timeline", "kpi"}
            if not template_id:
                raise DeckValidationError(f"Slide {sid}: template_id must be non-empty")
            if idx and template_id == previous_template:
                raise DeckValidationError(f"Slide {sid}: consecutive template_id repetition is forbidden")
            if camera_variant not in CAMERA_VARIANTS:
                raise DeckValidationError(f"Slide {sid}: camera_variant must be one of {sorted(CAMERA_VARIANTS)}")
            if idx and camera_variant == previous_camera:
                raise DeckValidationError(f"Slide {sid}: consecutive camera composition repetition is forbidden")
            if idx and dense and previous_dense:
                raise DeckValidationError(f"Slide {sid}: dense slides must alternate with a visual accent frame")
            previous_template = template_id
            previous_camera = camera_variant
            previous_dense = dense
        has_stage_turns = (
            stype == "cinema_stage"
            and isinstance(slide.get("cinema_stage"), dict)
            and bool(slide["cinema_stage"].get("turns"))
        )
        has_live_audio = isinstance(slide.get("voice_audio"), str) and bool(slide["voice_audio"].strip())
        if slide.get("voice_audio") is not None:
            va_rel = _validate_safe_public_rel(slide["voice_audio"], "voice_audio", sid, ctx=ctx)
            if Path(va_rel).suffix.lower() not in {".wav", ".mp3", ".m4a", ".flac", ".ogg"}:
                raise DeckValidationError(f"Slide {sid}: voice_audio unsupported extension: {va_rel}")
            if check_assets and not (ctx.public_dir / va_rel).is_file():
                raise DeckValidationError(f"Slide {sid}: voice_audio asset not found: {ctx.public_dir / va_rel}")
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
            type_check(slide, sid, stype, ctx=ctx, deck=deck, check_assets=check_assets, lang=lang,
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
            type_check(slide, sid, stype, ctx=ctx, deck=deck, check_assets=check_assets, lang=lang,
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
                    cue_src = _validate_safe_public_rel(cue.get("src"), f"sfx[{q_idx}].src", sid, ctx=ctx)
                ext = Path(cue_src).suffix.lower()
                if ext not in ALLOWED_SFX_EXTS:
                    raise DeckValidationError(
                        f"Slide {sid}: sfx[{q_idx}].src unsupported audio extension {ext!r}; allowed: {sorted(ALLOWED_SFX_EXTS)}"
                    )
                if check_assets and has_src:
                    cue_path = ctx.public_dir / cue_src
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
                    music_dir=ctx.music_dir,
                    check_files=check_assets,
                )
            except MusicDirectorError as exc:
                raise DeckValidationError(str(exc)) from exc
        if type_phase == 2:
            type_check(slide, sid, stype, ctx=ctx, deck=deck, check_assets=check_assets, lang=lang,
                       default_speaker=default_speaker)
