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
# Pre-layout gates (chandreshpv SOP proxies — no Remotion pixel measure)
MIN_HOLD_SEC = 1.5
SPARSE_CPS = 4.0
SPARSE_MIN_DUR = 6.0
MIN_TITLE_VIDEO = 3
MAX_COMPARE_POINTS = 5
TITLE_TYPES = frozenset(
    {
        "hero_3d",
        "stat_burst",
        "quote",
        "versus_split",
        "before_after",
        "device_showcase",
        "kpi",
        "outro_3d",
    }
)


def _point_lists(slide: dict[str, Any]) -> list[list[Any]]:
    """Extract compare-style bullet lists from known slide payloads."""
    stype = str(slide.get("type") or "")
    out: list[list[Any]] = []
    if stype == "before_after":
        ba = slide.get("before_after") or {}
        if isinstance(ba, dict):
            for key in ("before_points", "after_points"):
                pts = ba.get(key)
                if isinstance(pts, list):
                    out.append(pts)
    elif stype == "versus_split":
        vs = slide.get("versus") or {}
        if isinstance(vs, dict):
            for side in ("left", "right"):
                block = vs.get(side) or {}
                if isinstance(block, dict) and isinstance(block.get("points"), list):
                    out.append(block["points"])
    return out


def analyze_layout(deck: dict[str, Any]) -> dict[str, Any]:
    base = analyze_deck(deck)
    checks: list[dict[str, Any]] = list(base.get("checks") or [])
    aspect = str(deck.get("aspect") or "16:9")
    if aspect not in ("16:9", "9:16", "1:1"):
        checks.append(
            {
                "code": "LQ_ASPECT",
                "ok": False,
                "severity": "hard",
                "detail": f"aspect {aspect!r} not in 16:9|9:16|1:1",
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
        stype = str(slide.get("type") or "")
        voice = str(slide.get("voice_text") or "").strip()
        dur = slide.get("duration_sec")
        dur_f: float | None = None
        if isinstance(dur, (int, float)) and float(dur) > 0:
            dur_f = float(dur)
        if voice and dur_f is not None:
            cps = len(voice) / dur_f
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
            # Dead space / sparse hold: long duration + thin VO
            if dur_f >= SPARSE_MIN_DUR and cps < SPARSE_CPS:
                checks.append(
                    {
                        "code": "LQ_SPARSE_HOLD",
                        "ok": False,
                        "severity": "soft",
                        "detail": (
                            f"{sid}: sparse hold CPS={cps:.1f} over {dur_f:.1f}s "
                            f"(< {SPARSE_CPS} on ≥{SPARSE_MIN_DUR}s)"
                        ),
                    }
                )
        # Hold frames: flash cuts
        if dur_f is not None and dur_f < MIN_HOLD_SEC:
            checks.append(
                {
                    "code": "LQ_HOLD_SHORT",
                    "ok": False,
                    "severity": "soft",
                    "detail": f"{sid}: duration_sec={dur_f:.2f} < {MIN_HOLD_SEC}s hold",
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
        # Min title size proxy for video (font px unknown in deck JSON)
        display = title
        if stype == "stat_burst":
            display = str((slide.get("stat_burst") or {}).get("headline") or title)
        if stype in TITLE_TYPES and 0 < len(display.strip()) < MIN_TITLE_VIDEO:
            checks.append(
                {
                    "code": "LQ_TITLE_MIN",
                    "ok": False,
                    "severity": "soft",
                    "detail": (
                        f"{sid}: display title/headline len={len(display.strip())} "
                        f"< {MIN_TITLE_VIDEO} (video min-size proxy)"
                    ),
                }
            )
        # Compare density
        for pts in _point_lists(slide):
            if len(pts) > MAX_COMPARE_POINTS:
                checks.append(
                    {
                        "code": "LQ_POINT_DENSITY",
                        "ok": False,
                        "severity": "soft",
                        "detail": (
                            f"{sid}: {len(pts)} points > {MAX_COMPARE_POINTS} "
                            "(overcrowds compare layout)"
                        ),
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
        "note": "Heuristic layout QA — not Remotion pixel measure",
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
