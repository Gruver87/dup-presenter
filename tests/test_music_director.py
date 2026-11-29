"""Offline & DSP tests for Music Library, Music Director, expanded SFX library, publish credits, and MCP tool."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import build_deck  # noqa: E402
import idea_engine  # noqa: E402
import mcp_server  # noqa: E402
import music_director as md  # noqa: E402
import music_library as ml  # noqa: E402
import publish_pack  # noqa: E402
import sfx_library  # noqa: E402


def _write_synth_wav(
    path: Path,
    *,
    duration_sec: float,
    freq: float = 220.0,
    amp: float = 0.25,
    drop_at_sec: float | None = None,
    drop_amp: float = 0.75,
    sr: int = 22050,
    channels: int = 2,
) -> Path:
    """Write a deterministic PCM16 WAV (optionally with an abrupt energy drop/climax at ``drop_at_sec``)."""
    n = int(round(duration_sec * sr))
    t = np.arange(n, dtype=np.float64) / float(sr)
    sig = np.sin(2.0 * np.pi * freq * t)
    env = np.full(n, amp, dtype=np.float64)
    if drop_at_sec is not None:
        i0 = int(round(drop_at_sec * sr))
        env[i0:] = drop_amp
        # Add rhythmic 120 BPM pulses (2 Hz) after the drop so BPM estimator has real transients.
        beat_env = 0.65 + 0.35 * np.maximum(0.0, np.sin(2.0 * np.pi * 2.0 * t))
        env *= beat_env
    mono = np.clip(sig * env, -1.0, 1.0)
    if channels == 2:
        data = np.stack([mono, mono], axis=1)
    else:
        data = mono
    pcm = (data * 32767.0).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def _read_stereo_wav(path: Path) -> tuple[np.ndarray, int]:
    with wave.open(str(path), "rb") as wf:
        assert wf.getnchannels() == 2
        sr = wf.getframerate()
        raw = wf.readframes(wf.getnframes())
    arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    return arr.reshape(-1, 2), sr


class TestMusicLibraryLicenseAndDsp(unittest.TestCase):
    def test_license_whitelist_accepts_commercial_and_refuses_nc_nd_unknown(self) -> None:
        self.assertEqual(ml.normalize_music_license("cc0"), "cc0")
        self.assertEqual(ml.normalize_music_license("CC0 1.0"), "cc0")
        self.assertEqual(ml.normalize_music_license("Public Domain Mark 1.0"), "pdm")
        self.assertEqual(ml.normalize_music_license("by"), "by")
        self.assertEqual(ml.normalize_music_license("CC BY 4.0"), "by")
        self.assertEqual(ml.normalize_music_license("CC-BY-SA 4.0"), "by-sa")
        for forbidden in ("by-nc", "by-nc-sa", "by-nd", "CC-BY-NC 4.0", "All Rights Reserved", "", None, "unknown"):
            self.assertIsNone(ml.normalize_music_license(forbidden), f"must refuse {forbidden!r}")

    def test_audio_magic_rejects_html_and_accepts_valid_headers(self) -> None:
        self.assertFalse(ml.validate_audio_magic(b"<!DOCTYPE html><html>", ".mp3"))
        self.assertFalse(ml.validate_audio_magic(b'{"error":"rate"}', ".wav"))
        self.assertTrue(ml.validate_audio_magic(b"RIFF\x24\x00\x00\x00WAVEfmt ", ".wav"))
        self.assertTrue(ml.validate_audio_magic(b"ID3\x03\x00\x00\x00\x00\x00\x00\x00\x00", ".mp3"))
        self.assertTrue(ml.validate_audio_magic(b"OggS\x00\x02\x00\x00\x00\x00\x00\x00", ".ogg"))
        self.assertTrue(ml.validate_audio_magic(b"fLaC\x00\x00\x00\x22\x00\x00\x00\x00", ".flac"))

    def test_dsp_analyzer_detects_duration_drop_and_preserves_manual_mood(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mdir = Path(tmp)
            wav = _write_synth_wav(
                mdir / "cyber-pulse.wav",
                duration_sec=16.0,
                freq=330.0,
                amp=0.06,
                drop_at_sec=6.0,
                drop_amp=0.70,
            )
            cat = ml.scan_music_library(mdir, write=True)
            self.assertEqual(len(cat["tracks"]), 1)
            t = cat["tracks"][0]
            self.assertAlmostEqual(t["duration_sec"], 16.0, delta=0.1)
            # Drop at 6.0 s should be detected within +/- 0.8 s.
            self.assertGreaterEqual(t["drop_sec"], 5.2)
            self.assertLessEqual(t["drop_sec"], 6.8)
            self.assertEqual(t["mood"], "cyber")
            self.assertEqual(t["mood_source"], "metadata")

            # Manually override mood in catalog.json and rewrite audio (forcing re-analysis) -> manual mood preserved.
            cpath = ml.catalog_path_for(mdir)
            saved = json.loads(cpath.read_text(encoding="utf-8"))
            saved["tracks"][0]["mood"] = "tension"
            saved["tracks"][0]["mood_source"] = "manual"
            cpath.write_text(json.dumps(saved), encoding="utf-8")

            _write_synth_wav(wav, duration_sec=16.5, freq=330.0, amp=0.06, drop_at_sec=6.0, drop_amp=0.70)
            cat2 = ml.scan_music_library(mdir, write=True)
            self.assertEqual(cat2["tracks"][0]["mood"], "tension")
            self.assertEqual(cat2["tracks"][0]["mood_source"], "manual")


class TestMusicDirectorScoreRendering(unittest.TestCase):
    def test_mute_boost_and_switch_with_drop_render_clean_signal(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mdir = root / "music"
            track_a = _write_synth_wav(mdir / "calm-bed.wav", duration_sec=12.0, freq=220.0, amp=0.25)
            track_b = _write_synth_wav(
                mdir / "epic-rise.wav",
                duration_sec=16.0,
                freq=440.0,
                amp=0.05,
                drop_at_sec=6.0,
                drop_amp=0.60,
            )
            ml.scan_music_library(mdir, write=True)

            slides = [
                {"id": "s1", "start_sec": 0.0, "duration_sec": 3.0},  # continue (base 0 dB)
                {"id": "s2", "start_sec": 3.0, "duration_sec": 3.0, "music_cue": {"action": "mute", "fade_sec": 0.4}},
                {"id": "s3", "start_sec": 6.0, "duration_sec": 3.0, "music_cue": {"action": "boost", "gain_db": 4.0, "fade_sec": 0.4}},
                {
                    "id": "s4",
                    "start_sec": 9.0,
                    "duration_sec": 3.0,
                    "music_cue": {"action": "switch", "track": track_b.name, "start_offset_sec": "drop", "fade_sec": 0.5},
                },
            ]
            dest = root / "out_score.wav"
            res = md.render_music_score(slides, 12.0, track_a, dest, music_dir=mdir)
            self.assertTrue(dest.is_file())
            self.assertEqual(res["tracks_used"], ["calm-bed.wav", "epic-rise.wav"])
            self.assertLessEqual(res["peak"], 0.98)

            stereo, sr = _read_stereo_wav(dest)
            self.assertEqual(sr, md.SCORE_SR)

            def seg_rms(a_sec: float, b_sec: float) -> float:
                seg = stereo[int(a_sec * sr) : int(b_sec * sr)]
                return float(np.sqrt(np.mean(seg * seg)))

            rms_base = seg_rms(0.5, 2.5)
            rms_mute = seg_rms(3.8, 5.5)
            rms_boost = seg_rms(6.8, 8.5)
            rms_drop = seg_rms(10.0, 11.5)

            self.assertGreater(rms_base, 0.12)
            self.assertLess(rms_mute, 0.002, f"mute segment should be silent, got RMS={rms_mute}")
            self.assertGreater(rms_boost, rms_base * 1.35, "boost +4 dB must be audibly louder than base")
            # Track B started at its drop (amp 0.60, not intro amp 0.05).
            self.assertGreater(rms_drop, 0.20, "switch with start_offset_sec='drop' must enter at climax energy")

    def test_validate_music_cue_fail_closed(self) -> None:
        with self.assertRaises(md.MusicDirectorError):
            md.validate_music_cue({"action": "explode"}, "Slide s1")
        with self.assertRaises(md.MusicDirectorError):
            md.validate_music_cue({"action": "switch"}, "Slide s1")  # missing track
        with self.assertRaises(md.MusicDirectorError):
            md.validate_music_cue({"action": "switch", "track": "../evil.mp3"}, "Slide s1")
        with self.assertRaises(md.MusicDirectorError):
            md.validate_music_cue({"action": "mute", "gain_db": 3.0}, "Slide s1")
        with self.assertRaises(md.MusicDirectorError):
            md.validate_music_cue({"action": "boost", "gain_db": 18.0}, "Slide s1")
        with self.assertRaises(md.MusicDirectorError):
            md.validate_music_cue({"action": "continue", "track": "x.mp3"}, "Slide s1")
        with self.assertRaises(md.MusicDirectorError):
            md.validate_music_cue({"action": "boost", "fade_sec": 0.01}, "Slide s1")

    def test_build_deck_refuses_music_cue_when_music_disabled(self) -> None:
        deck = {
            "slug": "music-cue-failclosed",
            "lang": "en",
            "music": {"enabled": False},
            "slides": [
                {
                    "id": "s1",
                    "type": "hero_3d",
                    "title": "Hello",
                    "voice_text": "Hello world.",
                    "music_cue": {"action": "mute"},
                }
            ],
        }
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(deck, check_assets=False)


class TestMusicCreditsSfxAndMcp(unittest.TestCase):
    def test_music_credit_lines_writes_cc_by_only_and_skips_cc0(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mdir = Path(tmp)
            cpath = ml.catalog_path_for(mdir)
            catalog = {
                "schema": ml.CATALOG_SCHEMA,
                "tracks": [
                    {
                        "id": "cc-by-song",
                        "file": "cc-by-song.mp3",
                        "title": "Neon Horizon",
                        "creator": "Jane Composer",
                        "license": "by",
                        "license_url": "https://creativecommons.org/licenses/by/4.0/",
                        "page_url": "https://openverse.org/audio/123",
                    },
                    {
                        "id": "cc0-song",
                        "file": "cc0-song.mp3",
                        "title": "Free Pad",
                        "creator": "Public Author",
                        "license": "cc0",
                        "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                    },
                ],
            }
            cpath.write_text(json.dumps(catalog), encoding="utf-8")
            resolved = {
                "slug": "test-credits",
                "music_tracks_used": ["cc-by-song.mp3", "cc0-song.mp3"],
                "slides": [],
            }
            lines = publish_pack.music_credit_lines(resolved, catalog_path=cpath)
            self.assertEqual(len(lines), 1)
            self.assertIn("Neon Horizon", lines[0])
            self.assertIn("Jane Composer", lines[0])
            self.assertIn("CC BY 4.0", lines[0])

    def test_new_sfx_effects_synthesize_deterministically(self) -> None:
        for name in ("click", "terminal", "error", "success"):
            self.assertIn(name, sfx_library.LIBRARY)
            synth, _desc = sfx_library.LIBRARY[name]
            a = synth(48000)
            b = synth(48000)
            self.assertGreater(a.size, 500)
            self.assertTrue(np.array_equal(a, b), f"SFX {name} must be bit-identical across runs")
            self.assertLessEqual(float(np.max(np.abs(a))), 1.0)

    def test_idea_engine_attaches_valid_music_cues(self) -> None:
        res = idea_engine.generate_ideas(topic="DUP Protocol launch", genre="tech_explainer", lang="en", count=1)
        deck = idea_engine.idea_to_deck(res["ideas"][0])
        cues = [s.get("music_cue") for s in deck["slides"] if s.get("music_cue")]
        self.assertTrue(cues, "idea_to_deck should direct at least one dramatic music_cue")
        # Generated deck must pass strict fail-closed validation with no fabricated switch tracks.
        build_deck.validate_deck(deck, check_assets=False)

    def test_mcp_list_music_catalog_tool(self) -> None:
        res = mcp_server.handle_tool_call("list_music_catalog", {})
        self.assertEqual(res["schema"], ml.CATALOG_SCHEMA)
        self.assertIsInstance(res["tracks"], list)
        self.assertIn("switch", res["music_cue_actions"])
        self.assertIn("terminal", res["sfx_library"])
        self.assertIn("success", res["sfx_library"])
        with self.assertRaises(ValueError):
            mcp_server.handle_tool_call("list_music_catalog", {"mood": "not_a_real_mood"})


if __name__ == "__main__":
    unittest.main()
