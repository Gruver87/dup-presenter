"""Tests for Stage A: 1-click Media Hub / Poly Haven slide insert, auto credits_lines,
Pexels/Pixabay stock search guard, and Visual QA Before/After comparison.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import media_hub_insert  # noqa: E402
import stock_media  # noqa: E402
import visual_qa_frames  # noqa: E402


def _make_sample_deck(slug: str) -> dict:
    return {
        "slug": slug,
        "brand": "DUP Labs",
        "lang": "en",
        "theme": "neon_cyber",
        "voice": {"engine": "kokoro_v1", "lang": "en", "speaker": "am_michael"},
        "slides": [
            {"id": "s1", "type": "hero_3d", "title": "Intro", "voice_text": "Hello world intro."},
            {"id": "s2", "type": "broll_cinematic", "title": "Space", "voice_text": "Deep space view.", "broll": {}},
            {"id": "s3", "type": "screen_split", "title": "Screens", "voice_text": "Look at screens.", "screens": [{"src": "demo/nebula.jpg", "caption": "Init"}]},
            {"id": "s4", "type": "outro_3d", "title": "End", "voice_text": "Thanks for watching."},
        ],
    }


class TestMediaHubInsert(unittest.TestCase):
    def test_insert_local_image_and_auto_credits_dedup(self) -> None:
        with TemporaryDirectory() as td:
            base = Path(td)
            decks_dir = base / "decks"
            public_dir = base / "public"
            out_dir = base / "out"
            decks_dir.mkdir()
            (public_dir / "demo").mkdir(parents=True)
            img = public_dir / "demo" / "nebula.jpg"
            img.write_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 128)
            (decks_dir / "my-deck.json").write_text(json.dumps(_make_sample_deck("my-deck")), encoding="utf-8")

            res = media_hub_insert.insert_media_into_slide(
                slug="my-deck",
                slide_id="s2",
                local_path="demo/nebula.jpg",
                title="Carina Nebula",
                creator="NASA/ESA",
                license_name="Public Domain",
                source="NASA",
                decks_dir=decks_dir,
                public_dir=public_dir,
                out_dir=out_dir,
            )
            self.assertTrue(res["ok"])
            self.assertEqual(res["attached_field"], "broll.image")
            self.assertEqual(res["public_path"], "demo/nebula.jpg")
            self.assertIn("Carina Nebula", res["credit_line"])

            # Second insert with same credit must not duplicate credits_lines or credits file
            media_hub_insert.insert_media_into_slide(
                slug="my-deck",
                slide_id="s3",
                local_path="public/demo/nebula.jpg",
                title="Carina Nebula",
                creator="NASA/ESA",
                license_name="Public Domain",
                source="NASA",
                decks_dir=decks_dir,
                public_dir=public_dir,
                out_dir=out_dir,
            )
            saved = json.loads((decks_dir / "my-deck.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["slides"][1]["broll"]["image"], "demo/nebula.jpg")
            self.assertEqual(saved["slides"][2]["screens"][-1]["src"], "demo/nebula.jpg")
            self.assertEqual(len(saved["credits_lines"]), 1)
            txt = (out_dir / "my-deck_visual_credits.txt").read_text(encoding="utf-8")
            self.assertEqual(txt.count("Carina Nebula"), 1)

    def test_refuses_bad_slug_traversal_and_http_url(self) -> None:
        with TemporaryDirectory() as td:
            base = Path(td)
            decks_dir = base / "decks"
            public_dir = base / "public"
            decks_dir.mkdir()
            public_dir.mkdir()
            (decks_dir / "ok-deck.json").write_text(json.dumps(_make_sample_deck("ok-deck")), encoding="utf-8")

            with self.assertRaises(media_hub_insert.MediaInsertError):
                media_hub_insert.insert_media_into_slide(
                    slug="../evil", slide_id="s1", local_path="a.jpg", decks_dir=decks_dir, public_dir=public_dir,
                )
            with self.assertRaises(media_hub_insert.MediaInsertError):
                media_hub_insert.insert_media_into_slide(
                    slug="ok-deck", slide_id="s1", local_path="../secret.jpg", decks_dir=decks_dir, public_dir=public_dir,
                )
            with self.assertRaises(media_hub_insert.MediaInsertError):
                media_hub_insert.insert_media_into_slide(
                    slug="ok-deck", slide_id="s1", asset_url="http://example.com/a.jpg",
                    decks_dir=decks_dir, public_dir=public_dir,
                )
            with self.assertRaises(media_hub_insert.MediaInsertError):
                media_hub_insert.insert_media_into_slide(
                    slug="ok-deck", slide_id="missing", local_path="a.jpg",
                    decks_dir=decks_dir, public_dir=public_dir,
                )


class TestStockSearchFailClosed(unittest.TestCase):
    def test_unknown_provider_and_missing_key_fail_closed(self) -> None:
        with self.assertRaises(stock_media.StockMediaError):
            stock_media.search_stock_items("unknown_site", "galaxy")
        with mock.patch.dict(os.environ, {}, clear=True), mock.patch.object(stock_media, "load_media_keys", return_value={}):
            with self.assertRaises(stock_media.StockMediaError):
                stock_media.search_stock_items("pexels", "galaxy")


class TestVisualQACompare(unittest.TestCase):
    def test_compare_two_synthetic_videos_computes_sharpness(self) -> None:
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
            # Flat color (low sharpness) vs testsrc2 (high sharpness)
            for slug, src_filter in [("std-v", "color=c=0x102030:s=320x180:d=2"), ("hq-v", "testsrc2=s=320x180:d=2")]:
                r = subprocess.run(
                    [ffmpeg, "-y", "-v", "error", "-f", "lavfi", "-i", src_filter, "-pix_fmt", "yuv420p", str(out_dir / f"{slug}.mp4")],
                    capture_output=True, text=True, timeout=20,
                )
                self.assertEqual(r.returncode, 0, r.stderr)

            res = visual_qa_frames.compare_qa_videos("std-v", "hq-v", 1.0, out_dir=out_dir, work_dir=work_dir)
            self.assertTrue(res["ok"])
            self.assertGreater(res["after"]["sharpness"], res["before"]["sharpness"])
            with self.assertRaises(visual_qa_frames.VisualQAError):
                visual_qa_frames.compare_qa_videos("std-v", "hq-v", 99.0, out_dir=out_dir, work_dir=work_dir)


class TestStageAConsoleRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        import console_server
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), console_server.ConsoleHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def test_compare_and_insert_fail_closed_400(self) -> None:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/qa/compare?before=../a&after=b&sec=1", timeout=10)
            self.fail("expected 400")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/media/insert-slide",
            data=json.dumps({"slug": "../evil", "slide_id": "s1", "local_path": "x.jpg"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=10)
            self.fail("expected 400")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)


if __name__ == "__main__":
    unittest.main()
