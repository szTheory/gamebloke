"""Hermetic tests for the v14.0 evidence-ceiling and `agb` v16 profile gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record, profile and docs, and mutate temp copies to prove the gate can
go red on a missing required phrase, each assertive overclaim form, a changed
profile version, a changed profile hash, a missing file, and a docs overclaim.
"""

from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import phase49_evidence as gate

RECORD_PATH = gate.DEFAULT_RECORD_PATH
PROFILE_PATH = gate.DEFAULT_PROFILE_PATH


def real_record() -> str:
    return RECORD_PATH.read_text(encoding="utf-8")


def real_profile() -> bytes:
    return PROFILE_PATH.read_bytes()


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


def overclaim(label: str) -> str:
    """Append one assertive sentence and return the mutated record text."""
    return real_record() + "\n" + label + "\n"


class RecordTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(gate.check_record(real_record()), [])

    def test_missing_ceiling_phrase_is_reported(self) -> None:
        text = edit(real_record(), "one build/host", "one build")
        findings = gate.check_record(text)
        self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_missing_non_claim_phrase_is_reported(self) -> None:
        text = edit(real_record(), "no Nintendo BIOS equivalence, ", "")
        findings = gate.check_record(text)
        self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_assertive_compatibility_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The core is compatible with commercial games."))
        self.assertTrue(any("assertive overclaim: compatibility" in finding
                            for finding in findings))

    def test_assertive_playability_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The game is fully playable."))
        self.assertTrue(any("assertive overclaim: playability" in finding
                            for finding in findings))

    def test_assertive_accuracy_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The emulator is cycle-accurate."))
        self.assertTrue(any("assertive overclaim: accuracy" in finding
                            for finding in findings))

    def test_assertive_real_time_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The core runs in real time."))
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

    def test_noun_form_accuracy_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The record claims hardware accuracy."))
        self.assertTrue(any("assertive overclaim: accuracy" in finding
                            for finding in findings))

    def test_stacked_modifier_compatibility_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The core is now fully compatible with commercial games."))
        self.assertTrue(any("assertive overclaim: compatibility" in finding
                            for finding in findings))

    def test_stacked_modifier_playability_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The game is now fully playable."))
        self.assertTrue(any("assertive overclaim: playability" in finding
                            for finding in findings))

    def test_hyphenated_hardware_accuracy_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The emulator is hardware-accurate."))
        self.assertTrue(any("assertive overclaim: accuracy" in finding
                            for finding in findings))

    def test_real_time_speed_claim_is_reported(self) -> None:
        findings = gate.check_record(
            overclaim("The core runs at real-time speed."))
        self.assertTrue(any("assertive overclaim: real-time execution" in finding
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

    def test_invalid_json_is_reported(self) -> None:
        findings = gate.check_profile(b"{not json")
        self.assertTrue(any("not valid JSON" in finding for finding in findings))

    def test_profile_schema_change_is_reported(self) -> None:
        document = json.loads(real_profile().decode("utf-8"))
        document["schema"] = "gamebloke.profile/2"
        findings = gate.check_profile(json.dumps(document).encode("utf-8"))
        self.assertTrue(any("schema" in finding for finding in findings))

    def test_profile_top_level_not_object_is_reported(self) -> None:
        findings = gate.check_profile(json.dumps([1, 2, 3]).encode("utf-8"))
        self.assertTrue(any("top level is not an object" in finding
                            for finding in findings))


class DocsTests(unittest.TestCase):
    def test_docs_overclaim_is_reported(self) -> None:
        findings = gate.check_docs(
            "This emulator is compatible with every commercial game.")
        self.assertTrue(any("assertive overclaim" in finding for finding in findings))

    def test_docs_negated_non_claim_is_not_reported(self) -> None:
        self.assertEqual(
            gate.check_docs(
                "There is no compatibility, accuracy, playability, real-time "
                "behavior, or presentation claim."),
            [])

    def test_docs_noun_form_claim_is_reported(self) -> None:
        findings = gate.check_docs(
            "This milestone claims full compatibility with commercial games.")
        self.assertTrue(any("assertive overclaim: compatibility" in finding
                            for finding in findings))

    def test_docs_negated_bios_equivalence_is_not_reported(self) -> None:
        self.assertEqual(
            gate.check_docs("This is not a Nintendo BIOS equivalent."), [])

    def test_real_docs_pass(self) -> None:
        for path in gate.DEFAULT_DOCS_PATHS:
            self.assertEqual(gate.check_docs(path.read_text(encoding="utf-8")), [],
                             str(path))


class ValidateTests(unittest.TestCase):
    def test_missing_record_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p49-evidence-") as tmp:
            findings = gate.validate(Path(tmp) / gate.RECORD_NAME, PROFILE_PATH)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_missing_profile_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p49-evidence-") as tmp:
            findings = gate.validate(RECORD_PATH, Path(tmp) / gate.PROFILE_NAME)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_mutated_temp_record_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p49-evidence-") as tmp:
            path = Path(tmp) / gate.RECORD_NAME
            path.write_text(edit(real_record(), "one build/host", "one build"),
                            encoding="utf-8")
            findings = gate.validate(path, PROFILE_PATH)
            self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_clean_temp_copy_passes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p49-evidence-") as tmp:
            path = Path(tmp) / gate.RECORD_NAME
            path.write_text(real_record(), encoding="utf-8")
            self.assertEqual(gate.validate(path, PROFILE_PATH), [])

    def test_docs_overclaim_in_validate_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p49-evidence-") as tmp:
            docs = Path(tmp) / "temp.md"
            docs.write_text("This emulator is fully playable.", encoding="utf-8")
            findings = gate.validate(RECORD_PATH, PROFILE_PATH, [docs])
            self.assertTrue(any("assertive overclaim" in finding
                                for finding in findings))


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_inputs(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(gate.main([]), 0)
        self.assertIn("phase49-evidence ok", out.getvalue())

    def test_main_fails_on_a_mutated_record_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p49-evidence-") as tmp:
            path = Path(tmp) / gate.RECORD_NAME
            path.write_text(edit(real_record(), "one build/host", "one build"),
                            encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(["--record", str(path)]), 2)
            self.assertIn("phase49-evidence:", err.getvalue())

    def test_main_fails_on_a_docs_overclaim(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p49-evidence-") as tmp:
            docs = Path(tmp) / "temp.md"
            docs.write_text("The core runs in real time.", encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(gate.main(["--docs", str(docs)]), 2)
            self.assertIn("assertive overclaim", err.getvalue())

    def test_docs_flag_adds_to_the_default_docs_set(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p49-evidence-") as tmp:
            default_docs = Path(tmp) / "default.md"
            default_docs.write_text(
                "This emulator is fully playable.", encoding="utf-8")
            explicit = Path(tmp) / "explicit.md"
            explicit.write_text("Clean prose with no claim.", encoding="utf-8")
            original = gate.DEFAULT_DOCS_PATHS
            gate.DEFAULT_DOCS_PATHS = (default_docs,)
            try:
                err = io.StringIO()
                with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(gate.main(["--docs", str(explicit)]), 2)
                self.assertIn("assertive overclaim", err.getvalue())
            finally:
                gate.DEFAULT_DOCS_PATHS = original


if __name__ == "__main__":
    unittest.main()
