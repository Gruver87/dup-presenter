"""Generate cinematic sound effects via ElevenLabs Sound Effects v3 (eleven_text_to_sound_v3).

Writes MP3 files to public/sfx/eleven/ plus a manifest (prompt, duration, sha256, origin) so every
effect used in a deck is traceable. Requests go through the same guarded HTTPS path as TTS
(api.elevenlabs.io, ELEVENLABS_API_KEY bound to that host), and only run when the egress grant is active.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from tts_adapters import ELEVEN_HOST, TTSAdapterError, _post_json  # noqa: E402

OUT_DIR = ROOT / "public" / "sfx" / "eleven"
MANIFEST = OUT_DIR / "manifest.json"
SFX_URL = f"https://{ELEVEN_HOST}/v1/sound-generation?output_format=mp3_44100_128"
MODEL_ID = "eleven_text_to_sound_v3"

SPECS: list[dict[str, object]] = [
    {"name": "impact_cinematic", "duration": 3.0, "prompt": "Massive cinematic braam impact, deep sub-bass hit with a metallic debris tail, trailer hit"},
    {"name": "drop_hit", "duration": 3.0, "prompt": "Orchestral boom drop hit with a reverse cymbal swell leading into the impact, film trailer drop"},
    {"name": "whoosh_glass", "duration": 2.0, "prompt": "Fast cinematic whoosh through a glass tunnel, airy swoosh with a high crystalline shimmer"},
    {"name": "riser_neon", "duration": 4.0, "prompt": "Rising cinematic riser building tension, bright synthetic sweep with a glassy shimmer"},
    {"name": "chime_crystal", "duration": 3.0, "prompt": "Crystal bell chime with a long shimmering reverb tail, elegant and clean"},
    {"name": "ui_click_hi", "duration": 1.0, "prompt": "Precise high-end interface click on a glass surface, subtle and crisp"},
    {"name": "pop_bubble", "duration": 1.0, "prompt": "Soft round pop of a glowing light bubble, short and friendly"},
    {"name": "tick_clock", "duration": 1.0, "prompt": "Precise brass mechanical watch tick, crisp and close"},
    {"name": "error_alarm", "duration": 2.0, "prompt": "Dark digital warning buzz, two-tone rejection alarm, cinematic fail-closed moment"},
    {"name": "success_chord", "duration": 3.0, "prompt": "Bright cinematic shimmer chord resolving with glass bells, victory moment that passes a quality gate"},
]


def _generate(spec: dict[str, object], api_key: str) -> dict[str, object]:
    name = str(spec["name"])
    body = {
        "text": str(spec["prompt"]),
        "duration_seconds": float(spec["duration"]),
        "model_id": MODEL_ID,
        "prompt_influence": 0.6,
    }
    data = _post_json(SFX_URL, ELEVEN_HOST, {"xi-api-key": api_key, "Accept": "audio/mpeg"}, body)
    if not data or len(data) < 1000:
        raise TTSAdapterError(f"ElevenLabs SFX {name}: empty or truncated audio ({len(data)} bytes)")
    path = OUT_DIR / f"{name}.mp3"
    path.write_bytes(data)
    return {
        "name": name,
        "src": f"sfx/eleven/{name}.mp3",
        "model": MODEL_ID,
        "prompt": spec["prompt"],
        "requested_duration_sec": spec["duration"],
        "bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        "origin": "ElevenLabs Sound Effects v3 (generated for this project)",
    }


def main() -> int:
    api_key = os.environ.get("ELEVENLABS_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("ELEVENLABS_API_KEY is not set")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    items = []
    for spec in SPECS:
        item = _generate(spec, api_key)
        print(f"[sfx] {item['name']}: {item['bytes']} bytes -> {item['src']}")
        items.append(item)
    MANIFEST.write_text(json.dumps({"schema": "dup-eleven-sfx/1", "items": items}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] {len(items)} ElevenLabs SFX written; manifest {MANIFEST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
