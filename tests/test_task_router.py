"""Unit tests for scripts/task_router.py — plan matrix without network."""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "task_router.py"


def _load():
    name = "task_router_under_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    # Ensure scripts/ importable for art_studio etc.
    scripts = str(ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    spec.loader.exec_module(mod)
    return mod


class TaskRouterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load()

    def _caps(
        self,
        *,
        comfy: bool = False,
        blender: bool = False,
        fal: bool = True,
        openai: bool = False,
        tripo: bool = False,
    ) -> dict:
        return {
            "ok": True,
            "ready": False,
            "comfyui": {"available": comfy},
            "blender": {"available": blender},
            "keys": {
                "FAL_KEY": fal,
                "OPENAI_API_KEY": openai,
                "POLLINATIONS_API_KEY": False,
                "HF_TOKEN": False,
                "TRIPO_API_KEY": tripo,
                "DUP_LLM_OR_DEEPSEEK": False,
            },
            "ollama_online": False,
            "ollama_models": [],
            "studio3d_provider": ("tripo3d" if tripo else ("fal" if fal else None)),
            "imagine_opt_in_only": True,
        }

    def test_fantasy_prefers_comfy_when_online(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "hero.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            plan = self.mod.plan_task(
                "сделай из этого более насыщенную модель в стиле fantasy",
                source=src,
                allow_paid=True,
                use_llm=False,
                caps=self._caps(comfy=True, fal=True),
            )
        self.assertEqual(plan["task_kind"], "fantasy_2d")
        self.assertEqual(plan["chosen"]["id"], "comfyui_restyle")
        self.assertFalse(plan["chosen"]["paid"])

    def test_fantasy_paid_better_when_only_free_poly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "hero.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            plan = self.mod.plan_task(
                "richer fantasy cinematic still from this image",
                source=src,
                allow_paid=False,
                use_llm=False,
                caps=self._caps(comfy=False, fal=True),
            )
        self.assertEqual(plan["task_kind"], "fantasy_2d")
        self.assertEqual(plan["chosen"]["id"], "pollinations_edit")
        self.assertNotIn("t2i", plan["chosen"]["id"])
        self.assertIsNotNone(plan["paid_better"])

    def test_restyle_source_never_t2i(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "console.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            plan = self.mod.plan_task(
                "вот изображение исходное нужно из него сделать более современный стиль",
                source=src,
                allow_paid=True,
                use_llm=False,
                caps=self._caps(comfy=False, fal=True),
            )
        # Job-first: «из него» + source → edit (not T2I).
        self.assertIn(plan["task_kind"], {"local_edit", "restyle", "fantasy_2d"})
        self.assertEqual(plan["chosen"]["id"], "fal_edit")
        self.assertNotIn("t2i", plan["chosen"]["id"])
        self.assertEqual(plan["studio_job"], "edit")

    def test_rebuild_dashboard_not_kontext_edit(self) -> None:
        plan = self.mod.plan_task(
            "сделай современный тёмный SaaS-дашборд с графиками",
            allow_paid=True,
            use_llm=False,
            caps=self._caps(comfy=False, fal=True),
        )
        self.assertEqual(plan["task_kind"], "rebuild")
        self.assertEqual(plan["chosen"]["id"], "pollinations_t2i")
        self.assertNotEqual(plan["chosen"]["id"], "fal_edit")

    def test_model_3d_without_keys_fails_closed(self) -> None:
        with self.assertRaises(self.mod.TaskRouterError):
            self.mod.plan_task(
                "сделай 3d model glb из этого",
                allow_paid=True,
                use_llm=False,
                caps=self._caps(comfy=False, fal=False, tripo=False, blender=False),
            )

    def test_model_3d_with_tripo(self) -> None:
        plan = self.mod.plan_task(
            "image to 3d glb mesh",
            allow_paid=True,
            use_llm=False,
            caps=self._caps(fal=False, tripo=True),
        )
        self.assertEqual(plan["task_kind"], "model_3d")
        self.assertEqual(plan["chosen"]["id"], "studio3d")

    def test_execute_rebuild_uses_t2i(self) -> None:
        plan = self.mod.plan_task(
            "переделай на современный дашборд",
            use_llm=False,
            caps=self._caps(comfy=False, fal=False),
        )
        fake = {
            "ok": True,
            "ready": False,
            "file": "public/uploads/art_rebuild_x.png",
            "url": "/public/uploads/art_rebuild_x.png",
            "provider": "pollinations_t2i",
            "path": "t2i",
        }
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "a.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            with mock.patch(
                "art_studio.generate_rebuild_t2i", return_value=dict(fake)
            ):
                res = self.mod.execute_plan(plan, source=src, slug="t")
        self.assertEqual(res["path"], "t2i")
        self.assertIn("smart", res)
        self.assertEqual(res["smart"]["task_kind"], "rebuild")

    def test_classify_glb_suffix(self) -> None:
        p = Path("hero.glb")
        self.assertEqual(
            self.mod.classify_task_kind("обогатить", source=p),
            "model_3d",
        )

    def test_prompt_only_ui_becomes_rebuild(self) -> None:
        plan = self.mod.plan_task(
            "современный стиль консоли",
            source=None,
            allow_paid=True,
            use_llm=False,
            caps=self._caps(comfy=False, fal=True),
            ui_preset="cyber_command",
            ui_intensity="full",
        )
        self.assertEqual(plan["task_kind"], "rebuild")
        self.assertEqual(plan["chosen"]["id"], "pollinations_t2i")
        self.assertEqual(plan["ui_preset"], "cyber_command")
        self.assertIn("cyber", str(plan["resolved"].get("t2i_prompt") or "").lower())

    def test_with_source_ui_stays_restyle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "console.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            plan = self.mod.plan_task(
                "полный новый дизайн консоли",
                source=src,
                allow_paid=True,
                use_llm=False,
                caps=self._caps(comfy=False, fal=True),
                ui_preset="kpi_enterprise",
                ui_intensity="full",
                studio_job="ui_redesign",
            )
        self.assertEqual(plan["task_kind"], "restyle")
        self.assertEqual(plan["chosen"]["id"], "fal_edit")
        self.assertEqual(plan["ui_intensity"], "full")

    def test_new_year_card_ignores_console_upload(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "console.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            plan = self.mod.plan_task(
                "сделай красивую открытку к новому году в фантастическом дизайне",
                source=src,
                allow_paid=True,
                use_llm=False,
                caps=self._caps(comfy=False, fal=True),
                ui_preset="kpi_enterprise",
            )
        self.assertEqual(plan["task_kind"], "rebuild")
        self.assertEqual(plan["chosen"]["id"], "pollinations_t2i")
        self.assertEqual(plan["studio_job"], "generate")
        brief = str(plan["resolved"].get("t2i_prompt") or "").lower()
        self.assertTrue("greeting" in brief or "открытк" in brief)
        self.assertIn("no watermark", brief)

    def test_studio_job_generate_forces_rebuild(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "console.png"
            src.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 80)
            plan = self.mod.plan_task(
                "fantasy winter scene",
                source=src,
                allow_paid=True,
                use_llm=False,
                caps=self._caps(comfy=False, fal=True),
                studio_job="generate",
            )
        self.assertEqual(plan["task_kind"], "rebuild")
        self.assertEqual(plan["studio_job"], "generate")

    def test_preferred_comfyui_fails_when_offline(self) -> None:
        with self.assertRaises(self.mod.TaskRouterError) as ctx:
            self.mod.plan_task(
                "добавь плащ",
                source=None,
                allow_paid=True,
                use_llm=False,
                caps=self._caps(comfy=False, fal=True),
                studio_job="generate",
                preferred_provider="comfyui",
            )
        self.assertIn("ComfyUI", str(ctx.exception))

    def test_preferred_free_prefers_comfy_when_online(self) -> None:
        plan = self.mod.plan_task(
            "космический пейзаж",
            source=None,
            allow_paid=True,
            use_llm=False,
            caps=self._caps(comfy=True, fal=True),
            studio_job="generate",
            preferred_provider="free",
        )
        self.assertEqual(plan["chosen"]["id"], "comfyui_t2i")
        self.assertFalse(plan["chosen"]["paid"])


if __name__ == "__main__":
    unittest.main()
