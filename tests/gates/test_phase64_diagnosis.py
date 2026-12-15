"""Hermetic tests for the Phase 64 post-Start diagnosis record gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record and mutate in-memory copies. Each mutation must fail with a
finding that names its own rule. Outcomes other than the recorded one are
built in memory.
"""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import planning_guard

import phase64_diagnosis as diagnosis


def setUpModule() -> None:
    if not planning_guard.planning_available():
        print("SKIPPED: private planning submodule is not checked out",
              flush=True)
    planning_guard.require_planning()


DIGEST = "deadbeef" * 8
STALL_PREFIXES = tuple("- %s:" % name for name in diagnosis.STALL_FACTS)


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


def run_cells(text: str, **values: str) -> str:
    """Set cells of the last row of the Runs table."""
    head, rest = text.split("\n## Runs\n", 1)
    lines = rest.split("\n")
    end = next((i for i, line in enumerate(lines)
                if line.startswith("## ")), len(lines))
    rows = [i for i in range(end) if lines[i].startswith("|")]
    number = rows[-1]
    cells = [cell.strip() for cell in lines[number].strip("|").split("|")]
    assert len(cells) == len(diagnosis.RUNS_HEADER), lines[number]
    for column, value in values.items():
        cells[diagnosis.RUNS_HEADER.index(column)] = value
    lines[number] = "| " + " | ".join(cells) + " |"
    return head + "\n## Runs\n" + "\n".join(lines)


def outcome(local_run: str, cls: str, *, stopped: str = "false",
            sustained: str = "true", after: str = "0",
            uniform: str = "true", run_class: str = "unclassified") -> str:
    """The real record rewritten as one outcome of the last run."""
    text = real()
    status = "classified" if local_run == "classified" else "named-limitation"
    for key, value in (("status", status), ("local_run", local_run),
                       ("class", cls), ("bound_frames", "3600"),
                       ("min_blank_frames", "300"),
                       ("blank_sustained", sustained),
                       ("new_content_after_blank", after),
                       ("final_uniform", uniform),
                       ("stopped_before_anchor", stopped)):
        text = header(text, key, value)
    onset = "1000" if sustained == "true" else "none"
    text = run_cells(text, bound_frames="3600", stopped_before_anchor=stopped,
                     onset_frame_absolute=onset, new_content_after=after,
                     final_uniform=uniform, **{"class": run_class})
    if status == "named-limitation" and "\n## Named limitation\n" not in text:
        text += "\n## Named limitation\n\nNot classified.\n"
    if "\n## Stall facts\n" in text and not all(
            re.search(r"(?m)^%s" % re.escape(p), text) for p in STALL_PREFIXES):
        text = edit(text, "\n## Stall facts\n", "\n## Stall facts\n\n" + "".join(
            "%s not distinguished.\n" % p for p in STALL_PREFIXES))
    return text


def stall() -> str:
    return outcome("classified", "guest-stall", run_class="guest-stall")


def slow() -> str:
    return outcome("classified", "slow-progress", after="2", uniform="false",
                   run_class="slow-progress")


def stop() -> str:
    return outcome("classified", "named-stop", uniform="false",
                   run_class="named-stop")


class Phase64RecordCase(unittest.TestCase):
    def assert_rule(self, text: str, rule: str) -> None:
        findings = diagnosis.check_diagnosis(text)
        self.assertTrue(any(rule in finding for finding in findings),
                        "expected %r in %r" % (rule, findings))


class RecordTests(Phase64RecordCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(diagnosis.check_diagnosis(real()), [])

    def test_each_outcome_variant_passes(self) -> None:
        variants = {
            "guest-stall": stall(),
            "slow-progress": slow(),
            "named-stop": stop(),
            "old screen returned": outcome("different-observation", "none",
                                           uniform="false"),
            "no sustained blank": outcome(
                "different-observation", "none", sustained="false",
                after="none", uniform="false"),
        }
        for name, text in variants.items():
            with self.subTest(name):
                self.assertEqual(diagnosis.check_diagnosis(text), [])

    def test_private_path(self) -> None:
        self.assert_rule(real() + "\nevidence: /private/evidence.json\n",
                         "private content: /private/ path")

    def test_content_and_save_file_names(self) -> None:
        for name in ("Something.gba", "Something.sav"):
            self.assert_rule(real() + "\n" + name + "\n",
                             "private content: content or save file name")

    def test_digest(self) -> None:
        self.assert_rule(real() + "\nsha256: " + DIGEST + "\n",
                         "private content: a 64-hex digest")

    def test_inserted_owner_observed_row(self) -> None:
        self.assert_rule(
            real() + "\n| owner-observed | owner-title-a | black |\n",
            "owner-observed content")

    def test_overclaim(self) -> None:
        self.assert_rule(real() + "\nThis core is fully compatible.\n",
                         "assertive overclaim")

    def test_hung_or_frozen(self) -> None:
        for word in ("hung", "frozen"):
            self.assert_rule(real() + "\nThe guest is %s.\n" % word,
                             "unsupported state word")

    def test_claims_other_than_none(self) -> None:
        self.assert_rule(header(real(), "claims", "playable"), "claims is")

    def test_input_route_other_than_stand_in(self) -> None:
        self.assert_rule(header(real(), "input_route", "owner"),
                         "input_route is")

    def test_missing_ceiling_sentences(self) -> None:
        for phrase in diagnosis.CEILING_PHRASES:
            pattern = r"\s+".join(map(re.escape, phrase.split()))
            text, count = re.subn(pattern, "removed", real(),
                                  flags=re.IGNORECASE)
            self.assertGreaterEqual(count, 1, phrase)
            self.assert_rule(text, "missing evidence-ceiling sentence")

    def test_class_outside_vocabulary(self) -> None:
        self.assert_rule(header(stall(), "class", "deadlock"),
                         "class is outside the vocabulary")

    def test_class_without_a_bound(self) -> None:
        self.assert_rule(header(stall(), "bound_frames", "none"),
                         "a class needs a bound")

    def test_guest_stall_without_stall_facts(self) -> None:
        for prefix in STALL_PREFIXES:
            self.assert_rule(drop_line(stall(), prefix),
                             "guest-stall needs the stall fact")

    def test_classified_without_sustained_blank(self) -> None:
        self.assert_rule(header(stall(), "blank_sustained", "false"),
                         "classified needs a sustained blank")

    def test_classified_with_short_blank_minimum(self) -> None:
        self.assert_rule(header(stall(), "min_blank_frames", "299"),
                         "needs min_blank_frames of at least 300")

    def test_unclassified_with_short_blank_minimum(self) -> None:
        text = outcome("different-observation", "none", sustained="false",
                       after="none", uniform="false")
        self.assert_rule(header(text, "min_blank_frames", "1"),
                         "needs min_blank_frames of at least 300")

    def test_guest_stall_with_unsampled_frames(self) -> None:
        self.assert_rule(run_cells(stall(), unsampled="500"),
                         "guest-stall needs no unsampled frames")

    def test_guest_stall_short_of_its_bound(self) -> None:
        for completed in ("3", "3599", "none"):
            self.assert_rule(run_cells(stall(), frames_completed=completed),
                             "guest-stall needs frames_completed at the bound")

    def test_guest_stall_without_final_uniform(self) -> None:
        self.assert_rule(header(stall(), "final_uniform", "false"),
                         "guest-stall needs final_uniform true")

    def test_guest_stall_with_new_content(self) -> None:
        self.assert_rule(header(stall(), "new_content_after_blank", "1"),
                         "guest-stall needs no new content")

    def test_slow_progress_without_new_content(self) -> None:
        self.assert_rule(header(slow(), "new_content_after_blank", "0"),
                         "slow-progress needs new content")

    def test_classified_stopped_before_anchor(self) -> None:
        self.assert_rule(header(stall(), "stopped_before_anchor", "true"),
                         "classified cannot stop before the anchor")

    def test_unclassified_with_a_class(self) -> None:
        for local_run in ("different-observation", "blocked"):
            text = header(outcome(local_run, "none", uniform="false"),
                          "class", "guest-stall")
            self.assert_rule(text, "%s requires class none" % local_run)
            text = header(outcome(local_run, "none", uniform="false"),
                          "status", "classified")
            self.assert_rule(
                text, "%s requires status named-limitation" % local_run)

    def test_qualified_stall_recorded_as_different(self) -> None:
        self.assert_rule(outcome("different-observation", "none"),
                         "a qualified run must be classified")

    def test_classified_without_proven_save_access(self) -> None:
        self.assert_rule(edit(stall(), "outcome: proven", "outcome: blocked"),
                         "needs a proven save-access proof")

    def test_header_disagrees_with_run_row(self) -> None:
        self.assert_rule(run_cells(stall(), new_content_after="3"),
                         "new_content_after_blank differs from the run row")

    def test_named_stop_row_under_another_class(self) -> None:
        for text in (run_cells(stall(), **{"class": "named-stop"}),
                     outcome("different-observation", "none", uniform="false",
                             run_class="named-stop")):
            self.assert_rule(text, "a named stop in the run row must be the "
                                   "recorded class")

    def test_unqualified_named_stop_stays_unclassed(self) -> None:
        for text in (
                outcome("different-observation", "none", sustained="false",
                        after="none", uniform="false",
                        run_class="named-stop"),
                outcome("different-observation", "none", stopped="true",
                        uniform="false", run_class="named-stop")):
            self.assertEqual(diagnosis.check_diagnosis(text), [])

    def test_missing_blocking_human_row(self) -> None:
        self.assert_rule(drop_line(real(), "| Deck retest |"),
                         "missing blocking-human Deck retest row")

    def test_missing_report_step(self) -> None:
        self.assert_rule(
            real().replace("docs/feedback.md", "elsewhere"),
            "open gate lacks the progress report step")

    def test_named_limitation_without_section(self) -> None:
        text = outcome("different-observation", "none", uniform="false")
        self.assert_rule(edit(text, "## Named limitation", "## Other"),
                         "needs a Named limitation section")


class CommandTests(unittest.TestCase):
    def test_main_passes_on_the_real_record(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(diagnosis.main([]), 0)
        self.assertIn("phase64-diagnosis ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p64-") as tmp:
            path = Path(tmp) / diagnosis.DIAGNOSIS_NAME
            path.write_text(header(real(), "claims", "playable"),
                            encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(
                    diagnosis.main(["--diagnosis", str(path)]), 2)
            self.assertIn("phase64-diagnosis:", err.getvalue())

    def test_missing_file_is_reported(self) -> None:
        findings = diagnosis.validate(Path("no-such-record.md"))
        self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_main_skips_without_the_planning_submodule(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p64-") as tmp:
            out = io.StringIO()
            with mock.patch.object(planning_guard, "PLANNING",
                                   Path(tmp) / "absent"), \
                    contextlib.redirect_stdout(out):
                self.assertEqual(diagnosis.main([]), 0)
            self.assertIn("skipped", out.getvalue())


if __name__ == "__main__":
    unittest.main()
