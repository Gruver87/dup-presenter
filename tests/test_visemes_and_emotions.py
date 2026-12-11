"""Wave 5B tests: ARKit/VRM blendshapes, RU+EN acoustic-phonetic viseme engine,
expressive emotions, and build_deck + TTS cache persistence of `viseme_frames`.
"""

from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import actor_catalog  # noqa: E402
import build_deck  # noqa: E402
import starter_actors  # noqa: E402
import viseme_engine  # noqa: E402


def _make_glb(gltf_obj: dict) -> bytes:
    jb = json.dumps(gltf_obj, separators=(",", ":")).encode("utf-8")
    jb += b" " * ((4 - len(jb) % 4) % 4)
    bp = b"\x00" * 16
    body = struct.pack("<I4s", len(jb), b"JSON") + jb + struct.pack("<I4s", len(bp), b"BIN\x00") + bp
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


class TestVisemeEngine(unittest.TestCase):
    def test_en_and_ru_grapheme_to_viseme_mapping(self) -> None:
        # English words & digraphs
        self.assertEqual(viseme_engine.word_to_visemes("boom"), ["pp", "ou", "pp"])
        self.assertEqual(viseme_engine.word_to_visemes("see"), ["ee"])
        self.assertEqual(viseme_engine.word_to_visemes("boat"), ["pp", "oh"])
        self.assertEqual(viseme_engine.word_to_visemes("mama"), ["pp", "aa", "pp", "aa"])
        # Consonant-only acronym (no vowels/bilabials) still gets a minimal open vowel shape
        self.assertEqual(viseme_engine.word_to_visemes("TLS"), ["aa"])
        self.assertEqual(viseme_engine.word_to_visemes("GPU"), ["pp", "ou"])
        self.assertEqual(viseme_engine.word_to_visemes("..."), [])

        # Russian words
        self.assertIn("pp", viseme_engine.word_to_visemes("привет"))
        self.assertIn("ee", viseme_engine.word_to_visemes("привет"))
        self.assertIn("oh", viseme_engine.word_to_visemes("робот"))
        self.assertIn("ou", viseme_engine.word_to_visemes("студия"))
        self.assertIn("aa", viseme_engine.word_to_visemes("камера"))

    def test_compute_viseme_tracks_enforces_silence_gate_and_cue_format(self) -> None:
        # 2.0s at 30fps = 60 frames
        # 0.0..0.5s: speech "boom" (frames 0..15)
        # 0.5..1.0s: complete WAV silence (frames 15..30) -> MUST be 0.0 even if a caption overlaps
        # 1.0..1.5s: speech "see" (frames 30..45)
        # 1.5..2.0s: speech "робот" (frames 45..60)
        lip = [0.85] * 15 + [0.0] * 15 + [0.90] * 15 + [0.80] * 15
        cues = [
            {
                "start_sec": 0.0,
                "end_sec": 2.0,
                "text": "boom ghost see робот",
                "words": [
                    {"w": "boom", "start": 0.0, "end": 0.5},
                    {"w": "ghost", "start": 0.5, "end": 1.0},  # overlaps silence!
                    {"w": "see", "start": 1.0, "end": 1.5},
                    {"w": "робот", "start": 1.5, "end": 2.0},
                ],
            }
        ]
        tracks = viseme_engine.compute_viseme_tracks(cues, lip, fps=30)
        self.assertEqual(set(tracks.keys()), set(viseme_engine.VISEME_CHANNELS))
        for ch, vals in tracks.items():
            self.assertEqual(len(vals), 60, f"channel {ch} length mismatch")
            self.assertTrue(all(0.0 <= v <= 1.0 for v in vals), f"channel {ch} out of [0,1]")

        # Hard acoustic silence invariant on frames 15..29
        for ch in ("aa", "ee", "oh", "ou"):
            self.assertEqual(max(tracks[ch][15:30]), 0.0, f"silence leak in {ch}")

        # Distinct visemes appear in their exact word windows
        self.assertGreater(max(tracks["ou"][0:15]), 0.4)
        self.assertGreater(max(tracks["pp"][0:15]), 0.4)
        self.assertGreater(max(tracks["ee"][30:45]), 0.6)
        self.assertGreater(max(tracks["oh"][45:60]), 0.5)

        # Shift prepends exact zeros across all 5 channels
        shifted = viseme_engine.shift_viseme_tracks(tracks, 12)
        for ch in viseme_engine.VISEME_CHANNELS:
            self.assertEqual(len(shifted[ch]), 72)
            self.assertEqual(max(shifted[ch][:12]), 0.0)

        # Fail-closed on invalid fps
        with self.assertRaises(ValueError):
            viseme_engine.compute_viseme_tracks(cues, lip, fps=0)


class TestArkitAndVrmCapabilityDetection(unittest.TestCase):
    def test_starter_actors_expose_full_6_arkit_morphs(self) -> None:
        for actor_id in ("nova-host", "atlas-cohost"):
            raw = starter_actors.STARTER_SPECS[actor_id]["builder"]()
            info = actor_catalog.inspect_glb_bytes(raw)
            self.assertEqual(info["tier"], "full_rig_morph")
            self.assertEqual(
                info["morph_targets"],
                ["jawOpen", "mouthFunnel", "mouthSmile", "eyeBlink", "browInnerUp", "browDown"],
            )
            for cap in ("rigged", "animated", "morph_mouth", "morph_visemes", "morph_smile", "morph_brows", "morph_blink"):
                self.assertIn(cap, info["capabilities"])

    def test_external_rpm_ovr_and_arkit52_glbs_are_classified_accurately(self) -> None:
        rpm_glb = _make_glb({
            "asset": {"version": "2.0"},
            "skins": [{"joints": [0, 1]}],
            "meshes": [{
                "name": "Wolf3D_Head",
                "primitives": [{"targets": [{"POSITION": 0}] * 6}],
                "extras": {
                    "targetNames": [
                        "viseme_aa",
                        "viseme_O",
                        "viseme_PP",
                        "mouthSmileLeft",
                        "browDownRight",
                        "eyeBlinkLeft",
                    ]
                },
            }],
        })
        info = actor_catalog.inspect_glb_bytes(rpm_glb)
        self.assertEqual(info["tier"], "full_rig_morph")
        for cap in ("rigged", "morph_mouth", "morph_visemes", "morph_smile", "morph_brows", "morph_blink"):
            self.assertIn(cap, info["capabilities"])

        # Minimal single-jaw GLB should NOT falsely claim morph_visemes or morph_brows
        simple_glb = _make_glb({
            "asset": {"version": "2.0"},
            "meshes": [{
                "name": "SimpleHead",
                "primitives": [{"targets": [{"POSITION": 0}]}],
                "extras": {"targetNames": ["jawOpen"]},
            }],
        })
        info_simple = actor_catalog.inspect_glb_bytes(simple_glb)
        self.assertEqual(info_simple["tier"], "morph_actor")
        self.assertIn("morph_mouth", info_simple["capabilities"])
        self.assertNotIn("morph_visemes", info_simple["capabilities"])
        self.assertNotIn("morph_brows", info_simple["capabilities"])


class TestBuildDeckVisemeSynthesisAndCache(unittest.TestCase):
    def test_build_deck_emits_and_caches_viseme_frames(self) -> None:
        deck = {
            "slug": "viseme-unit",
            "lang": "en",
            "theme": "quantum_ledger",
            "aspect": "16:9",
            "slides": [
                {
                    "id": "cs1",
                    "type": "cinema_stage",
                    "title": "Viseme Synthesis Test",
                    "voice_delay_sec": 0.2,
                    "cinema_stage": {
                        "stage": "neon-studio-stage",
                        "lighting": "studio_3point",
                        "actors": [
                            {"id": "nova-host", "slot": "left", "voice": "af_bella"},
                            {"id": "atlas-cohost", "slot": "right", "voice": "am_michael"},
                        ],
                        "turns": [
                            {"actor": "nova-host", "camera": "wide", "emotion": "happy", "text": "See our cool studio!"},
                            {"actor": "atlas-cohost", "camera": "closeup", "emotion": "surprised", "text": "Boom! Whoa, awesome!"},
                        ],
                    },
                }
            ],
        }
        calls: list[str] = []

        class _FakeSynther:
            def __init__(self, rate: str, **_kwargs) -> None:
                self.rate = rate

            def synth_with_timings(self, speaker: str, text: str) -> tuple[np.ndarray, list[dict]]:
                calls.append(speaker)
                n = build_deck.SR
                t = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)
                return (0.28 * np.sin(2.0 * np.pi * 220.0 * t)).astype(np.float32), []

            def close(self) -> None:
                pass

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            voice_dir = troot / "public" / "voice"
            voice_dir.mkdir(parents=True)
            cache_dir = troot / "tts_cache"
            cache_dir.mkdir(parents=True)
            gen_path = troot / "deck_resolved.json"

            with (
                mock.patch.object(build_deck, "ROOT", troot),
                mock.patch.object(build_deck, "VOICE_DIR", voice_dir),
                mock.patch.object(build_deck, "RESOLVED_JSON", gen_path),
                mock.patch.object(build_deck, "VoiceSynth", _FakeSynther),
                mock.patch.object(build_deck, "_word_events_for_clip", return_value=[]),
            ):
                r1 = build_deck._synthesize_deck_with(
                    build_deck.prepare_deck(deck, check_assets=True),
                    "af_bella",
                    "am_michael",
                    voice_used="af_bella",
                    use_tts_cache=True,
                    tts_cache_dir=cache_dir,
                )
                cs1 = r1["slides"][0]["cinema_stage"]
                vf1 = cs1["viseme_frames"]
                self.assertEqual(set(vf1.keys()), set(viseme_engine.VISEME_CHANNELS))
                n_lip = len(cs1["lip_envelope"])
                for ch in viseme_engine.VISEME_CHANNELS:
                    self.assertEqual(len(vf1[ch]), n_lip)
                    self.assertTrue(all(0.0 <= v <= 1.0 for v in vf1[ch]))
                self.assertGreater(max(vf1["ee"]), 0.4)
                self.assertGreater(max(vf1["ou"]) + max(vf1["oh"]), 0.4)

                # Cache hit must restore identical viseme_frames with 0 synth calls
                calls.clear()
                r2 = build_deck._synthesize_deck_with(
                    build_deck.prepare_deck(deck, check_assets=True),
                    "af_bella",
                    "am_michael",
                    voice_used="af_bella",
                    use_tts_cache=True,
                    tts_cache_dir=cache_dir,
                )
                self.assertEqual(calls, [])
                self.assertEqual(r2["slides"][0]["cinema_stage"]["viseme_frames"], vf1)


if __name__ == "__main__":
    unittest.main()
