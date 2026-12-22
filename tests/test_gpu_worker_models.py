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

            with self.assertRaises(gw.TaskError) as cinema:
                gw.task_gen_video(_png_bytes(120, 60), {"profile": "cinema"})
            self.assertEqual(cinema.exception.status, 409)
            self.assertIn("1920x1080", str(cinema.exception))

    def test_gen_2d_auto_uses_flux_with_token_and_sdxl_without(self) -> None:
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
            with mock.patch.dict("os.environ", {"HF_TOKEN": "TEST_PLACEHOLDER_NOT_A_KEY", "HUGGING_FACE_HUB_TOKEN": ""}, clear=False):
                png1, ctype1 = gw.task_gen_2d(payload, {"aspect": "16:9", "steps": "4", "seed": "7"})
                self.assertEqual(ctype1, "image/png")
                self.assertTrue(png1.startswith(b"\x89PNG"))
                self.assertEqual(len(flux_calls), 1)
                self.assertEqual(flux_calls[0]["max_sequence_length"], 256)

            with mock.patch.dict("os.environ", {"HF_TOKEN": "", "HUGGING_FACE_HUB_TOKEN": ""}, clear=False):
                png2, ctype2 = gw.task_gen_2d(payload, {"aspect": "1:1"})
                self.assertEqual(ctype2, "image/png")
                self.assertTrue(png2.startswith(b"\x89PNG"))
                self.assertEqual(len(sdxl_calls), 1)

                with self.assertRaises(gw.TaskError) as need_tok:
                    gw.task_gen_2d(payload, {"model": "flux"})
                self.assertEqual(need_tok.exception.status, 501)

            with self.assertRaises(gw.TaskError) as bad:
                gw.task_gen_2d(payload, {"model": "bogus"})
            self.assertEqual(bad.exception.status, 400)

    def test_image_to_3d_routes_to_trellis_and_validates_model(self) -> None:
        trellis_calls: list[dict[str, object]] = []

        class _FakeGlb:
            def export(self, out_path: str) -> None:
                Path(out_path).write_bytes(b"glTF\x02\x00\x00\x00FAKETRELLIS")

        class _FakePipe:
            def run(self, img: object, seed: int = 1) -> dict[str, list[object]]:
                trellis_calls.append({"size": getattr(img, "size", None), "seed": seed})
                return {"gaussian": ["g0"], "mesh": ["m0"]}

        fake_trellis = types.ModuleType("trellis")
        fake_utils = types.ModuleType("trellis.utils")
        fake_pp = types.ModuleType("trellis.utils.postprocessing_utils")
        fake_pp.to_glb = lambda g, m, simplify=0.95, texture_size=1024: _FakeGlb()  # type: ignore[attr-defined]
        fake_utils.postprocessing_utils = fake_pp  # type: ignore[attr-defined]
        fake_trellis.utils = fake_utils  # type: ignore[attr-defined]

        with (
            mock.patch.dict(
                sys.modules,
                {"trellis": fake_trellis, "trellis.utils": fake_utils, "trellis.utils.postprocessing_utils": fake_pp},
            ),
            mock.patch.object(gw, "_trellis", return_value=_FakePipe()),
        ):
            data, ctype = gw.task_image_to_3d(_png_bytes(64, 64), {"model": "trellis", "seed": "9"})
            self.assertEqual(ctype, "model/gltf-binary")
            self.assertIn(b"FAKETRELLIS", data)
            self.assertEqual(trellis_calls[0]["seed"], 9)

            with self.assertRaises(gw.TaskError) as bad:
                gw.task_image_to_3d(_png_bytes(), {"model": "unknown3d"})
            self.assertEqual(bad.exception.status, 400)

    def test_broken_trellis_install_falls_back_to_triposr_in_auto(self) -> None:
        broken = "trellis не импортируется: ModuleNotFoundError: No module named 'kaolin'"
        fake_rembg = types.ModuleType("rembg")
        fake_rembg.remove = lambda img, session=None: img  # type: ignore[attr-defined]
        with (
            mock.patch.dict(sys.modules, {"torch": _fake_torch(), "rembg": fake_rembg}),
            mock.patch.object(gw, "_trellis_status", return_value=broken),
            mock.patch.object(gw, "_trellis", side_effect=AssertionError("TRELLIS used while broken")),
            mock.patch.object(gw, "_triposr", side_effect=gw.TaskError(501, "TripoSR не установлен")),
        ):
            with self.assertRaises(gw.TaskError) as auto:
                gw.task_image_to_3d(_png_bytes(), {})
            self.assertIn("TripoSR", str(auto.exception))
        gw._TRELLIS_PROBE.clear()
        with (
            mock.patch.object(gw, "_trellis_status", return_value=broken),
            mock.patch.object(gw, "TRIPOSR_DIR", Path("/nonexistent-triposr")),
            mock.patch("importlib.util.find_spec", return_value=object()),
        ):
            self.assertNotEqual(gw._tasks_available()["image-to-3d"], "ok")
            with self.assertRaises(gw.TaskError) as forced:
                gw._MODELS.pop("trellis", None)
                gw._trellis()
            self.assertEqual(forced.exception.status, 501)
            self.assertIn("kaolin", str(forced.exception))

    def test_ltx_frames_snap_to_8n_plus_1(self) -> None:
        pipe_calls: list[dict[str, object]] = []

        def fake_ltx(**kwargs: object) -> object:
            pipe_calls.append(kwargs)
            return types.SimpleNamespace(frames=[[Image.new("RGB", (32, 32))]])

        fake_diffusers = types.ModuleType("diffusers")
        fake_utils = _fake_diffusers_utils([])
        fake_diffusers.utils = fake_utils  # type: ignore[attr-defined]
        with (
            mock.patch.dict(sys.modules, {"torch": _fake_torch(), "diffusers": fake_diffusers, "diffusers.utils": fake_utils}),
            mock.patch.object(gw, "_tasks_available", return_value={"gen-video": "ok"}),
            mock.patch.object(gw, "_ltx_video", return_value=fake_ltx),
        ):
            for asked, sent in (("14", 9), ("49", 49), ("50", 49), ("121", 121)):
                gw.task_gen_video(_png_bytes(), {"frames": asked})
                self.assertEqual(pipe_calls[-1]["num_frames"], sent, asked)
            self.assertEqual(gw._STATE["model"], "LTX-Video")

    def test_models_status_reports_flux_token_and_trellis_reason(self) -> None:
        with (
            mock.patch.dict("os.environ", {"HF_TOKEN": "", "HUGGING_FACE_HUB_TOKEN": ""}, clear=False),
            mock.patch.object(gw, "_trellis_status", return_value="нет kaolin"),
            mock.patch.object(gw, "TRIPOSR_DIR", Path("/nonexistent-triposr")),
        ):
            m = gw._models_status()
        self.assertEqual(m["gen_2d"], "SDXL-Turbo")
        self.assertFalse(m["flux_token_present"])
        self.assertEqual(m["gen_video"], "LTX-Video")
        self.assertEqual(m["image_to_3d"], "none")
        self.assertEqual(m["trellis_reason"], "нет kaolin")

        with (
            mock.patch.dict("os.environ", {"HF_TOKEN": "TEST_PLACEHOLDER_NOT_A_KEY"}, clear=False),
            mock.patch.object(gw, "_trellis_status", return_value="ok"),
        ):
            m2 = gw._models_status()
        self.assertEqual(m2["gen_2d"], "FLUX.1-schnell")
        self.assertTrue(m2["flux_token_present"])
        self.assertEqual(m2["image_to_3d"], "TRELLIS-image-large")
        self.assertNotIn("trellis_reason", m2)


class TriposrRemapKeyTests(unittest.TestCase):
    def test_remaps_transformers4_clip_names_to_transformers5(self) -> None:
        cases = {
            "image_tokenizer.model.encoder.layer.0.attention.attention.query.weight": (
                "image_tokenizer.model.layers.0.attention.q_proj.weight"
            ),
            "image_tokenizer.model.encoder.layer.3.attention.attention.key.bias": (
                "image_tokenizer.model.layers.3.attention.k_proj.bias"
            ),
            "image_tokenizer.model.encoder.layer.11.attention.attention.value.weight": (
                "image_tokenizer.model.layers.11.attention.v_proj.weight"
            ),
            "image_tokenizer.model.encoder.layer.1.attention.output.dense.weight": (
                "image_tokenizer.model.layers.1.attention.o_proj.weight"
            ),
            "image_tokenizer.model.encoder.layer.2.intermediate.dense.weight": (
                "image_tokenizer.model.layers.2.mlp.fc1.weight"
            ),
            "image_tokenizer.model.encoder.layer.2.output.dense.bias": (
                "image_tokenizer.model.layers.2.mlp.fc2.bias"
            ),
            "image_tokenizer.model.encoder.layer.4.layernorm_before.weight": (
                "image_tokenizer.model.layers.4.layernorm_before.weight"
            ),
        }
        for old, new in cases.items():
            with self.subTest(old=old):
                self.assertEqual(gw._triposr_remap_key(old), new)

    def test_leaves_non_encoder_keys_unchanged(self) -> None:
        for key in (
            "image_tokenizer.model.embeddings.patch_embedding.weight",
            "image_tokenizer.model.post_layernorm.weight",
            "backbone.net.0.weight",
        ):
            with self.subTest(key=key):
                self.assertEqual(gw._triposr_remap_key(key), key)


class TriposrLoadFallbackTests(unittest.TestCase):
    def test_remapped_fallback_when_standard_load_fails_on_state_dict(self) -> None:
        loaded: dict[str, object] = {}

        class FakeTSR:
            def __init__(self, cfg: object) -> None:
                self.cfg = cfg

            @classmethod
            def from_pretrained(cls, *args: object, **kwargs: object) -> object:
                raise RuntimeError("Error(s) in loading state_dict for TSR: Missing key(s)")

            def load_state_dict(self, sd: dict, strict: bool = False) -> None:
                loaded["sd"] = sd
                loaded["strict"] = strict

        fake_torch = _fake_torch()
        fake_torch.load = lambda *a, **k: {  # type: ignore[attr-defined]
            "image_tokenizer.model.encoder.layer.0.attention.attention.query.weight": "W",
            "backbone.net.0.weight": "B",
        }
        fake_hub = types.ModuleType("huggingface_hub")
        fake_hub.hf_hub_download = lambda repo, fn: f"/fake/{fn}"  # type: ignore[attr-defined]
        fake_omegaconf = types.ModuleType("omegaconf")

        class _OmegaConf:
            @staticmethod
            def load(path: str) -> dict:
                return {"cfg_from": path}

            @staticmethod
            def resolve(cfg: object) -> None:
                return None

        fake_omegaconf.OmegaConf = _OmegaConf  # type: ignore[attr-defined]
        with mock.patch.dict(sys.modules, {"torch": fake_torch, "huggingface_hub": fake_hub, "omegaconf": fake_omegaconf}):
            model = gw._load_triposr(FakeTSR)
        self.assertIsInstance(model, FakeTSR)
        self.assertEqual(loaded["strict"], True)
        self.assertEqual(
            loaded["sd"],
            {
                "image_tokenizer.model.layers.0.attention.q_proj.weight": "W",
                "backbone.net.0.weight": "B",
            },
        )

    def test_non_state_dict_errors_propagate(self) -> None:
        class FakeTSR:
            @classmethod
            def from_pretrained(cls, *args: object, **kwargs: object) -> object:
                raise RuntimeError("network unreachable")

        with self.assertRaisesRegex(RuntimeError, "network unreachable"):
            gw._load_triposr(FakeTSR)


class TrellisAttnEnvNormalizationTests(unittest.TestCase):
    """_trellis_status must normalize bogus ATTN env vars before importing trellis.

    Live-pod regression (2026-12-20): pod env carried SPARSE_ATTN_BACKEND=spconv
    (invalid), TRELLIS silently defaulted to flash_attn, and the model load died
    with a masked ImportError although only xformers was installed.
    """

    def setUp(self) -> None:
        gw._TRELLIS_PROBE.clear()

    def tearDown(self) -> None:
        gw._TRELLIS_PROBE.clear()

    def _probe(self, present: set[str], env: dict[str, str]) -> tuple[str, str | None, str | None]:
        import os

        fake_trellis = types.ModuleType("trellis")
        fake_pipelines = types.ModuleType("trellis.pipelines")
        fake_utils = types.ModuleType("trellis.utils")
        fake_pp = types.ModuleType("trellis.utils.postprocessing_utils")
        fake_utils.postprocessing_utils = fake_pp  # type: ignore[attr-defined]
        fake_trellis.pipelines = fake_pipelines  # type: ignore[attr-defined]
        fake_trellis.utils = fake_utils  # type: ignore[attr-defined]

        def fake_find_spec(name: str, package: str | None = None) -> object | None:
            return object() if name in present else None

        with (
            mock.patch.dict(
                sys.modules,
                {
                    "trellis": fake_trellis,
                    "trellis.pipelines": fake_pipelines,
                    "trellis.utils": fake_utils,
                    "trellis.utils.postprocessing_utils": fake_pp,
                },
            ),
            mock.patch("importlib.util.find_spec", side_effect=fake_find_spec),
            mock.patch.dict(os.environ, env, clear=False),
        ):
            for key in ("ATTN_BACKEND", "SPARSE_ATTN_BACKEND"):
                if key not in env:
                    os.environ.pop(key, None)
            status = gw._trellis_status()
            return status, os.environ.get("ATTN_BACKEND"), os.environ.get("SPARSE_ATTN_BACKEND")

    def test_bogus_sparse_attn_env_normalized_to_xformers(self) -> None:
        status, attn, sparse_attn = self._probe({"trellis", "xformers"}, {"SPARSE_ATTN_BACKEND": "spconv"})
        self.assertEqual(status, "ok")
        self.assertEqual(attn, "xformers")
        self.assertEqual(sparse_attn, "xformers")

    def test_flash_requested_but_missing_falls_back_to_xformers(self) -> None:
        status, attn, sparse_attn = self._probe(
            {"trellis", "xformers"}, {"ATTN_BACKEND": "flash_attn", "SPARSE_ATTN_BACKEND": "flash_attn"}
        )
        self.assertEqual(status, "ok")
        self.assertEqual(attn, "xformers")
        self.assertEqual(sparse_attn, "xformers")

    def test_valid_flash_pair_preserved_when_installed(self) -> None:
        status, attn, sparse_attn = self._probe(
            {"trellis", "flash_attn"}, {"ATTN_BACKEND": "flash_attn", "SPARSE_ATTN_BACKEND": "flash_attn"}
        )
        self.assertEqual(status, "ok")
        self.assertEqual(attn, "flash_attn")
        self.assertEqual(sparse_attn, "flash_attn")


if __name__ == "__main__":
    unittest.main()
