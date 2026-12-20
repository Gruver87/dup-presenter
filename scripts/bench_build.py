#!/usr/bin/env python3
"""Reproducible build benchmark for dup-presenter.

Runs `scripts/build_deck.py --render` on a real deck, measures wall-clock duration,
collects host metadata (Python, CPU count, hw_accel) and reads the Media QA
report written by this run (an older report on disk is refused as stale).
Writes a JSON summary to `work/bench/`.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# File mtimes come from a coarser clock than time.time() (NTFS: ~16 ms tick).
MTIME_SLACK_SEC = 2.0


def run_benchmark(
    deck: Path,
    *,
    draft: bool = True,
    hw_accel: str = "auto",
    concurrency: str = "auto",
    offline_only: bool = True,
    out_dir: Path | None = None,
) -> dict:
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "build_deck.py"),
        str(deck),
        "--render",
        "--hw-accel",
        hw_accel,
        "--concurrency",
        str(concurrency),
    ]
    if draft:
        cmd.append("--draft")
    if offline_only:
        cmd.append("--offline-only")

    started_wall = time.time()
    t0 = time.perf_counter()
    proc = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, encoding="utf-8", errors="replace")
    elapsed = round(time.perf_counter() - t0, 3)

    slug = deck.stem
    qa_path = ROOT / "out" / (f"{slug}_draft_qa.json" if draft else f"{slug}_qa.json")
    qa_summary: dict | None = None
    qa_error = ""
    if not qa_path.is_file():
        qa_error = f"no Media QA report at {qa_path.name}"
    elif qa_path.stat().st_mtime < started_wall - MTIME_SLACK_SEC:
        qa_error = f"{qa_path.name} predates this run (stale report from an earlier build)"
    else:
        try:
            qa = json.loads(qa_path.read_text(encoding="utf-8"))
            qa_summary = {
                "ok": qa.get("ok"),
                "hard_fails": qa.get("hard_fails"),
                "duration_sec": qa.get("duration_sec"),
                "bytes": qa.get("bytes"),
                "integrated_lufs": (qa.get("audio") or {}).get("integrated_lufs"),
            }
        except (OSError, json.JSONDecodeError) as exc:
            qa_error = f"Media QA report unreadable: {type(exc).__name__}"

    report = {
        "schema": "dup-presenter.bench.v1",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "deck": str(deck),
        "slug": slug,
        "draft": draft,
        "hw_accel": hw_accel,
        "concurrency": str(concurrency),
        "offline_only": offline_only,
        "returncode": proc.returncode,
        "elapsed_sec": elapsed,
        "host": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": os.cpu_count(),
        },
        "qa": qa_summary,
        "qa_error": qa_error,
        "ok": proc.returncode == 0 and qa_summary is not None and qa_summary.get("ok") is True,
    }
    if proc.returncode != 0:
        report["stderr_tail"] = proc.stderr[-2000:]

    target_dir = out_dir or (ROOT / "work" / "bench")
    target_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_file = target_dir / f"{slug}_{'draft' if draft else 'master'}_{ts}.json"
    out_file.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["report_path"] = str(out_file)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark build_deck.py on a deck.")
    parser.add_argument("deck", nargs="?", default="decks/cinema-stage-mage.json", help="Path to deck JSON")
    parser.add_argument("--master", action="store_true", help="Benchmark full master instead of --draft")
    parser.add_argument("--hw-accel", default="auto", choices=["auto", "qsv", "cpu"])
    parser.add_argument("--concurrency", default="auto")
    parser.add_argument("--online", action="store_true", help="Do not pass --offline-only")
    args = parser.parse_args(argv)

    deck_path = Path(args.deck)
    if not deck_path.is_absolute():
        deck_path = ROOT / deck_path
    if not deck_path.is_file():
        print(f"[bench] deck not found: {deck_path}", file=sys.stderr)
        return 2

    report = run_benchmark(
        deck_path,
        draft=not args.master,
        hw_accel=args.hw_accel,
        concurrency=args.concurrency,
        offline_only=not args.online,
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
