"""Fail-closed Actor & Stage 3D library registry (`config/actor_catalog.json`).

Manages:
  - `public/actors/*.glb`  (character models for `cinema_stage`)
  - `public/stages/*.glb`  (3D studio environments for `cinema_stage`)
  - `config/actor_catalog.json` (shared source of truth for Python, Console UI, and MCP)

Every imported or promoted `.glb` is inspected at the binary glTF 2.0 JSON-chunk level (no external
libraries) and honestly classified into capability tiers:
  - `full_rig_morph`: has skeleton/animations AND mouth morph target
  - `rigged`:         has skeleton (`skins`) and/or animation clips (`animations`), no mouth morph
  - `morph_actor`:    has mouth morph target, no skeleton
  - `static_actor`:   static mesh (e.g., Tripo3D / Fal.ai output) — animated procedurally via nods/glow
"""

from __future__ import annotations

import hashlib
import json
import re
import struct
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from starter_actors import STARTER_SPECS, generate_starter_glbs

ROOT = Path(__file__).resolve().parent.parent
PUBLIC_DIR = ROOT / "public"
ACTORS_DIR = PUBLIC_DIR / "actors"
STAGES_DIR = PUBLIC_DIR / "stages"
MODELS3D_DIR = PUBLIC_DIR / "models3d"
CATALOG_PATH = ROOT / "config" / "actor_catalog.json"
CATALOG_SCHEMA = "dup-actor-catalog/1"

MAX_GLB_BYTES = 50 * 1024 * 1024  # 50 MB (matches studio_3d.py)
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
_MOUTH_RE = re.compile(r"(jaw|mouth|viseme|lip|talk|speech|vrc\.v_|(^|_)(aa|oh|ou|ee)$)", re.IGNORECASE)
_VISEME_RE = re.compile(
    r"(viseme|mouthfunnel|mouthpucker|mouthsmile|mouthstretch|mouthclose|vrc\.v_|(^|_)(aa|ee|ih|oh|ou|pp)$)",
    re.IGNORECASE,
)
_SMILE_RE = re.compile(r"(mouthsmile|smile|grin|happy|joy)", re.IGNORECASE)
_BROW_RE = re.compile(r"(brow|eyebrow|frown)", re.IGNORECASE)
_BLINK_RE = re.compile(r"(blink|eyelid|eyeclose)", re.IGNORECASE)
_HEAD_RE = re.compile(r"(^|[:_.\-\s])(head|neck)($|[:_.\-\s])", re.IGNORECASE)
_HUMANOID_BONE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("head", re.compile(r"(^|[:_.\-\s])head($|[:_.\-\s])", re.IGNORECASE)),
    ("neck", re.compile(r"(^|[:_.\-\s])neck($|[:_.\-\s])", re.IGNORECASE)),
    ("spine", re.compile(r"(^|[:_.\-\s])(spine\d*|torso|chest|upperchest)($|[:_.\-\s])", re.IGNORECASE)),
    ("leftUpperArm", re.compile(r"(arm.?left|left.?upper.?arm|left.?arm|l.?upper.?arm|upperarm.?l)", re.IGNORECASE)),
    ("rightUpperArm", re.compile(r"(arm.?right|right.?upper.?arm|right.?arm|r.?upper.?arm|upperarm.?r)", re.IGNORECASE)),
    ("leftEye", re.compile(r"(eye.?left|left.?eye|l.?faceeye|eye.?l($|[:_.\-\s]))", re.IGNORECASE)),
    ("rightEye", re.compile(r"(eye.?right|right.?eye|r.?faceeye|eye.?r($|[:_.\-\s]))", re.IGNORECASE)),
    ("jaw", re.compile(r"(^|[:_.\-\s])jaw($|[:_.\-\s])", re.IGNORECASE)),
)

ALLOWED_STAGE_SLOTS: frozenset[str] = frozenset({"left", "center", "right"})
ALLOWED_STAGE_LIGHTING: frozenset[str] = frozenset({"studio_3point", "dramatic", "neon_studio"})
ALLOWED_STAGE_CAMERAS: frozenset[str] = frozenset({"auto", "wide", "closeup", "over_shoulder"})
ALLOWED_STAGE_EMOTIONS: frozenset[str] = frozenset({"neutral", "happy", "serious", "surprised"})
ALLOWED_STAGE_GAZE: frozenset[str] = frozenset({"auto", "camera", "speaker", "audience"})
ALLOWED_ACTOR_EXTS: tuple[str, ...] = (".glb", ".vrm")
DEFAULT_SLOTS_BY_COUNT: dict[int, tuple[str, ...]] = {
    1: ("center",),
    2: ("left", "right"),
    3: ("left", "center", "right"),
}


def compute_lip_envelope(
    audio: Any,
    sr: int,
    *,
    fps: int = 30,
    voice_delay_sec: float = 0.0,
) -> list[float]:
    """Compute a deterministic per-frame mouth openness curve in [0.0..1.0] from mono speech audio.

    Computed in Python at synthesis time so Remotion/Three.js never decodes WAV inside WebGL and
    parallel frame renders stay 100% deterministic.
    """
    import numpy as np

    samples = np.asarray(audio, dtype=np.float32).reshape(-1)
    if samples.size == 0 or sr <= 0 or fps <= 0:
        return []
    delay_frames = max(0, int(round(max(0.0, float(voice_delay_sec)) * fps)))
    hop = max(1, int(round(sr / float(fps))))
    n_audio_frames = int(np.ceil(samples.size / float(hop)))
    rms_vals = np.zeros(n_audio_frames, dtype=np.float32)
    for i in range(n_audio_frames):
        seg = samples[i * hop : (i + 1) * hop]
        if seg.size:
            rms_vals[i] = float(np.sqrt(np.mean(seg * seg)))
    # Normalize against the 95th percentile of active speech (robust to silence and single pops)
    active = rms_vals[rms_vals > 0.008]
    ref = float(np.percentile(active, 95)) if active.size else 0.1
    ref = max(ref, 0.02)
    norm = np.clip((rms_vals - 0.006) / ref, 0.0, 1.0)
    # Light 3-tap temporal smoothing so jaw motion looks natural at 30 fps without jitter
    smoothed = np.zeros_like(norm)
    for i in range(n_audio_frames):
        prev_v = norm[i - 1] if i > 0 else 0.0
        next_v = norm[i + 1] if i + 1 < n_audio_frames else 0.0
        smoothed[i] = 0.22 * prev_v + 0.56 * norm[i] + 0.22 * next_v
    prefix = [0.0] * delay_frames
    return prefix + [round(float(v), 3) for v in np.clip(smoothed, 0.0, 1.0)]


class ActorCatalogError(ValueError):
    """Invalid GLB, unsafe path, unknown actor/stage id, or malformed catalog (fail-closed)."""


def normalize_item_id(raw: str, *, fallback: str = "actor") -> str:
    cleaned = re.sub(r"[^a-z0-9_-]+", "-", str(raw or "").strip().lower()).strip("-_")[:48]
    if not cleaned or not cleaned[0].isalnum():
        cleaned = fallback
    if not _ID_RE.fullmatch(cleaned):
        raise ActorCatalogError(f"Invalid catalog id: {raw!r}")
    return cleaned


def validate_item_id(item_id: str) -> str:
    if not isinstance(item_id, str) or not _ID_RE.fullmatch(item_id):
        raise ActorCatalogError(f"Catalog id must match {_ID_RE.pattern}, got {item_id!r}")
    return item_id


def inspect_glb_bytes(raw: bytes) -> dict[str, Any]:
    """Fail-closed binary GLB v2 inspector: parses header + JSON chunk and extracts real capabilities."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) < 20:
        raise ActorCatalogError("GLB payload is too small (< 20 bytes)")
    if len(raw) > MAX_GLB_BYTES:
        mb = round(len(raw) / (1024 * 1024), 1)
        raise ActorCatalogError(f"GLB exceeds {MAX_GLB_BYTES // (1024 * 1024)} MB limit ({mb} MB)")

    magic, version, total_len = struct.unpack_from("<4sII", raw, 0)
    if magic != b"glTF":
        raise ActorCatalogError("Invalid GLB: missing 'glTF' magic header")
    if version != 2:
        raise ActorCatalogError(f"Unsupported glTF version {version} (expected 2)")
    if total_len > len(raw) or total_len < 20:
        raise ActorCatalogError(f"Corrupt GLB: declared length {total_len} exceeds actual {len(raw)} bytes")

    chunk_len, chunk_type = struct.unpack_from("<I4s", raw, 12)
    if chunk_type != b"JSON" or 20 + chunk_len > total_len:
        raise ActorCatalogError("Invalid GLB: first chunk must be a valid JSON chunk")
    try:
        gltf = json.loads(raw[20 : 20 + chunk_len].decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ActorCatalogError(f"Corrupt GLB JSON chunk: {exc}") from exc
    if not isinstance(gltf, dict):
        raise ActorCatalogError("Corrupt GLB JSON root (expected object)")

    meshes = gltf.get("meshes") if isinstance(gltf.get("meshes"), list) else []
    nodes = gltf.get("nodes") if isinstance(gltf.get("nodes"), list) else []
    skins = gltf.get("skins") if isinstance(gltf.get("skins"), list) else []
    animations = gltf.get("animations") if isinstance(gltf.get("animations"), list) else []

    anim_names: list[str] = []
    for idx, anim in enumerate(animations):
        if isinstance(anim, dict):
            anim_names.append(str(anim.get("name") or f"Clip_{idx}"))

    morph_names: list[str] = []
    morph_count = 0
    for mesh in meshes:
        if not isinstance(mesh, dict):
            continue
        extras = mesh.get("extras")
        if isinstance(extras, dict) and isinstance(extras.get("targetNames"), list):
            for tn in extras["targetNames"]:
                name_s = str(tn).strip()
                if name_s and name_s not in morph_names:
                    morph_names.append(name_s)
        for prim in mesh.get("primitives") or []:
            if isinstance(prim, dict) and isinstance(prim.get("targets"), list):
                morph_count = max(morph_count, len(prim["targets"]))

    joint_count = sum(len(s.get("joints") or []) for s in skins if isinstance(s, dict))
    node_names = [str(n.get("name") or "") for n in nodes if isinstance(n, dict)]

    # VRM 1.0 (`VRMC_vrm`) and VRM 0.x (`VRM`) detection + Humanoid bone extraction
    extensions = gltf.get("extensions") if isinstance(gltf.get("extensions"), dict) else {}
    vrm_version: str | None = None
    humanoid_bones: dict[str, str] = {}
    vrm_expressions: list[str] = []

    # Consumers (Three.js cinemaStage, Blender stage export) resolve humanoid roles by NODE NAME.
    # If that name is not unique in the file, the lookup can silently bind the wrong bone. Fail-closed:
    # such a role is not mapped and is reported in `vrm_ambiguous_roles` instead.
    name_counts: dict[str, int] = {}
    for nm_raw in node_names:
        name_counts[nm_raw] = name_counts.get(nm_raw, 0) + 1
    ambiguous_roles: list[str] = []

    def _node_name_at(idx: Any) -> str | None:
        if isinstance(idx, int) and 0 <= idx < len(nodes) and isinstance(nodes[idx], dict):
            nm = str(nodes[idx].get("name") or "").strip()
            return nm or f"Node_{idx}"
        return None

    def _bind_role(role: str, node_idx: Any) -> None:
        nm = _node_name_at(node_idx)
        if not nm:
            return
        if name_counts.get(nm, 0) > 1:
            if role not in ambiguous_roles:
                ambiguous_roles.append(role)
            return
        humanoid_bones[role] = nm

    if isinstance(extensions.get("VRMC_vrm"), dict):
        vrm_version = "1.0"
        vrm1 = extensions["VRMC_vrm"]
        h_bones = ((vrm1.get("humanoid") or {}).get("humanBones") or {}) if isinstance(vrm1.get("humanoid"), dict) else {}
        if isinstance(h_bones, dict):
            for role, spec in h_bones.items():
                if isinstance(spec, dict):
                    _bind_role(str(role), spec.get("node"))
        exprs = (vrm1.get("expressions") or {}).get("preset") if isinstance(vrm1.get("expressions"), dict) else None
        if isinstance(exprs, dict):
            vrm_expressions = sorted(str(k) for k in exprs.keys())
    elif isinstance(extensions.get("VRM"), dict):
        vrm_version = "0.x"
        vrm0 = extensions["VRM"]
        h_list = ((vrm0.get("humanoid") or {}).get("humanBones") or []) if isinstance(vrm0.get("humanoid"), dict) else []
        if isinstance(h_list, list):
            for entry in h_list:
                if isinstance(entry, dict) and entry.get("bone"):
                    _bind_role(str(entry["bone"]), entry.get("node"))
        bsg = (vrm0.get("blendShapeMaster") or {}).get("blendShapeGroups") if isinstance(vrm0.get("blendShapeMaster"), dict) else None
        if isinstance(bsg, list):
            for grp in bsg:
                if isinstance(grp, dict):
                    # VRM 0.x uses presetName "unknown" for custom (non-preset) blend shape groups.
                    # Those are not expression presets; keep only named presets and explicit custom names.
                    preset = str(grp.get("presetName") or "").strip()
                    pname = str(grp.get("name") or "").strip() if preset in ("", "unknown") else preset
                    if pname and pname not in vrm_expressions:
                        vrm_expressions.append(pname)

    # Heuristic fallback for Mixamo / Ready Player Me / Wolf3D / DUP starter node names.
    # Roles already bound by the VRM humanoid map, or flagged ambiguous, are never guessed.
    for role, pattern in _HUMANOID_BONE_PATTERNS:
        if role in humanoid_bones or role in ambiguous_roles:
            continue
        for n_name in node_names:
            if n_name and pattern.search(n_name) and name_counts.get(n_name, 0) == 1:
                humanoid_bones[role] = n_name
                break

    all_morph_like = list(dict.fromkeys([*morph_names, *vrm_expressions]))

    has_rig = len(skins) > 0 and joint_count > 0
    has_animations = len(anim_names) > 0
    has_mouth_morph = any(_MOUTH_RE.search(m) for m in all_morph_like)
    has_viseme_morphs = sum(1 for m in all_morph_like if _VISEME_RE.search(m)) >= 2
    has_smile_morph = any(_SMILE_RE.search(m) for m in all_morph_like)
    has_brow_morph = any(_BROW_RE.search(m) for m in all_morph_like)
    has_blink_morph = any(_BLINK_RE.search(m) for m in all_morph_like)
    has_head_node = "head" in humanoid_bones or any(_HEAD_RE.search(n) for n in node_names)
    has_arm_bones = "leftUpperArm" in humanoid_bones and "rightUpperArm" in humanoid_bones
    has_eye_bones = "leftEye" in humanoid_bones or "rightEye" in humanoid_bones
    has_humanoid_rig = "head" in humanoid_bones and (has_arm_bones or "spine" in humanoid_bones)

    capabilities: list[str] = []
    if vrm_version:
        capabilities.append(f"vrm_{vrm_version}")
    if has_rig:
        capabilities.append("rigged")
    if has_humanoid_rig:
        capabilities.append("humanoid_rig")
    if has_animations:
        capabilities.append("animated")
    if has_mouth_morph:
        capabilities.append("morph_mouth")
    if has_viseme_morphs:
        capabilities.append("morph_visemes")
    if has_smile_morph:
        capabilities.append("morph_smile")
    if has_brow_morph:
        capabilities.append("morph_brows")
    if has_blink_morph:
        capabilities.append("morph_blink")
    if has_head_node:
        capabilities.append("head_node")
    if has_arm_bones:
        capabilities.append("arm_bones")
    if has_eye_bones:
        capabilities.append("eye_bones")
    if not capabilities:
        capabilities.append("static_actor")

    if (has_rig or has_animations) and has_mouth_morph:
        tier = "full_rig_morph"
    elif has_rig or has_animations:
        tier = "rigged"
    elif has_mouth_morph:
        tier = "morph_actor"
    else:
        tier = "static_actor"

    return {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "mesh_count": len(meshes),
        "node_count": len(nodes),
        "skin_count": len(skins),
        "joint_count": joint_count,
        "vrm_version": vrm_version,
        "humanoid_bones": humanoid_bones,
        "vrm_ambiguous_roles": sorted(ambiguous_roles),
        "vrm_expressions": vrm_expressions,
        "animations": anim_names,
        "morph_targets": morph_names,
        "morph_target_count": max(morph_count, len(morph_names)),
        "capabilities": capabilities,
        "tier": tier,
    }


def _default_catalog() -> dict[str, Any]:
    """Built-in starter catalog definition (matches starter_actors.STARTER_SPECS)."""
    actors: list[dict[str, Any]] = []
    stages: list[dict[str, Any]] = []
    for item_id, spec in STARTER_SPECS.items():
        if spec["kind"] == "actor":
            actors.append(
                {
                    "id": item_id,
                    "label": spec["label"],
                    "file": spec["file"],
                    "origin": "starter-procedural",
                    "default_voice_en": spec.get("default_voice_en", "af_bella"),
                    "default_voice_ru": spec.get("default_voice_ru", "dmitry"),
                    "default_scale": 1.0,
                    "tier": "full_rig_morph",
                    "capabilities": ["rigged", "animated", "morph_mouth", "morph_blink", "head_node"],
                    "animations": ["Idle", "Talk"],
                    "morph_targets": ["jawOpen", "eyeBlink"],
                }
            )
        else:
            stages.append(
                {
                    "id": item_id,
                    "label": spec["label"],
                    "file": spec["file"],
                    "origin": "starter-procedural",
                    "default_lighting": "studio_3point",
                }
            )
    return {"schema": CATALOG_SCHEMA, "actors": actors, "stages": stages}


def load_catalog(*, catalog_path: Path = CATALOG_PATH) -> dict[str, Any]:
    """Load `config/actor_catalog.json` (fail-closed if corrupt; falls back to starter defaults if file absent)."""
    if not catalog_path.is_file():
        return _default_catalog()
    try:
        data = json.loads(catalog_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ActorCatalogError(f"Failed to read actor catalog {catalog_path}: {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("actors"), list) or not isinstance(data.get("stages"), list):
        raise ActorCatalogError(f"Malformed actor catalog {catalog_path}: expected object with actors[] and stages[]")
    return data


def save_catalog(catalog: dict[str, Any], *, catalog_path: Path = CATALOG_PATH) -> None:
    """Atomically persist `config/actor_catalog.json`."""
    if not isinstance(catalog, dict) or not isinstance(catalog.get("actors"), list) or not isinstance(catalog.get("stages"), list):
        raise ActorCatalogError("Refusing to write malformed actor catalog")
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema": CATALOG_SCHEMA,
        "actors": catalog["actors"],
        "stages": catalog["stages"],
    }
    tmp = catalog_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(catalog_path)


def ensure_starter_assets(*, overwrite_glbs: bool = False, catalog_path: Path = CATALOG_PATH) -> dict[str, Any]:
    """Ensure the 2 starter actors and 1 starter stage exist on disk and are registered in the catalog."""
    paths = generate_starter_glbs(overwrite=overwrite_glbs)
    catalog = load_catalog(catalog_path=catalog_path)
    actor_by_id = {str(a.get("id")): a for a in catalog["actors"] if isinstance(a, dict)}
    stage_by_id = {str(s.get("id")): s for s in catalog["stages"] if isinstance(s, dict)}
    changed = not catalog_path.is_file()

    for item_id, spec in STARTER_SPECS.items():
        glb_path = paths[item_id]
        info = inspect_glb_bytes(glb_path.read_bytes())
        if spec["kind"] == "actor":
            entry = {
                "id": item_id,
                "label": spec["label"],
                "file": spec["file"],
                "origin": "starter-procedural",
                "default_voice_en": spec.get("default_voice_en", "af_bella"),
                "default_voice_ru": spec.get("default_voice_ru", "dmitry"),
                "default_scale": 1.0,
                "bytes": info["bytes"],
                "sha256": info["sha256"],
                "tier": info["tier"],
                "capabilities": info["capabilities"],
                "vrm_version": info["vrm_version"],
                "humanoid_bones": info["humanoid_bones"],
                "animations": info["animations"],
                "morph_targets": info["morph_targets"],
            }
            if actor_by_id.get(item_id) != entry:
                actor_by_id[item_id] = entry
                changed = True
        else:
            entry = {
                "id": item_id,
                "label": spec["label"],
                "file": spec["file"],
                "origin": "starter-procedural",
                "default_lighting": "studio_3point",
                "bytes": info["bytes"],
                "sha256": info["sha256"],
            }
            if stage_by_id.get(item_id) != entry:
                stage_by_id[item_id] = entry
                changed = True

    catalog["actors"] = list(actor_by_id.values())
    catalog["stages"] = list(stage_by_id.values())
    if changed:
        save_catalog(catalog, catalog_path=catalog_path)
    return catalog


def list_catalog_with_status(*, ensure_starters: bool = True, catalog_path: Path = CATALOG_PATH) -> dict[str, Any]:
    """Return catalog enriched with `exists` flag on disk (read-safe for UI and MCP)."""
    catalog = ensure_starter_assets(catalog_path=catalog_path) if ensure_starters else load_catalog(catalog_path=catalog_path)

    def _enrich(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for item in items:
            rel = str(item.get("file") or "")
            p = PUBLIC_DIR / rel if rel else None
            out.append({**item, "exists": bool(p and p.is_file())})
        return out

    return {
        "schema": catalog.get("schema", CATALOG_SCHEMA),
        "actors": _enrich(catalog["actors"]),
        "stages": _enrich(catalog["stages"]),
    }


def import_glb_to_catalog(
    raw: bytes,
    *,
    kind: str,
    item_id: str,
    label: str = "",
    source: str = "local-import",
    default_voice_en: str = "af_bella",
    default_voice_ru: str = "dmitry",
    filename_hint: str = "",
    catalog_path: Path = CATALOG_PATH,
) -> dict[str, Any]:
    """Validate, inspect, write a `.glb` or `.vrm` to `public/actors/` or `public/stages/`, and register it."""
    if kind not in ("actor", "stage"):
        raise ActorCatalogError(f"kind must be 'actor' or 'stage', got {kind!r}")
    clean_id = normalize_item_id(item_id, fallback=kind)
    info = inspect_glb_bytes(raw)

    is_vrm = kind == "actor" and (bool(info.get("vrm_version")) or str(filename_hint or "").lower().endswith(".vrm"))
    ext = ".vrm" if is_vrm else ".glb"

    target_dir = ACTORS_DIR if kind == "actor" else STAGES_DIR
    rel_prefix = "actors" if kind == "actor" else "stages"
    target_dir.mkdir(parents=True, exist_ok=True)
    dest = (target_dir / f"{clean_id}{ext}").resolve()
    if target_dir.resolve() not in dest.parents:
        raise ActorCatalogError(f"Unsafe target path for {clean_id!r}")
    tmp = dest.with_suffix(f"{ext}.tmp")
    tmp.write_bytes(raw)
    tmp.replace(dest)

    rel = f"{rel_prefix}/{clean_id}{ext}"
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if kind == "actor":
        entry: dict[str, Any] = {
            "id": clean_id,
            "label": (label or clean_id).strip()[:64],
            "file": rel,
            "origin": source,
            "default_voice_en": default_voice_en,
            "default_voice_ru": default_voice_ru,
            "default_scale": 1.0,
            "bytes": info["bytes"],
            "sha256": info["sha256"],
            "tier": info["tier"],
            "vrm_version": info["vrm_version"],
            "humanoid_bones": info["humanoid_bones"],
            "vrm_expressions": info["vrm_expressions"],
            "capabilities": info["capabilities"],
            "animations": info["animations"],
            "morph_targets": info["morph_targets"],
            "updated_at": now,
        }
    else:
        entry = {
            "id": clean_id,
            "label": (label or clean_id).strip()[:64],
            "file": rel,
            "origin": source,
            "default_lighting": "studio_3point",
            "bytes": info["bytes"],
            "sha256": info["sha256"],
            "updated_at": now,
        }

    catalog = load_catalog(catalog_path=catalog_path)
    bucket = "actors" if kind == "actor" else "stages"
    items = [x for x in catalog[bucket] if x.get("id") != clean_id]
    items.append(entry)
    catalog[bucket] = items
    save_catalog(catalog, catalog_path=catalog_path)
    return entry


def promote_studio_model(
    model_rel: str,
    *,
    kind: str,
    item_id: str = "",
    label: str = "",
    default_voice_en: str = "af_bella",
    default_voice_ru: str = "dmitry",
    catalog_path: Path = CATALOG_PATH,
) -> dict[str, Any]:
    """Copy a `.glb` from `public/models3d/` (05 · 3D Studio) into the Actor or Stage catalog."""
    rel = str(model_rel or "").strip().replace("\\", "/")
    if not rel.startswith("models3d/") or not rel.lower().endswith(".glb") or ".." in rel.split("/"):
        raise ActorCatalogError(f"Expected a safe models3d/<name>.glb path, got {model_rel!r}")
    src = (PUBLIC_DIR / rel).resolve()
    if MODELS3D_DIR.resolve() not in src.parents or not src.is_file():
        raise ActorCatalogError(f"3D Studio model not found: {rel}")
    stem = Path(rel).stem
    chosen_id = normalize_item_id(item_id or stem, fallback=kind)
    return import_glb_to_catalog(
        src.read_bytes(),
        kind=kind,
        item_id=chosen_id,
        label=label or stem,
        source=f"studio-3d:{Path(rel).name}",
        default_voice_en=default_voice_en,
        default_voice_ru=default_voice_ru,
        catalog_path=catalog_path,
    )


def resolve_actor_entry(actor_ref: str, *, catalog_path: Path = CATALOG_PATH) -> dict[str, Any]:
    """Resolve an actor id (from catalog) or direct `actors/*.glb|*.vrm` / `models3d/*.glb` path."""
    ref = str(actor_ref or "").strip()
    if not ref:
        raise ActorCatalogError("Actor reference cannot be empty")
    catalog = load_catalog(catalog_path=catalog_path)
    for item in catalog["actors"]:
        if item.get("id") == ref:
            return dict(item)
    if ref.lower().endswith(ALLOWED_ACTOR_EXTS) and ".." not in ref and ":" not in ref and not ref.startswith(("/", "\\")):
        if ref.startswith(("actors/", "models3d/")):
            return {
                "id": normalize_item_id(Path(ref).stem, fallback="actor"),
                "label": Path(ref).stem,
                "file": ref,
                "origin": "direct-path",
                "tier": "static_actor",
                "capabilities": ["static_actor"],
                "animations": [],
                "morph_targets": [],
            }
    known = sorted(str(a.get("id")) for a in catalog["actors"])
    raise ActorCatalogError(f"Unknown actor {ref!r}; registered actors: {known}")


def resolve_stage_entry(stage_ref: str, *, catalog_path: Path = CATALOG_PATH) -> dict[str, Any]:
    """Resolve a stage id (from catalog) or direct `stages/*.glb` / `models3d/*.glb` path."""
    ref = str(stage_ref or "").strip()
    if not ref:
        raise ActorCatalogError("Stage reference cannot be empty")
    catalog = load_catalog(catalog_path=catalog_path)
    for item in catalog["stages"]:
        if item.get("id") == ref:
            return dict(item)
    if ref.lower().endswith(".glb") and ".." not in ref and ":" not in ref and not ref.startswith(("/", "\\")):
        if ref.startswith(("stages/", "models3d/")):
            return {
                "id": normalize_item_id(Path(ref).stem, fallback="stage"),
                "label": Path(ref).stem,
                "file": ref,
                "origin": "direct-path",
            }
    known = sorted(str(s.get("id")) for s in catalog["stages"])
    raise ActorCatalogError(f"Unknown stage {ref!r}; registered stages: {known}")
