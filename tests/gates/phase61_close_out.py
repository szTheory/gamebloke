#!/usr/bin/env python3
"""Hermetic gate for the Phase 61 close-out record and the v16.0 milestone audit.

It reads only tracked text: `61-CLOSE-OUT.md`, `milestones/v16.0-MILESTONE-AUDIT.md`,
`MILESTONES.md`, the archived milestone tree, and the pinned `profiles/agb.json`
bytes. No private evidence, Docker, host runner, network or build is needed.

The gate pins the close-out's flat frontmatter, the audit's passed status and
scores, the 17 requirement rows and six phase rows, the exact evidence-ceiling
paragraph, the Phase 61 follows-plan caveat, the observed owner-session and
matrix statuses, the archived layout, and the `agb` v16 SHA-256. It rejects a
passed audit with an open owner gate, an incomplete archive, an overclaim, a
private path, and any 64-hex digest other than the pinned public profile SHA-256.
"""

from __future__ import annotations

import argparse
import hashlib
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

REPO = Path(__file__).resolve().parents[2]
WORKSTREAM = REPO / ".planning" / "workstreams" / "bios-less-service-path"
PHASE_DIR = "61-close-out"
CLOSE_OUT_NAME = "61-CLOSE-OUT.md"
AUDIT_NAME = "v16.0-MILESTONE-AUDIT.md"
MILESTONES_NAME = "MILESTONES.md"
ARCHIVE_NAME = "v16.0-phases"
ARCHIVED_ROADMAP = "v16.0-ROADMAP.md"
ARCHIVED_REQUIREMENTS = "v16.0-REQUIREMENTS.md"
PROFILE_PATH = REPO / "profiles" / "agb.json"
GATE_NAME = "phase61-close-out"

EXPECTED_PROFILE_VERSION = "16"
# The Phase 61 record names the profile bytes that milestone ran against. Audio
# model 5 later changed only the `agb` audio policy, so the live file has its own
# pin and the dated record keeps the value it observed.
EXPECTED_PROFILE_SHA256 = (
    "13173b1bd1df6daae9a21d1f6eda122f3214547ccd47eb04b6afe0fd500fd12d"
)
LIVE_PROFILE_SHA256 = (
    "da72f9adcf2ea9ab07a285811824df37286470ecb48335b4ca4c486a72fe2f18"
)

REQUIREMENT_IDS = (
    "STOP-01", "STOP-02", "STOP-03", "STOP-04",
    "FEED-01", "FEED-02", "FEED-03",
    "DMA-01", "DMA-02",
    "SVC-01", "SVC-02", "SVC-03",
    "PERF-01", "PERF-02", "PERF-03",
    "CLOSE-01", "CLOSE-02",
)
PHASE_IDS = ("56", "57", "58", "59", "60", "61")

EVIDENCE_CEILING = (
    "Evidence ceiling: named stops, deterministic owned-fixture rows, a sanitized "
    "replay with a named next stop, and paired characterization measurements. No "
    "compatibility, accuracy, playability, real-time, or presentation claim; no "
    "Nintendo BIOS equivalence claim."
)
PHASE61_CAVEAT = (
    "Phase 61 is scored from its tracked close-out records; the phase "
    "verification follows this plan."
)

CLOSE_OUT_KEYS = (
    "schema", "phase", "milestone", "date", "branch", "commit", "ci_commit",
    "ci", "hygiene", "agb_profile_version", "agb_profile_sha256",
    "owner_session", "title_matrix", "archive", "tags", "releases", "claims",
    "phase_verification",
)

CLOSE_OUT_REQUIRED_VALUES = (
    ("schema", "gamebloke.phase61-close-out/1"),
    ("phase", "61"),
    ("milestone", "v16.0"),
    ("ci", "pass"),
    ("hygiene", "pass"),
    ("agb_profile_version", EXPECTED_PROFILE_VERSION),
    ("owner_session", "observed"),
    ("title_matrix", "observed"),
    ("tags", "none"),
    ("releases", "none"),
    ("claims", "none"),
    ("phase_verification", "follows-this-plan"),
)

ARCHIVE_KEYS = ("archive_path", "archive_date", "milestones_entry", "state_updated")

AUDIT_REQUIRED_VALUES = (
    ("milestone", "v16.0"),
    ("milestone_name", "First Playable Boot"),
    ("status", "passed"),
    ("phase61_verification", "follows-plan"),
)

AUDIT_SCORES = (
    ("requirements", "17/17"),
    ("phases", "6/6"),
)

# A 64-hex digest must not appear anywhere except the pinned profile SHA-256;
# the lookarounds keep a 40-hex build commit or a longer run of hex from
# matching.
DIGEST_RE = re.compile(r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])")
FORBIDDEN_PATTERNS = (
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
    (re.compile(r"\.gba\b", re.IGNORECASE), "GBA filename"),
    (re.compile(r"\.sav\b", re.IGNORECASE), "save filename"),
    (re.compile(r"\.srm\b", re.IGNORECASE), "save filename"),
    (re.compile(r"\.bin\b", re.IGNORECASE), "binary filename"),
    (re.compile(r"\.zip\b", re.IGNORECASE), "archive filename"),
    (re.compile(r"BIOS bytes", re.IGNORECASE), "BIOS bytes"),
    (re.compile(r"BIOS file", re.IGNORECASE), "BIOS file"),
)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.*)$")
# A nested-block header may carry no value (`scores:`, `gaps:`, `tech_debt:`),
# so the audit reader accepts zero spaces after the colon.
BLOCK_HEADER_RE = re.compile(r"^([a-z0-9_]+):\s*(.*)$")
INDENTED_RE = re.compile(r"^  ([a-z0-9_]+):\s*(.*)$")
BUILD_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PAIR_RE = re.compile(r"^(\d+)/(\d+)$")
# NUL and C0 controls other than tab, newline and carriage return.
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


class RecordError(Exception):
    """A malformed record; carries a stable reason string."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def bad(reason: str) -> RecordError:
    return RecordError(reason)


def _resolve_phase_dir(phase_dir: str) -> Path:
    """Follow the phase directory into the archived milestone tree when moved."""
    active = WORKSTREAM / "phases" / phase_dir
    if active.is_dir():
        return active
    archived = sorted((WORKSTREAM / "milestones").glob(f"*-phases/{phase_dir}"))
    if len(archived) == 1:
        return archived[0]
    return active


PHASE_PATH = _resolve_phase_dir(PHASE_DIR)
DEFAULT_CLOSE_OUT_PATH = PHASE_PATH / CLOSE_OUT_NAME
DEFAULT_AUDIT_PATH = WORKSTREAM / "milestones" / AUDIT_NAME
DEFAULT_MILESTONES_PATH = WORKSTREAM / MILESTONES_NAME
DEFAULT_ARCHIVE_DIR = WORKSTREAM / "milestones" / ARCHIVE_NAME


def normalize(text: str) -> str:
    """Collapse every run of whitespace so wrapped prose matches a pinned phrase."""
    return " ".join(text.split())


def describe(value: str) -> str:
    """Quote a header value for a finding, redacting anything the gate forbids."""
    for pattern, _label in FORBIDDEN_PATTERNS:
        if pattern.search(value):
            return "<redacted>"
    if DIGEST_RE.search(value) and value.lower() != EXPECTED_PROFILE_SHA256:
        return "<redacted>"
    return repr(value)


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


def parse_frontmatter(text: str) -> Tuple[Dict[str, str], List[str]]:
    """Return the flat header mapping and its key order."""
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


def parse_audit_frontmatter(
    text: str,
) -> Tuple[Dict[str, str], Dict[str, Dict[str, str]], List[str]]:
    """Return (top-level values, nested values, top-level key order).

    A nested block such as `scores:` or `gaps:` becomes a mapping of its
    indented `key: value` lines. Any other indented content (a `tech_debt` list)
    is collected under the `__items__` key so a non-empty gap list is visible.
    """
    if not text.endswith("\n"):
        raise bad("the audit does not end in a newline")
    lines = text[:-1].split("\n")
    if not lines or lines[0] != "---":
        raise bad("audit front matter is missing")
    try:
        close = lines.index("---", 1)
    except ValueError:
        raise bad("audit front matter is unclosed")
    top: Dict[str, str] = {}
    nested: Dict[str, Dict[str, str]] = {}
    order: List[str] = []
    current: Optional[str] = None
    for line in lines[1:close]:
        if not line.strip():
            continue
        found = BLOCK_HEADER_RE.match(line)
        if found is not None:
            current = found.group(1)
            if current in top:
                raise bad("an audit header key is repeated: " + current)
            order.append(current)
            top[current] = found.group(2)
            nested[current] = {}
            continue
        if line.startswith("  ") and current is not None:
            inner = INDENTED_RE.match(line)
            if inner is not None:
                nested[current][inner.group(1)] = inner.group(2)
            else:
                nested[current]["__items__"] = (
                    nested[current].get("__items__", "") + line + "\n")
            continue
        raise bad("an audit header line is not 'key: value'")
    return top, nested, order


def _forbidden_findings(name: str, text: str) -> List[str]:
    """Control-character, forbidden-content and non-profile-digest findings."""
    findings: List[str] = []
    if CONTROL_RE.search(text):
        findings.append("%s: contains NUL or a disallowed control character" % name)
    for pattern, label in FORBIDDEN_PATTERNS:
        if pattern.search(text):
            findings.append("%s: forbidden content: %s" % (name, label))
    for match in DIGEST_RE.finditer(text):
        if match.group(0).lower() != EXPECTED_PROFILE_SHA256:
            findings.append("%s: forbidden content: a 64-hex digest" % name)
            break
    # A digest split across whitespace or a line wrap is not matched above; scan
    # the whitespace-stripped copy so a wrapped record cannot evade. The pinned
    # public profile SHA-256 is the only permitted 64-hex value.
    stripped = re.sub(r"\s+", "", text)
    for match in DIGEST_RE.finditer(stripped):
        if match.group(0).lower() != EXPECTED_PROFILE_SHA256:
            findings.append("%s: forbidden content: a 64-hex digest" % name)
            break
    return findings


def _overclaim_findings(name: str, body: str) -> List[str]:
    """Assertive-overclaim findings for one record body."""
    return [
        "%s: assertive overclaim: %s" % (name, label)
        for label in overclaim.check_docs(body)
    ]


def check_close_out(
    text: str,
    profile_bytes: bytes,
    require_archived: bool,
) -> List[str]:
    """Every finding for the close-out record; an empty list means it passes."""
    findings: List[str] = []
    try:
        header, order = parse_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (CLOSE_OUT_NAME, exc.reason)]

    if list(order[:len(CLOSE_OUT_KEYS)]) != list(CLOSE_OUT_KEYS):
        findings.append(
            "%s: header keys differ from the fixed ordered set" % CLOSE_OUT_NAME)

    for key in CLOSE_OUT_KEYS:
        if key not in header:
            findings.append(
                "%s: missing required key %s" % (CLOSE_OUT_NAME, key))

    for key, value in CLOSE_OUT_REQUIRED_VALUES:
        if key in header and header[key] != value:
            findings.append(
                "%s: %s is %s, expected %r"
                % (CLOSE_OUT_NAME, key, describe(header[key]), value))

    if "date" in header and not DATE_RE.match(header["date"]):
        findings.append(
            "%s: date is %s, expected YYYY-MM-DD"
            % (CLOSE_OUT_NAME, describe(header["date"])))
    if "branch" in header and not header["branch"].strip():
        findings.append("%s: branch is empty" % CLOSE_OUT_NAME)
    for key in ("commit", "ci_commit"):
        if key in header and not BUILD_COMMIT_RE.match(header[key]):
            findings.append(
                "%s: %s is not 40 lowercase hex" % (CLOSE_OUT_NAME, key))

    archive = header.get("archive", "")
    if require_archived:
        if archive != "complete":
            findings.append(
                "%s: archive is %s, expected 'complete'"
                % (CLOSE_OUT_NAME, describe(archive)))
        for key in ARCHIVE_KEYS:
            if key not in header:
                findings.append(
                    "%s: missing archived key %s" % (CLOSE_OUT_NAME, key))
        if header.get("milestones_entry") not in (None, "yes"):
            findings.append(
                "%s: milestones_entry is %s, expected 'yes'"
                % (CLOSE_OUT_NAME, describe(header.get("milestones_entry", ""))))
        if header.get("state_updated") not in (None, "yes", "no"):
            findings.append(
                "%s: state_updated is %s, expected 'yes' or 'no'"
                % (CLOSE_OUT_NAME, describe(header.get("state_updated", ""))))
    elif archive not in ("follows-this-plan", "complete"):
        findings.append(
            "%s: archive is %s, expected 'follows-this-plan' or 'complete'"
            % (CLOSE_OUT_NAME, describe(archive)))

    digest = hashlib.sha256(profile_bytes).hexdigest()
    if digest != LIVE_PROFILE_SHA256:
        findings.append(
            "profiles/agb.json: sha256 is %s, expected %s"
            % (digest, LIVE_PROFILE_SHA256))
    recorded = header.get("agb_profile_sha256", "")
    if recorded and recorded != EXPECTED_PROFILE_SHA256:
        findings.append(
            "%s: agb_profile_sha256 is %s, expected %s"
            % (CLOSE_OUT_NAME, describe(recorded), EXPECTED_PROFILE_SHA256))

    body = body_of(text)
    flat = normalize(body)
    if EVIDENCE_CEILING not in flat:
        findings.append(
            "%s: body is missing the exact evidence-ceiling paragraph"
            % CLOSE_OUT_NAME)
    for phrase in ("Steam Deck", "input-responsive frame"):
        if phrase not in flat:
            findings.append(
                "%s: body is missing the phrase %r" % (CLOSE_OUT_NAME, phrase))

    findings.extend(_overclaim_findings(CLOSE_OUT_NAME, body))
    findings.extend(_forbidden_findings(CLOSE_OUT_NAME, text))
    return findings


def check_audit(text: str) -> List[str]:
    """Every finding for the milestone audit; an empty list means it passes."""
    findings: List[str] = []
    try:
        top, nested, _order = parse_audit_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (AUDIT_NAME, exc.reason)]

    for key, value in AUDIT_REQUIRED_VALUES:
        if key not in top:
            findings.append("%s: missing required key %s" % (AUDIT_NAME, key))
        elif top[key] != value:
            findings.append(
                "%s: %s is %s, expected %r"
                % (AUDIT_NAME, key, describe(top[key]), value))

    if "audited_head" not in top:
        findings.append("%s: missing required key audited_head" % AUDIT_NAME)
    elif not BUILD_COMMIT_RE.match(top["audited_head"]):
        findings.append("%s: audited_head is not 40 lowercase hex" % AUDIT_NAME)

    scores = nested.get("scores", {})
    for key, value in AUDIT_SCORES:
        if key not in scores:
            findings.append(
                "%s: missing required score scores.%s" % (AUDIT_NAME, key))
        elif scores[key] != value:
            findings.append(
                "%s: scores.%s is %s, expected %r"
                % (AUDIT_NAME, key, describe(scores[key]), value))
    for key in ("integration", "flows"):
        value = scores.get(key, "")
        pair = PAIR_RE.match(value)
        if pair is None or pair.group(1) != pair.group(2) or pair.group(1) == "0":
            findings.append(
                "%s: scores.%s is %s, expected N/N with a non-zero N"
                % (AUDIT_NAME, key, describe(value)))

    gaps = nested.get("gaps", {})
    for key in ("requirements", "integration", "flows"):
        if gaps.get(key) != "[]":
            findings.append(
                "%s: gaps.%s is %s, expected []"
                % (AUDIT_NAME, key, describe(gaps.get(key, "<missing>"))))
        if "__items__" in gaps:
            findings.append(
                "%s: gaps.%s is not an empty array" % (AUDIT_NAME, key))

    body = body_of(text)
    for requirement in REQUIREMENT_IDS:
        pattern = r"(?<![A-Z0-9-])" + re.escape(requirement) + r"(?![A-Z0-9-])"
        count = len(re.findall(pattern, body))
        if count != 1:
            findings.append(
                "%s: body must contain %s exactly once (found %d)"
                % (AUDIT_NAME, requirement, count))
    for phase in PHASE_IDS:
        if not re.search(r"^\| " + phase + r" ", body, re.MULTILINE):
            findings.append(
                "%s: body is missing the phase %s row" % (AUDIT_NAME, phase))

    flat = normalize(body)
    if EVIDENCE_CEILING not in flat:
        findings.append(
            "%s: body is missing the exact evidence-ceiling paragraph" % AUDIT_NAME)
    for phrase in ("Steam Deck", "input-responsive frame"):
        if phrase not in flat:
            findings.append(
                "%s: body is missing the phrase %r" % (AUDIT_NAME, phrase))
    if PHASE61_CAVEAT not in flat:
        findings.append(
            "%s: body is missing the Phase 61 follows-plan sentence" % AUDIT_NAME)

    findings.extend(_overclaim_findings(AUDIT_NAME, body))
    findings.extend(_forbidden_findings(AUDIT_NAME, text))
    return findings


def check_archive(
    archive_dir: Path,
    milestones_path: Path,
) -> List[str]:
    """Every finding for the archived layout; an empty list means it passes."""
    findings: List[str] = []
    milestones_dir = archive_dir.parent
    root = milestones_dir.parent

    for name in (ARCHIVED_ROADMAP, ARCHIVED_REQUIREMENTS):
        if not (milestones_dir / name).is_file():
            findings.append("archived %s is missing" % name)

    if not archive_dir.is_dir():
        findings.append("the archived phase directory is missing: %s" % archive_dir)
        return findings

    archived_phases = [
        path for path in archive_dir.iterdir()
        if path.is_dir() and re.match(r"^(?:5[6-9]|6[01])-", path.name)
    ]
    if len(archived_phases) != 6:
        findings.append(
            "archived phase count is %d, expected 6" % len(archived_phases))
    for phase in PHASE_IDS:
        if not any(path.name.startswith(phase + "-") for path in archived_phases):
            findings.append("archived phase directory %s is missing" % phase)

    active_phases_dir = root / "phases"
    if active_phases_dir.is_dir():
        active = [
            path for path in active_phases_dir.iterdir()
            if path.is_dir() and re.match(r"^(?:5[6-9]|6[01])-", path.name)
        ]
        if active:
            findings.append(
                "an active v16 phase directory remains: %s" % active[0].name)

    if not milestones_path.is_file():
        findings.append("%s is missing" % MILESTONES_NAME)
    else:
        try:
            milestones_text = milestones_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            findings.append("%s: unreadable: %s" % (MILESTONES_NAME, exc))
        else:
            if "## v16.0 First Playable Boot" not in milestones_text:
                findings.append(
                    "%s is missing the v16.0 entry" % MILESTONES_NAME)
    return findings


def validate(
    close_out_path: Path,
    audit_path: Path,
    milestones_path: Path,
    archive_dir: Path,
    require_archived: bool,
    profile_path: Path = PROFILE_PATH,
) -> List[str]:
    """Every finding for the supplied paths; an empty list means the gate passes."""
    findings: List[str] = []

    try:
        close_out_text = close_out_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        findings.append("%s: not valid UTF-8 text" % CLOSE_OUT_NAME)
    except OSError as exc:
        findings.append(
            "%s: unreadable: %s" % (CLOSE_OUT_NAME, exc.strerror or exc))
    else:
        try:
            profile_bytes = profile_path.read_bytes()
        except OSError as exc:
            findings.append(
                "profiles/agb.json: unreadable: %s" % (exc.strerror or exc))
        else:
            findings.extend(
                check_close_out(close_out_text, profile_bytes, require_archived))

    try:
        audit_text = audit_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        findings.append("%s: not valid UTF-8 text" % AUDIT_NAME)
    except OSError as exc:
        findings.append(
            "%s: unreadable: %s" % (AUDIT_NAME, exc.strerror or exc))
    else:
        findings.extend(check_audit(audit_text))

    if require_archived:
        findings.extend(check_archive(archive_dir, milestones_path))

    return findings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--close-out", help="path to %s" % CLOSE_OUT_NAME)
    parser.add_argument("--audit", help="path to %s" % AUDIT_NAME)
    parser.add_argument("--milestones", help="path to %s" % MILESTONES_NAME)
    parser.add_argument(
        "--archive-dir", help="path to the archived v16.0 phase directory")
    parser.add_argument("--profile", help="path to profiles/agb.json")
    parser.add_argument(
        "--require-archived", action="store_true",
        help="also require the complete archived milestone layout")
    args = parser.parse_args(argv)

    close_out = Path(args.close_out) if args.close_out else DEFAULT_CLOSE_OUT_PATH
    audit = Path(args.audit) if args.audit else DEFAULT_AUDIT_PATH
    milestones = (
        Path(args.milestones) if args.milestones else DEFAULT_MILESTONES_PATH)
    archive_dir = (
        Path(args.archive_dir) if args.archive_dir else DEFAULT_ARCHIVE_DIR)
    profile = Path(args.profile) if args.profile else PROFILE_PATH

    findings = validate(
        close_out, audit, milestones, archive_dir, args.require_archived, profile)
    if findings:
        for finding in findings:
            print(GATE_NAME + ": " + finding, file=sys.stderr)
        return 2
    print(GATE_NAME + " ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
