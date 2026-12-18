"""Power modes: paid APIs stay locked unless a quote is confirmed in «paid_confirm» mode."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import power_mode as pm  # noqa: E402


class PowerModeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._orig = pm.STATE_FILE
        pm.STATE_FILE = Path(self._tmp.name) / "power_mode.json"

    def tearDown(self) -> None:
        pm.STATE_FILE = self._orig
        self._tmp.cleanup()

    def test_default_is_free_cloud_and_persists(self) -> None:
        self.assertEqual(pm.get_mode(), "free_cloud")
        pm.set_mode("local")
        self.assertEqual(pm.get_mode(), "local")
        self.assertFalse(pm.internet_allowed())
        with self.assertRaises(pm.PowerModeError):
            pm.set_mode("turbo")

    def test_quote_refused_outside_paid_mode(self) -> None:
        for mode in ("local", "free_cloud"):
            pm.set_mode(mode)
            with self.assertRaises(pm.PowerModeError):
                pm.quote("fal_image_edit")

    def test_quote_confirm_consume_single_use(self) -> None:
        pm.set_mode("paid_confirm")
        q = pm.quote("fal_image_edit", 3)
        self.assertEqual(q["unit_usd"], 0.04)
        self.assertAlmostEqual(q["total_usd"], 0.12)
        self.assertTrue(q["source"].startswith("https://fal.ai/"))
        c = pm.confirm(q["quote_id"])
        with self.assertRaises(pm.PowerModeError):
            pm.confirm(q["quote_id"])
        self.assertIsNone(pm.consume(c["paid_token"], "tripo_image_to_3d"))
        self.assertIsNotNone(pm.consume(c["paid_token"], "fal_image_edit"))
        self.assertIsNone(pm.consume(c["paid_token"], "fal_image_edit"))

    def test_kling_minimum_and_unknown_price(self) -> None:
        pm.set_mode("paid_confirm")
        self.assertAlmostEqual(pm.quote("fal_video_kling", 2)["total_usd"], 0.49)
        q = pm.quote("fal_compose")
        self.assertIsNone(q["total_usd"])
        self.assertTrue(q["note"])
        with self.assertRaises(pm.PowerModeError):
            pm.quote("openai_image_edit")
        with self.assertRaises(pm.PowerModeError):
            pm.quote("free_money")

    def test_mode_change_revokes_pending_tokens(self) -> None:
        pm.set_mode("paid_confirm")
        c = pm.confirm(pm.quote("tripo_rig")["quote_id"])
        pm.set_mode("free_cloud")
        pm.set_mode("paid_confirm")
        self.assertIsNone(pm.consume(c["paid_token"], "tripo_rig"))

    def test_light_profile_only_in_local(self) -> None:
        pm.set_mode("local")
        self.assertTrue(pm.light_profile()["light"])
        self.assertGreaterEqual(pm.light_profile()["ffmpeg_threads"], 2)
        pm.set_mode("free_cloud")
        self.assertFalse(pm.light_profile()["light"])
        self.assertEqual(pm.light_profile()["ffmpeg_threads"], 0)

    def test_paid_hosts_cover_every_price_entry(self) -> None:
        for key, p in pm.PRICE_BOOK.items():
            for host in p["hosts"]:
                self.assertTrue(pm.is_paid_host(host), f"{key}: {host}")
        self.assertFalse(pm.is_paid_host("image.pollinations.ai"))


class ConsoleLockTests(unittest.TestCase):
    def test_server_never_manages_or_renews_paid_hosts(self) -> None:
        import console_server as srv

        hosts = srv._internet_managed_hosts()
        self.assertFalse([h for h in hosts if pm.is_paid_host(h)])
        old = srv.INTERNET_ENABLED
        srv.INTERNET_ENABLED = True
        try:
            for host in ("queue.fal.run", "openapi.tripo3d.ai", "api.openai.com"):
                self.assertFalse(srv._renew_internet_approval(host))
        finally:
            srv.INTERNET_ENABLED = old


if __name__ == "__main__":
    unittest.main()
