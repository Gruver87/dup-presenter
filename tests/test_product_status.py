"""Console product status reports the checkout and stays fail-closed on claims."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import product_status  # noqa: E402


class ProductStatusTests(unittest.TestCase):
    def test_status_lists_three_aspects_and_stays_not_ready(self) -> None:
        data = product_status.product_status()
        self.assertFalse(data["ready"])
        ids = [row["id"] for row in data["aspects"]]
        self.assertEqual(ids, ["16:9", "9:16", "1:1"])
        self.assertEqual(data["caption_clearance"]["portrait_content_bottom"], 400)
        self.assertIn("fal_previs_tail_frame", data["vendors_live"])
        self.assertIn("heygen_status_endpoint", data["vendors_live"])
        self.assertTrue(data["vendors_unverified"])
        self.assertIn("not a quality PASS", data["honesty"])


if __name__ == "__main__":
    unittest.main()
