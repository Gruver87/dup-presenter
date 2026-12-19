"""Unit & integration tests for Studio Upgrades (Stages 1-4):
  1. Visual QA contact-sheet frame extraction (scripts/visual_qa_frames.py)
  2. Poly Haven CC0 catalog & fail-closed host guard (scripts/polyhaven_catalog.py)
  3. Cinematic transitions & auto-SFX mapping (scripts/build_deck.py)
  4. Local ComfyUI loopback-only adapter (scripts/comfyui_adapter.py)
  5. Local Voice-to-Deck generator (scripts/voice_to_deck.py)
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_deck  # noqa: E402
from deck_constants import ALLOWED_TRANSITIONS  # noqa: E402
import comfyui_adapter  # noqa: E402
import polyhaven_catalog  # noqa: E402
import visual_qa_frames  # noqa: E402
import voice_to_deck  # noqa: E402


class TestVisualQAFrames(unittest.TestCase):
    def test_invalid_slug_and_missing_video_fail_closed(self) -> None:
        with self.assertRaises(visual_qa_frames.VisualQAError):
            visual_qa_frames.extract_qa_frames("../evil")
        with TemporaryDirectory() as td:
            with self.assertRaises(visual_qa_frames.VisualQAError):
                visual_qa_frames.extract_qa_frames("no-such-video", out_dir=Path(td), work_dir=Path(td))

    def test_extract_frames_from_real_synthetic_mp4(self) -> None:
        from audio_fx import AudioFXError, find_ffprobe
        try:
            import imageio_ffmpeg
            ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
            find_ffprobe()
        except (ImportError, AudioFXError):
            self.skipTest("full ffmpeg/ffprobe unavailable")
        with TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            work_dir = Path(td) / "work"
            out_dir.mkdir()
            mp4 = out_dir / "qa-demo.mp4"
            r = subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x0a1428:s=320x180:d=2", "-pix_fmt", "yuv420p", str(mp4)],
                capture_output=True, text=True, timeout=20,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            res = visual_qa_frames.extract_qa_frames("qa-demo", out_dir=out_dir, work_dir=work_dir, max_frames=3)
            self.assertTrue(res["ok"])
            self.assertEqual(res["width"], 320)
            self.assertEqual(res["height"], 180)
            self.assertFalse(res["is_portrait"])
            self.assertEqual(len(res["frames"]), 3)
            for f in res["frames"]:
                self.assertTrue((work_dir / "qa-demo" / "qa_frames" / f["file"]).is_file())


class TestPolyHavenCatalog(unittest.TestCase):
    def test_search_filters_and_sorts_by_downloads(self) -> None:
        fake_catalog = {
            "studio_small_09": {"name": "Studio Small 09", "categories": ["studio"], "tags": ["softbox"], "download_count": 50000},
            "neon_street": {"name": "Neon Street", "categories": ["night"], "tags": ["cyber", "studio"], "download_count": 120000},
            "forest_day": {"name": "Forest Day", "categories": ["outdoor"], "tags": ["trees"], "download_count": 90000},
        }
        res = polyhaven_catalog.search_polyhaven("studio", kind="hdris", limit=5, fetcher=lambda _u: fake_catalog)
        self.assertEqual([x["id"] for x in res], ["neon_street", "studio_small_09"])
        self.assertEqual(res[0]["license"], "CC0-1.0")

    def test_refuses_invalid_kind_and_bad_download_host(self) -> None:
        with self.assertRaises(polyhaven_catalog.PolyHavenError):
            polyhaven_catalog.search_polyhaven("studio", kind="textures")
        with self.assertRaises(polyhaven_catalog.PolyHavenError):
            polyhaven_catalog._check_download_host("http://dl.polyhaven.org/file.hdr")
        with self.assertRaises(polyhaven_catalog.PolyHavenError):
            polyhaven_catalog._check_download_host("https://evil.example.com/file.hdr")

    def test_pick_file_entry_hdris_and_models(self) -> None:
        hdri_payload = {"hdri": {"1k": {"hdr": {"url": "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/studio_1k.hdr"}}}}
        url, fname = polyhaven_catalog._pick_file_entry(hdri_payload, "hdris", "1k")
        self.assertTrue(url.startswith("https://dl.polyhaven.org/"))
        self.assertEqual(fname, "studio_1k.hdr")

        model_payload = {"gltf": {"1k": {"gltf": {"url": "https://dl.polyhaven.org/file/ph-assets/Models/gltf/1k/chair_1k.gltf"}}}}
        murl, mfname = polyhaven_catalog._pick_file_entry(model_payload, "models", "1k")
        self.assertEqual(mfname, "chair_1k.gltf")
        self.assertIn("polyhaven.org", murl)


class TestCinematicTransitions(unittest.TestCase):
    def test_cinematic_transitions_registered_and_validated(self) -> None:
        for tr in ("whip-pan", "light-leak", "zoom-blur", "flash-cut"):
            self.assertIn(tr, ALLOWED_TRANSITIONS)
            self.assertIn(tr, build_deck.CINEMATIC_TRANSITION_SFX)

        deck = {
            "slug": "tr-test",
            "brand": "Test",
            "lang": "en",
            "theme": "neon_cyber",
            "transition": {"style": "light-leak", "frames": 12},
            "slides": [
                {"id": "s1", "type": "hero_3d", "title": "Opening", "subtitle": "Sub", "voice_text": "Opening line here.", "transition": "whip-pan"},
                {"id": "s2", "type": "outro_3d", "title": "Closing", "subtitle": "End", "voice_text": "Closing line here."},
            ],
        }
        build_deck.validate_deck(deck, check_assets=False)

        bad_deck = {
            **deck,
            "slides": [
                {"id": "s1", "type": "hero_3d", "title": "Opening", "subtitle": "Sub", "voice_text": "Line.", "transition": "teleport-invalid"},
            ],
        }
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.validate_deck(bad_deck, check_assets=False)


class TestComfyUIAdapter(unittest.TestCase):
    def test_refuses_non_loopback_hosts(self) -> None:
        with self.assertRaises(comfyui_adapter.ComfyUIError):
            comfyui_adapter.resolve_comfyui_url("https://api.example.com:8188")
        self.assertEqual(comfyui_adapter.resolve_comfyui_url("http://127.0.0.1:8188/"), "http://127.0.0.1:8188")

    def test_probe_unreachable_returns_available_false(self) -> None:
        st = comfyui_adapter.probe_comfyui("http://127.0.0.1:19999", timeout_sec=0.3)
        self.assertFalse(st["available"])


class TestVoiceToDeck(unittest.TestCase):
    def test_segments_to_deck_builds_diverse_slides(self) -> None:
        segs = [
            {"start": 0.0, "end": 13.0, "text": "Welcome to DUP Presenter. Today we build studio videos locally."},
            {"start": 13.5, "end": 27.0, "text": "Our pipeline renders 1080p high quality video with full media QA."},
            {"start": 27.5, "end": 41.0, "text": "Zero cloud lock-in and complete deterministic control over every frame."},
            {"start": 41.5, "end": 54.0, "text": "Try it now and build your next presentation in minutes."},
        ]
        deck = voice_to_deck.segments_to_deck(segs, slug="live-voice-demo", title="Live Demo", lang="en")
        self.assertEqual(deck["slug"], "live-voice-demo")
        self.assertEqual(len(deck["slides"]), 4)
        types = [s["type"] for s in deck["slides"]]
        for i in range(1, len(types)):
            self.assertNotEqual(types[i], types[i - 1], "consecutive duplicate slide types must not occur")
        build_deck.validate_deck(deck, check_assets=False)

    def test_missing_audio_fails_closed(self) -> None:
        with self.assertRaises(voice_to_deck.VoiceToDeckError):
            voice_to_deck.trim_silence(Path("nonexistent_audio.wav"), Path("out.wav"))
        with self.assertRaises(voice_to_deck.VoiceToDeckError):
            voice_to_deck.transcribe_voice(Path("nonexistent_audio.wav"))


class TestVideoDefectFlags(unittest.TestCase):
    def test_black_defect_is_flagged_with_timecode(self) -> None:
        import imageio_ffmpeg
        from visual_qa_frames import analyze_video_flags

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        with TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            work_dir = Path(td) / "work"
            out_dir.mkdir()
            mp4 = out_dir / "flag-demo.mp4"
            # Moving test pattern (not frozen) -> black 1 s in the middle -> moving pattern again.
            r = subprocess.run(
                [
                    ffmpeg, "-y", "-v", "error",
                    "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=3",
                    "-f", "lavfi", "-i", "color=c=black:size=320x180:rate=25:duration=1",
                    "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=3",
                    "-filter_complex", "[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]",
                    "-map", "[v]", "-pix_fmt", "yuv420p", str(mp4),
                ],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            res = analyze_video_flags("flag-demo", out_dir=out_dir, work_dir=work_dir)
            self.assertEqual(res["verdict"], "FAIL")
            black = [f for f in res["flags"] if f["kind"] == "black"]
            self.assertEqual(len(black), 1)
            self.assertGreaterEqual(black[0]["start"], 2.8)
            self.assertLessEqual(black[0]["end"], 4.2)
            again = analyze_video_flags("flag-demo", out_dir=out_dir, work_dir=work_dir)
            self.assertTrue(again["cached"])

    def test_clean_moving_video_passes(self) -> None:
        import imageio_ffmpeg
        from visual_qa_frames import analyze_video_flags

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        with TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            work_dir = Path(td) / "work"
            out_dir.mkdir()
            mp4 = out_dir / "clean-demo.mp4"
            r = subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=4",
                 "-pix_fmt", "yuv420p", str(mp4)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            res = analyze_video_flags("clean-demo", out_dir=out_dir, work_dir=work_dir)
            self.assertEqual(res["verdict"], "PASS")
            self.assertEqual(res["flags"], [])


class TestFullFrameLightbox(unittest.TestCase):
    def test_full_frame_extracted_and_bounds_checked(self) -> None:
        import imageio_ffmpeg
        from visual_qa_frames import VisualQAError, extract_full_frame

        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        with TemporaryDirectory() as td:
            out_dir = Path(td) / "out"
            work_dir = Path(td) / "work"
            out_dir.mkdir()
            mp4 = out_dir / "lb-demo.mp4"
            r = subprocess.run(
                [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=2",
                 "-pix_fmt", "yuv420p", str(mp4)],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(r.returncode, 0, r.stderr)
            res = extract_full_frame("lb-demo", 1.0, out_dir=out_dir, work_dir=work_dir)
            self.assertEqual((res["width"], res["height"]), (320, 180))
            self.assertTrue((work_dir / "lb-demo" / "qa_frames" / res["url"].rsplit("/", 1)[1]).is_file())
            with self.assertRaises(VisualQAError):
                extract_full_frame("lb-demo", 99.0, out_dir=out_dir, work_dir=work_dir)
            with self.assertRaises(VisualQAError):
                extract_full_frame("../bad", 0.5, out_dir=out_dir, work_dir=work_dir)


if __name__ == "__main__":
    unittest.main()
