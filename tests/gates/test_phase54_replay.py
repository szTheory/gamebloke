"""Hermetic tests for the Phase 54 local/private Golden Sun replay record gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record and mutate temp copies to prove the gate can go red on a missing
field, a wrong fixed or observed value, a malformed build commit or next stop,
a missing phrase, an extra or reordered key, a missing trailing newline, a
digest (plain, split or whitespace-wrapped), a private or home path, a BIOS
filename, a save filename, binary content, a present digest, and a missing file.
"""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

import phase54_replay as replay

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()

REPLAY_PATH = replay.DEFAULT_REPLAY_PATH

# Every fixed value and every observed key must fail for its own reason when
# mutated. The expected finding names the field, so a mutation cannot pass by
# tripping some unrelated rule.
VALUE_MUTATIONS = (
    ("schema", "schema: gamebloke.phase54-replay/1",
     "schema: gamebloke.phase54-replay/2"),
    ("phase", "phase: 54", "phase: 55"),
    ("rom_file", "rom_file: Golden Sun (USA, Europe).gba", "rom_file: Other.gba"),
    ("profile", "profile: agb-hle", "profile: agb"),
    ("profile_version", "profile_version: 2", "profile_version: 3"),
    ("contract_version", "contract_version: 16", "contract_version: 15"),
    ("bios_provider",
     "bios_provider: hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq",
     "bios_provider: hle:cpuset"),
    ("input_timeline", "input_timeline: script-zero-events",
     "input_timeline: script-events"),
    ("loader_admission", "loader_admission: admitted",
     "loader_admission: refused"),
    ("status", "status: HARNESS_FAIL", "status: GUEST_STOP"),
    ("stop_reason", "stop_reason: cpu-time-refused", "stop_reason: no-bios-irq"),
    ("termination", "termination: harness-failure", "termination: timeout"),
    ("next_stop_pc", "next_stop_pc: not-recorded", "next_stop_pc: 0x08006866"),
    ("next_stop_cycles", "next_stop_cycles: 759909", "next_stop_cycles: 759908"),
    ("frame_state", "frame_state: valid", "frame_state: invalid"),
    ("frame_reason", "frame_reason: none", "frame_reason: incomplete"),
    ("frame_epoch", "frame_epoch: 2", "frame_epoch: 3"),
    ("save_access", "save_access: none-observed", "save_access: observed"),
    ("save_access_basis",
     "save_access_basis: rom-only runner; no backup device or save path configured",
     "save_access_basis: save path configured"),
    ("presentation", "presentation: not-observed", "presentation: observed"),
    ("presentation_reason", "presentation_reason: headless run, no frontend",
     "presentation_reason: frontend"),
    ("rom_digest", "rom_digest: omitted", "rom_digest: " + "0" * 40),
)


def real() -> str:
    return REPLAY_PATH.read_text(encoding="utf-8")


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


def findings_for(text: str) -> list:
    return replay.check_replay(text)


class ReplayRecordTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(replay.check_replay(real()), [])

    def test_every_value_mutation_fails_for_its_own_reason(self) -> None:
        for key, old, new in VALUE_MUTATIONS:
            with self.subTest(key=key):
                findings = findings_for(edit(real(), old, new))
                self.assertTrue(
                    any(key in finding for finding in findings),
                    "%s mutation produced %r" % (key, findings))

    def test_missing_required_key_is_reported(self) -> None:
        text = drop_line(real(), "termination: ")
        findings = findings_for(text)
        self.assertTrue(any("termination" in finding for finding in findings))

    def test_build_commit_too_short_is_reported(self) -> None:
        text = edit(real(), "build_commit: " + "47079c7b60b469d770d7343a9d06fdba565e5336",
                    "build_commit: 47079c7b")
        findings = findings_for(text)
        self.assertTrue(any("build_commit is not 40 lowercase hex" in finding
                            for finding in findings))

    def test_build_commit_too_long_is_reported(self) -> None:
        text = edit(real(), "build_commit: " + "47079c7b60b469d770d7343a9d06fdba565e5336",
                    "build_commit: " + "47079c7b60b469d770d7343a9d06fdba565e5336a")
        findings = findings_for(text)
        self.assertTrue(any("build_commit is not 40 lowercase hex" in finding
                            for finding in findings))

    def test_build_commit_uppercase_is_reported(self) -> None:
        text = edit(real(), "build_commit: " + "47079c7b60b469d770d7343a9d06fdba565e5336",
                    "build_commit: " + "47079C7B60B469D770D7343A9D06FDBA565E5336")
        findings = findings_for(text)
        self.assertTrue(any("build_commit is not 40 lowercase hex" in finding
                            for finding in findings))

    def test_malformed_next_stop_pc_is_reported(self) -> None:
        text = edit(real(), "next_stop_pc: not-recorded", "next_stop_pc: 0xZZZZZZZZ")
        findings = findings_for(text)
        self.assertTrue(any("next_stop_pc is not 0x + 8 lowercase hex or not-recorded"
                            in finding for finding in findings))

    def test_short_hex_next_stop_pc_is_reported(self) -> None:
        text = edit(real(), "next_stop_pc: not-recorded", "next_stop_pc: 0x0800686")
        findings = findings_for(text)
        self.assertTrue(any("next_stop_pc is not 0x + 8 lowercase hex or not-recorded"
                            in finding for finding in findings))

    def test_non_decimal_next_stop_cycles_is_reported(self) -> None:
        text = edit(real(), "next_stop_cycles: 759909", "next_stop_cycles: 759909x")
        findings = findings_for(text)
        self.assertTrue(any("next_stop_cycles is not decimal" in finding
                            for finding in findings))

    def test_malformed_stop_token_is_reported(self) -> None:
        text = edit(real(), "stop_reason: cpu-time-refused",
                    "stop_reason: Cpu Time Refused")
        findings = findings_for(text)
        self.assertTrue(any("stop_reason is not a lowercase hyphenated token" in finding
                            for finding in findings))

    def test_missing_phrase_is_reported(self) -> None:
        text = edit(real(), "one build/host", "one build")
        findings = findings_for(text)
        self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_each_required_phrase_is_checked(self) -> None:
        for phrase in replay.REQUIRED_PHRASES:
            with self.subTest(phrase=phrase):
                # The record wraps prose, so remove the phrase tolerantly across
                # any whitespace run; the gate's normalize() sees the same text.
                pattern = r"\s+".join(re.escape(word) for word in phrase.split())
                text = re.sub(pattern, "removed", real())
                self.assertNotEqual(text, real(), phrase)
                findings = findings_for(text)
                self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_extra_key_is_reported(self) -> None:
        text = edit(real(), "rom_digest: omitted\n---",
                    "rom_digest: omitted\nextra: value\n---")
        findings = findings_for(text)
        self.assertTrue(any("header keys differ from the fixed ordered set" in finding
                            for finding in findings))

    def test_out_of_order_key_is_reported(self) -> None:
        text = edit(real(),
                    "status: HARNESS_FAIL\nstop_reason: cpu-time-refused",
                    "stop_reason: cpu-time-refused\nstatus: HARNESS_FAIL")
        findings = findings_for(text)
        self.assertTrue(any("header keys differ from the fixed ordered set" in finding
                            for finding in findings))

    def test_trailing_newline_violation_is_reported(self) -> None:
        findings = findings_for(real().rstrip("\n"))
        self.assertTrue(any("does not end in a newline" in finding
                            for finding in findings))

    def test_forbidden_digest_is_reported(self) -> None:
        text = real() + "\nsha256: " + "deadbeef" * 8 + "\n"
        findings = findings_for(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_split_digest_is_reported(self) -> None:
        digest = "deadbeef" * 8
        text = real() + "\nsha256: " + digest[:32] + "\n" + digest[32:] + "\n"
        findings = findings_for(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_private_path_is_reported(self) -> None:
        text = real() + "\nevidence: /private/evidence/result.json\n"
        findings = findings_for(text)
        self.assertTrue(any("/private/ path" in finding for finding in findings))

    def test_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "/" + "Users/owner/rom.gba\n"
        findings = findings_for(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_linux_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "/" + "home/owner/rom.gba\n"
        findings = findings_for(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_windows_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "C:" + "\\" + "Users" + "\\owner\\rom.gba" + "\n"
        findings = findings_for(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_bios_filename_is_reported(self) -> None:
        text = real() + "\nbios: gba_bios.bin\n"
        findings = findings_for(text)
        self.assertTrue(any("BIOS filename" in finding for finding in findings))

    def test_second_bios_filename_is_reported(self) -> None:
        text = real() + "\nbios: bios.bin\n"
        findings = findings_for(text)
        self.assertTrue(any("BIOS filename" in finding for finding in findings))

    def test_save_filename_is_reported(self) -> None:
        text = real() + "\nsave: game.sav\n"
        findings = findings_for(text)
        self.assertTrue(any("save filename" in finding for finding in findings))

    def test_srm_save_filename_is_reported(self) -> None:
        text = real() + "\nsave: game.srm\n"
        findings = findings_for(text)
        self.assertTrue(any("save filename" in finding for finding in findings))

    def test_binary_content_is_reported(self) -> None:
        text = real() + "\nbinary:\x00byte\n"
        findings = findings_for(text)
        self.assertTrue(any("control character" in finding for finding in findings))

    def test_present_digest_is_reported(self) -> None:
        text = edit(real(), "rom_digest: omitted", "rom_digest: " + "0" * 40)
        findings = findings_for(text)
        self.assertTrue(any("rom_digest" in finding for finding in findings))

    def test_wrong_value_redacts_a_forbidden_value(self) -> None:
        digest = "deadbeef" * 8
        text = edit(real(), "rom_file: Golden Sun (USA, Europe).gba",
                    "rom_file: " + digest)
        findings = findings_for(text)
        joined = "\n".join(findings)
        self.assertIn("rom_file", joined)
        self.assertIn("<redacted>", joined)
        self.assertNotIn(digest, joined)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_first_finding_order_is_stable(self) -> None:
        text = edit(real(), "profile_version: 2", "profile_version: 3")
        first = findings_for(text)
        second = findings_for(text)
        self.assertEqual(first, second)
        self.assertTrue(first)
        self.assertIn("profile_version", first[0])


class ValidateTests(unittest.TestCase):
    def test_missing_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-replay-") as tmp:
            findings = replay.validate(Path(tmp) / replay.REPLAY_NAME)
            self.assertTrue(findings)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_mutated_temp_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(drop_line(real(), "frame_state: "), encoding="utf-8")
            findings = replay.validate(path)
            self.assertTrue(any("frame_state" in finding for finding in findings))

    def test_non_utf8_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_bytes(real().encode("utf-8") + b"\xff\xfe")
            findings = replay.validate(path)
            self.assertTrue(any("not valid UTF-8" in finding for finding in findings))


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_record(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(replay.main([str(REPLAY_PATH)]), 0)
        self.assertIn("phase54-replay ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(edit(real(), "profile_version: 2", "profile_version: 3"),
                            encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(replay.main([str(path)]), 2)
            self.assertIn("phase54-replay:", err.getvalue())

    def test_main_redacts_present_digest_from_stderr(self) -> None:
        digest = "deadbeef" * 8
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(
                edit(real(), "rom_digest: omitted", "rom_digest: " + digest),
                encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(replay.main([str(path)]), 2)
            output = err.getvalue()
            self.assertIn("rom_digest", output)
            self.assertNotIn(digest, output)

    def test_main_passes_on_a_clean_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(real(), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(replay.main([str(path)]), 0)
            self.assertIn("phase54-replay ok", out.getvalue())


if __name__ == "__main__":
    unittest.main()
