"""Console pulpit kit: ready=false, scratch map, frame-deny (never PASS)."""

from __future__ import annotations

import http.client
import json
import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import console_server  # noqa: E402


class TestConsolePulpit(unittest.TestCase):
    def setUp(self) -> None:
        self.server = console_server._DupConsoleServer(
            ("127.0.0.1", 0), console_server.ConsoleHandler
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _get(self, path: str) -> tuple[int, dict, dict]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=8)
        try:
            conn.request("GET", path)
            resp = conn.getresponse()
            headers = {k.lower(): v for k, v in resp.getheaders()}
            body = json.loads(resp.read().decode("utf-8"))
            return resp.status, body, headers
        finally:
            conn.close()

    def test_health_ready_false(self) -> None:
        code, body, headers = self._get("/api/health")
        self.assertEqual(code, 200)
        self.assertTrue(body.get("ok"))
        self.assertIs(body.get("ready"), False)
        self.assertIn("never PASS", body.get("honesty", ""))
        self.assertEqual(headers.get("x-frame-options"), "DENY")

    def test_scratch_map(self) -> None:
        code, body, headers = self._get("/api/scratch")
        self.assertEqual(code, 200)
        self.assertIs(body.get("ready"), False)
        self.assertIn("decks", body)
        self.assertIn("out", body)
        self.assertIn("work", body)
        self.assertTrue(str(body["decks"]).endswith("decks") or "decks" in str(body["decks"]))
        self.assertEqual(headers.get("x-frame-options"), "DENY")

    def test_ui_shell_markers(self) -> None:
        html = (ROOT / "scripts" / "console_ui.html").read_text(encoding="utf-8")
        self.assertIn('data-lang="es"', html)
        self.assertIn('data-lang="pt"', html)
        self.assertIn('data-lang="de"', html)
        self.assertIn('data-theme-set="system"', html)
        self.assertIn('data-den="compact"', html)
        self.assertIn('id="clocks"', html)
        js = (ROOT / "scripts" / "console_static" / "console_app.js").read_text(encoding="utf-8")
        self.assertIn('es:', js)
        self.assertIn("tickClocks", js)
        self.assertIn("/api/scratch", js)


if __name__ == "__main__":
    unittest.main()
