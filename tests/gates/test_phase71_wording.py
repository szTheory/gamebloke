#!/usr/bin/env python3
"""Hermetic wording gate for the Phase 71 documentation corrections (DOC-01).

The checker is pure text: it reads the tracked documents, refuses every stale
sentence the phase removes, and requires every corrected sentence the phase
adds. The negative control mutates a passing text and asserts the checker
reports the missing or stale phrase.
"""

from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]

FILES = (
    "README.md",
    ".github/workflows/release.yml",
    "docs/releasing.md",
    "docs/retroarch-first-use.md",
    "docs/verification.md",
)

# Sentences the phase removes. Whitespace is normalized before matching, so a
# wrapped sentence is still refused.
STALE = {
    "README.md": (
        "Speed on Steam Deck is unmeasured; there is no speed claim, target or "
        "regression bar.",
        "Steam Deck and ES-DE are not yet qualified",
    ),
    ".github/workflows/release.yml": (
        "Speed on Steam Deck is unmeasured; no speed claim, target or "
        "regression bar.",
        "Save states are verified by a generated-fixture round trip and are "
        "not yet qualified on Steam Deck.",
        "Steam Deck and ES-DE are not yet qualified",
    ),
    "docs/retroarch-first-use.md": (
        "do not launch it or try to work around that policy",
        "start the exact same core build with the exact same cartridge and "
        "profile",
    ),
}

# Corrected sentences the phase adds. docs/verification.md already carries the
# report-only wall-time wording; the Phase 71 record itself is Task 3's output.
REQUIRED = {
    "README.md": (
        "at least 59.73 guest frames per second",
        "scripted-play bundled fixture",
        "no reported audio underrun",
        "Phase 72",
        "Deterministic guest-instruction counts gate regressions",
        "wall time is reported and never gates",
        "one scene, one setup, and one build",
        "recovered from retained evidence",
        "inferred, not observed",
        "finish line is not yet met",
        "commercial titles",
    ),
    ".github/workflows/release.yml": (
        "at least 59.73 guest frames per second",
        "scripted-play bundled fixture",
        "no reported audio underrun",
        "Phase 72",
        "guest-instruction counts gate regressions",
        "wall time is reported and never gates",
        "one scene, one setup, and one build",
        "recovered from retained evidence",
        "replaces the release assets",
        "different checkpoint identity",
        "new alpha tag",
    ),
    "docs/releasing.md": (
        "replaces its assets",
        "different checkpoint identity",
        "random per-build nonce",
        "new alpha tag",
        "Never reuse a published tag",
    ),
    "docs/retroarch-first-use.md": (
        "The preparation helper never launches RetroArch",
        "host policy still denies a RetroArch launch",
        "Phase 68 rehearsal",
        "one scene, one setup, and one build",
        "recovered from retained evidence",
        "Core Information string is not the checkpoint identity",
        "random per-build nonce",
        "refuse each other's states",
        "exact same core build",
    ),
    "docs/verification.md": (
        "Wall time is reported and never gates",
        "instruction",
    ),
}


def normalize(text: str) -> str:
    return " ".join(text.split())


def check_texts(texts: dict[str, str]) -> list[str]:
    """Return one problem string per missing file, stale phrase, or missing phrase."""
    problems: list[str] = []
    for name in FILES:
        if name not in texts:
            problems.append(f"{name}: missing document")
            continue
        content = normalize(texts[name])
        for phrase in STALE.get(name, ()):
            if normalize(phrase) in content:
                problems.append(f"{name}: stale phrase: {phrase}")
        for phrase in REQUIRED.get(name, ()):
            if normalize(phrase) not in content:
                problems.append(f"{name}: missing required phrase: {phrase}")
    return problems


def read_texts(root: Path = ROOT) -> dict[str, str]:
    return {name: (root / name).read_text(encoding="utf-8") for name in FILES}


class Phase71WordingTests(unittest.TestCase):
    def test_tracked_documents_pass(self) -> None:
        self.assertEqual(check_texts(read_texts()), [])

    def test_every_stale_sentence_is_refused(self) -> None:
        texts = read_texts()
        for name, phrases in STALE.items():
            for phrase in phrases:
                with self.subTest(document=name, phrase=phrase):
                    mutated = dict(texts)
                    mutated[name] = texts[name] + "\n\n" + phrase + "\n"
                    problems = check_texts(mutated)
                    self.assertIn(
                        f"{name}: stale phrase: {phrase}", problems)

    def test_every_required_sentence_is_required(self) -> None:
        texts = read_texts()
        for name, phrases in REQUIRED.items():
            for phrase in phrases:
                with self.subTest(document=name, phrase=phrase):
                    mutated = dict(texts)
                    self.assertIn(normalize(phrase), normalize(texts[name]))
                    mutated[name] = normalize(texts[name]).replace(
                        normalize(phrase), "removed sentence")
                    problems = check_texts(mutated)
                    self.assertIn(
                        f"{name}: missing required phrase: {phrase}", problems)

    def test_negative_control_mutates_a_passing_text(self) -> None:
        texts = read_texts()
        mutated = dict(texts)
        mutated["README.md"] = normalize(texts["README.md"]).replace(
            "at least 59.73 guest frames per second", "a speed claim")
        mutated["docs/retroarch-first-use.md"] = (
            texts["docs/retroarch-first-use.md"]
            + "\n\ndo not launch it or try to work around that policy\n")
        problems = check_texts(mutated)
        self.assertIn(
            "README.md: missing required phrase: at least 59.73 guest frames "
            "per second", problems)
        self.assertIn(
            "docs/retroarch-first-use.md: stale phrase: do not launch it or "
            "try to work around that policy", problems)

    def test_missing_document_is_refused(self) -> None:
        texts = read_texts()
        del texts["docs/releasing.md"]
        self.assertIn("docs/releasing.md: missing document", check_texts(texts))


if __name__ == "__main__":
    unittest.main(verbosity=2)
