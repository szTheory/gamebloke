"""Hermetic tests for the Phase 63 invalid-argument diagnosis record gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record and mutate in-memory copies. Each mutation must fail with a
finding that names its own rule. Variants that need an outcome other than the
recorded one are built in memory.
"""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import phase63_diagnosis as diagnosis

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()


DIGEST = "deadbeef" * 8
FORMER = "invalid-argument at pc 0x0808F520 instruction 0x0000C307"


def real() -> str:
    return diagnosis.DEFAULT_DIAGNOSIS_PATH.read_text(encoding="utf-8")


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


def header(text: str, key: str, value: str) -> str:
    out, count = re.subn(r"(?m)^%s: .+$" % key, "%s: %s" % (key, value),
                         text, count=1)
    assert count == 1, key
    return out


def replay_cell(text: str, build: str, column: str, value: str) -> str:
    lines = text.split("\n")
    index = diagnosis.REPLAY_HEADER.index(column)
    for number, line in enumerate(lines):
        if line.startswith("| %s |" % build):
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            assert len(cells) == len(diagnosis.REPLAY_HEADER), line
            cells[index] = value
            lines[number] = "| " + " | ".join(cells) + " |"
            return "\n".join(lines)
    raise AssertionError("no replay row for " + build)


def advanced_variant() -> str:
    """The record as an advanced outcome, whatever the real run produced."""
    text = header(header(real(), "local_replay", "advanced"), "status", "fixed")
    text = replay_cell(text, "pre-fix", "guest_stop_reason", FORMER)
    return replay_cell(text, "post-fix", "guest_stop_reason", "none")


class Phase63RecordCase(unittest.TestCase):
    def assert_rule(self, text: str, rule: str) -> None:
        findings = diagnosis.check_diagnosis(text)
        self.assertTrue(any(rule in finding for finding in findings),
                        "expected %r in %r" % (rule, findings))


class RecordTests(Phase63RecordCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(diagnosis.check_diagnosis(real()), [])

    def test_advanced_variant_passes(self) -> None:
        self.assertEqual(diagnosis.check_diagnosis(advanced_variant()), [])

    def test_owned_control_ids_are_allowed(self) -> None:
        text = real() + (
            "\nOwned guests: synthetic-control-dma-source-control-refusal, "
            "synthetic-control-dma-hblank-reload and synthetic-control-pass.\n")
        self.assertEqual(diagnosis.check_diagnosis(text), [])

    def test_inserted_owner_observed_row(self) -> None:
        text = real() + (
            "\n| owner-observed | golden-sun-usa-europe | advanced |\n")
        self.assert_rule(text, "owner-observed content")

    def test_private_path(self) -> None:
        self.assert_rule(real() + "\nevidence: /private/evidence.json\n",
                         "private content: /private/ path")

    def test_home_path(self) -> None:
        self.assert_rule(real() + "\nevidence: /Us" "ers/someone/x\n",
                         "private content: home path")

    def test_content_file_name(self) -> None:
        self.assert_rule(real() + "\nSomething (USA).gba\n",
                         "private content: content or save file name")

    def test_content_name_with_region_tag(self) -> None:
        self.assert_rule(real() + "\nSome Title (USA, Europe)\n",
                         "private content: content name with a region tag")

    def test_digest(self) -> None:
        self.assert_rule(real() + "\nsha256: " + DIGEST + "\n",
                         "private content: a 64-hex digest")

    def test_overclaim(self) -> None:
        self.assert_rule(real() + "\nThis core is fully compatible.\n",
                         "assertive overclaim")

    def test_missing_ceiling_sentences(self) -> None:
        for phrase in diagnosis.CEILING_PHRASES:
            pattern = r"\s+".join(map(re.escape, phrase.split()))
            text, count = re.subn(pattern, "removed", real(),
                                  flags=re.IGNORECASE)
            self.assertGreaterEqual(count, 1, phrase)
            self.assert_rule(text, "missing evidence-ceiling sentence")

    def test_claims_other_than_none(self) -> None:
        self.assert_rule(header(real(), "claims", "playable"), "claims is")

    def test_wrong_schema(self) -> None:
        self.assert_rule(
            header(real(), "schema",
                   "gamebloke.phase63-invalid-argument-diagnosis/2"),
            "schema is")

    def test_status_outside_vocabulary(self) -> None:
        self.assert_rule(header(real(), "status", "done"),
                         "status is outside the vocabulary")

    def test_local_replay_outside_vocabulary(self) -> None:
        self.assert_rule(header(real(), "local_replay", "passed"),
                         "local_replay is outside the vocabulary")

    def test_unadvanced_replay_with_status_fixed(self) -> None:
        for value in ("still-refused", "not-reproduced-locally", "blocked"):
            text = header(header(real(), "local_replay", value),
                          "status", "fixed")
            self.assert_rule(
                text, "local_replay %s requires status named-limitation" % value)

    def test_advanced_without_pre_fix_row(self) -> None:
        self.assert_rule(drop_line(advanced_variant(), "| pre-fix |"),
                         "needs a pre-fix replay row")

    def test_advanced_without_former_stop_on_pre_fix(self) -> None:
        self.assert_rule(
            replay_cell(advanced_variant(), "pre-fix", "guest_stop_reason",
                        "none"),
            "did not reproduce the former stop")

    def test_advanced_with_post_fix_stop(self) -> None:
        self.assert_rule(
            replay_cell(advanced_variant(), "post-fix", "guest_stop_reason",
                        FORMER),
            "post-fix stop contradicts advanced")

    def test_advanced_without_running_past_pre_fix(self) -> None:
        for frames in ("0", "660", "unknown"):
            self.assert_rule(
                replay_cell(advanced_variant(), "post-fix", "frames_run",
                            frames),
                "post-fix did not run past the pre-fix run")

    def test_replay_row_not_admitted(self) -> None:
        for build in ("pre-fix", "post-fix"):
            self.assert_rule(
                replay_cell(advanced_variant(), build, "loader_admission",
                            "refused"),
                "a replay row was not admitted")

    def test_replay_rows_naming_one_commit(self) -> None:
        for commit in ("1234567", "1234567890ab"):
            text = replay_cell(advanced_variant(), "pre-fix", "commit",
                               "1234567")
            self.assert_rule(
                replay_cell(text, "post-fix", "commit", commit),
                "pre-fix and post-fix name the same commit")

    def test_advanced_with_unadvanced_route_row(self) -> None:
        for cell in ("refused", "unknown", ""):
            self.assert_rule(
                edit(advanced_variant(), "| no stop in 6000 frames |",
                     "| %s |" % cell),
                "route post_fix contradicts advanced")

    def test_incomplete_route_row(self) -> None:
        prefix = ("| %s | bus-write | 0x040000B8 | 4 | 0xA6600001 |"
                  % diagnosis.ALIAS)
        text, count = re.subn(r"(?m)^%s.*$" % re.escape(prefix), prefix,
                              advanced_variant())
        self.assertEqual(count, 1)
        self.assert_rule(
            text, "attribution row %s is incomplete" % diagnosis.ALIAS)

    def test_advanced_without_proven_save_access(self) -> None:
        self.assert_rule(
            edit(advanced_variant(), "outcome: proven", "outcome: blocked"),
            "needs a proven save-access proof")

    def test_missing_save_access_line(self) -> None:
        self.assert_rule(drop_line(real(), "- enforcement:"),
                         "save-access proof lacks the enforcement line")

    def test_missing_observation_column(self) -> None:
        for column in ("loader_admission", "guest_stop_reason", "frame_status",
                       "presentation"):
            self.assert_rule(edit(real(), " %s |" % column, " other |"),
                             "local replay table header")

    def test_presentation_claimed(self) -> None:
        self.assert_rule(
            replay_cell(real(), "post-fix", "presentation", "shown"),
            "presentation must be not-observed")

    def test_missing_blocking_human_row(self) -> None:
        self.assert_rule(drop_line(real(), "| Deck retest |"),
                         "missing blocking-human Deck retest row")

    def test_named_limitation_without_section(self) -> None:
        text = header(header(real(), "local_replay", "still-refused"),
                      "status", "named-limitation")
        text = text.replace("## Named limitation", "## Other")
        self.assert_rule(text, "needs a Named limitation section")

    def test_changed_attribution_address(self) -> None:
        for fixture in ("synthetic-control-dma-source-control-refusal",
                        "synthetic-control-dma-hblank-reload"):
            prefix = "| %s | bus-write | " % fixture
            self.assert_rule(
                edit(real(), prefix + "0x040000B8", prefix + "0x040000BC"),
                "attribution row " + fixture)

    def test_widening_claim(self) -> None:
        self.assert_rule(
            real() + "\nThe destination windows were widened.\n",
            "destination widening claim")


class CommandTests(unittest.TestCase):
    def test_main_passes_on_the_real_record(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(diagnosis.main([]), 0)
        self.assertIn("phase63-diagnosis ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p63-") as tmp:
            path = Path(tmp) / diagnosis.DIAGNOSIS_NAME
            path.write_text(header(real(), "claims", "playable"),
                            encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(
                    diagnosis.main(["--diagnosis", str(path)]), 2)
            self.assertIn("phase63-diagnosis:", err.getvalue())

    def test_missing_file_is_reported(self) -> None:
        findings = diagnosis.validate(Path("no-such-record.md"))
        self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_main_skips_without_the_planning_submodule(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p63-") as tmp:
            out = io.StringIO()
            with mock.patch.object(planning_guard, "PLANNING",
                                   Path(tmp) / "absent"), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(diagnosis.main([]), 0)
            self.assertIn("skipped", out.getvalue())


if __name__ == "__main__":
    unittest.main()
