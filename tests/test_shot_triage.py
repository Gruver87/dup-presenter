"""Unit and integration tests for Phase 1 Shot Ingest Triage & Motion Gate (scripts/shot_triage.py)."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import shot_triage  # noqa: E402
from broadcast_encode import _find_encoder_ffmpeg  # noqa: E402


def _encode_frames_mp4(frames_bgr: list[np.ndarray], out_path: Path, fps: int = 15) -> Path:
    """Encode a list of BGR frames into a standard H.264 MP4 using ffmpeg."""
    ffmpeg = _find_encoder_ffmpeg()
    h, w = frames_bgr[0].shape[:2]
    cmd = [
        str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-vcodec", "rawvideo",
        "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p",
        str(out_path),
    ]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
        assert proc.stdin is not None
        for fr in frames_bgr:
            proc.stdin.write(fr.tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode("utf-8", errors="replace") if proc.stderr else ""
        rc = proc.wait(timeout=60)
    if rc != 0:
        raise RuntimeError(f"ffmpeg encode failed ({rc}): {err}")
    return out_path


def _make_textured_scene(w: int, h: int, seed: int = 7) -> np.ndarray:
    """Build a crisp textured 2D background with architectural lines and contrast."""
    rng = np.random.default_rng(seed)
    img = np.full((h, w, 3), (28, 36, 52), dtype=np.uint8)
    # Grid + buildings + stars so optical flow has rich gradients everywhere
    for x in range(0, w, 64):
        cv2.line(img, (x, 0), (x, h), (58, 78, 110), 2)
    for y in range(0, h, 64):
        cv2.line(img, (0, y), (w, y), (48, 66, 94), 2)
    for _ in range(40):
        x0 = int(rng.integers(20, w - 120))
        y0 = int(rng.integers(20, h - 120))
        bw = int(rng.integers(40, 110))
        bh = int(rng.integers(40, 110))
        col = tuple(int(c) for c in rng.integers(80, 225, size=3))
        cv2.rectangle(img, (x0, y0), (x0 + bw, y0 + bh), col, -1)
        cv2.rectangle(img, (x0, y0), (x0 + bw, y0 + bh), (235, 240, 250), 2)
    return img


def _make_real_motion_frames(w: int, h: int, n_frames: int = 45) -> list[np.ndarray]:
    """Generate genuine multi-layer parallax + independent object motion (not global affine)."""
    base = _make_textured_scene(w, h, seed=11)
    frames: list[np.ndarray] = []
    for i in range(n_frames):
        t = i / float(max(1, n_frames - 1))
        # Background shifts slowly right
        shift_bg = int(round(t * 48))
        fr = np.roll(base, shift_bg, axis=1).copy()
        # Foreground objects move in OPPOSITE and orthogonal directions with rotation & lighting pulse
        cx1 = int(w * (0.18 + 0.64 * t))
        cy1 = int(h * (0.35 + 0.18 * np.sin(t * np.pi * 2.0)))
        cv2.circle(fr, (cx1, cy1), max(28, w // 18), (60, 210, 255), -1)
        cv2.circle(fr, (cx1, cy1), max(16, w // 32), (255, 255, 255), 3)

        cx2 = int(w * (0.82 - 0.58 * t))
        cy2 = int(h * (0.68 - 0.22 * np.cos(t * np.pi * 2.0)))
        cv2.rectangle(fr, (cx2 - 70, cy2 - 45), (cx2 + 70, cy2 + 45), (255, 130, 50), -1)
        cv2.line(fr, (cx1, cy1), (cx2, cy2), (180, 255, 190), 4)

        # Rotating diagonal radar sweep
        ang = t * 2.0 * np.pi
        rx = int(w * 0.5 + np.cos(ang) * (h * 0.35))
        ry = int(h * 0.5 + np.sin(ang) * (h * 0.35))
        cv2.line(fr, (w // 2, h // 2), (rx, ry), (245, 245, 120), 6)
        frames.append(fr)
    return frames


def _make_zoompan_mp4(still_bgr: np.ndarray, out_path: Path, dur_sec: float = 3.0, fps: int = 15) -> Path:
    """Create a fake zoompan video from a single static still using ffmpeg zoompan."""
    ffmpeg = _find_encoder_ffmpeg()
    h, w = still_bgr.shape[:2]
    still_png = out_path.with_suffix(".still.png")
    cv2.imwrite(str(still_png), still_bgr)
    total_frames = int(round(dur_sec * fps))
    vf = (
        f"zoompan=z='min(zoom+0.004,1.25)':"
        f"x='iw/2-(iw/zoom/2)+on*0.8':y='ih/2-(ih/zoom/2)':"
        f"d={total_frames}:s={w}x{h}:fps={fps}"
    )
    cmd = [
        str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
        "-loop", "1", "-i", str(still_png),
        "-vf", vf,
        "-t", f"{dur_sec:.2f}",
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p",
        str(out_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg zoompan failed: {res.stderr}")
    return out_path


class TestShotTriageGate(unittest.TestCase):
    """End-to-end tests for Phase 1 Shot Ingest Triage & Motion Gate."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp_dir = Path(cls._tmp.name)
        cls.cache_dir = cls.tmp_dir / "triage_cache"

        # 1. Healthy 1080p real-motion clip (3s @ 15fps)
        real_frames = _make_real_motion_frames(1920, 1080, n_frames=45)
        cls.mp4_real_1080 = _encode_frames_mp4(real_frames, cls.tmp_dir / "real_1080.mp4", fps=15)

        # 2. Pure static 1080p clip (45 identical frames)
        static_frame = _make_textured_scene(1920, 1080, seed=19)
        cls.mp4_static = _encode_frames_mp4([static_frame] * 45, cls.tmp_dir / "static_1080.mp4", fps=15)

        # 3. Fake zoompan still 1080p clip (exact failure mode we ban!)
        cls.mp4_zoompan = _make_zoompan_mp4(static_frame, cls.tmp_dir / "zoompan_1080.mp4", dur_sec=3.0, fps=15)

        # 4. Crushed-black dark 1080p clip (simulates dark Blender frame 480)
        dark_frame = np.full((1080, 1920, 3), 4, dtype=np.uint8)
        cls.mp4_dark = _encode_frames_mp4([dark_frame] * 45, cls.tmp_dir / "dark_1080.mp4", fps=15)

        # 5. Partial black intro (2s black + 3s real motion -> TRIM)
        mixed_frames = [dark_frame] * 30 + real_frames
        cls.mp4_trim = _encode_frames_mp4(mixed_frames, cls.tmp_dir / "trim_black_intro.mp4", fps=15)

        # 6. Low-res 720p real-motion clip (rejected in cinema, passes in standard)
        low_frames = _make_real_motion_frames(1280, 720, n_frames=45)
        cls.mp4_720 = _encode_frames_mp4(low_frames, cls.tmp_dir / "real_720.mp4", fps=15)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_real_motion_1080p_passes_and_writes_contact_strip_and_caches(self) -> None:
        rep = shot_triage.triage_shot(
            self.mp4_real_1080, profile="cinema", write_strip=True, use_cache=True, cache_dir=self.cache_dir
        )
        self.assertEqual(rep["verdict"], "PASS", rep)
        self.assertEqual(rep["reasons"], [])
        self.assertFalse(rep["cached"])
        self.assertIsNotNone(rep["strip_path"])
        strip = Path(rep["strip_path"])
        self.assertTrue(strip.is_file())
        with Image.open(strip) as im:
            self.assertGreaterEqual(im.width, 1440)
            self.assertGreaterEqual(im.height, 540)

        # Second call hits SHA-256 cache cleanly
        rep2 = shot_triage.triage_shot(
            self.mp4_real_1080, profile="cinema", write_strip=True, use_cache=True, cache_dir=self.cache_dir
        )
        self.assertTrue(rep2["cached"])
        self.assertEqual(rep2["verdict"], "PASS")

    def test_static_video_is_rejected(self) -> None:
        rep = shot_triage.triage_shot(
            self.mp4_static, profile="cinema", write_strip=False, use_cache=False
        )
        self.assertEqual(rep["verdict"], "REJECT", rep)
        self.assertTrue(any(r.startswith("static_video:") for r in rep["reasons"]), rep["reasons"])

    def test_zoompan_fake_still_is_rejected(self) -> None:
        rep = shot_triage.triage_shot(
            self.mp4_zoompan, profile="cinema", write_strip=False, use_cache=False
        )
        self.assertEqual(rep["verdict"], "REJECT", rep)
        self.assertTrue(
            any(r.startswith("zoompan_fake_motion:") or r.startswith("static_video:") for r in rep["reasons"]),
            f"Expected zoompan_fake_motion/static_video rejection, got: {rep['reasons']} | motion={rep['motion']}",
        )

    def test_dark_black_footage_is_rejected(self) -> None:
        rep = shot_triage.triage_shot(
            self.mp4_dark, profile="cinema", write_strip=False, use_cache=False
        )
        self.assertEqual(rep["verdict"], "REJECT", rep)
        self.assertTrue(any(r.startswith("dark_or_black_footage:") for r in rep["reasons"]), rep["reasons"])

    def test_black_intro_emits_trim_with_exact_valid_window(self) -> None:
        rep = shot_triage.triage_shot(
            self.mp4_trim, profile="cinema", write_strip=False, use_cache=False
        )
        self.assertEqual(rep["verdict"], "TRIM", rep)
        self.assertIsNotNone(rep["recommended_trim"])
        self.assertGreaterEqual(rep["recommended_trim"]["start_sec"], 1.5)
        self.assertGreaterEqual(rep["recommended_trim"]["end_sec"] - rep["recommended_trim"]["start_sec"], 1.5)

    def test_720p_rejected_in_cinema_but_passes_in_standard(self) -> None:
        rep_cin = shot_triage.triage_shot(self.mp4_720, profile="cinema", write_strip=False, use_cache=False)
        self.assertEqual(rep_cin["verdict"], "REJECT", rep_cin)
        self.assertTrue(any(r.startswith("low_resolution:") for r in rep_cin["reasons"]), rep_cin["reasons"])

        rep_std = shot_triage.triage_shot(self.mp4_720, profile="standard", write_strip=False, use_cache=False)
        self.assertEqual(rep_std["verdict"], "PASS", rep_std)

    def test_triage_deck_shots_fails_closed_on_rejected_shot(self) -> None:
        bad_deck = {
            "slug": "bad-triage-test",
            "slides": [
                {
                    "id": "s1",
                    "type": "cinema_clip",
                    "cinema": {
                        "shots": [
                            {"src": self.mp4_real_1080.name},
                            {"src": self.mp4_zoompan.name},
                        ]
                    },
                }
            ],
        }
        with self.assertRaises(shot_triage.ShotTriageError):
            shot_triage.triage_deck_shots(
                bad_deck, public_dir=self.tmp_dir, profile="cinema", write_strips=False, enforce=True, use_cache=False
            )

        good_deck = {
            "slug": "good-triage-test",
            "slides": [
                {
                    "id": "s1",
                    "type": "cinema_clip",
                    "cinema": {"shots": [{"src": self.mp4_real_1080.name}]},
                }
            ],
        }
        summary = shot_triage.triage_deck_shots(
            good_deck, public_dir=self.tmp_dir, profile="cinema", write_strips=False, enforce=True, use_cache=False
        )
        self.assertTrue(summary["ok"])
        self.assertEqual(summary["passed"], 1)
        self.assertEqual(summary["rejected"], 0)

    def test_unknown_profile_and_missing_file_fail_closed(self) -> None:
        with self.assertRaises(shot_triage.ShotTriageError):
            shot_triage.get_thresholds("nonexistent")
        with self.assertRaises(shot_triage.ShotTriageError):
            shot_triage.triage_shot(self.tmp_dir / "does_not_exist.mp4")


if __name__ == "__main__":
    unittest.main()
