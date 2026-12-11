"""Hermetic tests for the Phase 54 owner-session record gate.

No private evidence, Docker, RetroArch or host runner is needed. The tests read
the real tracked record and mutate temp copies to prove the gate accepts the
unfilled `blocking-human` template and an `observed` record, and goes red on a
missing key, a wrong fixed value, a digest (including a split one), a private
path, a home path, a BIOS filename, a save filename, a control character, an
overclaim of playability/presentation/real time, and a missing file.
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import phase54_owner_session as owner

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()

RECORD_PATH = owner.DEFAULT_RECORD_PATH


def real() -> str:
    return RECORD_PATH.read_text(encoding="utf-8")


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


def drop_line(text: str, prefix: str) -> str:
    lines = text.split("\n")
    kept = [line for line in lines if not line.startswith(prefix)]
    assert len(kept) == len(lines) - 1, prefix
    return "\n".join(kept)


class OwnerRecordTests(unittest.TestCase):
    def test_real_unfilled_template_passes(self) -> None:
        self.assertEqual(owner.check_record(real()), [])

    def test_observed_status_passes(self) -> None:
        text = edit(real(), "status: blocking-human", "status: observed")
        self.assertEqual(owner.check_record(text), [])

    def test_observed_presentation_passes(self) -> None:
        text = edit(real(), "presentation: <owner fills>",
                    "presentation: observed-by-owner")
        self.assertEqual(owner.check_record(text), [])

    def test_missing_required_key_is_reported(self) -> None:
        text = drop_line(real(), "claims: ")
        findings = owner.check_record(text)
        self.assertTrue(any("claims" in finding for finding in findings))

    def test_wrong_fixed_value_is_reported(self) -> None:
        text = edit(real(), "core_option: gamebloke_hle=agb-hle",
                    "core_option: gamebloke_hle=none")
        findings = owner.check_record(text)
        self.assertTrue(any("core_option" in finding for finding in findings))

    def test_disallowed_status_is_reported(self) -> None:
        text = edit(real(), "status: blocking-human", "status: complete")
        findings = owner.check_record(text)
        self.assertTrue(any("status is" in finding for finding in findings))

    def test_disallowed_presentation_is_reported(self) -> None:
        text = edit(real(), "presentation: <owner fills>",
                    "presentation: playable")
        findings = owner.check_record(text)
        self.assertTrue(any("presentation is" in finding for finding in findings))

    def test_forbidden_digest_is_reported(self) -> None:
        text = real() + "\nsha256: " + "deadbeef" * 8 + "\n"
        findings = owner.check_record(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_split_digest_is_reported(self) -> None:
        digest = "deadbeef" * 8
        text = real() + "\nsha256: " + digest[:32] + "\n" + digest[32:] + "\n"
        findings = owner.check_record(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_private_path_is_reported(self) -> None:
        text = real() + "\nevidence: /private/evidence/result.json\n"
        findings = owner.check_record(text)
        self.assertTrue(any("/private/ path" in finding for finding in findings))

    def test_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "/" + "Users/owner/rom.gba\n"
        findings = owner.check_record(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_linux_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "/" + "home/owner/rom.gba\n"
        findings = owner.check_record(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_windows_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "C:" + "\\Users\\owner\\rom.gba\n"
        findings = owner.check_record(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_bios_filename_is_reported(self) -> None:
        text = real() + "\nbios: gba_bios.bin\n"
        findings = owner.check_record(text)
        self.assertTrue(any("BIOS filename" in finding for finding in findings))

    def test_second_bios_filename_is_reported(self) -> None:
        text = real() + "\nbios: bios.bin\n"
        findings = owner.check_record(text)
        self.assertTrue(any("BIOS filename" in finding for finding in findings))

    def test_save_filename_is_reported(self) -> None:
        text = real() + "\nsave: game.sav\n"
        findings = owner.check_record(text)
        self.assertTrue(any("save filename" in finding for finding in findings))

    def test_srm_save_filename_is_reported(self) -> None:
        text = real() + "\nsave: game.srm\n"
        findings = owner.check_record(text)
        self.assertTrue(any("save filename" in finding for finding in findings))

    def test_binary_content_is_reported(self) -> None:
        text = real() + "\nbinary:\x00byte\n"
        findings = owner.check_record(text)
        self.assertTrue(any("control character" in finding for finding in findings))

    def test_playability_overclaim_is_reported(self) -> None:
        text = edit(real(), "playability: not-claimed", "playability: claimed")
        findings = owner.check_record(text)
        self.assertTrue(any("playability" in finding for finding in findings))

    def test_presentation_claim_overclaim_is_reported(self) -> None:
        text = edit(real(), "presentation_claim: blocking-human",
                    "presentation_claim: claimed")
        findings = owner.check_record(text)
        self.assertTrue(any("presentation_claim" in finding for finding in findings))

    def test_real_time_overclaim_is_reported(self) -> None:
        text = edit(real(), "real_time: not-claimed", "real_time: claimed")
        findings = owner.check_record(text)
        self.assertTrue(any("real_time" in finding for finding in findings))

    def test_claims_none_change_is_reported(self) -> None:
        text = edit(real(), "claims: none", "claims: presentation")
        findings = owner.check_record(text)
        self.assertTrue(any("claims" in finding for finding in findings))

    def test_missing_phrase_is_reported(self) -> None:
        text = edit(real(), "no playability claim", "no claim")
        findings = owner.check_record(text)
        self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_repeated_header_key_is_reported(self) -> None:
        text = edit(real(), "claims: none", "claims: none\nclaims: none")
        findings = owner.check_record(text)
        self.assertTrue(any("repeated" in finding for finding in findings))


class ValidateTests(unittest.TestCase):
    def test_missing_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-owner-") as tmp:
            findings = owner.validate(Path(tmp) / owner.RECORD_NAME)
            self.assertTrue(findings)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_mutated_temp_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-owner-") as tmp:
            path = Path(tmp) / owner.RECORD_NAME
            path.write_text(drop_line(real(), "fixture: "), encoding="utf-8")
            findings = owner.validate(path)
            self.assertTrue(any("fixture" in finding for finding in findings))

    def test_non_utf8_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-owner-") as tmp:
            path = Path(tmp) / owner.RECORD_NAME
            path.write_bytes(real().encode("utf-8") + b"\xff\xfe")
            findings = owner.validate(path)
            self.assertTrue(any("not valid UTF-8" in finding for finding in findings))


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_record(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(owner.main([str(RECORD_PATH)]), 0)
        self.assertIn("phase54-owner-session ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-owner-") as tmp:
            path = Path(tmp) / owner.RECORD_NAME
            path.write_text(
                edit(real(), "playability: not-claimed", "playability: claimed"),
                encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(owner.main([str(path)]), 2)
            self.assertIn("phase54-owner-session:", err.getvalue())

    def test_main_redacts_present_digest_from_stderr(self) -> None:
        digest = "deadbeef" * 8
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-owner-") as tmp:
            path = Path(tmp) / owner.RECORD_NAME
            path.write_text(
                edit(real(), "core_option: gamebloke_hle=agb-hle",
                     "core_option: " + digest),
                encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(owner.main([str(path)]), 2)
            output = err.getvalue()
            self.assertIn("core_option", output)
            self.assertNotIn(digest, output)


if __name__ == "__main__":
    unittest.main()
