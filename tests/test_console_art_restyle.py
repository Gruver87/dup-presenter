"""Fail-closed tests for /api/art/restyle (path allowlist, offline default, Origin)."""

from __future__ import annotations

import json
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import console_server  # noqa: E402


class TestConsoleArtRestyle(unittest.TestCase):
    def setUp(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def _post(
        self,
        body: dict,
        *,
        origin: str | None = None,
        extra_headers: dict | None = None,
    ) -> tuple[int, dict]:
        headers = {"Content-Type": "application/json"}
        if origin is not None:
            headers["Origin"] = origin
        if extra_headers:
            headers.update(extra_headers)
        req = urllib.request.Request(
            f"{self.base}/api/art/restyle",
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8")
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                payload = {"ok": False, "error": raw}
            return exc.code, payload

    def test_offline_default_refuses_pollinations(self) -> None:
        # No offline_only key → True; pollinations must refuse before network.
        # Patch the restyler download entry (not global urllib — that breaks the test HTTP client).
        with mock.patch("art_restyler.restyle_pollinations") as poll:
            code, data = self._post(
                {
                    "mode": "image",
                    "provider": "pollinations",
                    "style": "neon_nexus",
                    "slug": "audit-offline",
                }
            )
            poll.assert_not_called()
        self.assertIn(code, {400, 503})
        self.assertFalse(data.get("ok", True))
        self.assertIn("offline", str(data.get("error", "")).lower())

    def test_explicit_offline_false_still_validates_path(self) -> None:
        code, data = self._post(
            {
                "mode": "image",
                "provider": "pollinations",
                "style": "neon_nexus",
                "slug": "audit-path",
                "offline_only": False,
                "out": "src/types.ts",
            }
        )
        self.assertEqual(code, 400)
        self.assertFalse(data.get("ok", True))
        self.assertIn("refused", str(data.get("error", "")).lower())

    def test_input_path_traversal_refused(self) -> None:
        code, data = self._post(
            {
                "mode": "image",
                "provider": "comfyui",
                "style": "neon_nexus",
                "slug": "audit-trav",
                "input": "public/uploads/../../scripts/console_server.py",
            }
        )
        self.assertEqual(code, 400)
        self.assertIn("refused", str(data.get("error", "")).lower())

    def test_bad_mode_and_provider(self) -> None:
        code, data = self._post({"mode": "explode", "provider": "comfyui"})
        self.assertEqual(code, 400)
        self.assertIn("mode", str(data.get("error", "")).lower())
        code2, data2 = self._post({"mode": "image", "provider": "midjourney"})
        self.assertEqual(code2, 400)
        self.assertIn("provider", str(data2.get("error", "")).lower())

    def test_dims_out_of_range(self) -> None:
        code, data = self._post(
            {
                "mode": "image",
                "provider": "comfyui",
                "style": "neon_nexus",
                "width": 99999,
                "height": 1080,
                "input": "public/uploads/art_nexus.png",
            }
        )
        self.assertEqual(code, 400)
        self.assertIn("range", str(data.get("error", "")).lower())

    def test_cross_origin_post_refused(self) -> None:
        code, data = self._post(
            {
                "mode": "image",
                "provider": "comfyui",
                "style": "neon_nexus",
                "slug": "csrf",
            },
            origin="https://evil.example",
        )
        self.assertEqual(code, 403)
        self.assertFalse(data.get("ok", True))
        err = str(data.get("error", "")).lower()
        self.assertTrue("origin" in err or "cross" in err or "forbidden" in err)

    def test_cross_site_fetch_refused(self) -> None:
        code, data = self._post(
            {
                "mode": "image",
                "provider": "comfyui",
                "style": "neon_nexus",
                "slug": "csrf2",
            },
            extra_headers={"Sec-Fetch-Site": "cross-site"},
        )
        self.assertEqual(code, 403)
        self.assertFalse(data.get("ok", True))


if __name__ == "__main__":
    unittest.main()
