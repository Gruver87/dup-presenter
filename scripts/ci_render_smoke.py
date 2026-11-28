"""Fail-closed 1-frame Remotion render smoke test (for CI and local verification).

Builds a minimal in-memory 1-slide resolved deck with 1-second silent WAVs, invokes
`scripts/remotion_runner.mjs` via `inputProps` (verifying Rspack bundling, bundled
Inter/JetBrains Mono fonts, DeckProvider, Hero3DSlide, captions, and Chromium render),
and checks that the resulting PNG is 1920x1080 and non-blank. Also fails if the runner leaves a
`remotion-webpack-bundle-*` directory behind in the OS temp dir (each one is a full copy of `public/`).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def _write_silent_wav(path: Path, sec: float = 1.0, sr: int = 48000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(b"\x00\x00" * int(sec * sr))


def _bundle_dirs() -> set[str]:
    tmp = Path(tempfile.gettempdir())
    return {p.name for p in tmp.glob("remotion-webpack-bundle-*") if p.is_dir()}


def main() -> int:
    voice_dir = ROOT / "public" / "voice"
    jobs_dir = ROOT / "work" / "jobs"
    jobs_dir.mkdir(parents=True, exist_ok=True)

    s1_wav = voice_dir / "ci_smoke_s1.wav"
    bg_wav = voice_dir / "ci_smoke_bg.wav"
    props_path = jobs_dir / "ci_smoke_resolved.json"
    job_path = jobs_dir / "ci_smoke_job.json"
    out_png = jobs_dir / "ci_smoke_s1.png"

    try:
        _write_silent_wav(s1_wav, 2.0)
        _write_silent_wav(bg_wav, 3.0)
        resolved = {
            "slug": "ci-smoke",
            "title": "CI Smoke",
            "brand": "DUP Presenter",
            "lang": "en",
            "theme": "quantum_ledger",
            "aspect": "16:9",
            "fps": 30,
            "width": 1920,
            "height": 1080,
            "transition_style": "none",
            "transition_frames": 0,
            "burn_captions": True,
            "caption_style": "karaoke",
            "sfx_enabled": False,
            "total_frames": 60,
            "total_seconds": 2.0,
            "ambient_file": "voice/ci_smoke_bg.wav",
            "slides": [
                {
                    "id": "s1",
                    "type": "hero_3d",
                    "num": "01 / 01",
                    "tag": "CI SMOKE",
                    "title": "DUP Presenter Smoke",
                    "subtitle": "Deterministic offline fonts and inputProps",
                    "duration_sec": 2.0,
                    "start_sec": 0.0,
                    "voice_delay_sec": 0.0,
                    "voice_file": "voice/ci_smoke_s1.wav",
                    "speech_windows": [[0.1, 1.8]],
                    "captions": [
                        {
                            "start_sec": 0.0,
                            "end_sec": 2.0,
                            "text": "Smoke test render OK",
                            "words": [
                                {"w": "Smoke", "start": 0.0, "end": 0.5},
                                {"w": "test", "start": 0.5, "end": 1.0},
                                {"w": "render", "start": 1.0, "end": 1.5},
                                {"w": "OK", "start": 1.5, "end": 2.0},
                            ],
                        }
                    ],
                }
            ],
        }
        props_path.write_text(json.dumps(resolved, indent=2), encoding="utf-8")
        gl = os.environ.get("DUP_REMOTION_GL", "").strip() or ("swangle" if sys.platform.startswith("linux") else "angle")
        job = {
            "mode": "stills",
            "compositionId": "DupPresenter",
            "propsFile": str(props_path),
            "gl": gl,
            "stills": [{"frame": 30, "output": str(out_png)}],
        }
        job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

        bundles_before = _bundle_dirs()
        res = subprocess.run(
            ["node", str(ROOT / "scripts" / "remotion_runner.mjs"), "--job", str(job_path)],
            cwd=str(ROOT),
            shell=False,
        )
        if res.returncode != 0:
            print(f"[ci-smoke] FAIL: remotion_runner exited {res.returncode}", file=sys.stderr)
            return res.returncode
        leaked = sorted(_bundle_dirs() - bundles_before)
        if leaked:
            print(f"[ci-smoke] FAIL: remotion bundle dir left in temp: {leaked}", file=sys.stderr)
            return 1

        if not out_png.is_file() or out_png.stat().st_size == 0:
            print("[ci-smoke] FAIL: output PNG missing or empty", file=sys.stderr)
            return 1

        with Image.open(out_png) as img:
            w, h = img.size
            arr = np.asarray(img.convert("RGB"), dtype=np.float32)
        std = float(arr.std())
        if (w, h) != (1920, 1080):
            print(f"[ci-smoke] FAIL: expected 1920x1080, got {w}x{h}", file=sys.stderr)
            return 1
        if std < 2.0:
            print(f"[ci-smoke] FAIL: rendered frame looks blank/flat (std={std:.2f})", file=sys.stderr)
            return 1
        print(f"[ci-smoke] PASS: {w}x{h} PNG ({out_png.stat().st_size} bytes, std={std:.1f}, gl={gl})")
        return 0
    finally:
        for p in (s1_wav, bg_wav, props_path, job_path, out_png):
            p.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
