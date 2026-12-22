"""Fail-closed cinema preflight, identity gate, and still brief checks. No GPU."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cinema_preflight as pre  # noqa: E402
import clip_identity_gate as ident  # noqa: E402
import still_brief_gate as brief  # noqa: E402


def _save(path: Path, im: Image.Image) -> None:
    im.save(path)


class CinemaPreflightTests(unittest.TestCase):
    def test_cinema_refuses_ltx_draft_size(self) -> None:
        report = pre.preflight(profile="cinema", model="ltx", width=768, height=512)
        self.assertFalse(report["ok"])
        self.assertEqual(report["verdict"], "refuse")
        self.assertTrue(any("1920x1080" in r for r in report["reasons"]))

    def test_draft_ltx_allowed(self) -> None:
        report = pre.preflight(profile="draft", model="ltx", width=768, height=512)
        self.assertTrue(report["ok"])

    def test_wan_fp8_on_a40_refused(self) -> None:
        report = pre.preflight(
            profile="cinema",
            model="wan22-a14b",
            width=1264,
            height=720,
            vram_gb=48,
            ram_gb=50,
            precision="fp8",
        )
        self.assertFalse(report["ok"])
        joined = " ".join(report["reasons"])
        self.assertIn("bf16", joined)
        self.assertIn("VRAM", joined)
        self.assertIn("RAM", joined)

    def test_budget_overrun_refused(self) -> None:
        report = pre.preflight(
            profile="draft",
            model="ltx",
            width=768,
            height=512,
            hourly_usd=0.59,
            hours=3,
            budget_usd=1.0,
        )
        self.assertFalse(report["ok"])
        self.assertGreater(report["estimate_usd"], 1.0)


class IdentityGateTests(unittest.TestCase):
    def test_same_still_passes(self) -> None:
        im = Image.new("RGB", (320, 180), (20, 20, 20))
        im.paste((180, 40, 90), (80, 40, 240, 140))
        arr = np.asarray(im, dtype=np.float32)
        report = ident.compare_arrays(arr, arr)
        self.assertTrue(report["ok"], report)

    def test_flat_matching_frame_passes(self) -> None:
        flat = np.asarray(Image.new("RGB", (40, 30), (10, 200, 90)), dtype=np.float32)
        report = ident.compare_arrays(flat, flat)
        self.assertTrue(report["ok"], report)

    def test_crushed_frame_refused(self) -> None:
        still = Image.new("RGB", (320, 180), (8, 8, 8))
        still.paste((200, 30, 80), (70, 30, 250, 150))
        crushed = still.filter(ImageFilter.GaussianBlur(radius=8)).point(lambda p: int(p * 0.25))
        report = ident.compare_arrays(
            np.asarray(still, dtype=np.float32),
            np.asarray(crushed, dtype=np.float32),
        )
        self.assertFalse(report["ok"], report)


class StillBriefTests(unittest.TestCase):
    def test_short_still_refused(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "small.png"
            _save(path, Image.new("RGB", (1280, 720), (10, 10, 10)))
            report = brief.check_still(path)
            self.assertFalse(report["ok"])

    def test_cinema_size_still_passes_size_gate(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "ok.png"
            _save(path, Image.new("RGB", (1920, 1088), (10, 10, 10)))
            report = brief.check_still(path)
            self.assertTrue(report["ok"], report)


if __name__ == "__main__":
    unittest.main()
