"""Ken Burns zoom: sub-pixel smooth (no 1-px stepping shake), parallax not frozen, stills not stretched.

Real ffmpeg renders on synthetic images; skipped when ffmpeg is absent.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import ken_burns  # noqa: E402
import sequence_studio as seq  # noqa: E402

W, H, FPS = 640, 360, 30
N = 90
DOTS = [(130.3, 85.6), (505.7, 270.2), (200.5, 300.4)]


def _ffmpeg() -> str | None:
    try:
        return seq._ffmpeg()
    except seq.SequenceError:
        return None


def _dots_png(path: Path, ff: str) -> None:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    img = np.zeros((H, W), np.float32)
    for sx, sy in DOTS:
        img += 255 * np.exp(-(((xx - sx) ** 2 + (yy - sy) ** 2) / (2 * 2.0**2)))
    rgb = np.repeat(np.clip(img, 0, 255).astype(np.uint8)[:, :, None], 3, axis=2)
    subprocess.run([ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-i", "-",
                    str(path)], input=rgb.tobytes(), check=True)


def _gray_frames(ff: str, args: list[str], w: int, h: int) -> np.ndarray:
    out = subprocess.run([ff, "-loglevel", "error", *args, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.uint8).reshape(-1, h, w).astype(np.float32)


def _jitter_px(frames: np.ndarray, z_from: float, z_to: float) -> float:
    errs = []
    for n, fr in enumerate(frames):
        z = z_from + (z_to - z_from) * min(1.0, n / N)
        row = []
        for sx, sy in DOTS:
            ex, ey = (sx - W / 2) * z + W / 2, (sy - H / 2) * z + H / 2
            x0, y0 = int(ex) - 10, int(ey) - 10
            patch = fr[y0:y0 + 21, x0:x0 + 21]
            patch = np.where(patch > 20, patch, 0)
            yy, xx = np.mgrid[y0:y0 + 21, x0:x0 + 21]
            row.append(((xx * patch).sum() / patch.sum() - ex, (yy * patch).sum() / patch.sum() - ey))
        errs.append(row)
    step = np.diff(np.array(errs), axis=0)
    return float(np.sqrt((step**2).mean()))


@unittest.skipUnless(_ffmpeg(), "ffmpeg not available")
class KenBurnsRenderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.ff = _ffmpeg()
        cls.tmp = Path(tempfile.mkdtemp(prefix="dup_kb_"))
        cls.dots = cls.tmp / "dots.png"
        _dots_png(cls.dots, cls.ff)

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _render(self, vf: str) -> np.ndarray:
        return _gray_frames(self.ff, ["-loop", "1", "-framerate", str(FPS), "-i", str(self.dots), "-vf", vf,
                                      "-frames:v", str(N)], W, H)

    def test_push_in_moves_sub_pixel_smoothly(self) -> None:
        frames = self._render(ken_burns.zoom_filter(ken_burns.push_in(1.0, 1.15, N)))
        self.assertEqual(len(frames), N)
        self.assertLess(_jitter_px(frames, 1.0, 1.15), 0.1)

    def test_old_zoompan_is_measured_as_shaking(self) -> None:
        z = f"1.0+0.15*min(1\\,on/{N})"
        frames = self._render(f"zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}")
        self.assertGreater(_jitter_px(frames, 1.0, 1.15), 0.3)

    def test_zoom_and_pan_are_clamped_to_the_frame(self) -> None:
        vf = ken_burns.zoom_filter("0.5", dx="10000", dy="-10000") + ",format=rgba"
        out = subprocess.run([self.ff, "-loglevel", "error", "-loop", "1", "-i", str(self.dots), "-vf", vf,
                              "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True, check=True)
        self.assertEqual(len(out.stdout), W * H * 4)

    def test_nexus_parallax_is_not_frozen_on_first_frame(self) -> None:
        import nexus_depth_parallax as nexus

        plate = self.tmp / "plate.png"
        depth = self.tmp / "depth.png"
        rng = np.random.default_rng(7)
        noise = rng.integers(0, 255, (H, W, 3), dtype=np.uint8)
        subprocess.run([self.ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                        "-i", "-", str(plate)], input=noise.tobytes(), check=True)
        white = np.full((H, W), 255, np.uint8)
        subprocess.run([self.ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{W}x{H}",
                        "-i", "-", str(depth)], input=white.tobytes(), check=True)
        work = ROOT / "work"
        work.mkdir(exist_ok=True)
        out_dir = Path(tempfile.mkdtemp(prefix="_test_nexus_", dir=work))
        self.addCleanup(shutil.rmtree, out_dir, ignore_errors=True)

        def render(amp_x: str) -> np.ndarray:
            out = out_dir / f"parallax_{amp_x}.mp4"
            with mock.patch("builtins.print"), mock.patch.object(nexus, "log"):
                rc = nexus.main(["--plate", str(plate), "--depth", str(depth), "--out", str(out), "--seconds", "1",
                                 "--fps", "8", "--amp-x", amp_x, "--amp-y", "0"])
            self.assertEqual(rc, 0)
            return _gray_frames(self.ff, ["-i", str(out)], 1920, 1080)

        moving, still = render("40"), render("0")
        self.assertEqual(len(moving), len(still))
        # Frame 2 of 8 is T=0.25 s, sin peak: X parallax must be visible there, not stuck at its T=0 value.
        self.assertGreater(float(np.abs(moving[2] - still[2]).mean()), 5.0)

    def test_slideshow_zoom_keeps_aspect_of_portrait_still(self) -> None:
        from PIL import Image

        buf = io.BytesIO()
        Image.new("RGB", (400, 800), (220, 220, 220)).save(buf, format="PNG")
        orig_root, orig_out = seq.SEQ_ROOT, seq.OUT_DIR
        seq.SEQ_ROOT, seq.OUT_DIR = self.tmp / "sequence", self.tmp / "out"
        try:
            seq.add_frame("portrait", "p.png", buf.getvalue())
            seq.build_slideshow("portrait", seconds_per_frame=0.5, zoom=True)
        finally:
            seq.SEQ_ROOT, seq.OUT_DIR = orig_root, orig_out
        first = _gray_frames(self.ff, ["-i", str(self.tmp / "out" / "portrait-slideshow.mp4"), "-frames:v", "1"], 1280, 720)[0]
        cols = np.where((first > 128).any(axis=0))[0]
        rows = np.where((first > 128).any(axis=1))[0]
        ratio = (cols[-1] - cols[0] + 1) / (rows[-1] - rows[0] + 1)
        self.assertAlmostEqual(ratio, 0.5, delta=0.05)


class KenBurnsFilterTests(unittest.TestCase):
    def test_filter_shape(self) -> None:
        vf = ken_burns.zoom_filter(ken_burns.push_in(1.0, 1.2, 150), dx="5*sin(in/40)")
        self.assertTrue(vf.startswith("perspective="))
        for part in ("eval=frame", "interpolation=cubic", "max(1\\,(1.00000+(0.20000)*min(1\\,in/150)))", "5*sin(in/40)"):
            self.assertIn(part, vf)
        self.assertNotIn("zoompan", vf)


if __name__ == "__main__":
    unittest.main()
