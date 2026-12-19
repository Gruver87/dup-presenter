"""W7-B spring-bone baker tests: synthetic VRM 1.0 / 0.x fixtures, fail-closed paths, and real pinned samples.

Synthetic fixtures pin the parser and simulation contracts. Real-sample checks (pinned VRMs from
`scripts/fetch_vrm_samples.py`) pin the evidence numbers; they skip locally when absent and FAIL when
`DUP_REQUIRE_VRM_SAMPLES=1` (CI).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import struct
import sys
import tempfile
import unittest
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import fetch_vrm_samples as fvs  # noqa: E402
import spring_bones as sb  # noqa: E402

REQUIRE_SAMPLES = os.environ.get("DUP_REQUIRE_VRM_SAMPLES") == "1"
SAMPLES_DIR = Path(os.environ.get("DUP_VRM_SAMPLES_DIR") or (ROOT / ".cache" / "vrm_samples"))
_SAMPLE_BY_NAME = {s.file_name: s for s in fvs.SAMPLES}


def _glb(gltf: dict) -> bytes:
    """Encode a JSON-only GLB (no BIN chunk); enough for the spring-bone reader."""
    js = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    js += b" " * ((-len(js)) % 4)
    total = 12 + 8 + len(js)
    return struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js


def _chain_nodes(extra: list[dict] | None = None) -> list[dict]:
    """Hips(0) -> Hair_root(1) -> Hair_01(2) -> Hair_02(3); Collider(4) under Hips. Hair hangs down from root."""
    nodes = [
        {"name": "Hips", "children": [1, 4]},
        {"name": "Hair_root", "translation": [0.0, 1.0, 0.0], "children": [2]},
        {"name": "Hair_01", "translation": [0.0, -0.1, 0.0], "children": [3]},
        {"name": "Hair_02", "translation": [0.0, -0.1, 0.0]},
        {"name": "Collider", "translation": [0.0, 0.5, 0.0]},
    ]
    return nodes + (extra or [])


def _vrm1_gltf(*, springs: list[dict] | None = None, colliders: list[dict] | None = None) -> dict:
    spring_ext = {
        "specVersion": "1.0",
        "colliders": colliders
        if colliders is not None
        else [{"node": 4, "shape": {"sphere": {"offset": [0.0, 0.0, 0.0], "radius": 0.05}}}],
        "colliderGroups": [{"colliders": [0]}],
        "springs": springs
        if springs is not None
        else [
            {
                "joints": [
                    {"node": 1, "stiffness": 0.5, "gravityPower": 1.0, "gravityDir": [1.0, 0.0, 0.0], "dragForce": 0.4, "hitRadius": 0.02},
                    {"node": 2, "stiffness": 0.5, "gravityPower": 1.0, "gravityDir": [1.0, 0.0, 0.0], "dragForce": 0.4, "hitRadius": 0.02},
                    {"node": 3, "stiffness": 0.5, "gravityPower": 1.0, "gravityDir": [1.0, 0.0, 0.0], "dragForce": 0.4, "hitRadius": 0.02},
                ],
                "colliderGroups": [0],
            }
        ],
    }
    return {
        "asset": {"version": "2.0"},
        "nodes": _chain_nodes(),
        "scenes": [{"nodes": [0]}],
        "extensions": {"VRMC_springBone": spring_ext},
    }


def _vrm0_gltf() -> dict:
    return {
        "asset": {"version": "2.0"},
        "nodes": _chain_nodes(),
        "scenes": [{"nodes": [0]}],
        "extensions": {
            "VRM": {
                "secondaryAnimation": {
                    "boneGroups": [
                        {
                            "bones": [1],
                            "center": -1,
                            "stiffiness": 0.7,
                            "gravityPower": 0.0,
                            "gravityDir": [0.0, -1.0, 0.0],
                            "dragForce": 0.4,
                            "hitRadius": 0.02,
                            "colliderGroups": [0],
                        }
                    ],
                    "colliderGroups": [
                        {"node": 4, "colliders": [{"offset": [0.1, 0.2, 0.3], "radius": 0.05}]}
                    ],
                }
            }
        },
    }


def _bake(gltf: dict, frames: int = 60, fps: int = 30) -> dict:
    track = sb.bake_spring_track(_glb(gltf), frames=frames, fps=fps)
    assert track is not None
    return track


@lru_cache(maxsize=None)
def _real_bytes(file_name: str) -> bytes:
    sample = _SAMPLE_BY_NAME[file_name]
    path = SAMPLES_DIR / file_name
    if not path.is_file():
        msg = f"real VRM sample {file_name} not present in {SAMPLES_DIR} (run scripts/fetch_vrm_samples.py)"
        if REQUIRE_SAMPLES:
            raise AssertionError(msg)
        raise unittest.SkipTest(msg)
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    if digest != sample.sha256:
        raise AssertionError(f"{file_name}: SHA-256 {digest} does not match pinned {sample.sha256}")
    return data


def _quat_angle(q: list[float]) -> float:
    w = max(-1.0, min(1.0, abs(q[0])))
    return 2.0 * math.acos(w)


class TestVrm1Bake(unittest.TestCase):
    def test_frame0_is_rest_identity(self) -> None:
        track = _bake(_vrm1_gltf())
        for name, node in track["nodes"].items():
            self.assertEqual(node["deltas"][0], [1.0, 0.0, 0.0, 0.0], name)

    def test_shape_and_joint_counts(self) -> None:
        track = _bake(_vrm1_gltf(), frames=45, fps=30)
        self.assertEqual(track["version"], sb.SPRING_BAKE_VERSION)
        self.assertEqual(track["frames"], 45)
        self.assertEqual(track["fps"], 30)
        self.assertEqual(track["joint_count"], 3)
        self.assertEqual(track["collider_count"], 1)
        self.assertEqual(track["skipped"], [])
        # joints are parents-first; the pinned root's parent is Hips (a non-joint, so the root is pinned)
        self.assertEqual([j["name"] for j in track["joints"]], ["Hair_root", "Hair_01", "Hair_02"])
        self.assertEqual(track["joints"][0]["parent"], "Hips")
        self.assertEqual(track["joints"][1]["parent"], "Hair_root")
        self.assertEqual(set(track["nodes"]), {"Hair_root", "Hair_01"})  # driving nodes = those with a spring child
        for node in track["nodes"].values():
            self.assertEqual(len(node["deltas"]), 45)
            for q in node["deltas"]:
                self.assertEqual(len(q), 4)
                self.assertTrue(all(math.isfinite(x) for x in q))

    def test_gravity_actually_swings_the_chain(self) -> None:
        track = _bake(_vrm1_gltf(), frames=60)
        peak = max(_quat_angle(q) for node in track["nodes"].values() for q in node["deltas"])
        self.assertGreater(peak, math.radians(0.5), "sideways gravity must produce visible swing")

    def test_bake_is_deterministic(self) -> None:
        a = _bake(_vrm1_gltf(), frames=40)
        b = _bake(_vrm1_gltf(), frames=40)
        self.assertEqual(a, b)
        self.assertRegex(a["sha256"], r"^[0-9a-f]{64}$")

    def test_no_spring_data_returns_none(self) -> None:
        gltf = {"asset": {"version": "2.0"}, "nodes": _chain_nodes(), "scenes": [{"nodes": [0]}]}
        self.assertIsNone(sb.bake_spring_track(_glb(gltf), frames=10, fps=30))

    def test_center_space_spring_is_skipped_with_reason(self) -> None:
        springs = [{"center": 0, "joints": [{"node": 1}, {"node": 2}]}]
        model = sb.parse_spring_model(_vrm1_gltf(springs=springs))
        assert model is not None
        self.assertEqual(model.joints, {})
        self.assertTrue(any("center" in s for s in model.skipped), model.skipped)

    def test_non_chain_spring_is_skipped_with_reason(self) -> None:
        springs = [{"joints": [{"node": 1}, {"node": 3}]}]  # 3 is a grandchild, not a child of 1
        model = sb.parse_spring_model(_vrm1_gltf(springs=springs))
        assert model is not None
        self.assertEqual(model.joints, {})
        self.assertTrue(any("not a child" in s for s in model.skipped), model.skipped)

    def test_unsupported_collider_shape_is_refused(self) -> None:
        colliders = [{"node": 4, "shape": {"box": {"size": [1, 1, 1]}}}]
        with self.assertRaises(sb.SpringBoneError):
            sb.parse_spring_model(_vrm1_gltf(colliders=colliders))

    def test_spring_joint_on_missing_node_is_refused(self) -> None:
        springs = [{"joints": [{"node": 1}, {"node": 999}]}]
        gltf = _vrm1_gltf(springs=springs)
        with self.assertRaises(sb.SpringBoneError):
            sb.parse_spring_model(gltf)

    def test_non_glb_bytes_refused(self) -> None:
        with self.assertRaises(sb.SpringBoneError):
            sb.bake_spring_track(b"not a glb at all, just text padding..", frames=10, fps=30)


class TestVrm0Convention(unittest.TestCase):
    def test_vrm0_subtree_expansion_and_stiffiness_spelling(self) -> None:
        model = sb.parse_spring_model(_vrm0_gltf())
        assert model is not None
        self.assertEqual(sorted(model.joints), [1, 2, 3])  # whole subtree of the listed bone is secondary
        self.assertAlmostEqual(model.joints[2].stiffness, 0.7)

    def test_vrm0_collider_offset_mirrors_x_only(self) -> None:
        """Evidence-pinned convention: VRM 0.x (left-handed, -Z forward) -> glTF maps as (-x, y, z).

        Chosen by nearest-vertex-to-surface measurement on the real Alicia (VRM 0.51) mesh; the spec text alone
        was not used. Changing this constant must re-run that measurement.
        """
        model = sb.parse_spring_model(_vrm0_gltf())
        assert model is not None
        self.assertEqual(sb.VRM0_TO_GLTF_VECTOR, (-1.0, 1.0, 1.0))
        off = model.colliders[0].offset
        self.assertAlmostEqual(off[0], -0.1)
        self.assertAlmostEqual(off[1], 0.2)
        self.assertAlmostEqual(off[2], 0.3)

    def test_vrm0_bake_has_identity_frame0(self) -> None:
        track = _bake(_vrm0_gltf(), frames=30)
        for node in track["nodes"].values():
            self.assertEqual(node["deltas"][0], [1.0, 0.0, 0.0, 0.0])


class TestPhysicsMode(unittest.TestCase):
    def test_default_is_auto_and_off_is_accepted(self) -> None:
        self.assertEqual(sb.resolve_physics_mode(None), "auto")
        self.assertEqual(sb.resolve_physics_mode("OFF"), "off")

    def test_unknown_mode_refused(self) -> None:
        with self.assertRaises(sb.SpringBoneError):
            sb.resolve_physics_mode("on")

    def test_attach_off_gives_no_track(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            out = sb.attach_actor_spring_tracks(
                [{"id": "a", "model": "x.vrm", "physics": "off"}], public_dir=Path(d), frames=5, fps=30
            )
        self.assertEqual(out[0]["physics"], "off")
        self.assertIsNone(out[0]["spring_track"])

    def test_attach_missing_model_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(sb.SpringBoneError):
                sb.attach_actor_spring_tracks(
                    [{"id": "a", "model": "missing.vrm"}], public_dir=Path(d), frames=5, fps=30
                )

    def test_attach_bakes_from_public_dir(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "actors").mkdir()
            (Path(d) / "actors" / "hair.glb").write_bytes(_glb(_vrm1_gltf()))
            out = sb.attach_actor_spring_tracks(
                [{"id": "a", "model": "actors/hair.glb"}], public_dir=Path(d), frames=20, fps=30
            )
        track = out[0]["spring_track"]
        self.assertIsNotNone(track)
        self.assertEqual(track["frames"], 20)
        self.assertEqual(out[0]["physics"], "auto")


class TestDeckPhysicsValidation(unittest.TestCase):
    """build_deck gates the per-actor `physics` flag fail-closed (same rule as the baker)."""

    def test_deck_physics_default_and_explicit_modes(self) -> None:
        from deck_validation import _resolve_actor_physics

        self.assertEqual(_resolve_actor_physics({"id": "a"}, "s1"), "auto")
        self.assertEqual(_resolve_actor_physics({"id": "a", "physics": "off"}, "s1"), "off")

    def test_deck_physics_unknown_value_refused_with_slide_id(self) -> None:
        from deck_validation import DeckValidationError, _resolve_actor_physics

        with self.assertRaises(DeckValidationError) as cm:
            _resolve_actor_physics({"id": "a", "physics": "on"}, "cs9")
        self.assertIn("cs9", str(cm.exception))


class TestRealPinnedSamples(unittest.TestCase):
    """Evidence numbers from the real pinned models (300 frames @ 30 fps). Changing them needs a new evidence run."""

    def test_twist_vrm1_bake_matches_evidence(self) -> None:
        track = sb.bake_spring_track(_real_bytes("VRM1_Constraint_Twist_Sample.vrm"), frames=300, fps=30)
        assert track is not None
        self.assertEqual(track["joint_count"], 79)
        self.assertEqual(track["driving_nodes"], 57)
        self.assertEqual(track["collider_count"], 13)
        self.assertEqual(track["skipped"], [])
        for node in track["nodes"].values():
            self.assertEqual(node["deltas"][0], [1.0, 0.0, 0.0, 0.0])
            for q in node["deltas"]:
                self.assertTrue(all(math.isfinite(x) for x in q))

    def test_alicia_vrm0_bake_matches_evidence(self) -> None:
        track = sb.bake_spring_track(_real_bytes("AliciaSolid_vrm-0.51.vrm"), frames=300, fps=30)
        assert track is not None
        self.assertEqual(track["joint_count"], 48)
        self.assertEqual(track["driving_nodes"], 30)
        self.assertEqual(track["collider_count"], 14)
        self.assertEqual(track["skipped"], [])

    def test_emission_migration_has_no_springs(self) -> None:
        self.assertIsNone(sb.bake_spring_track(_real_bytes("EmissionMigration_v0.107.0.vrm"), frames=30, fps=30))


if __name__ == "__main__":
    unittest.main()
