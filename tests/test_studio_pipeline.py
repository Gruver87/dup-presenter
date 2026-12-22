"""Montage studio 07 pipeline: SHA-256 result cache, paid-API lock, GPU worker /health/ready + gen-2d,
Hugging Face Space fallback (Gradio queue protocol), node graphs, and the -16 LUFS master.

The GPU worker is the real FastAPI app on a loopback port (WORKER_ALLOW_CPU stands in for CUDA; only the
model call inside a task is replaced so no weights are downloaded). The Hugging Face Space is replaced by
recorded-shape queue responses — no network. The master test runs real ffmpeg and is skipped without it.
"""

from __future__ import annotations

import io
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import power_mode  # noqa: E402
import result_cache  # noqa: E402
import studio_graph  # noqa: E402
import timeline_studio as tl  # noqa: E402
import worker_mesh  # noqa: E402

TOKEN = "TEST_PLACEHOLDER_NOT_A_KEY_0123456789"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _png(w: int = 64, h: int = 36, color: tuple[int, int, int] = (30, 120, 220)) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


class _FakeCredstore:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get_secret(self, name: str) -> str | None:
        return self.data.get(name)

    def set_secret(self, name: str, value: str) -> None:
        self.data[name] = value

    def delete_secret(self, name: str) -> bool:
        return self.data.pop(name, None) is not None


class _Sandbox(unittest.TestCase):
    """Temp project root, cache, power-mode file and worker config for every test."""

    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.base = Path(self._td.name)
        self.cred = _FakeCredstore()
        self._patches = [
            mock.patch.object(tl, "TL_ROOT", self.base / "timeline"),
            mock.patch.object(result_cache, "CACHE_ROOT", self.base / "cache"),
            mock.patch.object(power_mode, "STATE_FILE", self.base / "power.json"),
            mock.patch.object(worker_mesh, "CONFIG_FILE", self.base / "studio_workers.json"),
            mock.patch.object(worker_mesh, "_credstore", lambda: self.cred),
            mock.patch.dict("os.environ", {}, clear=False),
        ]
        for p in self._patches:
            p.start()
        import os

        os.environ.pop(worker_mesh.URL_ENV, None)
        os.environ.pop(worker_mesh.TOKEN_ENV, None)

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._td.cleanup()


class CacheTests(_Sandbox):
    def test_key_is_sha256_of_op_params_and_input_bytes(self) -> None:
        a = self.base / "a.png"
        a.write_bytes(_png())
        k1 = result_cache.make_key("gpu_upscale", {"v": 1, "scale": "2"}, [a])
        self.assertRegex(k1, r"^[0-9a-f]{64}$")
        self.assertEqual(k1, result_cache.make_key("gpu_upscale", {"scale": "2", "v": 1}, [a]))
        self.assertNotEqual(k1, result_cache.make_key("gpu_upscale", {"v": 1, "scale": "4"}, [a]))
        self.assertNotEqual(k1, result_cache.make_key("gpu_remove-bg", {"v": 1, "scale": "2"}, [a]))
        time.sleep(0.01)
        a.write_bytes(_png(color=(200, 10, 10)))
        self.assertNotEqual(k1, result_cache.make_key("gpu_upscale", {"v": 1, "scale": "2"}, [a]))

    def test_store_then_lookup_returns_same_bytes(self) -> None:
        src = self.base / "out.png"
        src.write_bytes(_png())
        key = result_cache.make_key("gen_2d", {"v": 1, "prompt": "a red apple"})
        self.assertIsNone(result_cache.lookup(key))
        result_cache.store(key, src, op="gen_2d", label="apple", worker="free_net")
        path, man = result_cache.lookup(key)
        self.assertEqual(path.read_bytes(), src.read_bytes())
        self.assertEqual(man["op"], "gen_2d")


class PaidLockTests(_Sandbox):
    def _action(self) -> str:
        return next(k for k, p in power_mode.PRICE_BOOK.items() if not p.get("dead") and p.get("usd") is not None)

    def test_paid_is_refused_outside_paid_confirm(self) -> None:
        for mode in ("local", "free_cloud"):
            power_mode.set_mode(mode)
            with self.assertRaises(power_mode.PowerModeError):
                power_mode.quote(self._action())
            self.assertIsNone(power_mode.consume("anything", self._action()))

    def test_confirmation_token_is_single_use_and_dies_on_mode_switch(self) -> None:
        power_mode.set_mode("paid_confirm")
        action = self._action()
        tok = power_mode.confirm(power_mode.quote(action)["quote_id"])["paid_token"]
        self.assertIsNotNone(power_mode.consume(tok, action))
        self.assertIsNone(power_mode.consume(tok, action))
        tok2 = power_mode.confirm(power_mode.quote(action)["quote_id"])["paid_token"]
        power_mode.set_mode("free_cloud")
        self.assertIsNone(power_mode.consume(tok2, action))


class WorkerReadyAndGen2dTests(_Sandbox):
    @classmethod
    def setUpClass(cls) -> None:
        import uvicorn

        import gpu_worker_server as gws

        cls.gws = gws
        cls._patch_token = mock.patch.object(gws, "TOKEN", TOKEN)
        cls._patch_token.start()
        cls.port = _free_port()
        cls.server = uvicorn.Server(uvicorn.Config(gws.app, host="127.0.0.1", port=cls.port, log_level="error"))
        cls.thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.thread.start()
        for _ in range(100):
            if cls.server.started:
                break
            time.sleep(0.05)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.should_exit = True
        cls.thread.join(timeout=5)
        cls._patch_token.stop()

    def setUp(self) -> None:
        super().setUp()
        self.url = f"http://127.0.0.1:{self.port}"
        for p in (mock.patch.object(self.gws, "ALLOW_CPU", True),
                  mock.patch.object(self.gws, "_tasks_available", lambda: {t: "ok" for t in self.gws.TASKS})):
            p.start()
            self._patches.append(p)

    def _post(self, path: str, data: bytes, token: str = TOKEN) -> tuple[int, dict]:
        req = urllib.request.Request(self.url + path, data=data, method="POST", headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, {}
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read() or b"{}")

    def test_health_ready_contract(self) -> None:
        live = urllib.request.urlopen(self.url + "/health/live", timeout=5)
        self.assertEqual(live.status, 200)
        with self.assertRaises(urllib.error.HTTPError) as ctx:
            urllib.request.urlopen(self.url + "/health/ready", timeout=5)
        self.assertEqual(ctx.exception.code, 401)
        worker_mesh.configure(self.url, TOKEN)
        ready = worker_mesh.probe_ready()
        self.assertEqual(ready["state"], "READY")
        self.assertEqual(ready["tasks"]["gen-2d"], "ok")
        with mock.patch.object(self.gws, "ALLOW_CPU", False), \
                mock.patch.object(self.gws, "_gpu_info", lambda: {"cuda": False, "reason": "нет CUDA"}):
            self.assertEqual(worker_mesh.probe_ready()["state"], "NOT_READY")

    def test_gen2d_rejects_bad_input_before_loading_a_model(self) -> None:
        with mock.patch.object(self.gws, "_sdxl_turbo", side_effect=AssertionError("model loaded")):
            self.assertEqual(self._post("/task/gen-2d", b"not json")[0], 400)
            self.assertEqual(self._post("/task/gen-2d", json.dumps({"prompt": "ab"}).encode())[0], 400)
            code, body = self._post("/task/gen-2d?aspect=4:3", json.dumps({"prompt": "a red apple"}).encode())
            self.assertEqual(code, 400)
            self.assertIn("aspect", body["error"])
            self.assertEqual(self._post("/task/gen-2d?seed=x", json.dumps({"prompt": "a red apple"}).encode())[0], 400)
            self.assertEqual(self._post("/task/gen-2d", json.dumps({"prompt": "a red apple"}).encode(), token="TEST_PLACEHOLDER_WRONG")[0], 401)

    def test_gen_image_on_worker_then_cache_hit(self) -> None:
        worker_mesh.configure(self.url, TOKEN)
        calls: list[tuple[str, dict]] = []

        def fake_gen(raw: bytes, params: dict) -> tuple[bytes, str]:
            calls.append((json.loads(raw)["prompt"], params))
            self.gws._STATE["model"] = "SDXL-Turbo"
            return _png(1024, 576), "image/png"

        tl.load_project("pipe1", create=True)
        with mock.patch.dict(self.gws.TASKS, {"gen-2d": fake_gen}), \
                mock.patch.object(worker_mesh, "space_gen_2d", side_effect=AssertionError("space used while worker ready")):
            first = tl.gen_image("pipe1", "  a red   apple on a table ", aspect="16:9", seed=5)
            self.assertEqual(first["where"], "worker")
            self.assertEqual((first["width"], first["height"]), (1024, 576))
            self.assertEqual(first["source_model"], "SDXL-Turbo")
            self.assertEqual(first["cache"], "stored")
            second = tl.gen_image("pipe1", "a red apple on a table", aspect="16:9", seed=5)
            self.assertEqual(second["cache"], "hit")
            tl.gen_image("pipe1", "a red apple on a table", aspect="16:9", seed=6)
        self.assertEqual([c[0] for c in calls], ["a red apple on a table"] * 2)
        self.assertEqual(calls[0][1], {"aspect": "16:9", "seed": "5", "steps": "4"})
        self.assertEqual(len(tl.load_project("pipe1")["media"]), 3)


class _Resp:
    def __init__(self, body: bytes = b"", lines: list[bytes] | None = None) -> None:
        self._body = body
        self._lines = lines or []

    def __enter__(self) -> "_Resp":
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def read(self, n: int = -1) -> bytes:
        return self._body

    def __iter__(self):
        return iter(self._lines)


def _sse(*msgs: dict) -> list[bytes]:
    out = []
    for m in msgs:
        out += [f"data: {json.dumps(m)}\n".encode(), b"\n"]
    return out


class SpaceFallbackTests(_Sandbox):
    CONFIG = json.dumps({"dependencies": [{"id": 0, "api_name": "load_example"}, {"id": 2, "api_name": "infer"}]}).encode()

    def _fake(self, stream: list[bytes], image_url: str | None = None, config: bytes | None = None):
        seen: list[str] = []
        joined: list[dict] = []
        self.auth_seen: dict[str, str | None] = {}

        def urlopen(req, timeout=None):
            url = req if isinstance(req, str) else req.full_url
            seen.append(url)
            self.auth_seen[url.split("?")[0].rsplit("/", 1)[-1]] = None if isinstance(req, str) else req.get_header("Authorization")
            if url.endswith("/config"):
                return _Resp(config or self.CONFIG)
            if url.endswith("/gradio_api/queue/join"):
                joined.append(json.loads(req.data))
                return _Resp(json.dumps({"event_id": "ev1"}).encode())
            if "/gradio_api/queue/data?session_hash=" in url:
                return _Resp(lines=stream)
            if image_url and url == image_url:
                return _Resp(_png(1024, 576))
            raise AssertionError(f"unexpected request {url}")

        return urlopen, seen, joined

    def test_success_uses_infer_fn_index_and_downloads_from_space_host(self) -> None:
        img = f"https://{worker_mesh.SPACE_HOST}/gradio_api/file=/tmp/gradio/x/image.webp"
        stream = _sse({"msg": "estimation", "rank": 0}, {"msg": "process_starts", "event_id": "ev1"},
                      {"msg": "process_completed", "event_id": "ev1", "success": True,
                       "output": {"data": [{"path": "/tmp/x.webp", "url": img}, 7]}})
        urlopen, seen, joined = self._fake(stream, img)
        with mock.patch("urllib.request.urlopen", urlopen):
            data = worker_mesh.space_gen_2d("a red apple", 1024, 576, 7)
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(joined[0]["fn_index"], 2)
        self.assertEqual(joined[0]["data"], ["a red apple", 7, False, 1024, 576, 4])
        self.assertEqual(seen[-1], img)

    def test_quota_message_is_passed_through_as_soft_refuse(self) -> None:
        import os

        os.environ.pop(worker_mesh.SPACE_TOKEN_FLAG, None)
        stream = _sse({"msg": "process_completed", "event_id": "ev1", "success": False,
                       "output": {"error": "You have exceeded your ZeroGPU quota (105s requested vs. 72s left)."}})
        urlopen, _, _ = self._fake(stream)
        with mock.patch("urllib.request.urlopen", urlopen), self.assertRaises(worker_mesh.SoftRefuse) as ctx:
            worker_mesh.space_gen_2d("a red apple", 1024, 576, 7)
        self.assertEqual(ctx.exception.code, "SPACE_REFUSED")
        self.assertIn("ZeroGPU quota", str(ctx.exception))
        self.assertIn("DUP_SPACE_USE_HF_TOKEN=1", str(ctx.exception))

    def test_hf_token_goes_only_to_queue_calls_and_only_with_opt_in(self) -> None:
        import os

        img = f"https://{worker_mesh.SPACE_HOST}/gradio_api/file=/tmp/x.webp"
        stream = _sse({"msg": "process_completed", "event_id": "ev1", "success": True, "output": {"data": [{"url": img}, 1]}})
        os.environ.pop(worker_mesh.SPACE_TOKEN_FLAG, None)
        os.environ["HF_TOKEN"] = TOKEN
        urlopen, _, _ = self._fake(stream, img)
        with mock.patch("urllib.request.urlopen", urlopen):
            worker_mesh.space_gen_2d("a red apple", 1024, 576, 1)
        self.assertTrue(all(v is None for v in self.auth_seen.values()), self.auth_seen)
        os.environ[worker_mesh.SPACE_TOKEN_FLAG] = "1"
        urlopen, _, _ = self._fake(stream, img)
        with mock.patch("urllib.request.urlopen", urlopen):
            worker_mesh.space_gen_2d("a red apple", 1024, 576, 1)
        self.assertEqual(self.auth_seen["join"], f"Bearer {TOKEN}")
        self.assertEqual(self.auth_seen["data"], f"Bearer {TOKEN}")
        self.assertIsNone(self.auth_seen["config"])
        self.assertIsNone(self.auth_seen["x.webp"])

    def test_egress_guard_binds_hf_token_to_space_only_with_opt_in(self) -> None:
        import secret_guard

        self.assertEqual(secret_guard.HF_SPACE_TOKEN_HOST, worker_mesh.SPACE_HOST)
        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(secret_guard, "APPROVALS_FILE", Path(td) / "a.json"), \
                mock.patch.object(secret_guard, "_approval_mac_key", lambda create: b"\x11" * 32), \
                mock.patch.object(secret_guard, "_APPROVAL_RENEWER", None), \
                mock.patch.dict("os.environ", {"HF_TOKEN": TOKEN, secret_guard.HF_SPACE_TOKEN_FLAG: ""}):
            def req(host: str) -> urllib.request.Request:
                return urllib.request.Request(f"https://{host}/gradio_api/queue/join", data=b"{}", method="POST",
                                              headers={"Authorization": f"Bearer {TOKEN}"})

            with self.assertRaises(secret_guard.SecretLeakError) as ctx:
                secret_guard.inspect_outbound_request(req(worker_mesh.SPACE_HOST))
            self.assertNotIsInstance(ctx.exception, secret_guard.EgressApprovalRequired)
            with mock.patch.dict("os.environ", {secret_guard.HF_SPACE_TOKEN_FLAG: "1"}):
                with self.assertRaises(secret_guard.EgressApprovalRequired):
                    secret_guard.inspect_outbound_request(req(worker_mesh.SPACE_HOST))
                with self.assertRaises(secret_guard.SecretLeakError) as ctx:
                    secret_guard.inspect_outbound_request(req("someone-else.hf.space"))
                self.assertNotIsInstance(ctx.exception, secret_guard.EgressApprovalRequired)

    def test_foreign_image_host_is_not_downloaded(self) -> None:
        stream = _sse({"msg": "process_completed", "event_id": "ev1", "success": True,
                       "output": {"data": [{"url": "https://evil.example.com/x.png"}, 7]}})
        urlopen, seen, _ = self._fake(stream)
        with mock.patch("urllib.request.urlopen", urlopen), self.assertRaises(worker_mesh.SoftRefuse) as ctx:
            worker_mesh.space_gen_2d("a red apple", 1024, 576, 7)
        self.assertIn("чужой сайт", str(ctx.exception))
        self.assertFalse(any("evil.example.com" in u for u in seen))

    def test_changed_space_and_broken_stream_refuse(self) -> None:
        urlopen, _, _ = self._fake([], config=json.dumps({"dependencies": [{"id": 0, "api_name": "other"}]}).encode())
        with mock.patch("urllib.request.urlopen", urlopen), self.assertRaises(worker_mesh.SoftRefuse) as ctx:
            worker_mesh.space_gen_2d("a red apple", 1024, 576, 7)
        self.assertEqual(ctx.exception.code, "SPACE_CHANGED")
        urlopen, _, _ = self._fake(_sse({"msg": "estimation"}))
        with mock.patch("urllib.request.urlopen", urlopen), self.assertRaises(worker_mesh.SoftRefuse) as ctx:
            worker_mesh.space_gen_2d("a red apple", 1024, 576, 7)
        self.assertIn("оборвался", str(ctx.exception))

    def test_gen_image_falls_back_to_space_and_local_mode_refuses_offline(self) -> None:
        tl.load_project("pipe2", create=True)
        with mock.patch.object(worker_mesh, "space_gen_2d", return_value=_png(1024, 576)) as space:
            e = tl.gen_image("pipe2", "a red apple", aspect="16:9", seed=1)
            self.assertEqual(e["where"], "space")
            self.assertEqual(e["source_model"], worker_mesh.SPACE_MODEL)
            self.assertIn("не подключён", e["route_note"])
            space.assert_called_once_with("a red apple", 1024, 576, 1)
            with self.assertRaises(tl.TimelineError):
                tl.gen_image("pipe2", "a red apple", route="worker")
        power_mode.set_mode("local")
        with mock.patch.object(worker_mesh, "space_gen_2d", side_effect=AssertionError("network in local mode")), \
                mock.patch.object(worker_mesh, "probe_ready", side_effect=AssertionError("probed in local mode")):
            with self.assertRaises(tl.TimelineError) as ctx:
                tl.gen_image("pipe2", "a red apple")
        self.assertIn("Локально", str(ctx.exception))
        for bad in ({"prompt": "ab"}, {"prompt": "a red apple", "aspect": "4:3"}):
            with self.assertRaises(tl.TimelineError):
                tl.gen_image("pipe2", **bad)


class GraphTests(_Sandbox):
    def test_topological_order_and_cycle_refusal(self) -> None:
        g = {"schema": studio_graph.SCHEMA, "nodes": [
            {"id": "out", "type": "timeline", "in": ["wide", "voice"]},
            {"id": "wide", "type": "outpaint", "in": ["photo"]},
            {"id": "photo", "type": "input", "params": {"media": "$1"}},
            {"id": "voice", "type": "tts", "params": {"text": "$text"}},
        ]}
        order = studio_graph.topo_order(g)
        self.assertLess(order.index("photo"), order.index("wide"))
        self.assertEqual(order[-1], "out")
        cyc = {"schema": studio_graph.SCHEMA, "nodes": [
            {"id": "a", "type": "upscale", "in": ["b"]}, {"id": "b", "type": "upscale", "in": ["a"]}]}
        with self.assertRaises(studio_graph.GraphError) as ctx:
            studio_graph.topo_order(cyc)
        self.assertIn("цикл", str(ctx.exception))
        with self.assertRaises(studio_graph.GraphError):
            studio_graph.topo_order({"schema": studio_graph.SCHEMA, "nodes": [{"id": "a", "type": "upscale", "in": ["zz"]}]})

    def test_text_to_picture_graph_end_to_end(self) -> None:
        graph = studio_graph.default_workflows()["text-to-picture"]
        tl.load_project("pipe3", create=True)
        with self.assertRaises(studio_graph.GraphError):
            studio_graph.plan("pipe3", graph, text="")
        with mock.patch.object(worker_mesh, "space_gen_2d", return_value=_png(1024, 576)):
            res = studio_graph.run_graph("pipe3", graph, text="neon city skyline at night")
        self.assertEqual(res["order"], ["pic", "out"])
        self.assertEqual(res["outputs"]["pic"]["kind"], "image")
        self.assertEqual(res["outputs"]["pic"]["where"], "space")
        self.assertEqual([(p["kind"], p["dur"]) for p in res["place"]], [("video", 4.0)])
        power_mode.set_mode("local")
        with self.assertRaises(studio_graph.GraphError) as ctx:
            studio_graph.plan("pipe3", graph, text="neon city")
        self.assertIn("Локально", str(ctx.exception))

    def test_cinema_gen_video_is_refused_before_the_worker(self) -> None:
        tl.load_project("pipe3", create=True)
        media = tl.import_media_bytes("pipe3", "a.png", _png())
        graph = {"schema": studio_graph.SCHEMA, "nodes": [
            {"id": "photo", "type": "input", "params": {"media": media["id"]}},
            {"id": "vid", "type": "gen-video", "in": ["photo"], "params": {"profile": "cinema"}},
            {"id": "out", "type": "timeline", "in": ["vid"]},
        ]}
        with mock.patch.object(worker_mesh, "choose", side_effect=AssertionError("cinema must not probe the worker")):
            with self.assertRaises(studio_graph.GraphError) as ctx:
                studio_graph.plan("pipe3", graph)
        self.assertIn("кино отменено до счёта", str(ctx.exception))

    def test_shipped_workflows_are_valid(self) -> None:
        names = {w["id"] for w in studio_graph.list_workflows()}
        self.assertTrue({"default-photo-to-3d", "photo-widescreen", "text-to-picture"} <= names)
        for name in names:
            studio_graph.topo_order(studio_graph.load_workflow(name))
        self.assertIn("gen-2d", {n["type"] for n in studio_graph.node_schema()})


def _ffmpeg() -> str | None:
    try:
        return tl._bin("ffmpeg")
    except Exception:
        return shutil.which("ffmpeg")


@unittest.skipUnless(_ffmpeg(), "ffmpeg not available")
class MasterLoudnessTests(unittest.TestCase):
    def _clip(self, path: Path, audio: str) -> None:
        subprocess.run([_ffmpeg(), "-y", "-hide_banner", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=320x180:r=30",
                        "-f", "lavfi", "-i", audio, "-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                        "-shortest", str(path)], check=True, capture_output=True, timeout=120)

    def _lufs(self, path: Path) -> float:
        run = subprocess.run([_ffmpeg(), "-hide_banner", "-nostats", "-i", str(path), "-vn", "-af", "loudnorm=print_format=json",
                              "-f", "null", "-"], capture_output=True, text=True, timeout=120)
        return float(json.loads(re.search(r"\{\s*\"input_i\"[\s\S]*?\}", run.stderr).group(0))["input_i"])

    def test_tone_is_mastered_to_minus_16_and_silence_refused(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            loud = Path(td) / "loud.mp4"
            self._clip(loud, "sine=frequency=440:sample_rate=48000")
            before = self._lufs(loud)
            res = tl.master_loudness(loud)
            after = self._lufs(loud)
            self.assertAlmostEqual(res["input_lufs"], before, delta=0.5)
            self.assertAlmostEqual(after, tl.MASTER_LUFS, delta=1.0)
            quiet = Path(td) / "quiet.mp4"
            self._clip(quiet, "anullsrc=r=48000:cl=stereo")
            with self.assertRaises(tl.TimelineError) as ctx:
                tl.master_loudness(quiet)
            self.assertIn("тишина", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
