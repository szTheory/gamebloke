"""Hermetic tests for the Phase 48 local/private Golden Sun replay record gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record and mutate temp copies to prove the gate can go red on a missing
field, a wrong value, a digest, a private path, a home path, a BIOS filename, a
save filename, binary content, non-advancing cycles, a malformed stop token, a
present digest, and a missing file.
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import phase48_replay as replay

import planning_guard


def setUpModule() -> None:
    planning_guard.require_planning()

REPLAY_PATH = replay.DEFAULT_REPLAY_PATH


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


class ReplayRecordTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(replay.check_replay(real()), [])

    def test_missing_required_key_is_reported(self) -> None:
        text = drop_line(real(), "termination: ")
        findings = replay.check_replay(text)
        self.assertTrue(any("termination" in finding for finding in findings))

    def test_wrong_required_value_is_reported(self) -> None:
        text = edit(real(), "status: GUEST_STOP", "status: STOPPED")
        findings = replay.check_replay(text)
        self.assertTrue(any("status" in finding for finding in findings))

    def test_forbidden_digest_is_reported(self) -> None:
        text = real() + "\nsha256: " + "deadbeef" * 8 + "\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_split_digest_is_reported(self) -> None:
        digest = "deadbeef" * 8
        text = real() + "\nsha256: " + digest[:32] + "\n" + digest[32:] + "\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_private_path_is_reported(self) -> None:
        text = real() + "\nevidence: /private/evidence/result.json\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("/private/ path" in finding for finding in findings))

    def test_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "/" + "Users/owner/rom.gba\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_linux_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "/" + "home/owner/rom.gba\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_windows_home_path_is_reported(self) -> None:
        text = real() + "\nhome: " + "C:" + "\\Users\\owner\\rom.gba\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("home path" in finding for finding in findings))

    def test_bios_filename_is_reported(self) -> None:
        text = real() + "\nbios: gba_bios.bin\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("BIOS filename" in finding for finding in findings))

    def test_second_bios_filename_is_reported(self) -> None:
        text = real() + "\nbios: bios.bin\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("BIOS filename" in finding for finding in findings))

    def test_save_filename_is_reported(self) -> None:
        text = real() + "\nsave: game.sav\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("save filename" in finding for finding in findings))

    def test_srm_save_filename_is_reported(self) -> None:
        text = real() + "\nsave: game.srm\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("save filename" in finding for finding in findings))

    def test_binary_content_is_reported(self) -> None:
        text = real() + "\nbinary:\x00byte\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("control character" in finding for finding in findings))

    def test_non_advancing_cycles_is_reported(self) -> None:
        text = edit(real(), "next_stop_cycles: 198573", "next_stop_cycles: 34935")
        findings = replay.check_replay(text)
        self.assertTrue(any("next_stop_cycles" in finding for finding in findings))

    def test_malformed_stop_token_is_reported(self) -> None:
        text = edit(real(), "stop_reason: no-bios-irq", "stop_reason: No Bios IRQ")
        findings = replay.check_replay(text)
        self.assertTrue(any("stop_reason" in finding for finding in findings))

    def test_valid_but_wrong_stop_token_is_reported(self) -> None:
        text = edit(real(), "stop_reason: no-bios-irq", "stop_reason: fake-stop")
        findings = replay.check_replay(text)
        self.assertTrue(any("stop_reason" in finding for finding in findings))

    def test_non_decimal_unicode_cycles_is_reported(self) -> None:
        text = edit(real(), "next_stop_cycles: 198573", "next_stop_cycles: ²")
        findings = replay.check_replay(text)
        self.assertTrue(any("not decimal" in finding for finding in findings))

    def test_not_recorded_stop_pc_is_accepted(self) -> None:
        text = edit(real(), "next_stop_pc: 0x08006866", "next_stop_pc: not-recorded")
        self.assertEqual(replay.check_replay(text), [])

    def test_repeated_header_key_is_reported(self) -> None:
        text = edit(real(), "status: GUEST_STOP",
                    "status: GUEST_STOP\nstatus: GUEST_STOP")
        findings = replay.check_replay(text)
        self.assertTrue(any("repeated" in finding for finding in findings))

    def test_present_digest_is_reported(self) -> None:
        text = edit(real(), "rom_digest: omitted", "rom_digest: " + "0" * 40)
        findings = replay.check_replay(text)
        self.assertTrue(any("rom_digest" in finding for finding in findings))

    def test_present_64hex_digest_is_reported(self) -> None:
        text = edit(real(), "rom_digest: omitted",
                    "rom_digest: " + "deadbeef" * 8)
        findings = replay.check_replay(text)
        self.assertTrue(any("rom_digest" in finding for finding in findings))
        self.assertTrue(any("64-hex digest" in finding for finding in findings))

    def test_prior_stop_pc_is_reported(self) -> None:
        text = edit(real(), "next_stop_pc: 0x08006866", "next_stop_pc: 0x08006864")
        findings = replay.check_replay(text)
        self.assertTrue(any("prior stop" in finding for finding in findings))

    def test_missing_phrase_is_reported(self) -> None:
        text = edit(real(), "one build/host", "one build")
        findings = replay.check_replay(text)
        self.assertTrue(any("missing phrase" in finding for finding in findings))


class ValidateTests(unittest.TestCase):
    def test_missing_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p48-replay-") as tmp:
            findings = replay.validate(Path(tmp) / replay.REPLAY_NAME)
            self.assertTrue(findings)
            self.assertTrue(any("unreadable" in finding for finding in findings))

    def test_mutated_temp_copy_fails(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p48-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(drop_line(real(), "frame_state: "), encoding="utf-8")
            findings = replay.validate(path)
            self.assertTrue(any("frame_state" in finding for finding in findings))

    def test_non_utf8_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p48-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_bytes(real().encode("utf-8") + b"\xff\xfe")
            findings = replay.validate(path)
            self.assertTrue(any("not valid UTF-8" in finding for finding in findings))


class CommandTests(unittest.TestCase):
    def test_main_passes_on_real_record(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(replay.main([str(REPLAY_PATH)]), 0)
        self.assertIn("phase48-replay ok", out.getvalue())

    def test_main_fails_on_a_mutated_copy(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p48-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(edit(real(), "status: GUEST_STOP", "status: STOPPED"),
                            encoding="utf-8")
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(replay.main([str(path)]), 2)
            self.assertIn("phase48-replay:", err.getvalue())

    def test_main_redacts_present_digest_from_stderr(self) -> None:
        digest = "deadbeef" * 8
        with tempfile.TemporaryDirectory(prefix="gamebloke-p48-replay-") as tmp:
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
        with tempfile.TemporaryDirectory(prefix="gamebloke-p48-replay-") as tmp:
            path = Path(tmp) / replay.REPLAY_NAME
            path.write_text(real(), encoding="utf-8")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(replay.main([str(path)]), 0)
            self.assertIn("phase48-replay ok", out.getvalue())


if __name__ == "__main__":
    unittest.main()
