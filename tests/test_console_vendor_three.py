"""Tests for local Three.js vendor serving in scripts/console_server.py (no esm.sh CDN)."""

from __future__ import annotations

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


class TestConsoleVendorThree(unittest.TestCase):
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

    def test_console_html_has_no_esm_sh_and_uses_importmap(self) -> None:
        html = (ROOT / "scripts" / "console_ui.html").read_text(encoding="utf-8")
        self.assertNotIn("esm.sh", html)
        self.assertIn('"/vendor/three/build/three.module.js"', html)

    def test_serves_local_three_module_and_addons(self) -> None:
        for rel in (
            "/vendor/three/build/three.module.js",
            "/vendor/three/examples/jsm/controls/OrbitControls.js",
            "/vendor/three/examples/jsm/loaders/GLTFLoader.js",
        ):
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}{rel}", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertIn("javascript", resp.headers.get("Content-Type", ""))
                body = resp.read(256)
                self.assertGreater(len(body), 32)

    def test_rejects_traversal_and_non_js(self) -> None:
        for bad in (
            "/vendor/three/../package.json",
            "/vendor/three/package.json",
            "/vendor/three/build/../../README.md",
        ):
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{self.port}{bad}", timeout=5)
            self.assertIn(ctx.exception.code, (400, 403, 404))


if __name__ == "__main__":
    unittest.main()
