"""POST /api/render forwards the console encoder choice to build_deck as --hw-accel (fail-closed on junk)."""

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


class TestConsoleRenderHwAccel(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.td = TemporaryDirectory()
        decks = Path(self.td.name)
        deck = {
            "slug": "hwaccel-route-demo",
            "lang": "en",
            "theme": "neon_cyber",
            "voice": {"engine": "kokoro_v1", "lang": "en", "speaker": "am_michael"},
            "slides": [{"id": "s1", "type": "hero_3d", "title": "Hi", "voice_text": "Short.", "duration_sec": 4.0}],
        }
        (decks / "hwaccel-route-demo.json").write_text(json.dumps(deck), encoding="utf-8")
        self.decks_patch = mock.patch.object(console_post_routes.CTX, "decks_dir", decks)
        self.decks_patch.start()

    def tearDown(self) -> None:
        self.decks_patch.stop()
        self.server.shutdown()
        self.server.server_close()
        self.td.cleanup()

    def _post(self, body: dict) -> tuple[int, dict]:
        req = urllib.request.Request(
            f"{self.base}/api/render",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_unknown_mode_refused_before_any_job(self) -> None:
        with mock.patch.object(console_server.JOBS, "start", return_value=True) as start:
            code, data = self._post({"slug": "hwaccel-route-demo", "draft": True, "hw_accel": "cuda"})
        self.assertEqual(code, 400)
        self.assertIn("hw_accel", data["error"])
        start.assert_not_called()

    def test_choice_and_default_are_forwarded(self) -> None:
        for body_mode, expected in (("cpu", "cpu"), ("qsv", "qsv"), (None, "auto")):
            body = {"slug": "hwaccel-route-demo", "draft": True}
            if body_mode:
                body["hw_accel"] = body_mode
            with mock.patch.object(console_server.JOBS, "start", return_value=True) as start:
                code, data = self._post(body)
            self.assertEqual(code, 202, msg=str(data))
            cmd = start.call_args.args[2]
            self.assertEqual(cmd[cmd.index("--hw-accel") + 1], expected)


if __name__ == "__main__":
    unittest.main()
