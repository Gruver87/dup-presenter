"""Layout QA v2 — geometry/aspect/CPS heuristics on top of readability_qa (free/CPU).

Does not headless-render Remotion. Fail-closed on aspect mismatches and extreme CPS.

Usage:
    python scripts/layout_qa.py decks/saas-product-demo.json
    python scripts/layout_qa.py decks/x.json --strict
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from readability_qa import analyze_deck  # noqa: E402

SCHEMA = "dup-presenter.layout_qa.v1"
# Characters-per-second soft/hard for voice_text vs duration_sec
CPS_SOFT = 18.0
CPS_HARD = 24.0
SAFE_TITLE_RATIO = 0.85  # of TITLE budgets already in readability


def analyze_layout(deck: dict[str, Any]) -> dict[str, Any]:
    base = analyze_deck(deck)
    checks: list[dict[str, Any]] = list(base.get("checks") or [])
    aspect = str(deck.get("aspect") or "16:9")
    if aspect not in ("16:9", "9:16"):
        checks.append(
            {
                "code": "LQ_ASPECT",
                "ok": False,
                "severity": "hard",
                "detail": f"aspect {aspect!r} not in 16:9|9:16",
            }
        )
    preset = deck.get("director_preset")
    if preset == "fast_shorts" and aspect != "9:16":
        checks.append(
            {
                "code": "LQ_PRESET_ASPECT",
                "ok": False,
                "severity": "hard",
                "detail": "fast_shorts expects aspect 9:16",
            }
        )
    if preset == "saas_product" and aspect not in ("16:9", None, ""):
        if aspect != "16:9":
            checks.append(
                {
                    "code": "LQ_PRESET_ASPECT",
                    "ok": False,
                    "severity": "soft",
                    "detail": f"saas_product usually 16:9, got {aspect}",
                }
            )

    for idx, slide in enumerate(deck.get("slides") or []):
        if not isinstance(slide, dict):
            continue
        sid = str(slide.get("id") or f"s{idx}")
        voice = str(slide.get("voice_text") or "").strip()
        dur = slide.get("duration_sec")
        if voice and isinstance(dur, (int, float)) and float(dur) > 0:
            cps = len(voice) / float(dur)
            ok_hard = cps <= CPS_HARD
            ok_soft = cps <= CPS_SOFT
            if not ok_hard:
                checks.append(
                    {
                        "code": "LQ_CPS",
                        "ok": False,
                        "severity": "hard",
                        "detail": f"{sid}: CPS={cps:.1f} > {CPS_HARD} (voice vs duration_sec)",
                    }
                )
            elif not ok_soft:
                checks.append(
                    {
                        "code": "LQ_CPS",
                        "ok": False,
                        "severity": "soft",
                        "detail": f"{sid}: CPS={cps:.1f} > {CPS_SOFT}",
                    }
                )
        # Safe-area: very long titles on 9:16
        title = str(slide.get("title") or "")
        if aspect == "9:16" and len(title) > 48:
            checks.append(
                {
                    "code": "LQ_SAFE_AREA_9X16",
                    "ok": False,
                    "severity": "soft",
                    "detail": f"{sid}: long title on 9:16 may clip ({len(title)} chars)",
                }
            )

    hard = [c for c in checks if not c["ok"] and c["severity"] == "hard"]
    soft = [c for c in checks if not c["ok"] and c["severity"] == "soft"]
    return {
        "schema": SCHEMA,
        "ok": len(hard) == 0,
        "ready": False,
        "slug": deck.get("slug"),
        "aspect": aspect,
        "checks": checks,
        "hard_fails": len(hard),
        "soft_fails": len(soft),
        "reason_codes": [c["code"] for c in hard],
        "warning_codes": [c["code"] for c in soft],
        "readability_ok": base.get("ok"),
        "note": "Heuristic layout QA — not Remotion pixel measure, not PASS/soak",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("deck", type=Path)
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    path = args.deck if args.deck.is_absolute() else ROOT / args.deck
    deck = json.loads(path.read_text(encoding="utf-8"))
    report = analyze_layout(deck)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(
            f"layout_qa ok={report['ok']} hard={report['hard_fails']} "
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
