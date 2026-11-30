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


class TestFaceTrackingMath(unittest.TestCase):
    def test_track_interpolates_and_smooths_within_bounds(self) -> None:
        centers = [(t / 10.0, 0.2 + 0.6 * t / 9.0) for t in range(0, 10, 1)]  # steady pan 0.2 -> 0.8
        track, report = reframe_viral.build_track(centers, n_frames=30, fps=30.0, focus_x=0.5)
        self.assertEqual(report["mode"], "face_tracking")
        self.assertEqual(report["faces_detected"], 10)
        self.assertEqual(len(track), 30)
        self.assertTrue(all(0.0 <= v <= 1.0 for v in track))
        self.assertLess(track[0], track[-1])  # follows the face moving right, with smoothing lag

    def test_no_face_is_reported_as_static_fallback(self) -> None:
        track, report = reframe_viral.build_track([(0.0, None), (1.0, None)], n_frames=10, fps=10.0, focus_x=0.3)
        self.assertEqual(report["mode"], "static_no_face")
        self.assertEqual(report["reason"], "no_face")
        self.assertEqual(report["faces_detected"], 0)
        self.assertEqual(track, [0.3] * 10)

    def test_single_stray_detection_does_not_steer_the_clip(self) -> None:
        """Regression: one Haar false positive (real 3D-cube frame) must not move the whole crop."""
        centers = [(t / 4.0, None) for t in range(24)]
        centers[12] = (3.0, 0.9)
        track, report = reframe_viral.build_track(centers, n_frames=120, fps=30.0, focus_x=0.5)
        self.assertEqual(report["mode"], "static_no_face")
        self.assertEqual(report["reason"], "face_too_sparse")
        self.assertEqual(report["faces_detected"], 1)
        self.assertEqual(track, [0.5] * 120)

    def test_haar_detector_loads_and_returns_list(self) -> None:
        det = reframe_viral._haar_detector()
        self.assertEqual(det(np.zeros((180, 320), dtype=np.uint8)), [])


class TestTrackedRender(unittest.TestCase):
    def test_detector_drives_tracked_render(self) -> None:
        with TemporaryDirectory() as td:
            src = Path(td) / "track-src.mp4"
            _make_av(src, w=640, h=360, seconds=12, loud_from=None, loud_to=None)

            def fake_face_right(_gray: np.ndarray) -> list[tuple[int, int, int, int]]:
                return [(400, 100, 80, 80)]  # centre x = (400+40)/640 = 0.6875

            out = Path(td) / "track-out.mp4"
            res = reframe_viral.reframe_to_vertical(
                src, start=1.0, duration=6.0, track=True, detector=fake_face_right, out_path=out,
            )
            self.assertEqual((res["width"], res["height"]), (1080, 1920))
            self.assertEqual(res["tracking"]["mode"], "face_tracking")
            self.assertGreater(res["tracking"]["faces_detected"], 0)
            self.assertAlmostEqual(res["frames_written"], round(6.0 * res["fps"]), delta=2)

    def test_no_face_window_renders_static_with_explicit_mode(self) -> None:
        with TemporaryDirectory() as td:
            src = Path(td) / "noface-src.mp4"
            _make_av(src, w=640, h=360, seconds=8, loud_from=None, loud_to=None)
            out = Path(td) / "noface-out.mp4"
            res = reframe_viral.reframe_to_vertical(
                src, start=0.0, duration=5.0, track=True, detector=lambda _g: [], out_path=out, focus_x=0.4,
            )
            self.assertEqual(res["tracking"]["mode"], "static_no_face")
            self.assertEqual((res["width"], res["height"]), (1080, 1920))


class TestReframeConsoleRoutes(unittest.TestCase):
    """Real ConsoleHandler on loopback: invalid input must fail closed with 400, never 200."""

    @classmethod
    def setUpClass(cls) -> None:
        from http.server import ThreadingHTTPServer
        import threading
        import console_server

        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path: str) -> int:
        import urllib.error
        import urllib.request

        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as exc:
            return exc.code

    def _post(self, path: str, payload: dict) -> int:
        import json
        import urllib.error
        import urllib.request

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status
        except urllib.error.HTTPError as exc:
            return exc.code

    def test_windows_rejects_path_traversal_slug(self) -> None:
        self.assertEqual(self._get("/api/reframe/windows?slug=..%2Fevil&length=45&clips=3"), 400)

    def test_windows_rejects_missing_video(self) -> None:
        self.assertEqual(self._get("/api/reframe/windows?slug=no-such-video-xyz&length=45&clips=3"), 400)

    def test_render_rejects_bad_slug_and_bad_numbers(self) -> None:
        self.assertEqual(self._post("/api/reframe/render", {"slug": "../x", "start": 0, "duration": 30}), 400)
        self.assertEqual(self._post("/api/reframe/render", {"slug": "ok", "start": "abc", "duration": 30}), 400)

    def test_render_rejects_missing_video(self) -> None:
        self.assertEqual(
            self._post("/api/reframe/render", {"slug": "no-such-video-xyz", "start": 0, "duration": 30}), 400,
        )


if __name__ == "__main__":
    unittest.main()
