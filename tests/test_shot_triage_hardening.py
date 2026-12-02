"""Phase 1 hardening: false-positive / false-negative checks for the Shot Ingest Triage gate.

The gate must:
  * PASS a real camera dolly-in WITH parallax (foreground and background move differently),
    even though a zoom is a global affine transform;
  * REJECT a pure digital zoom of a flat image WITHOUT parallax (indistinguishable from a
    `zoompan` still, so it is correctly refused as fake motion);
  * be drivable from the CLI with `--strict` exit codes (0 = accepted, 1 = rejected, 2 = error).
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))
if str(ROOT / "tests") not in sys.path:
    sys.path.insert(0, str(ROOT / "tests"))

import shot_triage  # noqa: E402
from test_shot_triage import _encode_frames_mp4, _make_textured_scene  # noqa: E402

W, H, N = 1920, 1080, 45


def _zoom_frame(scene: np.ndarray, zoom: float) -> np.ndarray:
    m = cv2.getRotationMatrix2D((W / 2.0, H / 2.0), 0.0, zoom)
    return cv2.warpAffine(scene, m, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def _dolly_with_parallax_frames(scene: np.ndarray) -> list[np.ndarray]:
    """Background zooms slowly (+5%); near foreground blobs travel much faster (true parallax)."""
    frames: list[np.ndarray] = []
    for i in range(N):
        t = i / float(N - 1)
        fr = _zoom_frame(scene, 1.0 + 0.05 * t)
        for k, (y0, phase) in enumerate([(0.30, 0.0), (0.55, 1.3), (0.78, 2.6)]):
            cx = int(W * (0.12 + 0.70 * ((t + phase / 6.0) % 1.0)))
            cy = int(H * y0 + 22 * np.sin(t * 4.0 + phase))
            cv2.circle(fr, (cx, cy), 46 + 8 * k, (70, 215, 255), -1)
            cv2.circle(fr, (cx, cy), 20 + 4 * k, (255, 255, 255), 3)
        frames.append(fr)
    return frames


def _pure_zoom_frames(scene: np.ndarray) -> list[np.ndarray]:
    """Same +5% zoom but on a flat image with no parallax: a fake-motion still by definition."""
    return [_zoom_frame(scene, 1.0 + 0.05 * (i / float(N - 1))) for i in range(N)]


class TestTriageFalsePositivesAndNegatives(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        root = Path(cls._tmp.name)
        scene = _make_textured_scene(W, H, seed=23)
        cls.parallax = _encode_frames_mp4(_dolly_with_parallax_frames(scene), root / "dolly_parallax.mp4", fps=15)
        cls.pure_zoom = _encode_frames_mp4(_pure_zoom_frames(scene), root / "pure_zoom.mp4", fps=15)
        cls.root = root

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def test_real_dolly_with_parallax_is_not_rejected_as_fake_motion(self) -> None:
        rep = shot_triage.triage_shot(
            self.parallax, profile="cinema", write_strip=False, use_cache=False
        )
        self.assertNotEqual(rep["verdict"], "REJECT", f"false positive on real dolly: {rep['reasons']} {rep['motion']}")
        self.assertFalse(
            any(r.startswith("zoompan_fake_motion") for r in rep["reasons"]), f"reasons={rep['reasons']}"
        )
        # The parallax is what saves it: non-affine residual must be clearly above zero.
        self.assertGreater(rep["motion"]["median_non_affine_ratio"], 0.0)

    def test_pure_digital_zoom_without_parallax_is_rejected_as_fake_motion(self) -> None:
        rep = shot_triage.triage_shot(
            self.pure_zoom, profile="cinema", write_strip=False, use_cache=False
        )
        self.assertEqual(rep["verdict"], "REJECT", f"false negative on zoompan-like still: {rep['motion']}")
        # Reasons carry a metrics suffix (e.g. "zoompan_fake_motion:affine_r2=0.947,..."), so match the prefix.
        self.assertTrue(
            any(r.startswith("zoompan_fake_motion") for r in rep["reasons"]), f"reasons={rep['reasons']}"
        )

    def test_cli_strict_exit_codes_match_verdicts(self) -> None:
        script = SCRIPTS / "shot_triage.py"
        ok = subprocess.run(
            [sys.executable, str(script), str(self.parallax), "--profile", "cinema", "--strict", "--no-strip", "--no-cache"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        self.assertEqual(ok.returncode, 0, ok.stdout + ok.stderr)
        bad = subprocess.run(
            [sys.executable, str(script), str(self.pure_zoom), "--profile", "cinema", "--strict", "--no-strip", "--no-cache"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        self.assertEqual(bad.returncode, 1, bad.stdout + bad.stderr)
        self.assertIn("REJECT", bad.stdout)

    def test_cli_missing_file_exits_2_fail_closed(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / "shot_triage.py"), str(self.root / "nope.mp4"), "--no-strip"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
