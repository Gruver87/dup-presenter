"""Wiring tests for Phase 2 (cut planner / J-L) and Phase 3 (stem carve, master grade) into the build path."""

from __future__ import annotations

import subprocess
import sys
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import music_director as md  # noqa: E402
from color_pipeline import ColorPipelineError, grade_master_in_place  # noqa: E402
from media_qa import _find_video_qa_ffmpeg  # noqa: E402

SR = 48000


def _write_stereo_wav(path: Path, sig: np.ndarray) -> Path:
    pcm = (np.clip(np.column_stack([sig, sig]), -0.95, 0.95) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(pcm.tobytes())
    return path


def _band_rms(sig: np.ndarray, freq: float, t0: float, t1: float) -> float:
    """Amplitude of a single bin at ``freq`` over [t0, t1) via a Hann-windowed DFT (exact tone probe)."""
    seg = sig[int(t0 * SR): int(t1 * SR), 0].astype(np.float64)
    win = np.hanning(seg.size)
    n = np.arange(seg.size)
    return float(abs(np.sum(seg * win * np.exp(-2j * np.pi * freq * n / SR))) / np.sum(win))


class TestPhase3CarveWiredIntoScore(unittest.TestCase):
    def _render(self, td: Path, *, carve_db: float | None, windows: list[tuple[float, float]] | None) -> np.ndarray:
        t = np.arange(int(3.0 * SR)) / SR
        track = _write_stereo_wav(
            td / "bed.wav",
            0.25 * np.sin(2 * np.pi * 120.0 * t) + 0.25 * np.sin(2 * np.pi * 2000.0 * t),
        )
        dest = td / f"score_{carve_db}.wav"
        slides = [{"id": "a", "start_sec": 0.0, "speech_windows": [[1.0, 2.0]]}]
        md.render_music_score(
            slides,
            3.0,
            track,
            dest,
            music_dir=td,
            catalog={},
            speech_windows_global=windows,
            spectral_carve_db=carve_db,
        )
        with wave.open(str(dest), "rb") as wf:
            raw = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).reshape(-1, 2)
        return raw.astype(np.float64) / 32767.0

    def test_carve_removes_2khz_presence_in_speech_window_and_keeps_120hz_bass(self) -> None:
        with TemporaryDirectory() as td:
            base = self._render(Path(td), carve_db=None, windows=None)
            carved = self._render(Path(td), carve_db=-12.0, windows=[(1.0, 2.0)])
            # Inside the speech window (middle of it, away from the 0.22 s release/attack ramps)
            a2k = _band_rms(base, 2000.0, 1.35, 1.65)
            c2k = _band_rms(carved, 2000.0, 1.35, 1.65)
            a120 = _band_rms(base, 120.0, 1.35, 1.65)
            c120 = _band_rms(carved, 120.0, 1.35, 1.65)
            self.assertLess(c2k / a2k, 0.30, f"2 kHz presence not carved: ratio={c2k / a2k:.3f}")
            self.assertGreater(c120 / a120, 0.95, f"120 Hz bass was damaged: ratio={c120 / a120:.3f}")
            # Outside speech the presence band must be untouched
            o_base = _band_rms(base, 2000.0, 2.6, 2.9)
            o_carv = _band_rms(carved, 2000.0, 2.6, 2.9)
            self.assertGreater(o_carv / o_base, 0.97)

    def test_carve_requires_speech_windows_fail_closed(self) -> None:
        with TemporaryDirectory() as td:
            with self.assertRaises(md.MusicDirectorError):
                self._render(Path(td), carve_db=-6.0, windows=None)


class TestPhase2MontageWiredIntoDeck(unittest.TestCase):
    def test_montage_plan_rewrites_cinema_shots_and_sets_jl_offsets(self) -> None:
        import montage_planner as mp

        deck = {
            "slug": "wiring-test",
            "slides": [
                {
                    "id": "c1",
                    "type": "cinema_clip",
                    "duration_sec": 12.0,
                    "cinema": {"shots": [{"src": "cinema/a.mp4", "clip_duration_sec": 10.0}]},
                },
                {
                    "id": "c2",
                    "type": "cinema_clip",
                    "duration_sec": 12.0,
                    "cinema": {"shots": [{"src": "cinema/b.mp4", "clip_duration_sec": 10.0}]},
                },
                {"id": "t3", "type": "quote", "duration_sec": 4.0},
            ],
        }
        out, report = mp.apply_montage_plan_to_deck(deck, music_path=None, mode="cinematic", enable_jl_cuts=True)
        c1, c2 = out["slides"][0], out["slides"][1]
        self.assertEqual(c1["cinema"]["cut_style"], "hard")
        self.assertEqual(c1["cinema"]["crossfade_frames"], 0)
        self.assertTrue(all(sh["kind"] == "video" for sh in c1["cinema"]["shots"]))
        self.assertGreater(len(c1["cinema"]["shots"]), 0)
        # J-cut only from the 2nd slide on, L-cut on every non-last slide that carries a montage plan
        self.assertNotIn("audio_lead_sec", c1)
        self.assertIn("audio_lead_sec", c2)
        self.assertIn("audio_lag_sec", c1)
        self.assertNotIn("audio_lead_sec", out["slides"][2])
        self.assertEqual(report["chapters_planned"], 2)
        # Original deck is never mutated (planner works on a copy)
        self.assertNotIn("audio_lead_sec", deck["slides"][1])
        for key in ("audio_lead_sec", "audio_lag_sec"):
            mp.validate_jl_cut_sec(c2.get(key, 0.0), key)


class TestPhase3MasterGradeWired(unittest.TestCase):
    def test_grade_master_in_place_keeps_audio_tags_bt709_and_replaces_atomically(self) -> None:
        ffmpeg = _find_video_qa_ffmpeg()
        with TemporaryDirectory() as td:
            master = Path(td) / "master.mp4"
            proc = subprocess.run(
                [
                    ffmpeg, "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=#3a5a7a:s=640x360:r=30:d=2",
                    "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(master),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            before = master.read_bytes()
            rep = grade_master_in_place(master, lut="dup_obsidian_cyan", timeout_sec=120.0)
            self.assertEqual(rep["master"], str(master))
            after = master.read_bytes()
            self.assertNotEqual(before, after, "master was not graded")
            self.assertFalse(list(Path(td).glob(".master.cinema_grade.tmp.mp4")), "temp file left behind")

            probe = subprocess.run(
                [ffmpeg, "-hide_banner", "-i", str(master)], capture_output=True, text=True, check=False
            )
            err = probe.stderr
            self.assertIn("bt709", err)
            self.assertIn("Audio:", err, "audio stream was lost by the grade")

    def test_grade_master_passes_broadcast_bitrate_ceiling_to_encoder(self) -> None:
        """Regression: the grade re-encode without maxrate produced 27.6 Mbps and failed the 16 Mbps QA gate."""
        from unittest import mock

        import color_pipeline as cp

        with TemporaryDirectory() as td:
            master = Path(td) / "m.mp4"
            master.write_bytes(b"x" * 4096)

            def fake_grade(src, dst, **kwargs):
                Path(dst).write_bytes(b"y" * 4096)
                return {"out": str(dst)}

            with mock.patch.object(cp, "grade_video_file", side_effect=fake_grade) as gv:
                grade_master_in_place(master, lut="dup_obsidian_cyan")
            kw = gv.call_args.kwargs
            self.assertEqual(kw["maxrate"], "14M")
            self.assertEqual(kw["bufsize"], "28M")
            self.assertEqual(kw["crf"], 16)

    def test_grade_master_missing_file_fails_closed(self) -> None:
        with TemporaryDirectory() as td:
            with self.assertRaises(ColorPipelineError):
                grade_master_in_place(Path(td) / "nope.mp4")


class TestGrainAfterBt709Legalize(unittest.TestCase):
    """Regression: film grain before ``zscale`` painted horizontal green bands across the master.

    Verified on the director cut (work/lines_check/isolate_grade.py): row-mean green excess std
    was 37.9 with ``noise`` before ``zscale`` and 3.7 with ``noise`` after the YUV legalize.
    """

    def test_chain_places_noise_after_zscale(self) -> None:
        from color_pipeline import build_color_filter_chain

        chain = build_color_filter_chain(match_params=None, lut_path=None, grain_strength=2)
        parts = chain.split(",")
        noise_idx = next(i for i, p in enumerate(parts) if p.startswith("noise="))
        zscale_idx = next(i for i, p in enumerate(parts) if p.startswith("zscale="))
        self.assertGreater(noise_idx, zscale_idx, f"grain must follow zscale: {chain}")

    def test_graded_frame_has_no_horizontal_green_banding(self) -> None:
        """Behavioural gate: grade a real decoded frame and compare row structure to the ungraded source.

        Synthetic ``mandelbrot`` source + Stage-1 match (eq + colorbalance). With grain before ``zscale``
        the per-row green-excess delta vs source had std ~74 (max ~334); with grain after it is ~0.6.
        """
        import cv2

        from color_pipeline import build_color_filter_chain

        ffmpeg = _find_video_qa_ffmpeg()
        match = {"gamma": 1.22, "rm": 0.14, "gm": 0.0639, "bm": -0.14}
        chain = build_color_filter_chain(match_params=match, lut_path=None, grain_strength=2)

        def row_green_excess(vf: str, src: Path, png: Path) -> np.ndarray:
            proc = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(src),
                 "-vf", vf, "-frames:v", "1", str(png)],
                capture_output=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            bgr = cv2.imread(str(png), cv2.IMREAD_COLOR)
            self.assertIsNotNone(bgr, "decoded frame missing")
            img = bgr[:, :, ::-1].astype(np.float32)
            return (img[:, :, 1] - 0.5 * (img[:, :, 0] + img[:, :, 2])).mean(axis=1)

        with TemporaryDirectory() as td:
            base_dir = Path(td)
            src = base_dir / "src.mp4"
            proc = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                 "-i", "mandelbrot=s=960x540:r=30", "-t", "0.5",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-colorspace", "bt709",
                 "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", str(src)],
                capture_output=True, check=False,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr[-400:])
            base = row_green_excess("null", src, base_dir / "base.png")
            graded = row_green_excess(chain, src, base_dir / "graded.png")
        delta_std = float((graded - base).std())
        # Broken order: ~74 on this source; clean order: ~0.6. Gate at 5.
        self.assertLess(delta_std, 5.0, f"horizontal banding detected: delta row std={delta_std:.2f}")


if __name__ == "__main__":
    unittest.main()
