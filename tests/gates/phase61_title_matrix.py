#!/usr/bin/env python3
"""Hermetic text gate for the Phase 61 sanitized per-title matrix.

It reads only the tracked `61-TITLE-MATRIX.md`, the tracked `61-OWNER-SESSION.md`
beside it, and the shared stop vocabulary in `src/stop_names.h`. No private
evidence, Docker, host runner, network or build is needed, and the gate never
launches RetroArch.

The matrix names each owner title by a pinned alias and records either a
`named-stop` (a real stop name from `src/stop_names.h`) or a `reached-frame`
(the exact fresh marker or `owner-observed-fresh-frame`). The gate accepts the
unfilled `blocking-human` template and an `observed` matrix only when the source
session is `observed`, the host and core version match, and there is at least
one row. It rejects commercial filenames, digests, private paths, region and
scene tags, duplicate or unpinned aliases, unknown stop names, invalid outcomes,
and assertive overclaims.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# `-I` (used by the gate's own command line) implies `-P`, which drops the
# script directory from sys.path; add it back so the shared overclaim scan is
# importable from the same directory.
_GATE_DIR = str(Path(__file__).resolve().parent)
if _GATE_DIR not in sys.path:
    sys.path.insert(0, _GATE_DIR)

import phase49_evidence as overclaim

MATRIX_NAME = "61-TITLE-MATRIX.md"
SESSION_NAME = "61-OWNER-SESSION.md"
GATE_NAME = "phase61-title-matrix"
PHASE_DIR = "61-close-out"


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


PHASE_PATH = _resolve_phase_dir(PHASE_DIR)
DEFAULT_MATRIX_PATH = PHASE_PATH / MATRIX_NAME
DEFAULT_SESSION_PATH = PHASE_PATH / SESSION_NAME
STOP_NAMES_PATH = Path(__file__).resolve().parents[2] / "src" / "stop_names.h"

REQUIRED_KEYS = (
    "schema", "phase", "status", "source_session", "profile",
    "profile_version", "contract_version", "host", "core_version", "claims",
)

REQUIRED_VALUES = (
    ("schema", "gamebloke.phase61-title-matrix/1"),
    ("phase", "61"),
    ("source_session", SESSION_NAME),
    ("profile", "agb-hle"),
    ("profile_version", "6"),
    ("contract_version", "16"),
    ("claims", "none"),
)

ALLOWED_STATUS = ("blocking-human", "observed")
ALLOWED_OUTCOMES = ("named-stop", "reached-frame")

# The only aliases the matrix may name. `golden-sun-usa-europe` is the Phase 56
# alias; the owner titles are `owner-title-a` through `owner-title-e`. A title
# is never named from a filename.
ALLOWED_ALIASES = (
    "golden-sun-usa-europe",
    "owner-title-a",
    "owner-title-b",
    "owner-title-c",
    "owner-title-d",
    "owner-title-e",
)

# The exact accepted `reached-frame` details. The first is the observed fresh
# marker; the second is the owner's explicit frame observation when the marker
# was not captured.
REACHED_FRAME_DETAILS = (
    "fresh=1 capture_state=2 captured_rows=160",
    "owner-observed-fresh-frame",
)

# These are never a named stop: they are placeholders, the fallback name, or a
# collapsed harness reason that must carry a real sub-reason instead.
REJECTED_STOP_DETAILS = ("none", "not-recorded", "unknown", "cpu-time-refused")

PLACEHOLDER_PREFIX = "<owner fills"

REQUIRED_PHRASES = (
    "aliases only",
    "no commercial filename",
    "no digest",
    "no private content",
    "no compatibility, accuracy, playability, real-time, or presentation claim",
    "no Nintendo BIOS equivalence",
)

TABLE_HEADER = "| alias | outcome | detail |"
ROWS_HEADING = "## Rows"

# A 64-hex digest must not appear anywhere in the record; the lookarounds keep a
# 40-hex build commit or a longer run of hex from matching.
DIGEST_RE = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])")
FORBIDDEN_PATTERNS = (
    (DIGEST_RE, "a 64-hex digest"),
    (re.compile(r"/private/"), "/private/ path"),
    (re.compile(r"/Users/", re.IGNORECASE), "home path"),
    (re.compile(r"/home/[A-Za-z0-9._-]+", re.IGNORECASE), "home path"),
    (re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+", re.IGNORECASE), "home path"),
    (re.compile(r"~/"), "home path"),
    (re.compile(r"~\\"), "home path"),
    (re.compile(r"gba_bios\.bin", re.IGNORECASE), "BIOS filename"),
    (re.compile(r"bios\.bin", re.IGNORECASE), "BIOS filename"),
    (re.compile(r"owner-roms", re.IGNORECASE), "owner-roms path"),
    (re.compile(r"gameplay-test", re.IGNORECASE), "owner-roms path"),
    (re.compile(r"\.gba\b", re.IGNORECASE), "commercial .gba filename"),
    (re.compile(r"\.sav\b", re.IGNORECASE), "save filename"),
    (re.compile(r"\.srm\b", re.IGNORECASE), "save filename"),
    (re.compile(r"\.bin\b", re.IGNORECASE), "binary filename"),
    (re.compile(r"\.zip\b", re.IGNORECASE), "archive filename"),
    (re.compile(r"\(USA\)", re.IGNORECASE), "region or scene tag"),
    (re.compile(r"\(Europe\)", re.IGNORECASE), "region or scene tag"),
    (re.compile(r"\(Japan\)", re.IGNORECASE), "region or scene tag"),
    (re.compile(r"\[!\]"), "region or scene tag"),
    (re.compile(r"\[b\]", re.IGNORECASE), "region or scene tag"),
    (re.compile(r"BIOS bytes", re.IGNORECASE), "BIOS bytes"),
    (re.compile(r"BIOS file", re.IGNORECASE), "BIOS file"),
)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")
ALIAS_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
ROW_RE = re.compile(r"^\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*([^|]*?)\s*\|\s*$")
SEPARATOR_CELL_RE = re.compile(r"^:?-{3,}:?$")
# NUL and C0 controls other than tab, newline and carriage return.
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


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


def describe(value: str) -> str:
    """Quote a value for a finding, redacting anything the gate forbids.

    A wrong-value finding must never republish the content the forbidden patterns
    exist to keep private (for example a digest or a private path), because CI
    captures stderr in public logs.
    """
    for pattern, _label in FORBIDDEN_PATTERNS:
        if pattern.search(value):
            return "<redacted>"
    return repr(value)


def is_placeholder(value: str) -> bool:
    """True for the template marker, including a suffixed variant."""
    return value.strip().startswith(PLACEHOLDER_PREFIX)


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


def body_of(text: str) -> str:
    """The Markdown body after the closing frontmatter delimiter, or ''."""
    lines = text.split("\n")
    if not lines or lines[0] != "---":
        return ""
    try:
        close = lines.index("---", 1)
    except ValueError:
        return ""
    return "\n".join(lines[close + 1:])


def shared_stop_names() -> frozenset:
    """The real stop-kind and time-status names from `src/stop_names.h`.

    The names are read from the two name functions so the gate pins the shared
    vocabulary instead of a hand-copied list. A missing source yields an empty
    set, which rejects every `named-stop` rather than accepting one blindly.
    """
    try:
        text = STOP_NAMES_PATH.read_text(encoding="utf-8")
    except OSError:
        return frozenset()
    names = set()
    for function in ("gbl_stop_name", "gbl_stop_time_status_name"):
        start = text.find(function + "(")
        if start < 0:
            continue
        end = text.find("\n}", start)
        if end < 0:
            end = len(text)
        names.update(re.findall(r'return "([a-z0-9-]+)"', text[start:end]))
    return frozenset(names)


def _rows_section(body: str) -> Optional[List[str]]:
    """The lines under `## Rows`, or None when the section is absent."""
    lines = body.split("\n")
    start = None
    for index, line in enumerate(lines):
        if line.strip() == ROWS_HEADING:
            start = index + 1
            break
    if start is None:
        return None
    end = len(lines)
    for index in range(start, len(lines)):
        if lines[index].startswith("## "):
            end = index
            break
    return lines[start:end]


def parse_rows(body: str, findings: List[str]) -> List[Tuple[str, str, str]]:
    """Parse the `| alias | outcome | detail |` table, or report the defect."""
    section = _rows_section(body)
    if section is None:
        findings.append("%s: missing the %r section" % (MATRIX_NAME, ROWS_HEADING))
        return []
    rows: List[Tuple[str, str, str]] = []
    header_seen = False
    for raw in section:
        line = raw.strip()
        if not line:
            continue
        found = ROW_RE.match(line)
        if found is None:
            findings.append(
                "%s: a row line is not '| alias | outcome | detail |'" % MATRIX_NAME)
            continue
        cells = [found.group(1).strip(), found.group(2).strip(),
                 found.group(3).strip()]
        if cells == ["alias", "outcome", "detail"]:
            header_seen = True
            continue
        if all(SEPARATOR_CELL_RE.match(cell) for cell in cells):
            continue
        rows.append((cells[0], cells[1], cells[2]))
    if not header_seen:
        findings.append(
            "%s: missing the %r table header" % (MATRIX_NAME, TABLE_HEADER))
    return rows


def check_rows(rows: Sequence[Tuple[str, str, str]],
               stop_names: frozenset, findings: List[str]) -> None:
    """Validate each row's alias, outcome, and detail against the pinned rules."""
    seen = set()
    for alias, outcome, detail in rows:
        if not ALIAS_RE.match(alias):
            findings.append(
                "%s: alias %s is not a lowercase hyphenated token"
                % (MATRIX_NAME, describe(alias)))
        elif alias not in ALLOWED_ALIASES:
            findings.append(
                "%s: alias %s is not in the pinned allowlist"
                % (MATRIX_NAME, describe(alias)))
        if alias in seen:
            findings.append(
                "%s: duplicate alias %s" % (MATRIX_NAME, describe(alias)))
        seen.add(alias)

        if outcome not in ALLOWED_OUTCOMES:
            findings.append(
                "%s: outcome is %s, expected named-stop or reached-frame"
                % (MATRIX_NAME, describe(outcome)))
            continue
        if outcome == "named-stop":
            if detail in REJECTED_STOP_DETAILS:
                findings.append(
                    "%s: named-stop detail %s is a placeholder or refusal name, "
                    "not an observed stop" % (MATRIX_NAME, describe(detail)))
            elif detail not in stop_names:
                findings.append(
                    "%s: named-stop detail %s is not a shared stop name from "
                    "src/stop_names.h" % (MATRIX_NAME, describe(detail)))
        else:  # reached-frame
            if detail not in REACHED_FRAME_DETAILS:
                findings.append(
                    "%s: reached-frame detail %s is not the accepted fresh marker "
                    "or owner-observed-fresh-frame"
                    % (MATRIX_NAME, describe(detail)))


def check_cross_record(header: Dict[str, str], session_header: Dict[str, str],
                       rows: Sequence[Tuple[str, str, str]],
                       findings: List[str]) -> None:
    """Bind the matrix status, host, and core version to the source session."""
    status = header.get("status", "")
    if status == "observed":
        if not rows:
            findings.append("%s: observed matrix has no rows" % MATRIX_NAME)
        for key in ("host", "core_version"):
            value = header.get(key, "")
            if not value.strip() or is_placeholder(value):
                findings.append(
                    "%s: observed matrix leaves %s unfilled"
                    % (MATRIX_NAME, key))
        if session_header.get("status") != "observed":
            findings.append(
                "%s: observed matrix requires an observed source session"
                % MATRIX_NAME)
        if header.get("host") != session_header.get("host"):
            findings.append(
                "%s: matrix host does not match the session host" % MATRIX_NAME)
        if header.get("core_version") != session_header.get("core_version"):
            findings.append(
                "%s: matrix core_version does not match the session core_version"
                % MATRIX_NAME)
    elif status == "blocking-human":
        if rows:
            findings.append(
                "%s: blocking-human matrix must have zero rows" % MATRIX_NAME)


def check_matrix(text: str, session_text: str) -> List[str]:
    """Every finding for the matrix and its session; empty means the gate passes."""
    findings: List[str] = []

    if CONTROL_RE.search(text):
        findings.append(
            "%s: contains NUL or a disallowed control character" % MATRIX_NAME)

    try:
        header, order = parse_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (MATRIX_NAME, exc.reason)] + findings

    if list(order) != list(REQUIRED_KEYS):
        findings.append(
            "%s: header keys differ from the fixed ordered set" % MATRIX_NAME)

    for key in REQUIRED_KEYS:
        if key not in header:
            findings.append(
                "%s: missing required key %s" % (MATRIX_NAME, key))

    for key, value in REQUIRED_VALUES:
        if key in header and header[key] != value:
            findings.append(
                "%s: %s is %s, expected %r"
                % (MATRIX_NAME, key, describe(header[key]), value))

    if "status" in header and header["status"] not in ALLOWED_STATUS:
        findings.append(
            "%s: status is %s, expected one of %s"
            % (MATRIX_NAME, describe(header["status"]), ", ".join(ALLOWED_STATUS)))

    body = body_of(text)
    rows = parse_rows(body, findings)
    check_rows(rows, shared_stop_names(), findings)

    try:
        session_header, _order = parse_frontmatter(session_text)
    except RecordError as exc:
        findings.append(
            "%s: source session %s" % (MATRIX_NAME, exc.reason))
        session_header = {}
    check_cross_record(header, session_header, rows, findings)

    flat = normalize(text)
    for phrase in REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append("%s: missing phrase %r" % (MATRIX_NAME, phrase))

    for pattern, label in FORBIDDEN_PATTERNS:
        if pattern.search(text):
            findings.append(
                "%s: forbidden content: %s" % (MATRIX_NAME, label))

    # A digest split across whitespace or a line wrap is not matched above; scan
    # the whitespace-stripped copy so a wrapped Markdown body cannot evade.
    if DIGEST_RE.search(text) is None and DIGEST_RE.search(re.sub(r"\s+", "", text)):
        findings.append(
            "%s: forbidden content: a 64-hex digest" % MATRIX_NAME)

    for label in overclaim.check_docs(body):
        findings.append("%s: %s" % (MATRIX_NAME, label))

    return findings


def validate(matrix_path: Path, session_path: Path) -> List[str]:
    """Every finding for the matrix at matrix_path; empty means it passes."""
    try:
        matrix_text = matrix_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ["%s: not valid UTF-8 text" % MATRIX_NAME]
    except OSError as exc:
        return ["%s: unreadable: %s" % (MATRIX_NAME, exc.strerror)]

    try:
        session_text = session_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ["%s: source session is not valid UTF-8 text" % MATRIX_NAME]
    except OSError as exc:
        return ["%s: source session unreadable: %s"
                % (MATRIX_NAME, exc.strerror)]

    return check_matrix(matrix_text, session_text)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("matrix", nargs="?", help="path to 61-TITLE-MATRIX.md")
    parser.add_argument(
        "--matrix", dest="matrix_flag", help="path to 61-TITLE-MATRIX.md")
    parser.add_argument(
        "--session", dest="session_flag", help="path to 61-OWNER-SESSION.md")
    args = parser.parse_args(argv)
    matrix = Path(args.matrix_flag or args.matrix) if (
        args.matrix_flag or args.matrix) else DEFAULT_MATRIX_PATH
    session = Path(args.session_flag) if args.session_flag else DEFAULT_SESSION_PATH
    findings = validate(matrix, session)
    if findings:
        for finding in findings:
            print(GATE_NAME + ": " + finding, file=sys.stderr)
        return 2
    print(GATE_NAME + " ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
