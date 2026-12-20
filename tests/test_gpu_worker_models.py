"""Unit tests for gpu_worker_server model routing (LTX-Video / SVD and FLUX.1-schnell / SDXL-Turbo).

No GPU, torch, diffusers, or network required: pipelines are faked to verify the HTTP task contract.
"""

from __future__ import annotations

import io
import json
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import gpu_worker_server as gw  # noqa: E402


def _fake_torch() -> types.ModuleType:
    mod = types.ModuleType("torch")

    class _Gen:
        def __init__(self, _dev: str = "cpu") -> None:
            self.seed = 0

        def manual_seed(self, seed: int) -> _Gen:
            self.seed = seed
            return self

    mod.Generator = _Gen  # type: ignore[attr-defined]
    mod.manual_seed = lambda seed: _Gen().manual_seed(seed)  # type: ignore[attr-defined]
    return mod


def _fake_diffusers_utils(calls: list[dict[str, object]]) -> types.ModuleType:
    mod = types.ModuleType("diffusers.utils")

    def export_to_video(frames: list[object], out_path: str, fps: int = 24) -> None:
        calls.append({"frames": len(frames), "fps": fps})
        Path(out_path).write_bytes(b"\x00\x00\x00\x18ftypmp42FAKEVIDEO")

    mod.export_to_video = export_to_video  # type: ignore[attr-defined]
    return mod


def _png_bytes(w: int = 64, h: int = 36) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (80, 120, 160)).save(buf, format="PNG")
    return buf.getvalue()


class GpuWorkerModelRoutingTests(unittest.TestCase):
    def test_gen_video_default_ltx_does_not_require_hf_token(self) -> None:
        with (
            mock.patch.dict("os.environ", {"HF_TOKEN": "", "HUGGING_FACE_HUB_TOKEN": ""}, clear=False),
            mock.patch("importlib.util.find_spec", return_value=object()),
        ):
            avail = gw._tasks_available()
        self.assertEqual(avail["gen-video"], "ok")
        self.assertEqual(avail["gen-2d"], "ok")

    def test_gen_video_routes_to_ltx_by_default_and_validates_model(self) -> None:
        export_calls: list[dict[str, object]] = []
        pipe_calls: list[dict[str, object]] = []

        def fake_ltx(**kwargs: object) -> object:
            pipe_calls.append(kwargs)
            return types.SimpleNamespace(frames=[[Image.new("RGB", (32, 32)) for _ in range(9)]])

        fake_diffusers = types.ModuleType("diffusers")
        fake_utils = _fake_diffusers_utils(export_calls)
        fake_diffusers.utils = fake_utils  # type: ignore[attr-defined]

        with (
            mock.patch.dict(sys.modules, {"torch": _fake_torch(), "diffusers": fake_diffusers, "diffusers.utils": fake_utils}),
            mock.patch.object(gw, "_tasks_available", return_value={"gen-video": "ok"}),
            mock.patch.object(gw, "_ltx_video", return_value=fake_ltx),
        ):
            data, ctype = gw.task_gen_video(_png_bytes(120, 60), {"frames": "25", "fps": "24", "prompt": "slow push in"})
            self.assertEqual(ctype, "video/mp4")
            self.assertIn(b"FAKEVIDEO", data)
            self.assertEqual(pipe_calls[0]["width"], 768)
            self.assertEqual(pipe_calls[0]["height"], 512)
            self.assertEqual(pipe_calls[0]["num_frames"], 25)
            self.assertEqual(pipe_calls[0]["prompt"], "slow push in")
            self.assertEqual(export_calls[0]["fps"], 24)

            with self.assertRaises(gw.TaskError) as bad:
                gw.task_gen_video(_png_bytes(), {"model": "unknown"})
            self.assertEqual(bad.exception.status, 400)

    def test_gen_2d_routes_to_flux_by_default_and_supports_sdxl_fallback(self) -> None:
        flux_calls: list[dict[str, object]] = []
        sdxl_calls: list[dict[str, object]] = []

        def fake_flux(**kwargs: object) -> object:
            flux_calls.append(kwargs)
            return types.SimpleNamespace(images=[Image.new("RGB", (64, 36), (10, 20, 30))])

        def fake_sdxl(**kwargs: object) -> object:
            sdxl_calls.append(kwargs)
            return types.SimpleNamespace(images=[Image.new("RGB", (64, 36), (40, 50, 60))])

        payload = json.dumps({"prompt": "cinematic neon studio"}).encode("utf-8")
        with (
            mock.patch.dict(sys.modules, {"torch": _fake_torch()}),
            mock.patch.object(gw, "_flux_schnell", return_value=fake_flux),
            mock.patch.object(gw, "_sdxl_turbo", return_value=fake_sdxl),
        ):
            png1, ctype1 = gw.task_gen_2d(payload, {"aspect": "16:9", "steps": "4", "seed": "7"})
            self.assertEqual(ctype1, "image/png")
            self.assertTrue(png1.startswith(b"\x89PNG"))
            self.assertEqual(len(flux_calls), 1)
            self.assertEqual(flux_calls[0]["max_sequence_length"], 256)

            png2, ctype2 = gw.task_gen_2d(payload, {"model": "sdxl", "aspect": "1:1"})
            self.assertEqual(ctype2, "image/png")
            self.assertTrue(png2.startswith(b"\x89PNG"))
            self.assertEqual(len(sdxl_calls), 1)

            with self.assertRaises(gw.TaskError) as bad:
                gw.task_gen_2d(payload, {"model": "bogus"})
            self.assertEqual(bad.exception.status, 400)


if __name__ == "__main__":
    unittest.main()
