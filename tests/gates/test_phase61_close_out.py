"""Hermetic tests for the Phase 61 close-out and milestone-archive gate.

No private evidence, Docker, host runner, network or build is needed. The tests
read the real tracked records and mutate temp copies to prove the gate accepts a
passed audit with the complete archived layout and goes red for each rule: a
gaps_found audit, a short score, a missing caveat or ceiling, an overclaim, a
private path, a commercial filename, a non-profile digest, a wrong profile pin,
an incomplete archive, and an open owner gate.
"""

from __future__ import annotations

import re
import tempfile
import unittest
from pathlib import Path

import phase61_close_out as close_out

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()


def real_close_out() -> str:
    return close_out.DEFAULT_CLOSE_OUT_PATH.read_text(encoding="utf-8")


def real_audit() -> str:
    return close_out.DEFAULT_AUDIT_PATH.read_text(encoding="utf-8")


def real_audit_status() -> str:
    try:
        top, _nested, _order = close_out.parse_audit_frontmatter(real_audit())
    except (OSError, close_out.RecordError):
        return ""
    return top.get("status", "")


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


def set_field(text: str, key: str, value: str) -> str:
    pattern = re.compile(r"^" + re.escape(key) + r": .*$", re.MULTILINE)
    out, count = pattern.subn(key + ": " + value, text, count=1)
    assert count == 1, key
    return out


def drop_line(text: str, prefix: str) -> str:
    lines = text.split("\n")
    kept = [line for line in lines if not line.startswith(prefix)]
    assert len(kept) == len(lines) - 1, prefix
    return "\n".join(kept)


ARCHIVE_EXTRAS = (
    "archive_path: milestones/v16.0-phases/61-close-out",
    "archive_date: 2026-12-14",
    "milestones_entry: yes",
    "state_updated: yes",
)


def fixture_close_out(archived: bool) -> str:
    """The real close-out with a controlled archive state."""
    text = real_close_out()
    for key in ("archive_path", "archive_date", "milestones_entry",
                "state_updated"):
        if re.search(r"^" + key + r": ", text, re.MULTILINE):
            text = drop_line(text, key + ": ")
    text = set_field(text, "archive", "complete" if archived else "follows-this-plan")
    if archived:
        lines = text.split("\n")
        close = lines.index("---", 1)
        lines[close:close] = list(ARCHIVE_EXTRAS)
        text = "\n".join(lines)
    return text


class Fixture:
    """A temporary workstream tree for the archived-layout mutations."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.milestones = root / "MILESTONES.md"
        self.milestones.write_text(
            "# Milestones\n\n## v16.0 First Playable Boot (Shipped: 2026-12-14)\n",
            encoding="utf-8")
        self.archive = root / "milestones" / "v16.0-phases"
        self.archive.mkdir(parents=True)
        for name in (
            "56-named-stop-attribution",
            "57-visible-stops-and-feedback-loop",
            "58-dma-to-io-destinations",
            "59-service-seam-v3-and-authorized-batch",
            "60-deck-baseline-and-bounded-speed-step",
            "61-close-out",
        ):
            (self.archive / name).mkdir()
        (root / "milestones" / "v16.0-ROADMAP.md").write_text(
            "# v16.0 Roadmap\n", encoding="utf-8")
        (root / "milestones" / "v16.0-REQUIREMENTS.md").write_text(
            "# v16.0 Requirements\n", encoding="utf-8")
        (root / "phases").mkdir()
        self.audit = root / "audit.md"
        self.audit.write_text(real_audit(), encoding="utf-8")
        self.close_out = root / "close-out.md"
        self.close_out.write_text(fixture_close_out(True), encoding="utf-8")

    def findings(self, require_archived: bool = True) -> list:
        return close_out.validate(
            self.close_out, self.audit, self.milestones, self.archive,
            require_archived, close_out.PROFILE_PATH)


class RealRecordTests(unittest.TestCase):
    @unittest.skipUnless(
        real_audit_status() == "passed",
        "the real audit is gaps_found; the plan stops before archiving")
    def test_real_records_pass_in_default_mode(self) -> None:
        findings = close_out.validate(
            close_out.DEFAULT_CLOSE_OUT_PATH, close_out.DEFAULT_AUDIT_PATH,
            close_out.DEFAULT_MILESTONES_PATH, close_out.DEFAULT_ARCHIVE_DIR,
            False, close_out.PROFILE_PATH)
        self.assertEqual([], findings)

    @unittest.skipUnless(
        close_out.DEFAULT_ARCHIVE_DIR.is_dir(),
        "the archive has not run yet")
    def test_real_archived_layout_passes(self) -> None:
        findings = close_out.validate(
            close_out.DEFAULT_CLOSE_OUT_PATH, close_out.DEFAULT_AUDIT_PATH,
            close_out.DEFAULT_MILESTONES_PATH, close_out.DEFAULT_ARCHIVE_DIR,
            True, close_out.PROFILE_PATH)
        self.assertEqual([], findings)


class AuditMutationTests(unittest.TestCase):
    def test_gaps_found_audit_is_reported(self) -> None:
        text = set_field(real_audit(), "status", "gaps_found")
        findings = close_out.check_audit(text)
        self.assertTrue(any("status is" in finding for finding in findings))

    def test_short_requirement_score_is_reported(self) -> None:
        text = edit(real_audit(), "  requirements: 17/17",
                    "  requirements: 16/17")
        findings = close_out.check_audit(text)
        self.assertTrue(any("scores.requirements" in finding
                            for finding in findings))

    def test_short_phase_score_is_reported(self) -> None:
        text = edit(real_audit(), "  phases: 6/6", "  phases: 5/6")
        findings = close_out.check_audit(text)
        self.assertTrue(any("scores.phases" in finding for finding in findings))

    def test_missing_phase61_verification_is_reported(self) -> None:
        text = drop_line(real_audit(), "phase61_verification: ")
        findings = close_out.check_audit(text)
        self.assertTrue(any("phase61_verification" in finding
                            for finding in findings))

    def test_missing_ceiling_is_reported(self) -> None:
        text = edit(real_audit(), close_out.EVIDENCE_CEILING,
                    "Evidence ceiling: omitted.")
        findings = close_out.check_audit(text)
        self.assertTrue(any("evidence-ceiling" in finding
                            for finding in findings))

    def test_assertive_overclaim_is_reported(self) -> None:
        text = real_audit() + "\nThe milestone is fully compatible.\n"
        findings = close_out.check_audit(text)
        self.assertTrue(any("assertive overclaim: compatibility" in finding
                            for finding in findings))

    def test_private_path_is_reported(self) -> None:
        text = real_audit() + "\nevidence: " + "/" + "Users/owner/rom\n"
        findings = close_out.check_audit(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_gba_filename_is_reported(self) -> None:
        text = real_audit() + "\ncontent: title.gba\n"
        findings = close_out.check_audit(text)
        self.assertTrue(any("GBA filename" in finding for finding in findings))

    def test_non_profile_digest_is_reported(self) -> None:
        text = real_audit() + "\ndigest: " + "deadbeef" * 8 + "\n"
        findings = close_out.check_audit(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_missing_requirement_row_is_reported(self) -> None:
        text = drop_line(real_audit(), "| STOP-04 ")
        findings = close_out.check_audit(text)
        self.assertTrue(any("STOP-04" in finding for finding in findings))

    def test_missing_phase_row_is_reported(self) -> None:
        text = drop_line(real_audit(), "| 60 ")
        findings = close_out.check_audit(text)
        self.assertTrue(any("phase 60 row" in finding for finding in findings))

    def test_missing_phase61_caveat_is_reported(self) -> None:
        text = edit(real_audit(), close_out.PHASE61_CAVEAT, "omitted.")
        findings = close_out.check_audit(text)
        self.assertTrue(any("Phase 61 follows-plan" in finding
                            for finding in findings))


class CloseOutMutationTests(unittest.TestCase):
    def test_open_owner_session_with_passed_audit_is_reported(self) -> None:
        text = set_field(real_close_out(), "owner_session", "blocking-human")
        findings = close_out.check_close_out(
            text, close_out.PROFILE_PATH.read_bytes(), False)
        self.assertTrue(any("owner_session" in finding for finding in findings))

    def test_open_title_matrix_is_reported(self) -> None:
        text = set_field(real_close_out(), "title_matrix", "blocking-human")
        findings = close_out.check_close_out(
            text, close_out.PROFILE_PATH.read_bytes(), False)
        self.assertTrue(any("title_matrix" in finding for finding in findings))

    def test_unarchived_record_under_require_archived_is_reported(self) -> None:
        text = fixture_close_out(False)
        findings = close_out.check_close_out(
            text, close_out.PROFILE_PATH.read_bytes(), True)
        self.assertTrue(any("archive is" in finding for finding in findings))

    def test_wrong_profile_sha_is_reported(self) -> None:
        text = set_field(real_close_out(), "agb_profile_sha256", "deadbeef" * 8)
        findings = close_out.check_close_out(
            text, close_out.PROFILE_PATH.read_bytes(), False)
        self.assertTrue(any("agb_profile_sha256" in finding
                            for finding in findings))

    def test_missing_close_out_key_is_reported(self) -> None:
        text = drop_line(real_close_out(), "claims: ")
        findings = close_out.check_close_out(
            text, close_out.PROFILE_PATH.read_bytes(), False)
        self.assertTrue(any("missing required key claims" in finding
                            for finding in findings))

    def test_missing_ceiling_is_reported(self) -> None:
        text = edit(real_close_out(), close_out.EVIDENCE_CEILING,
                    "Evidence ceiling: omitted.")
        findings = close_out.check_close_out(
            text, close_out.PROFILE_PATH.read_bytes(), False)
        self.assertTrue(any("evidence-ceiling" in finding
                            for finding in findings))


class ArchiveMutationTests(unittest.TestCase):
    def test_missing_archived_roadmap_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-close-") as tmp:
            fixture = Fixture(Path(tmp))
            (fixture.root / "milestones" / "v16.0-ROADMAP.md").unlink()
            findings = fixture.findings()
            self.assertTrue(any("v16.0-ROADMAP.md" in finding
                                for finding in findings))

    def test_missing_archived_requirements_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-close-") as tmp:
            fixture = Fixture(Path(tmp))
            (fixture.root / "milestones" / "v16.0-REQUIREMENTS.md").unlink()
            findings = fixture.findings()
            self.assertTrue(any("v16.0-REQUIREMENTS.md" in finding
                                for finding in findings))

    def test_missing_phase_directory_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-close-") as tmp:
            fixture = Fixture(Path(tmp))
            (fixture.archive / "61-close-out").rmdir()
            findings = fixture.findings()
            self.assertTrue(any("archived phase directory 61 is missing" in finding
                                for finding in findings))

    def test_active_phase_directory_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-close-") as tmp:
            fixture = Fixture(Path(tmp))
            (fixture.root / "phases" / "61-close-out").mkdir()
            findings = fixture.findings()
            self.assertTrue(any("active v16 phase directory" in finding
                                for finding in findings))

    def test_missing_milestones_entry_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-close-") as tmp:
            fixture = Fixture(Path(tmp))
            fixture.milestones.write_text("# Milestones\n", encoding="utf-8")
            findings = fixture.findings()
            self.assertTrue(any("v16.0 entry" in finding
                                for finding in findings))

    def test_missing_close_out_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-close-") as tmp:
            fixture = Fixture(Path(tmp))
            fixture.close_out.unlink()
            findings = fixture.findings()
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_archived_fixture_passes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-close-") as tmp:
            fixture = Fixture(Path(tmp))
            self.assertEqual([], fixture.findings())


if __name__ == "__main__":
    unittest.main()
