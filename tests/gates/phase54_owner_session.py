#!/usr/bin/env python3
"""Hermetic text gate for the Phase 54 owner-session record.

It reads only the tracked `54-OWNER-SESSION.md` and asserts its required ordered
frontmatter, fixed values, allowed status/presentation values, required no-claim
phrases and forbidden content. No private evidence, Docker, host runner, network
or build is needed, and the gate never launches RetroArch.

The gate accepts the unfilled `blocking-human` template so the phase can be
planned and executed before the owner runs the permitted-host session. It fails
any record that claims presentation, playability or real time from the automated
lane, and it rejects private paths, digests, BIOS and save filenames.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

RECORD_NAME = "54-OWNER-SESSION.md"
GATE_NAME = "phase54-owner-session"
PHASE_DIR = "54-visible-retroarch-session-and-golden-sun-replay"


def _resolve_phase_dir(phase_dir: str) -> Path:
    """Follow the phase directory into the archived milestone tree when moved.

    The milestone close-out archives `phases/<dir>` under
    `milestones/<milestone>-phases/<dir>`. Resolve the active location first,
    then the single archived match, so the gate keeps pinning the real record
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


DEFAULT_RECORD_PATH = _resolve_phase_dir(PHASE_DIR) / RECORD_NAME

REQUIRED_KEYS = (
    "schema", "phase", "status", "host", "host_policy", "retroarch_version",
    "core_version", "core_option", "fixture", "fixture_class",
    "frame_observation", "input_response", "save_access", "save_evidence",
    "presentation", "presentation_claim", "playability", "real_time", "claims",
)

REQUIRED_VALUES = (
    ("schema", "gamebloke.phase54-owner-session/1"),
    ("phase", "54"),
    ("host_policy", "permitted-owner-macos"),
    ("core_option", "gamebloke_hle=agb-hle"),
    ("fixture", "owned-hle-input.gba"),
    ("fixture_class", "owned-synthetic"),
    ("save_access", "none-observed"),
    ("presentation_claim", "blocking-human"),
    ("playability", "not-claimed"),
    ("real_time", "not-claimed"),
    ("claims", "none"),
)

ALLOWED_STATUS = ("blocking-human", "observed")
ALLOWED_PRESENTATION = ("<owner fills>", "not-observed", "observed-by-owner")

REQUIRED_PHRASES = (
    "blocking-human",
    "no presentation claim",
    "no playability claim",
    "owned synthetic",
)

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
    (re.compile(r"\.sav\b", re.IGNORECASE), "save filename"),
    (re.compile(r"\.srm\b", re.IGNORECASE), "save filename"),
    (re.compile(r"BIOS bytes", re.IGNORECASE), "BIOS bytes"),
    (re.compile(r"BIOS file", re.IGNORECASE), "BIOS file"),
)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")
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
    """Quote a header value for a finding, redacting anything the gate forbids.

    A wrong-value finding must never republish the content the forbidden patterns
    exist to keep private (for example a digest or a private path), because CI
    captures stderr in public logs.
    """
    for pattern, _label in FORBIDDEN_PATTERNS:
        if pattern.search(value):
            return "<redacted>"
    return repr(value)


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


def check_record(text: str) -> List[str]:
    """Every finding for the record text; an empty list means the gate passes."""
    findings: List[str] = []

    if CONTROL_RE.search(text):
        findings.append("%s: contains NUL or a disallowed control character"
                        % RECORD_NAME)

    try:
        header, order = parse_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (RECORD_NAME, exc.reason)] + findings

    if list(order) != list(REQUIRED_KEYS):
        findings.append("%s: header keys differ from the fixed ordered set"
                        % RECORD_NAME)

    for key in REQUIRED_KEYS:
        if key not in header:
            findings.append("%s: missing required key %s" % (RECORD_NAME, key))

    for key, value in REQUIRED_VALUES:
        if key in header and header[key] != value:
            findings.append("%s: %s is %s, expected %r"
                            % (RECORD_NAME, key, describe(header[key]), value))

    if "status" in header and header["status"] not in ALLOWED_STATUS:
        findings.append(
            "%s: status is %s, expected one of %s"
            % (RECORD_NAME, describe(header["status"]),
               ", ".join(ALLOWED_STATUS)))

    if "presentation" in header and header["presentation"] not in ALLOWED_PRESENTATION:
        findings.append(
            "%s: presentation is %s, expected one of %s"
            % (RECORD_NAME, describe(header["presentation"]),
               ", ".join(ALLOWED_PRESENTATION)))

    flat = normalize(text)
    for phrase in REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append("%s: missing phrase %r" % (RECORD_NAME, phrase))

    for pattern, label in FORBIDDEN_PATTERNS:
        if pattern.search(text):
            findings.append("%s: forbidden content: %s" % (RECORD_NAME, label))

    # A digest split across whitespace or a line wrap is not matched above; scan
    # the whitespace-stripped copy so a wrapped Markdown body cannot evade.
    if DIGEST_RE.search(text) is None and DIGEST_RE.search(re.sub(r"\s+", "", text)):
        findings.append("%s: forbidden content: a 64-hex digest" % RECORD_NAME)

    return findings


def validate(path: Path) -> List[str]:
    """Every finding for the record at path; empty means the gate passes."""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ["%s: not valid UTF-8 text" % RECORD_NAME]
    except OSError as exc:
        return ["%s: unreadable: %s" % (RECORD_NAME, exc.strerror)]
    return check_record(text)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", nargs="?", help="path to 54-OWNER-SESSION.md")
    parser.add_argument(
        "--owner-session", "--replay", dest="record_flag",
        help="path to 54-OWNER-SESSION.md")
    args = parser.parse_args(argv)
    chosen = args.record_flag or args.record
    path = Path(chosen) if chosen else DEFAULT_RECORD_PATH
    findings = validate(path)
    if findings:
        for finding in findings:
            print(GATE_NAME + ": " + finding, file=sys.stderr)
        return 2
    print(GATE_NAME + " ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
