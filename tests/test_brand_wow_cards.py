"""Tests for scripts/brand_wow_cards.py — catalog, offline fail-closed, layout overlay."""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "brand_wow_cards.py"


def _load():
    scripts = str(ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    if "brand_wow_cards" in sys.modules:
        return sys.modules["brand_wow_cards"]
    spec = importlib.util.spec_from_file_location("brand_wow_cards", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.modules["brand_wow_cards"] = mod
    return mod


class BrandWowCatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load()
        cls.catalog = cls.mod.load_catalog()

    def test_catalog_has_core_products(self) -> None:
        ids = {p["id"] for p in self.catalog["products"]}
        for need in (
            "dup-chronoforge",
            "dup-presenter",
            "dup-blackbox",
            "dup-forkcast",
            "dup-proofpack",
        ):
            self.assertIn(need, ids)

    def test_each_product_has_hero_and_title(self) -> None:
        for p in self.catalog["products"]:
            self.assertTrue(str(p.get("title") or "").strip())
            self.assertTrue(str(p.get("tagline") or "").strip())
            self.assertTrue(str(p.get("hero_prompt") or "").strip())
            self.assertIn("no text", str(p["hero_prompt"]).lower())


class BrandWowFailClosedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load()

    def test_offline_refuses_pollinations(self) -> None:
        m = self.mod
        catalog = m.load_catalog()
        product = m.product_by_id(catalog, "dup-forkcast")
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(m.BrandWowError) as ctx:
                m.run_one(
                    product,
                    provider="pollinations",
                    offline_only=True,
                    layout_only=False,
                    from_image=None,
                    seed=1,
                    ckpt="x.safetensors",
                    timeout=5.0,
                    comfy_url=None,
                    out_dir=Path(tmp),
                )
            self.assertIn("offline-only", str(ctx.exception).lower())

    def test_layout_only_composites_card(self) -> None:
        m = self.mod
        catalog = m.load_catalog()
        product = m.product_by_id(catalog, "dup-forkcast")
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            hero = tmp_p / "hero.png"
            Image.new("RGB", (1600, 900), (20, 10, 40)).save(hero)
            out = m.run_one(
                product,
                provider="comfyui",
                offline_only=True,
                layout_only=True,
                from_image=hero,
                seed=1,
                ckpt="x.safetensors",
                timeout=5.0,
                comfy_url=None,
                out_dir=tmp_p,
            )
            self.assertTrue(out["ok"])
            self.assertFalse(out["ready"])
            card = tmp_p / "card-dup-forkcast.png"
            self.assertTrue(card.is_file())
            with Image.open(card) as im:
                self.assertEqual(im.size, (1280, 720))

    def test_dry_run_exits_zero(self) -> None:
        rc = self.mod.main(["--dry-run", "--json"])
        self.assertEqual(rc, 0)

    def test_txt2img_workflow_shape(self) -> None:
        from comfyui_bridge import build_txt2img_workflow

        wf = build_txt2img_workflow(
            prompt="test prompt",
            negative="blurry",
            seed=1,
            ckpt_name="sd_xl_base_1.0.safetensors",
            width=1280,
            height=720,
        )
        self.assertIn("5", wf)
        self.assertEqual(wf["5"]["class_type"], "EmptyLatentImage")
        self.assertEqual(wf["5"]["inputs"]["width"], 1280)
        self.assertEqual(wf["5"]["inputs"]["height"], 720)


if __name__ == "__main__":
    unittest.main()
