#!/usr/bin/env python3
"""Hermetic text gate for the Phase 54 local/private Golden Sun replay record.

It reads only the tracked `54-REPLAY.md` and asserts its required ordered
frontmatter, fixed and observed values, required phrases and forbidden content.
No private evidence, Docker, host runner, network or build is needed. The
frontmatter parsing mirrors the Phase 48 replay gate: `---` delimiters, one
`key: value` line per header key, a fixed ordered key set and a trailing newline.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

REPLAY_NAME = "54-REPLAY.md"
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


DEFAULT_REPLAY_PATH = _resolve_phase_dir(PHASE_DIR) / REPLAY_NAME

REQUIRED_KEYS = (
    "schema", "phase", "rom_file", "profile", "profile_version",
    "contract_version", "bios_provider", "input_timeline", "build_commit",
    "host", "toolchain", "loader_admission", "status", "stop_reason",
    "termination", "next_stop_pc", "next_stop_cycles", "frame_state",
    "frame_reason", "frame_epoch", "save_access", "save_access_basis",
    "presentation", "presentation_reason", "rom_digest",
)

REQUIRED_VALUES = (
    ("schema", "gamebloke.phase54-replay/1"),
    ("phase", "54"),
    ("rom_file", "Golden Sun (USA, Europe).gba"),
    ("profile", "agb-hle"),
    ("profile_version", "2"),
    ("contract_version", "16"),
    ("bios_provider", "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq"),
    ("input_timeline", "script-zero-events"),
    ("loader_admission", "admitted"),
    ("status", "HARNESS_FAIL"),
    ("stop_reason", "cpu-time-refused"),
    ("termination", "harness-failure"),
    ("next_stop_pc", "not-recorded"),
    ("next_stop_cycles", "759909"),
    ("frame_state", "valid"),
    ("frame_reason", "none"),
    ("frame_epoch", "2"),
    ("save_access", "none-observed"),
    ("save_access_basis", "rom-only runner; no backup device or save path configured"),
    ("presentation", "not-observed"),
    ("presentation_reason", "headless run, no frontend"),
    ("rom_digest", "omitted"),
)

REQUIRED_PHRASES = (
    "one build/host",
    "no compatibility, accuracy, or playability claim",
    "no presentation claim",
    "local/private",
    "loader admission",
    "next stop",
    "frame validity",
    "save access",
    "presentation",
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
    (re.compile(r"gba_bios\.bin", re.IGNORECASE), "BIOS filename"),
    (re.compile(r"bios\.bin", re.IGNORECASE), "BIOS filename"),
    (re.compile(r"owner-roms", re.IGNORECASE), "owner-roms path"),
    (re.compile(r"\.sav\b", re.IGNORECASE), "save filename"),
    (re.compile(r"\.srm\b", re.IGNORECASE), "save filename"),
    (re.compile(r"BIOS bytes", re.IGNORECASE), "BIOS bytes"),
    (re.compile(r"BIOS file", re.IGNORECASE), "BIOS file"),
)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")
BUILD_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
TOKEN_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DECIMAL_RE = re.compile(r"[0-9]+")
PC_RE = re.compile(r"^0x[0-9a-f]{8}$")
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
    exist to keep private (for example the ROM SHA-256), because CI captures
    stderr in public logs.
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


def check_replay(text: str) -> List[str]:
    """Every finding for the record text; an empty list means the gate passes."""
    findings: List[str] = []

    if CONTROL_RE.search(text):
        findings.append("%s: contains NUL or a disallowed control character" % REPLAY_NAME)

    try:
        header, order = parse_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (REPLAY_NAME, exc.reason)] + findings

    if list(order) != list(REQUIRED_KEYS):
        findings.append("%s: header keys differ from the fixed ordered set" % REPLAY_NAME)

    for key in REQUIRED_KEYS:
        if key not in header:
            findings.append("%s: missing required key %s" % (REPLAY_NAME, key))

    for key, value in REQUIRED_VALUES:
        if key in header and header[key] != value:
            if key == "rom_digest":
                findings.append("%s: %s is present; it must be omitted (expected %r)"
                                % (REPLAY_NAME, key, value))
            else:
                findings.append("%s: %s is %s, expected %r"
                                % (REPLAY_NAME, key, describe(header[key]), value))

    build_commit = header.get("build_commit", "")
    if not BUILD_COMMIT_RE.match(build_commit):
        findings.append("%s: build_commit is not 40 lowercase hex" % REPLAY_NAME)

    for key in ("stop_reason", "termination"):
        value = header.get(key, "")
        if not TOKEN_RE.match(value):
            findings.append("%s: %s is not a lowercase hyphenated token" % (REPLAY_NAME, key))

    pc = header.get("next_stop_pc", "")
    if pc != "not-recorded" and not PC_RE.match(pc):
        findings.append("%s: next_stop_pc is not 0x + 8 lowercase hex or not-recorded"
                        % REPLAY_NAME)

    cycles = header.get("next_stop_cycles", "")
    if DECIMAL_RE.fullmatch(cycles) is None:
        findings.append("%s: next_stop_cycles is not decimal" % REPLAY_NAME)

    flat = normalize(text)
    for phrase in REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append("%s: missing phrase %r" % (REPLAY_NAME, phrase))

    for pattern, label in FORBIDDEN_PATTERNS:
        if pattern.search(text):
            findings.append("%s: forbidden content: %s" % (REPLAY_NAME, label))

    # A digest split across whitespace or a line wrap is not matched above; scan
    # the whitespace-stripped copy so a wrapped Markdown body cannot evade.
    if DIGEST_RE.search(text) is None and DIGEST_RE.search(re.sub(r"\s+", "", text)):
        findings.append("%s: forbidden content: a 64-hex digest" % REPLAY_NAME)

    return findings


def validate(path: Path) -> List[str]:
    """Every finding for the record at path; empty means the gate passes."""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ["%s: not valid UTF-8 text" % REPLAY_NAME]
    except OSError as exc:
        return ["%s: unreadable: %s" % (REPLAY_NAME, exc.strerror)]
    return check_replay(text)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", nargs="?", help="path to 54-REPLAY.md")
    parser.add_argument("--replay", dest="replay_flag", help="path to 54-REPLAY.md")
    args = parser.parse_args(argv)
    chosen = args.replay_flag or args.replay
    path = Path(chosen) if chosen else DEFAULT_REPLAY_PATH
    findings = validate(path)
    if findings:
        for finding in findings:
            print("phase54-replay: " + finding, file=sys.stderr)
        return 2
    print("phase54-replay ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
