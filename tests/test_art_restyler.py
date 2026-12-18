"""Unit tests for scripts/art_restyler.py — presets, offline-only, mocked network."""
from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "art_restyler.py"


def _load_mod():
    scripts = str(ROOT / "scripts")
    if scripts not in sys.path:
        sys.path.insert(0, scripts)
    # Module calls install_egress_guard() at import — stub to keep unit tests hermetic.
    if "art_restyler" in sys.modules:
        return sys.modules["art_restyler"]
    spec = importlib.util.spec_from_file_location("art_restyler", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    with mock.patch("secret_guard.install_egress_guard", lambda: None):
        spec.loader.exec_module(mod)
    sys.modules["art_restyler"] = mod
    return mod


class ArtRestylerPresetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load_mod()

    def test_presets_contain_director_cut_keywords(self) -> None:
        presets = self.mod.STYLE_PRESETS
        self.assertIn("cyber_clockwork", presets)
        self.assertIn("crystal_lotus", presets)
        self.assertIn("neon_nexus", presets)
        self.assertIn("dashboard_neon", presets)
        self.assertIn("product_card_wow", presets)
        self.assertIn("ui_glass", presets)
        self.assertIn("dark_saas", presets)
        self.assertIn("clockwork", presets["cyber_clockwork"].lower())
        self.assertIn("lotus", presets["crystal_lotus"].lower())
        self.assertIn("chrome", presets["neon_nexus"].lower())
        self.assertIn("cage", presets["neon_nexus"].lower())
        self.assertIn("dashboard", presets["dashboard_neon"].lower())

    def test_resolve_prompt_preset_and_custom(self) -> None:
        m = self.mod
        base = m.resolve_prompt(style="neon_nexus", prompt=None)
        self.assertIn("chrome", base.lower())
        mixed = m.resolve_prompt(style="crystal_lotus", prompt="extra rim light")
        self.assertIn("lotus", mixed.lower())
        self.assertIn("extra rim light", mixed)
        custom = m.resolve_prompt(style=None, prompt="only custom")
        self.assertEqual(custom, "only custom")
        with self.assertRaises(m.ArtRestylerError):
            m.resolve_prompt(style="not_a_preset", prompt=None)
        with self.assertRaises(m.ArtRestylerError):
            m.resolve_prompt(style=None, prompt=None)

    def test_pollinations_url_encodes_prompt(self) -> None:
        url = self.mod.pollinations_url("chrome & neon", width=1920, height=1080, seed=42)
        self.assertTrue(url.startswith("https://image.pollinations.ai/prompt/"))
        self.assertIn("width=1920", url)
        self.assertIn("height=1080", url)
        self.assertIn("seed=42", url)
        self.assertIn("nologo=true", url)
        self.assertIn("model=flux", url)
        self.assertIn("chrome", url)


class ArtRestylerOfflineAndProviderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load_mod()

    def test_offline_only_refuses_pollinations(self) -> None:
        m = self.mod
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "art.png"
            with self.assertRaises(m.ArtRestylerError) as ctx:
                m.run_image(
                    provider="pollinations",
                    style="cyber_clockwork",
                    prompt=None,
                    input_image=None,
                    out=out,
                    slug="t",
                    space=None,
                    offline_only=True,
                    width=64,
                    height=64,
                    seed=1,
                )
            self.assertIn("offline-only", str(ctx.exception).lower())

    def test_offline_only_refuses_hf_space(self) -> None:
        m = self.mod
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "art.png"
            with self.assertRaises(m.ArtRestylerError) as ctx:
                m.run_image(
                    provider="hf_space",
                    style="neon_nexus",
                    prompt=None,
                    input_image=None,
                    out=out,
                    slug="t",
                    space="owner/space",
                    offline_only=True,
                    width=64,
                    height=64,
                    seed=1,
                )
            self.assertIn("offline-only", str(ctx.exception).lower())

    def test_offline_only_refuses_video(self) -> None:
        m = self.mod
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "a.png"
            img.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 32)
            out = Path(tmp) / "c.mp4"
            with self.assertRaises(m.ArtRestylerError) as ctx:
                m.run_video(
                    provider="hf_space",
                    input_image=img,
                    out=out,
                    space="owner/space",
                    prompt=None,
                    offline_only=True,
                )
            blob = str(ctx.exception).lower()
            self.assertIn("offline-only", blob)
            self.assertIn("broll_cinematic", blob)

    def test_pollinations_mocked_download(self) -> None:
        m = self.mod
        payload = b"\x89PNG" + (b"X" * (m.MIN_IMAGE_BYTES + 10))
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "art_nexus.png"

            class _Resp:
                def read(self):
                    return payload

                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

            with mock.patch("urllib.request.urlopen", return_value=_Resp()):
                path = m.run_image(
                    provider="pollinations",
                    style="crystal_lotus",
                    prompt=None,
                    input_image=None,
                    out=out,
                    slug="nexus",
                    space=None,
                    offline_only=False,
                    width=128,
                    height=128,
                    seed=7,
                )
            self.assertTrue(path.is_file())
            self.assertGreaterEqual(path.stat().st_size, m.MIN_IMAGE_BYTES)

    def test_pollinations_rejects_tiny_payload(self) -> None:
        m = self.mod
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "tiny.png"

            class _Resp:
                def read(self):
                    return b"tiny"

                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

            with mock.patch("urllib.request.urlopen", return_value=_Resp()):
                with mock.patch.object(m.time, "sleep", lambda *_a, **_k: None):
                    with self.assertRaises(m.ArtRestylerError) as ctx:
                        m.restyle_pollinations("test", out, width=64, height=64, seed=1)
            self.assertIn("download failed", str(ctx.exception).lower())

    def test_hf_space_missing_gradio_client_fail_closed(self) -> None:
        m = self.mod
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "hf.png"
            real_import = __import__

            def fake_import(name, *args, **kwargs):
                if name == "gradio_client" or name.startswith("gradio_client."):
                    raise ImportError("no gradio_client in test")
                return real_import(name, *args, **kwargs)

            with mock.patch("builtins.__import__", side_effect=fake_import):
                with self.assertRaises(m.ArtRestylerError) as ctx:
                    m.restyle_hf_space_image(
                        prompt="test",
                        out=out,
                        space="owner/demo",
                        input_image=None,
                    )
            self.assertIn("gradio_client", str(ctx.exception).lower())

    def test_cli_offline_pollinations_exit_code(self) -> None:
        import subprocess

        proc = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--mode",
                "image",
                "--style",
                "cyber_clockwork",
                "--provider",
                "pollinations",
                "--offline-only",
                "--out",
                str(ROOT / "out" / "_art_restyler_should_not_exist.png"),
            ],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 2)
        blob = (proc.stdout or "") + (proc.stderr or "")
        self.assertIn("FAIL", blob)
        self.assertIn("offline-only", blob.lower())


class ArtRestylerPathAllowlistTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mod = _load_mod()

    def test_slugify_safe(self) -> None:
        m = self.mod
        self.assertEqual(m.slugify(""), "art")
        self.assertEqual(m.slugify("nexus"), "nexus")
        self.assertNotIn("..", m.slugify("../x"))
        self.assertNotIn("/", m.slugify("a/b"))
        self.assertNotIn("\\", m.slugify("a\\b"))
        self.assertTrue(m.slugify("...").isalnum() or m.slugify("...") == "art")

    def test_resolve_path_read_allowlist(self) -> None:
        m = self.mod
        ok = m.resolve_path("public/uploads/art_x.png", purpose="read")
        self.assertIsNotNone(ok)
        self.assertTrue(str(ok).replace("\\", "/").endswith("public/uploads/art_x.png"))
        with self.assertRaises(m.ArtRestylerError) as ctx:
            m.resolve_path("src/types.ts", purpose="read")
        self.assertIn("refused", str(ctx.exception).lower())
        with self.assertRaises(m.ArtRestylerError):
            m.resolve_path(str(Path.cwd() / "nope.png"), purpose="read")

    def test_resolve_path_write_refuses_models3d_and_src(self) -> None:
        m = self.mod
        with self.assertRaises(m.ArtRestylerError) as ctx:
            m.resolve_path("public/models3d/evil.png", purpose="write")
        self.assertIn("refused", str(ctx.exception).lower())
        with self.assertRaises(m.ArtRestylerError):
            m.resolve_path("scripts/console_server.py", purpose="write")
        out_ok = m.resolve_path("out/_art_restyler_probe.png", purpose="write")
        self.assertIsNotNone(out_ok)

    def test_resolve_path_traversal_collapsed(self) -> None:
        m = self.mod
        with self.assertRaises(m.ArtRestylerError):
            m.resolve_path("public/uploads/../../scripts/secret_guard.py", purpose="read")

    def test_validate_hf_space_and_dims(self) -> None:
        m = self.mod
        self.assertEqual(m.validate_hf_space("Owner/My-Space_1"), "Owner/My-Space_1")
        with self.assertRaises(m.ArtRestylerError):
            m.validate_hf_space("http://evil.example/x")
        with self.assertRaises(m.ArtRestylerError):
            m.validate_hf_space("../etc/passwd")
        self.assertEqual(m.clamp_image_dims(64, 64), (64, 64))
        with self.assertRaises(m.ArtRestylerError):
            m.clamp_image_dims(8, 1080)
        with self.assertRaises(m.ArtRestylerError):
            m.clamp_image_dims(1920, 99999)


if __name__ == "__main__":
    unittest.main()
