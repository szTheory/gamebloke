#!/usr/bin/env python3
"""Hermetic gate for the Phase 70 SPD-03/SPD-04 deferred closure.

It reads only the tracked planning records `REQUIREMENTS.md` and
`69-PROFILE.md`. No private evidence, build, network or runner is needed, and
the gate never runs the emulator. When the private planning submodule is absent
it prints a `SKIPPED:` line and checks nothing, so public CI stays green.

The gate pins the closure the Phase 69 profile forces: the SPD-03 and SPD-04
bullets are checked, their text still says "closed as deferred" and "recorded
as not pursued", both traceability rows read `Deferred (69-PROFILE.md)`, and the
Speed note cites the profile verdict `no-dominant-cost` with the 19.09 and 16.17
percent top leaves. It also refuses a path-like token in the pinned evidence.
"""

from __future__ import annotations

import argparse
import re
import sys
import unittest
from pathlib import Path
from typing import Any, Dict, Optional, Sequence

# `python3 -I` drops the script directory from sys.path; restore it so the
# sibling guard is importable in both modes.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import planning_guard  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
WORKSTREAM = REPO / ".planning/workstreams/bios-less-service-path"


def _resolve_phase_dir(phase_dir: str) -> Path:
    """Follow a phase directory into the archived milestone tree when moved.

    The milestone close-out archives `phases/<dir>` under
    `milestones/<milestone>-phases/<dir>`. Resolve the active location first,
    then the single archived match, so the gate keeps pinning the real record.
    """
    active = WORKSTREAM / "phases" / phase_dir
    if active.is_dir():
        return active
    archived = sorted((WORKSTREAM / "milestones").glob(f"*-phases/{phase_dir}"))
    if len(archived) == 1:
        return archived[0]
    return active


def _resolve_requirements() -> Path:
    """Use the live requirements while they carry the rows, else the archive."""
    active = WORKSTREAM / "REQUIREMENTS.md"
    # A later milestone replaces the live file, so its presence proves nothing.
    if active.is_file() and "SPD-03" in active.read_text(encoding="utf-8"):
        return active
    for candidate in sorted(
            (WORKSTREAM / "milestones").glob("*-REQUIREMENTS.md"), reverse=True):
        try:
            text = candidate.read_text(encoding="utf-8")
        except OSError:
            continue
        if "SPD-03" in text and "Deferred (69-PROFILE.md)" in text:
            return candidate
    return active


REQUIREMENTS_PATH = _resolve_requirements()
PROFILE_PATH = _resolve_phase_dir("69-measure-and-profile") / "69-PROFILE.md"

SCHEMA = "gamebloke.phase70-deferral/1"
GATE_NAME = "phase70-deferral"
SKIP_LINE = (
    "SKIPPED: phase70-deferral checked nothing: the private planning submodule "
    "is not checked out (run scripts/setup-planning.sh)")

REQUIRED_IDS = ("SPD-03", "SPD-04")
REQUIRED_PHRASES = {
    "SPD-03": "closed as deferred",
    "SPD-04": "recorded as not pursued",
}
REQUIRED_NOTE_TOKENS = ("69-PROFILE.md", "no-dominant-cost", "19.09", "16.17")
REQUIRED_PROFILE_TOKENS = ("verdict is `no-dominant-cost`", "19.09", "16.17")
DEFERRED_ROW = re.compile(
    r"^\| SPD-(0[34]) \| Phase 70 \| Deferred \(69-PROFILE\.md\) \|$", re.M)

# A path-looking token in the pinned evidence is refused: an absolute POSIX
# path, a home path, a Windows drive or backslash path, a traversal segment, or
# a token under a private/ directory.
_PATH_PATTERNS = (
    (re.compile(r"(?:^|[\s=:,;(\[{'\"])(?:/|~(?=[/\\]|$)|\.[/\\]|[A-Za-z]:[\\/])"),
     "an absolute or home path"),
    (re.compile(r"(?:^|[/\\])private[/\\]"), "a private path"),
    (re.compile(r"\\"), "a backslash path"),
    (re.compile(r"(?:^|[/\\])\.\.(?:[/\\]|$)"), "a traversal token"),
)


class Phase70Error(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise Phase70Error(code, detail)


def requirement_text(requirements: str, req_id: str) -> str:
    """The checked state and flattened text of one requirement bullet."""
    match = re.search(
        r"(?ms)^- \[([ xX])\] \*\*%s\*\*:\s*(.+?)"
        r"(?=\n- \[[ xX]\]|\n### |\Z)" % re.escape(req_id), requirements)
    if not match:
        refuse("evidence-map-missing", "%s text was not found" % req_id)
    return match.group(1), " ".join(match.group(2).split())


def speed_note(requirements: str) -> str:
    """The prose note under the Speed heading, flattened."""
    match = re.search(r"(?ms)^### Speed\n(.*?)(?=^### |\Z)", requirements)
    if not match:
        refuse("evidence-map-missing", "the Speed section was not found")
    lines = [line.strip() for line in match.group(1).splitlines() if line.strip()]
    note = [line for line in lines if not line.startswith("- [")]
    if not note:
        refuse("citation-missing", "the Speed section has no deferred note")
    return " ".join(" ".join(note).split())


def scan_paths(value: str, where: str) -> None:
    """Refuse a path-looking token in a pinned evidence string."""
    for pattern, label in _PATH_PATTERNS:
        if pattern.search(value) is not None:
            refuse("record-path-escape", "%s contains %s" % (where, label))


def validate(requirements_text: str, profile_text: str) -> Dict[str, Any]:
    """Validate the closure records; return a summary or raise a refusal."""
    result: Dict[str, Any] = {
        "schema": SCHEMA,
        "requirements": {},
        "profile": {"verdict": "no-dominant-cost"},
    }

    for req_id in REQUIRED_IDS:
        checked, text = requirement_text(requirements_text, req_id)
        if checked not in ("x", "X"):
            refuse("requirement-unchecked", "%s is still unchecked" % req_id)
        phrase = REQUIRED_PHRASES[req_id]
        if phrase not in text:
            refuse("requirement-text-drift",
                   "%s no longer says %r" % (req_id, phrase))
        result["requirements"][req_id] = {"checked": True, "text": text}

    rows = {match.group(1): match.group(0)
            for match in DEFERRED_ROW.finditer(requirements_text)}
    for req_id in REQUIRED_IDS:
        number = req_id[-2:]
        if number not in rows:
            refuse("traceability-status",
                   "%s row is not 'Deferred (69-PROFILE.md)'" % req_id)
        result["requirements"][req_id]["row"] = rows[number]

    note = speed_note(requirements_text)
    for token in REQUIRED_NOTE_TOKENS:
        if token not in note:
            refuse("citation-missing", "the Speed note is missing %r" % token)
    result["requirements"]["note"] = note

    for token in REQUIRED_PROFILE_TOKENS:
        if token not in profile_text:
            refuse("profile-record-drift",
                   "69-PROFILE.md is missing %r" % token)

    evidence = [result["requirements"][req_id]["text"] for req_id in REQUIRED_IDS]
    evidence.append(note)
    evidence.extend(rows.values())
    for index, value in enumerate(evidence):
        scan_paths(value, "closure evidence %d" % index)
    return result


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        planning_guard.require_planning()
    except unittest.SkipTest:
        print(SKIP_LINE)
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requirements", default=str(REQUIREMENTS_PATH))
    parser.add_argument("--profile", default=str(PROFILE_PATH))
    args = parser.parse_args(argv)
    try:
        requirements_text = Path(args.requirements).read_text(encoding="utf-8")
        profile_text = Path(args.profile).read_text(encoding="utf-8")
        validate(requirements_text, profile_text)
    except Phase70Error as exc:
        print("%s: refused %s: %s" % (GATE_NAME, exc.code, exc.detail),
              file=sys.stderr)
        return 1
    except OSError as exc:
        print("%s: refused io-error: %s" % (GATE_NAME, exc), file=sys.stderr)
        return 1
    print("%s ok" % GATE_NAME)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
