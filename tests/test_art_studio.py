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

    def test_edit_prompt_keeps_instruction(self) -> None:
        p = self.mod.build_edit_prompt("меч в руках, тёмный фон")
        self.assertIn("меч в руках", p)
        self.assertIn("Keep the same character", p)
        with self.assertRaises(self.mod.ArtStudioError):
            self.mod.build_edit_prompt("x")

    def test_compose_prompt_names_objects(self) -> None:
        p = self.mod.build_compose_prompt(
            "девушка в шляпе, меч в руке, кольцо на пальце",
            labels=["character", "sword", "hat", "ring"],
        )
        self.assertIn("девушка в шляпе", p)
        self.assertIn("sword", p)
        self.assertIn("coherent", p.lower())
        self.assertNotIn("first image", p.lower())
        with self.assertRaises(self.mod.ArtStudioError):
            self.mod.build_compose_prompt("x")

    def test_compose_fal_offline_and_count(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            a = Path(td) / "a.png"
            b = Path(td) / "b.png"
            a.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            b.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            with self.assertRaises(self.mod.ArtStudioError) as ctx:
                self.mod.compose_images_fal(
                    [a, b],
                    "девушка с мечом",
                    offline_only=True,
                )
            self.assertIn("offline", str(ctx.exception).lower())
            with self.assertRaises(self.mod.ArtStudioError) as ctx2:
                self.mod.compose_images_fal([a], "девушка с мечом", offline_only=False)
            self.assertIn("2", str(ctx2.exception))

    def test_edit_fal_offline_refuses(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "a.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            with self.assertRaises(self.mod.ArtStudioError) as ctx:
                self.mod.edit_image_fal(src, "add a sword", offline_only=True)
            self.assertIn("offline", str(ctx.exception).lower())

    def test_edit_pollinations_offline_refuses(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "a.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            with self.assertRaises(self.mod.ArtStudioError) as ctx:
                self.mod.edit_image_pollinations(src, "меч в руках", offline_only=True)
            self.assertIn("offline", str(ctx.exception).lower())

    def test_edit_hf_offline_refuses(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "a.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            with self.assertRaises(self.mod.ArtStudioError) as ctx:
                self.mod.edit_image_hf(src, "смени фон", offline_only=True)
            self.assertIn("offline", str(ctx.exception).lower())

    def test_edit_auto_free_provider_routes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            uploads = root / "public" / "uploads"
            uploads.mkdir(parents=True)
            src = uploads / "art_src_x.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            with mock.patch.object(self.mod, "ROOT", root), mock.patch.object(self.mod, "UPLOADS", uploads):
                with mock.patch.object(
                    self.mod,
                    "edit_image_pollinations",
                    return_value={"ok": True, "provider": "pollinations", "file": "public/uploads/x.png"},
                ) as poly:
                    res = self.mod.edit_image_auto(src, "меч", provider="free", offline_only=False)
        self.assertEqual(res["provider"], "pollinations")
        self.assertEqual(res["chain"], "free")
        self.assertFalse(res.get("is_paid", True))
        poly.assert_called_once()

    def test_edit_auto_allow_paid_false_skips_fal(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "a.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)

            def _boom(*_a, **_k):
                raise self.mod.ArtStudioError("no free")

            with mock.patch.object(self.mod, "edit_image_pollinations", side_effect=_boom), mock.patch.object(
                self.mod, "edit_image_hf", side_effect=_boom
            ), mock.patch.object(self.mod, "edit_image_fal") as fal, mock.patch.object(
                self.mod, "edit_image_openai"
            ) as oai:
                with self.assertRaises(self.mod.ArtStudioError) as ctx:
                    self.mod.edit_image_auto(src, "меч", provider="auto", allow_paid=False)
            self.assertIn("бесплатн", str(ctx.exception).lower())
            fal.assert_not_called()
            oai.assert_not_called()

    def test_save_and_delete_named(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            uploads = root / "public" / "uploads"
            uploads.mkdir(parents=True)
            src = uploads / "art_edit_demo.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            with mock.patch.object(self.mod, "ROOT", root), mock.patch.object(self.mod, "UPLOADS", uploads):
                saved = self.mod.save_art_named(src.relative_to(root).as_posix(), name="hero")
                self.assertTrue(saved["ok"])
                self.assertIn("art_saved_hero_", saved["file"])
                deleted = self.mod.delete_art_file(saved["file"])
                self.assertTrue(deleted["ok"])
                self.assertFalse((root / saved["file"]).exists())

    def test_delete_rejects_non_art_prefix(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            uploads = root / "public" / "uploads"
            uploads.mkdir(parents=True)
            src = uploads / "notes.txt"
            src.write_bytes(b"hello world not an art file!!!!")
            with mock.patch.object(self.mod, "ROOT", root), mock.patch.object(self.mod, "UPLOADS", uploads):
                with self.assertRaises(self.mod.ArtStudioError) as ctx:
                    self.mod.delete_art_file("public/uploads/notes.txt")
            self.assertIn("art_", str(ctx.exception).lower())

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
