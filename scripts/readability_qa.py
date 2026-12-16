"""Readability QA gates for decks (layout/text — free/CPU, no paid).

Checks (fail-closed when severity=hard under --strict):
  - title / voice_text overflow vs type budgets (chars)
  - glyph coverage (Latin + Cyrillic + digits/punct; rare scripts → soft/hard)
  - theme contrast heuristic (light theme + neon-ish accents warn)
  - safe-area: very long titles that typically clip in Remotion chrome

Usage:
    python scripts/readability_qa.py decks/saas-product-demo.json
    python scripts/readability_qa.py decks/x.json --strict
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "dup-presenter.readability_qa.v1"

# Soft budgets — Remotion layouts clip beyond these (measured against showcase decks).
TITLE_MAX = {
    "default": 80,
    "stat_burst": 24,
    "quote": 220,
    "hero_3d": 90,
    "outro_3d": 80,
}
VOICE_MAX_CHARS = 900  # ~60s narration; soft beyond this
MIN_TITLE_CHARS = 1

# BMP ranges we treat as “covered” by default Inter + local Cyrillic fonts.
# Includes common typographic arrows/minus used in decks (→ −) — not CJK/Arabic.
_COVERED = re.compile(
    r"^["
    r"\u0020-\u007E"  # basic Latin + punct
    r"\u00A0-\u00FF"  # Latin-1
    r"\u0400-\u04FF"  # Cyrillic
    r"\u2010-\u2027"  # dashes/quotes
    r"\u2030-\u203A"
    r"\u20AC"  # euro
    r"\u2116"  # numero
    r"\u2190-\u21FF"  # arrows (→ ← …)
    r"\u2212"  # minus sign (−)
    r"\u2260\u2264\u2265"  # ≠ ≤ ≥
    r"\u00B7"  # middle dot
    r"\u2026"  # ellipsis
    r"\u2713\u2717\u2705\u274C"  # check/cross marks sometimes in decks
    r"]+$"
)

LIGHT_THEMES = frozenset({"minimal_light", "paper_warm", "corporate_blue"})


class ReadabilityQAError(ValueError):
    """Fail-closed readability error."""


def _check(
    checks: list[dict[str, Any]],
    code: str,
    ok: bool,
    detail: str,
    *,
    severity: str = "soft",
) -> None:
    checks.append(
        {
            "code": code,
            "ok": bool(ok),
            "severity": severity,
            "detail": detail,
        }
    )


def analyze_deck(deck: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(deck, dict):
        raise ReadabilityQAError("deck must be an object")
    checks: list[dict[str, Any]] = []
    theme = str(deck.get("theme") or "neon_cyber")
    slides = deck.get("slides") or []
    if not isinstance(slides, list) or not slides:
        _check(checks, "RD_SLIDES_PRESENT", False, "no slides", severity="hard")

    for idx, slide in enumerate(slides if isinstance(slides, list) else []):
        if not isinstance(slide, dict):
            _check(checks, "RD_SLIDE_OBJECT", False, f"slides[{idx}] not object", severity="hard")
            continue
        sid = str(slide.get("id") or f"s{idx}")
        stype = str(slide.get("type") or "default")
        title = str(slide.get("title") or "")
        voice = str(slide.get("voice_text") or "")
        # cinema_stage turns
        if not voice.strip() and stype == "cinema_stage":
            turns = (slide.get("cinema_stage") or {}).get("turns") or []
            voice = " ".join(str(t.get("text") or "") for t in turns if isinstance(t, dict))

        tmax = TITLE_MAX.get(stype, TITLE_MAX["default"])
        if stype == "stat_burst":
            headline = str((slide.get("stat_burst") or {}).get("headline") or title)
            _check(
                checks,
                "RD_STAT_HEADLINE_LEN",
                1 <= len(headline) <= TITLE_MAX["stat_burst"],
                f"{sid}: headline len={len(headline)} budget={TITLE_MAX['stat_burst']}",
                severity="hard",
            )
        else:
            _check(
                checks,
                "RD_TITLE_LEN",
                MIN_TITLE_CHARS <= len(title) <= tmax,
                f"{sid}: title len={len(title)} budget={tmax}",
                severity="hard" if len(title) > tmax else "soft",
            )

        if voice.strip():
            _check(
                checks,
                "RD_VOICE_LEN",
                len(voice) <= VOICE_MAX_CHARS,
                f"{sid}: voice_text len={len(voice)} budget={VOICE_MAX_CHARS}",
                severity="soft",
            )
            bad_glyphs = sorted({ch for ch in voice + title if not _COVERED.match(ch) and not ch.isspace()})
            # Allow common emoji? treat as soft tofu risk
            _check(
                checks,
                "RD_GLYPH_COVERAGE",
                len(bad_glyphs) == 0,
                f"{sid}: uncovered glyphs={bad_glyphs[:8]!r}" if bad_glyphs else f"{sid}: glyphs ok",
                severity="hard" if bad_glyphs else "soft",
            )

        # Safe-area: titles with no spaces that are long often overflow badge chrome
        if title and " " not in title.strip() and len(title) > 28:
            _check(
                checks,
                "RD_SAFE_AREA_TITLE",
                False,
                f"{sid}: long unspaced title may clip chrome",
                severity="soft",
            )

    if theme in LIGHT_THEMES:
        # Heuristic: neon-style pills on light themes often fail contrast
        neonish = 0
        for slide in slides if isinstance(slides, list) else []:
            if not isinstance(slide, dict):
                continue
            for pill in slide.get("pills") or []:
                if not isinstance(pill, dict):
                    continue
                color = str(pill.get("color") or "").lower()
                if any(tok in color for tok in ("#0", "#1", "#00f", "#0ea", "#38b", "#c08")):
                    neonish += 1
        _check(
            checks,
            "RD_THEME_CONTRAST_HINT",
            neonish == 0,
            f"light theme {theme!r} with {neonish} dark/neon pills — verify contrast on stills",
            severity="soft",
        )

    hard = [c for c in checks if not c["ok"] and c["severity"] == "hard"]
    soft = [c for c in checks if not c["ok"] and c["severity"] == "soft"]
    return {
        "schema": SCHEMA,
        "ok": len(hard) == 0,
        "ready": False,
        "slug": deck.get("slug"),
        "theme": theme,
        "checks": checks,
        "hard_fails": len(hard),
        "soft_fails": len(soft),
        "reason_codes": [c["code"] for c in hard],
        "warning_codes": [c["code"] for c in soft],
        "note": "Readability QA is layout/text heuristic — not Media QA, not PASS/soak",
    }


def analyze_deck_file(path: Path) -> dict[str, Any]:
    try:
        deck = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ReadabilityQAError(f"cannot read deck: {exc}") from exc
    report = analyze_deck(deck)
    report["deck_path"] = str(path)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Readability QA for Presenter decks")
    parser.add_argument("deck", type=Path)
    parser.add_argument("--strict", action="store_true", help="Exit 1 on soft fails too")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        report = analyze_deck_file(args.deck)
    except ReadabilityQAError as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"readability_qa ok={report['ok']} hard={report['hard_fails']} "
            f"soft={report['soft_fails']} slug={report.get('slug')}"
        )
        for c in report["checks"]:
            if not c["ok"]:
                print(f"  {c['severity'].upper()} {c['code']}: {c['detail']}")
    if not report["ok"]:
        return 1
    if args.strict and report["soft_fails"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
