"""Unit & integration tests for Wave 5C headless Blender Cycles/EEVEE export backend."""

from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import blender_master as bm  # noqa: E402
import blender_stage_export as bse  # noqa: E402
import mcp_server  # noqa: E402

DEMO_DECK = ROOT / "decks" / "cinema-stage-demo.json"


class TestBlenderStageExport(unittest.TestCase):
    def test_dry_run_does_not_write_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "out_scene"
            res = bse.export_blender_stage(
                DEMO_DECK,
                slide_id="cs1",
                engine="cycles",
                samples=16,
                still_frame=12,
                out_dir=out_dir,
                write=False,
                render=False,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["dry_run"])
            self.assertEqual(res["engine"], "cycles")
            self.assertEqual(res["samples"], 16)
            self.assertEqual(res["still_frame"], 12)
            self.assertEqual(res["actors_count"], 2)
            self.assertEqual(res["turns_count"], 4)
            self.assertFalse(res["rendered"])
            self.assertFalse(out_dir.exists())

    def test_write_generates_valid_python_and_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "blender_pack"
            res = bse.export_blender_stage(
                DEMO_DECK,
                slide_id="cs1",
                engine="eevee",
                samples=24,
                still_frame=45,
                out_dir=out_dir,
                write=True,
                render=False,
            )
            script_path = Path(res["script_path"])
            manifest_path = Path(res["manifest_path"])
            self.assertTrue(script_path.is_file())
            self.assertTrue(manifest_path.is_file())

            # Generated Blender Python script must parse cleanly with Python AST
            src = script_path.read_text(encoding="utf-8")
            ast.parse(src, filename=str(script_path))
            self.assertIn("BLENDER_EEVEE_NEXT", src)
            self.assertIn("CYCLES", src)
            self.assertIn("keyframe_insert(data_path=\"lens\"", src)
            self.assertIn("mouthFunnel", src)
            self.assertIn("browDown", src)

            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["schema"], "dup-blender-stage/1")
            self.assertEqual(manifest["engine"], "eevee")
            self.assertEqual(manifest["samples"], 24)
            self.assertEqual(manifest["still_frame"], 45)
            self.assertEqual(len(manifest["actors"]), 2)
            for actor in manifest["actors"]:
                self.assertTrue(Path(actor["glb_path"]).is_file())
            self.assertTrue(Path(manifest["stage_glb"]).is_file())

            # CLI command must always fail closed via --python-exit-code 1
            self.assertIn("--python-exit-code", res["command"])
            self.assertIn("1", res["command"])

    def test_fail_closed_invalid_args_and_missing_slide(self) -> None:
        with self.assertRaises(bse.BlenderExportError):
            bse.export_blender_stage(DEMO_DECK, engine="workbench", write=False)
        with self.assertRaises(bse.BlenderExportError):
            bse.export_blender_stage(DEMO_DECK, samples=0, write=False)
        with self.assertRaises(bse.BlenderExportError):
            bse.export_blender_stage(DEMO_DECK, still_frame=-1, write=False)
        with self.assertRaises(bse.BlenderExportError):
            bse.export_blender_stage(DEMO_DECK, slide_id="no_such_slide", write=False)
        with self.assertRaises(bse.BlenderExportError):
            bse.export_blender_stage(DEMO_DECK, write=False, render=True)

    def test_fail_closed_deck_without_cinema_stage(self) -> None:
        other_deck = ROOT / "decks" / "dup-presenter-showcase.json"
        if other_deck.is_file():
            with self.assertRaises(bse.BlenderExportError):
                bse.export_blender_stage(other_deck, write=False)

    def test_fail_closed_render_when_blender_missing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"DUP_BLENDER_BIN": str(Path(td) / "missing-blender.exe")}):
                self.assertIsNone(bse.find_blender_executable())
                probe = bse.probe_blender()
                self.assertFalse(probe["available"])
                with self.assertRaises(bse.BlenderNotFoundError):
                    bse.export_blender_stage(
                        DEMO_DECK,
                        slide_id="cs1",
                        engine="eevee",
                        still_frame=10,
                        out_dir=Path(td) / "scene",
                        write=True,
                        render=True,
                    )

    def test_mcp_export_blender_stage_dry_run_and_list_actors_probe(self) -> None:
        actors_res = mcp_server.handle_tool_call("list_actors", {})
        self.assertIn("blender", actors_res)
        self.assertIn("available", actors_res["blender"])

        res = mcp_server.handle_tool_call(
            "export_blender_stage",
            {"deck": "decks/cinema-stage-demo.json", "slide_id": "cs1", "engine": "cycles", "samples": 16},
        )
        self.assertTrue(res["ok"])
        self.assertTrue(res["dry_run"])
        self.assertEqual(res["engine"], "cycles")
        self.assertFalse(res["rendered"])
        # Validate every required field in OUTPUT_SCHEMAS['export_blender_stage'] is present
        req = mcp_server.OUTPUT_SCHEMAS["export_blender_stage"]["required"]
        for key in req:
            self.assertIn(key, res, f"Missing required outputSchema field {key!r}")

    def test_wave6a_device_frame_range_and_master_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "scene_w6a"
            res = bse.export_blender_stage(
                DEMO_DECK,
                slide_id="cs1",
                engine="cycles",
                device="auto",
                samples=16,
                frame_range=[10, 60],
                out_dir=out_dir,
                write=True,
                render=False,
                master=True,
            )
            self.assertEqual(res["device"], "auto")
            self.assertEqual(res["frame_range"], [10, 60])
            src = Path(res["script_path"]).read_text(encoding="utf-8")
            ast.parse(src)
            self.assertIn("_configure_cycles_device", src)
            self.assertIn("OPTIX", src)
            self.assertIn("media_type", src)

            manifest = json.loads(Path(res["manifest_path"]).read_text(encoding="utf-8"))
            self.assertEqual(manifest["device"], "auto")
            self.assertEqual(manifest["frame_range"], [10, 60])
            self.assertTrue(manifest.get("skip_blender_audio"))

        with self.assertRaises(bse.BlenderExportError):
            bse.export_blender_stage(DEMO_DECK, device="tpu", write=False)
        with self.assertRaises(bse.BlenderExportError):
            bse.export_blender_stage(DEMO_DECK, still_frame=10, frame_range=[0, 30], write=False)
        with self.assertRaises(bse.BlenderExportError):
            bse.export_blender_stage(DEMO_DECK, still_frame=10, master=True, write=False)
        with self.assertRaises(bse.BlenderExportError):
            bse.export_blender_stage(DEMO_DECK, frame_range=[30, 10], write=False)

    def test_wave6a_ass_overlay_wrapping_chunking_and_fail_closed_master(self) -> None:
        manifest = {
            "width": 1920,
            "height": 1080,
            "fps": 30,
            "total_frames": 300,
            "actors": [{"id": "nova-host", "label": "Nova", "slot": "left"}],
            "turns": [
                {
                    "actor": "nova-host",
                    "label": "Nova",
                    "emotion": "happy",
                    "start_sec": 1.0,
                    "end_sec": 6.0,
                    "text": "One two three four five six seven eight nine ten.",
                }
            ],
            "word_captions": [
                {
                    "start": 1.0,
                    "end": 5.0,
                    "words": [
                        {"w": f"word{i}", "start": 1.0 + i * 0.4, "end": 1.35 + i * 0.4}
                        for i in range(10)
                    ],
                }
            ],
        }
        ass_text = bm.build_cinema_stage_ass(manifest, clip_start_sec=1.0, clip_end_sec=5.0)
        self.assertIn("WrapStyle: 0", ass_text)
        self.assertIn("SpeakerBadge", ass_text)
        self.assertIn("NOVA", ass_text)
        self.assertIn("HAPPY", ass_text)
        # 10 words must be split into 2 karaoke dialogue lines (7 + 3 words)
        karaoke_lines = [ln for ln in ass_text.splitlines() if ",Karaoke,," in ln]
        self.assertEqual(len(karaoke_lines), 2)
        self.assertIn(r"\kf", karaoke_lines[0])
        # Shifted by -1.0s so first dialogue starts at 0:00:00.00
        self.assertIn("0:00:00.00", karaoke_lines[0])

        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(bm.BlenderMasterError):
                bm.master_blender_clip(Path(td) / "missing.mp4", manifest)


if __name__ == "__main__":
    unittest.main()
