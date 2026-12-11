"""Hermetic tests for the Phase 45 G4 decision and SWI 0x0B identity record gate.

No private evidence, Docker or host runner is needed. The tests read the two real
tracked records and mutate temp copies to prove the gate can go red.
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import phase45_records as records

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()

RECORDS_DIR = records.DEFAULT_RECORDS_DIR


def real(name: str) -> str:
    return (RECORDS_DIR / name).read_text(encoding="utf-8")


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


def copy_records(root: Path) -> None:
    for name in (records.DECISION_NAME, records.IDENTITY_NAME):
        (root / name).write_text(real(name), encoding="utf-8")


class DecisionRecordTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(records.check_decision(real(records.DECISION_NAME)), [])

    def test_missing_required_key_is_reported(self) -> None:
        text = drop_line(real(records.DECISION_NAME), "decision: ")
        findings = records.check_decision(text)
        self.assertTrue(findings)
        self.assertTrue(any("decision" in finding for finding in findings))

    def test_missing_authorization_phrase_is_reported(self) -> None:
        text = edit(real(records.DECISION_NAME),
                    "No implementation started before the decision was recorded.",
                    "Implementation started before the decision.")
        findings = records.check_decision(text)
        self.assertTrue(any("No implementation started" in finding for finding in findings))

    def test_missing_rights_phrase_is_reported(self) -> None:
        text = edit(real(records.DECISION_NAME), "emibios", "another project")
        findings = records.check_decision(text)
        self.assertTrue(any("emibios" in finding for finding in findings))

    def test_forbidden_overstatement_is_reported(self) -> None:
        text = real(records.DECISION_NAME) + "\nNintendo BIOS equivalence is authorized.\n"
        self.assertTrue(records.check_decision(text))

    def test_malformed_frontmatter_is_reported(self) -> None:
        text = real(records.DECISION_NAME)[:-1]
        findings = records.check_decision(text)
        self.assertTrue(any("newline" in finding for finding in findings))


class IdentityRecordTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(records.check_identity(real(records.IDENTITY_NAME)), [])

    def test_missing_label_is_reported(self) -> None:
        text = edit(real(records.IDENTITY_NAME), "`secondary-source-qualified`",
                    "`secondary-source`")
        findings = records.check_identity(text)
        self.assertTrue(findings)

    def test_missing_not_the_same_service_statement_is_reported(self) -> None:
        text = edit(real(records.IDENTITY_NAME), " is not the same service", " is a service")
        findings = records.check_identity(text)
        self.assertTrue(any("not the same service" in finding for finding in findings))

    def test_missing_primary_source_ceiling_is_reported(self) -> None:
        text = edit(real(records.IDENTITY_NAME),
                    "The primary AGB System Call Reference remains unlocated",
                    "The primary AGB System Call Reference was located")
        findings = records.check_identity(text)
        self.assertTrue(any("primary AGB System Call Reference" in finding
                            for finding in findings))

    def test_wrong_swi_thumb_is_reported(self) -> None:
        text = edit(real(records.IDENTITY_NAME), "swi_thumb: 0x0B",
                    "swi_thumb: 0x0C")
        findings = records.check_identity(text)
        self.assertTrue(any("swi_thumb" in finding for finding in findings))

    def test_wrong_swi_arm_is_reported(self) -> None:
        # The record says the low-byte ARM form is not the same service.
        text = edit(real(records.IDENTITY_NAME), "swi_arm: 0x0B0000",
                    "swi_arm: 0x0B")
        findings = records.check_identity(text)
        self.assertTrue(any("swi_arm" in finding for finding in findings))

    def test_wrong_status_is_reported(self) -> None:
        text = edit(real(records.IDENTITY_NAME), "status: recorded",
                    "status: pending")
        findings = records.check_identity(text)
        self.assertTrue(any("status" in finding for finding in findings))

    def test_primary_source_claim_is_reported(self) -> None:
        text = real(records.IDENTITY_NAME) + "\nThe identity is primary-source-confirmed.\n"
        self.assertTrue(records.check_identity(text))


class ValidateDirectoryTests(unittest.TestCase):
    def test_real_directory_passes(self) -> None:
        self.assertEqual(records.validate(RECORDS_DIR), [])

    def test_mutated_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p45-records-") as tmp:
            root = Path(tmp)
            copy_records(root)
            (root / records.DECISION_NAME).write_text(
                drop_line(real(records.DECISION_NAME), "status: "), encoding="utf-8")
            findings = records.validate(root)
            self.assertTrue(findings)
            self.assertTrue(any("status" in finding for finding in findings))

    def test_missing_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p45-records-") as tmp:
            findings = records.validate(Path(tmp))
            self.assertEqual(len(findings), 2)


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_records(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(records.main([str(RECORDS_DIR)]), 0)
        self.assertIn("phase45-records ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p45-records-") as tmp:
            root = Path(tmp)
            copy_records(root)
            (root / records.IDENTITY_NAME).write_text(
                drop_line(real(records.IDENTITY_NAME), "primary_source: "),
                encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(records.main([str(root)]), 2)
            self.assertIn("phase45-records:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
