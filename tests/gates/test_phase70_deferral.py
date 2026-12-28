"""Hermetic tests for the Phase 70 SPD-03/SPD-04 deferred closure gate.

No private evidence, build or runner is needed. The tests read the real tracked
records and mutate in-memory copies. Each control changes one input from the
passing records and must be refused with a stable code.
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import planning_guard

import phase70_deferral as deferral


def setUpModule() -> None:
    if not planning_guard.planning_available():
        print("SKIPPED: private planning submodule is not checked out",
              flush=True)
    planning_guard.require_planning()


def live_requirements() -> str:
    return deferral.REQUIREMENTS_PATH.read_text(encoding="utf-8")


def live_profile() -> str:
    return deferral.PROFILE_PATH.read_text(encoding="utf-8")


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


class DeferralCase(unittest.TestCase):
    def assert_refused(self, code: str, requirements=None, profile=None) -> None:
        with self.assertRaises(deferral.Phase70Error) as caught:
            deferral.validate(
                live_requirements() if requirements is None else requirements,
                live_profile() if profile is None else profile)
        self.assertEqual(caught.exception.code, code)


class PassingTests(DeferralCase):
    def test_live_records_pass(self) -> None:
        result = deferral.validate(live_requirements(), live_profile())
        self.assertEqual(result["schema"], deferral.SCHEMA)
        for req_id in deferral.REQUIRED_IDS:
            self.assertTrue(result["requirements"][req_id]["checked"])
        self.assertEqual(result["profile"]["verdict"], "no-dominant-cost")


class RequirementTests(DeferralCase):
    def test_unchecked_bullet_refused(self) -> None:
        text = edit(live_requirements(), "- [x] **SPD-03**", "- [ ] **SPD-03**")
        self.assert_refused("requirement-unchecked", requirements=text)

    def test_text_drift_refused(self) -> None:
        text = edit(live_requirements(), "closed as deferred", "closed as done")
        self.assert_refused("requirement-text-drift", requirements=text)


class CitationTests(DeferralCase):
    def test_wrong_citation_refused(self) -> None:
        text = edit(live_requirements(), "69-PROFILE.md", "69-RESEARCH.md")
        self.assert_refused("citation-missing", requirements=text)

    def test_missing_percentage_refused(self) -> None:
        text = edit(live_requirements(), "19.09%", "18.09%")
        self.assert_refused("citation-missing", requirements=text)

    def test_profile_drift_refused(self) -> None:
        text = edit(live_profile(), "verdict is `no-dominant-cost`",
                    "verdict is `dominant-cost`")
        self.assert_refused("profile-record-drift", profile=text)


class TraceabilityTests(DeferralCase):
    def test_pending_row_refused(self) -> None:
        text = edit(live_requirements(),
                    "| SPD-03 | Phase 70 | Deferred (69-PROFILE.md) |",
                    "| SPD-03 | Phase 70 | Pending |")
        self.assert_refused("traceability-status", requirements=text)


class PathTests(DeferralCase):
    def test_path_token_refused(self) -> None:
        text = edit(live_requirements(), "scripted play, not a HALT loop",
                    "/private/x, not a HALT loop")
        self.assert_refused("record-path-escape", requirements=text)


class CliTests(DeferralCase):
    def run_main(self, args=()):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = deferral.main(list(args))
        return code, out.getvalue(), err.getvalue()

    def test_skip_is_visible(self) -> None:
        with mock.patch.object(planning_guard, "planning_available",
                               return_value=False):
            code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), deferral.SKIP_LINE)
        self.assertNotIn("phase70-deferral ok", out)

    def test_real_records_ok(self) -> None:
        code, out, _ = self.run_main()
        self.assertEqual((code, out.strip()), (0, "phase70-deferral ok"))

    def test_bad_record_fails(self) -> None:
        text = edit(live_requirements(),
                    "| SPD-03 | Phase 70 | Deferred (69-PROFILE.md) |",
                    "| SPD-03 | Phase 70 | Pending |")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "REQUIREMENTS.md"
            path.write_text(text, encoding="utf-8")
            code, out, err = self.run_main(["--requirements", str(path)])
        self.assertEqual(code, 1)
        self.assertNotIn("ok", out)
        self.assertIn("traceability-status", err)


class ResolveTests(unittest.TestCase):
    def test_later_milestone_falls_back_to_archive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "milestones").mkdir()
            (root / "REQUIREMENTS.md").write_text("KIT-01\n", encoding="utf-8")
            archived = root / "milestones" / "v19.0-REQUIREMENTS.md"
            archived.write_text("SPD-03 Deferred (69-PROFILE.md)\n",
                                encoding="utf-8")
            with mock.patch.object(deferral, "WORKSTREAM", root):
                self.assertEqual(deferral._resolve_requirements(), archived)


if __name__ == "__main__":
    unittest.main()
