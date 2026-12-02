"""Offline unit tests for Cinema Oneshot (no live cloud calls)."""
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

import cinema_oneshot as co  # noqa: E402

_CLOUD_KEY_ENVS = (
    "RUNWAYML_API_SECRET",
    "FAL_KEY",
    "KLING_API_KEY",
    "LUMA_API_KEY",
    "VEO_API_KEY",
)


class TestCinemaOneshot(unittest.TestCase):
    def test_plan_beats_20s_two_tens(self) -> None:
        beats = co.plan_beats("mountain lake cabin meteor destroys house", 20)
        self.assertEqual([b.duration_sec for b in beats], [10, 10])
        self.assertEqual(beats[0].id, "b1")
        self.assertIn("meteor", beats[0].motion_prompt.lower())
        self.assertIn("destroy", beats[1].motion_prompt.lower())
        self.assertIsNotNone(beats[0].mid_prompt)

    def test_plan_beats_veo_uses_5s_chunks(self) -> None:
        """Veo max_take_sec=8 → never plan a 10s stitch that would fail after spend."""
        beats = co.plan_beats(
            "mountain lake cabin meteor destroys house",
            20,
            mode="stitched",
            provider="veo",
        )
        self.assertEqual([b.duration_sec for b in beats], [5, 5, 5, 5])
        self.assertTrue(all(b.duration_sec <= 8 for b in beats))

    def test_destruction_re_matches_inflections(self) -> None:
        self.assertTrue(co.topic_implies_destruction("a crushing wave"))
        self.assertTrue(co.topic_implies_destruction("building exploded"))
        self.assertTrue(co.topic_implies_destruction("Everything is destroyed"))
        self.assertTrue(co.topic_implies_destruction("город уничтожен"))
        self.assertFalse(co.topic_implies_destruction("calm mountain lake at dawn"))

    def test_plan_beats_15s(self) -> None:
        beats = co.plan_beats("alpine disaster lake cabin wave", 15)
        self.assertEqual(sum(b.duration_sec for b in beats), 15)
        self.assertTrue(2 <= len(beats) <= 4)
        self.assertTrue(all(b.duration_sec in (5, 10) for b in beats))

    def test_plan_beats_long_take_single(self) -> None:
        beats = co.plan_beats(
            "mountain lake cabin meteor destroys house",
            20,
            mode="long_take",
            provider="luma",
        )
        self.assertEqual(len(beats), 1)
        self.assertEqual(beats[0].duration_sec, 20)
        self.assertIsNotNone(beats[0].mid_prompt)

    def test_plan_beats_long_take_refuses_runway_mode_via_assert(self) -> None:
        with self.assertRaises(co.CinemaOneshotError):
            co.assert_provider_ok_for_job(
                topic="mountain lake cabin meteor destroys house",
                provider="runway",
                continuity_mode="chain_first_frame",
                tier="previs",
                mode="long_take",
            )

    def test_hero_destruction_refuses_runway_chain(self) -> None:
        with self.assertRaises(co.CinemaOneshotError) as ctx:
            co.assert_provider_ok_for_job(
                topic="tsunami wave destroys alpine cabin",
                provider="runway",
                continuity_mode="chain_first_frame",
                tier="hero",
                mode="stitched",
            )
        self.assertIn("flf", str(ctx.exception).lower())

    def test_plan_beats_rejects_short_topic(self) -> None:
        with self.assertRaises(co.CinemaOneshotError):
            co.plan_beats("short", 20)

    def test_plan_beats_rejects_non_multiple(self) -> None:
        with self.assertRaises(co.CinemaOneshotError):
            co.plan_beats("valid topic long enough", 17)

    def test_validate_slug(self) -> None:
        self.assertEqual(co.validate_slug("Meteor-Oneshot"), "meteor-oneshot")
        with self.assertRaises(co.CinemaOneshotError):
            co.validate_slug("Bad Slug!")

    def test_resolve_continuity_mode(self) -> None:
        self.assertEqual(co.resolve_continuity_mode("fal"), "flf")
        self.assertEqual(co.resolve_continuity_mode("runway"), "chain_first_frame")
        with self.assertRaises(co.CinemaOneshotError):
            co.resolve_continuity_mode("comfyui")

    def test_runway_beat_clip_refuses_flf_end_via_router(self) -> None:
        """route_generate for runway must not receive end_image_path in chain mode."""
        beat = co.OneshotBeat(
            id="b1",
            duration_sec=5,
            start_prompt="start",
            end_prompt="end",
            motion_prompt="motion",
        )
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            start = td / "s.png"
            end = td / "e.png"
            out = td / "c.mp4"
            start.write_bytes(b"fakepng")
            end.write_bytes(b"fakepng")

            calls: list[dict] = []

            def fake_route(provider, kind, **kwargs):
                calls.append({"provider": provider, "kind": kind, **kwargs})
                out_path = Path(kwargs["out_path"])
                out_path.write_bytes(b"\x00" * 200)
                return {"ok": True, "provider": provider, "path": str(out_path)}

            res = co.generate_beat_clip(
                beat,
                start_image=start,
                end_image=end,
                out_mp4=out,
                provider="runway",
                continuity_mode="chain_first_frame",
                tier="previs",
                route_fn=fake_route,
            )
            self.assertFalse(res["first_last_frame"])
            self.assertIsNone(calls[0].get("end_image_path"))

    def test_flf_requires_end_image(self) -> None:
        beat = co.OneshotBeat("b1", 5, "s", "e", "m")
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            start = td / "s.png"
            start.write_bytes(b"x")
            with self.assertRaises(co.CinemaOneshotError):
                co.generate_beat_clip(
                    beat,
                    start_image=start,
                    end_image=None,
                    out_mp4=td / "o.mp4",
                    provider="fal",
                    continuity_mode="flf",
                    route_fn=lambda *a, **k: {"ok": True},
                )

    def test_long_take_passes_mid_image_paths(self) -> None:
        beat = co.OneshotBeat(
            id="b1",
            duration_sec=10,
            start_prompt="start",
            end_prompt="end",
            motion_prompt="motion",
            mid_prompt="mid",
        )
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            start = td / "s.png"
            mid = td / "m.png"
            end = td / "e.png"
            out = td / "c.mp4"
            for p in (start, mid, end):
                p.write_bytes(b"fakepng")
            calls: list[dict] = []

            def fake_route(provider, kind, **kwargs):
                calls.append({"provider": provider, "kind": kind, **kwargs})
                Path(kwargs["out_path"]).write_bytes(b"\x00" * 200)
                return {"ok": True, "provider": provider, "path": str(kwargs["out_path"]), "model": "ray-2", "task_id": "t1"}

            with mock.patch.object(co, "_schema_allows_flf", return_value=True), mock.patch.object(
                co, "_schema_allows_mid", return_value=True
            ):
                res = co.generate_beat_clip(
                    beat,
                    start_image=start,
                    end_image=end,
                    out_mp4=out,
                    provider="luma",
                    continuity_mode="long_take",
                    tier="previs",
                    route_fn=fake_route,
                    mid_image=mid,
                )
            self.assertTrue(res["long_take"])
            self.assertTrue(res["mid_keyframes"])
            self.assertEqual(calls[0].get("mid_image_paths"), [mid])
            self.assertEqual(calls[0].get("end_image_path"), end)

    def test_write_oneshot_deck(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pub = root / "public" / "cinema" / "t-oneshot"
            pub.mkdir(parents=True)
            master = pub / "oneshot_master.mp4"
            master.write_bytes(b"\x00" * 20_000)
            decks = root / "decks"
            decks.mkdir()
            with mock.patch.object(co, "ROOT", root), mock.patch.object(co, "DECKS_DIR", decks):
                path = co.write_oneshot_deck(
                    "t-oneshot",
                    "cinema/t-oneshot/oneshot_master.mp4",
                    topic="mountain lake meteor cabin wave",
                    duration_sec=20.0,
                    lang="ru",
                )
                data = json.loads(path.read_text(encoding="utf-8"))
                path_en = co.write_oneshot_deck(
                    "t-oneshot-en",
                    "cinema/t-oneshot/oneshot_master.mp4",
                    topic="mountain lake meteor cabin wave",
                    duration_sec=20.0,
                    lang="en",
                )
                data_en = json.loads(path_en.read_text(encoding="utf-8"))
            self.assertEqual(data["slug"], "t-oneshot")
            self.assertEqual(len(data["slides"]), 1)
            self.assertEqual(data["slides"][0]["type"], "cinema_clip")
            self.assertNotIn("badge", data["slides"][0].get("cinema", {}))
            self.assertFalse(data["burn_captions"])
            self.assertEqual(data["slides"][0]["cinema"]["src"], "cinema/t-oneshot/oneshot_master.mp4")
            self.assertEqual(data_en["voice"]["speaker"], "am_michael")
            self.assertEqual(data_en["lang"], "en")
            self.assertIn(co.ONESHOT_STORY_TEMPLATE, " ".join(data_en["credits_lines"]))

    def test_offline_only_refused(self) -> None:
        with self.assertRaises(co.CinemaOneshotError) as ctx:
            co.run_oneshot(
                "mountain lake cabin meteor wave",
                slug="x-oneshot",
                offline_only=True,
                budget=500,
            )
        self.assertIn("offline-only", str(ctx.exception).lower())

    def test_hero_requires_approve(self) -> None:
        with self.assertRaises(co.CinemaOneshotError) as ctx:
            co.run_oneshot(
                "mountain lake cabin meteor wave",
                slug="x-oneshot",
                tier="hero",
                approve_all=False,
                budget=500,
                route_fn=lambda *a, **k: {"ok": True},
            )
        self.assertIn("approve-all", str(ctx.exception))

    def test_budget_required(self) -> None:
        with self.assertRaises(co.CinemaOneshotError) as ctx:
            co.run_oneshot(
                "mountain lake cabin meteor wave",
                slug="x-oneshot",
                budget=None,
                route_fn=lambda *a, **k: {"ok": True},
            )
        self.assertIn("budget", str(ctx.exception).lower())

    def test_budget_below_estimate_fails_closed(self) -> None:
        with self.assertRaises(co.CinemaOneshotError) as ctx:
            co.run_oneshot(
                "mountain lake cabin meteor wave",
                slug="x-oneshot",
                provider="runway",
                budget=1,
                plan_source="template",
                route_fn=lambda *a, **k: {"ok": True},
            )
        msg = str(ctx.exception).lower()
        self.assertIn("budget", msg)
        self.assertIn("below estimated", msg)

    def test_missing_runway_key_fails_no_synthetic(self) -> None:
        """Without Runway key, oneshot must fail closed — never invent synthetic clips."""
        cleared = {k: "" for k in _CLOUD_KEY_ENVS}
        with mock.patch.dict(os.environ, cleared, clear=False), mock.patch.object(
            co, "runway_configured", return_value=False
        ), mock.patch.object(co, "_provider_has_key", return_value=False):
            with self.assertRaises(co.CinemaOneshotError) as ctx:
                co.run_oneshot(
                    "mountain lake cabin meteor wave destroys house",
                    slug="x-oneshot",
                    provider="runway",
                    budget=500,
                    route_fn=None,
                )
        msg = str(ctx.exception).lower()
        self.assertIn("runway", msg)
        self.assertTrue("api key" in msg or "configured" in msg or "missing" in msg)
        self.assertIn("synthetic", msg)
        self.assertNotIn("wrote synthetic", msg)

    def test_cli_requires_budget_arg(self) -> None:
        with self.assertRaises(SystemExit):
            co.main(
                [
                    "--topic",
                    "mountain lake cabin meteor wave",
                    "--slug",
                    "cli-budget-test",
                ]
            )

    def test_assemble_master_concat_list(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            c1 = td / "a.mp4"
            c2 = td / "b.mp4"
            # Minimal valid-enough files for ffmpeg may fail; mock subprocess
            c1.write_bytes(b"\x00" * 1000)
            c2.write_bytes(b"\x00" * 1000)
            out = td / "out.mp4"

            def fake_run(cmd, **kwargs):
                Path(cmd[-1]).write_bytes(b"\x00" * 20_000)
                return mock.Mock(returncode=0, stderr="", stdout="")

            with mock.patch.object(co, "_ffmpeg", return_value="ffmpeg"), mock.patch(
                "cinema_oneshot.subprocess.run", side_effect=fake_run
            ):
                path = co.assemble_master([c1, c2], out)
            self.assertTrue(path.is_file())
            self.assertGreater(path.stat().st_size, 10_000)

    def test_generate_keyframe_pair_with_mid(self) -> None:
        beat = co.OneshotBeat(
            id="b1",
            duration_sec=5,
            start_prompt="start scene",
            end_prompt="end scene",
            motion_prompt="motion",
            mid_prompt="mid scene",
        )
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)

            def fake_route(provider, kind, **kwargs):
                Path(kwargs["out_path"]).write_bytes(b"\x00" * 64)
                return {"ok": True, "provider": provider, "path": str(kwargs["out_path"]), "task_id": "img1"}

            start, end, mid, receipts = co.generate_keyframe_pair(
                beat,
                work_dir=td,
                image_provider="runway",
                route_fn=fake_route,
                with_mid=True,
            )
            self.assertTrue(start.is_file())
            self.assertTrue(end.is_file())
            self.assertIsNotNone(mid)
            assert mid is not None
            self.assertTrue(mid.is_file())
            kinds = [r["kind"] for r in receipts]
            self.assertEqual(kinds, ["start_keyframe", "mid_keyframe", "end_keyframe"])


if __name__ == "__main__":
    unittest.main()
