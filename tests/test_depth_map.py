"""Unit tests for local CPU depth-map estimation (Depth Anything V2 Small ONNX).

No network calls and no model download required in unit tests.
"""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import depth_map  # noqa: E402
import nexus_depth_parallax as nexus  # noqa: E402


class _FakeInput:
    name = "pixel_values"


class _FakeSession:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[int, ...]]] = []

    def get_inputs(self) -> list[_FakeInput]:
        return [_FakeInput()]

    def run(self, _output_names: object, feed: dict[str, np.ndarray]) -> list[np.ndarray]:
        arr = feed["pixel_values"]
        self.calls.append(("pixel_values", tuple(arr.shape)))
        # Horizontal depth gradient: left=0 (far), right=10 (near)
        grad = np.linspace(0.0, 10.0, 32, dtype=np.float32)[None, :]
        return [np.repeat(grad, 32, axis=0)[None, :, :]]


class DepthMapUnitTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="dup_depth_test_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_preprocess_rgb_shape_and_dtype(self) -> None:
        img = Image.new("RGBA", (320, 180), (120, 180, 60, 255))
        tensor = depth_map.preprocess_rgb(img)
        self.assertEqual(tensor.shape, (1, 3, depth_map.INPUT_SIZE, depth_map.INPUT_SIZE))
        self.assertEqual(tensor.dtype, np.float32)
        self.assertTrue(np.isfinite(tensor).all())

    def test_postprocess_depth_normalizes_and_resizes(self) -> None:
        raw = np.array([[1.0, 2.0], [3.0, 5.0]], dtype=np.float32)[None, :, :]
        out = depth_map.postprocess_depth(raw, (80, 40))
        self.assertEqual(out.mode, "L")
        self.assertEqual(out.size, (80, 40))
        arr = np.asarray(out)
        self.assertLess(int(arr[0, 0]), 20)
        self.assertGreater(int(arr[-1, -1]), 235)

    def test_postprocess_depth_flat_input_is_zero_not_nan(self) -> None:
        raw = np.full((1, 8, 8), 4.2, dtype=np.float32)
        out = depth_map.postprocess_depth(raw, (16, 16))
        self.assertEqual(int(np.asarray(out).max()), 0)

    def test_resolve_model_path_missing_explicit_file_fails_closed(self) -> None:
        with self.assertRaises(depth_map.DepthMapError):
            depth_map.resolve_model_path(self.tmp / "missing.onnx")

    def test_resolve_model_path_uncached_without_download_fails_closed(self) -> None:
        with self.assertRaises(depth_map.DepthMapError):
            depth_map.resolve_model_path(
                repo_id="onnx-community/nonexistent-test-model-xyz",
                cache_dir=self.tmp / "hf_cache",
                allow_download=False,
            )

    def test_estimate_depth_writes_grayscale_png_matching_source_size(self) -> None:
        src = self.tmp / "photo.png"
        out = self.tmp / "depth.png"
        fake_model = self.tmp / "fake.onnx"
        fake_model.write_bytes(b"fake")
        Image.new("RGB", (200, 120), (30, 80, 140)).save(src)

        fake_sess = _FakeSession()
        with mock.patch.object(depth_map, "_get_session", return_value=fake_sess):
            res = depth_map.estimate_depth(src, out, model_path=fake_model)

        self.assertEqual(res, out)
        self.assertEqual(fake_sess.calls, [("pixel_values", (1, 3, 518, 518))])
        with Image.open(out) as dimg:
            self.assertEqual(dimg.mode, "L")
            self.assertEqual(dimg.size, (200, 120))
            arr = np.asarray(dimg)
            self.assertLess(int(arr[:, 0].mean()), 20)
            self.assertGreater(int(arr[:, -1].mean()), 235)

    def test_nexus_auto_depth_calls_estimator_and_fails_closed_on_error(self) -> None:
        plate = self.tmp / "plate.png"
        Image.new("RGB", (64, 36), (90, 90, 90)).save(plate)
        out = self.tmp / "out.mp4"

        with (
            mock.patch.object(depth_map, "estimate_depth", side_effect=depth_map.DepthMapError("no model")),
            mock.patch.object(nexus, "log"),
        ):
            with self.assertRaises(SystemExit) as ctx:
                nexus.main(["--plate", str(plate), "--auto-depth", "--out", str(out), "--seconds", "1", "--fps", "8"])
        self.assertIn("auto-depth failed", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
