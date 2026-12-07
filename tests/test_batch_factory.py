"""Tests for Wave 6C Multi-Lang Batch Factory (scripts/batch_factory.py) and MCP tool."""

from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import batch_factory as bf  # noqa: E402
import mcp_server  # noqa: E402

RADAR_DECK = ROOT / "decks" / "radar-pro.json"
CINEMA_DECK = ROOT / "decks" / "cinema-stage-demo.json"


class TestBatchFactory(unittest.TestCase):
    def test_dry_run_plans_multilang_and_reuses_sibling_without_writing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "batch_plan"
            res = bf.run_batch_factory(
                RADAR_DECK,
                langs=["ru", "en"],
                dry_run=True,
                out_root=out_dir,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["dry_run"])
            self.assertEqual(res["requested_langs"], ["ru", "en"])
            self.assertEqual(res["artifacts_count"], 0)
            self.assertFalse(out_dir.exists())
            statuses = {v["lang"]: v["source_status"] for v in res["variants"]}
            self.assertEqual(statuses["ru"], "source")
            self.assertEqual(statuses["en"], "reused_sibling")

    def test_write_mode_produces_shorts_otio_covers_and_sha256_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "batch_out"
            res = bf.run_batch_factory(
                RADAR_DECK,
                langs=["ru", "en"],
                dry_run=False,
                out_root=out_dir,
            )
            self.assertTrue(res["ok"])
            self.assertFalse(res["dry_run"])
            manifest_path = Path(res["manifest_path"])
            self.assertTrue(manifest_path.is_file())
            # 2 langs * (short_deck + otio_main + otio_short + thumbnail_props + cover_16x9 + cover_9x16) = 12 artifacts
            self.assertEqual(res["artifacts_count"], 12)
            for art in res["artifacts"]:
                p = Path(art["path"])
                self.assertTrue(p.is_file(), f"missing artifact {p}")
                self.assertEqual(p.stat().st_size, art["bytes"])
                self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), art["sha256"])

            # Verify real PNG dimensions for 16:9 and 9:16 covers
            c16 = next(Path(a["path"]) for a in res["artifacts"] if a["kind"] == "cover_16x9")
            c9 = next(Path(a["path"]) for a in res["artifacts"] if a["kind"] == "cover_9x16")
            with Image.open(c16) as im16:
                self.assertEqual(im16.size, (1280, 720))
            with Image.open(c9) as im9:
                self.assertEqual(im9.size, (1080, 1920))

    def test_missing_translation_reported_honestly_without_faking(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "batch_cinema"
            res = bf.run_batch_factory(
                CINEMA_DECK,
                langs=["en", "ru"],
                translate=False,
                dry_run=True,
                out_root=out_dir,
            )
            by_lang = {v["lang"]: v for v in res["variants"]}
            self.assertEqual(by_lang["en"]["source_status"], "source")
            self.assertEqual(by_lang["ru"]["source_status"], "missing_translation")
            self.assertIn("translate_deck.py", by_lang["ru"].get("hint", ""))

    def test_fail_closed_invalid_inputs(self) -> None:
        with self.assertRaises(bf.BatchFactoryError):
            bf.run_batch_factory(ROOT / "decks" / "nonexistent-deck-xyz.json")
        with self.assertRaises(bf.BatchFactoryError):
            bf.run_batch_factory(RADAR_DECK, langs=["fr"])
        with self.assertRaises(bf.BatchFactoryError):
            bf.run_batch_factory(RADAR_DECK, render=True, dry_run=True)

    def test_mcp_run_batch_factory_dry_run_matches_output_schema(self) -> None:
        res = mcp_server.handle_tool_call(
            "run_batch_factory",
            {"deck": "decks/radar-pro.json", "langs": ["ru", "en"], "dry_run": True},
        )
        req = mcp_server.OUTPUT_SCHEMAS["run_batch_factory"]["required"]
        for key in req:
            self.assertIn(key, res, f"missing required key {key}")
        self.assertTrue(res["ok"])
        self.assertTrue(res["dry_run"])

    def test_mcp_server_imports_without_pillow_and_cover_fails_closed(self) -> None:
        import subprocess

        code = (
            "import builtins, sys\n"
            "real_import = builtins.__import__\n"
            "def block_optional(name, *a, **kw):\n"
            "    if name in ('PIL', 'httpx') or name.startswith(('PIL.', 'httpx.')):\n"
            "        raise ModuleNotFoundError(f\"No module named '{name}'\")\n"
            "    return real_import(name, *a, **kw)\n"
            "builtins.__import__ = block_optional\n"
            "sys.path.insert(0, 'scripts')\n"
            "import mcp_server, batch_factory, music_library\n"
            "assert len(mcp_server.TOOLS) == 44\n"
            "from pathlib import Path\n"
            "try:\n"
            "    batch_factory.render_cover_card_png({'title': 'T'}, Path('unused.png'))\n"
            "    raise SystemExit('expected BatchFactoryError')\n"
            "except batch_factory.BatchFactoryError as e:\n"
            "    assert 'Pillow' in str(e)\n"
            "try:\n"
            "    music_library._require_httpx()\n"
            "    raise SystemExit('expected MusicLibraryError')\n"
            "except music_library.MusicLibraryError as e:\n"
            "    assert 'httpx' in str(e)\n"
            "print('OK_NO_PIL_NO_HTTPX')\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"stdout={proc.stdout}\nstderr={proc.stderr}")
        self.assertIn("OK_NO_PIL_NO_HTTPX", proc.stdout)

    def test_mcp_server_starts_and_lists_tools_without_heavy_third_party_deps(self) -> None:
        import subprocess

        code = (
            "import builtins, sys\n"
            "real_import = builtins.__import__\n"
            "BLOCKED = ('numpy', 'scipy', 'PIL', 'httpx')\n"
            "def block_heavy(name, *a, **kw):\n"
            "    top = name.split('.')[0]\n"
            "    if top in BLOCKED:\n"
            "        raise ModuleNotFoundError(f\"No module named '{top}'\", name=top)\n"
            "    return real_import(name, *a, **kw)\n"
            "builtins.__import__ = block_heavy\n"
            "sys.path.insert(0, 'scripts')\n"
            "import mcp_server\n"
            "init_res = mcp_server.handle_rpc({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', "
            "'params': {'protocolVersion': '2025-11-25', 'capabilities': {}, 'clientInfo': {'name': 't', 'version': '1'}}})\n"
            "assert init_res['result']['serverInfo']['name'] == 'dup-presenter-mcp'\n"
            "tools_res = mcp_server.handle_rpc({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/list'})\n"
            "assert len(tools_res['result']['tools']) == 44\n"
            "decks_res = mcp_server.handle_tool_call('list_decks', {})\n"
            "assert isinstance(decks_res.get('decks'), list) and len(decks_res['decks']) > 0\n"
            "brands_res = mcp_server.handle_tool_call('list_brands', {})\n"
            "assert brands_res['count'] >= 1\n"
            "try:\n"
            "    mcp_server.handle_tool_call('list_music_catalog', {})\n"
            "    raise SystemExit('expected RuntimeError for missing numpy/scipy')\n"
            "except RuntimeError as exc:\n"
            "    assert 'pip install -r requirements.txt' in str(exc), str(exc)\n"
            "print('OK_STDLIB_MCP')\n"
        )
        proc = subprocess.run(
            [sys.executable, "-c", code],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"stdout={proc.stdout}\nstderr={proc.stderr}")
        self.assertIn("OK_STDLIB_MCP", proc.stdout)


if __name__ == "__main__":
    unittest.main()
