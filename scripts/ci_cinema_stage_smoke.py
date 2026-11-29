"""Fail-closed render smoke test for `cinema_stage` (CI and local visual verification).

Ensures the 2 starter 3D actors (`nova-host.glb`, `atlas-cohost.glb`) and 1 studio stage
(`neon-studio-stage.glb`) exist, builds a 1-slide resolved deck with 2 actors and 2 dialogue turns
(`wide` -> `closeup`), renders two 1920x1080 stills via `scripts/remotion_runner.mjs`, and checks:
  - both PNGs are 1920x1080 and not flat (3D stage + actors visibly rendered);
  - the two frames differ substantially (camera cut + AnimationMixer.setTime + morph lip-sync).

Pass `--keep-dir <path>` to save the rendered PNGs for human visual inspection.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import actor_catalog  # noqa: E402
import spring_bones  # noqa: E402
from actor_catalog import ensure_starter_assets  # noqa: E402


def _write_tone_wav(path: Path, sec: float = 3.0, sr: int = 48000, freq: float = 330.0, amp: float = 0.25) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(sec * sr)
    t = np.arange(n, dtype=np.float64) / sr
    samples = (amp * 32767.0 * np.sin(2.0 * np.pi * freq * t)).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())


def _resolved_stage_deck() -> dict:
    # 90 frames at 30 fps = 3.0s; pulsing lip envelope so open-mouth morph is exercised cleanly.
    lip_env = [round(0.25 + 0.7 * abs(math.sin(i * 0.45)), 3) for i in range(90)]
    return {
        "slug": "ci-cinema-stage",
        "title": "CI Cinema Stage",
        "brand": "DUP LABS",
        "lang": "en",
        "theme": "quantum_ledger",
        "aspect": "16:9",
        "fps": 30,
        "width": 1920,
        "height": 1080,
        "transition_style": "none",
        "transition_frames": 0,
        "burn_captions": False,
        "caption_style": "karaoke",
        "sfx_enabled": False,
        "total_frames": 90,
        "total_seconds": 3.0,
        "ambient_file": "voice/ci_cinema_stage_bg.wav",
        "slides": [
            {
                "id": "cs_smoke",
                "type": "cinema_stage",
                "num": "01 / 01",
                "tag": "CINEMA STAGE",
                "title": "CI Cinema Stage Smoke",
                "duration_sec": 3.0,
                "start_sec": 0.0,
                "voice_delay_sec": 0.0,
                "voice_file": "voice/ci_cinema_stage_s1.wav",
                "speech_windows": [[0.1, 2.9]],
                "captions": [],
                "cinema_stage": {
                    "stage": "neon-studio-stage",
                    "stage_file": "stages/neon-studio-stage.glb",
                    "lighting": "studio_3point",
                    "headline": "DUP Cinema Stage · CI Smoke",
                    "caption": "ARKit Visemes · Brows · Camera Cuts",
                    "actors": [
                        {
                            "id": "nova-host",
                            "label": "Nova",
                            "model": "actors/nova-host.glb",
                            "slot": "left",
                            "scale": 1.0,
                            "voice": "af_bella",
                        },
                        {
                            "id": "atlas-cohost",
                            "label": "Atlas",
                            "model": "actors/atlas-cohost.glb",
                            "slot": "right",
                            "scale": 1.0,
                            "voice": "am_michael",
                        },
                    ],
                    "turns": [
                        {
                            "actor": "nova-host",
                            "label": "Nova",
                            "camera": "wide",
                            "emotion": "happy",
                            "text": "Wide establishing shot with Nova smiling.",
                            "start_sec": 0.0,
                            "end_sec": 1.0,
                        },
                        {
                            "actor": "atlas-cohost",
                            "label": "Atlas",
                            "camera": "closeup",
                            "emotion": "surprised",
                            "text": "Whoa! Rounded OH viseme with raised brows!",
                            "start_sec": 1.1,
                            "end_sec": 2.05,
                        },
                        {
                            "actor": "atlas-cohost",
                            "label": "Atlas",
                            "camera": "closeup",
                            "emotion": "serious",
                            "text": "Deterministic jaw open with focused brows.",
                            "start_sec": 2.15,
                            "end_sec": 2.95,
                        },
                    ],
                    "resolved_turns": [
                        {
                            "actor": "nova-host",
                            "label": "Nova",
                            "camera": "wide",
                            "emotion": "happy",
                            "text": "Wide establishing shot with Nova smiling.",
                            "start_sec": 0.0,
                            "end_sec": 1.0,
                        },
                        {
                            "actor": "atlas-cohost",
                            "label": "Atlas",
                            "camera": "closeup",
                            "emotion": "surprised",
                            "text": "Whoa! Rounded OH viseme with raised brows!",
                            "start_sec": 1.1,
                            "end_sec": 2.05,
                        },
                        {
                            "actor": "atlas-cohost",
                            "label": "Atlas",
                            "camera": "closeup",
                            "emotion": "serious",
                            "text": "Deterministic jaw open with focused brows.",
                            "start_sec": 2.15,
                            "end_sec": 2.95,
                        },
                    ],
                    "lip_envelope": lip_env,
                    "viseme_frames": {
                        "aa": [0.35 if f < 30 else (0.95 if f >= 66 else 0.0) for f in range(90)],
                        "ee": [0.85 if f < 30 else 0.0 for f in range(90)],
                        "oh": [0.95 if 33 <= f < 62 else 0.0 for f in range(90)],
                        "ou": [0.45 if 33 <= f < 62 else 0.0 for f in range(90)],
                        "pp": [0.0] * 90,
                    },
                },
            }
        ],
    }


REAL_VRM_ACTOR_MAP = {"nova-host": "real-vrm1", "atlas-cohost": "real-vrm0"}


def _apply_real_vrm_actors(props: dict) -> None:
    """Point the smoke's two actors at REAL VRM files registered in the product catalog.

    Mirrors what `build_deck` does for catalog actors: copies `model`, `vrm_version` and `humanoid_bones`
    into each actor spec. Fails closed if an expected catalog entry or its file is missing.
    """
    catalog = actor_catalog.load_catalog()
    by_id = {a.get("id"): a for a in catalog.get("actors", []) if isinstance(a, dict)}
    stage_slide = props["slides"][0]
    stage = stage_slide["cinema_stage"]
    for actor in stage["actors"]:
        cat_id = REAL_VRM_ACTOR_MAP.get(actor["id"])
        entry = by_id.get(cat_id)
        if entry is None:
            raise RuntimeError(f"cinema_stage smoke: catalog has no real VRM actor {cat_id!r}; import it first")
        rel = str(entry.get("file") or "")
        if not rel or not (actor_catalog.PUBLIC_DIR / rel).is_file():
            raise RuntimeError(f"cinema_stage smoke: real VRM file missing for {cat_id!r}: {rel!r}")
        actor["model"] = rel
        actor["vrm_version"] = entry.get("vrm_version")
        actor["humanoid_bones"] = dict(entry.get("humanoid_bones") or {})
        actor["label"] = str(entry.get("label") or actor.get("label") or actor["id"])
    # W7-B: bake spring-bone tracks exactly as build_deck does (same baker, same slide length), so the
    # Three.js physics path is exercised on real hair/cloth data rather than skipped.
    fps = int(props.get("fps") or 30)
    frames = max(1, int(round(float(stage_slide.get("duration_sec") or 3.0) * fps)))
    stage["actors"] = spring_bones.attach_actor_spring_tracks(
        stage["actors"], public_dir=actor_catalog.PUBLIC_DIR, frames=frames, fps=fps
    )


def _check_png(path: Path) -> np.ndarray:
    if not path.is_file() or path.stat().st_size < 10_000:
        raise RuntimeError(f"cinema_stage smoke: missing or tiny PNG {path}")
    img = Image.open(path).convert("RGB")
    if img.size != (1920, 1080):
        raise RuntimeError(f"cinema_stage smoke: expected 1920x1080, got {img.size} for {path}")
    arr = np.asarray(img, dtype=np.float32)
    std = float(arr.std())
    if std < 8.0:
        raise RuntimeError(f"cinema_stage smoke: frame looks flat/blank (std={std:.2f}) for {path}")
    return arr


def main() -> int:
    parser = argparse.ArgumentParser(description="Fail-closed Remotion WebGL smoke test for cinema_stage.")
    parser.add_argument("--keep-dir", default="", help="Optional directory to keep rendered PNGs for visual inspection.")
    parser.add_argument(
        "--real-vrm",
        action="store_true",
        help="Use real VRM actors from the catalog (ids real-vrm1 / real-vrm0) instead of the starter GLBs.",
    )
    args = parser.parse_args()

    ensure_starter_assets(overwrite_glbs=False)
    voice_dir = ROOT / "public" / "voice"
    bg_wav = voice_dir / "ci_cinema_stage_bg.wav"
    s1_wav = voice_dir / "ci_cinema_stage_s1.wav"
    work_dir = Path(args.keep_dir).resolve() if args.keep_dir else (ROOT / "work" / "_ci_cinema_stage_smoke")
    work_dir.mkdir(parents=True, exist_ok=True)
    props_path = work_dir / "props.json"
    job_path = work_dir / "job.json"
    frame_wide = work_dir / "frame_12_wide.png"
    frame_surprised = work_dir / "frame_55_surprised_oh.png"
    frame_serious = work_dir / "frame_80_serious_aa.png"

    try:
        _write_tone_wav(bg_wav, sec=3.0, freq=220.0, amp=0.05)
        _write_tone_wav(s1_wav, sec=3.0, freq=360.0, amp=0.25)
        props = _resolved_stage_deck()
        if args.real_vrm:
            _apply_real_vrm_actors(props)
        props_path.write_text(json.dumps(props, indent=2), encoding="utf-8")
        gl = os.environ.get("DUP_REMOTION_GL", "").strip() or ("swangle" if sys.platform.startswith("linux") else "angle")
        job_path.write_text(
            json.dumps(
                {
                    "mode": "stills",
                    "compositionId": "DupPresenter",
                    "propsFile": str(props_path),
                    "gl": gl,
                    "stills": [
                        {"frame": 12, "output": str(frame_wide)},
                        {"frame": 55, "output": str(frame_surprised)},
                        {"frame": 80, "output": str(frame_serious)},
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["node", str(ROOT / "scripts" / "remotion_runner.mjs"), "--job", str(job_path)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=300,
        )
        if proc.returncode != 0:
            print(proc.stdout[-2000:], file=sys.stderr)
            print(proc.stderr[-2000:], file=sys.stderr)
            raise RuntimeError(f"remotion_runner failed with exit {proc.returncode}")

        a = _check_png(frame_wide)
        b = _check_png(frame_surprised)
        c = _check_png(frame_serious)
        mean_diff = float(np.mean(np.abs(a - b)))
        emo_diff = float(np.mean(np.abs(b - c)))
        if mean_diff < 3.0:
            raise RuntimeError(
                f"cinema_stage smoke: wide frame (12) and closeup frame (55) barely differ (mean_diff={mean_diff:.2f}); "
                "camera cut or actor animation did not advance"
            )
        if emo_diff < 1.0:
            raise RuntimeError(
                f"cinema_stage smoke: surprised/OH frame (55) and serious/AA frame (80) barely differ "
                f"(emo_diff={emo_diff:.2f}); viseme/emotion blendshapes did not update"
            )
        print(
            f"[ci_cinema_stage_smoke] OK | 1920x1080 | std_wide={a.std():.1f} std_surprised={b.std():.1f} "
            f"std_serious={c.std():.1f} | cam_diff={mean_diff:.2f} emo_diff={emo_diff:.2f}"
        )
        return 0
    finally:
        for p in (bg_wav, s1_wav):
            if p.is_file():
                p.unlink(missing_ok=True)
        if not args.keep_dir and work_dir.is_dir():
            shutil.rmtree(work_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
