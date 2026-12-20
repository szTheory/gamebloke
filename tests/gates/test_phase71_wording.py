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
    "docs/release-notes-template.md",
    "docs/releasing.md",
    "docs/retroarch-first-use.md",
    "docs/verification.md",
)

# CR-01 regression inputs: the classifier's notes-only allowlist and the
# always-on hygiene inventory. A notes-only pull request skips the heavy lanes,
# so every allowlisted note document must be read by this gate and this gate
# must be registered in the hygiene lane.
CLASSIFIER = ROOT / "scripts" / "classify-changes.sh"
HYGIENE_INVENTORY = ROOT / "tests" / "inventory" / "hygiene.txt"
ALWAYS_ON_TEST = "gates.phase71.wording.unit"

# Sentences the phase removes. Whitespace is normalized before matching, so a
# wrapped sentence is still refused.
STALE = {
    "README.md": (
        "Speed on Steam Deck is unmeasured; there is no speed claim, target or "
        "regression bar.",
        "Steam Deck and ES-DE are not yet qualified",
    ),
    "docs/release-notes-template.md": (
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
    "docs/release-notes-template.md": (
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


def allowlisted_note_docs() -> set[str]:
    """Return the note documents the classifier treats as notes-only.

    The classifier's allowlist is one `case` arm whose non-.planning entries
    are the note files. Parsing the arm keeps the regression tied to the real
    script rather than to a copied list.
    """
    for line in CLASSIFIER.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped.startswith(".planning"):
            continue
        if "README.md" not in stripped:
            continue
        arms = [arm.strip().rstrip("); ").strip()
                for arm in stripped.split("|")]
        return {arm for arm in arms if arm.endswith(".md")}
    raise AssertionError("classifier notes-only allowlist line not found")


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

    def test_release_workflow_renders_the_notes_template(self) -> None:
        """The release body lives in the template, not in the workflow YAML."""
        workflow = (ROOT / ".github/workflows/release.yml").read_text(
            encoding="utf-8")
        self.assertIn("docs/release-notes-template.md", workflow)
        self.assertNotIn("Known-good smoke test", workflow)

    def test_notes_only_allowlist_docs_are_guarded_by_the_always_on_gate(
            self) -> None:
        """CR-01: the notes-only allowlist may not hide the gate that reads it."""
        docs = allowlisted_note_docs()
        self.assertEqual(docs, {"README.md", "docs/releasing.md"})
        # Every note-only document must be read by this gate; otherwise a
        # notes-only pull request skips the only check that reads it.
        self.assertTrue(
            docs <= set(FILES),
            "notes-only docs not read by the wording gate: %s" %
            sorted(docs - set(FILES)))
        # The gate must also run in the always-on hygiene lane, not only in the
        # heavy ci lane the notes-only class skips.
        inventory = {line.strip()
                     for line in HYGIENE_INVENTORY.read_text(
                         encoding="utf-8").splitlines()}
        self.assertIn(ALWAYS_ON_TEST + " gate,records,unit", inventory)


if __name__ == "__main__":
    unittest.main(verbosity=2)
