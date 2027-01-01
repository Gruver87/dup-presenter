"""Confirmed Media QA honesty gates — freeze/motion, LUFS final, path resolve."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import audio_profiles  # noqa: E402
import build_deck  # noqa: E402
from deck_validation import _validate_safe_public_rel  # noqa: E402
import media_qa  # noqa: E402


class LoudnessToleranceTests(unittest.TestCase):
    def test_final_tighter_than_draft(self) -> None:
        # -14.2 is within draft +/-2.5 of -16, outside final +/-1.0
        self.assertTrue(audio_profiles.loudness_within_target(-14.2, -16.0, tolerance=2.5))
        self.assertFalse(audio_profiles.loudness_within_target(-14.2, -16.0, tolerance=1.0))


class MotionFreezeHelperTests(unittest.TestCase):
    def test_motion_slide_detection(self) -> None:
        resolved = {"slides": [{"type": "model_3d", "voice_text": "hi"}]}
        self.assertTrue(media_qa._resolved_has_motion_slides(resolved))
        self.assertTrue(media_qa._resolved_has_voice(resolved))
        self.assertFalse(media_qa._resolved_has_motion_slides({"slides": [{"type": "hero"}]}))


class PublicPathHardeningTests(unittest.TestCase):
    def test_rejects_escape_after_resolve(self) -> None:
        with self.assertRaises(build_deck.DeckValidationError):
            _validate_safe_public_rel("../secrets/x.mp4", "cinema.src", "s1")

    def test_accepts_plain_relative(self) -> None:
        rel = _validate_safe_public_rel("cinema/demo.mp4", "cinema.src", "s1")
        self.assertEqual(rel, "cinema/demo.mp4")


class SileroOfflineGuardTests(unittest.TestCase):
    def test_ensure_silero_refuses_download_when_disallowed(self) -> None:
        missing = Path("/nonexistent/silero/models/v3_en.pt")
        with mock.patch.object(
            build_deck,
            "SILERO_MODELS",
            {"en": ("https://example.invalid/v3_en.pt", missing)},
        ):
            with self.assertRaises(build_deck.DeckValidationError) as ctx:
                build_deck.ensure_silero("en", allow_download=False)
        self.assertIn("offline-only", str(ctx.exception).lower())


class SilenceSpanHonestyTests(unittest.TestCase):
    def test_whole_file_silence_is_kept(self) -> None:
        stderr = "silence_start: 0\nsilence_end: 10.0 | silence_duration: 10.0\n"
        spans = media_qa._parse_silence_spans(stderr, 10.0)
        self.assertTrue(spans)
        self.assertGreaterEqual(spans[0]["dur"], 9.0)

    def test_head_fade_only_is_dropped(self) -> None:
        stderr = "silence_start: 0.0\nsilence_end: 1.0 | silence_duration: 1.0\n"
        spans = media_qa._parse_silence_spans(stderr, 10.0)
        self.assertEqual(spans, [])

    def test_interior_silence_kept(self) -> None:
        stderr = "silence_start: 2.0\nsilence_end: 5.0 | silence_duration: 3.0\n"
        spans = media_qa._parse_silence_spans(stderr, 10.0)
        self.assertEqual(len(spans), 1)
        self.assertEqual(spans[0]["dur"], 3.0)

    def test_speech_band_both_detectors_fail_does_not_paint_zero(self) -> None:
        mp4 = ROOT / "tests" / "_fixtures_do_not_create_me.mp4"
        fake_loud = mock.Mock(
            returncode=0,
            stderr='{"input_i": -16.0, "input_tp": -1.5, "input_lra": 5.0}\n'
            "silence_start: 2.0\nsilence_end: 4.0 | silence_duration: 2.0\n",
        )
        fake_fail = mock.Mock(returncode=1, stderr="filter graph fail")
        with mock.patch.object(media_qa, "find_ffmpeg", return_value="ffmpeg"), \
                mock.patch.object(
                    media_qa.subprocess,
                    "run",
                    side_effect=[fake_loud, fake_fail, fake_fail],
                ):
            out = media_qa._measure_audio_qa(mp4, 10.0)
        self.assertEqual(out["speech_band_detector"], "failed")
        self.assertIsNone(out["max_speech_band_silence_sec"])

    def test_speech_band_fallback_used_when_primary_fails(self) -> None:
        mp4 = ROOT / "tests" / "_fixtures_do_not_create_me.mp4"
        fake_loud = mock.Mock(
            returncode=0,
            stderr='{"input_i": -16.0, "input_tp": -1.5, "input_lra": 5.0}\n',
        )
        fake_primary_fail = mock.Mock(returncode=8, stderr="highpass missing")
        fake_fallback_ok = mock.Mock(
            returncode=0,
            stderr="silence_start: 2.0\nsilence_end: 5.0 | silence_duration: 3.0\n",
        )
        with mock.patch.object(media_qa, "find_ffmpeg", return_value="ffmpeg"), \
                mock.patch.object(
                    media_qa.subprocess,
                    "run",
                    side_effect=[fake_loud, fake_primary_fail, fake_fallback_ok],
                ):
            out = media_qa._measure_audio_qa(mp4, 10.0)
        self.assertEqual(out["speech_band_detector"], "fallback_fullband")
        self.assertEqual(out["max_speech_band_silence_sec"], 3.0)

    def test_voice_present_detector_failed_is_hard(self) -> None:
        fake_probe = {
            "streams": [
                {
                    "codec_type": "video",
                    "codec_name": "h264",
                    "width": 1920,
                    "height": 1080,
                    "pix_fmt": "yuv420p",
                    "bit_rate": "8000000",
                    "r_frame_rate": "30/1",
                },
                {"codec_type": "audio", "codec_name": "aac", "sample_rate": "48000"},
            ],
            "format": {"duration": "10.0", "bit_rate": "9000000"},
        }
        fake_audio = {
            "integrated_lufs": -16.0,
            "true_peak_dbtp": -1.5,
            "lra": 5.0,
            "interior_silences": [],
            "max_interior_silence_sec": 0.0,
            "speech_band_silences": [],
            "max_speech_band_silence_sec": None,
            "speech_band_detector": "failed",
        }
        fake_video = {"black_defects": [], "max_freeze_sec": 0.0, "freezes": [], "picture": {"picture_present": True}}
        mp4 = ROOT / "tests" / "_fixtures_do_not_create_me.mp4"
        resolved = {
            "width": 1920,
            "height": 1080,
            "total_seconds": 10.0,
            "slug": "voice-lab",
            "slides": [{"type": "hero", "voice_text": "hello"}],
        }
        with mock.patch.object(media_qa, "_probe_streams", return_value=fake_probe), \
                mock.patch.object(media_qa, "_measure_audio_qa", return_value=fake_audio), \
                mock.patch.object(media_qa, "_measure_video_qa", return_value=fake_video), \
                mock.patch.object(Path, "is_file", return_value=True), \
                mock.patch.object(Path, "stat", return_value=mock.Mock(st_size=100_000)), \
                mock.patch.object(media_qa, "file_sha256", return_value="deadbeef"):
            qa = media_qa.run_media_qa(mp4, resolved=resolved, draft=False)
        names = {c["name"]: c for c in qa["checks"]}
        self.assertFalse(names["no_long_speech_band_dead_air"]["ok"])
        self.assertFalse(qa["ok"])


class RunMediaQaFreezeHardTests(unittest.TestCase):
    def test_motion_freeze_is_hard_when_resolved_has_3d(self) -> None:
        # Stub probe/audio/video so we only exercise freeze severity wiring.
        fake_probe = {
            "streams": [
                {"codec_type": "video", "codec_name": "h264", "width": 1920, "height": 1080,
                 "pix_fmt": "yuv420p", "bit_rate": "8000000", "r_frame_rate": "30/1"},
                {"codec_type": "audio", "codec_name": "aac", "sample_rate": "48000"},
            ],
            "format": {"duration": "10.0", "bit_rate": "9000000"},
        }
        fake_audio = {
            "integrated_lufs": -16.0,
            "true_peak_dbtp": -1.5,
            "lra": 5.0,
            "interior_silences": [],
            "max_interior_silence_sec": 0.0,
            "speech_band_silences": [],
            "max_speech_band_silence_sec": 0.0,
        }
        fake_video = {"black_defects": [], "max_freeze_sec": 4.5, "freezes": [], "picture": {"picture_present": True}}
        mp4 = ROOT / "tests" / "_fixtures_do_not_create_me.mp4"
        resolved = {
            "width": 1920,
            "height": 1080,
            "total_seconds": 10.0,
            "slug": "freeze-lab",
            "source_deck_sha256": "abc",
            "slides": [{"type": "model_3d", "voice_text": "x"}],
        }
        with mock.patch.object(media_qa, "_probe_streams", return_value=fake_probe), \
                mock.patch.object(media_qa, "_measure_audio_qa", return_value=fake_audio), \
                mock.patch.object(media_qa, "_measure_video_qa", return_value=fake_video), \
                mock.patch.object(Path, "is_file", return_value=True), \
                mock.patch.object(Path, "stat", return_value=mock.Mock(st_size=100_000)), \
                mock.patch.object(media_qa, "file_sha256", return_value="deadbeef"):
            qa = media_qa.run_media_qa(mp4, resolved=resolved, draft=False)
        names = {c["name"]: c for c in qa["checks"]}
        self.assertIn("no_motion_slide_freeze", names)
        self.assertFalse(names["no_motion_slide_freeze"]["ok"])
        self.assertEqual(names["no_motion_slide_freeze"]["severity"], "hard")
        self.assertEqual(qa["source_deck_sha256"], "abc")
        self.assertEqual(qa["lufs_tolerance"], 1.0)
        self.assertFalse(qa["ok"])


if __name__ == "__main__":
    unittest.main()
