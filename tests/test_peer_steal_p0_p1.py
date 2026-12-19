"""Peer-steal P0/P1: shot recipes, layout gates, voice_trim, contact-sheet review."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import contact_sheet_review as csr  # noqa: E402
import layout_qa as lq  # noqa: E402
import mcp_server as mcp  # noqa: E402
import voice_trim as vt  # noqa: E402


class TestShotRecipes(unittest.TestCase):
    def test_index_has_five_cards(self) -> None:
        idx = ROOT / "config" / "shot_recipes" / "index.json"
        data = json.loads(idx.read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], "dup-presenter.shot_recipes.v1")
        self.assertFalse(data["ready"])
        recipes = data["recipes"]
        self.assertEqual(len(recipes), 5)
        ids = {r["id"] for r in recipes}
        self.assertEqual(
            ids,
            {"stat_burst", "before_after", "device_showcase", "versus_split", "quote"},
        )
        for r in recipes:
            path = ROOT / r["path"]
            self.assertTrue(path.is_file(), msg=r["path"])
            text = path.read_text(encoding="utf-8")
            self.assertIn(f"slide_type: {r['slide_type']}", text)
            self.assertIn(r["slide_type"], mcp._lazy_import("deck_constants", feature="test").ALLOWED_TYPES)

    def test_mcp_resource(self) -> None:
        uris = {r["uri"] for r in mcp._list_resources()}
        self.assertIn(mcp.RESOURCE_SHOT_RECIPES, uris)
        self.assertIn(mcp.RESOURCE_CONTACT_SHEET_SCHEMA, uris)
        payload = mcp._read_resource(mcp.RESOURCE_SHOT_RECIPES)
        body = json.loads(payload["text"])
        self.assertEqual(len(body["recipes"]), 5)


class TestLayoutGates(unittest.TestCase):
    def test_hold_short_and_sparse(self) -> None:
        deck = {
            "slug": "layout-gate-fixture",
            "aspect": "16:9",
            "theme": "neon_cyber",
            "slides": [
                {
                    "id": "s1",
                    "type": "quote",
                    "title": "Hold me",
                    "voice_text": "Hi",
                    "duration_sec": 0.8,
                },
                {
                    "id": "s2",
                    "type": "hero_3d",
                    "title": "Sparse",
                    "voice_text": "ok",
                    "duration_sec": 10.0,
                },
                {
                    "id": "s3",
                    "type": "versus_split",
                    "title": "Dense compare",
                    "voice_text": "Compare six versus six points carefully on screen.",
                    "duration_sec": 8.0,
                    "versus": {
                        "left": {
                            "label": "A",
                            "points": ["1", "2", "3", "4", "5", "6"],
                        },
                        "right": {
                            "label": "B",
                            "points": ["a", "b", "c"],
                        },
                        "verdict": "trim",
                    },
                },
            ],
        }
        report = lq.analyze_layout(deck)
        codes = {c["code"] for c in report["checks"] if not c["ok"]}
        self.assertIn("LQ_HOLD_SHORT", codes)
        self.assertIn("LQ_SPARSE_HOLD", codes)
        self.assertIn("LQ_POINT_DENSITY", codes)

    def test_title_min(self) -> None:
        deck = {
            "slug": "title-min",
            "aspect": "16:9",
            "slides": [
                {
                    "id": "s1",
                    "type": "stat_burst",
                    "title": "x",
                    "voice_text": "Short headline check.",
                    "duration_sec": 4,
                    "stat_burst": {"headline": "ab"},
                }
            ],
        }
        report = lq.analyze_layout(deck)
        soft = [c for c in report["checks"] if c["code"] == "LQ_TITLE_MIN" and not c["ok"]]
        self.assertTrue(soft)


class TestVoiceTrim(unittest.TestCase):
    def test_cuts_filler_keeps_mistranscribe(self) -> None:
        script = "Hello world demo"
        words = [
            {"w": "Hello", "start": 0.0, "end": 0.3},
            {"w": "um", "start": 0.3, "end": 0.45},
            {"w": "world", "start": 0.45, "end": 0.7},
            {"w": "demo", "start": 0.7, "end": 1.0},
            {"w": "demo", "start": 1.0, "end": 1.2},  # stutter
        ]
        report = vt.plan_voice_trim(script, words)
        self.assertTrue(report["ok"])
        self.assertFalse(report["ready"])
        reasons = {c["reason"] for c in report["cuts"]}
        self.assertIn("filler", reasons)
        self.assertIn("stutter", reasons)
        self.assertIn("Hello", report["edited_text"])
        self.assertIn("world", report["edited_text"])
        self.assertNotIn(" um ", f" {report['edited_text']} ")

    def test_never_cuts_fuzzy_asr(self) -> None:
        # ASR heard "wrold" for script "world" — keep it
        script = "Hello world"
        words = [
            {"w": "Hello", "start": 0.0, "end": 0.2},
            {"w": "wrold", "start": 0.2, "end": 0.5},
        ]
        report = vt.plan_voice_trim(script, words)
        cut_toks = {c["w"] for c in report["cuts"]}
        self.assertNotIn("wrold", cut_toks)
        self.assertIn("wrold", report["edited_text"])


class TestContactSheetReview(unittest.TestCase):
    def test_pin_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            slug = "contact-fixture"
            review = csr.empty_review(slug)
            review["frames"] = [
                {"file": "frame_00.jpg", "sec": 1.0, "url": "/qa-frame/contact-fixture/frame_00.jpg"},
                {"file": "frame_01.jpg", "sec": 2.5, "url": "/qa-frame/contact-fixture/frame_01.jpg"},
            ]
            csr.save_review(review, work_dir=work)
            res = csr.add_pin(
                slug,
                sec=2.4,
                note="title clips left safe zone",
                severity="soft",
                work_dir=work,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["pin"]["frame_file"], "frame_01.jpg")
            loaded = csr.load_review(slug, work_dir=work)
            self.assertEqual(len(loaded["pins"]), 1)
            self.assertFalse(loaded["ready"])
            self.assertEqual(loaded["schema"], csr.SCHEMA)

    def test_schema_file(self) -> None:
        path = ROOT / "schemas" / "contact_sheet_review.v1.schema.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["properties"]["schema"]["const"], csr.SCHEMA)


if __name__ == "__main__":
    unittest.main()
