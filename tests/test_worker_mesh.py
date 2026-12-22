"""GPU worker contract: /health/ready, token, BUSY soft-refuse, local fallback, egress binding, notebook sync.

The real FastAPI worker (scripts/gpu_worker_server.py) runs on a loopback port. No CUDA here, so
WORKER_ALLOW_CPU stands in for "GPU present"; the GPU task body is replaced only where a test needs
a result file without downloading model weights.
"""

from __future__ import annotations

import io
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_colab_notebook  # noqa: E402
import power_mode  # noqa: E402
import secret_guard  # noqa: E402
import timeline_studio as tl  # noqa: E402
import worker_mesh  # noqa: E402

TOKEN = "TEST_PLACEHOLDER_NOT_A_KEY_0123456789"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _png() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (40, 30), (10, 200, 90)).save(buf, format="PNG")
    return buf.getvalue()


def _mp4_from_png(raw: bytes) -> bytes:
    import subprocess

    from merge_videos import find_bin

    with tempfile.TemporaryDirectory() as td:
        still = Path(td) / "still.png"
        clip = Path(td) / "clip.mp4"
        still.write_bytes(raw)
        subprocess.run(
            [find_bin("ffmpeg"), "-y", "-loop", "1", "-i", str(still), "-frames:v", "8",
             "-r", "8", "-pix_fmt", "yuv420p", str(clip)],
            check=True, capture_output=True,
        )
        return clip.read_bytes()


class _FakeCredstore:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get_secret(self, name: str) -> str | None:
        return self.data.get(name)

    def set_secret(self, name: str, value: str) -> None:
        self.data[name] = value

    def delete_secret(self, name: str) -> bool:
        return self.data.pop(name, None) is not None


class WorkerServerTests(unittest.TestCase):
    server: object
    port: int

    @classmethod
    def setUpClass(cls) -> None:
        import uvicorn

        import gpu_worker_server as gws

        cls.gws = gws
        cls._patch_token = mock.patch.object(gws, "TOKEN", TOKEN)
        cls._patch_token.start()
        cls.port = _free_port()
        cfg = uvicorn.Config(gws.app, host="127.0.0.1", port=cls.port, log_level="error")
        cls.server = uvicorn.Server(cfg)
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
        self._td = tempfile.TemporaryDirectory()
        base = Path(self._td.name)
        self.cred = _FakeCredstore()
        self._patches = [
            mock.patch.object(worker_mesh, "CONFIG_FILE", base / "studio_workers.json"),
            mock.patch.object(worker_mesh, "_credstore", lambda: self.cred),
            mock.patch.object(power_mode, "STATE_FILE", base / "power.json"),
            mock.patch.object(self.gws, "ALLOW_CPU", True),
            mock.patch.object(self.gws, "_tasks_available", lambda: {t: "ok" for t in self.gws.TASKS}),
            mock.patch.dict("os.environ", {}, clear=False),
        ]
        for p in self._patches:
            p.start()
        import os

        os.environ.pop(worker_mesh.URL_ENV, None)
        os.environ.pop(worker_mesh.TOKEN_ENV, None)
        self.url = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._td.cleanup()

    def test_ready_with_good_token(self) -> None:
        res = worker_mesh.configure(self.url, TOKEN)
        self.assertTrue(res["token_saved"])
        self.assertEqual(self.cred.data[worker_mesh.TOKEN_ENV], TOKEN)
        self.assertEqual(res["ready"]["state"], "READY")
        self.assertIn("upscale", res["ready"]["tasks"])
        self.assertNotIn(TOKEN, (worker_mesh.CONFIG_FILE).read_text(encoding="utf-8"))

    def test_wrong_token_is_unauthorized(self) -> None:
        worker_mesh.configure(self.url, "TEST_PLACEHOLDER_WRONG_TOKEN_XX")
        self.assertEqual(worker_mesh.probe_ready()["state"], "UNAUTHORIZED")

    def test_no_gpu_is_not_ready_and_auto_falls_back(self) -> None:
        worker_mesh.configure(self.url, TOKEN)
        with mock.patch.object(self.gws, "ALLOW_CPU", False):
            with mock.patch.object(self.gws, "_gpu_info", lambda: {"cuda": False, "reason": "нет CUDA"}):
                self.assertEqual(worker_mesh.probe_ready()["state"], "NOT_READY")
                pick = worker_mesh.choose("upscale", "auto")
                self.assertEqual(pick["where"], "local")
                self.assertIn("нет CUDA", pick["reason"])
                with self.assertRaises(worker_mesh.SoftRefuse):
                    worker_mesh.choose("upscale", "worker")

    def test_busy_gpu_is_soft_refused(self) -> None:
        worker_mesh.configure(self.url, TOKEN)
        self.gws._GPU_LOCK.acquire()
        try:
            self.assertEqual(worker_mesh.probe_ready()["state"], "BUSY")
            with self.assertRaises(worker_mesh.SoftRefuse) as ctx:
                worker_mesh.run_task("upscale", _png())
            self.assertEqual(ctx.exception.code, "BUSY")
        finally:
            self.gws._GPU_LOCK.release()

    def test_unreachable_worker_answers_within_budget(self) -> None:
        worker_mesh.configure(f"http://127.0.0.1:{_free_port()}", TOKEN)
        t0 = time.time()
        state = worker_mesh.probe_ready()["state"]
        self.assertEqual(state, "UNREACHABLE")
        self.assertLess(time.time() - t0, worker_mesh.READY_TIMEOUT + 1.5)
        self.assertEqual(worker_mesh.choose("remove-bg", "auto")["where"], "local")

    def test_local_mode_never_touches_worker(self) -> None:
        worker_mesh.configure(self.url, TOKEN)
        power_mode.set_mode("local")
        with mock.patch.object(worker_mesh, "probe_ready", side_effect=AssertionError("probed in local mode")):
            self.assertEqual(worker_mesh.choose("upscale", "auto")["where"], "local")
            with self.assertRaises(worker_mesh.SoftRefuse):
                worker_mesh.choose("image-to-3d", "worker")

    def test_disconnect_removes_token(self) -> None:
        worker_mesh.configure(self.url, TOKEN)
        self.assertTrue(worker_mesh.disconnect()["token_removed"])
        self.assertNotIn(worker_mesh.TOKEN_ENV, self.cred.data)
        self.assertEqual(worker_mesh.probe_ready()["state"], "DISCONNECTED")

    def test_fx_gpu_end_to_end_and_cache(self) -> None:
        worker_mesh.configure(self.url, TOKEN)
        base = Path(self._td.name)
        orig = (tl.TL_ROOT, tl.result_cache.CACHE_ROOT)
        tl.TL_ROOT, tl.result_cache.CACHE_ROOT = base / "timeline", base / "cache"
        calls: list[dict] = []

        def fake_remove_bg(raw: bytes, params: dict) -> tuple[bytes, str]:
            calls.append(params)
            return _png(), "image/png"

        try:
            with mock.patch.dict(self.gws.TASKS, {"remove-bg": fake_remove_bg}):
                m = tl.import_media_bytes("gpu1", "a.png", _png())
                first = tl.fx_gpu("gpu1", m["id"], "remove-bg", route="worker")
                self.assertEqual(first["where"], "worker")
                self.assertIn("воркер · без видеокарты (CPU)", first["fx_method"])
                self.assertEqual(first["cache"], "stored")
                second = tl.fx_gpu("gpu1", m["id"], "remove-bg", route="worker")
                self.assertEqual(second["cache"], "hit")
                self.assertEqual(len(calls), 1)
            with self.assertRaises(tl.TimelineError):
                worker_mesh.disconnect()
                tl.fx_gpu("gpu1", m["id"], "image-to-3d", route="auto")
        finally:
            tl.TL_ROOT, tl.result_cache.CACHE_ROOT = orig

    def test_animate_sends_ltx_params_and_labels_the_real_model(self) -> None:
        worker_mesh.configure(self.url, TOKEN)
        base = Path(self._td.name)
        orig = (tl.TL_ROOT, tl.result_cache.CACHE_ROOT)
        tl.TL_ROOT, tl.result_cache.CACHE_ROOT = base / "timeline", base / "cache"
        calls: list[dict] = []

        def fake_gen_video(raw: bytes, params: dict) -> tuple[bytes, str]:
            calls.append(params)
            self.gws._STATE["model"] = "LTX-Video"
            return _mp4_from_png(raw), "video/mp4"

        avail = {t: "ok" for t in worker_mesh.TASKS}
        try:
            m = tl.import_media_bytes("gpu2", "a.png", _png())
            with mock.patch.dict(self.gws.TASKS, {"gen-video": fake_gen_video}), \
                    mock.patch.object(self.gws, "_tasks_available", return_value=avail), \
                    mock.patch.object(tl, "_register_media", side_effect=lambda slug, dst, name, **kw: {"id": "v1", "name": name, "file": f"media/{dst.name}"}):
                out = tl.fx_gpu("gpu2", m["id"], "gen-video", route="worker",
                                params={"frames": 50, "prompt": "  slow   push in ", "motion": 200})
        finally:
            tl.TL_ROOT, tl.result_cache.CACHE_ROOT = orig
        self.assertEqual(calls, [{"frames": "49", "fps": "24", "profile": "draft", "prompt": "slow push in"}])
        self.assertIn("LTX-Video", out["fx_method"])
        self.assertRegex(out["fx_method"], r"LTX-Video · \d+\.\d с$")
        self.assertLessEqual(out["identity_mae"], 28)

    def test_cinema_profile_refuses_before_the_worker(self) -> None:
        base = Path(self._td.name)
        orig = tl.TL_ROOT
        tl.TL_ROOT = base / "timeline"
        try:
            m = tl.import_media_bytes("gpu3", "a.png", _png())
            with mock.patch.object(worker_mesh, "run_task", side_effect=AssertionError("cinema must not call the worker")), \
                    mock.patch.object(worker_mesh, "choose", side_effect=AssertionError("cinema must not probe the worker")):
                with self.assertRaises(tl.TimelineError) as ctx:
                    tl.fx_gpu("gpu3", m["id"], "gen-video", route="worker", params={"profile": "cinema"})
        finally:
            tl.TL_ROOT = orig
        self.assertIn("кино отменено до счёта", str(ctx.exception))
        self.assertIn("1920x1080", str(ctx.exception))

    def test_unreadable_gen_video_is_refused_and_deleted(self) -> None:
        worker_mesh.configure(self.url, TOKEN)
        base = Path(self._td.name)
        orig = (tl.TL_ROOT, tl.result_cache.CACHE_ROOT)
        tl.TL_ROOT, tl.result_cache.CACHE_ROOT = base / "timeline", base / "cache"
        avail = {t: "ok" for t in worker_mesh.TASKS}

        def fake_junk(raw: bytes, params: dict) -> tuple[bytes, str]:
            return b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64, "video/mp4"

        try:
            m = tl.import_media_bytes("gpu4", "a.png", _png())
            with mock.patch.dict(self.gws.TASKS, {"gen-video": fake_junk}), \
                    mock.patch.object(self.gws, "_tasks_available", return_value=avail):
                with self.assertRaises(tl.TimelineError) as ctx:
                    tl.fx_gpu("gpu4", m["id"], "gen-video", route="worker")
            leftover = list((tl.TL_ROOT / "gpu4" / "media").glob("*_ai_gpu_*.mp4"))
        finally:
            tl.TL_ROOT, tl.result_cache.CACHE_ROOT = orig
        self.assertIn("клип отклонён", str(ctx.exception))
        self.assertEqual(leftover, [])


class ValidationAndEgressTests(unittest.TestCase):
    def test_url_rules(self) -> None:
        self.assertEqual(worker_mesh.validate_url("https://abc-def.trycloudflare.com/"), "https://abc-def.trycloudflare.com")
        for bad in ("http://abc.trycloudflare.com", "https://1.2.3.4", "https://x.trycloudflare.com/task?a=1",
                    "https://user:pw@x.trycloudflare.com", "ftp://x.com", ""):
            with self.assertRaises(ValueError):
                worker_mesh.validate_url(bad)

    def test_token_only_goes_to_worker_host(self) -> None:
        import urllib.request

        with tempfile.TemporaryDirectory() as td, \
                mock.patch.object(secret_guard, "APPROVALS_FILE", Path(td) / "a.json"), \
                mock.patch.object(secret_guard, "_approval_mac_key", lambda create: b"\x11" * 32), \
                mock.patch.object(secret_guard, "_APPROVAL_RENEWER", None), \
                mock.patch.dict("os.environ", {"DUP_WORKER_URL": "https://abc.trycloudflare.com", "DUP_WORKER_TOKEN": TOKEN}):
            ok = urllib.request.Request("https://abc.trycloudflare.com/health/ready", headers={"Authorization": f"Bearer {TOKEN}"})
            with self.assertRaises(secret_guard.EgressApprovalRequired):
                secret_guard.inspect_outbound_request(ok)
            evil = urllib.request.Request("https://evil.trycloudflare.com/x", headers={"Authorization": f"Bearer {TOKEN}"})
            with self.assertRaises(secret_guard.SecretLeakError) as ctx:
                secret_guard.inspect_outbound_request(evil)
            self.assertNotIsInstance(ctx.exception, secret_guard.EgressApprovalRequired)

    def test_worker_requests_carry_user_agent(self) -> None:
        # Runpod proxy (Cloudflare 1010) answers HTTP 403 to urllib's default Python-urllib UA (live-verified).
        import urllib.request

        captured: list[urllib.request.Request] = []

        class _Resp:
            status = 200
            headers: dict[str, str] = {}

            def read(self, _n: int = -1) -> bytes:
                return b'{"status": "READY"}'

            def __enter__(self) -> "_Resp":
                return self

            def __exit__(self, *exc: object) -> None:
                return None

        def fake_urlopen(req: urllib.request.Request, timeout: float = 0) -> _Resp:
            captured.append(req)
            return _Resp()

        with mock.patch.dict("os.environ", {"DUP_WORKER_URL": "https://abc.proxy.runpod.net",
                                            "DUP_WORKER_TOKEN": TOKEN}), \
                mock.patch("urllib.request.urlopen", fake_urlopen):
            status, raw, _h = worker_mesh._request("GET", "/health/ready")
        self.assertEqual(status, 200)
        self.assertEqual(raw, b'{"status": "READY"}')
        self.assertEqual(captured[0].get_header("User-agent"), worker_mesh.USER_AGENT)
        self.assertEqual(captured[0].get_header("Authorization"), f"Bearer {TOKEN}")


class NotebookTests(unittest.TestCase):
    def test_notebook_embeds_current_server(self) -> None:
        nb = json.loads((ROOT / "scripts" / "colab_worker.ipynb").read_text(encoding="utf-8"))
        self.assertEqual(nb, json.loads(json.dumps(build_colab_notebook.build(), ensure_ascii=False)),
                         "colab_worker.ipynb устарел — запусти python scripts/build_colab_notebook.py")
        code = "".join(next(c for c in nb["cells"] if "".join(c["source"]).startswith("%%writefile"))["source"])
        self.assertIn("/health/ready", code)
        self.assertIn("hmac.compare_digest", code)


if __name__ == "__main__":
    unittest.main()
