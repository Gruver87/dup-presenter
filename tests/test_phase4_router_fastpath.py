"""Phase 4 tests: 80/20 Previs-First 1080p Router + Hybrid FFmpeg/Remotion SHA-256 Cached Fast-Path."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
import wave
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cinema_router  # noqa: E402
import ffmpeg_cinema_assembler as asm  # noqa: E402
from media_qa import _find_video_qa_ffmpeg  # noqa: E402


def _make_moving_clip(path: Path, *, color_bg: str, color_box: str, duration: float = 2.0, seed: int = 0) -> Path:
    """Create a real non-frozen, non-black synthetic test clip via FFmpeg."""
    ffmpeg = _find_video_qa_ffmpeg()
    x_expr = f"mod(t*90+{seed*40}, 480)"
    y_expr = f"120+40*sin(t*3+{seed})"
    vf = (
        f"drawbox=x='{x_expr}':y='{y_expr}':w=120:h=90:color={color_box}:t=fill,"
        f"drawbox=x=40:y=40:w=80:h=50:color=white@0.4:t=fill"
    )
    cmd = [
        ffmpeg,
        "-y",
        "-hide_banner",
        "-f", "lavfi",
        "-i", f"color=c={color_bg}:s=640x360:r=30:d={duration:.2f}",
        "-vf", vf,
        "-c:v", "libx264",
        "-pix_fmt", "yuv420p",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        raise RuntimeError(f"clip synthesis failed: {proc.stderr[-300:]}")
    return path


def _make_test_wav(path: Path, *, duration: float = 4.0, sr: int = 48000) -> Path:
    t = np.linspace(0.0, duration, int(duration * sr), endpoint=False, dtype=np.float32)
    # Continuous modulated broadcast-safe bed (no long silence, no clipping)
    sig = 0.22 * np.sin(2.0 * np.pi * 220.0 * t) + 0.12 * np.sin(2.0 * np.pi * 440.0 * t)
    stereo = np.column_stack([sig, sig])
    pcm = (np.clip(stereo, -0.95, 0.95) * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def _make_transparent_hud_plate(path: Path, *, width: int = 640, height: int = 360) -> Path:
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, height - 60, width - 20, height - 16], fill=(10, 20, 32, 180), outline=(56, 189, 248, 255), width=2)
    img.save(path, format="PNG")
    return path


class TestPhase4RouterPrevisAndGuards(unittest.TestCase):
    def test_previs_then_hero_80_20_enforces_approved_shots_and_budget(self) -> None:
        shots = [
            {"id": "s1", "duration_sec": 5},
            {"id": "s2", "duration_sec": 5},
            {"id": "s3", "duration_sec": 5, "end_image_path": "end.png"},
            {"id": "s4", "duration_sec": 5},
        ]
        # 1. Previs plans all 4 shots at 720p cheap tier
        previs = cinema_router.plan_previs_then_hero(shots, tier="previs", provider="fal", max_budget_credits=100)
        self.assertTrue(previs["ok"])
        self.assertEqual(previs["planned_count"], 4)
        self.assertEqual(previs["shots"][0]["resolution"], "1280x720")
        self.assertEqual(previs["total_credits"], 4 * 5 * 4)  # 80 credits

        # 2. Hero without approved_shot_ids MUST fail closed
        with self.assertRaises(cinema_router.CinemaRouterError):
            cinema_router.plan_previs_then_hero(shots, tier="hero", provider="fal")

        # 3. Hero with surviving 2 shots upgrades ONLY those 2 to native 1080p
        hero = cinema_router.plan_previs_then_hero(
            shots,
            tier="hero",
            approved_shot_ids=["s1", "s3"],
            provider="fal",
            max_budget_credits=120,
        )
        self.assertEqual(hero["planned_count"], 2)
        self.assertEqual(hero["skipped_count"], 2)
        self.assertEqual([s["id"] for s in hero["shots"]], ["s1", "s3"])
        self.assertEqual(hero["shots"][0]["resolution"], "1920x1080")
        self.assertTrue(hero["shots"][1]["first_last_frame"])
        self.assertEqual(hero["total_credits"], 2 * 5 * 10)  # 100 credits

        # 4. Budget overrun fails closed
        with self.assertRaises(cinema_router.CinemaRouterError):
            cinema_router.plan_previs_then_hero(
                shots, tier="hero", approved_shot_ids=["s1", "s3"], provider="fal", max_budget_credits=50
            )

        # 5. Runway refused for native 1080p hero tier
        with self.assertRaises(cinema_router.CinemaRouterError):
            cinema_router.plan_previs_then_hero(
                shots, tier="hero", approved_shot_ids=["s1"], provider="runway"
            )

    def test_local_cpu_blender_guard_allows_still_sting_guide_and_blocks_long_cycles(self) -> None:
        self.assertTrue(cinema_router.validate_local_blender_job(role="hero_still", frames=1, engine="CYCLES")["ok"])
        self.assertTrue(cinema_router.validate_local_blender_job(role="logo_sting", frames=45, engine="CYCLES")["ok"])
        self.assertTrue(
            cinema_router.validate_local_blender_job(role="camera_guide", frames=180, engine="BLENDER_WORKBENCH")["ok"]
        )
        # Long CPU Cycles camera_guide or logo_sting refused fail-closed
        with self.assertRaises(cinema_router.CinemaRouterError):
            cinema_router.validate_local_blender_job(role="camera_guide", frames=180, engine="CYCLES")
        with self.assertRaises(cinema_router.CinemaRouterError):
            cinema_router.validate_local_blender_job(role="logo_sting", frames=150, engine="CYCLES")
        with self.assertRaises(cinema_router.CinemaRouterError):
            cinema_router.validate_local_blender_job(role="full_cinema_film", frames=300, engine="CYCLES")

    def test_fal_and_luma_adapters_fail_closed_without_keys_and_route_with_mock_transport(self) -> None:
        with TemporaryDirectory() as td:
            img1 = Path(td) / "start.png"
            img2 = Path(td) / "end.png"
            Image.new("RGB", (64, 64), (20, 40, 80)).save(img1)
            Image.new("RGB", (64, 64), (80, 40, 20)).save(img2)
            out_mp4 = Path(td) / "out.mp4"

            with mock.patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(cinema_router.CinemaRouterError):
                    cinema_router.route_generate(
                        "fal", "video", prompt="orbital camera", out_path=out_mp4, image_path=img1
                    )
                with self.assertRaises(cinema_router.CinemaRouterError):
                    cinema_router.route_generate(
                        "luma", "video", prompt="orbital camera", out_path=out_mp4, image_path=img1
                    )

            # With FAL_KEY set + mocked queue transport, First-Last Frame payload is sent and budget tracked
            def fake_http(method: str, url: str, *, headers: dict, payload: dict | None = None, timeout: float = 30.0) -> dict:
                if method == "POST":
                    self.assertIn("end_image_url", payload or {})
                    self.assertNotIn("tail_image_url", payload or {})
                    self.assertIn("wan/v2.7/image-to-video", url)
                    return {
                        "status_url": "https://queue.fal.run/fal-ai/wan/v2.7/image-to-video/requests/r1/status",
                        "response_url": "https://queue.fal.run/fal-ai/wan/v2.7/image-to-video/requests/r1",
                    }
                if url.endswith("/status"):
                    return {"status": "COMPLETED"}
                return {"video": {"url": "https://v3.fal.media/files/test_out.mp4"}}

            def fake_download(url: str, dst: Path) -> Path:
                dst.write_bytes(b"fake-mp4-bytes")
                return dst

            with mock.patch.dict(os.environ, {"FAL_KEY": "fal-test-key-1234567890"}, clear=False), \
                 mock.patch.object(cinema_router, "_http_json", side_effect=fake_http), \
                 mock.patch.object(cinema_router, "_download_file", side_effect=fake_download), \
                 mock.patch.object(cinema_router, "_with_budget", side_effect=lambda cost, meta, fn: fn()), \
                 mock.patch.object(cinema_router, "is_verified_live", return_value=True):
                res = cinema_router.route_generate(
                    "fal",
                    "video",
                    prompt="slow dolly in observatory",
                    out_path=out_mp4,
                    image_path=img1,
                    end_image_path=img2,
                    duration=5,
                    ratio="1920:1080",
                    tier="hero",
                )
                self.assertTrue(res["ok"])
                self.assertEqual(res["provider"], "fal")
                self.assertTrue(res["first_last_frame"])
                self.assertTrue(out_mp4.is_file())

            # Unverified fal FLF schema must refuse end_image_path (honest gate).
            with mock.patch.dict(os.environ, {"FAL_KEY": "fal-test-key-1234567890"}, clear=False), \
                 mock.patch.object(cinema_router, "is_verified_live", return_value=False):
                with self.assertRaises(cinema_router.CinemaRouterError) as ctx:
                    cinema_router.route_generate(
                        "fal",
                        "video",
                        prompt="slow dolly in observatory",
                        out_path=out_mp4,
                        image_path=img1,
                        end_image_path=img2,
                        duration=5,
                        ratio="1920:1080",
                        tier="hero",
                    )
                self.assertIn("unverified_schema", str(ctx.exception))


class TestPhase4FFmpegCinemaAssemblerCache(unittest.TestCase):
    def test_sha256_per_shot_cache_hits_unchanged_shots_and_passes_media_qa(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            cache_dir = root / "shot_cache"
            c1 = _make_moving_clip(root / "shot1.mp4", color_bg="#18263a", color_box="#38bdf8", duration=1.6, seed=1)
            c2 = _make_moving_clip(root / "shot2.mp4", color_bg="#2b1e16", color_box="#f59e0b", duration=1.6, seed=2)
            c3 = _make_moving_clip(root / "shot3.mp4", color_bg="#142922", color_box="#34d399", duration=1.6, seed=3)
            c3_alt = _make_moving_clip(root / "shot3_alt.mp4", color_bg="#2c162c", color_box="#e879f9", duration=1.6, seed=4)
            wav = _make_test_wav(root / "mix.wav", duration=4.0)
            hud = _make_transparent_hud_plate(root / "hud.png", width=640, height=360)

            shots_v1 = [
                {"id": "s1", "src": str(c1), "start_sec": 0.0, "duration_sec": 1.2},
                {"id": "s2", "src": str(c2), "start_sec": 0.0, "duration_sec": 1.2},
                {"id": "s3", "src": str(c3), "start_sec": 0.0, "duration_sec": 1.2},
            ]

            # Build 1: cold cache -> 3 misses, 0 hits, hard-cut stream-copy concat + -16 LUFS + full media_qa PASS
            out1 = root / "film_v1.mp4"
            rep1 = asm.assemble_cinema_film(
                shots_v1,
                out_path=out1,
                width=640,
                height=360,
                fps=30,
                lut="dup_obsidian_cyan",
                match_shots=False,
                grain_strength=1.0,
                audio_path=wav,
                normalize_lufs=-16.0,
                cache_dir=cache_dir,
                run_qa=True,
            )
            self.assertTrue(rep1["ok"])
            self.assertEqual(rep1["mode"], "concat_copy")
            self.assertEqual(rep1["cache_misses"], 3)
            self.assertEqual(rep1["cache_hits"], 0)
            self.assertTrue(out1.is_file())
            self.assertTrue(rep1["qa"]["ok"], f"QA failed: {rep1['qa']}")
            self.assertTrue(rep1["qa"]["mix_defects"]["ok"], f"Audio QC failed: {rep1['qa']['mix_defects']}")

            # Build 2: edit ONLY shot 3 + composite transparent Remotion HUD overlay plate
            # Shots 1 & 2 MUST hit SHA-256 cache (cache_hits == 2, cache_misses == 1)!
            shots_v2 = [
                shots_v1[0],
                shots_v1[1],
                {"id": "s3", "src": str(c3_alt), "start_sec": 0.0, "duration_sec": 1.2},
            ]
            out2 = root / "film_v2_hud.mp4"
            rep2 = asm.assemble_cinema_film(
                shots_v2,
                out_path=out2,
                width=640,
                height=360,
                fps=30,
                lut="dup_obsidian_cyan",
                match_shots=False,
                grain_strength=1.0,
                overlay_plate=hud,
                audio_path=wav,
                normalize_lufs=-16.0,
                cache_dir=cache_dir,
                run_qa=True,
            )
            self.assertTrue(rep2["ok"])
            self.assertEqual(rep2["mode"], "filtergraph_composite")
            self.assertEqual(rep2["cache_hits"], 2)
            self.assertEqual(rep2["cache_misses"], 1)
            self.assertTrue(out2.is_file())
            self.assertTrue(rep2["qa"]["ok"], f"Overlay QA failed: {rep2['qa']}")

    def test_cli_four_shot_edit_one_hits_three_cached_segments_with_shot_matching_on(self) -> None:
        """S2: real CLI path, Stage-1 shot matching ON (the production default).

        Editing one of N=4 shots must re-encode exactly 1 segment; the other 3 must be SHA-256 cache hits.
        """
        import json as _json
        import subprocess as _sp

        with TemporaryDirectory() as td:
            root = Path(td)
            clips = [
                _make_moving_clip(root / f"c{i}.mp4", color_bg=bg, color_box=box, duration=1.6, seed=10 + i)
                for i, (bg, box) in enumerate(
                    [("#18263a", "#38bdf8"), ("#2b1e16", "#f59e0b"), ("#142922", "#34d399"), ("#2c162c", "#e879f9")]
                )
            ]
            alt4 = _make_moving_clip(root / "c4_alt.mp4", color_bg="#3a3a18", color_box="#facc15", duration=1.6, seed=99)
            cache = root / "cache"
            script = ROOT / "scripts" / "ffmpeg_cinema_assembler.py"

            def run(shots: list[dict], out: Path) -> dict:
                manifest = root / f"m_{out.stem}.json"
                manifest.write_text(
                    _json.dumps({"shots": shots, "width": 640, "height": 360, "fps": 30, "lut": None,
                                 "match_shots": True, "grain_strength": 1.0}),
                    encoding="utf-8",
                )
                proc = _sp.run(
                    [sys.executable, str(script), "--manifest", str(manifest), "--out", str(out),
                     "--cache-dir", str(cache), "--no-qa"],
                    capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr[-800:])
                return _json.loads(proc.stdout[proc.stdout.index("{"):])

            shots = [
                {"id": f"s{i+1}", "src": str(c), "start_sec": 0.0, "duration_sec": 1.2}
                for i, c in enumerate(clips)
            ]
            r1 = run(shots, root / "film1.mp4")
            self.assertEqual((r1["cache_hits"], r1["cache_misses"]), (0, 4))

            edited = list(shots)
            edited[3] = {"id": "s4", "src": str(alt4), "start_sec": 0.0, "duration_sec": 1.2}
            r2 = run(edited, root / "film2.mp4")
            self.assertEqual((r2["cache_hits"], r2["cache_misses"]), (3, 1))
            self.assertTrue((root / "film2.mp4").is_file())

    def test_previs_tier_selects_720p_draft_model_and_hero_selects_1080p(self) -> None:
        """S2: tier must reach the provider request (previously previs silently sent the hero model)."""
        with TemporaryDirectory() as td:
            img = Path(td) / "start.png"
            Image.new("RGB", (64, 64), (20, 40, 80)).save(img)
            seen: list[dict] = []

            def fake_http(method, url, *, headers, payload=None, timeout=30.0):
                if method == "POST":
                    seen.append({"url": url, "payload": payload or {}})
                    return {"status_url": "https://queue.fal.run/x/status", "response_url": "https://queue.fal.run/x"}
                if url.endswith("/status"):
                    return {"status": "COMPLETED"}
                return {"video": {"url": "https://v3.fal.media/f.mp4"}}

            def fake_download(url, dst):
                dst.write_bytes(b"x")
                return dst

            with mock.patch.dict(os.environ, {"FAL_KEY": "fal-test-key-1234567890"}), \
                 mock.patch.object(cinema_router, "_http_json", side_effect=fake_http), \
                 mock.patch.object(cinema_router, "_download_file", side_effect=fake_download), \
                 mock.patch.object(cinema_router, "_with_budget", side_effect=lambda c, m, fn: fn()):
                cinema_router.route_generate("fal", "video", prompt="p", out_path=Path(td) / "a.mp4",
                                             image_path=img, duration=5, tier="previs")
                cinema_router.route_generate("fal", "video", prompt="p", out_path=Path(td) / "b.mp4",
                                             image_path=img, duration=5, tier="hero")
            previs_url, hero_url = seen[0]["url"], seen[1]["url"]
            # wan-i2v retired on fal; previs uses Wan 2.7 I2V (same family as hero, resolution differs).
            self.assertIn("wan/v2.7/image-to-video", previs_url)
            self.assertIn("image-to-video", hero_url)
            self.assertEqual(seen[0]["payload"]["resolution"], "720p")
            self.assertEqual(seen[1]["payload"]["resolution"], "1080p")

    def test_silent_audio_fails_closed_no_single_pass_loudnorm_fallback(self) -> None:
        """S1: a silent mix must abort the build, never fall back to an unmeasured single-pass loudnorm."""
        with TemporaryDirectory() as td:
            root = Path(td)
            c1 = _make_moving_clip(root / "a.mp4", color_bg="#18263a", color_box="#38bdf8", duration=1.6, seed=7)
            silent = root / "silent.wav"
            with wave.open(str(silent), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(48000)
                wf.writeframes(b"\x00\x00\x00\x00" * 48000 * 3)
            out_mp4 = root / "silent_out.mp4"
            with self.assertRaises(asm.CinemaAssemblerError):
                asm.assemble_cinema_film(
                    [{"id": "s1", "src": str(c1), "start_sec": 0.0, "duration_sec": 1.2}],
                    out_path=out_mp4,
                    width=640,
                    height=360,
                    fps=30,
                    lut=None,
                    match_shots=False,
                    audio_path=silent,
                    normalize_lufs=-16.0,
                    cache_dir=root / "cache",
                    run_qa=False,
                )
            self.assertFalse(out_mp4.exists())

    def test_xfade_act_break_with_stage1_shot_matching(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            cache_dir = root / "shot_cache"
            c1 = _make_moving_clip(root / "dark.mp4", color_bg="#141c2b", color_box="#38bdf8", duration=1.8, seed=5)
            c2 = _make_moving_clip(root / "bright.mp4", color_bg="#6c7d96", color_box="#f59e0b", duration=1.8, seed=6)
            out_mp4 = root / "xfade_matched.mp4"
            rep = asm.assemble_cinema_film(
                [
                    {"id": "act1", "src": str(c1), "start_sec": 0.0, "duration_sec": 1.4},
                    {"id": "act2", "src": str(c2), "start_sec": 0.0, "duration_sec": 1.4, "transition": "fadeblack", "transition_sec": 0.3},
                ],
                out_path=out_mp4,
                width=640,
                height=360,
                fps=30,
                lut="dup_kodak_2383",
                match_shots=True,
                grain_strength=1.0,
                cache_dir=cache_dir,
                run_qa=True,
            )
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["mode"], "filtergraph_composite")
            self.assertTrue(rep["qa"]["ok"], f"xfade video-only QA failed: {rep['qa']}")
            self.assertEqual(rep["qa"]["color_space"], "bt709")


if __name__ == "__main__":
    unittest.main()
