"""Unit and integration tests for Phase 2 Cinema Montage Planner (scripts/montage_planner.py)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import build_deck  # noqa: E402
import export_otio  # noqa: E402
import montage_planner  # noqa: E402


def _write_click_track_wav(path: Path, bpm: float = 120.0, dur_sec: float = 16.0, sr: int = 22050) -> Path:
    """Synthesize a deterministic percussive beat track with sub-bass drops every 4 beats."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float64) / float(sr)
    y = np.zeros(n, dtype=np.float64)
    period = 60.0 / bpm
    beat_idx = 0
    cur = 0.25
    while cur < dur_sec - 0.1:
        i0 = int(round(cur * sr))
        click_len = min(int(0.08 * sr), n - i0)
        if click_len > 0:
            ct = np.arange(click_len, dtype=np.float64) / float(sr)
            # Crisp transient click + 55 Hz sub-bass hit every 4th beat (bar drop)
            env = np.exp(-ct * 45.0)
            y[i0 : i0 + click_len] += 0.45 * np.sin(2.0 * np.pi * 880.0 * ct) * env
            if beat_idx % 4 == 0:
                sub_len = min(int(0.28 * sr), n - i0)
                st = np.arange(sub_len, dtype=np.float64) / float(sr)
                y[i0 : i0 + sub_len] += 0.70 * np.sin(2.0 * np.pi * 60.0 * st) * np.exp(-st * 8.0)
        cur += period
        beat_idx += 1
    # Macro energy wave: low in first half, high in second half
    macro = 0.45 + 0.55 * (t / dur_sec)
    y = np.clip(y * macro, -0.95, 0.95)
    pcm = (y * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


class TestMontagePlannerPhase2(unittest.TestCase):
    """Verify beat analysis, clause snapping, variable hard-cut EDL, J/L-cut FFmpeg filter & OTIO."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp_dir = Path(cls._tmp.name)
        cls.wav_120 = _write_click_track_wav(cls.tmp_dir / "beat_120.wav", bpm=120.0, dur_sec=16.0)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_analyze_music_beats_detects_bpm_and_sub_bass_drops(self) -> None:
        info = montage_planner.analyze_music_beats(self.wav_120)
        self.assertGreaterEqual(info["bpm"], 114.0)
        self.assertLessEqual(info["bpm"], 126.0)
        self.assertGreaterEqual(len(info["beats"]), 24)
        self.assertGreaterEqual(len(info["sub_bass_hits"]), 3)
        self.assertGreater(len(info["energy_curve"]), 10)
        self.assertTrue(info["peak_times"])
        self.assertTrue(info["valley_times"])

    def test_extract_clause_boundaries_prefers_punctuation_and_pauses(self) -> None:
        words = [
            {"word": "First", "start": 0.0, "end": 0.35},
            {"word": "clause.", "start": 0.38, "end": 0.85},
            {"word": "Next", "start": 1.20, "end": 1.50},
            {"word": "thought", "start": 1.52, "end": 1.95},
            {"word": "continues", "start": 2.35, "end": 2.90},
            {"word": "here!", "start": 2.95, "end": 3.40},
        ]
        bounds = montage_planner.extract_clause_boundaries(words, min_pause_sec=0.22)
        self.assertGreaterEqual(len(bounds), 3)
        self.assertAlmostEqual(bounds[0], 0.85 + (1.20 - 0.85) * 0.45, places=2)
        self.assertTrue(any(abs(b - 3.40) < 0.05 for b in bounds))

    def test_plan_cinema_cuts_emits_hard_cuts_anti_repetition_and_distributed_offsets(self) -> None:
        beat_info = montage_planner.analyze_music_beats(self.wav_120)
        pool = [
            {"src": "cinema/shot_a.mp4", "clip_duration_sec": 12.0, "flow_px_per_sec": 11.5},
            {"src": "cinema/shot_b.mp4", "clip_duration_sec": 12.0, "flow_px_per_sec": 4.2},
            {"src": "cinema/shot_c.mp4", "clip_duration_sec": 12.0, "flow_px_per_sec": 8.8},
        ]
        plan = montage_planner.plan_cinema_cuts(
            18.0,
            pool,
            mode="cinematic",
            beats=beat_info["beats"],
            sub_bass_hits=beat_info["sub_bass_hits"],
            energy_curve=beat_info["energy_curve"],
            clause_boundaries=[3.1, 6.8, 10.5, 14.2],
        )
        self.assertEqual(plan["cut_style"], "hard")
        self.assertEqual(plan["crossfade_frames"], 0)
        shots = plan["shots"]
        self.assertGreaterEqual(len(shots), 4)
        self.assertLessEqual(len(shots), 9)
        total_dur = sum(s["duration_sec"] for s in shots)
        self.assertAlmostEqual(total_dur, 18.0, places=2)

        # Anti-repetition: no identical src back-to-back
        for i in range(1, len(shots)):
            self.assertNotEqual(shots[i]["src"], shots[i - 1]["src"])

        # Distributed offset sampling: second occurrence of any reused clip starts at a fresh offset
        seen_starts: dict[str, list[float]] = {}
        for sh in shots:
            seen_starts.setdefault(sh["src"], []).append(sh["start_sec"])
        reused = [starts for starts in seen_starts.values() if len(starts) >= 2]
        self.assertTrue(reused, "Expected at least one clip reused across 18s chapter")
        for starts in reused:
            self.assertNotEqual(starts[0], starts[1], f"Reused clip repeated same offset: {starts}")

    def test_build_jlcut_audio_filter_renders_real_wav_via_ffmpeg(self) -> None:
        seg_a = _write_click_track_wav(self.tmp_dir / "seg_a.wav", bpm=100.0, dur_sec=4.0)
        seg_b = _write_click_track_wav(self.tmp_dir / "seg_b.wav", bpm=140.0, dur_sec=4.0)
        fg = montage_planner.build_jlcut_audio_filter(
            [
                {"picture_start_sec": 0.0, "picture_dur_sec": 2.5, "audio_lag_sec": 0.45},
                {"picture_start_sec": 2.5, "picture_dur_sec": 2.5, "audio_lead_sec": 0.50},
            ]
        )
        # J-cut moves second clip audio 0.5s BEFORE picture cut at 2.5s -> 2.0s
        self.assertAlmostEqual(fg["placements"][1]["audio_start_sec"], 2.0, places=3)
        # L-cut extends first clip audio 0.45s PAST picture cut at 2.5s -> 2.95s
        self.assertAlmostEqual(fg["placements"][0]["audio_end_sec"], 2.95, places=3)

        out_wav = self.tmp_dir / "jlcut_mix.wav"
        ffmpeg = montage_planner._find_full_ffmpeg()
        cmd = [
            str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(seg_a), "-i", str(seg_b),
            "-filter_complex", fg["filter_complex"],
            "-map", fg["out_label"],
            "-ar", "48000", "-ac", "2",
            str(out_wav),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue(out_wav.is_file() and out_wav.stat().st_size > 10_000)

    def test_build_deck_validation_and_otio_jl_cut_export(self) -> None:
        # Fail-closed validation on invalid J/L-cut bounds and cut_style
        bad_deck = {
            "slug": "jl-bad",
            "title": "Bad",
            "slides": [
                {
                    "id": "s1",
                    "type": "cinema_clip",
                    "title": "Test",
                    "voice_text": "Hello world.",
                    "audio_lead_sec": 3.0,  # > 1.5s limit
                    "cinema": {"src": "cinema/fake.mp4"},
                }
            ],
        }
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.prepare_deck(bad_deck, check_assets=False)

        good_deck = {
            "slug": "jl-good",
            "title": "Good",
            "slides": [
                {
                    "id": "s1",
                    "type": "cinema_clip",
                    "title": "Act 1",
                    "voice_text": "Opening statement with clear energy.",
                    "duration_sec": 6.0,
                    "audio_lag_sec": 0.4,
                    "cinema": {
                        "cut_style": "hard",
                        "shots": [
                            {"src": "cinema/a.mp4", "duration_sec": 3.0},
                            {"src": "cinema/b.mp4", "duration_sec": 3.0},
                        ],
                    },
                },
                {
                    "id": "s2",
                    "type": "cinema_clip",
                    "title": "Act 2",
                    "voice_text": "Incoming scene with a clean J-cut lead.",
                    "duration_sec": 6.0,
                    "audio_lead_sec": 0.5,
                    "cinema": {"cut_style": "beat_sync", "src": "cinema/c.mp4"},
                },
            ],
        }
        prepared = build_deck.prepare_deck(good_deck, check_assets=False)
        self.assertEqual(prepared["slides"][0]["cinema"]["crossfade_frames"], 0)
        self.assertEqual(prepared["slides"][1]["cinema"]["crossfade_frames"], 0)

        # OTIO export preserves J/L-cut metadata & validates cleanly
        deck_path = self.tmp_dir / "jl-good.json"
        deck_path.write_text(__import__("json").dumps(prepared), encoding="utf-8")
        doc, _summary = export_otio.build_otio_timeline(deck_path, require_resolved=False)
        export_otio.validate_otio_document(doc)
        a1 = doc["tracks"]["children"][1]["children"]
        vo_clips = [c for c in a1 if c.get("OTIO_SCHEMA") == "Clip.2"]
        self.assertEqual(len(vo_clips), 2)
        self.assertAlmostEqual(vo_clips[0]["metadata"]["dup_presenter"]["l_cut_lag_sec"], 0.4, places=2)

    def test_fail_closed_invalid_inputs(self) -> None:
        with self.assertRaises(montage_planner.MontagePlannerError):
            montage_planner.get_pacing_mode("hyper_invalid")
        with self.assertRaises(montage_planner.MontagePlannerError):
            montage_planner.plan_cinema_cuts(10.0, [])
        with self.assertRaises(montage_planner.MontagePlannerError):
            montage_planner.validate_jl_cut_sec(-0.1, "audio_lead_sec")
        with self.assertRaises(montage_planner.MontagePlannerError):
            montage_planner.validate_jl_cut_sec(2.5, "audio_lag_sec")


if __name__ == "__main__":
    unittest.main()
