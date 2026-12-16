"""Structural lint for decks/*.json corpus (no TTS/render).

Fail-closed on: broken JSON, missing required top-level fields, unknown theme,
unknown slide type, unknown director_preset. Soft warnings: empty voice_text,
types/themes never used in corpus.

Usage:
    python scripts/corpus_lint.py
    python scripts/corpus_lint.py --json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from build_deck import ALLOWED_TYPES  # noqa: E402
from director_presets import DIRECTOR_PRESETS  # noqa: E402
from theme_catalog import THEME_IDS  # noqa: E402

DECKS_DIR = ROOT / "decks"
# slug/voice/slides hard-required. lang/theme may be omitted (build_deck defaults
# theme→neon_cyber; lang inferred from voice) — soft warn only.
REQUIRED_HARD = ("slug", "voice", "slides")


def lint_deck(path: Path) -> dict[str, Any]:
    hard: list[str] = []
    soft: list[str] = []
    types_used: set[str] = set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        return {
            "file": path.name,
            "ok": False,
            "hard": [f"json: {exc}"],
            "soft": [],
            "types": [],
            "theme": None,
            "preset": None,
        }
    if not isinstance(data, dict):
        hard.append("root must be object")
        data = {}
    for key in REQUIRED_HARD:
        if key not in data:
            hard.append(f"missing top-level {key!r}")
    theme = data.get("theme")
    if theme is None:
        soft.append("missing theme (build_deck defaults to neon_cyber)")
    elif theme not in THEME_IDS:
        hard.append(f"unknown theme {theme!r}")
    preset = data.get("director_preset")
    if preset is not None and preset not in DIRECTOR_PRESETS:
        hard.append(f"unknown director_preset {preset!r}")
    lang = data.get("lang")
    if lang is None:
        soft.append("missing lang (inferred from voice at build)")
    elif lang not in ("ru", "en"):
        hard.append(f"lang must be ru|en, got {lang!r}")
    slides = data.get("slides")
    if slides is not None and not isinstance(slides, list):
        hard.append("slides must be array")
        slides = []
    if isinstance(slides, list) and len(slides) == 0:
        hard.append("slides empty")
    for idx, slide in enumerate(slides or []):
        if not isinstance(slide, dict):
            hard.append(f"slides[{idx}] not object")
            continue
        st = slide.get("type")
        if not st:
            hard.append(f"slides[{idx}] missing type")
        elif st not in ALLOWED_TYPES:
            hard.append(f"slides[{idx}] unknown type {st!r}")
        else:
            types_used.add(str(st))
        if not slide.get("id"):
            hard.append(f"slides[{idx}] missing id")
        if not slide.get("title"):
            soft.append(f"slides[{idx}] missing title")
        vt = slide.get("voice_text")
        has_ssml = bool(str(slide.get("voice_ssml") or "").strip())
        has_turns = st == "cinema_stage" and bool((slide.get("cinema_stage") or {}).get("turns"))
        if (vt is None or (isinstance(vt, str) and not vt.strip())) and not has_ssml and not has_turns:
            soft.append(f"slides[{idx}] empty voice_text")
    return {
        "file": path.name,
        "ok": len(hard) == 0,
        "hard": hard,
        "soft": soft,
        "types": sorted(types_used),
        "theme": theme if isinstance(theme, str) else None,
        "preset": preset if isinstance(preset, str) else None,
        "slug": data.get("slug") if isinstance(data.get("slug"), str) else None,
        "slide_count": len(slides or []),
    }


def lint_corpus(decks_dir: Path = DECKS_DIR, *, strict: bool = False) -> dict[str, Any]:
    files = sorted(decks_dir.glob("*.json"))
    results = [lint_deck(p) for p in files]
    used_types: set[str] = set()
    used_themes: set[str] = set()
    used_presets: set[str] = set()
    corpus_hard: list[str] = []
    for r in results:
        used_types.update(r.get("types") or [])
        if r.get("theme"):
            used_themes.add(str(r["theme"]))
        if r.get("preset"):
            used_presets.add(str(r["preset"]))
        if strict:
            # Promote missing lang/theme soft → hard under --strict
            for s in list(r.get("soft") or []):
                if "missing lang" in s or "missing theme" in s:
                    r["hard"].append(s)
                    r["soft"].remove(s)
                    r["ok"] = False
    themes_unused = sorted(set(THEME_IDS) - used_themes)
    if strict and themes_unused:
        corpus_hard.append(f"themes_unused under --strict: {themes_unused}")
    hard_files = [r for r in results if not r["ok"]]
    ok = len(hard_files) == 0 and len(corpus_hard) == 0
    return {
        "schema": "dup-presenter.corpus_lint.v1",
        "ok": ok,
        "strict": strict,
        "decks": len(results),
        "hard_fail_files": len(hard_files),
        "soft_warning_files": sum(1 for r in results if r["soft"]),
        "corpus_hard": corpus_hard,
        "coverage": {
            "types_used": sorted(used_types),
            "types_missing": sorted(set(ALLOWED_TYPES) - used_types),
            "themes_used": sorted(used_themes),
            "themes_unused": themes_unused,
            "presets_used": sorted(used_presets),
            "presets_unused": sorted(set(DIRECTOR_PRESETS) - used_presets),
        },
        "results": results,
        "note": "Structural lint only — not validate_deck, not Media QA, not PASS/soak",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lint decks/*.json corpus structurally")
    parser.add_argument("--json", action="store_true", help="Print full JSON report")
    parser.add_argument("--strict", action="store_true", help="Require lang/theme on all decks + 13/13 theme coverage")
    parser.add_argument("--decks", type=Path, default=DECKS_DIR)
    args = parser.parse_args(argv)
    report = lint_corpus(args.decks, strict=args.strict)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        cov = report["coverage"]
        print(
            f"corpus_lint ok={report['ok']} decks={report['decks']} "
            f"hard_fail_files={report['hard_fail_files']} "
            f"types_missing={len(cov['types_missing'])} "
            f"themes_unused={len(cov['themes_unused'])}"
        )
        for h in report.get("corpus_hard") or []:
            print(f"  HARD {h}")
        for r in report["results"]:
            if not r["ok"]:
                print(f"  FAIL {r['file']}: {'; '.join(r['hard'])}")
        if cov["types_missing"]:
            print(f"  uncovered types: {', '.join(cov['types_missing'])}")
        if cov["themes_unused"]:
            print(f"  unused themes: {', '.join(cov['themes_unused'])}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
