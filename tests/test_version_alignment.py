"""One version across package.json, pyproject.toml, dup_presenter, MCP serverInfo, server.json, and CHANGELOG."""

from __future__ import annotations

import json
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in (str(ROOT), str(ROOT / "scripts")):
    if p not in sys.path:
        sys.path.insert(0, p)

import dup_presenter  # noqa: E402
import mcp_server  # noqa: E402


class TestVersionAlignment(unittest.TestCase):
    def _pkg_version(self) -> str:
        return str(json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"])

    def test_mcp_server_info_matches_package_json(self) -> None:
        self.assertEqual(mcp_server.SERVER_INFO["version"], self._pkg_version())

    def test_pyproject_and_package_init_match_package_json(self) -> None:
        ver = self._pkg_version()
        pyproj = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        self.assertEqual(pyproj["project"]["version"], ver)
        self.assertEqual(dup_presenter.__version__, ver)
        scripts = pyproj["project"]["scripts"]
        self.assertIn("dup-presenter-mcp", scripts)
        self.assertIn("dup-presenter-console", scripts)
        self.assertIn("dup-presenter", scripts)

    def test_server_json_registry_manifest_valid_and_aligned(self) -> None:
        ver = self._pkg_version()
        manifest = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["version"], ver)
        self.assertEqual(manifest["name"], "io.github.Gruver87/dup-presenter")
        self.assertEqual(manifest["repository"]["url"], "https://github.com/Gruver87/dup-presenter")
        self.assertLessEqual(len(manifest["description"]), 100)
        pkgs = manifest.get("packages") or []
        self.assertTrue(pkgs, "server.json must declare at least one package")
        pypi = next((p for p in pkgs if p.get("registryType") == "pypi"), None)
        self.assertIsNotNone(pypi)
        self.assertEqual(pypi["identifier"], "dup-presenter")
        self.assertEqual(pypi["version"], ver)
        self.assertEqual(pypi["transport"]["type"], "stdio")

    def test_changelog_names_the_target_release(self) -> None:
        """Unreleased work must name the release it will ship as (older 1.x sections are history)."""
        ver = self._pkg_version()
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"Target release: v{ver}", changelog)

    def test_citation_cff_matches_package_json(self) -> None:
        """CITATION.cff top-level and preferred-citation versions must stay aligned."""
        ver = self._pkg_version()
        cff = (ROOT / "CITATION.cff").read_text(encoding="utf-8")
        self.assertIn(f'\nversion: "{ver}"', cff)
        self.assertIn(f'  version: "{ver}"', cff)


if __name__ == "__main__":
    unittest.main()
