from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import power_mode  # noqa: E402
import studio_recipes  # noqa: E402
import timeline_studio as tl  # noqa: E402
import worker_mesh  # noqa: E402
from test_timeline_studio import _png_bytes  # noqa: E402


class StudioRecipesTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self._patches = [
            mock.patch.object(tl, "TL_ROOT", base / "tl"),
            mock.patch.object(tl, "OUT_DIR", base / "out"),
            mock.patch.object(tl.result_cache, "CACHE_ROOT", base / "cache"),
            mock.patch.object(worker_mesh, "CONFIG_FILE", base / "studio_workers.json"),
            mock.patch.object(power_mode, "STATE_FILE", base / "power.json"),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_catalog_lists_every_recipe(self) -> None:
        ids = [r["id"] for r in studio_recipes.list_recipes()]
        self.assertEqual(ids, list(studio_recipes.RECIPES))
        for r in studio_recipes.list_recipes():
            self.assertTrue(r["title"] and r["desc"])
            self.assertEqual(len(r["images"]), 2)

    def test_vertical_short_outpaints_and_builds_cards(self) -> None:
        wide = tl.import_media_bytes("v", "wide.png", _png_bytes(160, 90))
        tall = tl.import_media_bytes("v", "tall.png", _png_bytes(90, 160))
        res = studio_recipes.run_recipe("v", "vertical_short", [wide["id"], tall["id"]],
                                        text="Первая сцена\n\nВторая сцена\nлишняя")
        self.assertEqual(res["aspect"], "9:16")
        cards = res["storyboard"]
        self.assertEqual([c["text"] for c in cards], ["Первая сцена", "Вторая сцена"])
        self.assertNotEqual(cards[0]["media"], wide["id"])
        self.assertEqual(cards[1]["media"], tall["id"])
        made = {m["id"]: m for m in tl.load_project("v")["media"]}[cards[0]["media"]]
        self.assertAlmostEqual(made["width"] / made["height"], 9 / 16, places=2)

    def test_image_count_is_checked(self) -> None:
        a = tl.import_media_bytes("c", "a.png", _png_bytes())
        b = tl.import_media_bytes("c", "b.png", _png_bytes())
        with self.assertRaises(tl.TimelineError):
            studio_recipes.run_recipe("c", "photo_3d_orbit", [a["id"], b["id"]])
        with self.assertRaises(tl.TimelineError):
            studio_recipes.run_recipe("c", "vertical_short", [])
        with self.assertRaises(tl.TimelineError):
            studio_recipes.run_recipe("c", "nope", [a["id"]])

    def test_photo_3d_refuses_without_worker_before_any_work(self) -> None:
        a = tl.import_media_bytes("p", "a.png", _png_bytes())
        power_mode.set_mode("local")
        with mock.patch.object(tl, "fx_gpu", side_effect=AssertionError("must not start")):
            with self.assertRaises(tl.TimelineError) as ctx:
                studio_recipes.run_recipe("p", "photo_3d_orbit", [a["id"]], text="Привет")
        self.assertIn("GPU-воркер", str(ctx.exception))
        self.assertEqual(len(tl.load_project("p")["media"]), 1)

    def test_photo_3d_places_video_voice_and_subtitle(self) -> None:
        a = tl.import_media_bytes("p3", "a.png", _png_bytes())
        calls: list[str] = []
        with mock.patch.object(worker_mesh, "choose", return_value={"where": "worker", "reason": "", "ready": {}}), \
             mock.patch.object(tl, "fx_gpu", side_effect=lambda *a_, **k: calls.append("3d") or {"id": "g1", "file": "media/g.glb"}), \
             mock.patch.object(tl, "model_to_clip", side_effect=lambda *a_, **k: calls.append("orbit") or {"id": "v1", "duration": 5.0}), \
             mock.patch.object(tl, "tts_to_media", side_effect=lambda *a_, **k: calls.append("tts") or {"id": "a1", "duration": 6.0}):
            res = studio_recipes.run_recipe("p3", "photo_3d_orbit", [a["id"]], text="Это наш робот")
        self.assertEqual(calls, ["3d", "orbit", "tts"])
        kinds = [(p["kind"], round(p["dur"], 2)) for p in res["place"]]
        self.assertEqual(kinds, [("video", 6.3), ("audio", 6.0), ("text", 6.3)])

    @unittest.skipUnless(tl.rembg_available(), "rembg не установлен")
    def test_cutout_over_bg_runs_local_rembg(self) -> None:
        from PIL import Image, ImageDraw
        import io

        im = Image.new("RGB", (160, 120), (230, 230, 230))
        ImageDraw.Draw(im).ellipse((50, 30, 110, 90), fill=(200, 30, 30))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        subj = tl.import_media_bytes("cb", "subj.png", buf.getvalue())
        bg = tl.import_media_bytes("cb", "bg.png", _png_bytes(160, 120))
        power_mode.set_mode("local")
        res = studio_recipes.run_recipe("cb", "cutout_over_bg", [subj["id"], bg["id"]], text="Подпись")
        place = res["place"]
        self.assertEqual([p.get("layer") for p in place[:2]], [0, 1])
        self.assertEqual(place[0]["media"], bg["id"])
        self.assertEqual(place[1]["media"], res["media"][0]["id"])
        self.assertEqual(place[2]["kind"], "text")
        with Image.open(tl.TL_ROOT / "cb" / res["media"][0]["file"]) as cut:
            self.assertEqual(cut.mode, "RGBA")


if __name__ == "__main__":
    unittest.main()
