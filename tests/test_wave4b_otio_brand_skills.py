"""Wave 4B tests: OpenTimelineIO (.otio) export, Brand Kits, Agent Skills, and MCP tools."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import brand_kits  # noqa: E402
import build_deck  # noqa: E402
import export_otio  # noqa: E402
import mcp_server  # noqa: E402
from dup_presenter import cli as dup_cli  # noqa: E402


def _call_mcp(name: str, arguments: dict) -> dict:
    mcp_server.handle_rpc(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "test-wave4b", "version": "0"},
            },
        }
    )
    resp = mcp_server.handle_rpc(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )
    assert resp is not None and "result" in resp, resp
    return resp["result"]


def _sample_deck(slug: str = "wave4b-demo") -> dict:
    return {
        "slug": slug,
        "lang": "en",
        "slides": [
            {
                "id": "s1",
                "type": "hero_3d",
                "title": "Opening",
                "voice_text": "Welcome to DUP Presenter.",
                "duration_sec": 4,
            },
            {
                "id": "s2",
                "type": "outro_3d",
                "title": "Finish",
                "voice_text": "Try it locally today.",
                "duration_sec": 3,
            },
        ],
    }


class TestOpenTimelineIOExport(unittest.TestCase):
    def test_resolved_export_builds_valid_otio_with_media_transitions_and_markers(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            deck_path = t / "decks" / "demo.json"
            out_dir = t / "out"
            pub_dir = t / "public"
            res_path = t / "src" / "generated" / "deck_resolved.json"
            for d in (deck_path.parent, out_dir, pub_dir / "voice", res_path.parent):
                d.mkdir(parents=True)

            deck = _sample_deck("demo")
            deck_bytes = (json.dumps(deck, indent=2) + "\n").encode("utf-8")
            deck_path.write_bytes(deck_bytes)
            sha = hashlib.sha256(deck_bytes).hexdigest()

            (out_dir / "demo.mp4").write_bytes(b"fake-mp4")
            (pub_dir / "voice" / "demo_s1.wav").write_bytes(b"RIFF")
            (pub_dir / "voice" / "demo_bg.wav").write_bytes(b"RIFF")

            resolved = {
                "slug": "demo",
                "title": "Demo Film",
                "lang": "en",
                "theme": "quantum_ledger",
                "aspect": "16:9",
                "fps": 30,
                "transition_style": "fade",
                "transition_frames": 12,
                "total_frames": 210,
                "ambient_file": "voice/demo_bg.wav",
                "source_deck_sha256": sha,
                "slides": [
                    {
                        "id": "s1",
                        "type": "hero_3d",
                        "title": "Opening",
                        "voice_text": "Welcome.",
                        "start_sec": 0.0,
                        "duration_sec": 4.0,
                        "voice_delay_sec": 0.5,
                        "voice_file": "voice/demo_s1.wav",
                    },
                    {
                        "id": "s2",
                        "type": "outro_3d",
                        "title": "Finish",
                        "voice_text": "Goodbye.",
                        "start_sec": 4.0,
                        "duration_sec": 3.0,
                        "voice_delay_sec": 0.0,
                        "voice_file": "voice/missing_s2.wav",
                    },
                ],
            }
            res_path.write_text(json.dumps(resolved), encoding="utf-8")

            res = export_otio.export_otio(
                deck_path,
                resolved_path=res_path,
                out_dir=out_dir,
                public_dir=pub_dir,
                require_resolved=True,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["timing_source"], "resolved")
            self.assertTrue(res["rendered_mp4_linked"])
            self.assertEqual(res["tracks"], 3)
            self.assertEqual(res["video_clips"], 2)
            self.assertEqual(res["audio_clips"], 2)
            self.assertEqual(res["markers"], 2)

            doc = json.loads(Path(res["path"]).read_text(encoding="utf-8"))
            export_otio.validate_otio_document(doc)

            v_track, a1_track, a2_track = doc["tracks"]["children"]
            self.assertEqual(v_track["kind"], "Video")
            self.assertEqual([c["OTIO_SCHEMA"] for c in v_track["children"]], ["Clip.2", "Transition.1", "Clip.2"])
            self.assertEqual(v_track["children"][0]["media_references"]["DEFAULT_MEDIA"]["OTIO_SCHEMA"], "ExternalReference.1")
            self.assertTrue(v_track["children"][0]["media_references"]["DEFAULT_MEDIA"]["target_url"].startswith("file://"))

            # A1 must have leading Gap.1 for 0.5s voice_delay_sec on s1
            self.assertEqual(a1_track["children"][0]["OTIO_SCHEMA"], "Gap.1")
            self.assertEqual(a1_track["children"][1]["media_references"]["DEFAULT_MEDIA"]["OTIO_SCHEMA"], "ExternalReference.1")
            self.assertEqual(a1_track["children"][2]["media_references"]["DEFAULT_MEDIA"]["OTIO_SCHEMA"], "MissingReference.1")
            self.assertEqual(a2_track["kind"], "Audio")

            # Overwrite refused unless overwrite=True
            with self.assertRaises(export_otio.OTIOExportError):
                export_otio.export_otio(deck_path, resolved_path=res_path, out_dir=out_dir, public_dir=pub_dir)

            res2 = export_otio.export_otio(
                deck_path, resolved_path=res_path, out_dir=out_dir, public_dir=pub_dir, overwrite=True
            )
            self.assertTrue(res2["ok"])

    def test_stale_resolved_is_never_mixed_in_and_require_resolved_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            deck_path = t / "demo.json"
            res_path = t / "deck_resolved.json"
            deck_path.write_text(json.dumps(_sample_deck("demo")), encoding="utf-8")
            # Resolved belongs to a different deck SHA
            res_path.write_text(
                json.dumps({"slug": "demo", "source_deck_sha256": "0" * 64, "slides": []}),
                encoding="utf-8",
            )

            with self.assertRaises(export_otio.OTIOExportError):
                export_otio.build_otio_timeline(deck_path, resolved_path=res_path, require_resolved=True)

            doc, summary = export_otio.build_otio_timeline(deck_path, resolved_path=res_path, require_resolved=False)
            export_otio.validate_otio_document(doc)
            self.assertEqual(summary["timing_source"], "estimated")
            self.assertFalse(summary["rendered_mp4_linked"])


class TestBrandKits(unittest.TestCase):
    def test_builtin_brand_kits_are_valid_and_produce_valid_decks(self) -> None:
        kits = brand_kits.list_brand_kits()
        ids = {k["id"] for k in kits}
        self.assertTrue({"dup-labs", "investor-clean", "dev-launch", "saas-clean"}.issubset(ids))
        for kit in kits:
            applied, changes = brand_kits.apply_brand_kit(_sample_deck(), kit["id"])
            self.assertEqual(applied["brand_kit"], kit["id"])
            self.assertTrue(changes)
            build_deck.validate_deck(applied, check_assets=False)

    def test_resolve_brand_kit_preserves_explicit_keys_and_fills_outro(self) -> None:
        raw = _sample_deck("explicit-test")
        raw["brand_kit"] = "dup-labs"
        raw["theme"] = "minimal_light"  # explicit choice must win
        resolved = build_deck.resolve_brand_kit(raw)
        self.assertEqual(resolved["theme"], "minimal_light")
        self.assertEqual(resolved["brand"], "DUP LABS")
        self.assertEqual(resolved["caption_style"], "karaoke")
        self.assertIn("github.com/Gruver87/dup-presenter", resolved["slides"][1]["url"])

    def test_unknown_and_traversal_brand_kit_fail_closed(self) -> None:
        with self.assertRaises(brand_kits.BrandKitError):
            brand_kits.load_brand_kit("nonexistent-brand")
        with self.assertRaises(brand_kits.BrandKitError):
            brand_kits.load_brand_kit("../pronunciation")
        bad_deck = _sample_deck()
        bad_deck["brand_kit"] = "does-not-exist"
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(bad_deck, check_assets=False)


class TestWave4BMcpToolsAndSkills(unittest.TestCase):
    def _assert_output_schema(self, tool_name: str, payload: dict) -> None:
        jsonschema.validate(instance=payload, schema=mcp_server.OUTPUT_SCHEMAS[tool_name])

    def test_mcp_list_brands_apply_brand_kit_and_export_otio(self) -> None:
        # 1. list_brands
        res_brands = _call_mcp("list_brands", {})
        self.assertFalse(res_brands["isError"], res_brands)
        sc_b = res_brands["structuredContent"]
        self._assert_output_schema("list_brands", sc_b)
        self.assertGreaterEqual(sc_b["count"], 3)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            decks = root / "decks"
            out_dir = root / "out"
            pub_dir = root / "public"
            cfg_brands = root / "config" / "brands"
            for d in (decks, out_dir, pub_dir, cfg_brands):
                d.mkdir(parents=True)
            for src in (ROOT / "config" / "brands").glob("*.json"):
                (cfg_brands / src.name).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")

            deck_path = decks / "mcp-4b.json"
            deck_path.write_text(json.dumps(_sample_deck("mcp-4b")), encoding="utf-8")

            with mock.patch.object(mcp_server, "ROOT", root), mock.patch.object(
                mcp_server, "DECKS_DIR", decks
            ), mock.patch.object(mcp_server, "PUBLIC_DIR", pub_dir):
                # 2. apply_brand_kit dry-run does not modify disk
                res_dry = _call_mcp("apply_brand_kit", {"deck": "decks/mcp-4b.json", "brand_kit": "dup-labs", "write": False})
                self.assertFalse(res_dry["isError"], res_dry)
                sc_dry = res_dry["structuredContent"]
                self._assert_output_schema("apply_brand_kit", sc_dry)
                self.assertFalse(sc_dry["written"])
                self.assertNotIn("brand_kit", json.loads(deck_path.read_text(encoding="utf-8")))

                # 3. apply_brand_kit write=True persists atomically
                res_w = _call_mcp("apply_brand_kit", {"deck": "decks/mcp-4b.json", "brand_kit": "dup-labs", "write": True})
                self.assertFalse(res_w["isError"], res_w)
                self._assert_output_schema("apply_brand_kit", res_w["structuredContent"])
                saved = json.loads(deck_path.read_text(encoding="utf-8"))
                self.assertEqual(saved["brand_kit"], "dup-labs")
                self.assertEqual(saved["theme"], "quantum_ledger")

                # 4. export_otio writes valid .otio and enforces overwrite=False
                res_otio = _call_mcp("export_otio", {"deck": "decks/mcp-4b.json"})
                self.assertFalse(res_otio["isError"], res_otio)
                sc_otio = res_otio["structuredContent"]
                self._assert_output_schema("export_otio", sc_otio)
                self.assertTrue(Path(sc_otio["path"]).is_file())

                res_otio_dup = _call_mcp("export_otio", {"deck": "decks/mcp-4b.json", "overwrite": False})
                self.assertTrue(res_otio_dup["isError"])

    def test_agent_skills_files_exist_and_are_bundled(self) -> None:
        skill_md = ROOT / "skills" / "dup-presenter" / "SKILL.md"
        self.assertTrue(skill_md.is_file())
        text = skill_md.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: dup-presenter\n"))
        # Every MCP tool must be named accurately in SKILL.md (prevents stale tool-name drift)
        for tool in mcp_server.TOOLS:
            self.assertIn(f"`{tool['name']}`", text, f"SKILL.md missing MCP tool {tool['name']!r}")
        for rule in (
            "agent-video-factory.md",
            "deck-schema.md",
            "visual-qa.md",
            "nle-otio-workflow.md",
        ):
            self.assertTrue((ROOT / "skills" / "dup-presenter" / "rules" / rule).is_file(), rule)
        self.assertIn("skills", dup_cli.CODE_DIRS)


if __name__ == "__main__":
    unittest.main()
