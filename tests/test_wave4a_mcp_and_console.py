"""Wave 4A tests: 6 new MCP tools (schemas + fail-closed behaviour) and console HTTP/health fixes."""

from __future__ import annotations

import http.client
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import console_server  # noqa: E402
import mcp_server  # noqa: E402


SAMPLE_MD = """---
slug: wave4a-md-sample
theme: neon_cyber
aspect: 16:9
lang: en
---
## [hero_3d] Hero Title
tag: OVERVIEW
voice: Short narration line for the opening slide.

## [outro_3d] Closing
voice: Thank you for watching this quick demo.
"""


def _call_mcp(name: str, arguments: dict) -> dict:
    mcp_server.handle_rpc({
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {"protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "test", "version": "0"}},
    })
    resp = mcp_server.handle_rpc({
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    })
    assert resp is not None and "result" in resp, resp
    return resp["result"]


class TestWave4AMcpTools(unittest.TestCase):
    def _assert_output_schema(self, tool_name: str, payload: dict) -> None:
        schema = mcp_server.OUTPUT_SCHEMAS[tool_name]
        jsonschema.validate(instance=payload, schema=schema)

    def test_list_assets_filters_kind_and_skips_tts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            pub = Path(tmp) / "public"
            (pub / "models").mkdir(parents=True)
            (pub / "screens").mkdir(parents=True)
            (pub / "tts").mkdir(parents=True)
            (pub / "models" / "orb.glb").write_bytes(b"glTF" + b"\x00" * 16)
            (pub / "screens" / "shot.png").write_bytes(b"\x89PNG\r\n\x1a\n")
            (pub / "tts" / "s1.wav").write_bytes(b"RIFF")

            with mock.patch.object(mcp_server, "PUBLIC_DIR", pub):
                res_all = _call_mcp("list_assets", {"kind": "all", "limit": 10})
                self.assertFalse(res_all["isError"])
                sc = res_all["structuredContent"]
                self._assert_output_schema("list_assets", sc)
                paths = [a["path"] for a in sc["assets"]]
                self.assertEqual(paths, ["models/orb.glb", "screens/shot.png"])
                self.assertFalse(sc["truncated"])

                res_glb = _call_mcp("list_assets", {"kind": "glb", "limit": 1})
                sc_glb = res_glb["structuredContent"]
                self._assert_output_schema("list_assets", sc_glb)
                self.assertEqual([a["path"] for a in sc_glb["assets"]], ["models/orb.glb"])

                res_trunc = _call_mcp("list_assets", {"kind": "all", "limit": 1})
                self.assertTrue(res_trunc["structuredContent"]["truncated"])
                self.assertEqual(res_trunc["structuredContent"]["total"], 2)

    def test_import_markdown_dry_run_write_and_overwrite_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decks = Path(tmp) / "decks"
            decks.mkdir()
            with mock.patch.object(mcp_server, "DECKS_DIR", decks):
                # Dry-run validates without writing
                res_dry = _call_mcp("import_markdown", {"markdown": SAMPLE_MD, "write": False})
                self.assertFalse(res_dry["isError"], res_dry)
                sc = res_dry["structuredContent"]
                self._assert_output_schema("import_markdown", sc)
                self.assertFalse(sc["written"])
                self.assertEqual(sc["slug"], "wave4a-md-sample")
                self.assertFalse((decks / "wave4a-md-sample.json").exists())

                # Write creates the deck
                res_w = _call_mcp("import_markdown", {"markdown": SAMPLE_MD, "write": True})
                self.assertFalse(res_w["isError"], res_w)
                self.assertTrue(res_w["structuredContent"]["written"])
                self.assertTrue((decks / "wave4a-md-sample.json").is_file())

                # Second write without overwrite refuses fail-closed
                res_conflict = _call_mcp("import_markdown", {"markdown": SAMPLE_MD, "write": True, "overwrite": False})
                self.assertTrue(res_conflict["isError"])

                # Overwrite=True succeeds
                res_ow = _call_mcp("import_markdown", {"markdown": SAMPLE_MD, "write": True, "overwrite": True})
                self.assertFalse(res_ow["isError"])

    def test_translate_deck_refuses_overwrite_before_calling_llm(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            decks = Path(tmp) / "decks"
            decks.mkdir()
            src_deck = {
                "slug": "demo-ru",
                "title": "Demo",
                "theme": "neon_cyber",
                "aspect": "16:9",
                "lang": "ru",
                "slides": [{"id": "s1", "type": "hero_3d", "title": "T", "voice_text": "Hello"}],
            }
            (decks / "demo-ru.json").write_text(json.dumps(src_deck), encoding="utf-8")
            (decks / "demo-en.json").write_text("{}", encoding="utf-8")

            called = False

            def _fake_translate(*args, **kwargs):
                nonlocal called
                called = True
                return {**src_deck, "slug": "demo-en", "lang": "en"}

            with mock.patch.object(mcp_server, "DECKS_DIR", decks), mock.patch.object(
                mcp_server, "translate_deck_obj", side_effect=_fake_translate
            ):
                res_refuse = _call_mcp(
                    "translate_deck",
                    {"deck": "decks/demo-ru.json", "target_lang": "en", "write": True, "overwrite": False},
                )
                self.assertTrue(res_refuse["isError"])
                self.assertFalse(called, "LLM must not be invoked when overwrite is refused")

                res_ok = _call_mcp(
                    "translate_deck",
                    {"deck": "decks/demo-ru.json", "target_lang": "en", "write": True, "overwrite": True},
                )
                self.assertFalse(res_ok["isError"], res_ok)
                self.assertTrue(called)
                sc = res_ok["structuredContent"]
                self._assert_output_schema("translate_deck", sc)
                self.assertEqual(sc["slug"], "demo-en")
                self.assertTrue(sc["written"])

    def test_storyboard_status_returns_structured_view_and_rejects_bad_slug(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            decks = root / "decks"
            decks.mkdir()
            (decks / "sample-deck.json").write_text(
                json.dumps(
                    {
                        "slug": "sample-deck",
                        "title": "Sample",
                        "theme": "neon_cyber",
                        "aspect": "16:9",
                        "lang": "en",
                        "slides": [{"id": "s1", "type": "hero_3d", "title": "Hi", "voice_text": "Hello"}],
                    }
                ),
                encoding="utf-8",
            )
            with mock.patch.object(mcp_server, "ROOT", root):
                res = _call_mcp("storyboard_status", {"slug": "sample-deck"})
                self.assertFalse(res["isError"], res)
                sc = res["structuredContent"]
                self._assert_output_schema("storyboard_status", sc)
                self.assertEqual(sc["slug"], "sample-deck")

                bad = _call_mcp("storyboard_status", {"slug": "../etc/passwd"})
                self.assertTrue(bad["isError"])

    def test_merge_videos_fail_closed_checks_and_success(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            out_dir = root / "out"
            out_dir.mkdir()
            (out_dir / "part1.mp4").write_bytes(b"mp4-1")
            (out_dir / "part2.mp4").write_bytes(b"mp4-2")
            (out_dir / "existing.mp4").write_bytes(b"old")

            def _fake_merge(out_slug: str, clips: list[str]) -> Path:
                p = out_dir / f"{out_slug}.mp4"
                p.write_bytes(b"merged-bytes")
                return p

            with mock.patch.object(mcp_server, "ROOT", root), mock.patch.object(
                mcp_server, "merge_mp4_videos", side_effect=_fake_merge
            ):
                # Missing input fails closed
                res_missing = _call_mcp("merge_videos", {"out_slug": "joined", "clip_slugs": ["part1", "nope"]})
                self.assertTrue(res_missing["isError"])

                # Existing output refused unless overwrite=true
                res_exists = _call_mcp("merge_videos", {"out_slug": "existing", "clip_slugs": ["part1", "part2"]})
                self.assertTrue(res_exists["isError"])

                # Valid merge succeeds and matches outputSchema
                res_ok = _call_mcp("merge_videos", {"out_slug": "joined", "clip_slugs": ["part1", "part2"]})
                self.assertFalse(res_ok["isError"], res_ok)
                sc = res_ok["structuredContent"]
                self._assert_output_schema("merge_videos", sc)
                self.assertEqual(sc["out_slug"], "joined")
                self.assertEqual(sc["bytes"], len(b"merged-bytes"))

    def test_render_slide_clip_validation_and_mp4_gif_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "decks").mkdir()
            (root / "out").mkdir()
            deck = {
                "slug": "clip-demo",
                "title": "Clip Demo",
                "theme": "neon_cyber",
                "aspect": "16:9",
                "lang": "en",
                "slides": [{"id": "s1", "type": "hero_3d", "title": "Hero", "voice_text": "Hello world."}],
            }
            deck_path = root / "decks" / "clip-demo.json"
            deck_path.write_text(json.dumps(deck), encoding="utf-8")

            def _fake_run(cmd, **kwargs):
                (root / "out" / "clip-demo_s1_draft.mp4").write_bytes(b"fake-mp4-data")
                return mock.Mock(returncode=0, stdout="ok", stderr="")

            def _fake_gif(mp4_path: Path, gif_path: Path, *, fps: int, width: int) -> Path:
                gif_path.write_bytes(b"GIF89a-fake")
                return gif_path

            with mock.patch.object(mcp_server, "ROOT", root), mock.patch.object(
                mcp_server, "_require_render_toolchain", return_value=None
            ), mock.patch.object(mcp_server, "find_ffmpeg_bin", return_value="ffmpeg"), mock.patch.object(
                mcp_server.subprocess, "run", side_effect=_fake_run
            ), mock.patch.object(mcp_server, "_mp4_to_gif", side_effect=_fake_gif):
                # Unknown slide_id fails closed
                bad_slide = _call_mcp("render_slide_clip", {"deck": str(deck_path), "slide_id": "s99"})
                self.assertTrue(bad_slide["isError"])

                # MP4 clip
                res_mp4 = _call_mcp("render_slide_clip", {"deck": str(deck_path), "slide_id": "s1", "format": "mp4"})
                self.assertFalse(res_mp4["isError"], res_mp4)
                sc_mp4 = res_mp4["structuredContent"]
                self._assert_output_schema("render_slide_clip", sc_mp4)
                self.assertEqual(sc_mp4["format"], "mp4")
                self.assertTrue(sc_mp4["path"].endswith("clip-demo_s1_draft.mp4"))

                # GIF clip
                res_gif = _call_mcp("render_slide_clip", {"deck": str(deck_path), "slide_id": "s1", "format": "gif"})
                self.assertFalse(res_gif["isError"], res_gif)
                sc_gif = res_gif["structuredContent"]
                self._assert_output_schema("render_slide_clip", sc_gif)
                self.assertEqual(sc_gif["format"], "gif")
                self.assertTrue(sc_gif["path"].endswith("clip-demo_s1_draft.gif"))


class TestConsoleHealthAndStaticNoDoubleResponse(unittest.TestCase):
    def test_static_asset_does_not_write_second_404_response_and_health_works(self) -> None:
        """Regression: ConsoleHandler.do_GET must return after _send_asset so keep-alive connections stay clean."""
        server = console_server._DupConsoleServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
            # 1. Static asset request
            conn.request("GET", "/static/console_app.js")
            r1 = conn.getresponse()
            body1 = r1.read()
            self.assertEqual(r1.status, 200)
            self.assertGreater(len(body1), 1000)

            # 2. Immediately reuse the same connection: before the fix, a stray 404 corrupted the stream.
            conn.request("GET", "/api/health")
            r2 = conn.getresponse()
            body2 = json.loads(r2.read().decode("utf-8"))
            self.assertEqual(r2.status, 200)
            self.assertTrue(body2["ok"])
            self.assertEqual(body2["product"], "DUP Presenter Console")
            self.assertEqual(body2["version"], console_server.CONSOLE_VERSION)
            self.assertTrue(body2["routes_v2"])
            self.assertIsInstance(body2["pid"], int)
            conn.close()
        finally:
            server.shutdown()
            server.server_close()

    def test_replace_existing_console_ignores_foreign_service(self) -> None:
        """--replace-existing must never terminate a process that is not DUP Presenter Console."""
        with mock.patch.object(console_server, "_probe_existing_console", return_value=None), mock.patch.object(
            console_server.subprocess, "run"
        ) as run_mock:
            console_server._replace_existing_console(8790)
            run_mock.assert_not_called()


if __name__ == "__main__":
    unittest.main()
