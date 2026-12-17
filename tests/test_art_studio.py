"""Unit tests for scripts/art_studio.py — upload sniff, allowlist, offline import."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "art_studio.py"


def _load_mod():
    if "art_studio" in sys.modules:
        return sys.modules["art_studio"]
    spec = importlib.util.spec_from_file_location("art_studio", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["art_studio"] = mod
    spec.loader.exec_module(mod)
    return mod


class ArtStudioTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load_mod()

    def test_save_png_upload(self) -> None:
        m = self.mod
        png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 80
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            uploads = root / "public" / "uploads"
            uploads.mkdir(parents=True)
            with mock.patch.object(m, "ROOT", root), mock.patch.object(m, "UPLOADS", uploads):
                res = m.save_art_upload(png, filename="dash.png", slug="ui")
        self.assertTrue(res["ok"])
        self.assertTrue(str(res["file"]).endswith(".png"))
        self.assertIn("art_src_", res["file"])

    def test_reject_tiny(self) -> None:
        with self.assertRaises(self.mod.ArtStudioError):
            self.mod.save_art_upload(b"tiny", filename="x.png")

    def test_import_url_offline_refuses(self) -> None:
        with self.assertRaises(self.mod.ArtStudioError) as ctx:
            self.mod.import_image_url(
                "https://images.pexels.com/photos/1/x.jpg",
                offline_only=True,
            )
        self.assertIn("offline", str(ctx.exception).lower())

    def test_import_url_host_allowlist(self) -> None:
        with self.assertRaises(self.mod.ArtStudioError) as ctx:
            self.mod.import_image_url(
                "https://evil.example/steal.png",
                offline_only=False,
            )
        self.assertIn("allowlist", str(ctx.exception).lower())

    def test_import_url_http_refused(self) -> None:
        with self.assertRaises(self.mod.ArtStudioError) as ctx:
            self.mod.import_image_url(
                "http://images.pexels.com/photos/1/x.jpg",
                offline_only=False,
            )
        self.assertIn("https", str(ctx.exception).lower())

    def test_list_gallery_empty_ok(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.object(self.mod, "UPLOADS", Path(td)):
                # list_art_gallery uses ROOT-relative paths — patch ROOT too via writing under real uploads is heavy;
                # just ensure call returns structure when dir empty under patched UPLOADS + ROOT.
                with mock.patch.object(self.mod, "ROOT", Path(td)):
                    (Path(td) / "public" / "uploads").mkdir(parents=True)
                    with mock.patch.object(self.mod, "UPLOADS", Path(td) / "public" / "uploads"):
                        res = self.mod.list_art_gallery(limit=5)
        self.assertTrue(res["ok"])
        self.assertEqual(res["count"], 0)
        self.assertFalse(res["ready"])


if __name__ == "__main__":
    unittest.main()
