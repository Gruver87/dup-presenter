"""Render six ElevenLabs RU/EN cinema decks. No Grok Imagine.

Requires: ELEVENLABS_API_KEY, egress APPROVE api.elevenlabs.io, plates on disk.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DECKS = [
    "decks/dup-labs-nine-lenses-eleven-ru.json",
    "decks/dup-labs-nine-lenses-eleven-en.json",
    "decks/dup-silicon-skeleton-cinema-eleven-ru.json",
    "decks/dup-silicon-skeleton-cinema-eleven-en.json",
    "decks/dup-labs-shadow-ring-eleven-ru.json",
    "decks/dup-labs-shadow-ring-eleven-en.json",
]

# Skip decks whose master MP4 already exists (resume after partial batch).
SKIP_IF_MP4 = True


def load_dotenv() -> None:
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    for line in env_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


def main() -> int:
    load_dotenv()
    os.environ.setdefault("DUP_ELEVENLABS_MODEL", "eleven_multilingual_v2")
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    if not (os.environ.get("ELEVENLABS_API_KEY") or "").strip():
        print("ELEVENLABS_API_KEY missing", file=sys.stderr)
        return 2
    log = ROOT / "out" / "eleven_cinema_batch.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w", encoding="utf-8") as fh:
        fh.write("")
    for rel in DECKS:
        deck = ROOT / rel
        if not deck.is_file():
            print(f"missing {rel}", file=sys.stderr)
            return 1
        slug = deck.stem
        out_mp4 = ROOT / "out" / f"{slug}.mp4"
        if SKIP_IF_MP4 and out_mp4.is_file() and out_mp4.stat().st_size > 1_000_000:
            print(f"SKIP {rel} (exists {out_mp4.name})", flush=True)
            continue
        time.sleep(5)  # cool-down between decks — reduces ElevenLabs burst 403
        cmd = [sys.executable, str(ROOT / "scripts" / "build_deck.py"), str(deck), "--render", "--overwrite"]
        print("====", rel, flush=True)
        ok = False
        for attempt in range(1, 4):
            with log.open("a", encoding="utf-8") as fh:
                fh.write(f"\n==== {rel} attempt={attempt} ====\n")
                proc = subprocess.run(cmd, cwd=str(ROOT), env=os.environ.copy(), stdout=fh, stderr=subprocess.STDOUT)
            if proc.returncode == 0:
                ok = True
                break
            print(f"retry {rel} attempt={attempt} exit={proc.returncode}", flush=True)
            time.sleep(8 * attempt)
        if not ok:
            print(f"FAILED {rel}", file=sys.stderr)
            return 1
        print(f"OK {rel}", flush=True)
    print("BATCH OK", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
