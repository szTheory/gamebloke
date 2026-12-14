"""Hermetic tests for the Phase 61 owner-session record gate.

No private evidence, Docker, RetroArch or host runner is needed. The tests read
the real tracked record and mutate temp copies to prove the gate accepts the
unfilled `blocking-human` template and a fully owner-filled `observed` record,
and goes red on synthesis, a remaining placeholder, a missing key, a wrong fixed
value, a digest (including a split one), a private path, a home path, a
BIOS/save/GBA/archive filename, a control character, an assertive overclaim, and
a missing file.
"""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

import phase61_owner_session as owner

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


def set_field(text: str, key: str, value: str) -> str:
    """Replace one flat frontmatter field's value in memory.

    The owner session moved from the unfilled `blocking-human` template to an
    observed record, so the tests must not depend on the tracked status or on a
    placeholder being present. Every fixture below is derived from the real
    record this way and never writes back to it.
    """
    pattern = re.compile(r"^" + re.escape(key) + r": .*$", re.MULTILINE)
    out, count = pattern.subn(key + ": " + value, text, count=1)
    assert count == 1, key
    return out


def observed_fixture() -> str:
    """A complete observed record built only in memory from synthetic values.

    Its values never enter the tracked record; they exist to prove the gate can
    accept an owner-filled shape without pinning any real observation.
    """
    text = set_field(real(), "status", "observed")
    for key, value in (
        ("host", "fixture-deck"),
        ("retroarch_version", "fixture-retroarch"),
        ("core_version", "fixture-core"),
        ("frame_observation", "not-captured"),
        ("input_response", "fixture-input-response"),
        ("save_evidence", "fixture-empty"),
        ("presentation", "observed-by-owner"),
    ):
        text = set_field(text, key, value)
    return text


def observed_with_placeholders() -> str:
    """An observed record whose owner fields all remain placeholders."""
    text = set_field(real(), "status", "observed")
    for key in owner.OWNER_FIELDS:
        text = set_field(text, key, "<owner fills>")
    return text


class OwnerRecordTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(owner.check_record(real()), [])

    def test_complete_observed_fixture_passes(self) -> None:
        self.assertEqual(owner.check_record(observed_fixture()), [])

    def test_observed_with_any_placeholder_is_reported(self) -> None:
        findings = owner.check_record(observed_with_placeholders())
        self.assertTrue(any("observed record leaves" in finding
                            for finding in findings))
        for key in owner.OWNER_FIELDS:
            self.assertTrue(any(key in finding for finding in findings), key)

    def test_observed_with_one_placeholder_is_reported(self) -> None:
        text = edit(observed_fixture(), "input_response: fixture-input-response",
                    "input_response: <owner fills>")
        findings = owner.check_record(text)
        self.assertTrue(any("input_response" in finding for finding in findings))

    def test_observed_automated_host_is_reported(self) -> None:
        text = edit(observed_fixture(), "host: fixture-deck", "host: automated")
        findings = owner.check_record(text)
        self.assertTrue(any("observed host" in finding for finding in findings))

    def test_observed_synthetic_ci_fixture_hosts_are_reported(self) -> None:
        for host in ("synthetic", "ci", "fixture"):
            with self.subTest(host=host):
                text = edit(observed_fixture(), "host: fixture-deck",
                            "host: " + host)
                findings = owner.check_record(text)
                self.assertTrue(any("observed host" in finding
                                    for finding in findings))

    def test_missing_required_key_is_reported(self) -> None:
        text = drop_line(real(), "claims: ")
        findings = owner.check_record(text)
        self.assertTrue(any("claims" in finding for finding in findings))

    def test_wrong_fixed_value_is_reported(self) -> None:
        text = edit(real(), "profile_version: 6", "profile_version: 5")
        findings = owner.check_record(text)
        self.assertTrue(any("profile_version" in finding for finding in findings))

    def test_disallowed_status_is_reported(self) -> None:
        text = set_field(real(), "status", "complete")
        findings = owner.check_record(text)
        self.assertTrue(any("status is" in finding for finding in findings))

    def test_disallowed_presentation_is_reported(self) -> None:
        text = set_field(real(), "presentation", "playable")
        findings = owner.check_record(text)
        self.assertTrue(any("presentation is" in finding for finding in findings))

    def test_disallowed_frame_observation_is_reported(self) -> None:
        text = set_field(real(), "frame_observation", "captured")
        findings = owner.check_record(text)
        self.assertTrue(any("frame_observation is" in finding
                            for finding in findings))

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
        text = real() + "\nhome: " + "/" + "Users/owner/rom\n"
        findings = owner.check_record(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_linux_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "/" + "home/owner/rom\n"
        findings = owner.check_record(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_windows_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "C:" + "\\Users\\owner\\rom\n"
        findings = owner.check_record(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_tilde_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "~" + "/rom\n"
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

    def test_gba_filename_is_reported(self) -> None:
        text = real() + "\ncontent: game.gba\n"
        findings = owner.check_record(text)
        self.assertTrue(any("GBA filename" in finding for finding in findings))

    def test_binary_filename_is_reported(self) -> None:
        text = real() + "\ncontent: image.bin\n"
        findings = owner.check_record(text)
        self.assertTrue(any("binary filename" in finding for finding in findings))

    def test_zip_filename_is_reported(self) -> None:
        text = real() + "\ncontent: bundle.zip\n"
        findings = owner.check_record(text)
        self.assertTrue(any("archive filename" in finding for finding in findings))

    def test_owner_roms_path_is_reported(self) -> None:
        text = real() + "\ncontent: owner-roms\n"
        findings = owner.check_record(text)
        self.assertTrue(any("owner-roms path" in finding for finding in findings))

    def test_binary_content_is_reported(self) -> None:
        text = real() + "\nbinary:\x00byte\n"
        findings = owner.check_record(text)
        self.assertTrue(any("control character" in finding for finding in findings))

    def test_assertive_overclaim_is_reported(self) -> None:
        text = real() + "\nThe owner claims full compatibility.\n"
        findings = owner.check_record(text)
        self.assertTrue(any("assertive overclaim: compatibility" in finding
                            for finding in findings))

    def test_negated_non_claim_passes(self) -> None:
        text = real() + "\nIt makes no compatibility claim.\n"
        self.assertEqual(owner.check_record(text), [])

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
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-owner-") as tmp:
            findings = owner.validate(Path(tmp) / owner.RECORD_NAME)
            self.assertTrue(findings)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_mutated_temp_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-owner-") as tmp:
            path = Path(tmp) / owner.RECORD_NAME
            path.write_text(drop_line(real(), "profile: "), encoding="utf-8")
            findings = owner.validate(path)
            self.assertTrue(any("profile" in finding for finding in findings))

    def test_non_utf8_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-owner-") as tmp:
            path = Path(tmp) / owner.RECORD_NAME
            path.write_bytes(real().encode("utf-8") + b"\xff\xfe")
            findings = owner.validate(path)
            self.assertTrue(any("not valid UTF-8" in finding for finding in findings))


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_record(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(owner.main([str(RECORD_PATH)]), 0)
        self.assertIn("phase61-owner-session ok", out.getvalue())

    def test_main_accepts_the_owner_session_flag(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(
                owner.main(["--owner-session", str(RECORD_PATH)]), 0)
        self.assertIn("phase61-owner-session ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-owner-") as tmp:
            path = Path(tmp) / owner.RECORD_NAME
            path.write_text(
                edit(real(), "playability: not-claimed", "playability: claimed"),
                encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(owner.main([str(path)]), 2)
            self.assertIn("phase61-owner-session:", err.getvalue())

    def test_main_redacts_present_digest_from_stderr(self) -> None:
        digest = "deadbeef" * 8
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-owner-") as tmp:
            path = Path(tmp) / owner.RECORD_NAME
            path.write_text(
                edit(real(), "profile_version: 6", "profile_version: " + digest),
                encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(owner.main([str(path)]), 2)
            output = err.getvalue()
            self.assertIn("profile_version", output)
            self.assertNotIn(digest, output)


if __name__ == "__main__":
    unittest.main()
