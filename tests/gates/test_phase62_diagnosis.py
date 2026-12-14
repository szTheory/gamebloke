"""Hermetic tests for the Phase 62 diagnosis and owner-row record gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked records and mutate temp copies to prove the gate rejects a wrong schema,
a fixed record without a fix section, an out-of-policy record without the named
limitation, a missing or wrong refused-class row, a policy-allowed refusal, a
policy widening, a fabricated or inferred owner row, a wrong owner-row count, a
blocking-human record with a data row, a digest, a private path, an overclaim, a
missing evidence ceiling, and a missing file.
"""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

import phase62_diagnosis as diagnosis

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()


DIAGNOSIS_PATH = diagnosis.DEFAULT_DIAGNOSIS_PATH
OWNER_ROWS_PATH = diagnosis.DEFAULT_OWNER_ROWS_PATH
DIGEST = "deadbeef" * 8
UNIT_ROW = (
    "| owned-dma-unit-refusal | 0 | 0x02000000 | 0x04000100 | 2 | "
    "nonsequential | nonsequential | destination-policy | false |")

BLOCKING_HUMAN = """---
schema: gamebloke.phase62-owner-rows/1
phase: 62
status: blocking-human
source: not-run
---

# Phase 62 owner rows

No private inputs were available, so no owner row was added.

## Evidence ceiling

This record makes no compatibility, accuracy, playability, real-time, or presentation claim, and it makes no Nintendo BIOS equivalence claim.
"""


def real_diagnosis() -> str:
    return DIAGNOSIS_PATH.read_text(encoding="utf-8")


def real_owner_rows() -> str:
    return OWNER_ROWS_PATH.read_text(encoding="utf-8")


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


def diagnosis_findings(text: str) -> list:
    return diagnosis.check_diagnosis(text)


def owner_findings(text: str) -> list:
    return diagnosis.check_owner_rows(text)


class DiagnosisRecordTests(unittest.TestCase):
    def test_real_records_pass(self) -> None:
        self.assertEqual(diagnosis_findings(real_diagnosis()), [])
        self.assertEqual(owner_findings(real_owner_rows()), [])

    def test_wrong_schema_is_reported(self) -> None:
        text = edit(real_diagnosis(),
                    "schema: gamebloke.phase62-dma-refusal-diagnosis/1",
                    "schema: gamebloke.phase62-dma-refusal-diagnosis/2")
        self.assertTrue(any("schema is" in finding
                            for finding in diagnosis_findings(text)))

    def test_fixed_without_fix_section_is_reported(self) -> None:
        text = edit(real_diagnosis(), "status: out-of-policy", "status: fixed")
        self.assertTrue(any("fix section" in finding
                            for finding in diagnosis_findings(text)))

    def test_out_of_policy_without_named_limitation_is_reported(self) -> None:
        text = re.sub(r"named limitation", "limitation", real_diagnosis(),
                      flags=re.IGNORECASE)
        findings = diagnosis_findings(text)
        self.assertTrue(any("named-limitation" in finding
                            for finding in findings), findings)

    def test_missing_refused_class_row_is_reported(self) -> None:
        text = drop_line(real_diagnosis(), "| owned-dma-unit-refusal ")
        self.assertTrue(any("missing refused-class row for owned-dma-unit-refusal"
                            in finding for finding in diagnosis_findings(text)))

    def test_wrong_destination_is_reported(self) -> None:
        text = edit(real_diagnosis(),
                    "| owned-dma-unit-refusal | 0 | 0x02000000 | 0x04000100 |",
                    "| owned-dma-unit-refusal | 0 | 0x02000000 | 0x04000104 |")
        self.assertTrue(any("destination is" in finding
                            for finding in diagnosis_findings(text)))

    def test_wrong_width_is_reported(self) -> None:
        text = edit(real_diagnosis(), "| 0x04000100 | 2 |",
                    "| 0x04000100 | 4 |")
        self.assertTrue(any("width is" in finding
                            for finding in diagnosis_findings(text)))

    def test_wrong_class_is_reported(self) -> None:
        text = edit(real_diagnosis(),
                    "| 0x04000100 | 2 | nonsequential | nonsequential |",
                    "| 0x04000100 | 2 | sequential | nonsequential |")
        self.assertTrue(any("source_class is" in finding
                            for finding in diagnosis_findings(text)))

    def test_wrong_channel_is_reported(self) -> None:
        text = edit(real_diagnosis(), "| owned-dma-unit-refusal | 0 |",
                    "| owned-dma-unit-refusal | 1 |")
        self.assertTrue(any("channel is" in finding
                            for finding in diagnosis_findings(text)))

    def test_wrong_cause_is_reported(self) -> None:
        text = edit(real_diagnosis(),
                    "| nonsequential | destination-policy | false |",
                    "| nonsequential | source-invalid | false |")
        self.assertTrue(any("cause is" in finding
                            for finding in diagnosis_findings(text)))

    def test_policy_allowed_true_in_out_of_policy_is_reported(self) -> None:
        text = edit(real_diagnosis(),
                    "| destination-policy | false |",
                    "| destination-policy | true |")
        self.assertTrue(any("policy_allowed is true in an out-of-policy record"
                            in finding for finding in diagnosis_findings(text)))

    def test_policy_allowed_refusal_is_reported(self) -> None:
        text = edit(real_diagnosis(), "| 0x04000100 |", "| 0x04000010 |")
        findings = diagnosis_findings(text)
        self.assertTrue(any("policy-allowed refusal recorded as out-of-policy"
                            in finding for finding in findings), findings)

    def test_policy_widening_field_is_reported(self) -> None:
        text = edit(real_diagnosis(),
                    "policy: existing-destination-policy-unchanged",
                    "policy: widened")
        self.assertTrue(any("policy is" in finding
                            for finding in diagnosis_findings(text)))

    def test_policy_widening_claim_is_reported(self) -> None:
        text = real_diagnosis() + (
            "\nThe destination policy was widened to 0x040000AF.\n")
        self.assertTrue(any("policy widening" in finding
                            for finding in diagnosis_findings(text)))

    def test_missing_evidence_ceiling_is_reported(self) -> None:
        text = re.sub(
            r"no\s+compatibility, accuracy, playability, real-time, "
            r"or presentation claim", "a claim", real_diagnosis())
        self.assertTrue(any("evidence-ceiling" in finding
                            for finding in diagnosis_findings(text)))

    def test_overclaim_is_reported(self) -> None:
        text = real_diagnosis() + "\nThis core is fully compatible.\n"
        self.assertTrue(any("assertive overclaim" in finding
                            for finding in diagnosis_findings(text)))

    def test_private_path_is_reported(self) -> None:
        text = real_diagnosis() + "\nevidence: /private/evidence.json\n"
        self.assertTrue(any("/private/ path" in finding
                            for finding in diagnosis_findings(text)))

    def test_digest_is_reported(self) -> None:
        text = real_diagnosis() + "\nsha256: " + DIGEST + "\n"
        self.assertTrue(any("64-hex digest" in finding
                            for finding in diagnosis_findings(text)))

    def test_missing_trailing_newline_is_reported(self) -> None:
        findings = diagnosis_findings(real_diagnosis().rstrip("\n"))
        self.assertTrue(any("does not end in a newline" in finding
                            for finding in findings))


class OwnerRowTests(unittest.TestCase):
    def test_owner_row_with_commercial_filename_is_reported(self) -> None:
        text = real_owner_rows() + "\nGolden Sun.gba\n"
        self.assertTrue(any("commercial .gba filename" in finding
                            for finding in owner_findings(text)))

    def test_owner_row_inferred_from_fixture_is_reported(self) -> None:
        text = real_owner_rows() + (
            "\nowner-title-c inferred from owned-dma-unit-refusal\n")
        self.assertTrue(any("inferred from a fixture" in finding
                            for finding in owner_findings(text)))

    def test_observed_record_with_two_rows_is_reported(self) -> None:
        text = drop_line(real_owner_rows(), "| owner-title-c ")
        self.assertTrue(any("exactly" in finding
                            for finding in owner_findings(text)))

    def test_observed_record_with_four_rows_is_reported(self) -> None:
        text = real_owner_rows() + (
            "\n| owner-title-f | named-stop | dma-unit-refusal |\n")
        self.assertTrue(any("exactly" in finding
                            for finding in owner_findings(text)))

    def test_blocking_human_record_passes(self) -> None:
        self.assertEqual(owner_findings(BLOCKING_HUMAN), [])

    def test_blocking_human_with_a_data_row_is_reported(self) -> None:
        text = BLOCKING_HUMAN + (
            "\n| owner-title-c | named-stop | dma-unit-refusal |\n")
        self.assertTrue(any("zero data rows" in finding
                            for finding in owner_findings(text)))

    def test_blocking_human_without_not_run_source_is_reported(self) -> None:
        text = edit(BLOCKING_HUMAN, "source: not-run",
                    "source: phase61-owner-session")
        self.assertTrue(any("must use source 'not-run'" in finding
                            for finding in owner_findings(text)))

    def test_observed_with_not_run_source_is_reported(self) -> None:
        text = edit(real_owner_rows(), "source: phase61-owner-session",
                    "source: not-run")
        self.assertTrue(any("needs a real run source" in finding
                            for finding in owner_findings(text)))

    def test_digest_is_reported(self) -> None:
        text = real_owner_rows() + "\nsha256: " + DIGEST + "\n"
        self.assertTrue(any("64-hex digest" in finding
                            for finding in owner_findings(text)))

    def test_private_path_is_reported(self) -> None:
        text = real_owner_rows() + "\npath: /private/evidence.json\n"
        self.assertTrue(any("/private/ path" in finding
                            for finding in owner_findings(text)))

    def test_overclaim_is_reported(self) -> None:
        text = real_owner_rows() + "\nThe core is fully compatible.\n"
        self.assertTrue(any("assertive overclaim" in finding
                            for finding in owner_findings(text)))

    def test_missing_evidence_ceiling_is_reported(self) -> None:
        text = edit(real_owner_rows(),
                    "no compatibility, accuracy, playability, real-time, "
                    "or presentation claim", "a claim")
        self.assertTrue(any("evidence-ceiling" in finding
                            for finding in owner_findings(text)))


class ValidateTests(unittest.TestCase):
    def test_missing_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p62-diagnosis-") as tmp:
            findings = diagnosis.validate(
                Path(tmp) / diagnosis.DIAGNOSIS_NAME,
                Path(tmp) / diagnosis.OWNER_ROWS_NAME)
            self.assertTrue(findings)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_mutated_temp_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p62-diagnosis-") as tmp:
            diagnosis_path = Path(tmp) / diagnosis.DIAGNOSIS_NAME
            owner_path = Path(tmp) / diagnosis.OWNER_ROWS_NAME
            diagnosis_path.write_text(
                edit(real_diagnosis(), "status: out-of-policy",
                     "status: unknown"), encoding="utf-8")
            owner_path.write_text(real_owner_rows(), encoding="utf-8")
            findings = diagnosis.validate(diagnosis_path, owner_path)
            self.assertTrue(any("status is" in finding for finding in findings))


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_records(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(diagnosis.main([]), 0)
        self.assertIn("phase62-diagnosis ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p62-diagnosis-") as tmp:
            diagnosis_path = Path(tmp) / diagnosis.DIAGNOSIS_NAME
            owner_path = Path(tmp) / diagnosis.OWNER_ROWS_NAME
            diagnosis_path.write_text(
                edit(real_diagnosis(),
                     "schema: gamebloke.phase62-dma-refusal-diagnosis/1",
                     "schema: gamebloke.phase62-dma-refusal-diagnosis/2"),
                encoding="utf-8")
            owner_path.write_text(real_owner_rows(), encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    diagnosis.main(["--diagnosis", str(diagnosis_path),
                                    "--owner-rows", str(owner_path)]), 2)
            self.assertIn("phase62-diagnosis:", err.getvalue())


if __name__ == "__main__":
    unittest.main()
