"""Console static assets: external console_app.js, whitelisted routing (console_assets.py), live preview API.

HTTP tests use the real ConsoleHandler on 127.0.0.1. The player bundle is generated (npm run build:player),
so its test asserts the honest state for whichever case is on disk instead of assuming it exists.
"""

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

import console_assets  # noqa: E402
import console_server  # noqa: E402


class TestConsoleHtmlAndRouting(unittest.TestCase):
    def test_html_uses_external_app_and_has_no_inline_script(self) -> None:
        html = (ROOT / "scripts" / "console_ui.html").read_text(encoding="utf-8")
        self.assertIn('<script src="/static/console_app.js"></script>', html)
        # The only inline <script> left is the importmap (type attribute present).
        self.assertNotIn("<script>", html)
        self.assertIn('<script type="importmap">', html)

    def test_extracted_app_file_exists_and_is_nonempty(self) -> None:
        app = console_assets.CONSOLE_APP_JS
        self.assertTrue(app.is_file(), "scripts/console_static/console_app.js is missing")
        self.assertGreater(app.stat().st_size, 10_000)

    def test_resolver_whitelist(self) -> None:
        self.assertIsNone(console_assets.resolve_static_asset("/api/state"))
        self.assertIsNone(console_assets.resolve_static_asset("/static/../scripts/console_server.py"))
        self.assertIsNone(console_assets.resolve_static_asset("/static/console_server.py"))
        self.assertEqual(console_assets.resolve_static_asset("/").path, console_assets.UI_HTML)
        app = console_assets.resolve_static_asset("/static/console_app.js")
        self.assertEqual(app.status, 200)
        self.assertEqual(app.path, console_assets.CONSOLE_APP_JS)

    def test_vendor_traversal_refused(self) -> None:
        for bad in ("/vendor/three/../package.json", "/vendor/three/package.json"):
            asset = console_assets.resolve_static_asset(bad)
            self.assertIsNotNone(asset)
            self.assertIsNone(asset.path)
            self.assertIn(asset.status, (400, 403, 404))


class TestConsoleHttp(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _get(self, path: str):
        return urllib.request.urlopen(f"http://127.0.0.1:{self.port}{path}", timeout=10)

    def test_index_and_app_served(self) -> None:
        with self._get("/") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("text/html", resp.headers.get("Content-Type", ""))
            self.assertIn(b'/static/console_app.js', resp.read())
        with self._get("/static/console_app.js") as resp:
            self.assertEqual(resp.status, 200)
            self.assertIn("javascript", resp.headers.get("Content-Type", ""))
            self.assertGreater(len(resp.read(512)), 100)

    def test_player_bundle_honest_either_way(self) -> None:
        if console_assets.PLAYER_BUNDLE.is_file():
            with self._get("/player/player.js") as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("javascript", resp.headers.get("Content-Type", ""))
        else:
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                self._get("/player/player.js")
            self.assertEqual(ctx.exception.code, 404)
            body = json.loads(ctx.exception.read().decode("utf-8"))
            self.assertIn("npm run build:player", body["error"])

    def test_preview_api_fail_closed_when_no_resolved_deck(self) -> None:
        resolved = ROOT / "src" / "generated" / "deck_resolved.json"
        try:
            with self._get("/api/preview/resolved") as resp:
                body = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(resp.status, 200)
                self.assertTrue(body["ok"])
                self.assertIn("slides", body["deck"])
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 404)
            body = json.loads(exc.read().decode("utf-8"))
            self.assertFalse(body["ok"])
            self.assertIn("build_deck.py", body["error"])
            self.assertFalse(resolved.is_file(), "404 only expected when no resolved deck exists")


if __name__ == "__main__":
    unittest.main()
