"""Fail-closed console tests for Image Studio APIs (upload / stock / styles / gallery)."""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import console_server  # noqa: E402


class TestConsoleArtStudio(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _json(self, method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(
            f"{self.base}{path}",
            data=data,
            headers=headers,
            method=method,
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"ok": False, "error": raw}
            return exc.code, payload

    def test_styles_lists_new_presets(self) -> None:
        code, data = self._json("GET", "/api/art/styles")
        self.assertEqual(code, 200)
        self.assertTrue(data.get("ok"))
        styles = data.get("styles") or []
        for name in ("neon_nexus", "dashboard_neon", "ui_glass", "dark_saas"):
            self.assertIn(name, styles)

    def test_art_status_key_flags(self) -> None:
        code, data = self._json("GET", "/api/art/status")
        self.assertEqual(code, 200)
        self.assertTrue(data.get("ok"))
        self.assertIn("keys", data)
        self.assertIn("PEXELS_API_KEY", data["keys"])
        self.assertIn("PIXABAY_API_KEY", data["keys"])
        self.assertIn("FAL_KEY", data["keys"])
        self.assertIn("OPENAI_API_KEY", data["keys"])
        self.assertIn("features", data)
        self.assertTrue((data.get("features") or {}).get("compose_multi"))
        self.assertIn("default_stock_provider", data)
        self.assertFalse(data.get("ready", True))

    def test_gallery_ok(self) -> None:
        code, data = self._json("GET", "/api/art/gallery?limit=5")
        self.assertEqual(code, 200)
        self.assertTrue(data.get("ok"))
        self.assertIn("items", data)
        self.assertFalse(data.get("ready", True))

    def test_stock_search_offline_default_refuses(self) -> None:
        code, data = self._json(
            "POST",
            "/api/art/stock-search",
            {"query": "neon dashboard", "provider": "pexels"},
        )
        self.assertEqual(code, 400)
        self.assertFalse(data.get("ok", True))
        self.assertIn("offline", str(data.get("error", "")).lower())

    def test_import_url_offline_refuses(self) -> None:
        code, data = self._json(
            "POST",
            "/api/art/import-url",
            {"url": "https://images.pexels.com/photos/1/x.jpg"},
        )
        self.assertEqual(code, 400)
        self.assertIn("offline", str(data.get("error", "")).lower())

    def test_upload_png(self) -> None:
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 120
        req = urllib.request.Request(
            f"{self.base}/api/art/upload?filename=dash.png&slug=ui",
            data=png,
            method="POST",
            headers={"Content-Type": "application/octet-stream", "Content-Length": str(len(png))},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(resp.status, 200)
        self.assertTrue(data.get("ok"))
        self.assertIn("art_src_", data.get("file", ""))
        # cleanup
        rel = data.get("file") or ""
        p = ROOT / rel
        if p.is_file() and "art_src_" in p.name:
            p.unlink(missing_ok=True)

    def test_edit_offline_default_refuses(self) -> None:
        code, data = self._json(
            "POST",
            "/api/art/edit",
            {
                "input": "public/uploads/art_cyber_mage.png",
                "instruction": "меч в руках",
                "provider": "auto",
            },
        )
        self.assertEqual(code, 400)
        self.assertFalse(data.get("ok", True))
        self.assertIn("offline", str(data.get("error", "")).lower())

    def test_compose_offline_default_refuses(self) -> None:
        code, data = self._json(
            "POST",
            "/api/art/compose",
            {
                "files": [
                    "public/uploads/art_cyber_mage.png",
                    "public/uploads/art_shot.png",
                ],
                "instruction": "девушка с мечом в руке",
            },
        )
        self.assertEqual(code, 400)
        self.assertIn("offline", str(data.get("error", "")).lower())

    def test_save_and_delete_roundtrip(self) -> None:
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 120
        req = urllib.request.Request(
            f"{self.base}/api/art/upload?filename=crud.png&slug=crud",
            data=png,
            method="POST",
            headers={"Content-Type": "application/octet-stream", "Content-Length": str(len(png))},
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            up = json.loads(resp.read().decode("utf-8"))
        self.assertTrue(up.get("ok"))
        src = up["file"]
        code, saved = self._json("POST", "/api/art/save", {"file": src, "name": "keep"})
        self.assertEqual(code, 200)
        self.assertTrue(saved.get("ok"))
        self.assertIn("art_saved_keep_", saved.get("file", ""))
        code2, deleted = self._json("POST", "/api/art/delete", {"file": saved["file"]})
        self.assertEqual(code2, 200)
        self.assertTrue(deleted.get("ok"))
        # cleanup upload
        p = ROOT / src
        if p.is_file():
            p.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
