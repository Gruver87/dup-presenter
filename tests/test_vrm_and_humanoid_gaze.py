"""Unit & integration tests for Wave 6B: VRM 0.x/1.0, Mixamo/RPM Humanoid bones, and Eye-Gaze/Gestures."""

from __future__ import annotations

import ast
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import actor_catalog as ac  # noqa: E402
import blender_stage_export as bse  # noqa: E402
import build_deck as bd  # noqa: E402


def _make_glb(gltf_dict: dict) -> bytes:
    """Pack a minimal valid glTF 2.0 binary container around a JSON chunk."""
    jbytes = json.dumps(gltf_dict, separators=(",", ":")).encode("utf-8")
    pad = (-len(jbytes)) % 4
    jbytes += b" " * pad
    total_len = 12 + 8 + len(jbytes)
    header = struct.pack("<4sII", b"glTF", 2, total_len)
    chunk_hdr = struct.pack("<I4s", len(jbytes), b"JSON")
    return header + chunk_hdr + jbytes


class TestVrmAndHumanoidGaze(unittest.TestCase):
    def test_vrm1_inspection_extracts_bones_and_expressions(self) -> None:
        raw = _make_glb({
            "asset": {"version": "2.0"},
            "nodes": [
                {"name": "J_Bip_C_Spine"},
                {"name": "J_Bip_C_Head"},
                {"name": "J_Bip_L_UpperArm"},
                {"name": "J_Bip_R_UpperArm"},
                {"name": "J_Adj_L_FaceEye"},
                {"name": "J_Adj_R_FaceEye"},
            ],
            "skins": [{"joints": [0, 1, 2, 3, 4, 5]}],
            "meshes": [{"name": "Face", "primitives": [{"attributes": {"POSITION": 0}}]}],
            "extensions": {
                "VRMC_vrm": {
                    "specVersion": "1.0",
                    "humanoid": {
                        "humanBones": {
                            "spine": {"node": 0},
                            "head": {"node": 1},
                            "leftUpperArm": {"node": 2},
                            "rightUpperArm": {"node": 3},
                            "leftEye": {"node": 4},
                            "rightEye": {"node": 5},
                        }
                    },
                    "expressions": {
                        "preset": {"aa": {}, "ee": {}, "oh": {}, "ou": {}, "happy": {}, "blink": {}}
                    },
                }
            },
        })
        info = ac.inspect_glb_bytes(raw)
        self.assertEqual(info["vrm_version"], "1.0")
        self.assertEqual(info["humanoid_bones"]["head"], "J_Bip_C_Head")
        self.assertEqual(info["humanoid_bones"]["leftEye"], "J_Adj_L_FaceEye")
        self.assertEqual(info["humanoid_bones"]["rightUpperArm"], "J_Bip_R_UpperArm")
        self.assertIn("vrm_1.0", info["capabilities"])
        self.assertIn("humanoid_rig", info["capabilities"])
        self.assertIn("eye_bones", info["capabilities"])
        self.assertIn("arm_bones", info["capabilities"])
        self.assertIn("morph_visemes", info["capabilities"])
        self.assertEqual(info["tier"], "full_rig_morph")

    def test_vrm0_inspection_extracts_bones_and_blendshape_groups(self) -> None:
        raw = _make_glb({
            "asset": {"version": "2.0"},
            "nodes": [
                {"name": "SpineBone"},
                {"name": "HeadBone"},
                {"name": "ArmL"},
                {"name": "ArmR"},
            ],
            "skins": [{"joints": [0, 1, 2, 3]}],
            "meshes": [{"name": "Body", "primitives": [{"attributes": {"POSITION": 0}}]}],
            "extensions": {
                "VRM": {
                    "specVersion": "0.0",
                    "humanoid": {
                        "humanBones": [
                            {"bone": "spine", "node": 0},
                            {"bone": "head", "node": 1},
                            {"bone": "leftUpperArm", "node": 2},
                            {"bone": "rightUpperArm", "node": 3},
                        ]
                    },
                    "blendShapeMaster": {
                        "blendShapeGroups": [
                            {"presetName": "a"},
                            {"presetName": "aa"},
                            {"presetName": "oh"},
                            {"presetName": "joy"},
                            {"presetName": "blink"},
                        ]
                    },
                }
            },
        })
        info = ac.inspect_glb_bytes(raw)
        self.assertEqual(info["vrm_version"], "0.x")
        self.assertEqual(info["humanoid_bones"]["head"], "HeadBone")
        self.assertEqual(info["humanoid_bones"]["leftUpperArm"], "ArmL")
        self.assertIn("vrm_0.x", info["capabilities"])
        self.assertIn("humanoid_rig", info["capabilities"])
        self.assertIn("arm_bones", info["capabilities"])

    def test_mixamo_rpm_heuristic_bone_detection(self) -> None:
        raw = _make_glb({
            "asset": {"version": "2.0"},
            "nodes": [
                {"name": "mixamorig:Spine"},
                {"name": "mixamorig:Head"},
                {"name": "mixamorig:LeftArm"},
                {"name": "mixamorig:RightArm"},
                {"name": "EyeLeft"},
                {"name": "EyeRight"},
            ],
            "skins": [{"joints": [0, 1, 2, 3, 4, 5]}],
            "meshes": [{"name": "Wolf3D_Head", "primitives": [{"attributes": {"POSITION": 0}}]}],
        })
        info = ac.inspect_glb_bytes(raw)
        self.assertIsNone(info["vrm_version"])
        self.assertEqual(info["humanoid_bones"]["head"], "mixamorig:Head")
        self.assertEqual(info["humanoid_bones"]["leftUpperArm"], "mixamorig:LeftArm")
        self.assertEqual(info["humanoid_bones"]["rightUpperArm"], "mixamorig:RightArm")
        self.assertEqual(info["humanoid_bones"]["leftEye"], "EyeLeft")
        self.assertEqual(info["humanoid_bones"]["rightEye"], "EyeRight")
        self.assertIn("humanoid_rig", info["capabilities"])
        self.assertIn("eye_bones", info["capabilities"])

    def test_corrupt_vrm_rejected_fail_closed(self) -> None:
        with self.assertRaises(ac.ActorCatalogError):
            ac.inspect_glb_bytes(b"NOT_A_VRM_OR_GLTF_BINARY_PAYLOAD")

    def test_import_vrm_saves_vrm_extension_and_metadata(self) -> None:
        raw = _make_glb({
            "asset": {"version": "2.0"},
            "nodes": [{"name": "Spine"}, {"name": "Head"}, {"name": "ArmLeft"}, {"name": "ArmRight"}],
            "skins": [{"joints": [0, 1, 2, 3]}],
            "meshes": [{"name": "M", "primitives": [{"attributes": {"POSITION": 0}}]}],
            "extensions": {"VRMC_vrm": {"humanoid": {"humanBones": {"head": {"node": 1}}}}},
        })
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            cat_path = td_p / "actor_catalog.json"
            with mock.patch.object(ac, "ACTORS_DIR", td_p / "actors"), mock.patch.object(ac, "PUBLIC_DIR", td_p):
                entry = ac.import_glb_to_catalog(
                    raw,
                    kind="actor",
                    item_id="vrm-host",
                    label="VRM Host",
                    filename_hint="my_avatar.vrm",
                    catalog_path=cat_path,
                )
                self.assertEqual(entry["file"], "actors/vrm-host.vrm")
                self.assertEqual(entry["vrm_version"], "1.0")
                self.assertEqual(entry["humanoid_bones"]["head"], "Head")
                self.assertTrue((td_p / "actors" / "vrm-host.vrm").is_file())

    def test_build_deck_validates_turn_gaze_fail_closed(self) -> None:
        ac.ensure_starter_assets()
        base = {
            "slug": "gaze-test",
            "lang": "en",
            "theme": "quantum_ledger",
            "aspect": "16:9",
            "slides": [
                {
                    "id": "cs1",
                    "type": "cinema_stage",
                    "title": "Gaze Test",
                    "cinema_stage": {
                        "actors": [{"id": "nova-host"}, {"id": "atlas-cohost"}],
                        "turns": [
                            {"actor": "nova-host", "text": "Look at camera.", "camera": "wide", "emotion": "happy", "gaze": "camera"},
                            {"actor": "atlas-cohost", "text": "Look at speaker.", "camera": "closeup", "emotion": "serious", "gaze": "speaker"},
                        ],
                    },
                }
            ],
        }
        prepared = bd.prepare_deck(base, check_assets=True)
        turns = prepared["slides"][0]["cinema_stage"]["turns"]
        self.assertEqual(turns[0]["gaze"], "camera")
        self.assertEqual(turns[1]["gaze"], "speaker")
        # Starter actors must carry humanoid_bones
        actors = prepared["slides"][0]["cinema_stage"]["actors"]
        self.assertIn("head", actors[0]["humanoid_bones"])
        self.assertIn("leftUpperArm", actors[0]["humanoid_bones"])

        bad = json.loads(json.dumps(base))
        bad["slides"][0]["cinema_stage"]["turns"][0]["gaze"] = "ceiling"
        with self.assertRaises(bd.DeckValidationError):
            bd.prepare_deck(bad, check_assets=True)

    def test_blender_export_includes_humanoid_gaze_and_pose_bones(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "bl_gaze"
            res = bse.export_blender_stage(
                ROOT / "decks" / "cinema-stage-demo.json",
                slide_id="cs1",
                engine="eevee",
                still_frame=45,
                out_dir=out_dir,
                write=True,
                render=False,
            )
            src = Path(res["script_path"]).read_text(encoding="utf-8")
            ast.parse(src)
            self.assertIn("collect_humanoid_pose_bones", src)
            self.assertIn("turn_gaze", src)
            self.assertIn("leftUpperArm", src)
            self.assertIn("rightEye", src)
            manifest = json.loads(Path(res["manifest_path"]).read_text(encoding="utf-8"))
            self.assertIn("gaze", manifest["turns"][0])
            self.assertIn("humanoid_bones", manifest["actors"][0])


if __name__ == "__main__":
    unittest.main()
