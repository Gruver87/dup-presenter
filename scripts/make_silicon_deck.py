"""Build decks/dup-presenter-silicon-inside.json from DeepSeek storyboard + Blender pack."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STORY = ROOT / "work" / "silicon_inside_storyboard.json"
OUT = ROOT / "decks" / "dup-presenter-silicon-inside.json"

CHIP_MAP = {
    "cold_boot": ("CHIP_BOOT", "hero_boot.png", "orbit", "PWR"),
    "idea_load": ("CHIP_IDEA", "hero_trace.png", "fly", "IDEA"),
    "json_etched": ("CHIP_JSON", "hero_trace.png", "macro", "JSON"),
    "deck_doctor_gate": ("CHIP_DOCTOR", "hero_boot.png", "fly", "DOC"),
    "tts_crystal": ("CHIP_TTS", "hero_trace.png", "macro", "TTS"),
    "remotion_fab": ("CHIP_REMOTION", "hero_trace.png", "fly", "3D"),
    "media_qa": ("CHIP_QA", "hero_eject.png", "top", "QA"),
    "mp4_eject": ("CHIP_MP4", "hero_eject.png", "macro", "OUT"),
}


def main() -> None:
    story = json.loads(STORY.read_text(encoding="utf-8"))
    tickers = list(story.get("ticker_lines_ru") or [])
    acts = story.get("acts") or []
    slides = []
    for i, act in enumerate(acts):
        aid = str(act.get("id") or f"a{i}")
        chip, plate, cam, stage = CHIP_MAP.get(aid, ("CHIP_REMOTION", "hero_trace.png", "fly", "CORE"))
        ticks = (tickers[i : i + 2] + tickers[:2])[:4] if tickers else [str(act.get("chip_label") or stage)]
        slides.append(
            {
                "id": f"s{i+1}",
                "tag": str(act.get("chip_label") or stage),
                "type": "silicon_inside_3d",
                "title": act["title_ru"],
                "subtitle": story.get("unique_hook_ru", "Presenter изнутри кремния")[:90],
                "voice_text": act["vo_ru"],
                "silicon": {
                    "stage_label": stage,
                    "chip_focus": chip,
                    "hud_title": "SILICON INSIDE",
                    "model": "cinema/silicon_inside/motherboard.glb",
                    "plate": f"cinema/silicon_inside/{plate}",
                    "camera_mode": cam,
                    "ticker_lines": ticks,
                },
            }
        )

    deck = {
        "slug": "dup-presenter-silicon-inside",
        "lang": "ru",
        "brand": "DUP LABS",
        "brand_kit": "dup-labs",
        "director_preset": "tech_pitch",
        "theme": "neural_desk",
        "aspect": "16:9",
        "width": 1920,
        "height": 1080,
        "fps": 30,
        "burn_captions": True,
        "caption_style": "karaoke",
        "transition_style": "fade",
        "transition_frames": 10,
        "sfx_enabled": True,
        "sfx_volume": 0.12,
        "music": {
            "enabled": True,
            "file": "gr0za-background-music-background-637356.mp3",
            "volume": 0.075,
            "duck_db": -10.5,
        },
        "background": {"enabled": False, "provider": "pixabay"},
        "voice": {
            "engine": "silero_v5_ru",
            "lang": "ru",
            "speaker": "eugene",
            "rate": "100%",
            "ambient_volume": 0.08,
            "mode": "single",
            "fallback_speaker": "eugene",
        },
        "credits_lines": [
            story.get("film_title_ru") or "Электрон внутри машины",
            "DeepSeek art-direct + Blender 5.3 PCB + Remotion WebGL FPV",
            "Без Runway/Kling/Fal — только offline free path",
            "Assets: public/cinema/silicon_inside/",
            "github.com/Gruver87/dup-presenter",
        ],
        "slides": slides,
    }
    OUT.write_text(json.dumps(deck, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT} slides={len(slides)} title={deck['credits_lines'][0]}")


if __name__ == "__main__":
    main()
