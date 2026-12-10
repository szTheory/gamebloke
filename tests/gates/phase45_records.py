#!/usr/bin/env python3
"""Hermetic text gate for the Phase 45 G4 decision and SWI 0x0B identity records.

It reads only the two tracked records and asserts their required frontmatter and
phrases. No private evidence, Docker, host runner, network or build is needed.
The frontmatter parsing mirrors the Phase 44 record gate: `---` delimiters, one
`key: value` line per header key, a fixed ordered key set and a trailing newline.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

DECISION_NAME = "45-G4-DECISION.md"
IDENTITY_NAME = "45-SWI-0B-IDENTITY.md"
PHASE_DIR = "45-authority-service-identity-and-profile-contract"


def _resolve_phase_dir(phase_dir: str) -> Path:
    """Follow the phase directory into the archived milestone tree when moved.

    The milestone close-out archives `phases/<dir>` under
    `milestones/<milestone>-phases/<dir>`. Resolve the active location first,
    then the single archived match, so the gate keeps pinning the real records
    instead of a path the archive removed.
    """
    workstream = (
        Path(__file__).resolve().parents[2]
        / ".planning" / "workstreams" / "bios-less-service-path"
    )
    active = workstream / "phases" / phase_dir
    if active.is_dir():
        return active
    archived = sorted((workstream / "milestones").glob(f"*-phases/{phase_dir}"))
    if len(archived) == 1:
        return archived[0]
    return active


DEFAULT_RECORDS_DIR = _resolve_phase_dir(PHASE_DIR)

DECISION_KEYS = ("schema", "gate", "gate_class", "decision", "status", "decided_by",
                 "decided_at")
DECISION_FRONTMATTER = (
    ("schema", "gamebloke.phase45-decision/1"),
    ("gate", "G4"),
    ("gate_class", "blocking-human"),
    ("decision", "S1"),
    ("status", "authorized"),
    ("decided_by", "owner"),
    ("decided_at", "2026-12-08"),
)
DECISION_PHRASES = (
    "S1 authorizes original, specification-based HLE for the named `cpuset` subset and the "
    "`agb-hle` profile.",
    "No Nintendo BIOS bytes, no BIOS file, and no private content in public CI.",
    "No implementation started before the decision was recorded.",
    "Write original code from specifications and do not copy HLE from mGBA (MPL-2.0), "
    "VBA-M (GPL-2.0), emibios (LGPL-3.0), or retail-BIOS disassembly, and do not use the "
    "owner BIOS as a source of disassembly or bytes.",
)
DECISION_FORBIDDEN = (
    "Nintendo BIOS equivalence is authorized",
    "all BIOS services are authorized",
    "primary-source-confirmed",
)

IDENTITY_KEYS = ("schema", "service", "swi_thumb", "swi_arm", "identity_basis",
                 "primary_source", "status")
IDENTITY_FRONTMATTER = (
    ("schema", "gamebloke.phase45-swi-identity/1"),
    ("service", "CpuSet"),
    ("swi_thumb", "0x0B"),
    ("swi_arm", "0x0B0000"),
    ("identity_basis", "secondary-source-qualified"),
    ("primary_source", "unlocated"),
    ("status", "recorded"),
)
IDENTITY_PHRASES = (
    "Thumb `DF0B` resolves to `CpuSet`",
    "ARM `SWI #0x0B0000` (`EF0B0000`) resolves to `CpuSet`",
    "ARM `SWI #0x0B` (`EF00000B`) is not the same service",
    "only the upper 8 bits of the 24-bit ARM comment",
    "Identity label: `secondary-source-qualified` (GBATEK and the GBA BIOS Reference)",
    "The primary AGB System Call Reference remains unlocated",
    "no primary-source claim",
    "Thumb `0x0B` at PC `0x08006864` after 265 instructions / 34,935 cycles",
)
IDENTITY_FORBIDDEN = (
    "primary-source-confirmed",
    "primary-source confirmed",
)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")


class RecordError(Exception):
    """A malformed record; carries a stable reason string."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def bad(reason: str) -> RecordError:
    return RecordError(reason)


def normalize(text: str) -> str:
    """Collapse every run of whitespace so wrapped prose matches a pinned phrase."""
    return " ".join(text.split())


def parse_frontmatter(text: str) -> Tuple[Dict[str, str], List[str]]:
    """Return the header mapping and its key order, or refuse a malformed header."""
    if not text.endswith("\n"):
        raise bad("the record does not end in a newline")
    lines = text[:-1].split("\n")
    if not lines or lines[0] != "---":
        raise bad("front matter is missing")
    try:
        close = lines.index("---", 1)
    except ValueError:
        raise bad("front matter is unclosed")
    header: Dict[str, str] = {}
    order: List[str] = []
    for line in lines[1:close]:
        found = HEADER_RE.match(line)
        if found is None:
            raise bad("a header line is not 'key: value'")
        key = found.group(1)
        if key in header:
            raise bad("a header key is repeated: " + key)
        order.append(key)
        header[key] = found.group(2)
    return header, order


def check_frontmatter(header: Dict[str, str], order: Sequence[str],
                      required: Sequence[Tuple[str, str]], keys: Sequence[str],
                      label: str) -> List[str]:
    findings: List[str] = []
    if list(order) != list(keys):
        findings.append("%s: header keys differ from the fixed ordered set" % label)
    for key, value in required:
        if key not in header:
            findings.append("%s: missing required key %s" % (label, key))
        elif header[key] != value:
            findings.append("%s: %s is %r, expected %r" % (label, key, header[key], value))
    return findings


def check_phrases(text: str, phrases: Sequence[str], label: str) -> List[str]:
    flat = normalize(text)
    return ["%s: missing phrase %r" % (label, phrase)
            for phrase in phrases if phrase not in flat]


def check_forbidden(text: str, phrases: Sequence[str], label: str) -> List[str]:
    flat = normalize(text)
    return ["%s: forbidden phrase %r" % (label, phrase)
            for phrase in phrases if phrase in flat]


def check_record(text: str, required: Sequence[Tuple[str, str]], keys: Sequence[str],
                 phrases: Sequence[str], forbidden: Sequence[str], label: str) -> List[str]:
    findings = check_phrases(text, phrases, label) + check_forbidden(text, forbidden, label)
    try:
        header, order = parse_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (label, exc.reason)] + findings
    return check_frontmatter(header, order, required, keys, label) + findings


def check_decision(text: str) -> List[str]:
    return check_record(text, DECISION_FRONTMATTER, DECISION_KEYS, DECISION_PHRASES,
                        DECISION_FORBIDDEN, DECISION_NAME)


def check_identity(text: str) -> List[str]:
    return check_record(text, IDENTITY_FRONTMATTER, IDENTITY_KEYS, IDENTITY_PHRASES,
                        IDENTITY_FORBIDDEN, IDENTITY_NAME)


def _read(path: Path, label: str) -> Tuple[Optional[str], Optional[str]]:
    try:
        return path.read_text(encoding="utf-8"), None
    except OSError as exc:
        return None, "%s: unreadable: %s" % (label, exc.strerror)


def validate(records_dir: Path) -> List[str]:
    """Every finding for the two records in records_dir; empty means the gate passes."""
    findings: List[str] = []
    for name, check in ((DECISION_NAME, check_decision), (IDENTITY_NAME, check_identity)):
        text, error = _read(records_dir / name, name)
        if error is not None:
            findings.append(error)
            continue
        assert text is not None
        findings.extend(check(text))
    return findings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records_dir", nargs="?", help="directory holding the two records")
    parser.add_argument("--records-dir", dest="records_dir_flag",
                        help="directory holding the two records")
    args = parser.parse_args(argv)
    chosen = args.records_dir_flag or args.records_dir
    records_dir = Path(chosen) if chosen else DEFAULT_RECORDS_DIR
    findings = validate(records_dir)
    if findings:
        for finding in findings:
            print("phase45-records: " + finding, file=sys.stderr)
        return 2
    print("phase45-records ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
