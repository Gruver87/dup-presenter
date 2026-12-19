"""Console POST: a route that refuses before reading the body must not reset the connection.

On Windows, closing a socket with unread request bytes sends a TCP reset, and the client loses
the 400/413 answer (ConnectionAbortedError / ConnectionResetError). The server drains the rest
of the declared body after the route answers.
"""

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

BODY = b"\x00" * (1024 * 1024)


class UploadRefusalDrainTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        cls.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _post(self, path: str, body: bytes) -> int:
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}",
            data=body,
            headers={"Content-Type": "application/octet-stream"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status
        except urllib.error.HTTPError as exc:
            return exc.code

    def test_refused_uploads_answer_400_with_unread_body(self) -> None:
        paths = (
            "/api/voice-to-deck/upload?slug=good-slug&filename=malware.exe",
            "/api/voice-to-deck/upload?slug=..%2Fbad&filename=voice.wav",
            "/api/import-office?filename=deck.exe",
            "/api/assets/upload?slug=..%2Fbad&filename=a.png",
        )
        for _ in range(5):
            for path in paths:
                with self.subTest(path=path):
                    self.assertEqual(self._post(path, BODY), 400)

    def test_json_route_answers_when_body_exceeds_json_cap(self) -> None:
        # _read_json skips bodies above 2 MB without reading them; the route still has to answer.
        big = b"{" + b" " * (3 * 1024 * 1024) + b"}"
        for _ in range(5):
            self.assertEqual(self._post("/api/definitely-not-a-route", big), 404)


if __name__ == "__main__":
    unittest.main()
