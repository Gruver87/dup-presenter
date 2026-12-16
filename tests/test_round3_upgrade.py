"""Round-3 competitive upgrade: explain, corpus strict, pdf, youtube, vendor, mcp score."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import clip_cache_reuse as ccr  # noqa: E402
import corpus_lint as cl  # noqa: E402
import explain as ex  # noqa: E402
import mcp_score as ms  # noqa: E402
import mcp_server as mcp  # noqa: E402
import present_pack as pp  # noqa: E402
import publish_youtube as yt  # noqa: E402
import skill_export as se  # noqa: E402
import vendor_pack_verify as vp  # noqa: E402


class TestCorpusStrict(unittest.TestCase):
    def test_strict_green_after_theme_showcases(self) -> None:
        report = cl.lint_corpus(strict=True)
        self.assertTrue(report["ok"], msg=report.get("corpus_hard") or [r for r in report["results"] if not r["ok"]][:3])
        self.assertEqual(report["coverage"]["themes_unused"], [])


class TestExplain(unittest.TestCase):
    def test_known_code(self) -> None:
        out = ex.explain_code("LQ_CPS")
        self.assertTrue(out["ok"])
        self.assertTrue(out["known"])
        self.assertIn("duration", str(out["fix"]).lower() + str(out["cause"]).lower())

    def test_coverage(self) -> None:
        cov = ex.coverage_report()
        self.assertGreater(cov["count"], 10)


class TestPresentPdf(unittest.TestCase):
    def test_pdf_pages(self) -> None:
        deck = json.loads((ROOT / "decks" / "showcase-before-after.json").read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "x.pdf"
            rep = pp.write_pdf(deck, dest)
            self.assertTrue(rep["ok"], msg=rep)
            self.assertEqual(rep["pages"], len(deck["slides"]))
            self.assertGreater(rep["bytes"], 100)


class TestPublishYoutube(unittest.TestCase):
    def test_first_chapter_zero(self) -> None:
        deck = json.loads((ROOT / "decks" / "showcase-before-after.json").read_text(encoding="utf-8"))
        pack = yt.build_pack(deck)
        self.assertEqual(pack["chapters"][0]["start_sec"], 0.0)
        self.assertTrue(pack["ok"], msg=pack["validation"])
        # Soft: <3 chapters / short gaps are warnings, not hard fails
        self.assertTrue(any("≥3" in s or ">=" in s or "3" in s for s in pack["validation"]["soft"]))


class TestVendorAndScore(unittest.TestCase):
    def test_vendor_scan(self) -> None:
        report = vp.verify_packs()
        self.assertTrue(report["ok"], msg=report.get("hard"))
        self.assertGreaterEqual(report["packs"], 1)

    def test_mcp_score(self) -> None:
        score = ms.build_score()
        self.assertTrue(score["ok"])
        self.assertEqual(score["counts"]["tools_full"], 45)
        self.assertEqual(score["counts"]["tools_core"], 18)

    def test_skill_recipes(self) -> None:
        recipes = se.build_recipes()
        self.assertGreaterEqual(len(recipes["recipes"]), 3)


class TestClipCacheAndResources(unittest.TestCase):
    def test_clip_plan(self) -> None:
        deck = json.loads((ROOT / "decks" / "showcase-before-after.json").read_text(encoding="utf-8"))
        plan = ccr.plan_reuse(deck)
        self.assertIn("stats", plan)
        self.assertFalse(plan["ready"])

    def test_mcp_resources(self) -> None:
        uris = {r["uri"] for r in mcp._list_resources()}
        self.assertIn(mcp.RESOURCE_MCP_SCORE, uris)
        self.assertIn(mcp.RESOURCE_EXPLAIN, uris)


if __name__ == "__main__":
    unittest.main()
