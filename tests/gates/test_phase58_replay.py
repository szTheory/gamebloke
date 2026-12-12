"""Hermetic tests for the Phase 58 local/private Golden Sun replay record gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record and mutate temp copies to prove the gate can go red on a missing
field, a wrong fixed or observed value, the additive next-stop fields, the
collapse rule, the rom-unavailable blocking record, an unknown frame state, key
order, an extra or missing key, a missing trailing newline, a control character,
a digest (plain, split or whitespace-wrapped), a private or home path, a BIOS
filename, a save filename, a commercial `.gba` filename, a missing file, and a
non-UTF-8 file.
"""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

import phase58_replay as replay

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()

REPLAY_PATH = replay.DEFAULT_REPLAY_PATH

# Every fixed and observed field must fail for its own reason when mutated. The
# expected finding names the field or rule, so a mutation cannot pass by tripping
# some unrelated check.
VALUE_MUTATIONS = (
    # Fixed values.
    ("schema", "schema: gamebloke.phase58-replay/1",
     "schema: gamebloke.phase58-replay/2", "schema is"),
    ("phase", "phase: 58", "phase: 55", "phase is"),
    ("rom_file", "rom_file: golden-sun-usa-europe", "rom_file: other-title",
     "rom_file is"),
    ("profile", "profile: agb-hle", "profile: agb", "profile is"),
    ("profile_version", "profile_version: 5", "profile_version: 4",
     "profile_version is"),
    ("contract_version", "contract_version: 16", "contract_version: 15",
     "contract_version is"),
    ("bios_provider",
     "bios_provider: hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq,div,sqrt,lz77uncompvram,registerramreset",
     "bios_provider: hle:cpuset", "bios_provider is"),
    ("save_access", "save_access: none-observed", "save_access: observed",
     "save_access is"),
    ("save_access_basis",
     "save_access_basis: rom-only runner; no backup device or save path configured",
     "save_access_basis: save path configured", "save_access_basis is"),
    ("presentation", "presentation: not-observed", "presentation: observed",
     "presentation is"),
    ("presentation_reason", "presentation_reason: headless run, no frontend",
     "presentation_reason: frontend", "presentation_reason is"),
    ("rom_digest", "rom_digest: omitted", "rom_digest: " + "0" * 40,
     "rom_digest is present"),
    # Observed fields.
    ("build_commit", "build_commit: 22a1fec12d59890f41c16903e8907b4bbffb462a",
     "build_commit: 22a1fec1", "build_commit is not 40 lowercase hex"),
    ("host", "host: Darwin 25.6.0 arm64", "host: /private/host",
     "host contains a forbidden path"),
    ("toolchain",
     "toolchain: cmake version 4.4.3; Apple clang version 21.0.0 (clang-2100.1.1.101)",
     "toolchain: /" + "Users" + "/owner/toolchain", "toolchain contains a forbidden path"),
    ("input_timeline", "input_timeline: script-zero-events",
     "input_timeline: zero-events", "expected a script-* token for a run"),
    ("loader_admission", "loader_admission: admitted",
     "loader_admission: refused", "expected 'admitted' for a run"),
    ("status", "status: TIMEOUT", "status: GUEST_STOP",
     "not an allowed combination"),
    ("stop_reason", "stop_reason: cycle-budget", "stop_reason: timeout",
     "not an allowed combination"),
    ("termination", "termination: timeout", "termination: cycle-budget",
     "not an allowed combination"),
    ("next_stop_kind", "next_stop_kind: none", "next_stop_kind: swi-no-bios",
     "a timeout record must not carry a stop: next_stop_kind"),
    ("next_stop_subreason", "next_stop_subreason: none",
     "next_stop_subreason: event-capacity",
     "a timeout record must not carry a stop: next_stop_subreason"),
    ("next_stop_pc", "next_stop_pc: not-recorded",
     "next_stop_pc: 0x08000000",
     "a timeout record must not carry a stop: next_stop_pc"),
    ("next_stop_opcode", "next_stop_opcode: not-recorded",
     "next_stop_opcode: 0x08000000",
     "a timeout record must not carry a stop: next_stop_opcode"),
    ("next_stop_swi", "next_stop_swi: none", "next_stop_swi: 0x11",
     "a timeout record must not carry a stop: next_stop_swi"),
    ("next_stop_cycles", "next_stop_cycles: 33707520",
     "next_stop_cycles: many", "next_stop_cycles is not decimal or not-recorded"),
    ("frame_state", "frame_state: incomplete", "frame_state: broken",
     "frame_state is not invalid, incomplete, or valid"),
    ("frame_reason", "frame_reason: incomplete", "frame_reason: Incomplete",
     "frame_reason is not a lowercase hyphenated token"),
    ("frame_epoch", "frame_epoch: not-recorded", "frame_epoch: later",
     "frame_epoch is not decimal or not-recorded"),
)

DIGEST = "deadbeef" * 8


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


def blocked_record() -> str:
    """A valid rom-unavailable record: every observation left unrecorded."""
    text = real()
    text = edit(text, "input_timeline: script-zero-events", "input_timeline: not-run")
    text = edit(text, "loader_admission: admitted", "loader_admission: not-run")
    text = edit(text, "status: TIMEOUT", "status: BLOCKED")
    text = edit(text, "stop_reason: cycle-budget", "stop_reason: rom-unavailable")
    text = edit(text, "termination: timeout", "termination: not-run")
    text = edit(text, "next_stop_kind: none", "next_stop_kind: not-recorded")
    text = edit(text, "next_stop_subreason: none", "next_stop_subreason: not-recorded")
    text = edit(text, "next_stop_cycles: 33707520", "next_stop_cycles: not-recorded")
    text = edit(text, "frame_state: incomplete", "frame_state: invalid")
    text = edit(text, "frame_reason: incomplete", "frame_reason: not-recorded")
    return text


def harness_fail_record() -> str:
    """A valid cpu-time-refused record with a named sub-reason."""
    text = real()
    text = edit(text, "status: TIMEOUT", "status: HARNESS_FAIL")
    text = edit(text, "stop_reason: cycle-budget", "stop_reason: cpu-time-refused")
    text = edit(text, "termination: timeout", "termination: harness-failure")
    text = edit(text, "next_stop_subreason: none", "next_stop_subreason: dma-unit-refusal")
    return text


def guest_stop_record() -> str:
    """A valid guest stop with kind, PC, opcode, and SWI."""
    text = real()
    text = edit(text, "status: TIMEOUT", "status: GUEST_STOP")
    text = edit(text, "stop_reason: cycle-budget", "stop_reason: swi-no-bios")
    text = edit(text, "termination: timeout", "termination: swi-no-bios")
    text = edit(text, "next_stop_kind: none", "next_stop_kind: swi-no-bios")
    text = edit(text, "next_stop_pc: not-recorded", "next_stop_pc: 0x080000c0")
    text = edit(text, "next_stop_opcode: not-recorded",
                "next_stop_opcode: 0xef000042")
    text = edit(text, "next_stop_swi: none", "next_stop_swi: 0x00")
    return text


class ReplayRecordTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(replay.check_replay(real()), [])

    def test_every_value_mutation_fails_for_its_own_reason(self) -> None:
        for key, old, new, expected in VALUE_MUTATIONS:
            with self.subTest(key=key):
                findings = findings_for(edit(real(), old, new))
                self.assertTrue(
                    any(expected in finding for finding in findings),
                    "%s mutation produced %r" % (key, findings))

    def test_missing_required_key_is_reported(self) -> None:
        text = drop_line(real(), "termination: ")
        findings = findings_for(text)
        self.assertTrue(any("missing required key termination" in finding
                            for finding in findings))

    def test_build_commit_too_long_is_reported(self) -> None:
        text = edit(real(), "build_commit: 22a1fec12d59890f41c16903e8907b4bbffb462a",
                    "build_commit: 22a1fec12d59890f41c16903e8907b4bbffb462aa")
        findings = findings_for(text)
        self.assertTrue(any("build_commit is not 40 lowercase hex" in finding
                            for finding in findings))

    def test_build_commit_uppercase_is_reported(self) -> None:
        text = edit(real(), "build_commit: 22a1fec12d59890f41c16903e8907b4bbffb462a",
                    "build_commit: 3FAE79AE0373BE4B8D2D14C2C337AB8F108183C2")
        findings = findings_for(text)
        self.assertTrue(any("build_commit is not 40 lowercase hex" in finding
                            for finding in findings))

    def test_malformed_next_stop_pc_is_reported(self) -> None:
        text = edit(real(), "next_stop_pc: not-recorded", "next_stop_pc: 0xZZZZZZZZ")
        findings = findings_for(text)
        self.assertTrue(any("next_stop_pc is not 0x + 8 lowercase hex or not-recorded"
                            in finding for finding in findings))

    def test_malformed_next_stop_opcode_is_reported(self) -> None:
        text = edit(real(), "next_stop_opcode: not-recorded",
                    "next_stop_opcode: 0x0800")
        findings = findings_for(text)
        self.assertTrue(any("next_stop_opcode is not 0x + 8 lowercase hex or not-recorded"
                            in finding for finding in findings))

    def test_malformed_next_stop_swi_is_reported(self) -> None:
        text = edit(real(), "next_stop_swi: none", "next_stop_swi: 0x1")
        findings = findings_for(text)
        self.assertTrue(any("next_stop_swi is not 0x + 2 lowercase hex or none"
                            in finding for finding in findings))

    def test_missing_phrase_is_reported(self) -> None:
        text = edit(real(), "one build/host", "one build")
        findings = findings_for(text)
        self.assertTrue(any("missing phrase" in finding for finding in findings))

    def test_each_required_phrase_is_checked(self) -> None:
        for phrase in replay.REQUIRED_PHRASES:
            with self.subTest(phrase=phrase):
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
                    "status: TIMEOUT\nstop_reason: cycle-budget",
                    "stop_reason: cycle-budget\nstatus: TIMEOUT")
        findings = findings_for(text)
        self.assertTrue(any("header keys differ from the fixed ordered set" in finding
                            for finding in findings))

    def test_trailing_newline_violation_is_reported(self) -> None:
        findings = findings_for(real().rstrip("\n"))
        self.assertTrue(any("does not end in a newline" in finding
                            for finding in findings))

    def test_forbidden_digest_is_reported(self) -> None:
        text = real() + "\nsha256: " + DIGEST + "\n"
        findings = findings_for(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_split_digest_is_reported(self) -> None:
        text = real() + "\nsha256: " + DIGEST[:32] + "\n" + DIGEST[32:] + "\n"
        findings = findings_for(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_whitespace_wrapped_digest_is_reported(self) -> None:
        wrapped = " ".join(DIGEST[i:i + 8] for i in range(0, len(DIGEST), 8))
        text = real() + "\nsha256: " + wrapped + "\n"
        findings = findings_for(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_private_path_is_reported(self) -> None:
        text = real() + "\nevidence: /private/evidence/result.json\n"
        findings = findings_for(text)
        self.assertTrue(any("/private/ path" in finding for finding in findings))

    def test_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "/" + "Users/owner/evidence.json\n"
        findings = findings_for(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_linux_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "/" + "home/owner/evidence.json\n"
        findings = findings_for(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_windows_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "C:" + "\\" + "Users" + "\\owner\\evidence.json" + "\n"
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

    def test_commercial_gba_filename_is_reported(self) -> None:
        text = real() + "\nfixture: Golden Sun (USA, Europe).gba\n"
        findings = findings_for(text)
        self.assertTrue(any("commercial .gba filename" in finding
                            for finding in findings))

    def test_binary_content_is_reported(self) -> None:
        text = real() + "\nbinary:\x00byte\n"
        findings = findings_for(text)
        self.assertTrue(any("control character" in finding for finding in findings))

    def test_present_digest_is_reported(self) -> None:
        text = edit(real(), "rom_digest: omitted", "rom_digest: " + "0" * 40)
        findings = findings_for(text)
        self.assertTrue(any("rom_digest is present" in finding for finding in findings))

    def test_wrong_value_redacts_a_forbidden_value(self) -> None:
        text = edit(real(), "rom_file: golden-sun-usa-europe", "rom_file: " + DIGEST)
        findings = findings_for(text)
        joined = "\n".join(findings)
        self.assertIn("rom_file", joined)
        self.assertIn("<redacted>", joined)
        self.assertNotIn(DIGEST, joined)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_host_path_finding_does_not_reprint_the_value(self) -> None:
        text = edit(real(), "host: Darwin 25.6.0 arm64", "host: /private/owner-host")
        findings = findings_for(text)
        joined = "\n".join(findings)
        self.assertIn("host contains a forbidden path", joined)
        self.assertNotIn("/private/owner-host", joined)

    def test_first_finding_order_is_stable(self) -> None:
        text = edit(real(), "profile_version: 5", "profile_version: 4")
        first = findings_for(text)
        second = findings_for(text)
        self.assertEqual(first, second)
        self.assertTrue(first)
        self.assertIn("profile_version", first[0])


class CombinationTests(unittest.TestCase):
    def test_blocked_record_passes(self) -> None:
        self.assertEqual(findings_for(blocked_record()), [])

    def test_blocked_record_with_a_stop_is_reported(self) -> None:
        text = edit(blocked_record(), "next_stop_kind: not-recorded",
                    "next_stop_kind: none")
        findings = findings_for(text)
        self.assertTrue(any("expected 'not-recorded' for the rom-unavailable record"
                            in finding for finding in findings))

    def test_blocked_record_without_blocking_human_is_reported(self) -> None:
        text = blocked_record().replace("blocking-human", "human-blocked")
        findings = findings_for(text)
        self.assertTrue(any("missing phrase 'blocking-human'" in finding
                            for finding in findings))

    def test_harness_fail_with_named_subreason_passes(self) -> None:
        self.assertEqual(findings_for(harness_fail_record()), [])

    def test_harness_fail_with_collapsed_subreason_is_reported(self) -> None:
        text = edit(harness_fail_record(), "next_stop_subreason: dma-unit-refusal",
                    "next_stop_subreason: cpu-time-refused")
        findings = findings_for(text)
        self.assertTrue(any("a time refusal needs a named sub-reason" in finding
                            for finding in findings))

    def test_harness_fail_with_none_subreason_is_reported(self) -> None:
        text = edit(harness_fail_record(), "next_stop_subreason: dma-unit-refusal",
                    "next_stop_subreason: none")
        findings = findings_for(text)
        self.assertTrue(any("a time refusal needs a named sub-reason" in finding
                            for finding in findings))

    def test_harness_fail_with_not_recorded_subreason_is_reported(self) -> None:
        text = edit(harness_fail_record(), "next_stop_subreason: dma-unit-refusal",
                    "next_stop_subreason: not-recorded")
        findings = findings_for(text)
        self.assertTrue(any("a time refusal needs a named sub-reason" in finding
                            for finding in findings))

    def test_guest_stop_passes(self) -> None:
        self.assertEqual(findings_for(guest_stop_record()), [])

    def test_guest_stop_with_time_subreason_is_reported(self) -> None:
        text = edit(guest_stop_record(), "next_stop_subreason: none",
                    "next_stop_subreason: dma-unit-refusal")
        findings = findings_for(text)
        self.assertTrue(any("a guest stop must not carry a time sub-reason" in finding
                            for finding in findings))

    def test_guest_stop_with_unknown_kind_is_reported(self) -> None:
        text = edit(guest_stop_record(), "next_stop_kind: swi-no-bios",
                    "next_stop_kind: made-up-kind")
        findings = findings_for(text)
        self.assertTrue(any("a guest stop needs a known stop-kind token" in finding
                            for finding in findings))

    def test_timeout_with_fabricated_stop_is_reported(self) -> None:
        text = edit(real(), "next_stop_kind: none", "next_stop_kind: swi-no-bios")
        findings = findings_for(text)
        self.assertTrue(any("a timeout record must not carry a stop" in finding
                            for finding in findings))

    def test_timeout_without_blocking_human_is_reported(self) -> None:
        text = real().replace("blocking-human", "human-blocked")
        self.assertNotEqual(text, real())
        findings = findings_for(text)
        self.assertTrue(any("missing phrase 'blocking-human'" in finding
                            for finding in findings))

    def test_fabricated_guest_stop_kind_is_reported(self) -> None:
        text = guest_stop_record()
        text = edit(text, "next_stop_kind: swi-no-bios",
                    "next_stop_kind: made-up-kind")
        findings = findings_for(text)
        self.assertTrue(any("a guest stop needs a known stop-kind token" in finding
                            for finding in findings))

    def test_frame_state_incomplete_is_accepted(self) -> None:
        self.assertIn("frame_state: incomplete", real())
        self.assertEqual(findings_for(real()), [])

    def test_frame_state_valid_is_accepted(self) -> None:
        text = edit(real(), "frame_state: incomplete", "frame_state: valid")
        self.assertEqual(findings_for(text), [])

    def test_frame_state_invalid_is_accepted(self) -> None:
        text = edit(real(), "frame_state: incomplete", "frame_state: invalid")
        self.assertEqual(findings_for(text), [])

    def test_frame_state_unknown_is_rejected(self) -> None:
        text = edit(real(), "frame_state: incomplete", "frame_state: partial")
        findings = findings_for(text)
        self.assertTrue(any("frame_state is not invalid, incomplete, or valid"
                            in finding for finding in findings))


class ValidateTests(unittest.TestCase):
    def test_missing_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p58-replay-") as tmp:
            findings = replay.validate(Path(tmp) / replay.REPLAY_NAME)
            self.assertTrue(findings)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_mutated_temp_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p58-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(drop_line(real(), "frame_state: "), encoding="utf-8")
            findings = replay.validate(path)
            self.assertTrue(any("frame_state" in finding for finding in findings))

    def test_non_utf8_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p58-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_bytes(real().encode("utf-8") + b"\xff\xfe")
            findings = replay.validate(path)
            self.assertTrue(any("not valid UTF-8" in finding for finding in findings))


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_record(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(replay.main([str(REPLAY_PATH)]), 0)
        self.assertIn("phase58-replay ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p58-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(edit(real(), "profile_version: 5", "profile_version: 4"),
                            encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(replay.main([str(path)]), 2)
            self.assertIn("phase58-replay:", err.getvalue())

    def test_main_redacts_present_digest_from_stderr(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p58-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(
                edit(real(), "rom_digest: omitted", "rom_digest: " + DIGEST),
                encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(replay.main([str(path)]), 2)
            output = err.getvalue()
            self.assertIn("rom_digest", output)
            self.assertNotIn(DIGEST, output)

    def test_main_passes_on_a_clean_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p58-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(real(), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(replay.main([str(path)]), 0)
            self.assertIn("phase58-replay ok", out.getvalue())


if __name__ == "__main__":
    unittest.main()
