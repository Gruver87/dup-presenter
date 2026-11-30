"""Tests for auto-upscaling weak (<1080p) slide media with Lanczos + CAS."""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import broadcast_encode as be  # noqa: E402
import media_upscale as mu  # noqa: E402


class MediaUpscaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            cls.ffmpeg = be._find_encoder_ffmpeg()
        except be.BroadcastEncodeError as exc:
            raise unittest.SkipTest(str(exc))
        cls.tmp = Path(tempfile.mkdtemp(prefix="upscale_"))
        cls.pub = cls.tmp / "public"
        (cls.pub / "cinema").mkdir(parents=True, exist_ok=True)
        cls.cache = cls.tmp / "cache"  # isolated cache: never reuse work/upscale_cache from a previous run

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _make_video(self, rel: str, size: str) -> Path:
        out = self.pub / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(self.ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"testsrc=size={size}:rate=24:duration=1",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(out),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        return out

    def _make_image(self, rel: str, size: str) -> Path:
        out = self.pub / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(self.ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"testsrc=size={size}:rate=1:duration=1",
            "-frames:v", "1", str(out),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        return out

    def test_720p_video_upscales_to_1080p_and_caches(self) -> None:
        self._make_video("cinema/low720.mp4", "1280x720")
        rel1, info1 = mu.upscale_media_if_needed("cinema/low720.mp4", public_dir=self.pub, preset="ultrafast", cache_dir=self.cache)
        self.assertIsNotNone(info1)
        assert info1 is not None
        self.assertFalse(info1["cached"])
        self.assertTrue(rel1.startswith("_upscaled/"))
        self.assertEqual(mu.probe_media_dimensions(self.pub / rel1), (1920, 1080))
        # Original file must remain untouched at 1280x720
        self.assertEqual(mu.probe_media_dimensions(self.pub / "cinema/low720.mp4"), (1280, 720))

        rel2, info2 = mu.upscale_media_if_needed("cinema/low720.mp4", public_dir=self.pub, preset="ultrafast", cache_dir=self.cache)
        self.assertEqual(rel2, rel1)
        assert info2 is not None
        self.assertTrue(info2["cached"])

    def test_1080p_video_passes_through_untouched(self) -> None:
        self._make_video("cinema/ok1080.mp4", "1920x1080")
        rel, info = mu.upscale_media_if_needed("cinema/ok1080.mp4", public_dir=self.pub, preset="ultrafast", cache_dir=self.cache)
        self.assertEqual(rel, "cinema/ok1080.mp4")
        self.assertIsNone(info)

    def test_low_res_image_upscales_and_deck_rewrites_in_place(self) -> None:
        self._make_image("cinema/low_img.png", "960x540")
        deck = {
            "slides": [
                {"id": "s1", "type": "image", "image": "cinema/low_img.png"},
            ]
        }
        actions = mu.upscale_deck_weak_sources(deck, public_dir=self.pub, preset="ultrafast", cache_dir=self.cache)
        self.assertEqual(len(actions), 1)
        new_rel = deck["slides"][0]["image"]
        self.assertTrue(new_rel.startswith("_upscaled/"))
        self.assertEqual(mu.probe_media_dimensions(self.pub / new_rel), (1920, 1080))

    def test_missing_file_fails_closed(self) -> None:
        with self.assertRaises(mu.MediaUpscaleError):
            mu.upscale_media_if_needed("cinema/does_not_exist.mp4", public_dir=self.pub)


if __name__ == "__main__":
    unittest.main()

