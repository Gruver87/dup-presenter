"""Audio QA v2 — timeline drift / silence / ducking contract checks (free/CPU).

Reads existing Media QA JSON + optional deck_resolved. Does not re-measure LUFS
(that stays in media_qa). Adds reason codes for plan/fact drift.

Usage:
    python scripts/audio_qa_v2.py out/slug_qa.json --resolved src/generated/deck_resolved.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

SCHEMA = "dup-presenter.audio_qa.v2"
DRIFT_SOFT_SEC = 1.2
DRIFT_HARD_SEC = 3.0


def analyze_audio_v2(
    qa: dict[str, Any],
    *,
    resolved: dict[str, Any] | None = None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    audio = qa.get("audio") or {}
    dur = float(qa.get("duration_sec") or 0.0)

    max_sil = float(audio.get("max_interior_silence_sec") or 0.0)
    checks.append(
        {
            "code": "AQ_INTERIOR_SILENCE",
            "ok": max_sil <= 4.5,
            "severity": "hard" if max_sil > 4.5 else "soft",
            "detail": f"max interior silence {max_sil:.2f}s",
        }
    )

    tp = audio.get("true_peak_dbtp")
    if tp is not None:
        checks.append(
            {
                "code": "AQ_TRUE_PEAK",
                "ok": float(tp) <= -1.0,
                "severity": "hard",
                "detail": f"true peak {tp} dBTP (limit <= -1.0 on finals)",
            }
        )

    if resolved and isinstance(resolved, dict):
        plan = float(resolved.get("total_seconds") or 0.0)
        if plan > 0 and dur > 0:
            drift = abs(dur - plan)
            ok = drift <= DRIFT_HARD_SEC
            checks.append(
                {
                    "code": "AQ_TIMELINE_DRIFT",
                    "ok": ok,
                    "severity": "hard" if drift > DRIFT_HARD_SEC else "soft",
                    "detail": f"mp4 {dur:.2f}s vs plan {plan:.2f}s drift={drift:.2f}s",
                }
            )
        # Ducking contract: if music enabled, expect music key present (not measured duck)
        music = resolved.get("music") or {}
        if music.get("enabled"):
            duck = music.get("duck_db")
            checks.append(
                {
                    "code": "AQ_DUCK_CONTRACT",
                    "ok": duck is not None,
                    "severity": "soft",
                    "detail": f"music.enabled with duck_db={duck!r}",
                }
            )

    # Mirror Media QA ok into honesty note
    hard = [c for c in checks if not c["ok"] and c["severity"] == "hard"]
    soft = [c for c in checks if not c["ok"] and c["severity"] == "soft"]
    return {
        "schema": SCHEMA,
        "ok": len(hard) == 0 and bool(qa.get("ok", True)),
        "ready": False,
        "media_qa_ok": bool(qa.get("ok")),
        "checks": checks,
        "hard_fails": len(hard),
        "soft_fails": len(soft),
        "reason_codes": [c["code"] for c in hard],
        "warning_codes": [c["code"] for c in soft],
        "note": "Complements media_qa LUFS — timeline/silence/duck contract; not PASS/soak",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("qa_json", type=Path)
    parser.add_argument("--resolved", type=Path, default=None)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    qa = json.loads(args.qa_json.read_text(encoding="utf-8"))
    resolved = None
    if args.resolved and args.resolved.is_file():
        resolved = json.loads(args.resolved.read_text(encoding="utf-8"))
    report = analyze_audio_v2(qa, resolved=resolved)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"audio_qa_v2 ok={report['ok']} hard={report['hard_fails']} soft={report['soft_fails']}")
        for c in report["checks"]:
            if not c["ok"]:
                print(f"  {c['severity'].upper()} {c['code']}: {c['detail']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
