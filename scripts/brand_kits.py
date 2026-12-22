"""Reusable Brand Kits for DUP Presenter decks (fail-closed).

A Brand Kit lives at ``config/brands/<id>.json`` and bundles brand identity defaults:
brand header label, visual theme, aspect ratio, caption style, voice defaults (global or
per language), transition/SFX/music defaults, and optional ``outro_3d`` URL/tagline.

Backwards-compatibility invariant:
  - Deck key ``brand`` (string label rendered on slides, e.g. ``"DUP LABS"``) is unchanged.
  - Deck key ``brand_kit`` selects a reusable profile ID from ``config/brands/<id>.json``.
  - ``apply_brand_kit(..., override_existing=False)`` never clobbers explicit deck fields.
  - Unknown kit IDs, invalid IDs (path traversal), or malformed kit JSON fail closed.
"""

from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from theme_catalog import THEME_IDS  # noqa: E402

BRANDS_DIR = ROOT / "config" / "brands"
BRAND_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,48}$")
ALLOWED_ASPECTS = frozenset({"16:9", "9:16", "1:1"})
ALLOWED_CAPTION_STYLES = frozenset({"box", "karaoke", "bold", "minimal", "highlight"})
ALLOWED_TRANSITIONS = frozenset(
    {"none", "fade", "slide", "wipe", "zoom", "whip-pan", "light-leak", "zoom-blur", "flash-cut", "glitch-cut"}
)
ALLOWED_KIT_KEYS = frozenset(
    {
        "id",
        "name",
        "description",
        "brand",
        "theme",
        "aspect",
        "caption_style",
        "burn_captions",
        "voice",
        "transition",
        "sfx",
        "music",
        "outro_defaults",
        "enforce",
    }
)


class BrandKitError(ValueError):
    """Raised when a brand kit ID is invalid/unknown or its JSON fails schema checks."""


def _validate_kit_id(kit_id: str) -> str:
    if not isinstance(kit_id, str) or not BRAND_ID_RE.match(kit_id.strip()):
        raise BrandKitError(
            f"Invalid brand_kit id {kit_id!r}; must match {BRAND_ID_RE.pattern}"
        )
    return kit_id.strip()


def validate_brand_kit(data: Any, *, expected_id: str | None = None) -> dict[str, Any]:
    """Validate a parsed brand kit dictionary fail-closed and return a normalized copy."""
    if not isinstance(data, dict):
        raise BrandKitError("Brand kit must be a JSON object")
    unknown = set(data.keys()) - ALLOWED_KIT_KEYS
    if unknown:
        raise BrandKitError(f"Unknown brand kit keys: {sorted(unknown)}")

    kit_id = _validate_kit_id(str(data.get("id", "")))
    if expected_id is not None and kit_id != expected_id:
        raise BrandKitError(f"Brand kit id {kit_id!r} does not match filename stem {expected_id!r}")

    name = str(data.get("name") or "").strip()
    if not name:
        raise BrandKitError(f"Brand kit {kit_id!r}: 'name' must be a non-empty string")

    if "theme" in data and data["theme"] not in THEME_IDS:
        raise BrandKitError(
            f"Brand kit {kit_id!r}: unsupported theme {data['theme']!r}; allowed: {sorted(THEME_IDS)}"
        )
    if "aspect" in data and data["aspect"] not in ALLOWED_ASPECTS:
        raise BrandKitError(
            f"Brand kit {kit_id!r}: unsupported aspect {data['aspect']!r}; allowed: {sorted(ALLOWED_ASPECTS)}"
        )
    if "caption_style" in data and data["caption_style"] not in ALLOWED_CAPTION_STYLES:
        raise BrandKitError(
            f"Brand kit {kit_id!r}: unsupported caption_style {data['caption_style']!r}"
        )
    if "burn_captions" in data and not isinstance(data["burn_captions"], bool):
        raise BrandKitError(f"Brand kit {kit_id!r}: burn_captions must be boolean")
    if "enforce" in data and not isinstance(data["enforce"], bool):
        raise BrandKitError(f"Brand kit {kit_id!r}: enforce must be boolean")

    if "transition" in data:
        tr = data["transition"]
        if not isinstance(tr, dict):
            raise BrandKitError(f"Brand kit {kit_id!r}: transition must be an object")
        style = str(tr.get("style", "fade"))
        if style not in ALLOWED_TRANSITIONS:
            raise BrandKitError(f"Brand kit {kit_id!r}: unsupported transition.style {style!r}")
        if "frames" in tr:
            fr = int(tr["frames"])
            if style != "none" and not (6 <= fr <= 24):
                raise BrandKitError(f"Brand kit {kit_id!r}: transition.frames must be in [6, 24], got {fr}")

    if "sfx" in data:
        sfx = data["sfx"]
        if not isinstance(sfx, dict):
            raise BrandKitError(f"Brand kit {kit_id!r}: sfx must be an object")
        if "volume" in sfx and not (0.0 <= float(sfx["volume"]) <= 0.5):
            raise BrandKitError(f"Brand kit {kit_id!r}: sfx.volume must be in [0, 0.5]")

    if "music" in data:
        music = data["music"]
        if not isinstance(music, dict):
            raise BrandKitError(f"Brand kit {kit_id!r}: music must be an object")
        if "volume" in music and not (0.0 < float(music["volume"]) <= 0.3):
            raise BrandKitError(f"Brand kit {kit_id!r}: music.volume must be in (0, 0.3]")
        if "duck_db" in music and not (-24.0 <= float(music["duck_db"]) <= 0.0):
            raise BrandKitError(f"Brand kit {kit_id!r}: music.duck_db must be in [-24, 0]")

    if "voice" in data and not isinstance(data["voice"], dict):
        raise BrandKitError(f"Brand kit {kit_id!r}: voice must be an object")

    if "outro_defaults" in data:
        od = data["outro_defaults"]
        if not isinstance(od, dict):
            raise BrandKitError(f"Brand kit {kit_id!r}: outro_defaults must be an object")
        bad_od = set(od.keys()) - {"url", "tagline", "tag"}
        if bad_od:
            raise BrandKitError(f"Brand kit {kit_id!r}: unknown outro_defaults keys: {sorted(bad_od)}")

    return copy.deepcopy(data)


def load_brand_kit(kit_id: str, *, brands_dir: Path | None = None) -> dict[str, Any]:
    """Load and validate a single brand kit by ID (fail-closed)."""
    clean_id = _validate_kit_id(kit_id)
    bdir = Path(brands_dir) if brands_dir is not None else BRANDS_DIR
    path = bdir / f"{clean_id}.json"
    if not path.is_file():
        available = sorted(p.stem for p in bdir.glob("*.json")) if bdir.is_dir() else []
        raise BrandKitError(f"Unknown brand_kit {clean_id!r}; available: {available}")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BrandKitError(f"Cannot parse brand kit {path}: {exc}") from exc
    return validate_brand_kit(raw, expected_id=clean_id)


def list_brand_kits(*, brands_dir: Path | None = None) -> list[dict[str, Any]]:
    """Return all validated brand kits in ``config/brands/`` sorted by ID."""
    bdir = Path(brands_dir) if brands_dir is not None else BRANDS_DIR
    if not bdir.is_dir():
        return []
    kits: list[dict[str, Any]] = []
    for path in sorted(bdir.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        kits.append(validate_brand_kit(raw, expected_id=path.stem))
    return kits


def _select_kit_voice(voice_spec: dict[str, Any], lang: str) -> dict[str, Any]:
    """Support either per-language map ``{'en': {...}, 'ru': {...}}`` or a flat voice dict."""
    if lang in voice_spec and isinstance(voice_spec[lang], dict):
        return copy.deepcopy(voice_spec[lang])
    if "engine" in voice_spec or "speaker" in voice_spec:
        return copy.deepcopy(voice_spec)
    return {}


def apply_brand_kit(
    deck: dict[str, Any],
    kit_id: str,
    *,
    override_existing: bool = False,
    brands_dir: Path | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Apply a Brand Kit to a copy of ``deck``. Returns ``(updated_deck, changes)``.

    When ``override_existing=False`` (default), explicit keys already present in ``deck`` win.
    """
    kit = load_brand_kit(kit_id, brands_dir=brands_dir)
    out = copy.deepcopy(deck)
    changes: list[str] = []

    for scalar_key in ("brand", "theme", "aspect", "caption_style", "burn_captions"):
        if scalar_key not in kit:
            continue
        if override_existing or scalar_key not in out or out[scalar_key] in (None, ""):
            if out.get(scalar_key) != kit[scalar_key]:
                out[scalar_key] = kit[scalar_key]
                changes.append(f"{scalar_key}={kit[scalar_key]!r}")

    for obj_key in ("transition", "sfx", "music"):
        if obj_key not in kit:
            continue
        kit_obj = kit[obj_key]
        existing = out.get(obj_key)
        if not isinstance(existing, dict):
            out[obj_key] = copy.deepcopy(kit_obj)
            changes.append(f"{obj_key} set from kit")
        else:
            merged = copy.deepcopy(existing)
            changed_sub = False
            for k, v in kit_obj.items():
                if override_existing or k not in merged:
                    if merged.get(k) != v:
                        merged[k] = v
                        changed_sub = True
            if changed_sub:
                out[obj_key] = merged
                changes.append(f"{obj_key} updated from kit")

    if "voice" in kit:
        lang = str(out.get("lang") or "en").lower()
        kit_voice = _select_kit_voice(kit["voice"], lang)
        if kit_voice:
            existing_v = out.get("voice")
            if not isinstance(existing_v, dict):
                out["voice"] = kit_voice
                changes.append(f"voice ({lang}) set from kit")
            else:
                merged_v = copy.deepcopy(existing_v)
                changed_v = False
                for k, v in kit_voice.items():
                    if override_existing or k not in merged_v:
                        if merged_v.get(k) != v:
                            merged_v[k] = v
                            changed_v = True
                if changed_v:
                    out["voice"] = merged_v
                    changes.append(f"voice ({lang}) updated from kit")

    if "outro_defaults" in kit and isinstance(out.get("slides"), list):
        od = kit["outro_defaults"]
        for slide in out["slides"]:
            if not isinstance(slide, dict) or slide.get("type") != "outro_3d":
                continue
            for k, v in od.items():
                if override_existing or not slide.get(k):
                    if slide.get(k) != v:
                        slide[k] = v
                        changes.append(f"slide {slide.get('id', '?')}.{k} set from kit")

    out["brand_kit"] = kit["id"]
    if kit.get("enforce") is True:
        out["brand_kit_enforce"] = True
    return out, changes


def assert_brand_kit_enforced(
    deck: dict[str, Any],
    *,
    brands_dir: Path | None = None,
) -> list[str]:
    """When kit ``enforce=true`` (or deck ``brand_kit_enforce``), refuse scalar drift.

    Returns a list of violation strings (empty = ok). Callers that need fail-closed
    should raise ``BrandKitError`` if the list is non-empty.
    """
    kit_id = deck.get("brand_kit")
    if kit_id is None or not str(kit_id).strip():
        return []
    kit = load_brand_kit(str(kit_id).strip(), brands_dir=brands_dir)
    enforce = bool(kit.get("enforce")) or bool(deck.get("brand_kit_enforce"))
    if not enforce:
        return []
    violations: list[str] = []
    for scalar_key in ("brand", "theme", "aspect", "caption_style", "burn_captions"):
        if scalar_key not in kit:
            continue
        if deck.get(scalar_key) != kit[scalar_key]:
            violations.append(
                f"{scalar_key}: deck={deck.get(scalar_key)!r} kit={kit[scalar_key]!r}"
            )
    return violations


def enforce_brand_kit_or_raise(
    deck: dict[str, Any],
    *,
    brands_dir: Path | None = None,
) -> None:
    """Fail-closed gate used by ``validate_deck`` / doctor when enforce is on."""
    bad = assert_brand_kit_enforced(deck, brands_dir=brands_dir)
    if bad:
        raise BrandKitError(
            "brand_kit enforce lock: deck diverges from kit — "
            + "; ".join(bad)
            + ". Re-apply with override_existing=true or set enforce=false on the kit."
        )
