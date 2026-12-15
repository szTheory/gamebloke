#!/usr/bin/env python3
"""Hermetic gate for the Phase 66 Deck retest record.

It reads only the tracked `66-RETEST.md`. No private evidence, Docker, host
runner, network or build is needed, and the gate never launches RetroArch.

The unfilled `blocking-human` template passes. An `observed` record passes only
when every owner field is filled from a real report, the core version is not the
v16 build, each row names an allowlisted alias with a shared stop name or an
accepted reached-frame detail, and the `advanced` value of each row equals the
value derived from the pinned v16 stop. FRAME-01 has three values only
(`pending`, `classified`, `not-observed`); a blocked or aborted run records
nothing. The record is scanned for private content and assertive overclaims.
"""

from __future__ import annotations

import argparse
import re
import sys
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# `python3 -I` drops the script directory from sys.path; restore it so the
# sibling gates are importable in both modes.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import phase49_evidence as overclaim  # noqa: E402
import phase63_diagnosis as phase63  # noqa: E402
import planning_guard  # noqa: E402
from phase61_title_matrix import (  # noqa: E402
    ALLOWED_ALIASES, REACHED_FRAME_DETAILS, REJECTED_STOP_DETAILS,
    shared_stop_names)

RECORD_NAME = "66-RETEST.md"
RUNBOOK_NAME = "66-RUNBOOK.md"
HANDOFF_SENTENCE = "fulfilled by the milestone lifecycle after Phase 66 verification"
GATE_NAME = "phase66-retest"
PHASE_DIR = "66-deck-retest-and-close-out"
DEFAULT_RECORD_PATH = phase63._resolve_phase_dir(PHASE_DIR) / RECORD_NAME
DEFAULT_RUNBOOK_PATH = phase63._resolve_phase_dir(PHASE_DIR) / RUNBOOK_NAME

SKIP_LINE = (
    "SKIPPED: phase66-retest checked nothing: the private planning submodule "
    "is not checked out (run scripts/setup-planning.sh)")

REQUIRED_KEYS = (
    "schema", "phase", "status", "host_policy", "host", "build_tag",
    "retroarch_version", "core_version", "core_option", "progress_option",
    "profile", "profile_version", "contract_version", "content_class",
    "content_scope", "save_access", "save_evidence", "frame01",
    "frame01_class", "frame01_core_class", "frame01_report",
    "frame01_window_frames", "frame01_sustained_blank",
    "frame01_new_content_after_blank", "frame01_final_uniform",
    "frame01_unsampled", "presentation_claim", "playability", "real_time",
    "close_04", "claims",
)
RETEST_BUILD_TAG = "v0.3.0-alpha.3"
REQUIRED_VALUES = (
    ("schema", "gamebloke.phase66-retest/1"),
    ("phase", "66"),
    ("host_policy", "permitted-owner-deck"),
    ("build_tag", RETEST_BUILD_TAG),
    ("core_option", "gamebloke_hle=agb-hle"),
    ("progress_option", "gamebloke_progress=enabled"),
    ("profile", "agb-hle"),
    ("profile_version", "8"),
    ("contract_version", "16"),
    ("content_class", "owner-commercial"),
    ("content_scope", "selected-titles"),
    ("save_access", "none-observed"),
    ("presentation_claim", "blocking-human"),
    ("playability", "not-claimed"),
    ("real_time", "not-claimed"),
    ("close_04", "milestone-lifecycle"),
    ("claims", "none"),
)
ALLOWED_STATUS = ("blocking-human", "observed")
FRAME01_VALUES = ("pending", "classified", "not-observed")
FRAME01_FIELDS = (
    "frame01_core_class", "frame01_report", "frame01_window_frames",
    "frame01_sustained_blank", "frame01_new_content_after_blank",
    "frame01_final_uniform", "frame01_unsampled")

OWNER_FIELDS = ("host", "retroarch_version", "core_version", "save_evidence")
BANNED_HOSTS = ("automated", "synthetic", "ci", "fixture")
PLACEHOLDER_PREFIX = "<owner fills"
V16_CORE_VERSION = "v0.3.0-alpha.1"

REQUIRED_ALIASES = ("golden-sun-usa-europe", "owner-title-a", "owner-title-b")
ROW_HEADER = ("alias", "outcome", "detail", "pc", "advanced")
OUTCOMES = ("named-stop", "reached-frame")
ADVANCED_VALUES = ("yes", "no", "not-applicable")
PC_RE = re.compile(r"^0x[0-9A-F]{8}$")
ALIAS_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")

# The pinned v16 stop (detail, pc) of each title the retest compares against.
# owner-title-a reached a frame in v16 and has no stop to compare.
V16_STOPS = {
    "golden-sun-usa-europe": ("invalid-argument", "0x0808F520"),
    "owner-title-b": ("unsupported-hle-swi", "0x0805DCC4"),
    "owner-title-c": ("dma-unit-refusal", "0x080321D4"),
    "owner-title-d": ("dma-unit-refusal", "0x08017BE8"),
    "owner-title-e": ("dma-unit-refusal", "0x08152F94"),
}

REQUIRED_SECTIONS = ("Rows", "FRAME-01", "Notes", "Handoff", "Evidence ceiling")
REQUIRED_PHRASES = (
    "by alias only",
    "No compatibility, accuracy, playability, real-time, or presentation claim.",
    "No Nintendo BIOS equivalence claim.",
    "CLOSE-04",
    "milestone lifecycle",
    "Phase 66 verification",
    HANDOFF_SENTENCE,
)
AUDIT_CLAIM_RE = re.compile(
    r"audit\s+(?:passed|completed)|milestone\s+(?:was|is|has\s+been)\s+"
    r"(?:archived|closed)|archived\s+in\s+this\s+phase", re.IGNORECASE)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
DIGEST_RE = re.compile(phase63.PRIVATE_PATTERNS[0][0])


def describe(value: str) -> str:
    """Quote a value for a finding, redacting anything the gate forbids."""
    for pattern, _label in phase63.PRIVATE_PATTERNS:
        if re.search(pattern, value, re.IGNORECASE):
            return "<redacted>"
    if CONTROL_RE.search(value):
        return "<redacted>"
    return repr(value)


def is_unfilled(value: str) -> bool:
    return not value.strip() or value.strip().startswith(PLACEHOLDER_PREFIX)


def derive_advanced(alias: str, outcome: str, detail: str, pc: str) -> str:
    """The `advanced` value the pinned v16 baseline forces for a row."""
    if alias not in V16_STOPS:
        return "not-applicable"
    if outcome == "named-stop" and V16_STOPS[alias] == (detail, pc):
        return "no"
    return "yes"


def _check_header(header: Dict[str, str], order: List[str],
                  findings: List[str]) -> None:
    if tuple(order) != REQUIRED_KEYS:
        findings.append("header keys differ from the fixed ordered set")
    for key in REQUIRED_KEYS:
        if key not in header:
            findings.append("missing required key %s" % key)
    for key, value in REQUIRED_VALUES:
        if key in header and header[key] != value:
            findings.append("%s is %s, expected %r"
                            % (key, describe(header[key]), value))
    status = header.get("status", "")
    if status not in ALLOWED_STATUS:
        findings.append("status is %s, expected one of %s"
                        % (describe(status), ", ".join(ALLOWED_STATUS)))
    frame01 = header.get("frame01", "")
    if frame01 not in FRAME01_VALUES:
        findings.append("frame01 is %s, expected one of %s"
                        % (describe(frame01), ", ".join(FRAME01_VALUES)))


def _check_status(header: Dict[str, str], rows: List[List[str]],
                  findings: List[str]) -> None:
    status = header.get("status", "")
    if status == "blocking-human":
        if rows:
            findings.append("a blocking-human record has rows")
        if header.get("frame01") != "pending":
            findings.append("a blocking-human record must keep frame01 pending")
        if header.get("frame01_class") != "none":
            findings.append("a blocking-human record must keep frame01_class none")
        for key in FRAME01_FIELDS:
            if header.get(key) != "n/a":
                findings.append("a blocking-human record must keep %s n/a" % key)
    elif status == "observed":
        if header.get("frame01") == "pending":
            findings.append("an observed record cannot leave frame01 pending")
        # No-synthesis rule.
        for key in OWNER_FIELDS:
            if is_unfilled(header.get(key, "")):
                findings.append("observed record leaves %s unfilled" % key)
        if header.get("host", "").strip().lower() in BANNED_HOSTS:
            findings.append("observed host is %s, expected an owner host"
                            % describe(header.get("host", "")))
        core = header.get("core_version", "")
        if core.strip() and not is_unfilled(core):
            if core.strip() == V16_CORE_VERSION:
                findings.append(
                    "observed core_version is the v16 build, not a retest")
            elif "0.3.0" not in core:
                findings.append(
                    "observed core_version does not name a 0.3.0 build")


def _check_rows(header: Dict[str, str], rows: List[List[str]],
                findings: List[str]) -> Dict[str, Tuple[str, str, str]]:
    """Validate the rows of an observed record; return alias -> (outcome, detail, pc)."""
    stops = shared_stop_names()
    seen: Dict[str, Tuple[str, str, str]] = {}
    for cells in rows:
        if len(cells) != len(ROW_HEADER):
            findings.append("a row does not have five cells")
            continue
        alias, outcome, detail, pc, advanced = cells
        if not ALIAS_RE.match(alias):
            findings.append("alias %s is not a lowercase hyphenated token"
                            % describe(alias))
        elif alias not in ALLOWED_ALIASES:
            findings.append("alias %s is not in the pinned allowlist"
                            % describe(alias))
        if alias in seen:
            findings.append("duplicate alias %s" % describe(alias))
        if outcome not in OUTCOMES:
            findings.append("outcome is %s, expected named-stop or reached-frame"
                            % describe(outcome))
            continue
        seen[alias] = (outcome, detail, pc)
        if outcome == "named-stop":
            if detail in REJECTED_STOP_DETAILS:
                findings.append(
                    "named-stop detail %s is a placeholder or refusal name"
                    % describe(detail))
            elif detail not in stops:
                findings.append(
                    "named-stop detail %s is not a shared stop name"
                    % describe(detail))
            if not PC_RE.match(pc):
                findings.append("pc %s is not 0x plus eight uppercase hex digits"
                                % describe(pc))
        else:
            if detail not in REACHED_FRAME_DETAILS:
                findings.append(
                    "reached-frame detail %s is not an accepted observation"
                    % describe(detail))
            if pc != "none":
                findings.append("a reached-frame row must have pc none")
        expected = derive_advanced(alias, outcome, detail, pc)
        if advanced != expected:
            findings.append(
                "advanced for %s is %s, derived value is %s"
                % (describe(alias), describe(advanced), expected))
    for alias in REQUIRED_ALIASES:
        if alias not in seen:
            findings.append("missing the required row for %s" % alias)
    return seen


CORE_CLASSES = ("null", "guest-stall", "slow-progress", "named-stop")
CLASSES = ("guest-stall", "slow-progress", "named-stop")
MIN_WINDOW_FRAMES = 600
STALL_SNAPSHOT_REPORT = "snapshot-600"


def _int_field(header: Dict[str, str], key: str,
               findings: List[str]) -> Optional[int]:
    value = header.get(key, "")
    if re.fullmatch(r"[0-9]+", value):
        return int(value)
    findings.append("%s is %s, expected a non-negative integer"
                    % (key, "n/a" if value == "n/a" else describe(value)))
    return None


def _bool_field(header: Dict[str, str], key: str,
                findings: List[str]) -> Optional[bool]:
    value = header.get(key, "")
    if value in ("true", "false"):
        return value == "true"
    findings.append("%s is %s, expected true or false"
                    % (key, "n/a" if value == "n/a" else describe(value)))
    return None


def _check_frame01(header: Dict[str, str],
                   seen: Dict[str, Tuple[str, str, str]],
                   findings: List[str]) -> None:
    """The FRAME-01 outcome must be forced by the counters and the report."""
    frame01 = header.get("frame01", "")
    cls = header.get("frame01_class", "")
    core = header.get("frame01_core_class", "")
    report = header.get("frame01_report", "")
    if core not in CORE_CLASSES:
        findings.append("frame01_core_class is %s, expected one of %s"
                        % (describe(core), ", ".join(CORE_CLASSES)))
    if report not in ("stop", "close", STALL_SNAPSHOT_REPORT):
        findings.append("frame01_report is %s, expected stop, close, or %s"
                        % (describe(report), STALL_SNAPSHOT_REPORT))
    a_row = seen.get("owner-title-a")
    a_stop = a_row is not None and a_row[0] == "named-stop"

    if a_stop and cls != "named-stop":
        findings.append("a named stop in the owner-title-a row requires "
                        "the named-stop class")

    if frame01 == "not-observed":
        if cls != "none":
            findings.append("a not-observed record must have class none")
        if core == "named-stop":
            findings.append("a not-observed record cannot carry a named-stop "
                            "core class")
        if report != "close":
            findings.append("a not-observed record needs report close")
        window = _int_field(header, "frame01_window_frames", findings)
        if window is not None and window < MIN_WINDOW_FRAMES:
            findings.append("a not-observed window is below %d guest frames"
                            % MIN_WINDOW_FRAMES)
        if _bool_field(header, "frame01_sustained_blank", findings) is True:
            findings.append("a sustained blank cannot be not-observed")
        if a_row is None or a_row[0] != "reached-frame":
            findings.append("a not-observed record needs an owner-title-a "
                            "reached-frame row")
    elif frame01 == "classified":
        if cls not in CLASSES:
            findings.append("a classified record needs a class of %s"
                            % ", ".join(CLASSES))
            return
        if cls != core:
            findings.append("frame01_class differs from the class the core "
                            "printed")
        if cls == "named-stop":
            if report != "stop":
                findings.append("a named-stop class needs report stop")
            if not a_stop:
                findings.append("a named-stop class needs a named-stop "
                                "owner-title-a row")
            return
        window = _int_field(header, "frame01_window_frames", findings)
        if report == STALL_SNAPSHOT_REPORT and cls == "guest-stall":
            if window is not None and window != MIN_WINDOW_FRAMES:
                findings.append("a stall snapshot must cover exactly %d guest frames"
                                % MIN_WINDOW_FRAMES)
        elif report != "close":
            findings.append("a %s class needs report close" % cls)
        blank = _bool_field(header, "frame01_sustained_blank", findings)
        new = _int_field(header, "frame01_new_content_after_blank", findings)
        if blank is False:
            findings.append("a %s class needs a sustained blank" % cls)
        if cls == "guest-stall":
            uniform = _bool_field(header, "frame01_final_uniform", findings)
            unsampled = _int_field(header, "frame01_unsampled", findings)
            if uniform is False:
                findings.append("a guest-stall class needs a uniform final "
                                "frame")
            if new:
                findings.append("a guest-stall class needs zero new content "
                                "after the blank")
            if unsampled:
                findings.append("a guest-stall class needs zero unsampled "
                                "frames")
        elif new == 0:
            findings.append("a slow-progress class needs new content after "
                            "the blank")


NOTE_WORDS = frozenset((
    "a about after and at audio black but did first frame frames from got had "
    "hit in intro is it late later menu more new no not of on one past "
    "picture place press reached same screen second seconds slow slowly sound "
    "start stop stopped tearing tore the then to was white with").split())
NOTE_LIMIT = 160
NOTES_RULE_SENTENCE = (
    "Notes use only a closed list of plain words, not a name filter, so a "
    "note says what happened and never names a game.")
NOTE_LINE_RE = re.compile(r"^- ([a-z0-9-]+): (.+)$")
HEX_ADDRESS_RE = re.compile(r"\b0x[0-9A-Fa-f]+\b")


def _note_ok(text: str) -> bool:
    """True when every word is pinned, a stop name, an alias, a number or hex."""
    lowered = text.lower()
    for name in sorted(set(ALLOWED_ALIASES) | set(shared_stop_names()),
                       key=len, reverse=True):
        lowered = re.sub(r"(?<![a-z0-9-])%s(?![a-z0-9-])" % re.escape(name),
                         " ", lowered)
    lowered = HEX_ADDRESS_RE.sub(" ", lowered)
    for word in re.findall(r"[a-z0-9]+", lowered):
        if word not in NOTE_WORDS and not word.isdigit():
            return False
    return True


def _check_notes(body: str, parts: Dict[str, str],
                 findings: List[str]) -> None:
    for line in parts.get("Notes", "").split("\n"):
        line = line.strip()
        if not line or line == NOTES_RULE_SENTENCE:
            continue
        found = NOTE_LINE_RE.match(line)
        if found is None:
            findings.append("a Notes line is not '- <alias>: <text>'")
            continue
        alias, text = found.groups()
        if alias not in ALLOWED_ALIASES:
            findings.append("a note names an alias outside the allowlist")
        if len(text) > NOTE_LIMIT:
            findings.append("a note is over %d characters" % NOTE_LIMIT)
        if not _note_ok(text):
            findings.append("a note word is outside the pinned vocabulary")
    # A note-shaped line anywhere else would bypass the vocabulary rule.
    alias_pattern = "|".join(re.escape(a) for a in ALLOWED_ALIASES)
    outside = re.sub(r"(?ms)^## Notes\n.*?(?=^## |\Z)", "", body)
    if re.search(r"(?m)^- (?:%s):" % alias_pattern, outside):
        findings.append("a note is outside the Notes section")


def check_extra(header: Dict[str, str], seen: Dict[str, Tuple[str, str, str]],
                parts: Dict[str, str], findings: List[str]) -> None:
    """Rules that need the parsed rows of an observed record."""
    _check_frame01(header, seen, findings)


def check_record(text: str) -> List[str]:
    """Every finding for the record text; an empty list means the gate passes."""
    findings: List[str] = []
    if CONTROL_RE.search(text):
        findings.append("contains NUL or a disallowed control character")
    if not text.endswith("\n"):
        findings.append("the record does not end in a newline")

    header, order, body = phase63.split_record(text)
    if not order:
        return ["front matter is missing or malformed"] + findings
    _check_header(header, order, findings)

    parts = phase63.sections(body)
    for name in REQUIRED_SECTIONS:
        if name not in parts:
            findings.append("missing the %r section" % name)

    columns, rows = phase63.table(parts.get("Rows", ""))
    if parts.get("Rows") is not None and columns != ROW_HEADER:
        findings.append("the Rows table header is not "
                        "'| alias | outcome | detail | pc | advanced |'")
    _check_status(header, rows, findings)
    seen: Dict[str, Tuple[str, str, str]] = {}
    if header.get("status") == "observed":
        seen = _check_rows(header, rows, findings)
        check_extra(header, seen, parts, findings)

    _check_notes(body, parts, findings)

    flat = " ".join(text.split())
    for phrase in REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append("missing phrase %r" % phrase)
    if AUDIT_CLAIM_RE.search(body):
        findings.append("the record states the audit or archive was done here")

    for pattern, label in phase63.PRIVATE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            findings.append("private content: " + label)
    if (not DIGEST_RE.search(text)
            and DIGEST_RE.search(re.sub(r"\s+", "", text))):
        findings.append("private content: a 64-hex digest")
    findings.extend(overclaim.check_docs(body))
    return ["%s: %s" % (RECORD_NAME, finding) for finding in findings]


RUNBOOK_TOKENS = (
    RETEST_BUILD_TAG, "gamebloke_progress", "Close Content", "disabled",
    "Show Hidden Files", "Core Information", "grep -H Gamebloke",
    "gamebloke-lines.txt", "golden-sun-usa-europe", "owner-title-a",
    "owner-title-b", "blocking-human", "CLOSE-04", "milestone lifecycle",
    "Phase 66 verification", HANDOFF_SENTENCE, "last report",
)
RUNBOOK_COMMAND = (
    "grep -H Gamebloke .var/app/org.libretro.RetroArch/config/retroarch/logs/*"
    " > gamebloke-lines.txt")


def check_runbook(text: str) -> List[str]:
    """Every finding for the runbook text; an empty list means it passes."""
    findings: List[str] = []
    if CONTROL_RE.search(text):
        findings.append("contains NUL or a disallowed control character")
    header, order, body = phase63.split_record(text)
    if header.get("schema") != "gamebloke.phase66-runbook/1":
        findings.append("schema is not gamebloke.phase66-runbook/1")
    if header.get("phase") != "66":
        findings.append("phase is not 66")
    flat = " ".join(text.split())
    for token in RUNBOOK_TOKENS:
        if token not in flat:
            findings.append("missing runbook text %r" % token)
    if RUNBOOK_COMMAND not in flat:
        findings.append("missing the exact log extraction command")
    if re.search(r"\$HOME|\$\{HOME\}", text):
        findings.append("shell variable syntax ($HOME) in the runbook")
    if "~" in text:
        findings.append("tilde path syntax in the runbook")
    for pattern, label in phase63.PRIVATE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            findings.append("private content: " + label)
    if (not DIGEST_RE.search(text)
            and DIGEST_RE.search(re.sub(r"\s+", "", text))):
        findings.append("private content: a 64-hex digest")
    findings.extend(overclaim.check_docs(body))
    return ["%s: %s" % (RUNBOOK_NAME, finding) for finding in findings]


def validate_runbook(path: Path) -> List[str]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ["%s: not valid UTF-8 text" % RUNBOOK_NAME]
    except OSError as exc:
        return ["%s: unreadable: %s" % (RUNBOOK_NAME, exc.strerror)]
    return check_runbook(text)


def validate(path: Path) -> List[str]:
    """Every finding for the record at path; an empty list means it passes."""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ["%s: not valid UTF-8 text" % RECORD_NAME]
    except OSError as exc:
        return ["%s: unreadable: %s" % (RECORD_NAME, exc.strerror)]
    return check_record(text)


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        planning_guard.require_planning()
    except unittest.SkipTest:
        print(SKIP_LINE)
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", help="path to 66-RETEST.md")
    parser.add_argument("--runbook", help="path to 66-RUNBOOK.md")
    args = parser.parse_args(argv)

    findings = validate(Path(args.record) if args.record
                        else DEFAULT_RECORD_PATH)
    findings += validate_runbook(Path(args.runbook) if args.runbook
                                 else DEFAULT_RUNBOOK_PATH)
    if findings:
        for finding in findings:
            print(GATE_NAME + ": " + finding, file=sys.stderr)
        return 2
    print(GATE_NAME + " ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
