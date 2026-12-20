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


@unittest.skipUnless(shutil.which("ffmpeg") or shutil.which("ffprobe"), "ffmpeg not on PATH")
class StudioDepthParallaxTests(unittest.TestCase):
    def setUp(self) -> None:
        import timeline_studio as tl

        self.tl = tl
        self._td = tempfile.TemporaryDirectory()
        base = Path(self._td.name)
        self._orig = (tl.TL_ROOT, tl.result_cache.CACHE_ROOT)
        tl.TL_ROOT, tl.result_cache.CACHE_ROOT = base / "timeline", base / "cache"

    def tearDown(self) -> None:
        self.tl.TL_ROOT, self.tl.result_cache.CACHE_ROOT = self._orig
        self._td.cleanup()

    def test_parallax_button_builds_clip_offline_and_caches(self) -> None:
        import io

        tl = self.tl
        buf = io.BytesIO()
        Image.new("RGB", (320, 180), (70, 120, 170)).save(buf, format="PNG")
        tl.load_project("par1", create=True)
        m = tl.import_media_bytes("par1", "city.png", buf.getvalue())
        calls: list[bool] = []

        def fake_depth(src: Path, out: Path, *, allow_download: bool = True, **_: object) -> Path:
            calls.append(allow_download)
            Image.fromarray(np.tile(np.linspace(0, 255, 320, dtype=np.uint8), (180, 1)), mode="L").save(out)
            return out

        with mock.patch.object(depth_map, "estimate_depth", side_effect=fake_depth), \
                mock.patch.object(tl.power_mode, "get_mode", return_value="local"), \
                mock.patch.object(nexus, "log"), mock.patch("builtins.print"):
            first = tl.fx_depth_parallax("par1", m["id"], seconds=2)
            second = tl.fx_depth_parallax("par1", m["id"], seconds=2)
        self.assertEqual(calls, [False])
        self.assertEqual(first["kind"], "video")
        self.assertEqual((first["width"], first["height"]), (1920, 1080))
        self.assertAlmostEqual(first["duration"], 2.0, delta=0.15)
        self.assertEqual(first["source_model"], "Depth Anything V2 Small")
        self.assertEqual(first["cache"], "stored")
        self.assertEqual(second["cache"], "hit")
        media_dir = tl.TL_ROOT / "par1" / "media"
        self.assertEqual(list(media_dir.glob("*_depth.png")), [])

    def test_parallax_refuses_honestly_without_model(self) -> None:
        import io

        tl = self.tl
        buf = io.BytesIO()
        Image.new("RGB", (64, 36), (1, 2, 3)).save(buf, format="PNG")
        tl.load_project("par2", create=True)
        m = tl.import_media_bytes("par2", "a.png", buf.getvalue())
        with mock.patch.object(depth_map, "estimate_depth", side_effect=depth_map.DepthMapError("модель не скачана")):
            with self.assertRaises(tl.TimelineError) as ctx:
                tl.fx_depth_parallax("par2", m["id"])
        self.assertIn("Карта глубины не построена", str(ctx.exception))
        self.assertEqual(len(tl.load_project("par2")["media"]), 1)


if __name__ == "__main__":
    unittest.main()
