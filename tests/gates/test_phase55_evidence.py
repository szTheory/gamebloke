"""Hermetic tests for the v15.0 evidence-ceiling and Phase 55 lane-record gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record, profile, lane records and docs, and mutate temp copies to prove
the gate can go red on a missing required phrase, each assertive overclaim
form, a changed profile pin, a wrong lane value, a full-suite claim, an
adoption claim, a 64-hex digest, a `/private/` path, and a missing file.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import phase55_evidence as gate

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()

RECORD_PATH = gate.DEFAULT_RECORD_PATH
PROFILE_PATH = gate.DEFAULT_PROFILE_PATH
REPROFILE_PATH = gate.DEFAULT_REPROFILE_PATH
JSMOLKA_PATH = gate.DEFAULT_JSMOLKA_PATH
LIBFUTURO_PATH = gate.DEFAULT_LIBFUTURO_PATH


def real_record() -> str:
    return RECORD_PATH.read_text(encoding="utf-8")


def real_profile() -> bytes:
    return PROFILE_PATH.read_bytes()


def real_reprofile() -> str:
    return REPROFILE_PATH.read_text(encoding="utf-8")


def real_jsmolka() -> str:
    return JSMOLKA_PATH.read_text(encoding="utf-8")


def real_libfuturo() -> str:
    return LIBFUTURO_PATH.read_text(encoding="utf-8")


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


def edit_all(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new)
    assert out != text
    return out


def drop_lines(text: str, needle: str) -> str:
    kept = [line for line in text.split("\n") if needle not in line]
    out = "\n".join(kept)
    assert out != text
    return out


def overclaim(label: str) -> str:
    """Append one assertive sentence and return the mutated record text."""
    return real_record() + "\n" + label + "\n"


def append(text: str, line: str) -> str:
    return text + "\n" + line + "\n"


class RecordTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(gate.check_record(real_record()), [])

    def test_missing_ceiling_phrase_is_reported(self) -> None:
        text = edit(real_record(), "owned synthetic ROMs", "owned ROMs")
        findings = gate.check_record(text)
        self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_missing_non_claim_phrase_is_reported(self) -> None:
        text = edit(real_record(), "no Nintendo BIOS equivalence, ", "")
        findings = gate.check_record(text)
        self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_missing_blocking_human_is_reported(self) -> None:
        text = edit(real_record(), " remains `blocking-human`.", ".")
        findings = gate.check_record(text)
        self.assertTrue(any("missing phrase 'blocking-human'" in finding
                            for finding in findings))

    def test_missing_replay_value_is_reported(self) -> None:
        text = edit(real_record(), "759,909", "759,910")
        findings = gate.check_record(text)
        self.assertTrue(any("missing phrase '759,909'" in finding
                            for finding in findings))

    def test_missing_no_publication_is_reported(self) -> None:
        text = edit(real_record(), "and no publication", "and no release")
        findings = gate.check_record(text)
        self.assertTrue(any("missing phrase 'no publication'" in finding
                            for finding in findings))

    def test_assertive_compatibility_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The core is compatible with commercial games."))
        self.assertTrue(any("assertive overclaim: compatibility" in finding
                            for finding in findings))

    def test_assertive_playability_claim_is_reported(self) -> None:
        findings = gate.check_record(overclaim("The game is fully playable."))
        self.assertTrue(any("assertive overclaim: playability" in finding
                            for finding in findings))

    def test_assertive_accuracy_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The emulator is cycle-accurate."))
        self.assertTrue(any("assertive overclaim: accuracy" in finding
                            for finding in findings))

    def test_assertive_real_time_claim_is_reported(self) -> None:
        findings = gate.check_record(overclaim("The core runs in real time."))
        self.assertTrue(any("assertive overclaim: real-time execution" in finding
                            for finding in findings))

    def test_assertive_bios_equivalence_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("This is a Nintendo BIOS equivalent."))
        self.assertTrue(any("assertive overclaim: BIOS equivalence" in finding
                            for finding in findings))

    def test_noun_form_compatibility_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("This milestone claims full compatibility with "
                      "commercial games."))
        self.assertTrue(any("assertive overclaim: compatibility" in finding
                            for finding in findings))

    def test_negated_bios_equivalence_is_not_reported(self) -> None:
        self.assertEqual(
            gate.check_record(
                overclaim("This is not a Nintendo BIOS equivalent.")),
            [])

    def test_negated_claim_verb_is_not_reported(self) -> None:
        self.assertEqual(
            gate.check_record(
                overclaim("The core does not claim full compatibility.")),
            [])

    def test_negated_non_claim_is_not_reported(self) -> None:
        self.assertEqual(
            gate.check_record(
                overclaim("There is no compatibility, accuracy, playability, "
                          "real-time behavior, or presentation claim.")),
            [])


class ProfileTests(unittest.TestCase):
    def test_real_profile_passes(self) -> None:
        self.assertEqual(gate.check_profile(real_profile()), [])

    def test_profile_version_change_is_reported(self) -> None:
        document = json.loads(real_profile().decode("utf-8"))
        document["profile_version"] = gate.EXPECTED_PROFILE_VERSION + 1
        findings = gate.check_profile(json.dumps(document).encode("utf-8"))
        self.assertTrue(any("profile_version" in finding for finding in findings))

    def test_profile_hash_change_is_reported(self) -> None:
        changed = real_profile().replace(b'"profile_version": 16',
                                         b'"profile_version":16', 1)
        self.assertNotEqual(changed, real_profile())
        findings = gate.check_profile(changed)
        self.assertTrue(any("sha256" in finding for finding in findings))

    def test_profile_id_change_is_reported(self) -> None:
        document = json.loads(real_profile().decode("utf-8"))
        document["id"] = "sp"
        findings = gate.check_profile(json.dumps(document).encode("utf-8"))
        self.assertTrue(any(" id " in finding for finding in findings))

    def test_profile_schema_change_is_reported(self) -> None:
        document = json.loads(real_profile().decode("utf-8"))
        document["schema"] = "gamebloke.profile/2"
        findings = gate.check_profile(json.dumps(document).encode("utf-8"))
        self.assertTrue(any("schema" in finding for finding in findings))

    def test_invalid_json_is_reported(self) -> None:
        findings = gate.check_profile(b"{not json")
        self.assertTrue(any("not valid JSON" in finding for finding in findings))

    def test_profile_top_level_not_object_is_reported(self) -> None:
        findings = gate.check_profile(json.dumps([1, 2, 3]).encode("utf-8"))
        self.assertTrue(any("top level is not an object" in finding
                            for finding in findings))


class LaneRecordTests(unittest.TestCase):
    def test_real_lane_records_pass(self) -> None:
        records = {
            gate.REPROFILE_NAME: real_reprofile(),
            gate.JSMOLKA_NAME: real_jsmolka(),
            gate.LIBFUTURO_NAME: real_libfuturo(),
        }
        self.assertEqual(gate.check_lane_records(records), [])

    def test_measured_reprofile_missing_counter_is_reported(self) -> None:
        text = drop_lines(real_reprofile(), "retired_instructions")
        findings = gate.check_reprofile(text)
        self.assertTrue(any("missing guest-work counter retired_instructions"
                            in finding for finding in findings))

    def test_skipped_reprofile_without_counters_is_accepted(self) -> None:
        text = edit(real_reprofile(), "status: measured",
                    "status: skipped-arm-toolchain-absent")
        for counter in gate.REPROFILE_COUNTERS:
            text = drop_lines(text, counter)
        self.assertEqual(gate.check_reprofile(text), [])

    def test_reprofile_wrong_profile_is_reported(self) -> None:
        text = edit(real_reprofile(),
                    "profile: agb/direct-start/none/rom-only",
                    "profile: agb-hle")
        findings = gate.check_reprofile(text)
        self.assertTrue(any("profile is" in finding for finding in findings))

    def test_reprofile_wrong_threshold_is_reported(self) -> None:
        text = edit(real_reprofile(), "threshold: none", "threshold: 59.7275")
        findings = gate.check_reprofile(text)
        self.assertTrue(any("threshold is" in finding for finding in findings))

    def test_reprofile_bad_status_is_reported(self) -> None:
        text = edit(real_reprofile(), "status: measured", "status: complete")
        findings = gate.check_reprofile(text)
        self.assertTrue(any("status is" in finding for finding in findings))

    def test_reprofile_missing_cadence_is_reported(self) -> None:
        text = edit_all(real_reprofile(), "59.7275", "59.7")
        findings = gate.check_reprofile(text)
        self.assertTrue(any("missing phrase '59.7275'" in finding
                            for finding in findings))

    def test_jsmolka_wrong_count_is_reported(self) -> None:
        text = edit(real_jsmolka(), "| 91 |", "| 92 |")
        findings = gate.check_jsmolka(text)
        self.assertTrue(any("missing phrase '91'" in finding
                            for finding in findings))

    def test_jsmolka_missing_stop_phrase_is_reported(self) -> None:
        text = edit_all(real_jsmolka(),
                        "passed before a named profile stop",
                        "passed before a stop")
        findings = gate.check_jsmolka(text)
        self.assertTrue(any("missing phrase 'passed before a named profile stop'"
                            in finding for finding in findings))

    def test_jsmolka_full_suite_claim_is_reported(self) -> None:
        text = append(real_jsmolka(), "The suite passes.")
        findings = gate.check_jsmolka(text)
        self.assertTrue(any("full-suite claim" in finding for finding in findings))

    def test_jsmolka_64_hex_digest_is_reported(self) -> None:
        text = append(real_jsmolka(), "digest " + "a" * 64)
        findings = gate.check_jsmolka(text)
        self.assertTrue(any("a 64-hex digest" in finding for finding in findings))

    def test_jsmolka_private_path_is_reported(self) -> None:
        text = append(real_jsmolka(), "/private/evidence/run.json")
        findings = gate.check_jsmolka(text)
        self.assertTrue(any("/private/ path" in finding for finding in findings))

    def test_libfuturo_adoption_claim_is_reported(self) -> None:
        text = append(real_libfuturo(), "libfuturo adopts the Gamebloke core.")
        findings = gate.check_libfuturo(text)
        self.assertTrue(any("adoption claim" in finding for finding in findings))

    def test_libfuturo_malformed_head_is_reported(self) -> None:
        text = edit(real_libfuturo(),
                    "libfuturo_head: 73bc051596985eb1532ed2398e24a49bbe1a9be6",
                    "libfuturo_head: not-a-commit")
        findings = gate.check_libfuturo(text)
        self.assertTrue(any("libfuturo_head is not 40 lowercase hex" in finding
                            for finding in findings))

    def test_libfuturo_drifted_head_is_reported(self) -> None:
        text = edit(real_libfuturo(),
                    "libfuturo_head: 73bc051596985eb1532ed2398e24a49bbe1a9be6",
                    "libfuturo_head: " + "0" * 40)
        findings = gate.check_libfuturo(text)
        self.assertTrue(any("libfuturo_head is" in finding
                            and "expected" in finding
                            for finding in findings))

    def test_libfuturo_drifted_archive_tip_is_reported(self) -> None:
        text = edit(real_libfuturo(),
                    "archive_tip: 614d1c1082e59112699e5115d4cd92c2949558a3",
                    "archive_tip: " + "1" * 40)
        findings = gate.check_libfuturo(text)
        self.assertTrue(any("archive_tip is" in finding
                            and "expected" in finding
                            for finding in findings))

    def test_libfuturo_wrong_link_is_reported(self) -> None:
        text = edit(real_libfuturo(), "link: none", "link: libfuturo")
        findings = gate.check_libfuturo(text)
        self.assertTrue(any("link is" in finding for finding in findings))

    def test_libfuturo_64_hex_digest_is_reported(self) -> None:
        text = append(real_libfuturo(), "digest " + "b" * 64)
        findings = gate.check_libfuturo(text)
        self.assertTrue(any("a 64-hex digest" in finding for finding in findings))

    def test_libfuturo_missing_conversion_literal_is_reported(self) -> None:
        text = edit_all(real_libfuturo(), "115,200", "115200")
        findings = gate.check_libfuturo(text)
        self.assertTrue(any("missing phrase '115,200'" in finding
                            for finding in findings))


class ArchiveRestoreTests(unittest.TestCase):
    def test_real_archive_passes(self) -> None:
        self.assertEqual(gate.check_archive_restore(), [])

    def test_private_path_in_archive_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "note.md").write_text(
                "under /private/var/tmp/run\n", encoding="utf-8")
            findings = gate.check_archive_restore(root)
            self.assertTrue(any("/private/ path" in finding
                                for finding in findings))

    def test_home_path_in_archive_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "note.md").write_text(
                "under /" + "Users/owner/build\n", encoding="utf-8")
            findings = gate.check_archive_restore(root)
            self.assertTrue(any("home path" in finding for finding in findings))

    def test_negated_bios_bytes_prose_passes(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "note.md").write_text(
                "a ROM-only diagnostic with no BIOS bytes\n", encoding="utf-8")
            self.assertEqual(gate.check_archive_restore(root), [])

    def test_missing_archive_directory_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            findings = gate.check_archive_restore(Path(directory) / "absent")
            self.assertTrue(any("missing" in finding for finding in findings))


class DocsTests(unittest.TestCase):
    def test_real_docs_pass(self) -> None:
        for path in gate.DEFAULT_DOCS_PATHS:
            self.assertEqual(gate.check_docs(path.read_text(encoding="utf-8")), [],
                             str(path))

    def test_docs_overclaim_is_reported(self) -> None:
        findings = gate.check_docs(
            "This emulator is compatible with every commercial game.")
        self.assertTrue(any("assertive overclaim" in finding
                            for finding in findings))

    def test_docs_negated_non_claim_is_not_reported(self) -> None:
        self.assertEqual(
            gate.check_docs(
                "There is no compatibility, accuracy, playability, real-time "
                "behavior, or presentation claim."),
            [])


class ValidateTests(unittest.TestCase):
    def test_missing_record_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            findings = gate.validate(Path(tmp) / gate.RECORD_NAME, PROFILE_PATH)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_missing_profile_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            findings = gate.validate(RECORD_PATH, Path(tmp) / gate.PROFILE_NAME)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_missing_lane_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            lanes = [(gate.REPROFILE_NAME,
                      Path(tmp) / gate.REPROFILE_NAME)]
            findings = gate.validate(RECORD_PATH, PROFILE_PATH, lanes)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_mutated_temp_record_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            path = Path(tmp) / gate.RECORD_NAME
            path.write_text(edit(real_record(), "owned synthetic ROMs",
                                 "owned ROMs"), encoding="utf-8")
            findings = gate.validate(path, PROFILE_PATH)
            self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_clean_temp_copy_passes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            path = Path(tmp) / gate.RECORD_NAME
            path.write_text(real_record(), encoding="utf-8")
            self.assertEqual(gate.validate(path, PROFILE_PATH), [])

    def test_docs_overclaim_in_validate_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            docs = Path(tmp) / "temp.md"
            docs.write_text("This emulator is fully playable.", encoding="utf-8")
            findings = gate.validate(RECORD_PATH, PROFILE_PATH, None, [docs])
            self.assertTrue(any("assertive overclaim" in finding
                                for finding in findings))


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_inputs(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(gate.main([]), 0)
        self.assertIn("phase55-evidence ok", out.getvalue())

    def test_main_fails_on_a_mutated_record_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            path = Path(tmp) / gate.RECORD_NAME
            path.write_text(edit(real_record(), "owned synthetic ROMs",
                                 "owned ROMs"), encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(["--record", str(path)]), 2)
            self.assertIn("phase55-evidence:", err.getvalue())

    def test_main_fails_on_a_mutated_lane_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            path = Path(tmp) / gate.JSMOLKA_NAME
            path.write_text(append(real_jsmolka(), "The suite passes."),
                            encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(["--jsmolka", str(path)]), 2)
            self.assertIn("full-suite claim", err.getvalue())

    def test_main_fails_on_a_docs_overclaim(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            docs = Path(tmp) / "temp.md"
            docs.write_text("The core runs in real time.", encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(["--docs", str(docs)]), 2)
            self.assertIn("assertive overclaim", err.getvalue())

    def test_docs_flag_adds_to_the_default_docs_set(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p55-evidence-") as tmp:
            default_docs = Path(tmp) / "default.md"
            default_docs.write_text(
                "This emulator is fully playable.", encoding="utf-8")
            explicit = Path(tmp) / "explicit.md"
            explicit.write_text("Clean prose with no claim.", encoding="utf-8")
            original = gate.DEFAULT_DOCS_PATHS
            gate.DEFAULT_DOCS_PATHS = (default_docs,)
            try:
                err = io.StringIO()
                with contextlib.redirect_stderr(err), \
                        contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(gate.main(["--docs", str(explicit)]), 2)
                self.assertIn("assertive overclaim", err.getvalue())
            finally:
                gate.DEFAULT_DOCS_PATHS = original


if __name__ == "__main__":
    unittest.main()
