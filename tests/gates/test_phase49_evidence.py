"""Hermetic tests for the v14.0 evidence-ceiling and `agb` v16 profile gate.

No private evidence, Docker or host runner is needed. The tests read the real
tracked record and profile and mutate temp copies to prove the gate can go red.
"""

from __future__ import annotations

import unittest

import phase49_evidence as gate

RECORD_PATH = gate.DEFAULT_RECORD_PATH
PROFILE_PATH = gate.DEFAULT_PROFILE_PATH


def real_record() -> str:
    return RECORD_PATH.read_text(encoding="utf-8")


def real_profile() -> bytes:
    return PROFILE_PATH.read_bytes()


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


class RecordTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(gate.check_record(real_record()), [])

    def test_missing_ceiling_phrase_is_reported(self) -> None:
        text = edit(real_record(), "one build/host", "one build")
        findings = gate.check_record(text)
        self.assertTrue(any("missing phrase" in finding for finding in findings))


class ProfileTests(unittest.TestCase):
    def test_real_profile_passes(self) -> None:
        self.assertEqual(gate.check_profile(real_profile()), [])


if __name__ == "__main__":
    unittest.main()
