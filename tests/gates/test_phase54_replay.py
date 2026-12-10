"""Hermetic tests for the Phase 54 local/private Golden Sun replay record gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record and mutate temp copies to prove the gate can go red on a missing
field, a wrong value, a digest, a private path, a home path, a BIOS filename, a
save filename, binary content, a present digest, and a missing file.
"""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

import phase54_replay as replay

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
        text = edit(real(), "profile_version: 2", "profile_version: 3")
        findings = replay.check_replay(text)
        self.assertTrue(any("profile_version" in finding for finding in findings))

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

    def test_bios_filename_is_reported(self) -> None:
        text = real() + "\nbios: gba_bios.bin\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("BIOS filename" in finding for finding in findings))

    def test_save_filename_is_reported(self) -> None:
        text = real() + "\nsave: game.srm\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("save filename" in finding for finding in findings))

    def test_binary_content_is_reported(self) -> None:
        text = real() + "\nbinary:\x00byte\n"
        findings = replay.check_replay(text)
        self.assertTrue(any("control character" in finding for finding in findings))

    def test_present_digest_is_reported(self) -> None:
        text = edit(real(), "rom_digest: omitted", "rom_digest: " + "0" * 40)
        findings = replay.check_replay(text)
        self.assertTrue(any("rom_digest" in finding for finding in findings))


class ValidateTests(unittest.TestCase):
    def test_missing_file_is_reported(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p54-replay-") as tmp:
            findings = replay.validate(Path(tmp) / replay.REPLAY_NAME)
            self.assertTrue(findings)
            self.assertTrue(any("unreadable" in finding for finding in findings))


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


if __name__ == "__main__":
    unittest.main()
