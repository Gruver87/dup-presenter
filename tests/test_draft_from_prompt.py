"""draft_from_prompt — one-line → deck + doctor estimates."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from draft_from_prompt import DraftFromPromptError, draft_from_prompt  # noqa: E402


class DraftFromPromptTests(unittest.TestCase):
    def test_template_draft_ok(self) -> None:
        res = draft_from_prompt(
            "Ship a SaaS feature launch video with clear KPIs",
            lang="en",
            genre="investor_pitch",
            mode="template",
            write=False,
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res.get("slug"))
        self.assertGreaterEqual(int(res["slides"]), 3)
        self.assertIn("estimates", res["doctor"])
        self.assertEqual(res.get("source"), "template")

    def test_file_brief(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            brief = Path(td) / "brief.md"
            brief.write_text("# Radar\n\nExplain paper mode honestly.\n", encoding="utf-8")
            res = draft_from_prompt(file_path=str(brief), lang="en", mode="template")
            self.assertTrue(res["ok"])
            self.assertIn("Radar", res["topic"])

    def test_refuse_empty(self) -> None:
        with self.assertRaises(DraftFromPromptError):
            draft_from_prompt("")


if __name__ == "__main__":
    unittest.main()
