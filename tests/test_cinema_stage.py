"""Wave 5A tests: 3D Cinema Stage Studio (`cinema_stage`), starter GLBs, actor catalog,
multi-voice lip-sync synthesis, OTIO export, Console API, and MCP surface.
"""

from __future__ import annotations

import base64
import http.client
import json
import struct
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
for p in (str(ROOT), str(SCRIPTS)):
    if p not in sys.path:
        sys.path.insert(0, p)

import actor_catalog  # noqa: E402
import build_deck  # noqa: E402
from deck_constants import ALLOWED_TYPES  # noqa: E402
import export_otio  # noqa: E402
import mcp_server  # noqa: E402
import starter_actors  # noqa: E402
from console_server import ConsoleHandler  # noqa: E402


def _make_minimal_glb(gltf_obj: dict, bin_payload: bytes = b"\x00" * 16) -> bytes:
    """Pack a tiny valid glTF 2.0 binary buffer for capability classification tests."""
    jb = json.dumps(gltf_obj, separators=(",", ":")).encode("utf-8")
    jb += b" " * ((4 - len(jb) % 4) % 4)
    bp = bin_payload + b"\x00" * ((4 - len(bin_payload) % 4) % 4)
    body = struct.pack("<I4s", len(jb), b"JSON") + jb + struct.pack("<I4s", len(bp), b"BIN\x00") + bp
    return struct.pack("<4sII", b"glTF", 2, 12 + len(body)) + body


def _wrap_stage_slide(stage_cfg: dict, *, lang: str = "en") -> dict:
    return {
        "slug": "cinema-stage-unit",
        "lang": lang,
        "theme": "quantum_ledger",
        "aspect": "16:9",
        "slides": [
            {
                "id": "cs1",
                "type": "cinema_stage",
                "title": "Cinema Stage Unit",
                "cinema_stage": stage_cfg,
            }
        ],
    }


def _valid_stage_cfg() -> dict:
    return {
        "stage": "neon-studio-stage",
        "lighting": "neon_studio",
        "actors": [
            {"id": "nova-host", "slot": "left", "voice": "af_bella", "label": "Nova"},
            {"id": "atlas-cohost", "slot": "right", "voice": "am_michael", "label": "Atlas"},
        ],
        "turns": [
            {"actor": "nova-host", "camera": "wide", "emotion": "happy", "text": "Hello from the 3D stage."},
            {"actor": "atlas-cohost", "camera": "closeup", "emotion": "serious", "text": "Deterministic rendering is live."},
        ],
    }


class TestStarterActorsAndCatalog(unittest.TestCase):
    def test_starter_glb_generation_is_byte_deterministic_and_full_rig_morph(self) -> None:
        nova_a = starter_actors.STARTER_SPECS["nova-host"]["builder"]()
        nova_b = starter_actors.STARTER_SPECS["nova-host"]["builder"]()
        self.assertEqual(nova_a, nova_b)

        info_nova = actor_catalog.inspect_glb_bytes(nova_a)
        self.assertEqual(info_nova["tier"], "full_rig_morph")
        self.assertGreaterEqual(info_nova["skin_count"], 1)
        self.assertGreaterEqual(info_nova["joint_count"], 2)
        self.assertIn("rigged", info_nova["capabilities"])
        self.assertIn("morph_mouth", info_nova["capabilities"])
        self.assertIn("morph_visemes", info_nova["capabilities"])
        self.assertIn("morph_smile", info_nova["capabilities"])
        self.assertIn("morph_brows", info_nova["capabilities"])
        self.assertEqual(info_nova["animations"], ["Idle", "Talk"])
        self.assertEqual(
            info_nova["morph_targets"],
            ["jawOpen", "mouthFunnel", "mouthSmile", "eyeBlink", "browInnerUp", "browDown"],
        )

        atlas_raw = starter_actors.STARTER_SPECS["atlas-cohost"]["builder"]()
        info_atlas = actor_catalog.inspect_glb_bytes(atlas_raw)
        self.assertEqual(info_atlas["tier"], "full_rig_morph")

        stage_raw = starter_actors.STARTER_SPECS["neon-studio-stage"]["builder"]()
        info_stage = actor_catalog.inspect_glb_bytes(stage_raw)
        self.assertEqual(info_stage["tier"], "static_actor")
        self.assertGreaterEqual(info_stage["mesh_count"], 1)

    def test_inspect_glb_bytes_tier_classification_and_fail_closed(self) -> None:
        static_glb = _make_minimal_glb({"asset": {"version": "2.0"}, "meshes": [{"name": "Cube", "primitives": [{}]}]})
        self.assertEqual(actor_catalog.inspect_glb_bytes(static_glb)["tier"], "static_actor")

        rigged_glb = _make_minimal_glb({
            "asset": {"version": "2.0"},
            "meshes": [{"name": "Body", "primitives": [{}]}],
            "skins": [{"joints": [0, 1]}],
            "animations": [{"name": "Wave"}],
        })
        rig_info = actor_catalog.inspect_glb_bytes(rigged_glb)
        self.assertEqual(rig_info["tier"], "rigged")
        self.assertEqual(rig_info["animations"], ["Wave"])

        morph_glb = _make_minimal_glb({
            "asset": {"version": "2.0"},
            "meshes": [{"name": "Head", "primitives": [{"targets": [{"POSITION": 0}]}], "extras": {"targetNames": ["jawOpen"]}}],
        })
        self.assertEqual(actor_catalog.inspect_glb_bytes(morph_glb)["tier"], "morph_actor")

        # Fail-closed rejections
        for bad in (b"", b"NOTGLB1234567890", b"glTF" + struct.pack("<II", 1, 12), b"glTF" + struct.pack("<II", 2, 99999)):
            with self.assertRaises(actor_catalog.ActorCatalogError):
                actor_catalog.inspect_glb_bytes(bad)

    def test_import_and_promote_in_isolated_temp_workspace(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            tpub = troot / "public"
            tactors = tpub / "actors"
            tstages = tpub / "stages"
            tmodels = tpub / "models3d"
            tcat = troot / "config" / "actor_catalog.json"
            tmodels.mkdir(parents=True)

            sample_glb = starter_actors.STARTER_SPECS["nova-host"]["builder"]()
            (tmodels / "hero.glb").write_bytes(sample_glb)

            with (
                mock.patch.object(actor_catalog, "PUBLIC_DIR", tpub),
                mock.patch.object(actor_catalog, "ACTORS_DIR", tactors),
                mock.patch.object(actor_catalog, "STAGES_DIR", tstages),
                mock.patch.object(actor_catalog, "MODELS3D_DIR", tmodels),
                mock.patch.object(actor_catalog, "CATALOG_PATH", tcat),
            ):
                imported = actor_catalog.import_glb_to_catalog(
                    sample_glb,
                    kind="actor",
                    item_id="custom-host",
                    label="Custom Host",
                    catalog_path=tcat,
                )
                self.assertEqual(imported["id"], "custom-host")
                self.assertEqual(imported["tier"], "full_rig_morph")
                self.assertTrue((tpub / imported["file"]).is_file())

                promoted = actor_catalog.promote_studio_model(
                    "models3d/hero.glb", kind="stage", label="Hero Stage", catalog_path=tcat
                )
                self.assertEqual(promoted["id"], "hero")
                self.assertEqual(promoted["file"], "stages/hero.glb")
                self.assertTrue((tpub / promoted["file"]).is_file())

                # Path traversal must fail closed
                with self.assertRaises(actor_catalog.ActorCatalogError):
                    actor_catalog.promote_studio_model("../secrets.glb", kind="actor", catalog_path=tcat)

                # Non-GLB file must fail closed
                (tmodels / "not_glb.txt").write_text("hello", encoding="utf-8")
                with self.assertRaises(actor_catalog.ActorCatalogError):
                    actor_catalog.promote_studio_model("models3d/not_glb.txt", kind="actor", catalog_path=tcat)

    def test_compute_lip_envelope_deterministic_bounds_and_delay(self) -> None:
        sr = 24000
        # 0.5s silence + 0.5s loud 300 Hz sine wave
        t = np.linspace(0.0, 0.5, sr // 2, endpoint=False, dtype=np.float32)
        wave = np.concatenate([np.zeros(sr // 2, dtype=np.float32), 0.35 * np.sin(2.0 * np.pi * 300.0 * t)])
        env = actor_catalog.compute_lip_envelope(wave, sr, fps=30, voice_delay_sec=0.5)
        # 0.5s delay (15 frames) + 1.0s audio (30 frames) = 45 frames
        self.assertEqual(len(env), 45)
        self.assertTrue(all(0.0 <= v <= 1.0 for v in env))
        self.assertEqual(max(env[:28]), 0.0)
        self.assertGreater(max(env[32:]), 0.7)


class TestCinemaStageValidationAndSynthesis(unittest.TestCase):
    def test_allowed_types_and_demo_deck_validates(self) -> None:
        self.assertIn("cinema_stage", ALLOWED_TYPES)
        self.assertIn("universe_inside_3d", ALLOWED_TYPES)
        self.assertEqual(len(ALLOWED_TYPES), 30)
        demo_path = ROOT / "decks" / "cinema-stage-demo.json"
        self.assertTrue(demo_path.is_file())
        deck = json.loads(demo_path.read_text(encoding="utf-8"))
        build_deck.validate_deck(deck, check_assets=True)

    def test_fail_closed_schema_rejections(self) -> None:
        base = _valid_stage_cfg()
        build_deck.validate_deck(_wrap_stage_slide(base), check_assets=True)

        bad_cases = [
            # 0 actors
            dict(base, actors=[]),
            # 4 actors (> max 3)
            dict(base, actors=[
                {"id": "nova-host", "slot": "left"},
                {"id": "atlas-cohost", "slot": "center"},
                {"id": "nova-host", "slot": "right"},
                {"id": "atlas-cohost", "slot": "left"},
            ]),
            # Duplicate slot
            dict(base, actors=[
                {"id": "nova-host", "slot": "left"},
                {"id": "atlas-cohost", "slot": "left"},
            ]),
            # Unknown actor id
            dict(base, actors=[{"id": "nonexistent-actor", "slot": "center"}], turns=[{"actor": "nonexistent-actor", "text": "Hi"}]),
            # Unknown stage id
            dict(base, stage="nonexistent-stage"),
            # Bad lighting preset
            dict(base, lighting="sunshine_disco"),
            # Empty turns
            dict(base, turns=[]),
            # Bad camera mode
            dict(base, turns=[{"actor": "nova-host", "camera": "drone_orbit", "text": "Hi"}]),
            # Bad emotion
            dict(base, turns=[{"actor": "nova-host", "emotion": "furious", "text": "Hi"}]),
            # Turn speaker not in actors[]
            dict(base, turns=[{"actor": "ghost", "text": "Who am I?"}]),
        ]
        for cfg in bad_cases:
            with self.assertRaises(build_deck.DeckValidationError, msg=f"Should reject {cfg!r}"):
                build_deck.validate_deck(_wrap_stage_slide(cfg), check_assets=True)

    def test_privacy_lock_offline_only_refuses_cloud_actor_voice(self) -> None:
        deck = _wrap_stage_slide(
            {
                "stage": "neon-studio-stage",
                "lighting": "studio_3point",
                "actors": [{"id": "nova-host", "slot": "center", "voice": "openai:nova"}],
                "turns": [{"actor": "nova-host", "text": "Hello from the 3D stage."}],
            },
            lang="en",
        )
        with self.assertRaises(build_deck.DeckValidationError):
            build_deck.synthesize_deck(deck, offline_only=True)

    def test_multi_voice_synthesis_produces_turns_lip_envelope_and_cache_hit(self) -> None:
        deck = _wrap_stage_slide(_valid_stage_cfg())
        calls: list[tuple[str, str]] = []

        class _FakeSynther:
            def __init__(self, rate: str, **_kwargs) -> None:
                self.rate = rate

            def synth_with_timings(self, speaker: str, text: str) -> tuple[np.ndarray, list[dict]]:
                calls.append((speaker, text))
                n = build_deck.SR  # 1.0s
                t = np.linspace(0.0, 1.0, n, endpoint=False, dtype=np.float32)
                wav = (0.28 * np.sin(2.0 * np.pi * (240.0 if speaker == "af_bella" else 170.0) * t)).astype(np.float32)
                return wav, []

            def close(self) -> None:
                pass

        with tempfile.TemporaryDirectory() as tmp:
            troot = Path(tmp)
            voice_dir = troot / "public" / "voice"
            voice_dir.mkdir(parents=True)
            cache_dir = troot / "tts_cache"
            cache_dir.mkdir(parents=True)
            out_dir = troot / "out"
            out_dir.mkdir(parents=True)
            gen_path = troot / "deck_resolved.json"

            with (
                mock.patch.object(build_deck, "ROOT", troot),
                mock.patch.object(build_deck, "VOICE_DIR", voice_dir),
                mock.patch.object(build_deck, "RESOLVED_JSON", gen_path),
                mock.patch.object(build_deck, "VoiceSynth", _FakeSynther),
                mock.patch.object(build_deck, "_word_events_for_clip", return_value=[]),
            ):
                resolved_1 = build_deck._synthesize_deck_with(
                    build_deck.prepare_deck(deck, check_assets=True),
                    "af_bella",
                    "am_michael",
                    voice_used="af_bella",
                    use_tts_cache=True,
                    tts_cache_dir=cache_dir,
                )
                self.assertEqual([c[0] for c in calls], ["af_bella", "am_michael"])
                cs_1 = resolved_1["slides"][0]["cinema_stage"]
                self.assertEqual(len(cs_1["resolved_turns"]), 2)
                self.assertEqual(cs_1["resolved_turns"][0]["actor"], "nova-host")
                self.assertEqual(cs_1["resolved_turns"][1]["actor"], "atlas-cohost")
                self.assertGreater(cs_1["resolved_turns"][1]["start_sec"], cs_1["resolved_turns"][0]["end_sec"])
                self.assertGreater(len(cs_1["lip_envelope"]), 50)
                self.assertGreater(max(cs_1["lip_envelope"]), 0.5)

                # Second call must hit TTS cache (0 new synth calls) and preserve resolved_turns + lip_envelope
                calls.clear()
                resolved_2 = build_deck._synthesize_deck_with(
                    build_deck.prepare_deck(deck, check_assets=True),
                    "af_bella",
                    "am_michael",
                    voice_used="af_bella",
                    use_tts_cache=True,
                    tts_cache_dir=cache_dir,
                )
                self.assertEqual(calls, [])
                cs_2 = resolved_2["slides"][0]["cinema_stage"]
                self.assertEqual(cs_2["resolved_turns"], cs_1["resolved_turns"])
                self.assertEqual(cs_2["lip_envelope"], cs_1["lip_envelope"])


class TestCinemaStageOtioConsoleAndMcp(unittest.TestCase):
    def test_otio_export_supports_cinema_stage(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_otio = Path(tmp) / "cinema-stage-demo.otio"
            summary = export_otio.export_otio(ROOT / "decks" / "cinema-stage-demo.json", out_path=out_otio)
            self.assertTrue(out_otio.is_file())
            # cinema-stage-demo: cinema_stage + timeline + outro_3d
            self.assertEqual(summary["video_clips"], 3)
            self.assertEqual(summary["markers"], 3)
            otio_doc = json.loads(out_otio.read_text(encoding="utf-8"))
            self.assertEqual(otio_doc["tracks"]["markers"][0]["color"], "MAGENTA")

    def test_mcp_resource_and_list_actors_tool(self) -> None:
        mcp_server._SESSION["protocol"] = "2025-11-25"
        res_list = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "resources/list", "params": {}})
        uris = [r["uri"] for r in res_list["result"]["resources"]]
        self.assertIn(mcp_server.RESOURCE_ACTORS, uris)

        res_read = mcp_server.handle_rpc(
            {"jsonrpc": "2.0", "id": 2, "method": "resources/read", "params": {"uri": mcp_server.RESOURCE_ACTORS}}
        )
        payload = json.loads(res_read["result"]["contents"][0]["text"])
        self.assertGreaterEqual(len(payload["actors"]), 2)
        self.assertGreaterEqual(len(payload["stages"]), 1)

        tool_resp = mcp_server.handle_rpc(
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "list_actors", "arguments": {}}}
        )
        self.assertFalse(tool_resp["result"].get("isError"))
        sc = tool_resp["result"]["structuredContent"]
        self.assertGreaterEqual(sc["actors_count"], 2)
        self.assertGreaterEqual(sc["stages_count"], 1)
        actor_ids = {a["id"] for a in sc["actors"]}
        self.assertTrue({"nova-host", "atlas-cohost"}.issubset(actor_ids))

    def test_console_http_actor_catalog_and_glb_routes(self) -> None:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), ConsoleHandler)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
            conn.request("GET", "/api/actors/catalog")
            r = conn.getresponse()
            body = json.loads(r.read().decode("utf-8"))
            self.assertEqual(r.status, 200)
            self.assertTrue(body["ok"])
            self.assertGreaterEqual(len(body["actors"]), 2)
            self.assertGreaterEqual(len(body["stages"]), 1)

            conn.request("GET", "/public/actors/nova-host.glb")
            r2 = conn.getresponse()
            raw = r2.read()
            self.assertEqual(r2.status, 200)
            self.assertEqual(raw[:4], b"glTF")

            # Invalid base64 / non-GLB import must fail closed with 400
            bad_payload = json.dumps({"filename": "evil.glb", "kind": "actor", "data_b64": base64.b64encode(b"not-a-glb").decode()})
            conn.request("POST", "/api/actors/import-glb", body=bad_payload, headers={"Content-Type": "application/json"})
            r3 = conn.getresponse()
            r3.read()
            self.assertEqual(r3.status, 400)
            conn.close()
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == "__main__":
    unittest.main()
