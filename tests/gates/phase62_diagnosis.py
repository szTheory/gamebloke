#!/usr/bin/env python3
"""Hermetic gate for the Phase 62 DMA refusal diagnosis and owner-row records.

It reads only the tracked `62-DIAGNOSIS.md` and `62-OWNER-ROWS.md`. No private
evidence, Docker, host runner, network or build is needed. The diagnosis record
must transcribe the five refused destination classes and either name the
out-of-policy limitation or state an in-policy fix. The owner-row record must be
either three alias-only rows from a real run or a blocking-human record with
zero rows. Both records are scanned for fabricated rows, policy widening,
private content and assertive overclaims.
"""

from __future__ import annotations

import argparse
import re
import sys
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# `python3 -I tests/gates/phase62_diagnosis.py` drops the script directory from
# sys.path; restore it so the sibling guards are importable in both modes.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import phase49_evidence  # noqa: E402
import planning_guard  # noqa: E402

DIAGNOSIS_NAME = "62-DIAGNOSIS.md"
OWNER_ROWS_NAME = "62-OWNER-ROWS.md"
PHASE_DIR_NAME = "62-shared-dma-refusal-diagnosis"

DIAGNOSIS_SCHEMA = "gamebloke.phase62-dma-refusal-diagnosis/1"
OWNER_ROWS_SCHEMA = "gamebloke.phase62-owner-rows/1"

DIAGNOSIS_KEYS = ("schema", "phase", "status", "fixture_gate", "policy", "claims")
OWNER_ROWS_KEYS = ("schema", "phase", "status", "source")

EXPECTED_REFUSALS = (
    ("owned-dma-unit-refusal", "0x04000100"),
    ("owned-dma-unmapped-refusal", "0x04000058"),
    ("owned-dma-keypad-refusal", "0x04000130"),
    ("owned-dma-control-refusal", "0x040000b0"),
    ("owned-dma-sound-gap-refusal", "0x040000aa"),
)
EXPECTED_FIXTURES = tuple(fixture for fixture, _address in EXPECTED_REFUSALS)

ROW_HEADER = (
    "fixture", "channel", "source", "destination", "width", "source_class",
    "destination_class", "cause", "policy_allowed",
)
OWNER_ALIASES = ("owner-title-c", "owner-title-d", "owner-title-e")

POLICY_WINDOW_PHRASES = (
    "ewram", "iwram", "pram", "vram", "oam",
    "0x04000000-0x04000056", "0x04000060-0x040000a8",
)
OUT_OF_POLICY_PHRASES = (
    "named limitation",
    "widening the destination policy is an owner decision and was not done here",
)
CEILING_PHRASES = (
    "no compatibility, accuracy, playability, real-time, or presentation claim",
    "no nintendo bios equivalence claim",
)
OWNER_BODY_PHRASES = (
    "a row is added only from a real private run",
    "the owned comparison is not an owner observation",
)

DIGEST_RE = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])")
FORBIDDEN_PATTERNS = (
    (DIGEST_RE, "a 64-hex digest"),
    (re.compile(r"/private/"), "/private/ path"),
    (re.compile(r"/Users/", re.IGNORECASE), "home path"),
    (re.compile(r"/home/[A-Za-z0-9._-]+", re.IGNORECASE), "home path"),
    (re.compile(r"[A-Za-z]:\\Users\\[A-Za-z0-9._-]+", re.IGNORECASE), "home path"),
    (re.compile(r"~/"), "home path"),
    (re.compile(r"gba_bios\.bin", re.IGNORECASE), "BIOS filename"),
    (re.compile(r"bios\.bin", re.IGNORECASE), "BIOS filename"),
    (re.compile(r"owner-roms", re.IGNORECASE), "owner-roms path"),
    (re.compile(r"gameplay-test", re.IGNORECASE), "gameplay-test path"),
    (re.compile(r"\.gba\b", re.IGNORECASE), "commercial .gba filename"),
    (re.compile(r"\.sav\b", re.IGNORECASE), "save filename"),
    (re.compile(r"\.srm\b", re.IGNORECASE), "save filename"),
    (re.compile(r"\.bin\b", re.IGNORECASE), "binary filename"),
)
FORBIDDEN_WIDENING = (
    (re.compile(r"policy (?:was|is|has been) widened", re.IGNORECASE),
     "policy widening claim"),
    (re.compile(r"widened the destination policy to", re.IGNORECASE),
     "policy widening claim"),
    (re.compile(r"added (?:a )?new I/O window", re.IGNORECASE),
     "policy widening claim"),
)
FORBIDDEN_OWNER_INFERENCE = (
    (re.compile(r"\binferred\s+from\s+(?:an?\s+)?(?:owned|fixture|the\s+owned)",
                re.IGNORECASE),
     "owner row inferred from a fixture"),
    (re.compile(r"\bcopied\s+from\s+(?:a\s+)?prior", re.IGNORECASE),
     "owner row copied from a prior stop"),
)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")
TOKEN_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
HEX_RE = re.compile(r"^0x[0-9A-Fa-f]+$")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
SEPARATOR_RE = re.compile(r"^:?-{2,}:?$")


class RecordError(Exception):
    """A malformed record; carries a stable reason string."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def bad(reason: str) -> RecordError:
    return RecordError(reason)


def normalize(text: str) -> str:
    """Collapse whitespace and lowercase so pinned phrases match wrapped prose."""
    return " ".join(text.split()).lower()


def describe(value: str) -> str:
    """Quote a value for a finding, redacting anything the gate forbids."""
    for pattern, _label in FORBIDDEN_PATTERNS:
        if pattern.search(value):
            return "<redacted>"
    return repr(value)


def split_frontmatter(text: str) -> Tuple[Dict[str, str], List[str], str]:
    """Return the header mapping, key order and body, or refuse a malformed header."""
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
    body = "\n".join(lines[close + 1:])
    return header, order, body


def table_rows(text: str) -> List[List[str]]:
    """Every Markdown table row as stripped cells; separator rows are dropped."""
    rows: List[List[str]] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if cells and all(SEPARATOR_RE.match(cell) for cell in cells):
            continue
        rows.append(cells)
    return rows


def parse_hex(value: str) -> Optional[int]:
    if HEX_RE.match(value) is None:
        return None
    return int(value, 16)


def destination_policy_allowed(address: str) -> bool:
    """Recompute the existing EWRAM/IWRAM/PRAM/VRAM/OAM and I/O windows."""
    value = parse_hex(address)
    if value is None:
        return False
    return (
        0x02000000 <= value <= 0x02FFFFFF
        or 0x03000000 <= value <= 0x03FFFFFF
        or 0x05000000 <= value <= 0x05FFFFFF
        or 0x06000000 <= value <= 0x06FFFFFF
        or 0x07000000 <= value <= 0x07FFFFFF
        or 0x04000000 <= value <= 0x04000056
        or 0x04000060 <= value <= 0x040000A8
    )


def _check_fixed(body: str, findings: List[str]) -> None:
    flat = normalize(body)
    if "## fix" not in flat and "fix section" not in flat:
        findings.append("%s: a fixed record needs a fix section" % DIAGNOSIS_NAME)
    advanced = re.search(r"^\|\s*advanced_fixture\s*\|\s*([^|]+)\|", body,
                         re.MULTILINE)
    if advanced is None:
        findings.append(
            "%s: a fixed record needs an advanced_fixture row" % DIAGNOSIS_NAME)
        return
    outcome = advanced.group(1).strip()
    if outcome not in ("PASS", "pass") and TOKEN_RE.match(outcome) is None:
        findings.append(
            "%s: advanced_fixture outcome is %s, expected PASS or a named stop"
            % (DIAGNOSIS_NAME, describe(outcome)))


def _advanced_fixture(body: str) -> Optional[str]:
    match = re.search(r"^\|\s*advanced_fixture\s*\|\s*([^|]+)\|", body,
                      re.MULTILINE)
    if match is None:
        return None
    return match.group(1).strip()


def _check_refused_rows(body: str, status: str, findings: List[str]) -> None:
    rows = table_rows(body)
    header: Optional[Tuple[str, ...]] = None
    data: List[List[str]] = []
    for cells in rows:
        if cells and cells[0] == "fixture":
            header = tuple(cells)
            continue
        if cells and cells[0].startswith("owned-dma-"):
            data.append(cells)
    if header != ROW_HEADER:
        findings.append(
            "%s: refused-class table header is %r, expected %r"
            % (DIAGNOSIS_NAME, header, ROW_HEADER))

    seen: Dict[str, Dict[str, str]] = {}
    for cells in data:
        if len(cells) != len(ROW_HEADER):
            findings.append(
                "%s: a refused-class row has %d cells, expected %d"
                % (DIAGNOSIS_NAME, len(cells), len(ROW_HEADER)))
            continue
        row = dict(zip(ROW_HEADER, cells))
        fixture = row["fixture"]
        if fixture not in EXPECTED_FIXTURES:
            findings.append(
                "%s: unexpected refused fixture %s"
                % (DIAGNOSIS_NAME, describe(fixture)))
            continue
        if fixture in seen:
            findings.append(
                "%s: refused fixture %s is repeated"
                % (DIAGNOSIS_NAME, fixture))
            continue
        seen[fixture] = row

    advanced_fixture = _advanced_fixture(body) if status == "fixed" else None
    expected = dict(EXPECTED_REFUSALS)
    for fixture, destination in EXPECTED_REFUSALS:
        row = seen.get(fixture)
        if row is None:
            findings.append(
                "%s: missing refused-class row for %s"
                % (DIAGNOSIS_NAME, fixture))
            continue
        if row["channel"] != "0":
            findings.append(
                "%s: %s channel is %s, expected 0"
                % (DIAGNOSIS_NAME, fixture, describe(row["channel"])))
        if parse_hex(row["source"]) != 0x02000000:
            findings.append(
                "%s: %s source is %s, expected 0x02000000"
                % (DIAGNOSIS_NAME, fixture, describe(row["source"])))
        if parse_hex(row["destination"]) != int(expected[fixture], 16):
            findings.append(
                "%s: %s destination is %s, expected %s"
                % (DIAGNOSIS_NAME, fixture, describe(row["destination"]),
                   expected[fixture]))
        if row["width"] != "2":
            findings.append(
                "%s: %s width is %s, expected 2"
                % (DIAGNOSIS_NAME, fixture, describe(row["width"])))
        if row["source_class"] != "nonsequential":
            findings.append(
                "%s: %s source_class is %s, expected nonsequential"
                % (DIAGNOSIS_NAME, fixture, describe(row["source_class"])))
        if row["destination_class"] != "nonsequential":
            findings.append(
                "%s: %s destination_class is %s, expected nonsequential"
                % (DIAGNOSIS_NAME, fixture, describe(row["destination_class"])))
        if row["cause"] != "destination-policy":
            findings.append(
                "%s: %s cause is %s, expected destination-policy"
                % (DIAGNOSIS_NAME, fixture, describe(row["cause"])))
        if row["policy_allowed"] not in ("true", "false"):
            findings.append(
                "%s: %s policy_allowed is %s, expected true or false"
                % (DIAGNOSIS_NAME, fixture, describe(row["policy_allowed"])))
        elif status == "out-of-policy":
            if row["policy_allowed"] != "false":
                findings.append(
                    "%s: %s policy_allowed is true in an out-of-policy record"
                    % (DIAGNOSIS_NAME, fixture))
            if destination_policy_allowed(row["destination"]):
                findings.append(
                    "%s: policy-allowed refusal recorded as out-of-policy: "
                    "%s %s"
                    % (DIAGNOSIS_NAME, fixture, describe(row["destination"])))
        elif status == "fixed":
            if row["policy_allowed"] == "true" and fixture != advanced_fixture:
                findings.append(
                    "%s: %s policy_allowed is true but it is not the advanced "
                    "fixture" % (DIAGNOSIS_NAME, fixture))

    if status == "fixed" and advanced_fixture not in seen:
        findings.append(
            "%s: advanced_fixture %s is not one of the refused-class rows"
            % (DIAGNOSIS_NAME, describe(advanced_fixture or "")))


def check_diagnosis(text: str) -> List[str]:
    """Every finding for the diagnosis record text; empty means it passes."""
    findings: List[str] = []
    if CONTROL_RE.search(text):
        findings.append(
            "%s: contains NUL or a disallowed control character"
            % DIAGNOSIS_NAME)
    try:
        header, order, body = split_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (DIAGNOSIS_NAME, exc.reason)] + findings

    if list(order) != list(DIAGNOSIS_KEYS):
        findings.append(
            "%s: header keys differ from the fixed ordered set" % DIAGNOSIS_NAME)
    for key in DIAGNOSIS_KEYS:
        if key not in header:
            findings.append(
                "%s: missing required key %s" % (DIAGNOSIS_NAME, key))

    fixed = {
        "schema": DIAGNOSIS_SCHEMA,
        "phase": "62",
        "fixture_gate": "passed",
        "policy": "existing-destination-policy-unchanged",
        "claims": "none",
    }
    for key, value in fixed.items():
        if key in header and header[key] != value:
            findings.append(
                "%s: %s is %s, expected %r"
                % (DIAGNOSIS_NAME, key, describe(header[key]), value))

    status = header.get("status", "")
    if status not in ("out-of-policy", "fixed"):
        findings.append(
            "%s: status is %s, expected out-of-policy or fixed"
            % (DIAGNOSIS_NAME, describe(status)))
        status = ""

    if status == "out-of-policy":
        flat = normalize(body)
        for phrase in OUT_OF_POLICY_PHRASES:
            if phrase not in flat:
                findings.append(
                    "%s: missing named-limitation phrase %r"
                    % (DIAGNOSIS_NAME, phrase))
        for phrase in POLICY_WINDOW_PHRASES:
            if phrase not in flat:
                findings.append(
                    "%s: missing policy-window phrase %r"
                    % (DIAGNOSIS_NAME, phrase))
    elif status == "fixed":
        _check_fixed(body, findings)

    flat_all = normalize(text)
    for phrase in CEILING_PHRASES:
        if phrase not in flat_all:
            findings.append(
                "%s: missing evidence-ceiling phrase %r"
                % (DIAGNOSIS_NAME, phrase))

    for finding in phase49_evidence.check_docs(text):
        findings.append("%s: %s" % (DIAGNOSIS_NAME, finding))

    for pattern, label in FORBIDDEN_PATTERNS:
        if pattern.search(text):
            findings.append(
                "%s: forbidden content: %s" % (DIAGNOSIS_NAME, label))
    if DIGEST_RE.search(text) is None and DIGEST_RE.search(
            re.sub(r"\s+", "", text)):
        findings.append(
            "%s: forbidden content: a 64-hex digest" % DIAGNOSIS_NAME)
    for pattern, label in FORBIDDEN_WIDENING:
        if pattern.search(text):
            findings.append(
                "%s: forbidden content: %s" % (DIAGNOSIS_NAME, label))

    _check_refused_rows(body, status, findings)
    return findings


def _owner_rows(body: str) -> List[List[str]]:
    return [cells for cells in table_rows(body)
            if cells and cells[0].startswith("owner-title-")]


def check_owner_rows(text: str) -> List[str]:
    """Every finding for the owner-row record text; empty means it passes."""
    findings: List[str] = []
    if CONTROL_RE.search(text):
        findings.append(
            "%s: contains NUL or a disallowed control character"
            % OWNER_ROWS_NAME)
    try:
        header, order, body = split_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (OWNER_ROWS_NAME, exc.reason)] + findings

    if list(order) != list(OWNER_ROWS_KEYS):
        findings.append(
            "%s: header keys differ from the fixed ordered set"
            % OWNER_ROWS_NAME)
    for key in OWNER_ROWS_KEYS:
        if key not in header:
            findings.append(
                "%s: missing required key %s" % (OWNER_ROWS_NAME, key))

    if header.get("schema") != OWNER_ROWS_SCHEMA:
        findings.append(
            "%s: schema is %s, expected %r"
            % (OWNER_ROWS_NAME, describe(header.get("schema", "")),
               OWNER_ROWS_SCHEMA))
    if header.get("phase") != "62":
        findings.append(
            "%s: phase is %s, expected '62'"
            % (OWNER_ROWS_NAME, describe(header.get("phase", ""))))

    status = header.get("status", "")
    if status not in ("observed", "blocking-human"):
        findings.append(
            "%s: status is %s, expected observed or blocking-human"
            % (OWNER_ROWS_NAME, describe(status)))

    rows = _owner_rows(body)
    if status == "observed":
        if header.get("source") == "not-run":
            findings.append(
                "%s: an observed record needs a real run source, not 'not-run'"
                % OWNER_ROWS_NAME)
        aliases = [row[0] for row in rows]
        if len(rows) != len(OWNER_ALIASES) or set(aliases) != set(OWNER_ALIASES):
            findings.append(
                "%s: owner rows must be exactly %s; found %s"
                % (OWNER_ROWS_NAME, ", ".join(OWNER_ALIASES),
                   ", ".join(aliases) or "none"))
        for row in rows:
            alias = row[0]
            if alias not in OWNER_ALIASES:
                findings.append(
                    "%s: unexpected owner alias %s"
                    % (OWNER_ROWS_NAME, describe(alias)))
                continue
            if len(row) < 3:
                findings.append(
                    "%s: %s row has %d cells, expected 3"
                    % (OWNER_ROWS_NAME, alias, len(row)))
                continue
            outcome, detail = row[1], row[2]
            if outcome not in ("named-stop", "reached-frame"):
                findings.append(
                    "%s: %s outcome is %s, expected named-stop or reached-frame"
                    % (OWNER_ROWS_NAME, alias, describe(outcome)))
            if not detail:
                findings.append(
                    "%s: %s has no named stop or reached frame detail"
                    % (OWNER_ROWS_NAME, alias))
            elif outcome == "named-stop" and TOKEN_RE.match(detail) is None:
                findings.append(
                    "%s: %s named stop is not a lowercase hyphenated token"
                    % (OWNER_ROWS_NAME, alias))
        flat = normalize(body)
        for phrase in OWNER_BODY_PHRASES:
            if phrase not in flat:
                findings.append(
                    "%s: missing phrase %r" % (OWNER_ROWS_NAME, phrase))
    elif status == "blocking-human":
        if header.get("source") != "not-run":
            findings.append(
                "%s: a blocking-human record must use source 'not-run'"
                % OWNER_ROWS_NAME)
        if rows:
            findings.append(
                "%s: a blocking-human record must have zero data rows"
                % OWNER_ROWS_NAME)

    for pattern, label in FORBIDDEN_PATTERNS:
        if pattern.search(text):
            findings.append(
                "%s: forbidden content: %s" % (OWNER_ROWS_NAME, label))
    if DIGEST_RE.search(text) is None and DIGEST_RE.search(
            re.sub(r"\s+", "", text)):
        findings.append(
            "%s: forbidden content: a 64-hex digest" % OWNER_ROWS_NAME)
    for pattern, label in FORBIDDEN_OWNER_INFERENCE:
        if pattern.search(text):
            findings.append(
                "%s: forbidden content: %s" % (OWNER_ROWS_NAME, label))

    flat_all = normalize(text)
    for phrase in CEILING_PHRASES:
        if phrase not in flat_all:
            findings.append(
                "%s: missing evidence-ceiling phrase %r"
                % (OWNER_ROWS_NAME, phrase))
    for finding in phase49_evidence.check_docs(text):
        findings.append("%s: %s" % (OWNER_ROWS_NAME, finding))

    return findings


def _resolve_phase_dir(phase_dir: str) -> Path:
    workstream = (Path(__file__).resolve().parents[2] / ".planning"
                  / "workstreams" / "bios-less-service-path")
    active = workstream / "phases" / phase_dir
    if active.is_dir():
        return active
    archived = sorted((workstream / "milestones").glob(f"*-phases/{phase_dir}"))
    if len(archived) == 1:
        return archived[0]
    return active


DEFAULT_PHASE_DIR = _resolve_phase_dir(PHASE_DIR_NAME)
DEFAULT_DIAGNOSIS_PATH = DEFAULT_PHASE_DIR / DIAGNOSIS_NAME
DEFAULT_OWNER_ROWS_PATH = DEFAULT_PHASE_DIR / OWNER_ROWS_NAME


def _read(path: Path, name: str) -> Tuple[Optional[str], List[str]]:
    try:
        return path.read_text(encoding="utf-8"), []
    except UnicodeDecodeError:
        return None, ["%s: not valid UTF-8 text" % name]
    except OSError as exc:
        return None, ["%s: unreadable: %s" % (name, exc.strerror)]


def validate(diagnosis_path: Path, owner_rows_path: Path) -> List[str]:
    """Every finding for both records; an empty list means the gate passes."""
    findings: List[str] = []
    diagnosis_text, diagnosis_findings = _read(diagnosis_path, DIAGNOSIS_NAME)
    findings.extend(diagnosis_findings)
    if diagnosis_text is not None:
        findings.extend(check_diagnosis(diagnosis_text))
    owner_text, owner_findings = _read(owner_rows_path, OWNER_ROWS_NAME)
    findings.extend(owner_findings)
    if owner_text is not None:
        findings.extend(check_owner_rows(owner_text))
    return findings


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        planning_guard.require_planning()
    except unittest.SkipTest as exc:
        print("phase62-diagnosis: skipped: %s" % exc)
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnosis", help="path to 62-DIAGNOSIS.md")
    parser.add_argument("--owner-rows", dest="owner_rows",
                        help="path to 62-OWNER-ROWS.md")
    parser.add_argument("--phase-dir", dest="phase_dir",
                        help="phase directory override for tests")
    args = parser.parse_args(argv)

    if args.phase_dir:
        phase_dir = Path(args.phase_dir)
        diagnosis = Path(args.diagnosis) if args.diagnosis else (
            phase_dir / DIAGNOSIS_NAME)
        owner_rows = Path(args.owner_rows) if args.owner_rows else (
            phase_dir / OWNER_ROWS_NAME)
    else:
        diagnosis = Path(args.diagnosis) if args.diagnosis else (
            DEFAULT_DIAGNOSIS_PATH)
        owner_rows = Path(args.owner_rows) if args.owner_rows else (
            DEFAULT_OWNER_ROWS_PATH)

    findings = validate(diagnosis, owner_rows)
    if findings:
        for finding in findings:
            print("phase62-diagnosis: " + finding, file=sys.stderr)
        return 2
    print("phase62-diagnosis ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
