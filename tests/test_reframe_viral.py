"""Tests for Auto-Reframe 16:9 -> 9:16 and the viral energy-window finder (scripts/reframe_viral.py)."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import reframe_viral  # noqa: E402


def _ffmpeg() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def _make_av(path: Path, *, w: int, h: int, seconds: int, loud_from: float | None, loud_to: float | None) -> None:
    """Synthetic MP4: test pattern video + audio. Audio is loud in [loud_from, loud_to), quiet elsewhere.
    With ``loud_from=None`` the audio is a steady quiet tone (no loud span)."""
    if loud_from is None:
        expr = "0.01*sin(2*PI*220*t)"
    else:
        expr = f"if(between(t,{loud_from},{loud_to}),0.8*sin(2*PI*440*t),0.01*sin(2*PI*220*t))"
    cmd = [
        _ffmpeg(), "-y", "-v", "error",
        "-f", "lavfi", "-i", f"testsrc=size={w}x{h}:rate=10:duration={seconds}",
        "-f", "lavfi", "-i", f"aevalsrc='{expr}':s=16000:d={seconds}",
        "-shortest", "-pix_fmt", "yuv420p", str(path),
    ]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError(f"fixture generation failed: {r.stderr[:300]}")


class TestPureAnalysis(unittest.TestCase):
    def test_rms_envelope_block_count_and_values(self) -> None:
        sr = 16000
        samples = np.concatenate([np.zeros(sr), np.full(sr, 0.5, dtype=np.float32)]).astype(np.float32)
        env = reframe_viral.rms_envelope(samples, sr=sr, window_sec=0.5)
        self.assertEqual(env.size, 4)
        self.assertAlmostEqual(float(env[0]), 0.0, places=6)
        self.assertAlmostEqual(float(env[-1]), 0.5, places=4)

    def test_best_window_finds_loud_span_and_windows_do_not_overlap(self) -> None:
        env = np.full(400, 0.01)  # 200 s of quiet at 0.5 s blocks
        env[40:100] = 0.9  # loud 20..50 s
        wins = reframe_viral.best_windows(env, clip_sec=30.0, top_n=3)
        self.assertAlmostEqual(wins[0]["start"], 20.0, places=2)
        self.assertEqual(wins[0]["duration"], 30.0)
        for a in wins:
            for b in wins:
                if a is b:
                    continue
                self.assertTrue(a["end"] <= b["start"] or b["end"] <= a["start"], "windows must not overlap")

    def test_clip_length_outside_bounds_refused(self) -> None:
        env = np.full(400, 0.1)
        with self.assertRaises(reframe_viral.ReframeError):
            reframe_viral.best_windows(env, clip_sec=10.0, top_n=1)
        with self.assertRaises(reframe_viral.ReframeError):
            reframe_viral.best_windows(env, clip_sec=90.0, top_n=1)

    def test_focus_x_clamped_and_validated(self) -> None:
        self.assertEqual(reframe_viral.crop_x_for_focus(640, 202, 0.0), 0)
        self.assertEqual(reframe_viral.crop_x_for_focus(640, 202, 1.0), 640 - 202)
        self.assertEqual(reframe_viral.crop_x_for_focus(640, 202, 0.5), 219)
        with self.assertRaises(reframe_viral.ReframeError):
            reframe_viral.crop_x_for_focus(640, 202, 1.5)


class TestFfmpegIntegration(unittest.TestCase):
    def test_viral_window_follows_loud_audio(self) -> None:
        with TemporaryDirectory() as td:
            src = Path(td) / "viral-src.mp4"
            _make_av(src, w=640, h=360, seconds=80, loud_from=20.0, loud_to=50.0)
            res = reframe_viral.find_viral_windows(src, clip_sec=30.0, top_n=2)
            self.assertEqual(res["method"], "rms_energy_proxy")
            self.assertAlmostEqual(res["windows"][0]["start"], 20.0, delta=0.6)

    def test_silent_source_refused(self) -> None:
        with TemporaryDirectory() as td:
            src = Path(td) / "noaudio.mp4"
            r = subprocess.run(
                [_ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=640x360:rate=10:duration=4",
                 "-pix_fmt", "yuv420p", str(src)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            with self.assertRaises(reframe_viral.ReframeError):
                reframe_viral.find_viral_windows(src, clip_sec=30.0, top_n=1)

    def test_non_16x9_source_refused(self) -> None:
        with TemporaryDirectory() as td:
            src = Path(td) / "square.mp4"
            _make_av(src, w=480, h=480, seconds=10, loud_from=None, loud_to=None)
            with self.assertRaises(reframe_viral.ReframeError):
                reframe_viral.reframe_to_vertical(src, start=0.0, duration=5.0, out_path=Path(td) / "o.mp4")

    def test_reframe_renders_1080x1920_and_bounds_checked(self) -> None:
        with TemporaryDirectory() as td:
            src = Path(td) / "rf-src.mp4"
            _make_av(src, w=640, h=360, seconds=30, loud_from=None, loud_to=None)
            out = Path(td) / "rf-out.mp4"
            res = reframe_viral.reframe_to_vertical(src, start=5.0, duration=10.0, focus_x=0.25, out_path=out)
            self.assertEqual((res["width"], res["height"]), (1080, 1920))
            self.assertTrue(out.is_file())
            self.assertEqual(res["crop_x"], reframe_viral.crop_x_for_focus(640, res["crop_w"], 0.25))
            with self.assertRaises(reframe_viral.ReframeError):
                reframe_viral.reframe_to_vertical(src, start=25.0, duration=10.0, out_path=Path(td) / "x.mp4")
            with self.assertRaises(reframe_viral.ReframeError):
                reframe_viral.reframe_to_vertical(src, start=0.0, duration=2.0, out_path=Path(td) / "y.mp4")


if __name__ == "__main__":
    unittest.main()
