"""Tests for avatar adapter status, transcript retime, SCORM pack, cloud upscale honesty."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import avatar_adapter as aa  # noqa: E402
import cloud_upscale as cu  # noqa: E402
import scorm_pack as sp  # noqa: E402
import transcript_retime as tr  # noqa: E402


class TestAvatarAdapter(unittest.TestCase):
    def test_status_never_default(self) -> None:
        st = aa.avatar_status()
        self.assertTrue(st["ok"])
        self.assertFalse(st["default"])

    def test_generate_refuses_offline(self) -> None:
        with self.assertRaises(aa.AvatarAdapterError):
            aa.generate_avatar_clip(
                provider="heygen",
                script="hello world script text",
                avatar_id="avatar123",
                out_path=Path("out/x.mp4"),
                offline_only=True,
            )

    def test_generate_refuses_unknown_provider(self) -> None:
        with self.assertRaises(aa.AvatarAdapterError):
            aa.generate_avatar_clip(
                provider="auto",
                script="hello world script text",
                avatar_id="avatar123",
                out_path=Path("out/x.mp4"),
            )


class TestTranscriptRetime(unittest.TestCase):
    def test_retime_words_equal_span(self) -> None:
        words = tr.retime_words([], "one two three four", start_sec=0.0, end_sec=4.0)
        self.assertEqual(len(words), 4)
        self.assertEqual(words[0]["start"], 0.0)
        self.assertEqual(words[-1]["end"], 4.0)

    def test_retime_captions_pipe_split(self) -> None:
        caps = [{"start_sec": 0.0, "end_sec": 10.0, "text": "old"}]
        out = tr.retime_captions(caps, "hello there | next line here")
        self.assertEqual(len(out), 2)
        self.assertEqual(out[0]["start_sec"], 0.0)
        self.assertEqual(out[-1]["end_sec"], 10.0)

    def test_apply_retime_updates_voice(self) -> None:
        slide = {
            "id": "s1",
            "type": "kpi",
            "title": "T",
            "voice_text": "old voice",
            "captions": [{"start_sec": 0.0, "end_sec": 5.0, "text": "old voice"}],
        }
        out = tr.apply_retime_to_slide(slide, "brand new transcript words")
        self.assertIn("brand", out["voice_text"])
        self.assertEqual(out["captions"][0]["end_sec"], 5.0)


class TestScormPack(unittest.TestCase):
    def test_build_pack(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            mp4 = td / "master.mp4"
            mp4.write_bytes(b"\x00" * 20_000)
            # Pack root is fail-closed to <ROOT>/out/scorm — patch ROOT to the temp tree.
            out = td / "out" / "scorm" / "demo.lesson"
            with mock.patch.object(sp, "ROOT", td):
                meta = sp.build_scorm_pack(mp4, title="Demo Lesson", out_dir=out, zip_pack=True)
            self.assertTrue(meta["ok"])
            self.assertTrue((out / "imsmanifest.xml").is_file())
            self.assertTrue((out / "index.html").is_file())
            self.assertTrue((out / "content.mp4").is_file())
            zip_path = out.parent / f"{out.name}.zip"
            self.assertTrue(zip_path.is_file(), f"expected {zip_path}")
            self.assertIn("zip", meta)
            self.assertIn("ended", str(meta.get("honesty") or "").lower())

    def test_refuses_out_dir_outside_scorm_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            mp4 = td / "master.mp4"
            mp4.write_bytes(b"\x00" * 20_000)
            with mock.patch.object(sp, "ROOT", td):
                with self.assertRaises(sp.ScormPackError):
                    sp.build_scorm_pack(mp4, title="X", out_dir=td / "evil", zip_pack=False)


class TestCloudUpscale(unittest.TestCase):
    def test_status_not_productized(self) -> None:
        st = cu.upscale_status()
        self.assertFalse(st["productized"])
        self.assertFalse(st["default"])

    def test_upscale_refuses(self) -> None:
        with self.assertRaises(cu.CloudUpscaleError) as ctx:
            cu.upscale_video(Path("missing.mp4"), Path("out.mp4"))
        self.assertIn("not productized", str(ctx.exception).lower())


if __name__ == "__main__":
    unittest.main()
