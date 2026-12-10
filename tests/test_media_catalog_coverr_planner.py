"""Unit tests: media catalog, Coverr status, oneshot planner, atempo bounds."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import coverr_adapter  # noqa: E402
import media_catalog  # noqa: E402
import oneshot_planner as op  # noqa: E402
import transcript_retime as tr  # noqa: E402
import vendor_schema as vs  # noqa: E402


class MediaCatalogTests(unittest.TestCase):
    def test_catalog_schema(self) -> None:
        st = media_catalog.media_catalog_status()
        self.assertTrue(st["ok"])
        self.assertEqual(st["schema"], "dup-media-catalog/1")
        names = {p["provider"] for p in st["providers"]}
        self.assertIn("pexels", names)
        self.assertIn("coverr", names)
        self.assertIn("local_broll_pack", names)

    def test_offline_only_marks_cloud_unavailable(self) -> None:
        st = media_catalog.media_catalog_status(offline_only=True)
        for p in st["providers"]:
            if not p.get("offline"):
                self.assertFalse(p.get("available"))
                self.assertEqual(p.get("reason"), "privacy_lock_offline_only")


class CoverrAdapterTests(unittest.TestCase):
    def test_missing_key_fail_closed(self) -> None:
        with mock.patch.dict("os.environ", {}, clear=False):
            with mock.patch.object(coverr_adapter, "SECRETS_ENV", Path("/no/such/env")):
                with mock.patch.object(coverr_adapter, "credstore_available", return_value=False):
                    with self.assertRaises(coverr_adapter.CoverrAdapterError):
                        coverr_adapter.load_coverr_key()

    def test_adapter_status_no_key_leak(self) -> None:
        with mock.patch.object(coverr_adapter, "load_coverr_key", side_effect=coverr_adapter.CoverrAdapterError("missing")):
            st = coverr_adapter.adapter_status()
        self.assertFalse(st["keyed"])
        self.assertNotIn("api_key", json.dumps(st).lower())


class OneshotPlannerTests(unittest.TestCase):
    def test_script_plan_sums(self) -> None:
        script = [
            {
                "id": "b1",
                "duration_sec": 10,
                "start_prompt": "Wide establish lake cabin morning light calm",
                "end_prompt": "Same framing cabin intact soft clouds move",
                "motion_prompt": "Slow push-in photoreal no text no logos",
            },
            {
                "id": "b2",
                "duration_sec": 10,
                "start_prompt": "Impact splash tall plume cabin still standing",
                "end_prompt": "Wave crush debris only timber remains lake",
                "motion_prompt": "Continuous disaster wave destroy cabin photoreal",
            },
        ]
        beats, meta = op.plan_from_script(script, total_sec=20)
        self.assertEqual(len(beats), 2)
        self.assertEqual(meta["plan_label"], "planned")
        self.assertEqual(meta["plan_source"], "script")

    def test_script_sum_mismatch_refused(self) -> None:
        script = [
            {
                "id": "b1",
                "duration_sec": 10,
                "start_prompt": "Wide establish lake cabin morning light calm",
                "end_prompt": "Same framing cabin intact soft clouds move",
                "motion_prompt": "Slow push-in photoreal no text no logos",
            }
        ]
        with self.assertRaises(op.OneshotPlannerError):
            op.plan_from_script(script, total_sec=20)

    def test_template_resolve(self) -> None:
        beats, meta = op.resolve_plan(
            "mountain lake cabin meteor wave destroys house",
            total_sec=20,
            plan_source="template",
        )
        self.assertEqual(meta["plan_label"], "template")
        self.assertGreaterEqual(len(beats), 1)


class VendorSchemaTests(unittest.TestCase):
    def test_evidence_packs_match_disk(self) -> None:
        # Live labs flip packs on disk; do not assume everything is false forever.
        self.assertTrue(vs.is_verified_live("fal_previs_tail_frame"))
        self.assertTrue(vs.is_verified_live("heygen_status_endpoint"))
        # Still gated until their labs:
        self.assertFalse(vs.is_verified_live("kling_mid_keyframes"))
        self.assertFalse(vs.is_verified_live("luma_mid_keyframes"))
        self.assertFalse(vs.is_verified_live("veo_last_frame"))


class AtempoTests(unittest.TestCase):
    def test_atempo_bounds(self) -> None:
        self.assertIn("atempo=", tr._atempo_chain(1.25))
        with self.assertRaises(tr.TranscriptRetimeError):
            tr._atempo_chain(0.2)
        with self.assertRaises(tr.TranscriptRetimeError):
            tr._atempo_chain(3.0)


if __name__ == "__main__":
    unittest.main()
