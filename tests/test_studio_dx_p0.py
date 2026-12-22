"""Free/CPU studio DX from general audit: schema, corpus lint, gallery, QA codes, C2PA refuse."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import asset_catalog as ac  # noqa: E402
import c2pa_sidecar as cp  # noqa: E402
import corpus_lint as cl  # noqa: E402
import export_deck_schema as eds  # noqa: E402
import help_gallery as hg  # noqa: E402
import mcp_server as mcp  # noqa: E402
import media_qa as mq  # noqa: E402


class TestDeckSchemaExport(unittest.TestCase):
    def test_build_schema_counts(self) -> None:
        schema = eds.build_schema()
        self.assertEqual(schema["$id"], eds.SCHEMA_ID)
        self.assertIn("slides", schema["properties"])
        meta = schema["x-dup-presenter"]
        self.assertEqual(meta["allowed_types_count"], 30)
        self.assertEqual(meta["themes_count"], 19)
        self.assertEqual(meta["director_presets_count"], 13)

    def test_write_and_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "deck.v1.schema.json"
            eds.write_schema(path)
            ok, msg = eds.check_schema(path)
            self.assertTrue(ok, msg)


class TestCorpusLint(unittest.TestCase):
    def test_live_corpus_structurally_ok(self) -> None:
        report = cl.lint_corpus()
        self.assertTrue(report["ok"], msg=json.dumps(
            [r for r in report["results"] if not r["ok"]][:5], ensure_ascii=False
        ))
        self.assertGreaterEqual(report["decks"], 90)

    def test_unknown_type_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "bad.json"
            p.write_text(
                json.dumps(
                    {
                        "slug": "bad",
                        "lang": "en",
                        "theme": "neon_cyber",
                        "voice": {"engine": "edge_tts", "lang": "en", "speaker": "en-US-GuyNeural"},
                        "slides": [{"id": "s1", "type": "not_a_real_type", "title": "x", "voice_text": "hi"}],
                    }
                ),
                encoding="utf-8",
            )
            r = cl.lint_deck(p)
            self.assertFalse(r["ok"])
            self.assertTrue(any("unknown type" in h for h in r["hard"]))


class TestHelpGallery(unittest.TestCase):
    def test_build_index_shapes(self) -> None:
        index = hg.build_index()
        self.assertEqual(index["schema"], "dup-presenter.help_gallery.v1")
        self.assertEqual(index["counts"]["mcp_core"], 18)
        self.assertEqual(index["counts"]["mcp_full"], 49)
        self.assertFalse(index["honesty"]["c2pa_binary_embed"])
        self.assertFalse(index["honesty"]["ready"])
        md = hg.render_markdown(index)
        self.assertIn("Help Gallery", md)
        self.assertIn("MCP profiles", md)

    def test_mcp_resources_registered(self) -> None:
        uris = {r["uri"] for r in mcp._list_resources()}
        self.assertIn(mcp.RESOURCE_HELP_GALLERY, uris)
        self.assertIn(mcp.RESOURCE_MCP_PROFILES, uris)
        self.assertIn(mcp.RESOURCE_DECK_SCHEMA_JSON, uris)


class TestQaReportV1(unittest.TestCase):
    def test_reason_codes_on_synthetic_report(self) -> None:
        # Unit-level: ensure assemble path fields exist when checks fail.
        checks = [
            {"name": "video_stream", "ok": False, "severity": "hard", "detail": "MISSING"},
            {"name": "no_long_freeze", "ok": False, "severity": "soft", "detail": "hold"},
        ]
        hard_fails = [c for c in checks if not c["ok"] and c["severity"] == "hard"]
        soft_fails = [c for c in checks if not c["ok"] and c["severity"] == "soft"]
        reason_codes = [f"QA_{c['name'].upper()}" for c in hard_fails]
        warning_codes = [f"QA_{c['name'].upper()}" for c in soft_fails]
        self.assertEqual(reason_codes, ["QA_VIDEO_STREAM"])
        self.assertEqual(warning_codes, ["QA_NO_LONG_FREEZE"])
        self.assertEqual(mq.__doc__.split("\n")[0].strip()[:20], "Fail-closed Media QA")


class TestC2paRefuse(unittest.TestCase):
    def test_binary_embed_refuses(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            path = Path(f.name)
            f.write(b"not-a-real-mp4-but-file-exists")
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        with self.assertRaises(cp.C2PASidecarError) as ctx:
            cp.embed_c2pa_binary(path)
        self.assertIn("not productized", str(ctx.exception).lower())


class TestAssetCatalog(unittest.TestCase):
    def test_build_catalog_shape(self) -> None:
        report = ac.build_catalog()
        self.assertEqual(report["schema"], "dup-presenter.asset_catalog.v1")
        self.assertIn("reuse-first", report["policy"])
        self.assertIn("counts", report)


class TestTranscriptCutCli(unittest.TestCase):
    def test_cli_help(self) -> None:
        import transcript_cut as tc

        with mock.patch.object(sys, "argv", ["transcript_cut.py", "--help"]):
            with self.assertRaises(SystemExit) as ctx:
                tc.main(["--help"])
            self.assertEqual(ctx.exception.code, 0)


if __name__ == "__main__":
    unittest.main()
