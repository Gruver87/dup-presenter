"""Quality gate for MCP tool schemas and annotations in scripts/mcp_server.py."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import mcp_server  # noqa: E402


class McpSchemaQualityTests(unittest.TestCase):
    def test_expected_tool_count_and_unique_names(self) -> None:
        names = [t["name"] for t in mcp_server.TOOLS]
        self.assertEqual(len(names), 30)
        self.assertEqual(len(names), len(set(names)))

    def test_every_tool_has_description_and_annotations(self) -> None:
        required_hints = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")
        for tool in mcp_server.TOOLS:
            name = tool["name"]
            self.assertTrue(str(tool.get("description", "")).strip(), f"{name}: missing description")
            ann = tool.get("annotations")
            self.assertIsInstance(ann, dict, f"{name}: missing annotations")
            self.assertTrue(str(ann.get("title", "")).strip(), f"{name}: missing annotations.title")
            for hint in required_hints:
                self.assertIsInstance(ann.get(hint), bool, f"{name}: annotations.{hint} must be bool")

    def test_update_slide_null_removal_is_annotated_destructive(self) -> None:
        """Regression (Glama 1/5 behaviour): update_slide can delete fields when write=true, so it is not non-destructive."""
        tool = next(t for t in mcp_server.TOOLS if t["name"] == "update_slide")
        self.assertIn("null value removes that field", tool["description"])
        self.assertIs(tool["annotations"]["destructiveHint"], True)

    def test_every_input_property_has_description(self) -> None:
        for tool in mcp_server.TOOLS:
            name = tool["name"]
            schema = tool["inputSchema"]
            self.assertIs(schema.get("additionalProperties"), False, f"{name}: additionalProperties must be False")
            for prop_name, prop_schema in (schema.get("properties") or {}).items():
                desc = str(prop_schema.get("description", "")).strip()
                self.assertTrue(desc, f"{name}.{prop_name}: missing description")


if __name__ == "__main__":
    unittest.main()
