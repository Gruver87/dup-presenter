"""MCP 2025-11-25 surface: version negotiation, outputSchema/structuredContent, slide edits,
resources, prompts and inline stills. Real handler output is validated against the declared schemas."""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import mcp_server  # noqa: E402
import slide_edit  # noqa: E402

SOURCE_DECK = ROOT / "decks" / "studio-universal-demo-v2.json"


def _rpc(method: str, params: dict | None = None, req_id: int = 1) -> dict | None:
    return mcp_server.handle_rpc({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params or {}})


def _call(name: str, arguments: dict) -> dict:
    # Every argument a test sends must be declared in the tool's inputSchema (clients validate it).
    tool = next(t for t in mcp_server.TOOLS if t["name"] == name)
    errors = sorted(Draft202012Validator(tool["inputSchema"]).iter_errors(arguments), key=str)
    assert errors == [], f"{name} arguments violate inputSchema: {errors[:2]}"
    resp = _rpc("tools/call", {"name": name, "arguments": arguments})
    assert resp is not None
    return resp["result"]


class _SessionTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._saved_protocol = mcp_server._SESSION["protocol"]
        mcp_server._SESSION["protocol"] = "2025-11-25"
        self.tmp = Path(tempfile.mkdtemp(prefix="dup_mcp_test_"))
        self.decks = self.tmp / "decks"
        self.decks.mkdir()
        self._patch = mock.patch.object(mcp_server, "DECKS_DIR", self.decks)
        self._patch.start()

    def tearDown(self) -> None:
        self._patch.stop()
        mcp_server._SESSION["protocol"] = self._saved_protocol
        shutil.rmtree(self.tmp, ignore_errors=True)

    def copy_deck(self, name: str = "test-deck.json") -> Path:
        dst = self.decks / name
        shutil.copyfile(SOURCE_DECK, dst)
        return dst

    def assert_matches_schema(self, tool: str, structured: dict) -> None:
        schema = mcp_server.OUTPUT_SCHEMAS[tool]
        errors = sorted(Draft202012Validator(schema).iter_errors(structured), key=str)
        self.assertEqual(errors, [], f"{tool} structuredContent violates outputSchema: {errors[:2]}")


class ProtocolNegotiationTests(_SessionTestCase):
    def test_echoes_supported_versions(self) -> None:
        for version in ("2025-11-25", "2024-11-05"):
            resp = _rpc("initialize", {"protocolVersion": version})
            self.assertEqual(resp["result"]["protocolVersion"], version)
            self.assertEqual(mcp_server._SESSION["protocol"], version)

    def test_unknown_version_gets_latest_supported(self) -> None:
        resp = _rpc("initialize", {"protocolVersion": "2099-01-01"})
        self.assertEqual(resp["result"]["protocolVersion"], "2025-11-25")

    def test_capabilities_declare_resources_and_prompts(self) -> None:
        caps = _rpc("initialize", {"protocolVersion": "2025-11-25"})["result"]["capabilities"]
        self.assertEqual(set(caps), {"tools", "resources", "prompts", "tasks"})

    def test_outputschema_only_sent_on_2025_protocol(self) -> None:
        mcp_server._SESSION["protocol"] = "2024-11-05"
        tools = _rpc("tools/list")["result"]["tools"]
        self.assertFalse(any("outputSchema" in t for t in tools))
        mcp_server._SESSION["protocol"] = "2025-11-25"
        tools = _rpc("tools/list")["result"]["tools"]
        self.assertTrue(any("outputSchema" in t for t in tools))

    def test_notifications_get_no_response(self) -> None:
        self.assertIsNone(mcp_server.handle_rpc({"jsonrpc": "2.0", "method": "notifications/cancelled"}))

    def test_unknown_method_is_method_not_found(self) -> None:
        resp = _rpc("no/such/method")
        self.assertEqual(resp["error"]["code"], -32601)

    def test_non_object_request_over_stdio_is_rejected_not_crashing(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS_DIR / "mcp_server.py")],
            input="[]\n", capture_output=True, text=True, encoding="utf-8", timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout.strip())["error"]["code"], -32600)


class OutputSchemaTests(_SessionTestCase):
    def test_every_declared_schema_is_valid_json_schema(self) -> None:
        for name, schema in mcp_server.OUTPUT_SCHEMAS.items():
            Draft202012Validator.check_schema(schema)
            self.assertIn(name, {t["name"] for t in mcp_server.TOOLS})

    def test_list_decks_structured_content_matches_schema(self) -> None:
        result = _call("list_decks", {})
        self.assertFalse(result["isError"])
        self.assert_matches_schema("list_decks", result["structuredContent"])

    def test_deck_doctor_structured_content_matches_schema(self) -> None:
        # deck_doctor resolves paths against the repo root (read-only), so use the real demo deck.
        result = _call("deck_doctor", {"deck": "decks/studio-universal-demo-v2.json"})
        self.assertIn("structuredContent", result)
        self.assert_matches_schema("deck_doctor", result["structuredContent"])

    def test_text_content_still_present_for_older_clients(self) -> None:
        result = _call("list_decks", {})
        self.assertEqual(result["content"][0]["type"], "text")
        self.assertEqual(json.loads(result["content"][0]["text"]), result["structuredContent"])

    def test_no_structured_content_on_old_protocol(self) -> None:
        mcp_server._SESSION["protocol"] = "2024-11-05"
        result = _call("list_decks", {})
        self.assertNotIn("structuredContent", result)


class SlideEditToolTests(_SessionTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.path = self.copy_deck()
        self.original = json.loads(self.path.read_text(encoding="utf-8"))
        self.ids = [s["id"] for s in self.original["slides"]]

    def _disk(self) -> dict:
        return json.loads(self.path.read_text(encoding="utf-8"))

    def test_get_slide_returns_slide_and_matches_schema(self) -> None:
        result = _call("get_slide", {"deck": "decks/test-deck.json", "slide_id": self.ids[1]})
        self.assertFalse(result["isError"], result["content"])
        sc = result["structuredContent"]
        self.assertEqual(sc["index"], 1)
        self.assertEqual(sc["slide"]["id"], self.ids[1])
        self.assert_matches_schema("get_slide", sc)

    def test_update_dry_run_does_not_touch_file(self) -> None:
        before = self.path.read_bytes()
        title_key = "title" if "title" in self.original["slides"][0] else "voice_text"
        result = _call("update_slide", {
            "deck": "decks/test-deck.json", "slide_id": self.ids[0],
            "patch": {title_key: "Проверка правки"}, "write": False,
        })
        self.assertFalse(result["isError"], result["content"])
        self.assertFalse(result["structuredContent"]["written"])
        self.assertEqual(self.path.read_bytes(), before)
        self.assert_matches_schema("update_slide", result["structuredContent"])

    def test_update_write_saves_and_keeps_other_slides(self) -> None:
        title_key = "title" if "title" in self.original["slides"][0] else "voice_text"
        result = _call("update_slide", {
            "deck": "decks/test-deck.json", "slide_id": self.ids[0],
            "patch": {title_key: "Проверка правки"}, "write": True,
        })
        self.assertFalse(result["isError"], result["content"])
        disk = self._disk()
        self.assertEqual(disk["slides"][0][title_key], "Проверка правки")
        self.assertEqual(disk["slides"][1:], self.original["slides"][1:])
        self.assertEqual(disk["slug"], self.original["slug"])

    def test_update_refuses_to_change_id(self) -> None:
        result = _call("update_slide", {
            "deck": "decks/test-deck.json", "slide_id": self.ids[0],
            "patch": {"id": "renamed"}, "write": True,
        })
        self.assertTrue(result["isError"])
        self.assertEqual(self._disk(), self.original)

    def test_invalid_result_is_refused_and_file_unchanged(self) -> None:
        result = _call("update_slide", {
            "deck": "decks/test-deck.json", "slide_id": self.ids[0],
            "patch": {"type": "definitely_not_a_slide_type"}, "write": True,
        })
        self.assertTrue(result["isError"])
        self.assertEqual(self._disk(), self.original)

    def test_insert_after_and_duplicate_refusal(self) -> None:
        new_slide = copy.deepcopy(self.original["slides"][0])
        new_slide["id"] = "s_inserted"
        result = _call("insert_slide", {
            "deck": "decks/test-deck.json", "slide": new_slide,
            "after_id": self.ids[0], "write": True,
        })
        self.assertFalse(result["isError"], result["content"])
        self.assertEqual(result["structuredContent"]["slide_ids"][1], "s_inserted")
        self.assert_matches_schema("insert_slide", result["structuredContent"])

        dup = _call("insert_slide", {"deck": "decks/test-deck.json", "slide": new_slide, "write": True})
        self.assertTrue(dup["isError"])
        self.assertIn("already exists", dup["content"][0]["text"])

    def test_remove_returns_removed_slide_and_refuses_last(self) -> None:
        result = _call("remove_slide", {"deck": "decks/test-deck.json", "slide_id": self.ids[-1], "write": True})
        self.assertFalse(result["isError"], result["content"])
        self.assertEqual(result["structuredContent"]["removed_slide_id"], self.ids[-1])
        self.assert_matches_schema("remove_slide", result["structuredContent"])

        single = copy.deepcopy(self.original)
        single["slides"] = single["slides"][:1]
        self.path.write_text(json.dumps(single, ensure_ascii=False), encoding="utf-8")
        refused = _call("remove_slide", {"deck": "decks/test-deck.json", "slide_id": single["slides"][0]["id"], "write": True})
        self.assertTrue(refused["isError"])
        self.assertEqual(self._disk(), single)

    def test_move_reorders_and_validates_index(self) -> None:
        result = _call("move_slide", {"deck": "decks/test-deck.json", "slide_id": self.ids[0], "to_index": 2, "write": True})
        self.assertFalse(result["isError"], result["content"])
        self.assertEqual(self._disk()["slides"][2]["id"], self.ids[0])
        self.assert_matches_schema("move_slide", result["structuredContent"])

        bad = _call("move_slide", {"deck": "decks/test-deck.json", "slide_id": self.ids[0], "to_index": 99})
        self.assertTrue(bad["isError"])

    def test_deck_path_traversal_is_refused(self) -> None:
        for deck in ("../decks/test-deck.json", "decks/../../x.json", "C:/evil.json", "decks/sub/x.json", "notes.txt"):
            result = _call("get_slide", {"deck": deck, "slide_id": self.ids[0]})
            self.assertTrue(result["isError"], f"{deck} must be refused")

    def test_unknown_slide_id_is_refused(self) -> None:
        result = _call("get_slide", {"deck": "decks/test-deck.json", "slide_id": "no-such-slide"})
        self.assertTrue(result["isError"])


class ResourceAndPromptTests(_SessionTestCase):
    def test_resources_list_contains_catalogs_and_decks(self) -> None:
        self.copy_deck()
        uris = {r["uri"] for r in _rpc("resources/list")["result"]["resources"]}
        self.assertIn(mcp_server.RESOURCE_THEMES, uris)
        self.assertIn(mcp_server.RESOURCE_TEMPLATES, uris)
        self.assertIn(mcp_server.RESOURCE_DECK_SCHEMA, uris)
        self.assertIn("dup://decks/test-deck.json", uris)

    def test_read_themes_matches_catalog(self) -> None:
        resp = _rpc("resources/read", {"uri": mcp_server.RESOURCE_THEMES})
        text = resp["result"]["contents"][0]["text"]
        ids = [t["id"] for t in json.loads(text)]
        self.assertIn("neon_cyber", ids)
        self.assertEqual(len(ids), len(set(ids)))

    def test_read_deck_resource_returns_file_text(self) -> None:
        self.copy_deck()
        resp = _rpc("resources/read", {"uri": "dup://decks/test-deck.json"})
        self.assertEqual(json.loads(resp["result"]["contents"][0]["text"])["slug"], json.loads(SOURCE_DECK.read_text(encoding="utf-8"))["slug"])

    def test_unknown_and_traversal_resources_are_not_found(self) -> None:
        for uri in ("dup://nope", "dup://decks/../../secret.json", "dup://decks/missing.json", "file:///etc/passwd"):
            resp = _rpc("resources/read", {"uri": uri})
            self.assertEqual(resp["error"]["code"], -32002, uri)

    def test_prompts_list_and_get(self) -> None:
        names = {p["name"] for p in _rpc("prompts/list")["result"]["prompts"]}
        self.assertEqual(names, {"create-product-video", "audit-and-fix", "make-short"})
        resp = _rpc("prompts/get", {"name": "audit-and-fix", "arguments": {"deck": "decks/x.json", "repo": "C:/src/p"}})
        text = resp["result"]["messages"][0]["content"]["text"]
        self.assertIn("audit_deck_claims", text)
        self.assertIn("C:/src/p", text)

    def test_prompt_missing_required_argument_is_invalid_params(self) -> None:
        resp = _rpc("prompts/get", {"name": "audit-and-fix", "arguments": {"deck": "decks/x.json"}})
        self.assertEqual(resp["error"]["code"], -32602)
        unknown = _rpc("prompts/get", {"name": "nope"})
        self.assertEqual(unknown["error"]["code"], -32602)


class PreviewStillsImageTests(_SessionTestCase):
    def setUp(self) -> None:
        super().setUp()
        self.deck_path = self.copy_deck()
        self.slug = json.loads(self.deck_path.read_text(encoding="utf-8"))["slug"]
        self.out_root = self.tmp / "root"
        self.stills = self.out_root / "out" / f"{self.slug}_stills"
        self.stills.mkdir(parents=True)
        # Real 1920x1080 PNGs: the server downscales them, so the fixtures must decode.
        from PIL import Image

        for name, colour in (("s1.png", (200, 30, 30)), ("s2.png", (30, 200, 30))):
            Image.new("RGB", (1920, 1080), colour).save(self.stills / name, format="PNG")
        self._root_patch = mock.patch.object(mcp_server, "ROOT", self.out_root)
        self._root_patch.start()
        self._run_patch = mock.patch.object(
            mcp_server.subprocess, "run",
            return_value=subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr=""),
        )
        self._run_mock = self._run_patch.start()
        # Toolchain presence is environment-specific; these tests cover the output path only.
        self._toolchain_patch = mock.patch.object(mcp_server, "_require_render_toolchain", lambda: None)
        self._toolchain_patch.start()

    def tearDown(self) -> None:
        self._toolchain_patch.stop()
        self._run_patch.stop()
        self._root_patch.stop()
        super().tearDown()

    def test_refuses_clearly_when_node_is_missing(self) -> None:
        self._toolchain_patch.stop()
        try:
            with mock.patch.object(mcp_server.shutil, "which", return_value=None):
                result = _call("preview_stills", {"deck": str(self.deck_path)})
        finally:
            self._toolchain_patch.start()
        self.assertTrue(result["isError"])
        self.assertIn("no `node` on PATH", result["content"][0]["text"])
        self._run_mock.assert_not_called()

    def test_default_returns_no_images(self) -> None:
        result = _call("preview_stills", {"deck": str(self.deck_path)})
        self.assertFalse(result["isError"], result["content"])
        self.assertEqual([c["type"] for c in result["content"]], ["text"])
        self.assertEqual(result["structuredContent"]["images_included"], 0)
        self.assert_matches_schema("preview_stills", result["structuredContent"])

    def test_include_images_inlines_png_blocks(self) -> None:
        result = _call("preview_stills", {"deck": str(self.deck_path), "include_images": True})
        self.assertFalse(result["isError"], result["content"])
        images = [c for c in result["content"] if c["type"] == "image"]
        self.assertEqual(len(images), 2)
        self.assertEqual(images[0]["mimeType"], "image/png")
        self.assertNotIn("_image_blobs", result["structuredContent"])
        self.assertEqual(result["structuredContent"]["images_included"], 2)
        self.assert_matches_schema("preview_stills", result["structuredContent"])

    def test_inlined_images_are_downscaled_to_preview_size(self) -> None:
        import base64
        import io

        from PIL import Image

        result = _call("preview_stills", {"deck": str(self.deck_path), "include_images": True})
        png = base64.b64decode(next(c for c in result["content"] if c["type"] == "image")["data"])
        with Image.open(io.BytesIO(png)) as im:
            self.assertEqual(im.size, (1280, 720))

    def test_oversized_png_is_omitted_and_reported(self) -> None:
        with mock.patch.object(mcp_server, "MAX_PREVIEW_IMAGE_BYTES", 50):
            result = _call("preview_stills", {"deck": str(self.deck_path), "include_images": True})
        self.assertEqual([c for c in result["content"] if c["type"] == "image"], [])
        self.assertEqual(result["structuredContent"]["images_omitted"], 2)


class SlideEditModuleTests(unittest.TestCase):
    """Direct checks on slide_edit: purity and atomic write behaviour."""

    def test_edits_do_not_mutate_input(self) -> None:
        deck = json.loads(SOURCE_DECK.read_text(encoding="utf-8"))
        snapshot = copy.deepcopy(deck)
        self.assertGreater(len(deck["slides"]), 1, "fixture needs at least two slides")
        moved = slide_edit.move_slide(deck, deck["slides"][0]["id"], 1)
        self.assertEqual(deck, snapshot)
        self.assertNotEqual(moved["slides"], snapshot["slides"])

    def test_resolve_deck_file_accepts_bare_and_decks_prefixed_names(self) -> None:
        decks_dir = ROOT / "decks"
        self.assertEqual(slide_edit.resolve_deck_file(decks_dir, "studio-universal-demo-v2.json").name, "studio-universal-demo-v2.json")
        self.assertEqual(slide_edit.resolve_deck_file(decks_dir, "decks/studio-universal-demo-v2.json").name, "studio-universal-demo-v2.json")


if __name__ == "__main__":
    unittest.main()
