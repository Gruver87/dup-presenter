"""Sequence studio (tab 07): frame storage/order guards + slideshow/stop-motion fail-closed paths.

No network, no ffmpeg/Blender renders here beyond a tiny real slideshow smoke when ffmpeg exists.
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import sequence_studio as seq  # noqa: E402


def _png_bytes() -> bytes:
    # Real small PNG via PIL (a truncated hand-made PNG makes ffmpeg loop on decode errors forever).
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (64, 48), (40, 90, 160)).save(buf, format="PNG")
    return buf.getvalue()


class SequenceStorageTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_root = seq.SEQ_ROOT
        seq.SEQ_ROOT = Path(self._tmp.name) / "sequence"

    def tearDown(self) -> None:
        seq.SEQ_ROOT = self._orig_root
        self._tmp.cleanup()

    def test_add_list_reorder_remove(self) -> None:
        m = seq.add_frame("utki", "a.png", _png_bytes())
        self.assertEqual([f["file"] for f in m["frames"]], ["frame_01.png"])
        m = seq.add_frame("utki", "b.png", _png_bytes())
        self.assertEqual([f["file"] for f in m["frames"]], ["frame_01.png", "frame_02.png"])
        m = seq.reorder_frames("utki", ["frame_02.png", "frame_01.png"])
        self.assertEqual(m["frames"][0]["file"], "frame_02.png")
        m = seq.remove_frame("utki", "frame_01.png")
        self.assertEqual([f["file"] for f in m["frames"]], ["frame_02.png"])
        self.assertFalse((seq.SEQ_ROOT / "utki" / "frame_01.png").exists())

    def test_reorder_must_match_set(self) -> None:
        seq.add_frame("utki", "a.png", _png_bytes())
        with self.assertRaises(seq.SequenceError):
            seq.reorder_frames("utki", ["frame_99.png"])

    def test_bad_image_and_slug_rejected(self) -> None:
        with self.assertRaises(seq.SequenceError):
            seq.add_frame("utki", "x.bin", b"not an image at all........")
        with self.assertRaises(seq.SequenceError):
            seq.add_frame("../evil", "a.png", _png_bytes())
        with self.assertRaises(seq.SequenceError):
            seq.add_frame("bad slug!", "a.png", _png_bytes())

    def test_set_model_missing_file_fails(self) -> None:
        seq.add_frame("utki", "a.png", _png_bytes())
        with self.assertRaises(seq.SequenceError):
            seq.set_frame_model("utki", "frame_01.png", "models3d/__missing__.glb")

    def test_slideshow_real_ffmpeg(self) -> None:
        try:
            ffmpeg = seq._ffmpeg()
        except seq.SequenceError:
            self.skipTest("ffmpeg not available")
        self.assertTrue(Path(ffmpeg).is_file())
        seq.add_frame("utki", "a.png", _png_bytes())
        seq.add_frame("utki", "b.png", _png_bytes())
        orig_out = seq.OUT_DIR
        seq.OUT_DIR = Path(self._tmp.name) / "out"
        try:
            res = seq.build_slideshow("utki", seconds_per_frame=0.5, zoom=False)
        finally:
            seq.OUT_DIR = orig_out
        self.assertTrue(res["ok"])
        self.assertEqual(res["frames"], 2)
        out = Path(self._tmp.name) / "out" / "utki-slideshow.mp4"
        self.assertTrue(out.is_file() and out.stat().st_size > 1000)

    def test_stopmotion_requires_models(self) -> None:
        seq.add_frame("utki", "a.png", _png_bytes())
        with self.assertRaises(seq.SequenceError) as ctx:
            seq.build_stopmotion("utki")
        self.assertIn("frame_01.png", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
