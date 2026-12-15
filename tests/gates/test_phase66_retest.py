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


def real() -> str:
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


def observed(rows=ROWS, **overrides: str) -> str:
    """The real template as an observed record, in memory only."""
    text = real()
    values = {
        "status": "observed", "host": "test deck",
        "retroarch_version": "test frontend",
        "core_version": "v0.3.0-alpha.2",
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
    def test_template_passes(self) -> None:
        self.assert_clean(real())

    def test_observed_fixture_passes(self) -> None:
        self.assert_clean(observed())

    def test_optional_row_passes(self) -> None:
        extra = "| owner-title-c | named-stop | dma-unit-refusal | 0x080321D4 | no |"
        self.assert_clean(observed(ROWS + (extra,)))


class HeaderTests(RetestCase):
    def test_missing_key(self) -> None:
        self.assert_rule(edit(real(), "claims: none\n", ""), "missing required key")

    def test_wrong_fixed_values(self) -> None:
        for key, value in (("build_tag", "v0.3.0-alpha.1"),
                           ("profile_version", "7"), ("close_04", "done"),
                           ("claims", "compat"),
                           ("presentation_claim", "observed")):
            with self.subTest(key=key):
                self.assert_rule(header(real(), key, value), key + " is")

    def test_status_vocabulary(self) -> None:
        self.assert_rule(header(real(), "status", "done"), "status is")

    def test_blocking_human_rules(self) -> None:
        row = "| owner-title-a | reached-frame | owner-observed-fresh-frame | none | not-applicable |"
        self.assert_rule(edit(real(), "| --- | --- | --- | --- | --- |\n",
                              "| --- | --- | --- | --- | --- |\n" + row + "\n"),
                         "has rows")
        self.assert_rule(header(real(), "frame01", "classified"),
                         "keep frame01 pending")
        self.assert_rule(header(real(), "frame01_report", "close"),
                         "keep frame01_report n/a")

    def test_frame01_blocked_rejected(self) -> None:
        self.assert_rule(header(real(), "frame01", "blocked"), "frame01 is")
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


class ContentTests(RetestCase):
    def mutated(self, extra: str) -> str:
        return edit(real(), "## Notes\n", "## Notes\n\n" + extra + "\n")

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
            text = real().replace(phrase, "")
            if text == real():
                continue
            with self.subTest(phrase=phrase):
                self.assertNotEqual(retest.check_record(text), [])

    def test_archive_claim(self) -> None:
        self.assert_rule(self.mutated("The milestone was archived in this phase."),
                         "audit or archive")

    def test_removed_section(self) -> None:
        self.assert_rule(edit(real(), "## Handoff\n", "## Other\n"),
                         "missing the 'Handoff'")

    def test_finding_redacts_quoted_value(self) -> None:
        findings = retest.check_record(header(real(), "build_tag", DIGEST))
        self.assertTrue(findings)
        self.assertFalse(any(DIGEST in finding for finding in findings))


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
            path.write_text(header(real(), "claims", "x"), encoding="utf-8")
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
