"""Portrait captions and chrome keep a short-form safe area in the renderer source."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SocialSafeZoneTests(unittest.TestCase):
    def test_portrait_caption_inset(self) -> None:
        source = (ROOT / "src" / "composition" / "captions.tsx").read_text(encoding="utf-8")
        bottom = re.search(r"export const PORTRAIT_CAPTION_BOTTOM = (\d+);", source)
        right = re.search(r"export const PORTRAIT_CAPTION_RIGHT = (\d+);", source)
        self.assertIsNotNone(bottom)
        self.assertIsNotNone(right)
        self.assertGreaterEqual(int(bottom.group(1)), 200)
        self.assertGreaterEqual(int(right.group(1)), 120)
        self.assertIn("bottom: isPortrait ? PORTRAIT_CAPTION_BOTTOM : 26", source)
        self.assertIn("bottom: IS_PORTRAIT ? PORTRAIT_CAPTION_BOTTOM : 26", source)

    def test_portrait_chrome_clears_caption_band(self) -> None:
        chrome = (ROOT / "src" / "composition" / "primitives.tsx").read_text(encoding="utf-8")
        self.assertIn('IS_PORTRAIT ? "56px 72px 300px 48px"', chrome)
        lower = (ROOT / "src" / "BeforeAfterSlide.tsx").read_text(encoding="utf-8")
        self.assertIn("bottom: IS_PORTRAIT ? 300 : 108", lower)


if __name__ == "__main__":
    unittest.main()
