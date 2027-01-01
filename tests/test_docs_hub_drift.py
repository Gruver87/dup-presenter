"""Docs hub / beginner corridor / tool-count drift gates."""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import mcp_server as m  # noqa: E402

REQUIRED_HUB_DOCS = (
    "docs/README.md",
    "docs/GETTING_STARTED.md",
    "docs/GETTING_STARTED.ru.md",
    "docs/ONE_CLICK.md",
    "docs/TROUBLESHOOTING.md",
    "docs/GLOSSARY.md",
    "docs/MCP_TOOL_MAP.md",
    "docs/HELP_GALLERY.md",
    "docs/HELP_GALLERY_THUMBS.md",
    "docs/COOKBOOK.md",
    "docs/NLE_PREVIEW.md",
    "docs/FOR_RECRUITERS.md",
    "docs/FOR_COMPANIES.md",
    "docs/guides/AGENT_VIDEO_FACTORY.md",
    "docs/guides/CINEMA_ONESHOT.md",
    "docs/guides/MEDIA_CATALOG.md",
    "docs/guides/WARP_AUDIO.md",
    "docs/DOCS_DISCIPLINE.md",
    "llms.txt",
    "scripts/first_run.ps1",
    "docker-compose.yml",
    ".cursor/rules/docs-discipline.mdc",
)


class TestDocsHubDrift(unittest.TestCase):
    def test_required_docs_exist(self) -> None:
        missing = [rel for rel in REQUIRED_HUB_DOCS if not (ROOT / rel).is_file()]
        self.assertEqual(missing, [], msg=f"missing docs: {missing}")

    def test_tool_count_matches_mcp(self) -> None:
        n = len(m.TOOLS)
        self.assertEqual(n, 49)
        for rel in (
            "README.md",
            "README.ru.md",
            "docs/README.md",
            "docs/MCP_TOOL_MAP.md",
            "llms.txt",
            "skills/dup-presenter/SKILL.md",
            ".github/REPO_PROFILE.md",
        ):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertRegex(
                text,
                re.compile(rf"\b{n}\b"),
                msg=f"{rel} must mention tool count {n}",
            )
            self.assertNotIn("34-tool", text)
            self.assertNotIn("Tools (34)", text)
            self.assertNotIn("Инструменты (34)", text)
            self.assertNotIn("34 tools", text.lower().replace("v0.1.34", ""))  # avoid false positive on versions

    def test_docs_hub_links_resolve(self) -> None:
        hub = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
        # markdown links to docs/* or ../ files that should exist
        for match in re.finditer(r"\[([^\]]+)\]\(([^)]+)\)", hub):
            href = match.group(2).split("#", 1)[0].strip()
            if not href or href.startswith(("http://", "https://", "mailto:")):
                continue
            target = (ROOT / "docs" / href).resolve()
            self.assertTrue(target.is_file(), msg=f"docs/README.md broken link: {href} -> {target}")

    def test_llms_txt_points_at_hub(self) -> None:
        text = (ROOT / "llms.txt").read_text(encoding="utf-8")
        self.assertIn("docs/README.md", text)
        self.assertIn("docs/MCP_TOOL_MAP.md", text)
        self.assertIn("docs/GETTING_STARTED.md", text)
        version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
        self.assertIn(f"Tag: v{version}", text)
        hub = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
        self.assertIn(f"software tag **v{version}**", hub)
        profile = (ROOT / ".github" / "REPO_PROFILE.md").read_text(encoding="utf-8")
        self.assertIn(f"`v{version}`", profile)
        self.assertIn(f"`dup-presenter=={version}`", profile)

    def test_getting_started_names_demo_deck(self) -> None:
        for rel in ("docs/GETTING_STARTED.md", "docs/GETTING_STARTED.ru.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("studio-universal-demo-v2", text)
            self.assertIn("first_run.ps1", text)


if __name__ == "__main__":
    unittest.main()
