"""Tests for 1-click POST /api/export/otio console route (including CSRF & fail-closed slug checks)."""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import console_post_routes  # noqa: E402
import console_server  # noqa: E402


class TestConsoleOtioRoute(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _post(self, path: str, body: dict, *, extra_headers: dict[str, str] | None = None) -> tuple[int, dict]:
        headers = {"Content-Type": "application/json"}
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(
            f"{self.base}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_cross_origin_refused(self) -> None:
        code, data = self._post("/api/export/otio", {"slug": "any-deck"}, extra_headers={"Origin": "https://evil.example"})
        self.assertEqual(code, 403)
        self.assertFalse(data.get("ok", True))

    def test_bad_slug_refused(self) -> None:
        code, data = self._post("/api/export/otio", {"slug": "../evil"})
        self.assertEqual(code, 400)
        self.assertFalse(data["ok"])

    def test_missing_deck_returns_404(self) -> None:
        code, data = self._post("/api/export/otio", {"slug": "nonexistent-otio-deck-xyz"})
        self.assertEqual(code, 404)
        self.assertFalse(data["ok"])

    def test_valid_deck_exports_otio_file(self) -> None:
        with TemporaryDirectory() as td:
            decks_dir = Path(td) / "decks"
            out_dir = Path(td) / "out"
            decks_dir.mkdir()
            out_dir.mkdir()
            deck = {
                "slug": "otio-unit-demo",
                "lang": "en",
                "theme": "neon_cyber",
                "voice": {"engine": "kokoro_v1", "lang": "en", "speaker": "am_michael"},
                "slides": [
                    {"id": "s1", "type": "hero_3d", "title": "Hello OTIO", "voice_text": "Short test narration.", "duration_sec": 4.0},
                ],
            }
            (decks_dir / "otio-unit-demo.json").write_text(json.dumps(deck), encoding="utf-8")
            with mock.patch.object(console_post_routes.CTX, "decks_dir", decks_dir), \
                 mock.patch.object(console_post_routes.CTX, "out_dir", out_dir):
                code, data = self._post("/api/export/otio", {"slug": "otio-unit-demo"})
            self.assertEqual(code, 200, msg=str(data))
            self.assertTrue(data["ok"])
            self.assertEqual(data["rel_path"], "out/otio-unit-demo.otio")
            self.assertTrue((out_dir / "otio-unit-demo.otio").is_file())
            self.assertGreater(data["bytes"], 100)


if __name__ == "__main__":
    unittest.main()
