"""P0 console routes: doctor, brands, oneshot plan_source wiring (CSRF + fail-closed)."""

from __future__ import annotations

import json
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import console_server  # noqa: E402
import power_mode  # noqa: E402


def _minimal_deck(slug: str) -> dict:
    return {
        "slug": slug,
        "brand": "DUP",
        "lang": "ru",
        "theme": "quantum_ledger",
        "aspect": "16:9",
        "width": 1920,
        "height": 1080,
        "voice": {"speaker": "dmitry", "lang": "ru", "mode": "single"},
        "slides": [
            {
                "id": "s1",
                "type": "quote",
                "tag": "01",
                "title": "Test",
                "subtitle": "Author",
                "voice_text": "Короткая тестовая фраза для проверки консоли.",
            }
        ],
    }


class TestConsoleP0StudioRoutes(unittest.TestCase):
    def setUp(self) -> None:
        self.slug = f"p0-studio-{uuid.uuid4().hex[:8]}"
        self.deck_path = console_server.DECKS_DIR / f"{self.slug}.json"
        self.deck_path.write_text(
            json.dumps(_minimal_deck(self.slug), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.port}"
        self._pm_tmp = tempfile.TemporaryDirectory()
        self._pm_orig = power_mode.STATE_FILE
        power_mode.STATE_FILE = Path(self._pm_tmp.name) / "power_mode.json"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.deck_path.unlink(missing_ok=True)
        power_mode.STATE_FILE = self._pm_orig
        self._pm_tmp.cleanup()

    def _paid_token(self) -> str:
        power_mode.set_mode("paid_confirm")
        q = power_mode.quote("cloud_video_job", 20)
        return power_mode.confirm(q["quote_id"])["paid_token"]

    def _post(self, path: str, body: dict) -> tuple[int, dict]:
        req = urllib.request.Request(
            f"{self.base}{path}",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def _get(self, path: str) -> tuple[int, dict]:
        req = urllib.request.Request(f"{self.base}{path}", method="GET")
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_doctor_ok_for_valid_deck(self) -> None:
        code, data = self._post("/api/doctor", {"slug": self.slug})
        self.assertEqual(code, 200)
        self.assertIn("errors", data)
        self.assertIn("warnings", data)
        self.assertIn("estimates", data)
        self.assertEqual(data.get("slug"), self.slug)

    def test_doctor_missing_slug_404(self) -> None:
        code, data = self._post("/api/doctor", {"slug": "no-such-deck-xyz"})
        self.assertEqual(code, 404)
        self.assertFalse(data.get("ok", True))

    def test_brands_list(self) -> None:
        code, data = self._get("/api/brands")
        self.assertEqual(code, 200)
        self.assertTrue(data.get("ok"))
        kits = data.get("kits") or []
        self.assertTrue(any(k.get("id") == "dup-labs" for k in kits))

    def test_brands_apply_dry_run(self) -> None:
        code, data = self._post(
            "/api/brands/apply",
            {"slug": self.slug, "brand_kit": "dup-labs", "write": False},
        )
        self.assertEqual(code, 200)
        self.assertTrue(data.get("ok"))
        self.assertFalse(data.get("written"))
        self.assertEqual(data.get("brand_kit"), "dup-labs")
        # disk unchanged brand_kit field
        on_disk = json.loads(self.deck_path.read_text(encoding="utf-8"))
        self.assertNotEqual(on_disk.get("brand_kit"), "dup-labs")

    def test_oneshot_plan_source_script_requires_file(self) -> None:
        code, data = self._post(
            "/api/cinema/oneshot",
            {
                "topic": "A long enough topic for oneshot",
                "slug": self.slug,
                "duration": 20,
                "budget": 10,
                "plan_source": "script",
            },
        )
        self.assertEqual(code, 400)
        self.assertFalse(data.get("ok", True))
        self.assertIn("plan_script", str(data.get("error") or "").lower())

    def test_oneshot_cloud_run_needs_confirmed_payment(self) -> None:
        with mock.patch.object(console_server.JOBS, "start", return_value=True) as start:
            code, data = self._post(
                "/api/cinema/oneshot",
                {"topic": "A long enough topic for oneshot", "slug": self.slug, "duration": 20, "budget": 10},
            )
        self.assertEqual(code, 402)
        self.assertTrue(data.get("paid_required"))
        self.assertEqual(data.get("action"), "cloud_video_job")
        self.assertFalse(start.called)

    def test_oneshot_forwards_plan_source_template(self) -> None:
        with mock.patch.object(console_server.JOBS, "start", return_value=True) as start:
            code, data = self._post(
                "/api/cinema/oneshot",
                {
                    "topic": "A long enough topic for oneshot",
                    "slug": self.slug,
                    "duration": 20,
                    "budget": 10,
                    "tier": "previs",
                    "plan_source": "template",
                    "offline_only": False,
                    "paid_token": self._paid_token(),
                },
            )
        self.assertEqual(code, 202)
        self.assertTrue(data.get("ok"))
        self.assertTrue(start.called)
        cmd = start.call_args[0][2]
        self.assertIn("--plan-source", cmd)
        self.assertEqual(cmd[cmd.index("--plan-source") + 1], "template")

    def test_oneshot_default_plan_source_llm(self) -> None:
        with mock.patch.object(console_server.JOBS, "start", return_value=True) as start:
            code, data = self._post(
                "/api/cinema/oneshot",
                {
                    "topic": "A long enough topic for oneshot",
                    "slug": self.slug,
                    "duration": 20,
                    "budget": 10,
                    "tier": "previs",
                    "paid_token": self._paid_token(),
                },
            )
        self.assertEqual(code, 202)
        cmd = start.call_args[0][2]
        self.assertEqual(cmd[cmd.index("--plan-source") + 1], "llm")

    def test_oneshot_claim_identity_lock_requires_ref_pack(self) -> None:
        code, data = self._post(
            "/api/cinema/oneshot",
            {
                "topic": "A long enough topic for oneshot",
                "slug": self.slug,
                "duration": 20,
                "budget": 10,
                "claim_identity_lock": True,
            },
        )
        self.assertEqual(code, 400)
        self.assertIn("ref_pack", str(data.get("error") or "").lower())

    def test_budget_release_requires_confirm(self) -> None:
        code, data = self._post(
            "/api/cinema/budget/release",
            {"cost": 3, "reason": "operator reconcile kept", "confirm": False},
        )
        self.assertEqual(code, 400)
        self.assertIn("confirm", str(data.get("error") or "").lower())


if __name__ == "__main__":
    unittest.main()
