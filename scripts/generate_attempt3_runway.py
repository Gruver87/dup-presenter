"""Generate 6 bespoke Runway Gen-4 IMAX cinema shots for DUP Presenter Attempt #3.

Follows Runway Gen-4 (2026) prompting discipline:
- Image (gen4_image): 6-part cinematic art direction (materials, geometry, setting, lens, rim light, IMAX finish).
- Video (gen4_turbo, 10s): strictly motion-only positive camera & physical action prompts.
- Fail-closed: relies on scripts/cinema_api.py egress_approve.py gate & daily budget ledger.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

from cinema_api import generate_image_runway, generate_video_runway  # noqa: E402

KEYFRAMES_DIR = REPO / "work" / "attempt3_runway_keyframes"
OUT_CINEMA_DIR = REPO / "public" / "cinema"

SHOTS: list[dict[str, str]] = [
    {
        "id": "a3_01_byzantine_lens",
        "image_prompt": (
            "A monumental Byzantine-futurist spherical cinema lens forged from polished 24k gold filigree "
            "and faceted royal sapphire crystal, twelve ornate golden iris petals surrounding a glowing optical core, "
            "floating inside a vast dark cosmic cathedral with stained glass arches, centered symmetrical hero shot, "
            "hard golden rim light and volumetric sapphire god rays cutting through fine stardust, "
            "shot on 70mm IMAX anamorphic lens, photorealistic raytraced glass refraction, ultra-detailed"
        ),
        "video_prompt": (
            "Slow deliberate clockwise camera orbit around the golden sapphire sphere, subject remains centered in frame. "
            "The twelve ornate golden iris petals smoothly unfold outward revealing a brilliant beam of golden-cyan projection light. "
            "Volumetric god rays sweep through floating dust particles."
        ),
    },
    {
        "id": "a3_02_living_director",
        "image_prompt": (
            "A charismatic photorealistic female film director in her late 20s wearing a sleek tailored midnight-navy "
            "and gold-trimmed futurist jacket, standing inside a breathtaking curved holographic cinema control studio "
            "surrounded by floating curved glass projection screens showing golden 3D geometric timelines, "
            "medium hero shot slightly off-center, warm golden key light on her face with cool sapphire rim light, "
            "shot on 65mm anamorphic cinema lens, shallow depth of field, natural skin texture, ultra-detailed"
        ),
        "video_prompt": (
            "Slow smooth dolly-in toward the woman while she smiles warmly, looks toward the camera, "
            "and raises one hand gracefully to sweep a glowing golden holographic timeline across the floating curved glass screens. "
            "Subtle natural breathing and eye movement, cinematic light reflections drifting across the glass."
        ),
    },
    {
        "id": "a3_03_json_to_cinema",
        "image_prompt": (
            "A tall transparent monolithic prism of beveled optical glass floating in deep cosmic obsidian space, "
            "streams of luminous golden geometric calligraphy and glowing blueprint filaments erupting from its center "
            "and crystallizing mid-air into miniature floating 3D cinema cameras, lenses, and crystalline architectural arches, "
            "wide dramatic low-angle shot, intense amber and cyan volumetric light beams, "
            "shot on 70mm IMAX lens, crisp glass dispersion, ultra-detailed"
        ),
        "video_prompt": (
            "Smooth sweeping camera push-in flying past the glowing glass monolith. "
            "Streams of golden light filaments continuously flow outward and assemble into rotating crystal lenses and miniature 3D arches in mid-air. "
            "Sparkling light particles drift gracefully."
        ),
    },
    {
        "id": "a3_04_mcp_34_swarm",
        "image_prompt": (
            "A breathtaking celestial choreography of thirty-four small precision-machined gold and sapphire optical drone-lenses "
            "arranged in glowing concentric orbital rings around a radiant crystalline cinema core in a dark starlit dome, "
            "each tiny lens emitting a razor-sharp cyan or amber laser beam converging on a floating holographic film reel, "
            "epic wide hero shot, hard rim lighting and volumetric laser haze, "
            "shot on 70mm IMAX anamorphic lens, photorealistic reflections, ultra-detailed"
        ),
        "video_prompt": (
            "Slow majestic orbiting camera circling the central crystalline core. "
            "The concentric rings of golden sapphire drone-lenses glide smoothly in counter-rotating orbits while their laser beams pulse in synchronized rhythm, "
            "illuminating the floating holographic film core."
        ),
    },
    {
        "id": "a3_05_music_drop_hall",
        "image_prompt": (
            "A grand futuristic Byzantine concert hall built from dark polished marble, arched golden acoustic ribs, "
            "and suspended crystal sound prisms, a radiant golden-blue harmonic shockwave ring suspended in the center "
            "above a mirror-black floor reflecting glowing vertical light strings, "
            "symmetrical wide cinematic shot, dramatic chiaroscuro lighting with volumetric golden shafts from above, "
            "shot on 70mm IMAX lens, photorealistic reflections, ultra-detailed"
        ),
        "video_prompt": (
            "Dramatic slow crane-down and forward push-in through the grand marble concert hall. "
            "The central golden-blue harmonic ring expands outward in a luminous shockwave of light ripples while the suspended crystal prisms shimmer and vibrate."
        ),
    },
    {
        "id": "a3_06_media_qa_prism",
        "image_prompt": (
            "A monumental diamond optical prism and precision brass-and-titanium balance mechanism suspended in deep space, "
            "an incoming chaotic crimson beam striking the left facet and shattering harmlessly into fading sparks, "
            "while a pure coherent emerald-and-gold beam emerges cleanly from the right facet through a crystalline gate, "
            "crisp symmetrical macro-epic shot, dramatic backlight and razor-sharp optical caustics, "
            "shot on 70mm IMAX lens, photorealistic glass physics, ultra-detailed"
        ),
        "video_prompt": (
            "Slow deliberate tracking shot gliding from left to right along the diamond prism. "
            "The chaotic red sparks deflect and dissipate on impact while the pure golden-emerald light beam surges smoothly forward through the spinning crystal gate."
        ),
    },
    {
        "id": "a3_07_obsidian_monolith",
        "image_prompt": (
            "A single tall black obsidian monolith with a glossy polished surface standing on a mirror-black reflective floor "
            "in a deep teal-black void, a razor-thin luminous cyan neon light trail spiralling up its face like a lightning filament, "
            "a glowing cyan neon ring hovering around its base, perfect vertical reflection in the floor, "
            "minimalist luxury product-hero composition, centered, soft volumetric haze, cool rim light from above, "
            "shot on 85mm macro lens, photorealistic, ultra-detailed, premium tech film look"
        ),
        "video_prompt": (
            "Slow deliberate camera push-in toward the obsidian monolith. The cyan neon filament on its face ignites and "
            "travels upward in a smooth wave, the glowing ring around its base slowly rotates, light haze drifts across the mirror floor."
        ),
    },
    {
        "id": "a3_08_six_station_pipeline",
        "image_prompt": (
            "Six tall black obsidian monoliths arranged in a wide arc on a mirror-black reflective floor, each monolith topped by a small "
            "luminous glass gem and crossed by a thin neon light filament in a different colour (cyan, sapphire, amber, violet, emerald, rose), "
            "a glowing neon ring at each base, deep teal-black void with faint stardust, wide symmetrical hero shot, "
            "cool key light and perfect mirror reflections, shot on 70mm anamorphic lens, photorealistic, ultra-detailed"
        ),
        "video_prompt": (
            "Slow lateral dolly along the arc of monoliths. The neon filaments ignite one after another from left to right in a rhythmic sequence, "
            "each glowing gem pulses in turn, reflections shimmer across the mirror floor."
        ),
    },
]


def main() -> int:
    KEYFRAMES_DIR.mkdir(parents=True, exist_ok=True)
    OUT_CINEMA_DIR.mkdir(parents=True, exist_ok=True)

    results = []
    for shot in SHOTS:
        sid = shot["id"]
        img_path = KEYFRAMES_DIR / f"{sid}.png"
        vid_path = OUT_CINEMA_DIR / f"{sid}.mp4"

        if img_path.exists() and img_path.stat().st_size > 50_000:
            print(f"[CACHE] Keyframe exists: {img_path.name}")
        else:
            print(f"[RUNWAY IMG] Generating {sid} (gen4_image, 1280:720)...")
            res_img = generate_image_runway(
                shot["image_prompt"],
                out_path=img_path,
                ratio="1280:720",
                model="gen4_image",
            )
            print(f"  -> {res_img['path']} ({res_img['bytes']} bytes, {res_img['credits']} cr)")

        if vid_path.exists() and vid_path.stat().st_size > 200_000:
            print(f"[CACHE] Video exists: {vid_path.name}")
        else:
            print(f"[RUNWAY VID] Animating {sid} (gen4_turbo, 10s, 1280:720)...")
            res_vid = generate_video_runway(
                img_path,
                shot["video_prompt"],
                out_path=vid_path,
                duration=10,
                ratio="1280:720",
                model="gen4_turbo",
            )
            print(f"  -> {res_vid['path']} ({res_vid['bytes']} bytes, {res_vid['credits']} cr)")
            results.append(res_vid)

    report_path = KEYFRAMES_DIR / "generation_report.json"
    report_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"[ALL DONE] Generated/verified {len(SHOTS)} IMAX Runway Gen-4 clips -> {OUT_CINEMA_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
