"""Live VRM import tests against REAL, pinned upstream VRM models (VRM 1.0 and VRM 0.x).

Samples come from `scripts/fetch_vrm_samples.py` (SHA-256 pinned, MIT). Locally, missing samples skip with a
reason. Set `DUP_REQUIRE_VRM_SAMPLES=1` (CI does) to turn a missing sample into a hard failure, so the
real-model evidence cannot silently disappear.
"""

from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
import tempfile
import unittest
from functools import lru_cache
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import actor_catalog as ac  # noqa: E402
import fetch_vrm_samples as fvs  # noqa: E402

REQUIRE_SAMPLES = os.environ.get("DUP_REQUIRE_VRM_SAMPLES") == "1"
SAMPLES_DIR = Path(os.environ.get("DUP_VRM_SAMPLES_DIR") or (ROOT / ".cache" / "vrm_samples"))
_SAMPLE_BY_NAME = {s.file_name: s for s in fvs.SAMPLES}


def _glb_json(raw: bytes) -> tuple[dict, bytes]:
    """Return (gltf JSON dict, bytes after the JSON chunk) for a binary GLB."""
    _magic, _version, total = struct.unpack_from("<4sII", raw, 0)
    chunk_len, _chunk_type = struct.unpack_from("<I4s", raw, 12)
    gltf = json.loads(raw[20 : 20 + chunk_len].decode("utf-8"))
    return gltf, raw[20 + chunk_len : total]


def _rebuild_glb(gltf: dict, tail: bytes) -> bytes:
    """Re-encode a GLB with a mutated JSON chunk and the original tail (BIN chunk) preserved."""
    js = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    js += b" " * ((-len(js)) % 4)
    total = 12 + 8 + len(js) + len(tail)
    return struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js + tail


@lru_cache(maxsize=None)
def _real_bytes(file_name: str) -> bytes:
    """Load a pinned real sample; raise SkipTest or fail (when required) if absent or digest-mismatched."""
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


class TestPinnedSamples(unittest.TestCase):
    """The pins themselves must be well-formed; a malformed pin would make the real-model evidence meaningless."""

    def test_every_pin_is_sha256_commit_and_mit(self) -> None:
        self.assertGreaterEqual(len(fvs.SAMPLES), 3)
        for s in fvs.SAMPLES:
            self.assertRegex(s.sha256, r"^[0-9a-f]{64}$", s.file_name)
            self.assertRegex(s.commit, r"^[0-9a-f]{40}$", s.file_name)
            self.assertEqual(s.license_spdx, "MIT", s.file_name)
            self.assertIn(s.expected_vrm_version, ("1.0", "0.x"))
            self.assertTrue(s.url.startswith("https://raw.githubusercontent.com/"), s.url)


class TestRealModelInspection(unittest.TestCase):
    """Inspector output is checked against the raw glTF data of the real files, not against hand-made fixtures."""

    def _assert_humanoid_matches_file(self, gltf: dict, info: dict, vrm_version: str) -> None:
        nodes = gltf["nodes"]
        ext = gltf.get("extensions") or {}
        expected: dict[str, str] = {}
        if vrm_version == "1.0":
            for role, spec in ext["VRMC_vrm"]["humanoid"]["humanBones"].items():
                expected[role] = nodes[spec["node"]]["name"]
        else:
            for entry in ext["VRM"]["humanoid"]["humanBones"]:
                expected[entry["bone"]] = nodes[entry["node"]]["name"]
        for role, name in info["humanoid_bones"].items():
            self.assertEqual(name, expected.get(role), f"{role} maps to a different node than the file declares")
        # every declared role whose name is unique must be mapped (no silent drops)
        names = [n.get("name") for n in nodes]
        for role, name in expected.items():
            if names.count(name) == 1:
                self.assertIn(role, info["humanoid_bones"], f"{role} ({name}) was dropped")
        self.assertEqual(info["vrm_ambiguous_roles"], [], "real samples have unique node names")

    def test_vrm1_constraint_twist_real_model(self) -> None:
        raw = _real_bytes("VRM1_Constraint_Twist_Sample.vrm")
        info = ac.inspect_glb_bytes(raw)
        gltf, _ = _glb_json(raw)
        self.assertEqual(info["vrm_version"], "1.0")
        self._assert_humanoid_matches_file(gltf, info, "1.0")
        for role in ("head", "leftUpperArm", "rightUpperArm", "leftEye", "rightEye"):
            self.assertIn(role, info["humanoid_bones"])
        self.assertTrue({"blink", "happy", "neutral"} <= set(info["vrm_expressions"]))
        for cap in ("vrm_1.0", "rigged", "humanoid_rig", "arm_bones", "eye_bones", "morph_blink"):
            self.assertIn(cap, info["capabilities"])
        self.assertEqual(info["tier"], "full_rig_morph")
        self.assertEqual(info["sha256"], hashlib.sha256(raw).hexdigest())

    def test_vrm0_alicia_real_model(self) -> None:
        raw = _real_bytes("AliciaSolid_vrm-0.51.vrm")
        info = ac.inspect_glb_bytes(raw)
        gltf, _ = _glb_json(raw)
        self.assertEqual(info["vrm_version"], "0.x")
        self._assert_humanoid_matches_file(gltf, info, "0.x")
        for role in ("head", "leftUpperArm", "rightUpperArm", "leftEye"):
            self.assertIn(role, info["humanoid_bones"])
        self.assertTrue({"blink", "joy", "neutral"} <= set(info["vrm_expressions"]))
        for cap in ("vrm_0.x", "rigged", "humanoid_rig", "arm_bones", "eye_bones", "morph_blink"):
            self.assertIn(cap, info["capabilities"])

    def test_vrm0_emission_migration_real_model(self) -> None:
        raw = _real_bytes("EmissionMigration_v0.107.0.vrm")
        info = ac.inspect_glb_bytes(raw)
        gltf, _ = _glb_json(raw)
        self.assertEqual(info["vrm_version"], "0.x")
        self._assert_humanoid_matches_file(gltf, info, "0.x")
        self.assertIn("head", info["humanoid_bones"])
        self.assertIn("humanoid_rig", info["capabilities"])


class TestRealModelImportAndMutations(unittest.TestCase):
    """Import through the catalog, then mutate real files to prove fail-closed behaviour."""

    def test_import_real_vrm_roundtrip_registers_exact_bytes(self) -> None:
        raw = _real_bytes("AliciaSolid_vrm-0.51.vrm")
        with tempfile.TemporaryDirectory() as td:
            tp = Path(td)
            tcat = tp / "actor_catalog.json"
            with mock.patch.object(ac, "PUBLIC_DIR", tp / "public"), mock.patch.object(
                ac, "ACTORS_DIR", tp / "public" / "actors"
            ):
                entry = ac.import_glb_to_catalog(
                    raw,
                    kind="actor",
                    item_id="alicia-real",
                    label="Alicia (real VRM 0.x)",
                    filename_hint="AliciaSolid_vrm-0.51.vrm",
                    catalog_path=tcat,
                )
            self.assertEqual(entry["id"], "alicia-real")
            dest = tp / "public" / "actors" / "alicia-real.vrm"
            self.assertTrue(dest.is_file(), "VRM must be stored with .vrm extension")
            self.assertEqual(dest.read_bytes(), raw, "stored bytes must be identical to the pinned sample")
            self.assertEqual(entry["vrm_version"], "0.x")
            self.assertEqual(entry["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertIn("head", entry["humanoid_bones"])

    def test_duplicate_node_name_makes_humanoid_role_ambiguous(self) -> None:
        raw = _real_bytes("VRM1_Constraint_Twist_Sample.vrm")
        gltf, tail = _glb_json(raw)
        head_idx = gltf["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"]["head"]["node"]
        head_name = gltf["nodes"][head_idx]["name"]
        humanoid_idx = {
            spec["node"] for spec in gltf["extensions"]["VRMC_vrm"]["humanoid"]["humanBones"].values()
        }
        # rename a non-humanoid node to the head's name -> the name is no longer unique in the file
        victim = next(i for i in range(len(gltf["nodes"])) if i not in humanoid_idx)
        gltf["nodes"][victim]["name"] = head_name
        info = ac.inspect_glb_bytes(_rebuild_glb(gltf, tail))
        self.assertIn("head", info["vrm_ambiguous_roles"])
        self.assertNotIn("head", info["humanoid_bones"], "ambiguous role must not be bound to a guessed node")
        self.assertNotIn("humanoid_rig", info["capabilities"], "no humanoid claim without a bound head")

    def test_vrm0_unknown_blendshape_presets_are_not_expressions(self) -> None:
        raw = _real_bytes("AliciaSolid_vrm-0.51.vrm")
        gltf, tail = _glb_json(raw)
        groups = gltf["extensions"]["VRM"]["blendShapeMaster"]["blendShapeGroups"]
        groups.append({"name": "Custom_Smirk", "presetName": "unknown", "binds": []})
        groups.append({"name": "", "presetName": "unknown", "binds": []})
        info = ac.inspect_glb_bytes(_rebuild_glb(gltf, tail))
        self.assertIn("Custom_Smirk", info["vrm_expressions"])
        self.assertNotIn("unknown", info["vrm_expressions"])
        self.assertNotIn("", info["vrm_expressions"])
        self.assertTrue({"blink", "joy"} <= set(info["vrm_expressions"]))

    def test_corrupt_real_vrm_is_refused_fail_closed(self) -> None:
        raw = bytearray(_real_bytes("VRM1_Constraint_Twist_Sample.vrm"))
        raw[0:4] = b"XXXX"  # break the glTF magic
        with self.assertRaises(ac.ActorCatalogError):
            ac.inspect_glb_bytes(bytes(raw))
        truncated = _real_bytes("VRM1_Constraint_Twist_Sample.vrm")[: 20 + 1024]
        with self.assertRaises(ac.ActorCatalogError):
            ac.inspect_glb_bytes(truncated)


class TestBlenderVrm0FacingInvariant(unittest.TestCase):
    """Invariant: a VRM 0.x root is turned 180 deg about world Z by composing on the quaternion.

    Background (W7-A, verified live in Blender 5.3): glTF-imported roots use rotation_mode=QUATERNION, where
    writing rotation_euler is a silent no-op. The previous `rotation_euler.z + pi` never flipped 0.x models, so
    they were rendered back-to-camera in Blender while Three.js (root.rotation.y = pi) faced the camera.
    """

    def test_flip_composes_on_quaternion_not_euler(self) -> None:
        src = (ROOT / "scripts" / "blender_stage_export.py").read_text(encoding="utf-8")
        self.assertIn("Quaternion((0.0, 0.0, 1.0), math.pi) @ _cur_q", src)
        self.assertNotIn("o.rotation_euler.z + math.pi", src, "euler write on QUATERNION roots is a silent no-op")
        self.assertIn('o.rotation_mode = "QUATERNION"', src)

    def test_web_and_blender_share_the_same_0x_rule(self) -> None:
        tsx = (ROOT / "src" / "composition" / "cinemaStage.tsx").read_text(encoding="utf-8")
        self.assertIn('spec.vrm_version === "0.x"', tsx)
        self.assertIn("root.rotation.y = Math.PI", tsx)


class TestFetchIntegrity(unittest.TestCase):
    """The downloader must reject a payload whose digest does not match the pin, and leave nothing behind."""

    def test_digest_mismatch_is_refused_and_no_file_is_kept(self) -> None:
        bogus = b"not a vrm"
        sample = fvs.VrmSample(
            file_name="bogus.vrm",
            expected_vrm_version="1.0",
            repo="x/y",
            commit="0" * 40,
            path_in_repo="bogus.vrm",
            sha256=hashlib.sha256(b"something else").hexdigest(),
            license_spdx="MIT",
        )
        resp = mock.MagicMock()
        resp.__enter__.return_value = resp
        resp.status = 200
        resp.headers = {"Content-Length": str(len(bogus))}
        resp.read.side_effect = [bogus, b""]
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fvs.urllib.request, "urlopen", return_value=resp):
            with self.assertRaises(fvs.VrmSampleFetchError) as ctx:
                fvs.fetch_sample(sample, Path(td))
            self.assertIn("SHA-256 mismatch", str(ctx.exception))
            self.assertEqual(list(Path(td).iterdir()), [], "rejected payload must not remain on disk")

    def test_http_error_is_refused(self) -> None:
        sample = fvs.SAMPLES[0]
        resp = mock.MagicMock()
        resp.__enter__.return_value = resp
        resp.status = 404
        resp.headers = {}
        with tempfile.TemporaryDirectory() as td, mock.patch.object(fvs.urllib.request, "urlopen", return_value=resp):
            with self.assertRaises(fvs.VrmSampleFetchError):
                fvs.fetch_sample(sample, Path(td))


if __name__ == "__main__":
    unittest.main()
