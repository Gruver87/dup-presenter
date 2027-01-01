"""Run the Simple Wizard's CPU-only, offline draft, storyboard, master, and Media QA path."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def run(slug: str) -> int:
    deck = ROOT / "decks" / f"{slug}.json"
    if not deck.is_file():
        print(f"[wizard] deck not found: {slug}", file=sys.stderr)
        return 2
    stages = (
        ("Озвучка и быстрый черновик", [sys.executable, str(SCRIPTS / "build_deck.py"), str(deck), "--render", "--draft", "--offline-only", "--hw-accel", "cpu"]),
        ("Фиксация просмотренной раскадровки", [sys.executable, str(SCRIPTS / "storyboard_gate.py"), "build", slug]),
        ("Подтверждение раскадровки", [sys.executable, str(SCRIPTS / "storyboard_gate.py"), "approve", slug]),
        ("3D-рендер и финальная проверка Media QA", [sys.executable, str(SCRIPTS / "build_deck.py"), str(deck), "--render", "--require-storyboard", "--offline-only", "--hw-accel", "cpu"]),
    )
    for label, command in stages:
        print(f"[wizard] {label}", flush=True)
        result = subprocess.run(command, cwd=ROOT, check=False)
        if result.returncode:
            print(f"[wizard] остановлено на этапе «{label}» (код {result.returncode})", file=sys.stderr, flush=True)
            return result.returncode
    print(f"[wizard] готово: out/{slug}.mp4", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Simple Wizard CPU-only build")
    parser.add_argument("slug")
    args = parser.parse_args(argv)
    if not (1 <= len(args.slug) <= 63) or not args.slug[0].isalnum() or any(ch not in "abcdefghijklmnopqrstuvwxyz0123456789_-" for ch in args.slug):
        print("[wizard] invalid deck slug", file=sys.stderr)
        return 2
    return run(args.slug)


if __name__ == "__main__":
    raise SystemExit(main())
