"""Hermetic tests for the Phase 66 Deck retest record gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record and mutate in-memory copies; the observed fixture is built in
memory and never written. Each control changes one input from a passing
fixture and must fail with a finding that names its own rule.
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

import phase66_retest as retest


def setUpModule() -> None:
    if not planning_guard.planning_available():
        print("SKIPPED: private planning submodule is not checked out",
              flush=True)
    planning_guard.require_planning()


DIGEST = "deadbeef" * 8
ROWS = (
    "| golden-sun-usa-europe | named-stop | dma-unit-refusal | 0x08001000 | yes |",
    "| owner-title-a | reached-frame | owner-observed-fresh-frame | none"
    " | not-applicable |",
    "| owner-title-b | named-stop | unsupported-hle-swi | 0x0805DCC4 | no |",
)
OWNER_FRAME = {
    "frame01": "not-observed", "frame01_class": "none",
    "frame01_core_class": "null", "frame01_report": "close",
    "frame01_window_frames": "3600", "frame01_sustained_blank": "false",
    "frame01_new_content_after_blank": "0", "frame01_final_uniform": "false",
    "frame01_unsampled": "0",
}


def live_record() -> str:
    return retest.DEFAULT_RECORD_PATH.read_text(encoding="utf-8")


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


def header(text: str, key: str, value: str) -> str:
    out, count = re.subn(r"(?m)^%s: .+$" % key, "%s: %s" % (key, value),
                         text, count=1)
    assert count == 1, key
    return out


def template() -> str:
    """Reuse the tracked layout without carrying the owner's rows into tests."""
    text = live_record()
    values = dict.fromkeys(retest.OWNER_FIELDS, "<owner fills>")
    values.update(dict.fromkeys(retest.FRAME01_FIELDS, "n/a"))
    values.update(status="blocking-human", frame01="pending", frame01_class="none")
    for key, value in values.items():
        text = header(text, key, value)
    text = re.sub(r"(?m)^\| (?:golden-sun-usa-europe|owner-title-[a-e]) \|.*\n", "", text)
    return re.sub(r"(?m)^- (?:golden-sun-usa-europe|owner-title-[a-e]):.*\n", "", text)


def observed(rows=ROWS, **overrides: str) -> str:
    """The real template as an observed record, in memory only."""
    text = template()
    values = {
        "status": "observed", "host": "test deck",
        "retroarch_version": "test frontend",
        "core_version": "v0.3.0-alpha.3",
        "save_evidence": "test directories empty",
    }
    values.update(OWNER_FRAME)
    values.update(overrides)
    for key, value in values.items():
        text = header(text, key, value)
    return edit(text, "| --- | --- | --- | --- | --- |\n",
                "| --- | --- | --- | --- | --- |\n" + "\n".join(rows) + "\n")


class RetestCase(unittest.TestCase):
    def assert_rule(self, text: str, rule: str) -> None:
        findings = retest.check_record(text)
        self.assertTrue(any(rule in finding for finding in findings),
                        "expected %r in %r" % (rule, findings))

    def assert_clean(self, text: str) -> None:
        self.assertEqual(retest.check_record(text), [])


class PassingTests(RetestCase):
    def test_live_record_passes(self) -> None:
        self.assert_clean(live_record())

    def test_template_passes(self) -> None:
        self.assert_clean(template())

    def test_observed_fixture_passes(self) -> None:
        self.assert_clean(observed())

    def test_optional_row_passes(self) -> None:
        extra = "| owner-title-c | named-stop | dma-unit-refusal | 0x080321D4 | no |"
        self.assert_clean(observed(ROWS + (extra,)))


class HeaderTests(RetestCase):
    def test_missing_key(self) -> None:
        self.assert_rule(edit(template(), "claims: none\n", ""), "missing required key")

    def test_wrong_fixed_values(self) -> None:
        for key, value in (("build_tag", "v0.3.0-alpha.1"),
                           ("build_tag", "v0.3.0-alpha.2"),
                           ("profile_version", "7"), ("close_04", "done"),
                           ("claims", "compat"),
                           ("presentation_claim", "observed")):
            with self.subTest(key=key):
                self.assert_rule(header(template(), key, value), key + " is")

    def test_status_vocabulary(self) -> None:
        self.assert_rule(header(template(), "status", "done"), "status is")

    def test_blocking_human_rules(self) -> None:
        row = "| owner-title-a | reached-frame | owner-observed-fresh-frame | none | not-applicable |"
        self.assert_rule(edit(template(), "| --- | --- | --- | --- | --- |\n",
                              "| --- | --- | --- | --- | --- |\n" + row + "\n"),
                         "has rows")
        self.assert_rule(header(template(), "frame01", "classified"),
                         "keep frame01 pending")
        self.assert_rule(header(template(), "frame01_report", "close"),
                         "keep frame01_report n/a")

    def test_frame01_blocked_rejected(self) -> None:
        self.assert_rule(header(template(), "frame01", "blocked"), "frame01 is")
        self.assert_rule(observed(frame01="blocked"), "frame01 is")

    def test_observed_pending(self) -> None:
        self.assert_rule(observed(frame01="pending"), "leave frame01 pending")


class NoSynthesisTests(RetestCase):
    def test_unfilled_owner_fields(self) -> None:
        for key in retest.OWNER_FIELDS:
            with self.subTest(key=key):
                self.assert_rule(observed(**{key: "<owner fills>"}),
                                 "leaves %s unfilled" % key)

    def test_banned_hosts(self) -> None:
        for host in ("automated", "fixture"):
            with self.subTest(host=host):
                self.assert_rule(observed(host=host), "observed host is")

    def test_v16_core(self) -> None:
        self.assert_rule(observed(core_version="v0.3.0-alpha.1"), "v16 build")
        self.assert_rule(observed(core_version="v0.2.0"), "0.3.0 build")


class RowTests(RetestCase):
    def test_missing_required_rows(self) -> None:
        for index, alias in enumerate(retest.REQUIRED_ALIASES):
            with self.subTest(alias=alias):
                rows = ROWS[:index] + ROWS[index + 1:]
                self.assert_rule(observed(rows), "required row for " + alias)

    def test_duplicate_alias(self) -> None:
        self.assert_rule(observed(ROWS + (ROWS[2],)), "duplicate alias")

    def test_alias_rules(self) -> None:
        bad = ROWS[:2] + ("| owner-title-z | reached-frame | "
                          "owner-observed-fresh-frame | none | not-applicable |",)
        self.assert_rule(observed(bad), "pinned allowlist")
        file_like = ROWS[:2] + ("| title.file | reached-frame | "
                                "owner-observed-fresh-frame | none | "
                                "not-applicable |",)
        self.assert_rule(observed(file_like), "lowercase hyphenated")

    def test_stop_detail_rules(self) -> None:
        self.assert_rule(observed(ROWS[:2] + (ROWS[2].replace(
            "unsupported-hle-swi", "mystery-stop"),)), "not a shared stop name")
        self.assert_rule(observed(ROWS[:2] + (ROWS[2].replace(
            "unsupported-hle-swi", "not-recorded"),)), "placeholder or refusal")
        self.assert_rule(observed(ROWS[:2] + (ROWS[2].replace(
            "0x0805DCC4", "0x805DCC4"),)), "eight uppercase hex")

    def test_reached_frame_rules(self) -> None:
        self.assert_rule(observed((ROWS[0], ROWS[1].replace(
            "owner-observed-fresh-frame", "looked fine"), ROWS[2])),
            "accepted observation")
        self.assert_rule(observed((ROWS[0], ROWS[1].replace(
            "none", "0x08000000", 1), ROWS[2])), "pc none")

    def test_advanced_derivation(self) -> None:
        same = ROWS[0].replace("dma-unit-refusal", "invalid-argument").replace(
            "0x08001000", "0x0808F520")
        self.assert_clean(observed((same.replace("| yes |", "| no |"),) + ROWS[1:]))
        self.assert_rule(observed((same,) + ROWS[1:]), "derived value is no")
        self.assert_rule(observed(ROWS[:2] + (ROWS[2].replace(
            "0x0805DCC4", "0x0805DCC8"),)), "derived value is yes")
        self.assert_rule(observed((ROWS[0].replace("| yes |", "| no |"),)
                                  + ROWS[1:]), "derived value is yes")
        self.assert_rule(observed((ROWS[0], ROWS[1].replace(
            "not-applicable", "no"), ROWS[2])), "derived value is not-applicable")
        reached = "| owner-title-b | reached-frame | owner-observed-fresh-frame | none | no |"
        self.assert_rule(observed(ROWS[:2] + (reached,)), "derived value is yes")


STOP_A = ("| owner-title-a | named-stop | dma-unit-refusal | 0x08001000"
          " | not-applicable |")


def frame(**values: str) -> dict:
    return {**OWNER_FRAME, **values}


def stall(**values: str) -> dict:
    return frame(**{**dict(
        frame01="classified", frame01_class="guest-stall",
        frame01_core_class="guest-stall", frame01_sustained_blank="true",
        frame01_final_uniform="true"), **values})


def slow(**values: str) -> dict:
    return frame(**{**dict(
        frame01="classified", frame01_class="slow-progress",
        frame01_core_class="slow-progress", frame01_sustained_blank="true",
        frame01_new_content_after_blank="3"), **values})


def stopped(**values: str) -> dict:
    return frame(**{**dict(
        frame01="classified", frame01_class="named-stop",
        frame01_core_class="named-stop", frame01_report="stop"), **values})


STOP_ROWS = (ROWS[0], STOP_A, ROWS[2])


class Frame01Tests(RetestCase):
    def test_passing_outcomes(self) -> None:
        self.assert_clean(observed(**stall()))
        self.assert_clean(observed(**slow()))
        self.assert_clean(observed(STOP_ROWS, **stopped()))

    def test_stall_snapshot(self) -> None:
        snapshot = retest.STALL_SNAPSHOT_REPORT
        self.assert_clean(observed(**stall(frame01_report=snapshot,
                                          frame01_window_frames="600")))
        self.assert_rule(observed(**stall(frame01_report=snapshot,
                                         frame01_window_frames="1")),
                         "must cover exactly 600 guest frames")
        self.assert_rule(observed(**slow(frame01_report=snapshot,
                                        frame01_window_frames="600")),
                         "needs report close")

    def test_not_observed_neighbours(self) -> None:
        cases = (
            (dict(frame01_sustained_blank="true"), ROWS, "sustained blank"),
            (dict(frame01_window_frames="599"), ROWS, "below 600"),
            (dict(frame01_report="stop"), ROWS, "needs report close"),
            (dict(), STOP_ROWS, "needs an owner-title-a reached-frame"),
            (dict(), ROWS[:1] + ROWS[2:], "required row for owner-title-a"),
            (dict(frame01_class="slow-progress"), ROWS, "must have class none"),
            (dict(frame01_core_class="named-stop"), ROWS, "named-stop core"),
        )
        for values, rows, rule in cases:
            with self.subTest(rule=rule, values=values):
                self.assert_rule(observed(rows, **values), rule)

    def test_classified_neighbours(self) -> None:
        cases = (
            (stall(frame01_class="none"), "needs a class of"),
            (stall(frame01_core_class="slow-progress"), "differs from the class"),
            (stall(frame01_new_content_after_blank="2"), "zero new content"),
            (stall(frame01_unsampled="1"), "zero unsampled"),
            (stall(frame01_final_uniform="false"), "uniform final"),
            (stall(frame01_sustained_blank="false"), "needs a sustained blank"),
            (stall(frame01_report="stop"), "needs report close"),
            (stall(frame01_sustained_blank="n/a"), "expected true or false"),
            (stall(frame01_unsampled="many"), "non-negative integer"),
            (slow(frame01_new_content_after_blank="0"), "needs new content"),
            (slow(frame01_sustained_blank="false"), "needs a sustained blank"),
        )
        for values, rule in cases:
            with self.subTest(rule=rule):
                self.assert_rule(observed(**values), rule)

    def test_named_stop_neighbours(self) -> None:
        self.assert_rule(observed(STOP_ROWS, **stopped(frame01_report="close")),
                         "needs report stop")
        self.assert_rule(observed(**stopped()), "needs a named-stop owner-title-a")
        self.assert_rule(observed(STOP_ROWS, **slow()), "requires the named-stop")

    def test_blocked_report_rejected(self) -> None:
        self.assert_rule(observed(**frame(frame01_report="blocked")),
                         "frame01_report is")


class NotesTests(RetestCase):
    def notes(self, *lines: str) -> str:
        return edit(template(), "## Notes\n", "## Notes\n\n" + "\n".join(lines) + "\n")

    def test_valid_notes(self) -> None:
        self.assert_clean(self.notes(
            "- owner-title-a: stopped at the same place",
            "- golden-sun-usa-europe: got past it, stop invalid-argument at 0x0808F520",
            "- owner-title-b: the screen was black in 2 seconds"))
        self.assert_clean(template())

    def test_invalid_notes(self) -> None:
        cases = {
            "title name": "- owner-title-a: Pokemon was black",
            "lowercase title": "- owner-title-a: pokemon stopped",
            "unknown word": "- owner-title-a: crashed",
            "file name": "- owner-title-a: title.file stopped",
            "path": "- owner-title-a: stopped at foo/bar",
            "quoted": "- owner-title-a: stopped \"hard\"",
            "long": "- owner-title-a: " + "the " * 41,
            "no alias": "stopped at the same place",
            "bad alias": "- some-game: stopped",
        }
        for label, line in cases.items():
            with self.subTest(label=label):
                self.assertNotEqual(retest.check_record(self.notes(line)), [])

    def test_rejected_word_not_echoed(self) -> None:
        findings = retest.check_record(self.notes("- owner-title-a: Zelda"))
        self.assertTrue(any("outside the pinned vocabulary" in f for f in findings))
        self.assertFalse(any("elda" in f for f in findings))

    def test_note_outside_notes(self) -> None:
        text = edit(template(), "## Handoff\n", "## Handoff\n\n- owner-title-a: stopped\n")
        self.assert_rule(text, "outside the Notes section")


class ContentTests(RetestCase):
    def mutated(self, extra: str) -> str:
        return edit(template(), "## Notes\n", "## Notes\n\n" + extra + "\n")

    def test_private_content(self) -> None:
        wrong = {
            "digest": DIGEST,
            "split digest": DIGEST[:30] + " " + DIGEST[30:],
            "private path": "/private/var/x",
            "home path": "/" + "Users/someone/x",
            "gba name": "title.gba",
            "region tag": "Some Game (USA)",
        }
        for label, value in wrong.items():
            with self.subTest(label=label):
                self.assert_rule(self.mutated(value), "private content")

    def test_control_character(self) -> None:
        self.assert_rule(self.mutated("a\x01b"), "control character")

    def test_overclaim(self) -> None:
        self.assertNotEqual(retest.check_record(
            self.mutated("the owner claims full compatibility")), [])

    def test_removed_pins(self) -> None:
        for phrase in ("No compatibility, accuracy, playability, real-time, or "
                       "presentation claim.", "CLOSE-04", "milestone\nlifecycle",
                       "Phase 66 verification", "No Nintendo BIOS equivalence claim."):
            text = template().replace(phrase, "")
            if text == template():
                continue
            with self.subTest(phrase=phrase):
                self.assertNotEqual(retest.check_record(text), [])

    def test_archive_claim(self) -> None:
        self.assert_rule(self.mutated("The milestone was archived in this phase."),
                         "audit or archive")

    def test_removed_section(self) -> None:
        self.assert_rule(edit(template(), "## Handoff\n", "## Other\n"),
                         "missing the 'Handoff'")

    def test_finding_redacts_quoted_value(self) -> None:
        findings = retest.check_record(header(template(), "build_tag", DIGEST))
        self.assertTrue(findings)
        self.assertFalse(any(DIGEST in finding for finding in findings))


def runbook() -> str:
    return retest.DEFAULT_RUNBOOK_PATH.read_text(encoding="utf-8")


class RunbookTests(unittest.TestCase):
    def test_real_runbook_passes(self) -> None:
        self.assertEqual(retest.check_runbook(runbook()), [])

    def test_each_token_is_pinned(self) -> None:
        for token in retest.RUNBOOK_TOKENS:
            text = " ".join(runbook().split()).replace(token, "")
            with self.subTest(token=token):
                self.assertNotEqual(retest.check_runbook(text), [])

    def test_command_is_pinned(self) -> None:
        self.assertNotEqual(retest.check_runbook(
            runbook().replace("logs/*", "logs/x")), [])

    def test_forbidden_additions(self) -> None:
        extras = ("$" + "HOME/x", "~" + "/x", "/private/x", "a file.gba",
                  "the owner claims full compatibility")
        for extra in extras:
            with self.subTest(extra=extra):
                self.assertNotEqual(
                    retest.check_runbook(runbook() + "\n" + extra + "\n"), [])

    def test_alias_removed(self) -> None:
        self.assertNotEqual(retest.check_runbook(
            runbook().replace("owner-title-b", "owner")), [])

    def test_cli_runbook(self) -> None:
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.md"
            path.write_text(runbook() + "\n$" + "HOME\n", encoding="utf-8")
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = retest.main(["--runbook", str(path)])
            self.assertEqual(code, 2)
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = retest.main(["--runbook", str(Path(tmp) / "none.md")])
            self.assertEqual(code, 2)


class CliTests(RetestCase):
    def run_main(self, args=()):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = retest.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_skip_is_visible_and_never_ok(self) -> None:
        with mock.patch.object(planning_guard, "planning_available",
                               return_value=False):
            code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn(retest.SKIP_LINE, out)
        self.assertTrue(out.startswith("SKIPPED"))
        self.assertIn("planning submodule", out)
        self.assertNotIn("phase66-retest ok", out)

    def test_real_record_ok(self) -> None:
        code, out, _ = self.run_main()
        self.assertEqual((code, out.strip()), (0, "phase66-retest ok"))

    def test_bad_record_fails(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "r.md"
            path.write_text(header(template(), "claims", "x"), encoding="utf-8")
            code, out, err = self.run_main(["--record", str(path)])
        self.assertEqual(code, 2)
        self.assertNotIn("ok", out)
        self.assertIn("phase66-retest:", err)

    def test_missing_record_fails(self) -> None:
        code, _, err = self.run_main(["--record", "/nonexistent/r.md"])
        self.assertEqual(code, 2)
        self.assertIn("unreadable", err)


if __name__ == "__main__":
    unittest.main()
