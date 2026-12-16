"""Wave 3: MCP contract, readability QA, bounded NLE preview."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import mcp_contract as mc  # noqa: E402
import mcp_server as mcp  # noqa: E402
import nle_preview as nle  # noqa: E402
import readability_qa as rd  # noqa: E402


class TestMcpContract(unittest.TestCase):
    def test_audit_ok_and_oneshot_has_estimate(self) -> None:
        report = mc.audit_tools()
        self.assertTrue(report["ok"], msg=report.get("hard"))
        oneshot = next(t for t in report["tools"] if t["name"] == "cinema_oneshot")
        self.assertTrue(oneshot["has_budget"])
        self.assertTrue(oneshot["has_estimate_only"])
        self.assertTrue(oneshot["has_idempotency_key"])

    def test_idempotency_store_and_replay(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(mc, "STORE_DIR", Path(td)):
                key = "test-key-1"
                args = {"topic": "x", "slug": "y", "budget": 10}
                fp = mc.args_fingerprint("cinema_oneshot", args)
                self.assertIsNone(mc.lookup_idempotency(key, tool="cinema_oneshot", args_fp=fp))
                mc.store_idempotency(key, tool="cinema_oneshot", args_fp=fp, result={"ok": True, "slug": "y"})
                cached = mc.lookup_idempotency(key, tool="cinema_oneshot", args_fp=fp)
                self.assertIsNotNone(cached)
                self.assertEqual(cached["result"]["slug"], "y")
                with self.assertRaises(mc.McpContractError):
                    mc.lookup_idempotency(key, tool="cinema_oneshot", args_fp="other")

    def test_paid_preflight(self) -> None:
        ok = mc.paid_preflight("cinema_oneshot", estimate=50, budget=100)
        self.assertTrue(ok["ok"])
        with self.assertRaises(mc.McpContractError):
            mc.paid_preflight("cinema_oneshot", estimate=50, budget=10)
        with self.assertRaises(mc.McpContractError):
            mc.paid_preflight("cinema_oneshot", estimate=None, budget=10)

    def test_resources_registered(self) -> None:
        uris = {r["uri"] for r in mcp._list_resources()}
        self.assertIn(mcp.RESOURCE_MCP_CONTRACT, uris)
        self.assertIn(mcp.RESOURCE_NLE_BOUNDARY, uris)


class TestReadabilityQa(unittest.TestCase):
    def test_showcase_deck_ok(self) -> None:
        path = ROOT / "decks" / "showcase-before-after.json"
        report = rd.analyze_deck_file(path)
        self.assertTrue(report["ok"], msg=report.get("reason_codes"))

    def test_overflow_title_hard(self) -> None:
        deck = {
            "slug": "bad",
            "theme": "neon_cyber",
            "slides": [
                {
                    "id": "s1",
                    "type": "hero_3d",
                    "title": "X" * 200,
                    "voice_text": "Hello world.",
                }
            ],
        }
        report = rd.analyze_deck(deck)
        self.assertFalse(report["ok"])
        self.assertIn("RD_TITLE_LEN", report["reason_codes"])

    def test_glyph_uncovered(self) -> None:
        deck = {
            "slug": "glyphs",
            "theme": "neon_cyber",
            "slides": [
                {
                    "id": "s1",
                    "type": "quote",
                    "title": "Hello",
                    "voice_text": "你好世界",  # CJK — not in default coverage
                }
            ],
        }
        report = rd.analyze_deck(deck)
        self.assertFalse(report["ok"])
        self.assertIn("RD_GLYPH_COVERAGE", report["reason_codes"])


class TestNlePreview(unittest.TestCase):
    def test_inspect_and_boundary(self) -> None:
        deck = json.loads((ROOT / "decks" / "showcase-before-after.json").read_text(encoding="utf-8"))
        rep = nle.inspect_deck(deck)
        self.assertTrue(rep["ok"])
        self.assertIn("trim_slide", rep["boundary"]["allowed_ops"])
        self.assertTrue(any("CapCut" in f or "multi-track" in f for f in rep["boundary"]["forbidden"]))

    def test_retime_dry(self) -> None:
        deck = {
            "slug": "t",
            "slides": [{"id": "s1", "type": "hero_3d", "title": "A", "voice_text": "Hi there friend."}],
        }
        result = nle.apply_op(deck, "retime_slide", slide_id="s1", duration_sec=7.5)
        self.assertTrue(result["changed"])
        self.assertEqual(result["deck"]["slides"][0]["duration_sec"], 7.5)

    def test_forbidden_op(self) -> None:
        with self.assertRaises(nle.NlePreviewError):
            nle.apply_op({"slug": "t", "slides": []}, "add_effect_stack")

    def test_nle_doc_exists(self) -> None:
        self.assertTrue((ROOT / "docs" / "NLE_PREVIEW.md").is_file())


if __name__ == "__main__":
    unittest.main()
