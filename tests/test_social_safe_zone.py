"""Portrait captions and chrome keep a short-form safe area in the renderer source."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class SocialSafeZoneTests(unittest.TestCase):
    def test_portrait_caption_inset(self) -> None:
        source = (ROOT / "src" / "composition" / "frameSafe.ts").read_text(encoding="utf-8")
        bottom = re.search(r"export const PORTRAIT_CAPTION_BOTTOM = (\d+);", source)
        right = re.search(r"export const PORTRAIT_CAPTION_RIGHT = (\d+);", source)
        content = re.search(r"export const PORTRAIT_CONTENT_BOTTOM = (\d+);", source)
        self.assertIsNotNone(bottom)
        self.assertIsNotNone(right)
        self.assertIsNotNone(content)
        self.assertGreaterEqual(int(bottom.group(1)), 200)
        self.assertGreaterEqual(int(right.group(1)), 120)
        self.assertGreaterEqual(int(content.group(1)), int(bottom.group(1)) + 160)
        captions = (ROOT / "src" / "composition" / "captions.tsx").read_text(encoding="utf-8")
        self.assertIn("PORTRAIT_CAPTION_BOTTOM", captions)
        self.assertIn('kind === "portrait" ? PORTRAIT_CAPTION_BOTTOM', captions)

    def test_portrait_chrome_clears_caption_band(self) -> None:
        chrome = (ROOT / "src" / "composition" / "primitives.tsx").read_text(encoding="utf-8")
        self.assertIn("PORTRAIT_CONTENT_BOTTOM", chrome)
        lower = (ROOT / "src" / "BeforeAfterSlide.tsx").read_text(encoding="utf-8")
        self.assertIn("PORTRAIT_CONTENT_BOTTOM", lower)
        showcase = (ROOT / "src" / "ShowcaseSlides.tsx").read_text(encoding="utf-8")
        self.assertIn("400px", showcase)
        self.assertNotIn("160px", showcase)
        self.assertNotIn("156px", showcase)


if __name__ == "__main__":
    unittest.main()
