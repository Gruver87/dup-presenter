"""Render quality (standard | high), CLI flag, deck validation, disk guard, filter chain, upscale fallback and SHA-256 cache.

Invariants under test:
- standard is the default and its encoder arguments do not change (no deband, crf 16).
- high = near-lossless intermediate + one final pass (scale -> deband -> cas, libx264 medium crf 15, maxrate 15M).
- high refuses without disk budget or without the cas/deband filters (fail-closed).
- image upscale: realesrgan when available, otherwise Lanczos with the reason logged; cache keyed by SHA-256.
"""

from __future__ import annotations

import hashlib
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
import build_deck  # noqa: E402
import media_qa  # noqa: E402
import media_upscale as mu  # noqa: E402
import render_quality as rq  # noqa: E402
import upscale_images as ui  # noqa: E402


def _deck(**extra) -> dict:
    deck = {
        "slug": "rq-check",
        "lang": "en",
        "aspect": "16:9",
        "theme": "neon_cyber",
        "caption_style": "box",
        "background": {"enabled": False},
        "music": {"enabled": False},
        "voice": {"engine": "kokoro_v1", "lang": "en", "speaker": "am_michael", "rate": "86%"},
        "slides": [
            {
                "id": "s1",
                "type": "cinema_clip",
                "tag": "01",
                "title": "T",
                "voice_text": "Hello there.",
                "cinema": {
                    "loop": False,
                    "shots": [
                        {"src": "cinema/a.mp4", "duration_sec": 4.0},
                        {"src": "cinema/b.mp4", "duration_sec": 4.0},
                    ],
                },
            }
        ],
    }
    deck.update(extra)
    return deck


def _vf_of(args: list[str]) -> str:
    return args[args.index("-vf") + 1]


def _value_of(args: list[str], flag: str) -> str:
    return args[args.index(flag) + 1]


class CliFlagTests(unittest.TestCase):
    def test_hq_flag_defaults_to_standard(self) -> None:
        args = build_deck.build_arg_parser().parse_args(["decks/x.json", "--render"])
        self.assertFalse(args.hq)

    def test_hq_flag_parses(self) -> None:
        args = build_deck.build_arg_parser().parse_args(["decks/x.json", "--render", "--hq"])
        self.assertTrue(args.hq)

    def test_uhd_flag_parses(self) -> None:
        args = build_deck.build_arg_parser().parse_args(["decks/x.json", "--render", "--uhd"])
        self.assertTrue(args.uhd)

    def test_hq_flag_with_draft_still_parses(self) -> None:
        args = build_deck.build_arg_parser().parse_args(["decks/x.json", "--render", "--draft", "--hq"])
        self.assertTrue(args.hq and args.draft)


class RenderBlockValidationTests(unittest.TestCase):
    def test_absent_and_valid_values_are_accepted(self) -> None:
        for raw in (
            None,
            {},
            {"quality": "standard"},
            {"quality": "high"},
            {"quality": "uhd"},
            {"real_media": True},
            {"quality": "standard", "real_media": False},
            {"real_media_consensus": True},
            {"real_media": True, "real_media_consensus": False},
        ):
            rq.validate_render_block(raw)

    def test_non_bool_real_media_refused(self) -> None:
        with self.assertRaises(rq.RenderQualityError):
            rq.validate_render_block({"real_media": "yes"})

    def test_non_bool_real_media_consensus_refused(self) -> None:
        with self.assertRaises(rq.RenderQualityError):
            rq.validate_render_block({"real_media_consensus": 1})

    def test_unknown_quality_refused(self) -> None:
        with self.assertRaises(rq.RenderQualityError):
            rq.validate_render_block({"quality": "ultra"})

    def test_non_string_quality_refused(self) -> None:
        with self.assertRaises(rq.RenderQualityError):
            rq.validate_render_block({"quality": True})

    def test_non_object_refused(self) -> None:
        with self.assertRaises(rq.RenderQualityError):
            rq.validate_render_block("high")

    def test_unknown_key_refused(self) -> None:
        with self.assertRaises(rq.RenderQualityError):
            rq.validate_render_block({"quality": "high", "crf": 0})

    def test_deck_validation_refuses_bad_render_block(self) -> None:
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(_deck(render={"quality": "ultra"}), check_assets=False)

    def test_deck_validation_accepts_high(self) -> None:
        build_deck.validate_deck(_deck(render={"quality": "high"}), check_assets=False)

    def test_deck_validation_accepts_uhd(self) -> None:
        build_deck.validate_deck(_deck(render={"quality": "uhd"}), check_assets=False)


class ResolveQualityTests(unittest.TestCase):
    def test_default_is_standard(self) -> None:
        self.assertEqual(rq.resolve_render_quality(_deck()), ("standard", None))

    def test_deck_high_is_used(self) -> None:
        self.assertEqual(rq.resolve_render_quality(_deck(render={"quality": "high"})), ("high", None))

    def test_cli_hq_overrides_deck_standard(self) -> None:
        self.assertEqual(rq.resolve_render_quality(_deck(), cli_hq=True), ("high", None))

    def test_cli_uhd_wins_over_hq(self) -> None:
        self.assertEqual(rq.resolve_render_quality(_deck(), cli_hq=True, cli_uhd=True), ("uhd", None))

    def test_uhd_frame_size(self) -> None:
        self.assertEqual(rq.uhd_frame_size("16:9"), (3840, 2160))
        self.assertEqual(rq.uhd_frame_size("9:16"), (2160, 3840))

    def test_draft_forces_standard_and_reports_requested_high(self) -> None:
        quality, note = rq.resolve_render_quality(_deck(render={"quality": "high"}), draft=True)
        self.assertEqual(quality, "standard")
        self.assertIsNotNone(note)
        self.assertIn("ignored for --draft", note or "")

    def test_draft_standard_has_no_note(self) -> None:
        self.assertEqual(rq.resolve_render_quality(_deck(), draft=True), ("standard", None))


class DiskBudgetTests(unittest.TestCase):
    def test_budget_scales_with_duration_and_supersampling(self) -> None:
        one = rq.hq_required_free_bytes(60.0)
        self.assertGreater(one, rq.HQ_FIXED_MARGIN_BYTES)
        margin = rq.HQ_FIXED_MARGIN_BYTES
        self.assertEqual(rq.hq_required_free_bytes(60.0, scale=2.0) - margin, 4 * (one - margin))
        self.assertGreater(rq.hq_required_free_bytes(180.0), rq.hq_required_free_bytes(60.0))

    def test_refuses_when_free_space_is_short(self) -> None:
        need = rq.hq_required_free_bytes(180.0)
        with self.assertRaises(rq.RenderQualityError) as ctx:
            rq.assert_hq_disk_budget(Path("."), 180.0, free_bytes=need - 1)
        self.assertIn("high quality needs", str(ctx.exception))

    def test_accepts_when_enough(self) -> None:
        need = rq.hq_required_free_bytes(180.0)
        self.assertEqual(rq.assert_hq_disk_budget(Path("."), 180.0, free_bytes=need), need)

    def test_negative_duration_refused(self) -> None:
        with self.assertRaises(rq.RenderQualityError):
            rq.hq_required_free_bytes(-1.0)


class HqChainTests(unittest.TestCase):
    def test_intermediate_job_fields_are_near_lossless_full_chroma(self) -> None:
        fields = rq.hq_intermediate_job_fields(scale=1.0, hardware_acceleration="disable")
        self.assertEqual(fields["crf"], 1)  # CRF 0 is refused by Remotion for H.264
        self.assertEqual(fields["imageFormat"], "png")
        self.assertEqual(fields["pixelFormat"], "yuv444p")
        self.assertTrue(fields["intermediate"])
        self.assertFalse(fields["broadcastProfile"])

    def test_final_filter_chain_order_and_values(self) -> None:
        args = be.broadcast_video_args(
            crf=rq.HQ_FINAL_CRF, maxrate=rq.HQ_MAXRATE, bufsize=rq.HQ_BUFSIZE, preset=rq.HQ_FINAL_PRESET,
            sharpen_cas=rq.HQ_CAS_STRENGTH, target_width=1920, target_height=1080, deband=rq.HQ_DEBAND_FILTER,
        )
        self.assertEqual(_vf_of(args), "scale=1920:1080:flags=lanczos,deband=1thr=0.02:range=16,cas=0.35")
        self.assertEqual(_value_of(args, "-crf"), "15")
        self.assertEqual(_value_of(args, "-preset"), "medium")
        self.assertEqual(_value_of(args, "-maxrate"), rq.HQ_MAXRATE)
        self.assertEqual(_value_of(args, "-bufsize"), rq.HQ_BUFSIZE)
        self.assertEqual(_value_of(args, "-pix_fmt"), "yuv420p")

    def test_hq_maxrate_keeps_margin_under_media_qa_ceiling(self) -> None:
        # media_qa dynamic ceiling: 16 / 24 / 50 Mbps. HQ/UHD maxrate keep margin under ceiling.
        self.assertEqual(rq.HQ_MAXRATE, "22M")
        self.assertEqual(rq.UHD_MAXRATE, "45M")
        self.assertEqual(media_qa.video_bitrate_ceiling_bps("standard"), 16_000_000)
        self.assertEqual(media_qa.video_bitrate_ceiling_bps("high"), 24_000_000)
        self.assertEqual(media_qa.video_bitrate_ceiling_bps("uhd"), 50_000_000)
        self.assertLessEqual(int(rq.HQ_MAXRATE[:-1]) * 1_000_000, media_qa.VIDEO_MAX_BITRATE_HQ_BPS - 1_000_000)
        self.assertLessEqual(int(rq.UHD_MAXRATE[:-1]) * 1_000_000, media_qa.VIDEO_MAX_BITRATE_UHD_BPS - 1_000_000)
        with self.assertRaises(media_qa.MediaQAError):
            media_qa.video_bitrate_ceiling_bps("ultra")

    def test_standard_default_args_are_unchanged(self) -> None:
        args = be.broadcast_video_args(crf=be.DEFAULT_CRF, maxrate=be.DEFAULT_MAXRATE, bufsize=be.DEFAULT_BUFSIZE)
        self.assertEqual(be.DEFAULT_CRF, 16)
        self.assertEqual(_value_of(args, "-preset"), "slow")
        self.assertEqual(_value_of(args, "-maxrate"), "14M")
        self.assertNotIn("-vf", args)
        self.assertNotIn("deband", " ".join(args))

    def test_bad_deband_string_refused(self) -> None:
        with self.assertRaises(be.BroadcastEncodeError):
            be.broadcast_video_args(crf=15, maxrate="14M", bufsize="28M", deband="cas=0.5")

    def test_hq_master_refuses_without_filters(self) -> None:
        with mock.patch.object(rq, "ffmpeg_filter_names", return_value=frozenset({"scale"})):
            with self.assertRaises(rq.RenderQualityError):
                rq.assert_hq_filters("ffmpeg")

    def test_hq_master_accepts_when_filters_present(self) -> None:
        with mock.patch.object(rq, "ffmpeg_filter_names", return_value=frozenset({"scale", "cas", "deband"})):
            rq.assert_hq_filters("ffmpeg")


class RequiresFfmpeg(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        try:
            cls.ffmpeg = str(be._find_encoder_ffmpeg())
        except be.BroadcastEncodeError as exc:
            raise unittest.SkipTest(str(exc))
        cls.tmp = Path(tempfile.mkdtemp(prefix="rq_"))

    @classmethod
    def tearDownClass(cls) -> None:
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _image(self, name: str, size: str, seed_text: str = "") -> Path:
        out = self.tmp / name
        cmd = [self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
               f"testsrc=size={size}:rate=1:duration=1", "-frames:v", "1", str(out)]
        subprocess.run(cmd, check=True, capture_output=True)
        if seed_text:
            # Make the bytes differ without changing the dimensions: append a marker after the PNG end.
            with out.open("ab") as fh:
                fh.write(seed_text.encode("utf-8"))
        return out

    def _video(self, name: str, size: str) -> Path:
        out = self.tmp / name
        cmd = [self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
               f"testsrc=size={size}:rate=24:duration=1", "-c:v", "libx264", "-preset", "ultrafast",
               "-pix_fmt", "yuv420p", str(out)]
        subprocess.run(cmd, check=True, capture_output=True)
        return out


class FfmpegFilterTests(RequiresFfmpeg):
    def test_bundled_ffmpeg_has_required_filters(self) -> None:
        names = rq.ffmpeg_filter_names(self.ffmpeg)
        for required in ("scale", "cas", "deband"):
            self.assertIn(required, names)

    def test_missing_filter_is_reported_by_name(self) -> None:
        with mock.patch.object(rq, "ffmpeg_filter_names", return_value=frozenset({"scale", "cas"})):
            with self.assertRaises(rq.RenderQualityError) as ctx:
                rq.assert_hq_filters(self.ffmpeg)
        self.assertIn("deband", str(ctx.exception))


class HighQualityEncodeTests(RequiresFfmpeg):
    def test_final_pass_writes_dst_and_leaves_intermediate_untouched(self) -> None:
        src = self._video("intermediate_720.mp4", "1280x720")
        before = hashlib.sha256(src.read_bytes()).hexdigest()
        dst = self.tmp / "final_hq.mp4"
        result = be.broadcast_encode(
            src, dst_path=dst, crf=rq.HQ_FINAL_CRF, preset=rq.HQ_FINAL_PRESET, maxrate=rq.HQ_MAXRATE, bufsize=rq.HQ_BUFSIZE,
            sharpen_cas=rq.HQ_CAS_STRENGTH, deband=rq.HQ_DEBAND_FILTER, target_width=1920, target_height=1080,
        )
        self.assertTrue(dst.is_file() and dst.stat().st_size > 0)
        self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(), before)
        self.assertEqual(result["deband"], rq.HQ_DEBAND_FILTER)
        self.assertEqual(mu.probe_media_dimensions(dst), (1920, 1080))
        streams = media_qa._probe_streams(dst)["streams"]
        video = next(s for s in streams if s.get("codec_type") == "video")
        self.assertEqual(video.get("pix_fmt"), "yuv420p")

    def test_encode_refuses_when_deband_missing(self) -> None:
        src = self._video("nodeband_src.mp4", "1280x720")
        with mock.patch.object(rq, "ffmpeg_filter_names", return_value=frozenset({"scale", "cas"})):
            with self.assertRaises(be.BroadcastEncodeError):
                be.broadcast_encode(src, dst_path=self.tmp / "nodeband_dst.mp4", deband=rq.HQ_DEBAND_FILTER)


class UpscaleFallbackAndCacheTests(RequiresFfmpeg):
    def setUp(self) -> None:
        self.cache = self.tmp / f"cache_{self.id().split('.')[-1]}"
        self.pub = self.tmp / f"pub_{self.id().split('.')[-1]}"
        self.pub.mkdir(parents=True, exist_ok=True)

    def _fake_binary(self, *, succeed: bool) -> Path:
        """A stand-in realesrgan: copies input to output (success) or exits 3 (failure). Args: -i src -o dst -s 2."""
        if os.name == "nt":
            path = self.tmp / ("fake_realesrgan_ok.cmd" if succeed else "fake_realesrgan_fail.cmd")
            body = ("@echo off\r\ncopy /Y \"%~2\" \"%~4\" >nul\r\nexit /b 0\r\n" if succeed
                    else "@echo off\r\nexit /b 3\r\n")
        else:
            path = self.tmp / ("fake_realesrgan_ok.sh" if succeed else "fake_realesrgan_fail.sh")
            body = ("#!/bin/sh\ncp \"$2\" \"$4\"\nexit 0\n" if succeed else "#!/bin/sh\nexit 3\n")
        path.write_text(body, encoding="utf-8")
        path.chmod(0o755)
        return path

    def test_sha256_matches_hashlib(self) -> None:
        img = self._image("hash_me.png", "320x180")
        self.assertEqual(ui.sha256_file(img), hashlib.sha256(img.read_bytes()).hexdigest())

    def test_lanczos_fallback_is_logged_and_cached(self) -> None:
        img = self._image("weak_960.png", "960x540")
        with mock.patch.object(ui, "find_realesrgan", return_value=(None, "not installed (test)")):
            first = ui.upscale_image(img, target_w=1920, target_h=1080, cache_dir=self.cache)
            second = ui.upscale_image(img, target_w=1920, target_h=1080, cache_dir=self.cache)
        self.assertEqual(first.method, "lanczos")
        self.assertIn("realesrgan unavailable", first.fallback_reason or "")
        self.assertFalse(first.cached)
        self.assertTrue(second.cached)
        self.assertEqual(second.path, first.path)
        self.assertEqual(mu.probe_media_dimensions(first.path), (1920, 1080))

    def test_changed_source_bytes_miss_the_cache(self) -> None:
        a = self._image("cache_a.png", "960x540")
        b = self._image("cache_b.png", "960x540", seed_text="different-bytes")
        with mock.patch.object(ui, "find_realesrgan", return_value=(None, "test")):
            ra = ui.upscale_image(a, target_w=1920, target_h=1080, cache_dir=self.cache)
            rb = ui.upscale_image(b, target_w=1920, target_h=1080, cache_dir=self.cache)
        self.assertNotEqual(ra.sha256, rb.sha256)
        self.assertFalse(rb.cached)

    def test_realesrgan_success_is_reported_as_ai_method(self) -> None:
        img = self._image("ai_src.png", "960x540")
        fake = self._fake_binary(succeed=True)
        with mock.patch.object(ui, "find_realesrgan", return_value=(fake, None)):
            res = ui.upscale_image(img, target_w=1920, target_h=1080, cache_dir=self.cache)
        self.assertEqual(res.method, f"realesrgan-ncnn-vulkan -s {ui.REALESRGAN_SCALE} + lanczos")
        self.assertIsNone(res.fallback_reason)
        self.assertEqual(mu.probe_media_dimensions(res.path), (1920, 1080))

    def test_realesrgan_failure_falls_back_with_reason(self) -> None:
        img = self._image("ai_fail_src.png", "960x540")
        fake = self._fake_binary(succeed=False)
        with mock.patch.object(ui, "find_realesrgan", return_value=(fake, None)):
            res = ui.upscale_image(img, target_w=1920, target_h=1080, cache_dir=self.cache)
        self.assertEqual(res.method, "lanczos")
        self.assertTrue((res.fallback_reason or "").startswith("realesrgan failed, used lanczos"))

    def test_env_pointing_to_missing_binary_is_reported(self) -> None:
        with mock.patch.dict(os.environ, {ui.REALESRGAN_ENV: str(self.tmp / "nope.exe")}):
            binary, reason = ui.find_realesrgan()
        self.assertIsNone(binary)
        self.assertIn(ui.REALESRGAN_ENV, reason or "")

    def _binary_with_models(self, *, with_models: bool) -> Path:
        """A binary in its own folder, optionally with the model pair the release ships in ``models/``."""
        folder = self.tmp / ("bin_with_models" if with_models else "bin_no_models")
        folder.mkdir(parents=True, exist_ok=True)
        binary = folder / "realesrgan-ncnn-vulkan.exe"
        binary.write_bytes(b"MZ")
        if with_models:
            (folder / "models").mkdir(exist_ok=True)
            (folder / "models" / f"{ui.REALESRGAN_MODEL}.param").write_text("x", encoding="utf-8")
            (folder / "models" / f"{ui.REALESRGAN_MODEL}.bin").write_bytes(b"x")
        return binary

    def test_binary_without_model_files_is_refused_with_reason(self) -> None:
        binary = self._binary_with_models(with_models=False)
        with mock.patch.dict(os.environ, {ui.REALESRGAN_ENV: str(binary)}):
            found, reason = ui.find_realesrgan()
        self.assertIsNone(found)
        self.assertIn("model files are missing", reason or "")
        self.assertIn(ui.REALESRGAN_MODEL, reason or "")

    def test_binary_with_model_files_is_accepted(self) -> None:
        binary = self._binary_with_models(with_models=True)
        with mock.patch.dict(os.environ, {ui.REALESRGAN_ENV: str(binary)}):
            found, reason = ui.find_realesrgan()
        self.assertEqual(found, binary)
        self.assertIsNone(reason)

    def test_project_local_install_is_used_when_env_unset(self) -> None:
        binary = self._binary_with_models(with_models=True)
        env = {k: v for k, v in os.environ.items() if k != ui.REALESRGAN_ENV}
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(ui, "REALESRGAN_LOCAL_BIN", binary):
            found, reason = ui.find_realesrgan()
        self.assertEqual(found, binary)
        self.assertIsNone(reason)

    def test_realesrgan_argv_pins_photo_model_and_model_dir(self) -> None:
        binary = self._binary_with_models(with_models=True)
        src = self.tmp / "slide.png"
        src.write_bytes(b"x")
        dst = self.tmp / "out.png"
        def _fake_run(cmd, *, timeout, label):  # create the output file the real process would write
            out = Path(cmd[cmd.index("-o") + 1]) if "-o" in cmd else Path(cmd[-1])
            out.write_bytes(b"png")

        with mock.patch.object(ui, "_run_checked", side_effect=_fake_run) as run:
            ui._upscale_realesrgan(binary, src, dst, 1920, 1080, "ffmpeg")
        first_cmd = run.call_args_list[0].args[0]
        self.assertEqual(first_cmd[first_cmd.index("-n") + 1], "realesrgan-x4plus")
        self.assertEqual(first_cmd[first_cmd.index("-m") + 1], str(binary.parent / "models"))
        self.assertEqual(first_cmd[first_cmd.index("-s") + 1], str(ui.REALESRGAN_SCALE))
        self.assertIsInstance(first_cmd, list)

    def test_subprocess_is_never_run_with_shell(self) -> None:
        source = (ROOT / "scripts" / "upscale_images.py").read_text(encoding="utf-8")
        self.assertNotIn("shell=True", source)

    def test_deck_upscale_publishes_copy_and_records_method(self) -> None:
        self._image_into_pub("slide_weak.png", "960x540")
        deck = {"slides": [{"id": "s1", "type": "image", "image": "slide_weak.png"}]}
        with mock.patch.object(ui, "find_realesrgan", return_value=(None, "test")):
            actions = mu.upscale_deck_weak_sources(deck, public_dir=self.pub, cache_dir=self.cache)
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]["method"], "lanczos")
        self.assertEqual(len(actions[0]["sha256"]), 64)
        self.assertTrue(deck["slides"][0]["image"].startswith("_upscaled/"))
        self.assertEqual(mu.probe_media_dimensions(self.pub / deck["slides"][0]["image"]), (1920, 1080))
        # Original is untouched.
        self.assertEqual(mu.probe_media_dimensions(self.pub / "slide_weak.png"), (960, 540))

    def _image_into_pub(self, name: str, size: str) -> None:
        cmd = [self.ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
               f"testsrc=size={size}:rate=1:duration=1", "-frames:v", "1", str(self.pub / name)]
        subprocess.run(cmd, check=True, capture_output=True)

    def test_video_upscale_has_no_sharpening(self) -> None:
        vf = mu.video_upscale_vf(1920, 1080)
        self.assertNotIn("cas", vf)
        self.assertNotIn("deband", vf)
        self.assertIn("flags=lanczos", vf)


if __name__ == "__main__":
    unittest.main()


