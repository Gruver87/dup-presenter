"""Tests for Stage E: Unified AI Router, Smithsonian Open Access, and FreePD/Freesound CC0 Music Hub."""

from __future__ import annotations

import io
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request
import wave
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import archive_sources  # noqa: E402
import cinema_router  # noqa: E402
import music_hub  # noqa: E402


def _wav_bytes(seconds: float = 3.0, sr: int = 22050) -> bytes:
    t = np.linspace(0.0, seconds, int(seconds * sr), endpoint=False, dtype=np.float32)
    env = np.where(t >= 1.5, 0.45, 0.08).astype(np.float32)
    sig = env * np.sin(2.0 * np.pi * 180.0 * t)
    pcm = (np.clip(sig, -1.0, 1.0) * 32767.0).astype(np.int16).tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm)
    return buf.getvalue()


class TestCinemaRouter(unittest.TestCase):
    def test_status_and_fail_closed_providers(self) -> None:
        with mock.patch.object(cinema_router, "probe_comfyui", return_value={"reachable": False, "url": "http://127.0.0.1:8188", "error": "offline"}), \
             mock.patch.dict(os.environ, {}, clear=True):
            st = cinema_router.router_status()
            self.assertTrue(st["ok"])
            self.assertIsNone(st["default_provider"])
            for p in ("comfyui", "runway", "kling", "luma", "veo"):
                self.assertIn(p, st["providers"])
            with self.assertRaises(cinema_router.CinemaRouterError):
                cinema_router.route_generate("auto", "image", prompt="nebula", out_path=Path("x.png"))
            with self.assertRaises(cinema_router.CinemaRouterError):
                cinema_router.route_generate("kling", "video", prompt="nebula", out_path=Path("x.mp4"))
            with self.assertRaises(cinema_router.CinemaRouterError):
                cinema_router.route_generate("unknown_ai", "image", prompt="nebula", out_path=Path("x.png"))

    def test_auto_prefers_reachable_local_comfyui(self) -> None:
        with TemporaryDirectory() as td:
            out_p = Path(td) / "scene.png"
            # queue_workflow writes under dest_dir; router copies first outputs[].file -> out_path.
            comfy_file = Path(td) / "comfy_deadbeef_scene.png"
            comfy_file.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)

            def _fake_queue(wf, *, dest_dir=None, **kwargs):
                return {
                    "ok": True,
                    "prompt_id": "deadbeef",
                    "outputs": [{"file": str(comfy_file), "bytes": comfy_file.stat().st_size}],
                }

            with mock.patch.object(cinema_router, "probe_comfyui", return_value={"available": True, "url": "http://127.0.0.1:8188", "reason": "ready"}), \
                 mock.patch.object(cinema_router, "queue_workflow", side_effect=_fake_queue) as q_mock:
                st = cinema_router.router_status()
                self.assertTrue(st["providers"]["comfyui"]["reachable"])
                self.assertEqual(st["default_provider"], "comfyui")
                res = cinema_router.route_generate("auto", "image", prompt="dark studio", out_path=out_p)
            self.assertEqual(res["provider"], "comfyui")
            self.assertTrue(out_p.is_file())
            q_mock.assert_called_once()
            self.assertEqual(q_mock.call_args.kwargs.get("dest_dir"), out_p.parent)

    def test_comfyui_refuses_video_kind(self) -> None:
        with self.assertRaises(cinema_router.CinemaRouterError) as ctx:
            cinema_router.route_generate(
                "comfyui",
                "video",
                prompt="dark studio enough chars",
                out_path=Path("x.mp4"),
            )
        self.assertIn("text-to-image", str(ctx.exception).lower())

    def test_status_surfaces_probe_comfyui_reason_on_offline(self) -> None:
        with mock.patch.object(cinema_router, "probe_comfyui", return_value={"available": False, "url": "http://127.0.0.1:8188", "reason": "unreachable (URLError)"}), \
             mock.patch.dict(os.environ, {}, clear=True):
            st = cinema_router.router_status()
            self.assertFalse(st["providers"]["comfyui"]["reachable"])
            self.assertEqual(st["providers"]["comfyui"]["error"], "unreachable (URLError)")


class TestSmithsonianArchive(unittest.TestCase):
    def test_smithsonian_parses_cc0_images(self) -> None:
        payload = {
            "response": {
                "rows": [
                    {
                        "id": "si-123",
                        "title": "Apollo Command Module",
                        "content": {
                            "descriptiveNonRepeating": {
                                "data_source": "National Air and Space Museum",
                                "record_link": "https://airandspace.si.edu/collection-objects/apollo",
                                "online_media": {
                                    "media": [
                                        {"content": "https://ids.si.edu/ids/deliveryService?id=NASM-123", "thumbnail": "https://ids.si.edu/thumb.jpg"}
                                    ]
                                },
                            }
                        },
                    }
                ]
            }
        }
        with mock.patch.object(archive_sources, "http_json", return_value=payload):
            items = archive_sources.search_smithsonian("apollo", "image", 5)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["source"], "smithsonian")
        self.assertEqual(items[0]["license"], "cc0")
        self.assertEqual(archive_sources.search_smithsonian("apollo", "video", 5), [])


class TestMusicHub(unittest.TestCase):
    def test_search_freepd_and_freesound_guards(self) -> None:
        html = '<a href="Cyber%20Pulse.mp3">Cyber Pulse</a><a href="Calm_Piano.mp3">Calm Piano</a>'
        hits = music_hub.search_freepd("cyber", fetcher=lambda _u: html)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["license"], "CC0-1.0")
        self.assertTrue(hits[0]["asset_url"].startswith("https://freepd.com/music/"))

        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(music_hub.MusicHubError):
                music_hub.search_freesound("ambient")

    def test_fetch_enforces_host_allowlist_and_computes_dsp_passport(self) -> None:
        with TemporaryDirectory() as td:
            mdir = Path(td)
            with self.assertRaises(music_hub.MusicHubError):
                music_hub.fetch_music_track("https://evil.example.com/track.mp3", music_dir=mdir)
            with self.assertRaises(music_hub.MusicHubError):
                music_hub.fetch_music_track("http://freepd.com/music/track.mp3", music_dir=mdir)

            wav_data = _wav_bytes(seconds=3.0)
            res = music_hub.fetch_music_track(
                "https://freepd.com/music/test_pulse.wav",
                source="freepd",
                title="Test Pulse",
                music_dir=mdir,
                fetcher=lambda _u: wav_data,
            )
            self.assertTrue(res["ok"])
            self.assertTrue((mdir / "test_pulse.wav").is_file())
            p = res["passport"]
            self.assertAlmostEqual(p["duration_sec"], 3.0, delta=0.1)
            self.assertIn("bpm_est", p)
            self.assertIn("drop_sec", p)
            self.assertEqual(p["license"], "CC0-1.0")


class TestStageERoutes(unittest.TestCase):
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

    def test_music_routes_fail_closed_400(self) -> None:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/music/hub?source=bogus", timeout=10)
            self.fail("expected 400")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 400)

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/music/fetch",
            data=json.dumps({"asset_url": "https://evil.example.com/a.mp3"}).encode("utf-8"),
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
