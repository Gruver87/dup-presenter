"""Deterministic director archetypes for draft generation and the local studio wizard."""

from __future__ import annotations

import copy
import re
from typing import Any

from director_presets import apply_director_preset


ARCHETYPES: dict[str, dict[str, Any]] = {
    "shorts_hook": {
        "label_ru": "Хук для Shorts",
        "preset": "fast_shorts",
        "genre": "short_60s",
        "rate": "104%",
        "max_phrase_words": 9,
        "transition_frames": 9,
        "templates": ("broll_cinematic", "timeline", "stat_burst", "kpi", "quote"),
    },
    "analytical_doc": {
        "label_ru": "Аналитический документальный",
        "preset": "documentary",
        "genre": "tech_explainer",
        "rate": "94%",
        "max_phrase_words": 15,
        "transition_frames": 20,
        "templates": ("broll_cinematic", "timeline", "quote", "kpi", "broll_cinematic"),
    },
    "product_keynote": {
        "label_ru": "Продуктовый keynote",
        "preset": "saas_product",
        "genre": "investor_pitch",
        "rate": "98%",
        "max_phrase_words": 13,
        "transition_frames": 15,
        "templates": ("stat_burst", "timeline", "broll_cinematic", "kpi", "quote"),
    },
    "storytelling": {
        "label_ru": "История с кульминацией",
        "preset": "cinema_cosmos",
        "genre": "case_study",
        "rate": "96%",
        "max_phrase_words": 12,
        "transition_frames": 13,
        "templates": ("broll_cinematic", "timeline", "stat_burst", "quote", "broll_cinematic"),
    },
}

CAMERA_VARIANTS = ("center_push", "left_orbit", "right_orbit", "low_drift")
_DENSE_TYPES = frozenset({"timeline", "kpi"})


class DirectorEngineError(ValueError):
    """Invalid director selection or malformed draft input."""


def _short_phrases(text: str, max_words: int) -> str:
    """Insert natural pause punctuation at clause-sized boundaries without dropping words."""
    source = re.sub(r"\s+", " ", str(text or "")).strip()
    words = source.split(" ")
    if len(words) <= max_words:
        return source
    out: list[str] = []
    sentence_words = 0
    for word in words:
        out.append(word)
        sentence_words += 1
        if sentence_words >= max_words and word[-1:] not in ".!?;:,":
            out[-1] = word + ","
            sentence_words = 0
        elif word[-1:] in ".!?":
            sentence_words = 0
    return " ".join(out)


def direct_idea(
    idea: dict[str, Any],
    archetype: str,
    *,
    aspect: str | None = None,
) -> dict[str, Any]:
    """Apply a validated archetype and enforce template/camera/cadence diversity."""
    if archetype not in ARCHETYPES:
        raise DirectorEngineError(f"Unknown director archetype {archetype!r}; allowed: {', '.join(ARCHETYPES)}")
    if not isinstance(idea, dict) or not isinstance(idea.get("slides"), list) or len(idea["slides"]) < 3:
        raise DirectorEngineError("idea must contain at least three slides")
    spec = ARCHETYPES[archetype]
    out = copy.deepcopy(idea)
    slides = out["slides"]
    middle = slides[1:-1]
    prev_template = "hero_3d"
    prev_camera = "center_push"
    dense_previous: bool | None = None
    for index, slide in enumerate(middle):
        if not isinstance(slide, dict):
            raise DirectorEngineError(f"slide {index + 2} must be an object")
        template = spec["templates"][index % len(spec["templates"])]
        if template == prev_template:
            template = next(t for t in spec["templates"] if t != prev_template)
        is_dense = template in _DENSE_TYPES
        if dense_previous is not None and is_dense == dense_previous:
            replacement = next(
                (t for t in spec["templates"] if t != prev_template and (t in _DENSE_TYPES) != dense_previous),
                None,
            )
            if replacement:
                template = replacement
                is_dense = template in _DENSE_TYPES
        slide["type"] = template
        slide["template_id"] = template
        slide["camera_variant"] = CAMERA_VARIANTS[index % len(CAMERA_VARIANTS)]
        if slide["camera_variant"] == prev_camera:
            slide["camera_variant"] = CAMERA_VARIANTS[(index + 1) % len(CAMERA_VARIANTS)]
        slide["voice_text"] = _short_phrases(slide.get("voice_text", ""), int(spec["max_phrase_words"]))
        if template == "timeline" and not (slide.get("steps") or slide.get("bullets")):
            slide["steps"] = [
                {"title": str(slide.get("title") or "Основная мысль"), "desc": str(slide.get("subtitle") or "")[:140] or "Ключевой тезис"},
                {"title": "Пояснение", "desc": str(slide.get("voice_text") or "")[:180]},
            ]
        if template == "stat_burst":
            slide["stat_burst"] = {
                "headline": str(slide.get("title") or "Идея")[:28],
                "caption": str(slide.get("subtitle") or slide.get("voice_text") or "")[:140],
            }
        if template == "broll_cinematic":
            slide["broll"] = {"badge": str(slide.get("tag") or "КАДР"), "caption": str(slide.get("subtitle") or "")[:140]}
        prev_template = template
        prev_camera = slide["camera_variant"]
        dense_previous = is_dense

    slides[0]["type"] = "hero_3d"
    slides[0]["template_id"] = "hero_3d"
    slides[0]["camera_variant"] = "center_push"
    slides[-1]["type"] = "outro_3d"
    slides[-1]["template_id"] = "outro_3d"
    last_camera = "low_drift"
    if len(slides) > 1 and slides[-2].get("camera_variant") == last_camera:
        last_camera = next(c for c in CAMERA_VARIANTS if c != slides[-2].get("camera_variant"))
    slides[-1]["camera_variant"] = last_camera
    out["director_archetype"] = archetype
    out["director_preset"] = spec["preset"]
    out["genre"] = spec["genre"]
    out["recommended_preset"] = spec["preset"]
    out["voice_rate"] = spec["rate"]
    if aspect is not None:
        if aspect not in {"16:9", "9:16", "1:1"}:
            raise DirectorEngineError("aspect must be 16:9, 9:16, or 1:1")
        out["aspect"] = aspect
    return out


def direct_deck(deck: dict[str, Any], archetype: str, *, aspect: str | None = None) -> dict[str, Any]:
    """Apply archetype production settings to a validated deck."""
    if archetype not in ARCHETYPES:
        raise DirectorEngineError(f"Unknown director archetype {archetype!r}; allowed: {', '.join(ARCHETYPES)}")
    out = copy.deepcopy(deck)
    if aspect is not None:
        if aspect not in {"16:9", "9:16", "1:1"}:
            raise DirectorEngineError("aspect must be 16:9, 9:16, or 1:1")
        out["aspect"] = aspect
    out = apply_director_preset(out, ARCHETYPES[archetype]["preset"], override_existing=True)
    if aspect is not None:
        from deck_constants import ASPECT_DIMS

        out["aspect"] = aspect
        out["width"], out["height"] = ASPECT_DIMS[aspect]
    out["director_archetype"] = archetype
    # Keep every selected slide's archetype metadata and composition variation in the saved deck.
    for index, slide in enumerate(out.get("slides") or []):
        if not isinstance(slide, dict):
            continue
        slide.setdefault("template_id", str(slide.get("type") or ""))
        slide.setdefault("camera_variant", CAMERA_VARIANTS[index % len(CAMERA_VARIANTS)])
    return out
