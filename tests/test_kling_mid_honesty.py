"""Kling mid-keyframes: refuse silent drop (niche honesty)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import cinema_router  # noqa: E402
from vendor_schema import is_verified_live  # noqa: E402


class KlingMidHonestyTests(unittest.TestCase):
    def test_adapter_does_not_advertise_unwired_mid(self) -> None:
        spec = cinema_router.CLOUD_ADAPTER_SPECS["kling"]
        self.assertFalse(spec.get("supports_mid_keyframes"))
        self.assertFalse(is_verified_live("kling_mid_keyframes"))

    def test_route_refuses_kling_mids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            start = td / "s.png"
            mid = td / "m.png"
            end = td / "e.png"
            out = td / "o.mp4"
            for p, rgb in ((start, (10, 20, 30)), (mid, (40, 50, 60)), (end, (70, 80, 90))):
                Image.new("RGB", (256, 256), rgb).save(p)
            env = {**os.environ, "KLING_API_KEY": "test-key-not-real"}
            with mock.patch.dict(os.environ, env, clear=True):
                with self.assertRaises(cinema_router.CinemaRouterError) as ctx:
                    cinema_router.route_generate(
                        "kling",
                        "video",
                        prompt="lab mid honesty",
                        out_path=out,
                        image_path=start,
                        end_image_path=end,
                        mid_image_paths=[mid],
                        duration=5,
                        tier="previs",
                    )
            msg = str(ctx.exception).lower()
            self.assertIn("mid", msg)
            self.assertTrue("wired" in msg or "omit mid" in msg or "luma" in msg)


if __name__ == "__main__":
    unittest.main()
