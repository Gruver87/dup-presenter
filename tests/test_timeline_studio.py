"""Montage studio (tab 07): project sanitizing, media bin guards, ffmpeg render plan and a tiny real render.

No network, no Blender, no TTS. The real render test needs ffmpeg/ffprobe on PATH and is skipped otherwise.
"""

from __future__ import annotations

import io
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import timeline_studio as tl  # noqa: E402


def _png_bytes(w: int = 64, h: int = 48) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (w, h), (40, 90, 160)).save(buf, format="PNG")
    return buf.getvalue()


def _have_ffmpeg() -> bool:
    return bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))


class _TempRoots(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self._orig = (tl.TL_ROOT, tl.OUT_DIR, tl.result_cache.CACHE_ROOT)
        tl.TL_ROOT = base / "timeline"
        tl.OUT_DIR = base / "out"
        tl.result_cache.CACHE_ROOT = base / "result_cache"

    def tearDown(self) -> None:
        tl.TL_ROOT, tl.OUT_DIR, tl.result_cache.CACHE_ROOT = self._orig
        self._tmp.cleanup()


class SlugAndSanitizeTests(_TempRoots):
    def test_slug_rules(self) -> None:
        self.assertEqual(tl.valid_slug("utki_2"), "utki_2")
        for bad in ("", "../x", "a b", "x/y", "я"):
            with self.assertRaises(tl.TimelineError):
                tl.valid_slug(bad)

    def test_sanitize_clamps_and_drops_dangling(self) -> None:
        proj = tl.load_project("s1", create=True)
        raw = dict(proj)
        raw["fps"] = 999
        raw["aspect"] = "21:9"
        raw["clips"] = [
            {"id": "c1", "track": "T1", "text": "hi", "start": -5, "dur": 99999, "speed": 50,
             "trans": "explode", "color": "red", "opacity": 7},
            {"id": "c2", "track": "V1", "media": "m_missing", "start": 0, "dur": 1},
            {"id": "c3", "track": "NOPE", "text": "x"},
        ]
        out = tl.sanitize_project(raw, "s1")
        self.assertEqual(out["fps"], 30)
        self.assertEqual(out["aspect"], "16:9")
        self.assertEqual([c["id"] for c in out["clips"]], ["c1"])
        c = out["clips"][0]
        lo, hi = tl.CLIP_NUM["start"][1], tl.CLIP_NUM["dur"][2]
        self.assertEqual(c["start"], lo)
        self.assertLessEqual(c["dur"], hi)
        self.assertEqual(c["speed"], tl.CLIP_NUM["speed"][2])
        self.assertEqual(c["trans"], "none")
        self.assertEqual(c["color"], "#ffffff")
        self.assertLessEqual(c["opacity"], tl.CLIP_NUM["opacity"][2])


class MediaBinTests(_TempRoots):
    def test_import_real_png_and_reject_garbage(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        m = tl.import_media_bytes("bin", "photo.png", _png_bytes())
        self.assertEqual(m["kind"], "image")
        self.assertEqual((m["width"], m["height"]), (64, 48))
        self.assertTrue(tl.media_file_path("bin", m["file"]).is_file())
        with self.assertRaises(tl.TimelineError):
            tl.import_media_bytes("bin", "fake.png", b'{"ok": false, "error": "not found"}')
        self.assertEqual(len(tl.load_project("bin")["media"]), 1)
        leftovers = [p.name for p in (tl.TL_ROOT / "bin" / "media").iterdir() if p.name.startswith("fake")]
        self.assertEqual(leftovers, [])

    def test_unsupported_extension_and_traversal(self) -> None:
        with self.assertRaises(tl.TimelineError):
            tl.import_media_bytes("bin", "virus.exe", b"MZ")
        tl.load_project("bin", create=True)
        for rel in ("media/..", "../project.json", "media/../project.json", "media/a/b.png"):
            with self.assertRaises(tl.TimelineError):
                tl.media_file_path("bin", rel)
        with self.assertRaises(tl.TimelineError):
            tl.import_media_path("bin", "public/../secrets/x.png")
        with self.assertRaises(tl.TimelineError):
            tl.import_media_path("bin", "C:/Windows/win.ini")

    def test_remove_refuses_while_on_timeline(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        m = tl.import_media_bytes("rm", "a.png", _png_bytes())
        proj = tl.load_project("rm")
        proj["clips"] = [{"id": "c1", "track": "V1", "media": m["id"], "start": 0, "dur": 1}]
        tl.save_project("rm", proj)
        with self.assertRaises(tl.TimelineError):
            tl.remove_media("rm", m["id"])
        proj = tl.load_project("rm")
        proj["clips"] = []
        tl.save_project("rm", proj)
        out = tl.remove_media("rm", m["id"])
        self.assertEqual(out["media"], [])
        self.assertFalse((tl.TL_ROOT / "rm" / m["file"]).exists())


class TagsAndTakesTests(_TempRoots):
    def test_clean_tags(self) -> None:
        self.assertEqual(tl.clean_tags("Город, ночь,  город , <script>"), ["город", "ночь", "script"])
        self.assertEqual(len(tl.clean_tags([f"t{i}" for i in range(40)])), tl.MAX_TAGS)
        self.assertEqual(tl.clean_tags(None), [])
        self.assertEqual(tl.clean_tags(["x" * 80]), ["x" * 24])

    def test_tags_and_takes_survive_save_and_guard_removal(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        a = tl.import_media_bytes("tk", "a.png", _png_bytes())
        b = tl.import_media_bytes("tk", "b.png", _png_bytes(80, 60))
        proj = tl.load_project("tk")
        for m in proj["media"]:
            if m["id"] == a["id"]:
                m["tags"] = ["Город", "дубль"]
        proj["clips"] = [{"id": "c1", "track": "V1", "media": b["id"], "start": 0, "dur": 2,
                          "takes": [a["id"], "ghost", b["id"], a["id"]]}]
        saved = tl.save_project("tk", proj)
        clip = saved["clips"][0]
        self.assertEqual(clip["takes"], [a["id"], b["id"]])
        self.assertEqual(clip["media"], b["id"])
        tagged = next(m for m in saved["media"] if m["id"] == a["id"])
        self.assertEqual(tagged["tags"], ["город", "дубль"])
        with self.assertRaises(tl.TimelineError) as ctx:
            tl.remove_media("tk", a["id"])
        self.assertIn("верси", str(ctx.exception))

    def test_storyboard_is_cleaned_and_guards_removal(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        a = tl.import_media_bytes("sb", "a.png", _png_bytes())
        proj = tl.load_project("sb")
        proj["storyboard"] = [
            {"id": "s_one", "media": a["id"], "title": "Город", "text": "x" * 900, "dur": 999, "trans": "dissolve"},
            {"id": "s_one", "title": "дубль id"},
            {"id": "bad id!", "title": "плохой id"},
            {"id": "s_two", "media": "ghost", "dur": -5, "trans": "explode"},
            "мусор",
        ]
        board = tl.save_project("sb", proj)["storyboard"]
        self.assertEqual([c["id"] for c in board], ["s_one", "s_two"])
        self.assertEqual(board[0]["media"], a["id"])
        self.assertEqual(len(board[0]["text"]), 600)
        self.assertEqual(board[0]["dur"], 60.0)
        self.assertEqual(board[0]["trans"], "dissolve")
        self.assertIsNone(board[1]["media"])
        self.assertEqual(board[1]["dur"], 0.5)
        self.assertEqual(board[1]["trans"], "none")
        self.assertEqual(tl.load_project("sb")["storyboard"][0]["title"], "Город")
        with self.assertRaises(tl.TimelineError) as ctx:
            tl.remove_media("sb", a["id"])
        self.assertIn("раскадровк", str(ctx.exception))

    def test_take_of_wrong_kind_is_dropped(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        a = tl.import_media_bytes("tk2", "a.png", _png_bytes())
        proj = tl.load_project("tk2")
        proj["clips"] = [{"id": "c1", "track": "T1", "text": "hi", "start": 0, "dur": 1, "takes": [a["id"]]},
                         {"id": "c2", "track": "V1", "media": a["id"], "start": 0, "dur": 1, "takes": [a["id"]]}]
        saved = tl.save_project("tk2", proj)
        by_id = {c["id"]: c for c in saved["clips"]}
        self.assertNotIn("takes", by_id["c1"])
        self.assertEqual(by_id["c2"]["takes"], [a["id"]])


class RenderTests(_TempRoots):
    def _project_with_image_and_text(self) -> dict:
        m = tl.import_media_bytes("r1", "pic.png", _png_bytes(320, 240))
        proj = tl.load_project("r1")
        proj["clips"] = [
            {"id": "c1", "track": "V1", "media": m["id"], "start": 0, "dur": 1.0},
            {"id": "c2", "track": "V1", "media": m["id"], "start": 1.0, "dur": 1.0,
             "trans": "dissolve", "trans_dur": 0.4, "kb_from": 1.0, "kb_to": 1.3},
            {"id": "c3", "track": "T1", "text": 'Скидка 100% "сегодня"', "start": 0.2, "dur": 1.5},
        ]
        return tl.save_project("r1", proj)

    def test_render_plan_escapes_text(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        proj = self._project_with_image_and_text()
        render_dir = tl.TL_ROOT / "r1" / "render"
        render_dir.mkdir(parents=True, exist_ok=True)
        inputs, graph, total, _n_audio = tl.build_render_plan(proj, "r1", render_dir)
        self.assertAlmostEqual(total, 2.0, places=2)
        self.assertIn("expansion=none", graph)
        self.assertIn("textfile=", graph)
        self.assertNotIn("100%", graph)
        self.assertIn("[vout]", graph)
        self.assertIn("[aout]", graph)
        self.assertTrue(any("pic" in x for x in inputs))

    def test_real_render_produces_mp4(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        self._project_with_image_and_text()
        steps: list[float] = []
        res = tl.render_project("r1", quality="draft", progress=lambda p, _m: steps.append(p))
        out = tl.OUT_DIR / "r1-montage.mp4"
        self.assertTrue(out.is_file())
        self.assertEqual((res["width"], res["height"]), (1280, 720))
        self.assertAlmostEqual(res["duration"], 2.0, delta=0.15)
        self.assertTrue(res["has_audio"])
        self.assertFalse(list(tl.OUT_DIR.glob(".*.part.mp4")))

    def test_render_is_bt709_in_matrix_and_tags(self) -> None:
        """A saturated photo decoded with the BT.709 matrix the file claims must come back as the same colour."""
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        import json
        import subprocess

        from PIL import Image

        src_rgb = (220, 30, 40)
        buf = io.BytesIO()
        Image.new("RGB", (320, 240), src_rgb).save(buf, format="PNG")
        m = tl.import_media_bytes("c709", "red.png", buf.getvalue())
        proj = tl.load_project("c709")
        proj["clips"] = [{"id": "c1", "track": "V1", "media": m["id"], "start": 0, "dur": 1.0, "fit": "cover"}]
        tl.save_project("c709", proj)
        tl.render_project("c709", quality="draft")
        out = tl.OUT_DIR / "c709-montage.mp4"
        probe = json.loads(subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=color_space,color_primaries,color_transfer,color_range", "-of", "json", str(out)],
            capture_output=True, text=True, check=True).stdout)["streams"][0]
        self.assertEqual(
            (probe.get("color_space"), probe.get("color_primaries"), probe.get("color_transfer"), probe.get("color_range")),
            ("bt709", "bt709", "bt709", "tv"),
        )
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(out), "-frames:v", "1",
             "-vf", "scale=in_color_matrix=bt709:in_range=tv,format=rgb24", "-f", "rawvideo", "-"],
            capture_output=True, check=True).stdout
        w, h = 1280, 720
        mid = ((h // 2) * w + w // 2) * 3
        got = tuple(raw[mid:mid + 3])
        for ch in range(3):
            self.assertLessEqual(abs(got[ch] - src_rgb[ch]), 6, f"decoded {got} vs source {src_rgb}")

    def test_empty_project_refuses_render(self) -> None:
        tl.load_project("empty", create=True)
        with self.assertRaises(tl.TimelineError):
            tl.render_project("empty", quality="draft")


def _tone_wav(path: Path, freq: int, seconds: float, volume: float) -> bytes:
    import subprocess

    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={seconds}:sample_rate=48000",
         "-af", f"volume={volume}", str(path)],
        check=True, capture_output=True,
    )
    return path.read_bytes()


def _band_db(mp4: Path, freq: int, start: float, dur: float) -> float:
    import re
    import subprocess

    run = subprocess.run(
        ["ffmpeg", "-v", "info", "-ss", f"{start}", "-t", f"{dur}", "-i", str(mp4), "-vn",
         "-af", f"bandpass=f={freq}:width_type=h:w=60,volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", run.stderr)
    if not m:
        raise AssertionError(run.stderr[-500:])
    return float(m.group(1))


class LutAndMixerTests(_TempRoots):
    def test_lut_catalog_and_blend(self) -> None:
        cat = tl.lut_catalog()
        if "dup_kodak_2383" not in cat:
            self.skipTest("assets/luts has no built-in LUTs")
        size, rows, _ = tl._parse_cube(cat["dup_kodak_2383"])
        out_dir = Path(self._tmp.name) / "luts"
        zero = tl.materialize_lut("dup_kodak_2383", 0.0, out_dir)
        half = tl.materialize_lut("dup_kodak_2383", 0.5, out_dir)
        s0, r0, _ = tl._parse_cube(zero)
        _, rh, _ = tl._parse_cube(half)
        self.assertEqual(s0, size)
        n1 = size - 1
        for i in (0, size ** 3 // 2, size ** 3 - 1):
            ident = ((i % size) / n1, ((i // size) % size) / n1, (i // (size * size)) / n1)
            for ch in range(3):
                self.assertAlmostEqual(r0[i][ch], ident[ch], places=5)
                self.assertAlmostEqual(rh[i][ch], (ident[ch] + rows[i][ch]) / 2, places=5)
        with self.assertRaises(tl.TimelineError):
            tl.materialize_lut("../../etc/passwd", 1.0, out_dir)

    def test_lut_renders_and_is_dropped_on_text(self) -> None:
        if not _have_ffmpeg() or "dup_kodak_2383" not in tl.lut_catalog():
            self.skipTest("ffmpeg or LUTs missing")
        m = tl.import_media_bytes("lut", "pic.png", _png_bytes(320, 240))
        proj = tl.load_project("lut")
        proj["clips"] = [
            {"id": "c1", "track": "V1", "media": m["id"], "start": 0, "dur": 1.0, "lut": "dup_kodak_2383", "lut_mix": 0.7},
            {"id": "c2", "track": "T1", "text": "x", "start": 0, "dur": 1.0, "lut": "dup_kodak_2383"},
            {"id": "c3", "track": "V2", "media": m["id"], "start": 0, "dur": 1.0, "lut": "nope"},
        ]
        saved = tl.save_project("lut", proj)
        by_id = {c["id"]: c for c in saved["clips"]}
        self.assertEqual(by_id["c1"]["lut"], "dup_kodak_2383")
        self.assertEqual(by_id["c2"]["lut"], "")
        self.assertEqual(by_id["c3"]["lut"], "")
        render_dir = tl.TL_ROOT / "lut" / "render"
        render_dir.mkdir(parents=True, exist_ok=True)
        _inputs, graph, _total, _n = tl.build_render_plan(saved, "lut", render_dir)
        self.assertIn("lut3d=file=lut/render/lut_dup_kodak_2383_70.cube", graph)
        res = tl.render_project("lut", quality="draft")
        self.assertAlmostEqual(res["duration"], 1.0, delta=0.15)
        prev = tl.lut_preview("lut", m["id"], 0, "dup_kodak_2383", 1.0)
        self.assertIn("_after.jpg", prev["after"])
        self.assertTrue((tl.TL_ROOT / "lut" / "media" / f"_lutprev_{m['id']}_after.jpg").is_file())

    def test_ducking_lowers_music_under_voice(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        tmp = Path(self._tmp.name)
        music = tl.import_media_bytes("duck", "music.wav", _tone_wav(tmp / "music.wav", 440, 4.0, 0.3))
        voice = tl.import_media_bytes("duck", "voice.wav", _tone_wav(tmp / "voice.wav", 1500, 2.0, 0.8))
        proj = tl.load_project("duck")
        proj["clips"] = [
            {"id": "v1", "track": "A1", "media": voice["id"], "start": 0, "dur": 2.0},
            {"id": "m1", "track": "A2", "media": music["id"], "start": 0, "dur": 4.0},
        ]
        proj["duck_strength"] = "strong"
        for t in proj["tracks"]:
            if t["id"] == "A2":
                t["duck"] = True
                t["volume"] = 1.0
        tl.save_project("duck", proj)
        out = tl.TL_ROOT.parent / "out" / "duck-montage.mp4"
        tl.render_project("duck", quality="draft")
        under_voice = _band_db(out, 440, 0.7, 1.0)
        alone = _band_db(out, 440, 2.8, 1.0)
        self.assertLess(under_voice, alone - 6.0, f"music under voice {under_voice} dB vs alone {alone} dB")

        proj = tl.load_project("duck")
        for t in proj["tracks"]:
            if t["id"] == "A2":
                t["duck"] = False
                t["volume"] = 0.5
        saved = tl.save_project("duck", proj)
        render_dir = tl.TL_ROOT / "duck" / "render"
        _inputs, graph, _total, _n = tl.build_render_plan(saved, "duck", render_dir)
        self.assertNotIn("sidechaincompress", graph)
        self.assertIn("volume=0.500[bus_A2]", graph)
        tl.render_project("duck", quality="draft")
        self.assertAlmostEqual(_band_db(out, 440, 0.7, 1.0), alone - 6.0, delta=1.5)


class RetouchTests(_TempRoots):
    def _gray_with_red_dot(self) -> bytes:
        from PIL import Image, ImageDraw

        im = Image.new("RGB", (200, 120), (120, 120, 120))
        ImageDraw.Draw(im).ellipse((90, 50, 110, 70), fill=(255, 0, 0))
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()

    def _mask(self, box) -> bytes:
        from PIL import Image, ImageDraw

        im = Image.new("RGBA", (200, 120), (0, 0, 0, 0))
        ImageDraw.Draw(im).ellipse(box, fill=(255, 40, 80, 140))
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        return buf.getvalue()

    def test_remove_object_erases_red_dot(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        from PIL import Image

        m = tl.import_media_bytes("fx", "dot.png", self._gray_with_red_dot())
        out = tl.fx_remove_object("fx", m["id"], self._mask((84, 44, 116, 76)))
        px = Image.open(tl.TL_ROOT / "fx" / out["file"]).convert("RGB").getpixel((100, 60))
        self.assertLess(abs(px[0] - 120) + abs(px[1] - 120) + abs(px[2] - 120), 30, px)
        self.assertIn("без объекта", out["name"])
        with self.assertRaises(tl.TimelineError):
            tl.fx_remove_object("fx", m["id"], self._mask((0, 0, 0, 0)))
        with self.assertRaises(tl.TimelineError):
            tl.fx_remove_object("fx", m["id"], self._mask((-50, -50, 260, 180)))

    def test_outpaint_keeps_center_and_hits_aspect(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        from PIL import Image

        m = tl.import_media_bytes("fx2", "dot.png", self._gray_with_red_dot())
        out = tl.fx_outpaint("fx2", m["id"], "9:16")
        im = Image.open(tl.TL_ROOT / "fx2" / out["file"]).convert("RGB")
        self.assertEqual(im.size, (200, 356))
        top = (356 - 120) // 2
        self.assertEqual(im.getpixel((100, top + 60)), (255, 0, 0))
        with self.assertRaises(tl.TimelineError):
            tl.fx_outpaint("fx2", m["id"], "21:9")

    def test_result_cache_hit_tamper_and_fresh(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        m = tl.import_media_bytes("fxc", "dot.png", self._gray_with_red_dot())
        first = tl.fx_outpaint("fxc", m["id"], "9:16")
        self.assertEqual(first["cache"], "stored")
        second = tl.fx_outpaint("fxc", m["id"], "9:16")
        self.assertEqual(second["cache"], "hit")
        self.assertNotEqual(second["id"], first["id"])
        self.assertEqual((tl.TL_ROOT / "fxc" / second["file"]).read_bytes(), (tl.TL_ROOT / "fxc" / first["file"]).read_bytes())
        self.assertEqual(tl.result_cache.stats()["entries"], 1)
        other = tl.fx_outpaint("fxc", m["id"], "1:1")
        self.assertEqual(other["cache"], "stored")
        self.assertEqual(tl.fx_outpaint("fxc", m["id"], "9:16", fresh=True)["cache"], "stored")
        key = first["cache_key"]
        stored = tl.result_cache.CACHE_ROOT / key[:2] / key / "result.png"
        stored.write_bytes(b"tampered")
        self.assertIsNone(tl.result_cache.lookup(key))
        self.assertEqual(tl.fx_outpaint("fxc", m["id"], "9:16")["cache"], "stored")
        self.assertEqual(tl.result_cache.clear()["removed"], 2)
        self.assertEqual(tl.result_cache.stats()["entries"], 0)

    def test_cache_key_follows_input_bytes(self) -> None:
        a = Path(self._tmp.name) / "a.bin"
        a.write_bytes(b"one")
        k1 = tl.result_cache.make_key("op", {"x": 1}, [a])
        self.assertEqual(k1, tl.result_cache.make_key("op", {"x": 1}, [a]))
        self.assertNotEqual(k1, tl.result_cache.make_key("op", {"x": 2}, [a]))
        time.sleep(0.01)
        a.write_bytes(b"two")
        self.assertNotEqual(k1, tl.result_cache.make_key("op", {"x": 1}, [a]))

    def test_upscale_doubles(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        m = tl.import_media_bytes("fx3", "dot.png", self._gray_with_red_dot())
        out = tl.fx_upscale("fx3", m["id"])
        self.assertEqual((out["width"], out["height"]), (400, 240))

    def test_smooth_slow2_doubles_duration(self) -> None:
        if not _have_ffmpeg():
            self.skipTest("ffmpeg/ffprobe not on PATH")
        import subprocess

        src = Path(self._tmp.name) / "clip.mp4"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=15:duration=1",
                        "-pix_fmt", "yuv420p", str(src)], check=True, capture_output=True)
        m = tl.import_media_bytes("fx4", "clip.mp4", src.read_bytes())
        seen: list[float] = []
        out = tl.fx_smooth("fx4", m["id"], "slow2", lambda p, _m: seen.append(p))
        self.assertAlmostEqual(out["duration"], 2.0, delta=0.2)
        with self.assertRaises(tl.TimelineError):
            tl.fx_smooth("fx4", m["id"], "warp9")
        img = tl.import_media_bytes("fx4", "dot.png", self._gray_with_red_dot())
        with self.assertRaises(tl.TimelineError):
            tl.fx_smooth("fx4", img["id"], "fps60")


class Scene3dTests(unittest.TestCase):
    def test_clean_scene_clamps_and_defaults(self) -> None:
        s = tl.clean_scene3d({"light_az": 999, "cam_dist": 0.01, "bg": "red", "floor": 0, "dolly": "x", "evil": "rm -rf"})
        self.assertEqual(s["light_az"], 180.0)
        self.assertEqual(s["cam_dist"], 0.4)
        self.assertEqual(s["bg"], "#21293f")
        self.assertFalse(s["floor"])
        self.assertEqual(s["dolly"], 1.0)
        self.assertNotIn("evil", s)
        self.assertEqual(tl.clean_scene3d(None)["light_el"], 40.0)

    def test_turntable_script_reads_scene(self) -> None:
        src = tl._TURNTABLE_SCRIPT
        for key in ("cam_from", "cam_to", "dolly", "light_az", "light_power", "bg", "floor"):
            self.assertIn(f'"{key}"', src)
        compile(src, "turntable.py", "exec")


class JobTests(unittest.TestCase):
    def test_job_reports_error_and_result(self) -> None:
        def boom(_progress):
            raise tl.TimelineError("нет модели")

        def ok(progress):
            progress(0.5, "half")
            return {"x": 1}

        bad, good = tl.start_job("t", boom), tl.start_job("t", ok)
        deadline = time.time() + 5
        while time.time() < deadline:
            if tl.get_job(bad)["status"] != "running" and tl.get_job(good)["status"] != "running":
                break
            time.sleep(0.02)
        self.assertEqual(tl.get_job(bad)["status"], "error")
        self.assertIn("нет модели", tl.get_job(bad)["error"])
        self.assertEqual(tl.get_job(good)["result"], {"x": 1})
        with self.assertRaises(tl.TimelineError):
            tl.get_job("nope")


def _wait_status(job_id: str, statuses: set[str], timeout: float = 15.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = tl.get_job(job_id)
        if job["status"] in statuses:
            return job
        time.sleep(0.05)
    raise AssertionError(f"job {job_id} stuck in {tl.get_job(job_id)['status']}, wanted {statuses}")


def _sleeper_job(seconds: float):
    """A job that runs a real child process (python sleeping) and reports progress while it waits."""
    import subprocess

    def fn(progress):
        proc = subprocess.Popen([sys.executable, "-c", f"import time; time.sleep({seconds})"])
        tl._track_proc(proc)
        while proc.poll() is None:
            progress(0.5, "работаю")
            time.sleep(0.05)
        tl._check_cancel()
        return {"rc": proc.returncode}

    return fn


class QueueTests(unittest.TestCase):
    def test_heavy_jobs_run_one_at_a_time_and_queued_can_be_cancelled(self) -> None:
        first = tl.start_job("render", _sleeper_job(1.5))
        second = tl.start_job("model", _sleeper_job(0.2))
        third = tl.start_job("render", _sleeper_job(0.2))
        _wait_status(first, {"running"})
        time.sleep(0.3)
        self.assertEqual(tl.get_job(second)["status"], "queued")
        self.assertEqual(tl.cancel_job(third)["id"], third)
        self.assertEqual(_wait_status(third, {"cancelled"})["status"], "cancelled")
        self.assertEqual(_wait_status(first, {"done"})["result"], {"rc": 0})
        self.assertEqual(_wait_status(second, {"done"})["status"], "done")

    def test_cancel_kills_running_process(self) -> None:
        job_id = tl.start_job("render", _sleeper_job(30))
        _wait_status(job_id, {"running"})
        deadline = time.time() + 5
        while not tl._live_procs(job_id) and time.time() < deadline:
            time.sleep(0.05)
        proc = tl._live_procs(job_id)[0]
        t0 = time.time()
        tl.cancel_job(job_id)
        job = _wait_status(job_id, {"cancelled"}, timeout=10)
        proc.wait(timeout=5)
        self.assertLess(time.time() - t0, 10)
        self.assertIn("Отменено", job["error"])
        with self.assertRaises(tl.TimelineError):
            tl.cancel_job(job_id)

    def test_pause_and_resume_real_process(self) -> None:
        try:
            import psutil  # noqa: F401
        except ImportError:
            self.skipTest("psutil not installed")
        job_id = tl.start_job("render", _sleeper_job(30))
        _wait_status(job_id, {"running"})
        deadline = time.time() + 5
        while not tl._live_procs(job_id) and time.time() < deadline:
            time.sleep(0.05)
        proc = tl._live_procs(job_id)[0]
        import psutil

        self.assertEqual(tl.pause_job(job_id, True)["status"], "paused")
        self.assertEqual(psutil.Process(proc.pid).status(), psutil.STATUS_STOPPED)
        self.assertEqual(tl.pause_job(job_id, False)["status"], "running")
        self.assertNotEqual(psutil.Process(proc.pid).status(), psutil.STATUS_STOPPED)
        stats = tl.list_jobs()
        row = next(j for j in stats if j["id"] == job_id)
        self.assertIn("cpu_percent", row)
        self.assertGreater(row["rss_mb"], 0)
        tl.cancel_job(job_id)
        _wait_status(job_id, {"cancelled"})
        sysinfo = tl.system_stats()
        self.assertTrue(sysinfo["available"])
        self.assertGreater(sysinfo["ram_total_gb"], 0)

    def test_pause_without_process_is_refused(self) -> None:
        job_id = tl.start_job("tts", lambda progress: (time.sleep(0.6), {"x": 1})[1])
        _wait_status(job_id, {"running"})
        with self.assertRaises(tl.TimelineError):
            tl.pause_job(job_id, True)
        _wait_status(job_id, {"done"})


if __name__ == "__main__":
    unittest.main()
