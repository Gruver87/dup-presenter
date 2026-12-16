"""Round-2 Studio DX: registry, style, cache, QA v2, migrate, mood, present, MCP dry_run."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import audio_qa_v2 as aq  # noqa: E402
import capability_registry as cr  # noqa: E402
import deck_diff as dd  # noqa: E402
import deck_migrate as dm  # noqa: E402
import deck_stats as ds  # noqa: E402
import layout_qa as lq  # noqa: E402
import mcp_contract as mc  # noqa: E402
import mcp_server as mcp  # noqa: E402
import mood_lint as ml  # noqa: E402
import present_pack as pp  # noqa: E402
import scene_cache as sc  # noqa: E402
import style_resolve as sr  # noqa: E402


class TestCapabilityRegistry(unittest.TestCase):
    def test_build_and_counts(self) -> None:
        reg = cr.build_registry()
        self.assertEqual(reg["schema"], cr.REG_SCHEMA)
        self.assertGreater(reg["counts"]["types"], 20)
        self.assertGreater(reg["counts"]["themes"], 5)
        self.assertFalse(reg["ready"])
        self.assertTrue((ROOT / "config" / "capability_registry.json").is_file())
        self.assertTrue((ROOT / "docs" / "COOKBOOK.md").is_file())
        self.assertTrue((ROOT / "docs" / "HELP_GALLERY_THUMBS.md").is_file())

    def test_check_after_write(self) -> None:
        # Uses committed config/capability_registry.json — regenerate if drifted
        ok, hard = cr.check_drift()
        self.assertTrue(ok, msg=hard)


class TestStyleAndCache(unittest.TestCase):
    def test_resolve_and_fingerprint(self) -> None:
        path = ROOT / "decks" / "showcase-before-after.json"
        deck = json.loads(path.read_text(encoding="utf-8"))
        report = sr.resolve_styles(deck)
        self.assertEqual(report["schema"], sr.SCHEMA)
        self.assertIn("layers", report)
        plan = sc.build_plan(deck)
        self.assertEqual(plan["schema"], sc.SCHEMA)
        self.assertTrue(plan["style_fp"])
        self.assertIn("tts_cache", plan)
        self.assertEqual(plan["tts_cache"]["status"], "partial")


class TestLayoutAudioQa(unittest.TestCase):
    def test_layout_showcase(self) -> None:
        path = ROOT / "decks" / "showcase-before-after.json"
        deck = json.loads(path.read_text(encoding="utf-8"))
        report = lq.analyze_layout(deck)
        self.assertEqual(report["schema"], lq.SCHEMA)
        self.assertIn("ok", report)

    def test_audio_v2_timeline(self) -> None:
        qa = {"ok": True, "duration_sec": 40.0, "audio": {"max_interior_silence_sec": 0.5}}
        resolved = {"total_seconds": 39.0, "music": {"enabled": True, "duck_db": -12}}
        report = aq.analyze_audio_v2(qa, resolved=resolved)
        self.assertEqual(report["schema"], aq.SCHEMA)
        self.assertTrue(report["ok"])


class TestDeckDiffMigrate(unittest.TestCase):
    def test_diff_identical(self) -> None:
        path = ROOT / "decks" / "showcase-before-after.json"
        deck = json.loads(path.read_text(encoding="utf-8"))
        report = dd.diff_decks(deck, deck)
        self.assertEqual(report["summary"]["changed"], 0)
        self.assertEqual(report["summary"]["added"], 0)

    def test_migrate_stamps_schema(self) -> None:
        deck = {"slug": "x", "slides": [{"id": "s1", "type": "quote", "title": "T", "voice_text": "Hi"}]}
        updated, changes = dm.migrate_deck(deck)
        self.assertEqual(updated["schema_version"], "1")
        self.assertTrue(any("schema_version" in c for c in changes))


class TestMoodPresentStats(unittest.TestCase):
    def test_mood_lint(self) -> None:
        report = ml.lint_moods()
        self.assertGreater(report["moods"], 0)
        self.assertTrue(report["ok"], msg=report.get("hard"))

    def test_present_pack(self) -> None:
        path = ROOT / "decks" / "showcase-before-after.json"
        deck = json.loads(path.read_text(encoding="utf-8"))
        pack = pp.build_present_pack(deck)
        self.assertIn("script_md", pack)
        self.assertGreater(len(pack["chapters"]), 0)

    def test_deck_stats(self) -> None:
        report = ds.collect_stats()
        self.assertGreater(report["decks"], 10)
        self.assertIn("by_type", report)

    def test_lexicon_file(self) -> None:
        path = ROOT / "config" / "pronunciation_lexicon_ru.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["lang"], "ru")
        self.assertGreater(len(data["entries"]), 5)


class TestMcpConformanceRound2(unittest.TestCase):
    def test_apply_brand_kit_has_dry_run(self) -> None:
        tool = next(t for t in mcp.TOOLS if t["name"] == "apply_brand_kit")
        props = tool["inputSchema"]["properties"]
        self.assertIn("dry_run", props)
        report = mc.audit_tools()
        self.assertTrue(report["ok"], msg=report.get("hard"))
        row = next(t for t in report["tools"] if t["name"] == "apply_brand_kit")
        self.assertTrue(row["has_dry_run"])

    def test_writeish_dry_run_gates_closed(self) -> None:
        report = mc.audit_tools()
        soft_dry = [s for s in report["soft"] if "without dry_run" in s or "missing estimate_only" in s or "missing budget" in s]
        self.assertEqual(soft_dry, [], msg=soft_dry)
        for name in ("render_deck", "write_provenance_sidecar", "cinema_oneshot", "skeleton_cinema_direct"):
            row = next(t for t in report["tools"] if t["name"] == name)
            self.assertTrue(row["has_dry_run"], msg=name)

    def test_apply_brand_kit_dry_run_no_write(self) -> None:
        brands = list((ROOT / "config" / "brands").glob("*.json"))
        self.assertTrue(brands)
        kit = brands[0].stem
        deck = ROOT / "decks" / "showcase-before-after.json"
        # Copy to temp so we never mutate corpus
        with tempfile.TemporaryDirectory() as td:
            dest = Path(td) / "tmp-brand.json"
            dest.write_text(deck.read_text(encoding="utf-8"), encoding="utf-8")
            # Resolve via decks_dir override is hard; call handler with write=False
            result = mcp._apply_brand_kit(
                deck_arg=str(deck.relative_to(ROOT)).replace("\\", "/"),
                brand_kit=kit,
                override_existing=False,
                write=False,
                dry_run=True,
            )
            self.assertTrue(result["ok"])
            self.assertFalse(result["written"])
            self.assertTrue(result["dry_run"])

    def test_render_deck_dry_run(self) -> None:
        deck = ROOT / "decks" / "showcase-before-after.json"
        with mock.patch.object(mcp, "_require_render_toolchain") as req:
            out = mcp._start_render(deck, skip_tts=False, overwrite=True, dry_run=True)
            req.assert_not_called()
        self.assertTrue(out["dry_run"])
        self.assertFalse(out["started"])


class TestWiringWave(unittest.TestCase):
    def test_lexicon_merged_into_tts(self) -> None:
        import ru_speech as rs

        table = rs.get_latin_ru()
        self.assertIn("mcp", table)
        self.assertIn("proofpack", table)  # from pronunciation_lexicon_ru.json
        # overrides win over lexicon when both set
        self.assertEqual(table.get("mcp"), "эм си пи")  # pronunciation.json override form

    def test_gallery_thumbs_check(self) -> None:
        import gallery_thumbs as gt

        ok, msg = gt.check()
        self.assertTrue(ok, msg)

    def test_doctor_runs_layout(self) -> None:
        import deck_doctor as dd

        path = ROOT / "decks" / "showcase-before-after.json"
        deck = json.loads(path.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(dd, "OUT_DIR", Path(td)):
                report = dd.diagnose_deck(deck, check_assets=False)
        self.assertTrue(report["ok"], report.get("errors"))
        # layout path exercised (no skip warning)
        self.assertFalse(any("layout_qa skipped" in w for w in report.get("warnings") or []))


if __name__ == "__main__":
    unittest.main()
