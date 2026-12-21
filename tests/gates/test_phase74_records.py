"""Hermetic tests for the Phase 74 forward-scoped redaction gate.

No private evidence, Docker, host runner, or build is needed. The tests write
temporary forward-scoped records and prove each refusal code, the exact-root and
system-prefix exemptions, the historical-record exemption, and a clean pass on
the real forward-scoped roots.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import phase74_records as records


def setUpModule() -> None:
    if not records.planning_available():
        print(records.SKIPPED_LINE)


HOME_PATH = "/" + "Users/owner/rom.gba"
TEMP_PATH = "/tmp/evidence.json"
NON_PINNED_DIGEST = "deadbeef" * 8


class ScanTest(unittest.TestCase):
    def _scan_text(self, text: str, name: str = "74-06-PLAN.md") -> list:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p74-records-") as tmp:
            path = Path(tmp) / name
            path.write_text(text, encoding="utf-8")
            return records.scan([Path(tmp)])

    def test_clean_fixture_passes(self) -> None:
        text = (
            "# A clean record\n"
            "See `scripts/deck-qualification.py` and `/proc/pressure/cpu`.\n"
            "The exact root token `/` is exempt.\n"
        )
        self.assertEqual(self._scan_text(text), [])

    def test_posix_absolute_refused(self) -> None:
        # A home-directory token and a temporary-directory token both refuse.
        for token in (HOME_PATH, TEMP_PATH):
            with self.subTest(token=token):
                findings = self._scan_text("path: " + token + "\n")
                self.assertTrue(any("record-path" in item
                                    for item in findings), findings)

    def test_exact_root_passes(self) -> None:
        self.assertEqual(self._scan_text("root: `/`\n"), [])

    def test_system_prefix_passes(self) -> None:
        self.assertEqual(
            self._scan_text("psi: `/proc/pressure/cpu`\n"), [])

    def test_windows_drive_refused(self) -> None:
        token = "C:" + "\\Users\\owner\\rom.gba"
        findings = self._scan_text("path: " + token + "\n")
        self.assertTrue(any("record-path" in item for item in findings))

    def test_unc_share_refused(self) -> None:
        token = "\\" * 2 + "server\\share\\rom.gba"
        findings = self._scan_text("path: " + token + "\n")
        self.assertTrue(any("record-path" in item for item in findings))

    def test_parent_directory_refused(self) -> None:
        findings = self._scan_text("path: ../../evidence.json\n")
        self.assertTrue(any("record-path" in item for item in findings))

    def test_private_directory_refused(self) -> None:
        findings = self._scan_text("path: private/evidence.json\n")
        self.assertTrue(any("record-path" in item for item in findings))

    def test_assignment_form_path_refused(self) -> None:
        # A key/value token must not smuggle a path past the classifier: the
        # path follows ``=`` (or ``:``) rather than starting the token.
        windows = "C:" + "\\Users\\owner\\rom.gba"
        cases = (
            "--rom=private/owner-roms/gameplay-test/title.gba",
            "log_path=" + "~" + "/x",
            "--core=" + windows,
            "note=/" + "Users/owner/rom.gba",
            "note:/" + "Users/owner/rom.gba",
        )
        for token in cases:
            with self.subTest(token=token):
                findings = self._scan_text("run: " + token + "\n")
                self.assertTrue(any("record-path" in item
                                    for item in findings), findings)

    def test_assignment_form_system_path_passes(self) -> None:
        findings = self._scan_text("probe: psi=/proc/pressure/cpu\n")
        self.assertEqual(findings, [])

    def test_separator_form_path_refused(self) -> None:
        # The colon, arrow, pipe, and angle forms must classify the value after
        # the separator, not only the token start.
        for token in ("--rom:private/owner-roms/x.gba",
                      "note:private/x",
                      "note:../x",
                      "--rom=>/" + "Users/owner/rom.gba",
                      "output ->/" + "Users/owner/rom.gba",
                      "|/" + "Users/owner/rom.gba|",
                      "</" + "Users/owner/rom.gba>"):
            with self.subTest(token=token):
                findings = self._scan_text("run: " + token + "\n")
                self.assertTrue(any("record-path" in item
                                    for item in findings), findings)

    def test_url_passes(self) -> None:
        # A URL or scp-style git reference is not a private path.
        for token in ("https://github.com/szTheory/gamebloke/pull/123",
                      "http://localhost:8080/",
                      "git@github.com:szTheory/gamebloke.git"):
            with self.subTest(token=token):
                self.assertEqual(self._scan_text("see " + token + "\n"), [])

    def test_file_uri_refused(self) -> None:
        findings = self._scan_text("see file:///" + "Users/owner/x.gba\n")
        self.assertTrue(any("record-path" in item for item in findings),
                        findings)

    def test_scheme_with_local_path_refused(self) -> None:
        # A non-reference scheme, a bare drive letter, or an empty authority
        # is a local path wearing a URI, not a citation.
        for token in ("vscode://file/" + "Users/owner/x.py",
                      "C://" + "Users/owner/x.gba",
                      "https:///" + "Users/owner/x.gba",
                      "x:///" + "Users/owner/x.gba"):
            with self.subTest(token=token):
                findings = self._scan_text("see " + token + "\n")
                self.assertTrue(any("record-path" in item
                                    for item in findings), findings)

    def test_classify_token_direct(self) -> None:
        self.assertEqual(records.classify_token("note:private/x"),
                         "record-path")
        self.assertEqual(records.classify_token("note:../x"), "record-path")
        self.assertIsNone(records.classify_token(
            "https://example.invalid/a/b"))

    def test_non_pinned_digest_refused(self) -> None:
        findings = self._scan_text(
            "rom_sha256=" + NON_PINNED_DIGEST + "\n")
        self.assertTrue(any("record-digest" in item for item in findings))

    def test_pinned_digest_passes(self) -> None:
        text = "fixture_sha256=" + records.PINNED_FIXTURE_SHA256 + "\n"
        self.assertEqual(self._scan_text(text), [])

    def test_timestamped_log_refused(self) -> None:
        for line in ("[INFO] 12:34:56.789 loaded core\n",
                     "RetroArch 12:34:56 started\n"):
            with self.subTest(line=line):
                findings = self._scan_text(line)
                self.assertTrue(any("record-log" in item
                                    for item in findings), findings)

    def test_historical_record_exempt(self) -> None:
        # A historical record is out of scope even when it carries a home path.
        findings = self._scan_text("path: " + HOME_PATH + "\n",
                                   name="72-DECK.md")
        self.assertEqual(findings, [])

    def test_real_forward_scoped_roots_pass(self) -> None:
        roots = records.forward_scoped_roots(records.REPO)
        self.assertEqual(records.scan(roots), [])


if __name__ == "__main__":
    unittest.main()
