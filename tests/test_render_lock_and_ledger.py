"""Render lock, provenance ledger, golden corpus, showcase decks."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck  # noqa: E402
import provenance_ledger as pl  # noqa: E402
import render_lock as rl  # noqa: E402


class TestRenderLock(unittest.TestCase):
    def test_write_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            mp4 = td_path / "demo.mp4"
            mp4.write_bytes(b"fake-mp4-bytes-for-lock-test")
            deck = td_path / "demo.json"
            deck.write_text(json.dumps({"slug": "demo", "slides": []}), encoding="utf-8")
            qa = {"ok": True, "hard_fails": 0, "reason_codes": [], "schema": "dup-presenter.qa.v1"}
            written = rl.write_render_lock(
                mp4,
                deck_path=deck,
                slug="demo",
                qa_report=qa,
                resolved={"slug": "demo", "slides": []},
            )
            self.assertEqual(written["schema"], rl.SCHEMA)
            self.assertFalse(written["ready"])
            lock_file = Path(written["_lock_path"])
            self.assertTrue(lock_file.is_file())
            verified = rl.verify_render_lock(mp4, deck_path=deck)
            self.assertTrue(verified["ok"])
            self.assertTrue(verified["mp4_match"])
            self.assertTrue(verified["deck_match"])

    def test_verify_fails_on_tamper(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            mp4 = td_path / "demo.mp4"
            mp4.write_bytes(b"original")
            rl.write_render_lock(
                mp4,
                slug="demo",
                qa_report={"ok": True, "hard_fails": 0, "reason_codes": []},
            )
            mp4.write_bytes(b"tampered")
            res = rl.verify_render_lock(mp4, require_qa_ok=True)
            self.assertFalse(res["ok"])
            self.assertFalse(res["mp4_match"])

    def test_qa_fail_in_lock_refuses_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            mp4 = td_path / "demo.mp4"
            mp4.write_bytes(b"bytes")
            rl.write_render_lock(
                mp4,
                slug="demo",
                qa_report={"ok": False, "hard_fails": 1, "reason_codes": ["QA_VIDEO_STREAM"]},
            )
            with self.assertRaises(rl.RenderLockError):
                rl.verify_render_lock(mp4, require_qa_ok=True)


class TestProvenanceLedger(unittest.TestCase):
    def test_commercial_refuse(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            work = Path(td) / "work" / "demo"
            work.mkdir(parents=True)
            meta = {
                "uploads/demo/a.png": {
                    "file": "uploads/demo/a.png",
                    "license": "unknown",
                    "creator": "",
                    "source": "local-upload",
                }
            }
            (work / "assets_meta.json").write_text(json.dumps(meta), encoding="utf-8")
            with mock.patch.object(pl, "WORK", Path(td) / "work"):
                with mock.patch.object(
                    pl, "meta_path_for", lambda slug: Path(td) / "work" / slug / "assets_meta.json"
                ):
                    with mock.patch.object(pl, "load_assets_meta", lambda slug: meta):
                        bad = pl.build_ledger(slug="demo", commercial_refuse=True)
                        self.assertFalse(bad["ok"])
                        good = pl.build_ledger(slug="demo", commercial_refuse=False)
                        self.assertTrue(good["ok"])
                        credits = pl.credits_markdown(good)
                        self.assertIn("Media credits", credits)


class TestShowcaseAndGolden(unittest.TestCase):
    def test_showcase_decks_validate(self) -> None:
        for name in ("showcase-animated-chart.json", "showcase-before-after.json"):
            path = ROOT / "decks" / name
            deck = json.loads(path.read_text(encoding="utf-8"))
            # Apply director preset the same way build_deck does before validate when present.
            if deck.get("director_preset"):
                from director_presets import apply_director_preset

                deck = apply_director_preset(deck, deck["director_preset"])
            if deck.get("brand_kit"):
                from brand_kits import apply_brand_kit

                deck, _changes = apply_brand_kit(deck, deck["brand_kit"], override_existing=False)
            build_deck.validate_deck(deck, check_assets=False)

    def test_golden_corpus_structural(self) -> None:
        cfg = json.loads((ROOT / "config" / "golden_corpus.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["schema"], "dup-presenter.golden_corpus.v1")
        for entry in cfg["decks"]:
            path = ROOT / "decks" / entry["file"]
            self.assertTrue(path.is_file(), msg=entry["file"])
            deck = json.loads(path.read_text(encoding="utf-8"))
            if deck.get("director_preset"):
                from director_presets import apply_director_preset

                deck = apply_director_preset(deck, deck["director_preset"])
            slides = deck.get("slides") or []
            self.assertGreaterEqual(len(slides), int(entry["min_slides"]))
            types = {s.get("type") for s in slides if isinstance(s, dict)}
            for req in entry.get("require_types") or []:
                self.assertIn(req, types, msg=f"{entry['file']} missing {req}")
            if entry.get("require_theme"):
                self.assertEqual(deck.get("theme"), entry["require_theme"])
            if entry.get("require_preset"):
                self.assertEqual(deck.get("director_preset"), entry["require_preset"])
            if entry.get("require_aspect"):
                self.assertEqual(deck.get("aspect"), entry["require_aspect"])


if __name__ == "__main__":
    unittest.main()
