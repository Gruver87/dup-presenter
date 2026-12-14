"""Fail-closed render smoke test for the `model_3d` slide (CI and container verification).

Writes a minimal valid GLB (one triangle) to public/models3d/, renders two stills of a
1-slide resolved deck through `scripts/remotion_runner.mjs` at different frames, and checks:
- both PNGs are 1920x1080 and not flat (the model is visible, not a blank gradient);
- the two frames differ (the rotation is applied from the frame number).

The temporary GLB and the job files are removed afterwards.
"""

from __future__ import annotations

import json
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def _make_glb_bytes() -> bytes:
    """Closed tetrahedron (4 verts, 12 indices), double-sided, so it is visible from any angle."""
    verts = [(1.0, 1.0, 1.0), (-1.0, -1.0, 1.0), (-1.0, 1.0, -1.0), (1.0, -1.0, -1.0)]
    faces = [0, 1, 2, 0, 3, 1, 0, 2, 3, 1, 3, 2]
    positions = b"".join(struct.pack("<3f", *v) for v in verts)
    indices = b"".join(struct.pack("<H", i) for i in faces)
    indices += b"\x00" * ((4 - len(indices) % 4) % 4)
    blob = positions + indices
    gltf = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0}, "indices": 1, "material": 0}]}],
        "materials": [{"doubleSided": True, "pbrMetallicRoughness": {
            "baseColorFactor": [0.3, 0.8, 1.0, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.5}}],
        "accessors": [
            {"bufferView": 0, "componentType": 5126, "count": 4, "type": "VEC3",
             "min": [-1.0, -1.0, -1.0], "max": [1.0, 1.0, 1.0]},
            {"bufferView": 1, "componentType": 5123, "count": 12, "type": "SCALAR"},
        ],
        "bufferViews": [
            {"buffer": 0, "byteOffset": 0, "byteLength": len(positions)},
            {"buffer": 0, "byteOffset": len(positions), "byteLength": 24},
        ],
        "buffers": [{"byteLength": len(blob)}],
    }
    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_bytes += b" " * ((4 - len(json_bytes) % 4) % 4)
    chunks = struct.pack("<I4s", len(json_bytes), b"JSON") + json_bytes
    chunks += struct.pack("<I4s", len(blob), b"BIN\x00") + blob
    return struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks


def _write_tone_wav(path: Path, sec: float = 2.0, sr: int = 48000, freq: float = 440.0, amp: float = 0.3) -> None:
    """Mono 16-bit sine tone: gives the audio-reactive bars real energy to draw."""
    import wave

    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(sec * sr)
    t = np.arange(n, dtype=np.float64) / sr
    samples = (amp * 32767.0 * np.sin(2.0 * np.pi * freq * t)).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())


def _resolved_deck(glb_rel: str) -> dict:
    # Every slide carries narration (voice_file) in the real pipeline; the root composition reads it.
    return {
        "slug": "ci-model3d",
        "title": "CI Model 3D",
        "brand": "DUP Presenter",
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
        "total_frames": 60,
        "total_seconds": 2.0,
        "ambient_file": "voice/ci_model3d_bg.wav",
        "slides": [
            {
                "id": "m1",
                "type": "model_3d",
                "num": "01 / 01",
                "tag": "MODEL",
                "title": "Model",
                "duration_sec": 2.0,
                "start_sec": 0.0,
                "voice_delay_sec": 0.0,
                "voice_file": "voice/ci_model3d_s1.wav",
                "audio_viz": "bars",
                "speech_windows": [[0.1, 1.8]],
                "captions": [],
                "model3d": {
                    "model": glb_rel,
                    "scale": 1.0,
                    "rotate_deg_per_sec": 90.0,
                    "headline": "CI model_3d smoke",
                    "material_preset": "raw",
                },
            }
        ],
    }


def main() -> int:
    keep = "--keep-frames" in sys.argv[1:]
    if shutil.which("node") is None or not (ROOT / "node_modules").is_dir():
        print("[model3d-smoke] FAIL: node and node_modules are required (use the full image / npm ci)",
              file=sys.stderr)
        return 2
    models_dir = ROOT / "public" / "models3d"
    jobs_dir = ROOT / "work" / "jobs"
    models_dir.mkdir(parents=True, exist_ok=True)
    jobs_dir.mkdir(parents=True, exist_ok=True)

    glb_path = models_dir / "ci_model3d_smoke.glb"
    props_path = jobs_dir / "ci_model3d_resolved.json"
    job_path = jobs_dir / "ci_model3d_job.json"
    out_a = jobs_dir / "ci_model3d_f10.png"
    out_b = jobs_dir / "ci_model3d_f40.png"
    voice_dir = ROOT / "public" / "voice"
    voice_wav = voice_dir / "ci_model3d_s1.wav"
    bg_wav = voice_dir / "ci_model3d_bg.wav"
    created = [glb_path, props_path, job_path, out_a, out_b, voice_wav, bg_wav]

    try:
        _write_tone_wav(voice_wav, 2.0)
        _write_tone_wav(bg_wav, 2.0, amp=0.02)
        glb_path.write_bytes(_make_glb_bytes())
        props_path.write_text(json.dumps(_resolved_deck("models3d/ci_model3d_smoke.glb"), indent=2), encoding="utf-8")
        gl = os.environ.get("DUP_REMOTION_GL", "").strip() or ("swangle" if sys.platform.startswith("linux") else "angle")
        job = {
            "mode": "stills",
            "compositionId": "DupPresenter",
            "propsFile": str(props_path),
            "gl": gl,
            "stills": [
                {"frame": 10, "output": str(out_a)},
                {"frame": 40, "output": str(out_b)},
            ],
        }
        job_path.write_text(json.dumps(job, indent=2), encoding="utf-8")

        res = subprocess.run(
            ["node", str(ROOT / "scripts" / "remotion_runner.mjs"), "--job", str(job_path)],
            cwd=str(ROOT),
            shell=False,
        )
        if res.returncode != 0:
            print(f"[model3d-smoke] FAIL: remotion_runner exited {res.returncode}", file=sys.stderr)
            return res.returncode

        arrays = []
        for out in (out_a, out_b):
            if not out.is_file() or out.stat().st_size == 0:
                print(f"[model3d-smoke] FAIL: {out.name} missing or empty", file=sys.stderr)
                return 1
            with Image.open(out) as img:
                if img.size != (1920, 1080):
                    print(f"[model3d-smoke] FAIL: expected 1920x1080, got {img.size}", file=sys.stderr)
                    return 1
                arrays.append(np.asarray(img.convert("RGB"), dtype=np.float32))

        # The model is cyan (baseColor 0.3/0.8/1.0). The background is near-black navy and the
        # headline is white (R~B), so counting cyan-dominant pixels in the centre isolates the model.
        def _cyan_fraction(region: np.ndarray) -> float:
            r, g, b = region[..., 0], region[..., 1], region[..., 2]
            return float(((b > 120) & (b - r > 60) & (g > 90)).mean())

        for name, arr in zip(("f10", "f40"), arrays):
            h, w = arr.shape[:2]
            coverage = _cyan_fraction(arr[int(h * 0.2):int(h * 0.8), int(w * 0.25):int(w * 0.75)])
            if coverage < 0.02:
                print(f"[model3d-smoke] FAIL: {name} model coverage {coverage:.4f} < 0.02; model not visible "
                      "(canvas drawn empty?)", file=sys.stderr)
                return 1
        # audio_viz "bars" sits in the top-right corner (see src/composition/voiceBars.tsx) and must
        # show cyan energy while the tone plays.
        h, w = arrays[0].shape[:2]
        bars_fraction = _cyan_fraction(arrays[0][int(h * 0.14):int(h * 0.22), int(w * 0.76):int(w * 0.96)])
        if bars_fraction < 0.01:
            print(f"[model3d-smoke] FAIL: voice bars not visible (cyan fraction {bars_fraction:.4f} < 0.01)",
                  file=sys.stderr)
            return 1
        std = float(arrays[0].std())
        diff = float(np.abs(arrays[0] - arrays[1]).mean())
        if diff < 0.5:
            print(f"[model3d-smoke] FAIL: frames 10 and 40 are identical (diff={diff:.3f}); rotation not applied",
                  file=sys.stderr)
            return 1
        print(f"[model3d-smoke] PASS: 1920x1080 frames, std={std:.1f}, frame-diff={diff:.2f}, gl={gl}")
        return 0
    finally:
        for p in created:
            if keep and p in (out_a, out_b):
                continue
            p.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
