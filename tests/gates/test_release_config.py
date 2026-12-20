#!/usr/bin/env python3
"""Hermetic release-configuration gate.

version.txt is the single version source. This gate refuses drift between it,
the release-please manifest, the CMake reader, the release-please markers, and
the release-please workflow, so a version bump cannot leave one of them behind.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEMVER = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+(-[0-9A-Za-z.-]+)?$")


class ReleaseConfigTests(unittest.TestCase):
    def test_version_matches_the_manifest(self) -> None:
        version = (ROOT / "version.txt").read_text(encoding="utf-8").strip()
        self.assertRegex(version, SEMVER)
        manifest = json.loads(
            (ROOT / ".release-please-manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["."], version)

    def test_cmake_reads_version_txt(self) -> None:
        text = (ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
        self.assertIn("version.txt", text)
        self.assertIn("GBL_RELEASE_VERSION", text)
        self.assertIn("GBL_PROJECT_VERSION", text)

    def test_release_please_config(self) -> None:
        config = json.loads(
            (ROOT / "release-please-config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["release-type"], "simple")
        self.assertEqual(config["versioning"], "prerelease")
        self.assertTrue(config["draft"])
        self.assertTrue(config["include-v-in-tag"])
        extra = {entry["path"]
                 for entry in config["packages"]["."]["extra-files"]}
        self.assertEqual(extra, {"README.md"})

    def test_release_please_marker_is_present(self) -> None:
        self.assertIn(
            "x-release-please-version",
            (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_release_please_workflow_uses_the_token(self) -> None:
        text = (ROOT / ".github/workflows/release-please.yml").read_text(
            encoding="utf-8")
        self.assertIn("secrets.RELEASE_PLEASE_TOKEN", text)
        self.assertIn("branches: [main]", text)


if __name__ == "__main__":
    unittest.main()
