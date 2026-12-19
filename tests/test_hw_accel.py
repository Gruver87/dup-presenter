"""Intel laptop profile: Quick Sync encoder choice + Remotion worker cap (scripts/hw_accel.py)."""

from __future__ import annotations

import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import broadcast_encode as be  # noqa: E402
import hw_accel as hw  # noqa: E402
import media_qa  # noqa: E402


def _cp(returncode: int, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


class EncoderChoiceTests(unittest.TestCase):
    def setUp(self) -> None:
        hw._QSV_CACHE.clear()

    def tearDown(self) -> None:
        hw._QSV_CACHE.clear()

    def test_cpu_never_probes(self) -> None:
        with mock.patch.object(hw.subprocess, "run") as run:
            choice = hw.resolve_video_encoder("cpu", "ffmpeg-fake")
        self.assertEqual(choice["encoder"], "libx264")
        run.assert_not_called()

    def test_auto_without_qsv_encoder_falls_back_silently(self) -> None:
        with mock.patch.object(hw.subprocess, "run", return_value=_cp(0, stdout=" V..... libx264  H.264")):
            choice = hw.resolve_video_encoder("auto", "ffmpeg-fake")
        self.assertEqual(choice["encoder"], "libx264")
        self.assertIn("not in ffmpeg -encoders", choice["reason"])

    def test_auto_with_listed_but_broken_qsv_falls_back(self) -> None:
        runs = [_cp(0, stdout=" V..... h264_qsv  Intel QSV"), _cp(1, stderr="Error creating a MFX session: -9.")]
        with mock.patch.object(hw.subprocess, "run", side_effect=runs):
            choice = hw.resolve_video_encoder("auto", "ffmpeg-fake")
        self.assertEqual(choice["encoder"], "libx264")
        self.assertIn("test encode failed", choice["reason"])

    def test_auto_with_working_qsv_picks_it_and_test_encodes_one_frame(self) -> None:
        runs = [_cp(0, stdout=" V..... h264_qsv  Intel QSV"), _cp(0)]
        with mock.patch.object(hw.subprocess, "run", side_effect=runs) as run:
            choice = hw.resolve_video_encoder("auto", "ffmpeg-fake")
        self.assertEqual(choice["encoder"], "h264_qsv")
        test_cmd = run.call_args_list[1].args[0]
        self.assertEqual(test_cmd[test_cmd.index("-frames:v") + 1], "1")
        self.assertIn("h264_qsv", test_cmd)

    def test_probe_is_cached_per_ffmpeg(self) -> None:
        runs = [_cp(0, stdout="h264_qsv"), _cp(0)]
        with mock.patch.object(hw.subprocess, "run", side_effect=runs) as run:
            hw.resolve_video_encoder("auto", "ffmpeg-fake")
            hw.resolve_video_encoder("auto", "ffmpeg-fake")
        self.assertEqual(run.call_count, 2)

    def test_explicit_qsv_fails_closed(self) -> None:
        with mock.patch.object(hw.subprocess, "run", return_value=_cp(0, stdout="libx264")):
            with self.assertRaises(hw.HwAccelError):
                hw.resolve_video_encoder("qsv", "ffmpeg-fake")

    def test_missing_ffmpeg_is_a_fallback_not_a_crash(self) -> None:
        with mock.patch.object(hw.subprocess, "run", side_effect=FileNotFoundError("ffmpeg")):
            choice = hw.resolve_video_encoder("auto", "ffmpeg-fake")
        self.assertEqual(choice["encoder"], "libx264")

    def test_unknown_mode_refused(self) -> None:
        with self.assertRaises(hw.HwAccelError):
            hw.resolve_video_encoder("cuda", "ffmpeg-fake")

    def test_env_default(self) -> None:
        with mock.patch.dict(os.environ, {hw.HW_ACCEL_ENV: "cpu"}):
            self.assertEqual(hw.default_hw_accel_mode(), "cpu")
        with mock.patch.dict(os.environ, {hw.HW_ACCEL_ENV: "bogus"}):
            self.assertEqual(hw.default_hw_accel_mode(), "auto")


class QsvArgsTests(unittest.TestCase):
    def test_qsv_args_keep_media_qa_ceiling_and_profile(self) -> None:
        args = be.broadcast_video_args(crf=16, maxrate="14M", bufsize="28M", preset="slow",
                                       sharpen_cas=0.35, encoder="h264_qsv")
        joined = " ".join(args)
        for needle in (
            "-c:v h264_qsv", "-preset slow", "-profile:v high", "-level:v 41",
            "-global_quality 16", "-b:v 9800k", "-maxrate 14M", "-bufsize 28M", "-g 60", "-r 30",
            "colour_primaries=1", "transfer_characteristics=1", "-vf cas=0.35,format=nv12",
        ):
            self.assertIn(needle, joined)
        self.assertNotIn("libx264", joined)
        self.assertNotIn("-crf", joined)

    def test_qsv_uhd_level_and_preset_mapping(self) -> None:
        args = be.broadcast_video_args(crf=15, maxrate="45M", bufsize="90M", preset="ultrafast",
                                       target_width=3840, target_height=2160,
                                       h264_level=be.UHD_H264_LEVEL, encoder="h264_qsv")
        joined = " ".join(args)
        self.assertIn("-level:v 51", joined)
        self.assertIn("-preset veryfast", joined)
        self.assertIn("-b:v 31500k", joined)

    def test_unknown_encoder_refused(self) -> None:
        with self.assertRaises(be.BroadcastEncodeError):
            be.broadcast_video_args(crf=16, maxrate="14M", bufsize="28M", encoder="h264_nvenc")


class ConcurrencyTests(unittest.TestCase):
    def test_igpu_3d_capped_by_ram_and_ceiling(self) -> None:
        self.assertEqual(hw.remotion_concurrency(heavy_3d=True, free_ram_gb=22, cpu_count=16,
                                                 discrete_gpu=False)["concurrency"], 6)
        self.assertEqual(hw.remotion_concurrency(heavy_3d=True, free_ram_gb=6.0, cpu_count=12,
                                                 discrete_gpu=False)["concurrency"], 2)
        self.assertEqual(hw.remotion_concurrency(heavy_3d=True, free_ram_gb=4.0, cpu_count=12,
                                                 discrete_gpu=False)["concurrency"], 1)

    def test_igpu_2d_capped_by_cpu_and_ram(self) -> None:
        self.assertEqual(hw.remotion_concurrency(heavy_3d=False, free_ram_gb=32, cpu_count=12,
                                                 discrete_gpu=False)["concurrency"], 6)
        self.assertEqual(hw.remotion_concurrency(heavy_3d=False, free_ram_gb=5.0, cpu_count=12,
                                                 discrete_gpu=False)["concurrency"], 3)
        self.assertEqual(hw.remotion_concurrency(heavy_3d=False, free_ram_gb=32, cpu_count=2,
                                                 discrete_gpu=False)["concurrency"], 1)

    def test_never_below_one_even_when_ram_is_exhausted(self) -> None:
        self.assertEqual(hw.remotion_concurrency(heavy_3d=True, free_ram_gb=0.5, cpu_count=8,
                                                 discrete_gpu=False)["concurrency"], 1)

    def test_discrete_gpu_keeps_default_unless_ram_is_short(self) -> None:
        self.assertIsNone(hw.remotion_concurrency(heavy_3d=True, free_ram_gb=32, cpu_count=12,
                                                  discrete_gpu=True)["concurrency"])
        self.assertEqual(hw.remotion_concurrency(heavy_3d=True, free_ram_gb=6.5, cpu_count=12,
                                                 discrete_gpu=True)["concurrency"], 2)

    def test_unknown_ram_is_conservative_on_igpu(self) -> None:
        self.assertEqual(hw.remotion_concurrency(heavy_3d=True, free_ram_gb=None, cpu_count=8,
                                                 discrete_gpu=False)["concurrency"], 1)

    def test_heavy_3d_detection(self) -> None:
        self.assertTrue(hw.deck_has_heavy_3d([{"type": "title"}, {"type": "universe_inside_3d"}]))
        self.assertTrue(hw.deck_has_heavy_3d([{"type": "cinema_stage"}]))
        self.assertFalse(hw.deck_has_heavy_3d([{"type": "title"}, {"type": "bullets"}]))

    def test_heavy_types_are_real_slide_types(self) -> None:
        from deck_constants import ALLOWED_TYPES

        self.assertTrue(hw.HEAVY_3D_TYPES <= set(ALLOWED_TYPES))

    def test_discrete_gpu_names(self) -> None:
        self.assertFalse(hw.has_discrete_gpu(["Intel(R) Graphics", "Honor Virtual Display Device"]))
        self.assertFalse(hw.has_discrete_gpu(["AMD Radeon(TM) Graphics"]))
        self.assertTrue(hw.has_discrete_gpu(["Intel(R) UHD Graphics", "NVIDIA GeForce RTX 4060 Laptop GPU"]))
        self.assertTrue(hw.has_discrete_gpu(["AMD Radeon RX 7600M"]))


class BuildDeckFlagTests(unittest.TestCase):
    def test_flags_and_defaults(self) -> None:
        import build_deck

        with mock.patch.dict(os.environ, {hw.HW_ACCEL_ENV: ""}):
            parser = build_deck.build_arg_parser()
        args = parser.parse_args(["deck.json"])
        self.assertEqual(args.hw_accel, "auto")
        self.assertEqual(args.concurrency, "auto")
        args = parser.parse_args(["deck.json", "--hw-accel", "cpu", "--concurrency", "3"])
        self.assertEqual(args.hw_accel, "cpu")
        with self.assertRaises(SystemExit), mock.patch("sys.stderr", new_callable=io.StringIO):
            parser.parse_args(["deck.json", "--hw-accel", "nvenc"])

    def test_resolve_concurrency(self) -> None:
        import build_deck

        self.assertEqual(build_deck.resolve_remotion_concurrency("3", [])["concurrency"], 3)
        for bad in ("0", "-1", "many"):
            with self.assertRaises(ValueError):
                build_deck.resolve_remotion_concurrency(bad, [])
        auto = build_deck.resolve_remotion_concurrency("auto", [{"type": "universe_inside_3d"}])
        self.assertIn("reason", auto)


class LiveEncodeTests(unittest.TestCase):
    """Real ffmpeg: auto mode output passes the Media QA video gates; a broken QSV encode retries on x264."""

    @classmethod
    def setUpClass(cls) -> None:
        try:
            cls.ffmpeg = be._find_encoder_ffmpeg()
        except be.BroadcastEncodeError as exc:
            raise unittest.SkipTest(str(exc))
        cls.tmp = Path(tempfile.mkdtemp(prefix="hwaccel_"))

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _source(self, name: str) -> Path:
        out = self.tmp / f"{name}.mp4"
        subprocess.run([
            str(self.ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=3",
            "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=3",
            "-c:v", "mpeg4", "-q:v", "2", "-c:a", "aac", str(out),
        ], check=True, capture_output=True)
        return out

    def _video(self, path: Path) -> dict:
        streams = media_qa._probe_streams(path)["streams"]
        return next(s for s in streams if s.get("codec_type") == "video")

    def test_auto_output_meets_broadcast_profile(self) -> None:
        src = self._source("auto")
        res = be.broadcast_encode(src, maxrate="6M", bufsize="12M", hw_accel="auto")
        self.assertIn(res["encoder"], ("h264_qsv", "libx264"))
        v = self._video(src)
        self.assertEqual(v["pix_fmt"], "yuv420p")
        self.assertEqual(v["r_frame_rate"], "30/1")
        self.assertEqual(v.get("color_primaries"), "bt709")
        self.assertEqual(str(v.get("level")), "41")
        # Short 3s clips with bufsize=12M can overshoot maxrate=6M slightly under VBV.
        self.assertLessEqual(int(v.get("bit_rate") or 0), 6_600_000)

    def test_failed_qsv_encode_retries_with_libx264_in_auto(self) -> None:
        src = self._source("fallback")
        real_args = be.broadcast_video_args

        def broken_qsv(**kw):
            if kw.get("encoder") == "h264_qsv":
                return ["-c:v", "dup_no_such_encoder"]
            return real_args(**kw)

        fake_choice = {"mode": "auto", "encoder": "h264_qsv", "reason": "forced for test"}
        with mock.patch.object(hw, "resolve_video_encoder", return_value=fake_choice), \
             mock.patch.object(be, "broadcast_video_args", side_effect=broken_qsv):
            res = be.broadcast_encode(src, maxrate="6M", bufsize="12M", hw_accel="auto")
        self.assertEqual(res["encoder"], "libx264")
        self.assertIn("retried with libx264", res["encoder_reason"])
        self.assertEqual(self._video(src)["pix_fmt"], "yuv420p")

    def test_failed_explicit_qsv_encode_does_not_fall_back(self) -> None:
        src = self._source("strict")
        fake_choice = {"mode": "qsv", "encoder": "h264_qsv", "reason": "forced for test"}

        def broken(**kw):
            return ["-c:v", "dup_no_such_encoder"]

        with mock.patch.object(hw, "resolve_video_encoder", return_value=fake_choice), \
             mock.patch.object(be, "broadcast_video_args", side_effect=broken):
            with self.assertRaises(be.BroadcastEncodeError):
                be.broadcast_encode(src, maxrate="6M", bufsize="12M", hw_accel="qsv")


if __name__ == "__main__":
    unittest.main()
