"""MCP studio_* tools: 07 montage studio health, photo → 3D (GPU worker only) and recipes."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT / "scripts"), str(ROOT / "tests")):
    if p not in sys.path:
        sys.path.insert(0, p)

import mcp_server  # noqa: E402
import power_mode  # noqa: E402
import studio_recipes  # noqa: E402
import timeline_studio as tl  # noqa: E402
import worker_mesh  # noqa: E402
from test_timeline_studio import _png_bytes  # noqa: E402

TOKEN = "TEST_PLACEHOLDER_NOT_A_KEY_0123456789"


def _call(name: str, args: dict) -> dict:
    resp = mcp_server.handle_rpc({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
    return resp["result"]


class McpStudioToolsTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        base = Path(self._tmp.name)
        self._prev = mcp_server._PROFILE
        mcp_server._PROFILE = "full"
        self._patches = [
            mock.patch.object(tl, "TL_ROOT", base / "tl"),
            mock.patch.object(tl, "OUT_DIR", base / "out"),
            mock.patch.object(tl.result_cache, "CACHE_ROOT", base / "cache"),
            mock.patch.object(worker_mesh, "CONFIG_FILE", base / "studio_workers.json"),
            mock.patch.object(power_mode, "STATE_FILE", base / "power.json"),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        mcp_server._PROFILE = self._prev
        self._tmp.cleanup()

    def test_full_profile_only(self) -> None:
        names = {"studio_health", "studio_image_to_3d", "studio_run_recipe"}
        self.assertTrue(names <= {t["name"] for t in mcp_server.TOOLS})
        self.assertFalse(names & mcp_server.CORE_TOOL_NAMES)

    def test_health_reports_disconnected_worker_without_token(self) -> None:
        with mock.patch.dict("os.environ", {worker_mesh.TOKEN_ENV: TOKEN}):
            res = _call("studio_health", {})
        self.assertFalse(res["isError"])
        text = res["content"][0]["text"]
        self.assertNotIn(TOKEN, text)
        data = json.loads(text)
        self.assertEqual(data["worker"]["state"], "DISCONNECTED")
        self.assertIn("quicksync", data["local"])
        self.assertEqual(data["recipes"], list(studio_recipes.RECIPES))
        self.assertIn("entries", data["cache"])

    def test_image_to_3d_refuses_in_local_mode(self) -> None:
        m = tl.import_media_bytes("m3d", "a.png", _png_bytes())
        power_mode.set_mode("local")
        res = _call("studio_image_to_3d", {"slug": "m3d", "media": m["id"]})
        self.assertTrue(res["isError"])
        self.assertEqual(len(tl.load_project("m3d")["media"]), 1)
        res = _call("studio_image_to_3d", {"slug": "m3d"})
        self.assertTrue(res["isError"])

    def test_recipe_vertical_short_applies_storyboard(self) -> None:
        a = tl.import_media_bytes("rv", "wide.png", _png_bytes(160, 90))
        res = _call("studio_run_recipe", {"slug": "rv", "recipe": "vertical_short", "media": [a["id"]], "text": "Это наш город"})
        self.assertFalse(res["isError"], res["content"][0]["text"])
        proj = tl.load_project("rv")
        self.assertEqual(proj["aspect"], "9:16")
        self.assertEqual([c["text"] for c in proj["storyboard"]], ["Это наш город"])
        self.assertNotEqual(proj["storyboard"][0]["media"], a["id"])

    def test_apply_plan_stacks_object_over_background(self) -> None:
        bg = tl.import_media_bytes("ap", "bg.png", _png_bytes(160, 90))
        obj = tl.import_media_bytes("ap", "obj.png", _png_bytes(160, 90))
        proj = tl.load_project("ap")
        proj["clips"] = [{"id": "c0", "track": "V1", "media": bg["id"], "start": 0, "dur": 2}]
        tl.save_project("ap", proj)
        plan = {"place": [
            {"kind": "video", "media": obj["id"], "at": 0.0, "dur": 4.0, "layer": 1, "kb_from": 1.0, "kb_to": 1.08},
            {"kind": "video", "media": bg["id"], "at": 0.0, "dur": 4.0, "layer": 0, "fit": "cover"},
            {"kind": "text", "text": "Подпись", "at": 0.0, "dur": 4.0},
        ]}
        out = studio_recipes.apply_plan("ap", plan)
        self.assertEqual(out["at"], 2.0)
        self.assertEqual(len(out["clips"]), 3)
        saved = tl.load_project("ap")
        order = [t["id"] for t in saved["tracks"]]
        by_media = {c.get("media") or "text": c for c in saved["clips"] if c["id"] in out["clips"]}
        self.assertLess(order.index(by_media[obj["id"]]["track"]), order.index(by_media[bg["id"]]["track"]))
        self.assertEqual(by_media[bg["id"]]["fit"], "cover")
        self.assertAlmostEqual(by_media[obj["id"]]["kb_to"], 1.08)
        self.assertEqual(by_media["text"]["text"], "Подпись")
        self.assertEqual(by_media["text"]["start"], 2.0)


if __name__ == "__main__":
    unittest.main()
