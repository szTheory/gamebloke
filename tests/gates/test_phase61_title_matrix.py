"""Hermetic tests for the Phase 61 sanitized per-title matrix gate.

No private evidence, Docker, RetroArch or host runner is needed. The tests read
the real tracked matrix and session and mutate copies in memory or in a
temporary directory to prove the gate accepts the unfilled `blocking-human`
template and a fully observed matrix, and goes red on a fabricated row, an
unpinned or duplicate alias, a filename-shaped alias, a region tag, a digest
(plain, split or whitespace-wrapped), a private path, an unknown stop name, an
invalid outcome, a `reached-frame` without an accepted detail, a cross-record
mismatch, an assertive overclaim, a missing key, a wrong schema, and a missing
file.
"""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

import phase61_title_matrix as matrix

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()


MATRIX_PATH = matrix.DEFAULT_MATRIX_PATH
SESSION_PATH = matrix.DEFAULT_SESSION_PATH

DIGEST = "deadbeef" * 8

TWO_ROWS = [
    ("golden-sun-usa-europe", "named-stop", "dma-unit-refusal"),
    ("owner-title-a", "reached-frame", "owner-observed-fresh-frame"),
]


def real_matrix() -> str:
    return MATRIX_PATH.read_text(encoding="utf-8")


def real_session() -> str:
    return SESSION_PATH.read_text(encoding="utf-8")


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


def set_rows(text: str, rows: list) -> str:
    """Rebuild the `## Rows` section with exactly `rows`."""
    lines = text.split("\n")
    out: list = []
    in_rows = False
    for line in lines:
        if line.strip() == "## Rows":
            in_rows = True
            out.append(line)
            out.append("")
            out.append("| alias | outcome | detail |")
            out.append("| --- | --- | --- |")
            for alias, outcome, detail in rows:
                out.append("| %s | %s | %s |" % (alias, outcome, detail))
            continue
        if in_rows and line.startswith("## "):
            in_rows = False
        if in_rows:
            continue
        out.append(line)
    result = "\n".join(out)
    if not result.endswith("\n"):
        result += "\n"
    return result


def force_status(text: str, status: str) -> str:
    return re.sub(r"^status: .*$", "status: " + status, text,
                  count=1, flags=re.M)


def observed_matrix(rows: list) -> str:
    """An observed fixture matrix built from the real body and synthetic values."""
    text = force_status(real_matrix(), "observed")
    text = re.sub(r"^host: .*$", "host: fixture-deck", text, count=1, flags=re.M)
    text = re.sub(r"^core_version: .*$", "core_version: fixture-core", text,
                  count=1, flags=re.M)
    return set_rows(text, rows)


def blocking_matrix(rows: list) -> str:
    return set_rows(force_status(real_matrix(), "blocking-human"), rows)


def fixture_session(status: str = "observed") -> str:
    """A session fixture with synthetic host and core values."""
    text = force_status(real_session(), status)
    text = re.sub(r"^host: .*$", "host: fixture-deck", text, count=1, flags=re.M)
    text = re.sub(r"^core_version: .*$", "core_version: fixture-core", text,
                  count=1, flags=re.M)
    return text


def append_note(text: str, body: str) -> str:
    return text.rstrip("\n") + "\n\n## Notes\n\n" + body + "\n"


def findings_for(text: str, session: str = None) -> list:
    return matrix.check_matrix(text, session if session is not None
                               else fixture_session())


class MatrixGateTests(unittest.TestCase):
    def test_real_matrix_passes(self) -> None:
        self.assertEqual(matrix.check_matrix(real_matrix(), real_session()), [])

    def test_complete_observed_fixture_passes(self) -> None:
        self.assertEqual(
            matrix.check_matrix(observed_matrix(TWO_ROWS), fixture_session()), [])

    def test_observed_matrix_with_zero_rows_is_reported(self) -> None:
        findings = findings_for(observed_matrix([]))
        self.assertTrue(any("observed matrix has no rows" in finding
                            for finding in findings))

    def test_blocking_human_matrix_with_a_row_is_reported(self) -> None:
        findings = findings_for(blocking_matrix(TWO_ROWS))
        self.assertTrue(any("blocking-human matrix must have zero rows" in finding
                            for finding in findings))

    def test_observed_matrix_requires_an_observed_session(self) -> None:
        findings = findings_for(observed_matrix(TWO_ROWS),
                                fixture_session(status="blocking-human"))
        self.assertTrue(any("requires an observed source session" in finding
                            for finding in findings))

    def test_mismatched_host_is_reported(self) -> None:
        text = re.sub(r"^host: .*$", "host: other-host",
                      observed_matrix(TWO_ROWS), count=1, flags=re.M)
        findings = findings_for(text)
        self.assertTrue(any("matrix host does not match the session host" in finding
                            for finding in findings))

    def test_mismatched_core_version_is_reported(self) -> None:
        text = re.sub(r"^core_version: .*$", "core_version: other-core",
                      observed_matrix(TWO_ROWS), count=1, flags=re.M)
        findings = findings_for(text)
        self.assertTrue(any("matrix core_version does not match" in finding
                            for finding in findings))

    def test_alias_outside_the_allowlist_is_reported(self) -> None:
        findings = findings_for(observed_matrix(
            [("other-title", "named-stop", "dma-unit-refusal")]))
        self.assertTrue(any("not in the pinned allowlist" in finding
                            for finding in findings))

    def test_uppercase_alias_is_reported(self) -> None:
        findings = findings_for(observed_matrix(
            [("Owner-Title", "named-stop", "dma-unit-refusal")]))
        self.assertTrue(any("not a lowercase hyphenated token" in finding
                            for finding in findings))

    def test_filename_shaped_alias_is_reported(self) -> None:
        findings = findings_for(observed_matrix(
            [("game.gba", "named-stop", "dma-unit-refusal")]))
        self.assertTrue(any("commercial .gba filename" in finding
                            for finding in findings))

    def test_duplicate_alias_is_reported(self) -> None:
        rows = TWO_ROWS + [("golden-sun-usa-europe", "named-stop",
                            "dma-unit-refusal")]
        findings = findings_for(observed_matrix(rows))
        self.assertTrue(any("duplicate alias" in finding
                            for finding in findings))

    def test_digest_is_reported(self) -> None:
        findings = findings_for(append_note(observed_matrix(TWO_ROWS),
                                            "sha256: " + DIGEST))
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_split_digest_is_reported(self) -> None:
        body = "sha256: " + DIGEST[:32] + "\n" + DIGEST[32:]
        findings = findings_for(append_note(observed_matrix(TWO_ROWS), body))
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_whitespace_wrapped_digest_is_reported(self) -> None:
        wrapped = " ".join(DIGEST[i:i + 8] for i in range(0, len(DIGEST), 8))
        findings = findings_for(append_note(observed_matrix(TWO_ROWS),
                                            "sha256: " + wrapped))
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_private_path_is_reported(self) -> None:
        findings = findings_for(append_note(observed_matrix(TWO_ROWS),
                                            "evidence: /private/evidence/result.json"))
        self.assertTrue(any("/private/ path" in finding for finding in findings))

    def test_home_path_is_reported(self) -> None:
        findings = findings_for(append_note(
            observed_matrix(TWO_ROWS),
            "home: " + "/" + "Users/owner/rom"))
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_owner_roms_path_is_reported(self) -> None:
        findings = findings_for(append_note(observed_matrix(TWO_ROWS),
                                            "content: owner-roms"))
        self.assertTrue(any("owner-roms path" in finding for finding in findings))

    def test_gameplay_test_path_is_reported(self) -> None:
        findings = findings_for(append_note(observed_matrix(TWO_ROWS),
                                            "content: gameplay-test"))
        self.assertTrue(any("owner-roms path" in finding for finding in findings))

    def test_region_tag_is_reported(self) -> None:
        findings = findings_for(append_note(observed_matrix(TWO_ROWS),
                                            "title: Golden Sun (USA)"))
        self.assertTrue(any("region or scene tag" in finding
                            for finding in findings))

    def test_save_filename_is_reported(self) -> None:
        findings = findings_for(append_note(observed_matrix(TWO_ROWS),
                                            "save: game.sav"))
        self.assertTrue(any("save filename" in finding for finding in findings))

    def test_unknown_stop_name_is_reported(self) -> None:
        findings = findings_for(observed_matrix(
            [("owner-title-b", "named-stop", "made-up-stop")]))
        self.assertTrue(any("not a shared stop name" in finding
                            for finding in findings))

    def test_refusal_name_is_reported(self) -> None:
        findings = findings_for(observed_matrix(
            [("owner-title-b", "named-stop", "cpu-time-refused")]))
        self.assertTrue(any("placeholder or refusal name" in finding
                            for finding in findings))

    def test_reached_frame_without_accepted_detail_is_reported(self) -> None:
        findings = findings_for(observed_matrix(
            [("owner-title-a", "reached-frame", "not-recorded")]))
        self.assertTrue(any("reached-frame detail" in finding
                            for finding in findings))

    def test_invalid_outcome_is_reported(self) -> None:
        findings = findings_for(observed_matrix(
            [("owner-title-a", "frame", "owner-observed-fresh-frame")]))
        self.assertTrue(any("outcome is" in finding for finding in findings))

    def test_assertive_overclaim_is_reported(self) -> None:
        findings = findings_for(append_note(
            observed_matrix(TWO_ROWS),
            "The matrix claims full compatibility."))
        self.assertTrue(any("assertive overclaim: compatibility" in finding
                            for finding in findings))

    def test_negated_non_claim_passes(self) -> None:
        text = append_note(observed_matrix(TWO_ROWS),
                           "It makes no compatibility claim.")
        self.assertEqual(findings_for(text), [])

    def test_missing_key_is_reported(self) -> None:
        findings = findings_for(drop_line(observed_matrix(TWO_ROWS), "host: "))
        self.assertTrue(any("missing required key host" in finding
                            for finding in findings))

    def test_wrong_schema_is_reported(self) -> None:
        text = edit(observed_matrix(TWO_ROWS),
                    "schema: gamebloke.phase61-title-matrix/1",
                    "schema: gamebloke.phase61-title-matrix/2")
        findings = findings_for(text)
        self.assertTrue(any("schema is" in finding for finding in findings))

    def test_each_required_phrase_is_checked(self) -> None:
        for phrase in matrix.REQUIRED_PHRASES:
            with self.subTest(phrase=phrase):
                pattern = r"\s+".join(re.escape(word) for word in phrase.split())
                text = re.sub(pattern, "removed", real_matrix())
                self.assertNotEqual(text, real_matrix(), phrase)
                findings = matrix.check_matrix(text, real_session())
                self.assertTrue(any("missing phrase" in finding
                                    for finding in findings))

    def test_wrong_value_redacts_a_forbidden_value(self) -> None:
        text = edit(observed_matrix(TWO_ROWS),
                    "schema: gamebloke.phase61-title-matrix/1",
                    "schema: " + DIGEST)
        findings = findings_for(text)
        joined = "\n".join(findings)
        self.assertIn("schema", joined)
        self.assertIn("<redacted>", joined)
        self.assertNotIn(DIGEST, joined)


class ValidateTests(unittest.TestCase):
    def test_real_pair_passes(self) -> None:
        self.assertEqual(matrix.validate(MATRIX_PATH, SESSION_PATH), [])

    def test_missing_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-matrix-") as tmp:
            findings = matrix.validate(Path(tmp) / matrix.MATRIX_NAME,
                                       SESSION_PATH)
            self.assertTrue(findings)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_mutated_temp_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-matrix-") as tmp:
            path = Path(tmp) / matrix.MATRIX_NAME
            path.write_text(drop_line(real_matrix(), "claims: "),
                            encoding="utf-8")
            findings = matrix.validate(path, SESSION_PATH)
            self.assertTrue(any("claims" in finding for finding in findings))


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_matrix(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(matrix.main([str(MATRIX_PATH)]), 0)
        self.assertIn("phase61-title-matrix ok", out.getvalue())

    def test_main_accepts_matrix_and_session_flags(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(
                matrix.main(["--matrix", str(MATRIX_PATH),
                             "--session", str(SESSION_PATH)]), 0)
        self.assertIn("phase61-title-matrix ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-matrix-") as tmp:
            path = Path(tmp) / matrix.MATRIX_NAME
            path.write_text(blocking_matrix(TWO_ROWS), encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    matrix.main([str(path), "--session", str(SESSION_PATH)]), 2)
            self.assertIn("phase61-title-matrix:", err.getvalue())

    def test_main_redacts_a_forbidden_value(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p61-matrix-") as tmp:
            path = Path(tmp) / matrix.MATRIX_NAME
            path.write_text(
                edit(observed_matrix(TWO_ROWS),
                     "schema: gamebloke.phase61-title-matrix/1",
                     "schema: " + DIGEST),
                encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(
                    matrix.main([str(path), "--session", str(SESSION_PATH)]), 2)
            output = err.getvalue()
            self.assertIn("<redacted>", output)
            self.assertNotIn(DIGEST, output)


if __name__ == "__main__":
    unittest.main()
