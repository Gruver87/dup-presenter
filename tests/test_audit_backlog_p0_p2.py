"""Post-0.1.37 audit backlog: budget release, ASR gate, identity lock, C2PA binary, cloud upscale."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cinema_api  # noqa: E402
import cloud_upscale as cu  # noqa: E402
import c2pa_sidecar as cp  # noqa: E402
import oneshot_refs as oref  # noqa: E402
import transcript_cut as tc  # noqa: E402
from oneshot_planner import resolve_plan  # noqa: E402


class TestBudgetRelease(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.addCleanup(self._td.cleanup)
        self._patch = mock.patch.object(cinema_api, "BUDGET_FILE", Path(self._td.name) / "budget.json")
        self._patch.start()
        self.addCleanup(self._patch.stop)
        today = cinema_api._utc_day()
        cinema_api.BUDGET_FILE.write_text(
            json.dumps(
                {
                    "day": today,
                    "spent": 12,
                    "log": [
                        {
                            "ts": 1,
                            "event": "unknown_outcome",
                            "cost": 5,
                            "kept_reservation": True,
                            "task_id": "t1",
                        }
                    ],
                }
            ),
            encoding="utf-8",
        )
        self._env = mock.patch.dict(os.environ, {"DUP_CINEMA_DAILY_CREDITS": "150"})
        self._env.start()
        self.addCleanup(self._env.stop)

    def test_status_surfaces_unknown(self) -> None:
        st = cinema_api.budget_status()
        self.assertEqual(st["unknown_outcomes_today"], 1)
        self.assertEqual(st["unknown_kept_credits"], 5)

    def test_release_requires_confirm(self) -> None:
        with self.assertRaises(cinema_api.CinemaApiError):
            cinema_api.budget_release(5, reason="operator reconcile kept", confirm=False)

    def test_release_ok(self) -> None:
        res = cinema_api.budget_release(5, reason="operator reconcile kept", confirm=True, task_id="t1")
        self.assertTrue(res["ok"])
        self.assertEqual(res["released"], 5)
        self.assertEqual(cinema_api.budget_status()["spent_credits"], 7)


class TestPlannerDefault(unittest.TestCase):
    def test_llm_offline_refuses(self) -> None:
        from oneshot_planner import OneshotPlannerError

        with self.assertRaises(OneshotPlannerError):
            resolve_plan(
                "A long enough topic for planner",
                total_sec=20,
                plan_source="llm",
                offline_only=True,
            )

    def test_template_opt_in(self) -> None:
        plan, meta = resolve_plan(
            "A long enough topic for planner",
            total_sec=20,
            plan_source="template",
        )
        self.assertTrue(plan)
        self.assertEqual(meta.get("plan_source"), "template")


class TestAsrRealignGate(unittest.TestCase):
    def test_asr_missing_faster_whisper_fails_closed(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
            path = Path(f.name)
            f.write(b"RIFF")
        self.addCleanup(lambda: path.unlink(missing_ok=True))

        import builtins

        real_import = builtins.__import__

        def _boom(name, globals=None, locals=None, fromlist=(), level=0):  # noqa: A002
            if name == "faster_whisper" or (fromlist and name == "faster_whisper"):
                raise ImportError("no faster-whisper")
            if name.startswith("faster_whisper"):
                raise ImportError("no faster-whisper")
            return real_import(name, globals, locals, fromlist, level)

        with mock.patch("builtins.__import__", side_effect=_boom):
            with self.assertRaises(tc.TranscriptCutError) as ctx:
                tc.asr_words_from_media(path)
        self.assertIn("faster-whisper", str(ctx.exception).lower())


class TestIdentityLock(unittest.TestCase):
    def test_require_identity_lock_refuses_unverified(self) -> None:
        from vendor_schema import VendorSchemaError

        with mock.patch("vendor_schema.is_verified_live", return_value=False):
            with self.assertRaises(VendorSchemaError):
                oref.require_identity_lock(action="test lock")


class TestC2paBinary(unittest.TestCase):
    def test_embed_binary_refuses(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            path = Path(f.name)
            f.write(b"\x00" * 64)
        self.addCleanup(lambda: path.unlink(missing_ok=True))
        with self.assertRaises(cp.C2PASidecarError) as ctx:
            cp.embed_c2pa_binary(path)
        self.assertIn("not productized", str(ctx.exception).lower())


class TestCloudUpscalePackGate(unittest.TestCase):
    def test_productized_false_without_pack(self) -> None:
        with mock.patch("vendor_schema.is_verified_live", return_value=False):
            self.assertFalse(cu.is_cloud_upscale_productized())
            with self.assertRaises(cu.CloudUpscaleError):
                cu.upscale_video(Path("a.mp4"), Path("b.mp4"))


if __name__ == "__main__":
    unittest.main()
