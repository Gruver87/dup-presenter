"""Export machine-readable deck JSON Schema v1 from live catalog constants.

Does not replace fail-closed ``validate_deck`` — schema is for LLM constrained
decoding, docs, and external authors. Unknown fields may still fail at build time.

Usage:
    python scripts/export_deck_schema.py
    python scripts/export_deck_schema.py --check   # exit 1 if schemas/deck.v1.schema.json drifted
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from build_deck import ALLOWED_TYPES  # noqa: E402
from director_presets import DIRECTOR_PRESETS  # noqa: E402
from theme_catalog import THEME_IDS  # noqa: E402

OUT = ROOT / "schemas" / "deck.v1.schema.json"
SCHEMA_ID = "https://github.com/Gruver87/dup-presenter/schemas/deck.v1.schema.json"


def build_schema() -> dict:
    types = sorted(ALLOWED_TYPES)
    themes = list(THEME_IDS)
    presets = sorted(DIRECTOR_PRESETS.keys())
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": SCHEMA_ID,
        "title": "DUP Presenter deck v1",
        "description": (
            "Declarative presentation deck. Machine schema mirrors live ALLOWED_TYPES / "
            "THEME_IDS / DIRECTOR_PRESETS. Full fail-closed validation remains in "
            "scripts/build_deck.py validate_deck — this schema is not a substitute."
        ),
        "type": "object",
        "additionalProperties": True,
        "required": ["slug", "lang", "theme", "voice", "slides"],
        "properties": {
            "slug": {
                "type": "string",
                "minLength": 1,
                "pattern": "^[a-z0-9][a-z0-9_-]{0,80}$",
                "description": "Output id → out/<slug>.mp4",
            },
            "lang": {"type": "string", "enum": ["ru", "en"]},
            "theme": {"type": "string", "enum": themes},
            "aspect": {"type": "string", "enum": ["16:9", "9:16"]},
            "brand": {"type": "string"},
            "brand_kit": {"type": "string"},
            "director_preset": {"type": "string", "enum": presets},
            "burn_captions": {"type": "boolean"},
            "caption_style": {
                "type": "string",
                "enum": ["box", "karaoke", "bold", "minimal", "highlight"],
            },
            "transition_style": {
                "type": "string",
                "enum": [
                    "fade",
                    "slide",
                    "wipe",
                    "none",
                    "whip-pan",
                    "light-leak",
                    "zoom-blur",
                    "flash-cut",
                    "glitch-cut",
                ],
            },
            "transition_frames": {"type": "number"},
            "sfx_enabled": {"type": "boolean"},
            "sfx_volume": {"type": "number", "minimum": 0, "maximum": 1},
            "music": {"type": "object"},
            "voice": {
                "type": "object",
                "required": ["engine", "lang", "speaker"],
                "additionalProperties": True,
                "properties": {
                    "engine": {
                        "type": "string",
                        "enum": ["edge_tts", "kokoro_v1", "silero_v5_ru"],
                    },
                    "lang": {"type": "string", "enum": ["ru", "en"]},
                    "speaker": {"type": "string", "minLength": 1},
                    "speaker_b": {"type": "string"},
                    "rate": {"type": "string"},
                    "mode": {"type": "string", "enum": ["single", "podcast"]},
                },
            },
            "slides": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "additionalProperties": True,
                    "required": ["id", "type", "title"],
                    "properties": {
                        "id": {"type": "string", "minLength": 1},
                        "type": {"type": "string", "enum": types},
                        "title": {"type": "string"},
                        "voice_text": {"type": "string"},
                        "tag": {"type": "string"},
                        "subtitle": {"type": "string"},
                        "duration_sec": {"type": "number", "minimum": 0},
                    },
                },
            },
        },
        "x-dup-presenter": {
            "schema_version": "1",
            "allowed_types_count": len(types),
            "themes_count": len(themes),
            "director_presets_count": len(presets),
            "honesty": "Schema export ≠ PASS / soak; validate_deck remains authority",
        },
    }


def write_schema(path: Path = OUT) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = build_schema()
    text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8")
    return path


def check_schema(path: Path = OUT) -> tuple[bool, str]:
    expected = json.dumps(build_schema(), ensure_ascii=False, indent=2) + "\n"
    if not path.is_file():
        return False, f"missing {path}"
    actual = path.read_text(encoding="utf-8")
    if actual != expected:
        return False, f"drift: {path} out of date — re-run export_deck_schema.py"
    return True, "ok"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export or check deck.v1 JSON Schema")
    parser.add_argument("--check", action="store_true", help="Fail if schemas/deck.v1.schema.json drifted")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)
    if args.check:
        ok, msg = check_schema(args.out)
        print(msg)
        return 0 if ok else 1
    path = write_schema(args.out)
    schema = build_schema()
    meta = schema["x-dup-presenter"]
    print(
        f"wrote {path} types={meta['allowed_types_count']} "
        f"themes={meta['themes_count']} presets={meta['director_presets_count']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
