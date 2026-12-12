#!/usr/bin/env python3
"""Hermetic text gate for the Phase 56 local/private Golden Sun replay record.

It reads only the tracked `56-REPLAY.md` and asserts its required ordered
frontmatter, fixed and observed values, the additive next-stop fields, the
collapse rule for a time refusal, the rom-unavailable blocking record, required
phrases and forbidden content. No private evidence, Docker, host runner, network
or build is needed. The frontmatter parsing mirrors the Phase 54 replay gate:
`---` delimiters, one `key: value` line per header key, a fixed ordered key set
and a trailing newline.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

REPLAY_NAME = "56-REPLAY.md"
PHASE_DIR = "56-named-stop-attribution"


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
    "termination", "next_stop_kind", "next_stop_subreason", "next_stop_pc",
    "next_stop_opcode", "next_stop_swi", "next_stop_cycles", "frame_state",
    "frame_reason", "frame_epoch", "save_access", "save_access_basis",
    "presentation", "presentation_reason", "rom_digest",
)

# Fixed for every Phase 56 record. `loader_admission` and `input_timeline` are
# combination-dependent and validated below.
REQUIRED_VALUES = (
    ("schema", "gamebloke.phase56-replay/1"),
    ("phase", "56"),
    ("rom_file", "golden-sun-usa-europe"),
    ("profile", "agb-hle"),
    ("profile_version", "5"),
    ("contract_version", "16"),
    ("bios_provider", "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq,div,sqrt,lz77uncompvram,registerramreset"),
    ("save_access", "none-observed"),
    ("save_access_basis", "rom-only runner; no backup device or save path configured"),
    ("presentation", "not-observed"),
    ("presentation_reason", "headless run, no frontend"),
    ("rom_digest", "omitted"),
)

# The four allowed (status, stop_reason, termination) shapes. GUEST_STOP is
# `<kind>`/`<kind>` and checked separately; BLOCKED is the rom-unavailable branch.
RUN_COMBINATIONS = frozenset({
    ("TIMEOUT", "cycle-budget", "timeout"),
    ("HARNESS_FAIL", "cpu-time-refused", "harness-failure"),
})
BLOCKED_COMBINATION = ("BLOCKED", "rom-unavailable", "not-run")

# The 16 non-OK gbl_time_status names (src/stop_names.h). A time refusal must
# name one of these, never `cpu-time-refused`, `none`, or `not-recorded`.
TIME_STATUS_NAMES = frozenset({
    "invalid-argument", "backward", "cycle-overflow", "sequence-exhausted",
    "generation-exhausted", "event-capacity", "event-dispatch-limit",
    "input-capacity", "input-overlap", "input-mask", "audio-capture-limit",
    "dma-unit-refusal", "dma-unsupported", "dma-event-dispatch-limit",
    "dma-invalid-argument", "dma-allocation",
})

# Shared stop-kind names (src/stop_names.h), including `none` and `unknown`.
STOP_KIND_NAMES = frozenset({
    "none", "unsupported-instruction", "bus-error", "counter-overflow",
    "reset-no-bios", "undefined-no-bios", "swi-no-bios",
    "prefetch-abort-no-bios", "data-abort-no-bios", "irq-no-bios",
    "fiq-no-bios", "coprocessor-no-bios", "unpredictable-instruction",
    "later-architecture-instruction", "internal-error", "stop-requested",
    "halt-deadlock", "unsupported-hle-swi", "hle-cpuset-guard",
    "hle-service-not-implemented", "hle-irq-handler-zero",
    "hle-irq-stack-invalid", "hle-irq-handler-bios", "hle-irq-handler-io",
    "hle-irq-handler-unaligned", "hle-irq-handler-unmapped", "hle-irq-nested",
    "hle-cpufastset-guard", "hle-div-zero", "hle-lz77-guard", "unknown",
})

FRAME_STATES = frozenset({"invalid", "incomplete", "valid"})

# The BLOCKED/rom-unavailable record must leave every observation unrecorded.
BLOCKED_FIELDS = (
    ("input_timeline", "not-run"),
    ("loader_admission", "not-run"),
    ("next_stop_kind", "not-recorded"),
    ("next_stop_subreason", "not-recorded"),
    ("next_stop_pc", "not-recorded"),
    ("next_stop_opcode", "not-recorded"),
    ("next_stop_swi", "none"),
    ("next_stop_cycles", "not-recorded"),
    ("frame_state", "invalid"),
    ("frame_reason", "not-recorded"),
    ("frame_epoch", "not-recorded"),
)

REQUIRED_PHRASES = (
    "one build/host",
    "local/private",
    "loader admission",
    "next stop",
    "frame validity",
    "save access",
    "presentation",
    "no compatibility, accuracy, or playability claim",
    "no presentation claim",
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
    (re.compile(r"\.gba\b", re.IGNORECASE), "commercial .gba filename"),
    (re.compile(r"BIOS bytes", re.IGNORECASE), "BIOS bytes"),
    (re.compile(r"BIOS file", re.IGNORECASE), "BIOS file"),
)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")
BUILD_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
TOKEN_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DECIMAL_RE = re.compile(r"[0-9]+")
PC_RE = re.compile(r"^0x[0-9a-f]{8}$")
SWI_RE = re.compile(r"^0x[0-9a-f]{2}$")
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


def _check_combination(header: Dict[str, str], findings: List[str]) -> Optional[bool]:
    """Validate the status triple and its dependent fields.

    Returns True for a run (loader admitted, script timeline), False for the
    rom-unavailable BLOCKED record, or None when the combination is unknown.
    """
    status = header.get("status", "")
    reason = header.get("stop_reason", "")
    term = header.get("termination", "")
    combo = (status, reason, term)

    if status == "GUEST_STOP":
        if reason != term or reason not in STOP_KIND_NAMES:
            findings.append(
                "%s: status/stop_reason/termination is not an allowed combination"
                % REPLAY_NAME)
            return None
        run = True
    elif combo in RUN_COMBINATIONS:
        run = True
    elif combo == BLOCKED_COMBINATION:
        run = False
    else:
        findings.append(
            "%s: status/stop_reason/termination is not an allowed combination"
            % REPLAY_NAME)
        return None

    if run:
        if header.get("loader_admission") != "admitted":
            findings.append(
                "%s: loader_admission is %s, expected 'admitted' for a run"
                % (REPLAY_NAME, describe(header.get("loader_admission", ""))))
        timeline = header.get("input_timeline", "")
        if not timeline.startswith("script-") or not TOKEN_RE.match(timeline):
            findings.append(
                "%s: input_timeline is %s, expected a script-* token for a run"
                % (REPLAY_NAME, describe(timeline)))
    else:
        for key, expected in BLOCKED_FIELDS:
            if header.get(key) != expected:
                findings.append(
                    "%s: %s is %s, expected %r for the rom-unavailable record"
                    % (REPLAY_NAME, key, describe(header.get(key, "")), expected))
    return run


def _check_next_stop(header: Dict[str, str], findings: List[str]) -> None:
    """Validate the additive next-stop fields and the collapse rule."""
    status = header.get("status", "")

    kind = header.get("next_stop_kind", "")
    if kind != "not-recorded" and not TOKEN_RE.match(kind):
        findings.append(
            "%s: next_stop_kind is not a lowercase hyphenated token" % REPLAY_NAME)

    subreason = header.get("next_stop_subreason", "")
    if subreason != "not-recorded" and not TOKEN_RE.match(subreason):
        findings.append(
            "%s: next_stop_subreason is not a lowercase hyphenated token"
            % REPLAY_NAME)

    pc = header.get("next_stop_pc", "")
    if pc != "not-recorded" and not PC_RE.match(pc):
        findings.append(
            "%s: next_stop_pc is not 0x + 8 lowercase hex or not-recorded"
            % REPLAY_NAME)

    opcode = header.get("next_stop_opcode", "")
    if opcode != "not-recorded" and not PC_RE.match(opcode):
        findings.append(
            "%s: next_stop_opcode is not 0x + 8 lowercase hex or not-recorded"
            % REPLAY_NAME)

    swi = header.get("next_stop_swi", "")
    if swi != "none" and not SWI_RE.match(swi):
        findings.append(
            "%s: next_stop_swi is not 0x + 2 lowercase hex or none"
            % REPLAY_NAME)

    cycles = header.get("next_stop_cycles", "")
    if cycles != "not-recorded" and DECIMAL_RE.fullmatch(cycles) is None:
        findings.append(
            "%s: next_stop_cycles is not decimal or not-recorded" % REPLAY_NAME)

    if status == "BLOCKED":
        # BLOCKED field equality is already enforced by _check_combination; the
        # rom-unavailable branch is exempt from the collapse rule.
        return

    if status == "TIMEOUT":
        for key, expected in (
                ("next_stop_kind", "none"),
                ("next_stop_subreason", "none"),
                ("next_stop_pc", "not-recorded"),
                ("next_stop_opcode", "not-recorded"),
                ("next_stop_swi", "none")):
            if header.get(key) != expected:
                findings.append(
                    "%s: a timeout record must not carry a stop: %s is %s"
                    % (REPLAY_NAME, key, describe(header.get(key, ""))))
        return

    if status == "HARNESS_FAIL" and header.get("stop_reason") == "cpu-time-refused":
        if subreason not in TIME_STATUS_NAMES:
            findings.append(
                "%s: a time refusal needs a named sub-reason, not %s"
                % (REPLAY_NAME, describe(subreason)))
        return

    if status == "GUEST_STOP":
        if kind not in STOP_KIND_NAMES:
            findings.append(
                "%s: a guest stop needs a known stop-kind token, not %s"
                % (REPLAY_NAME, describe(kind)))
        if subreason != "none":
            findings.append(
                "%s: a guest stop must not carry a time sub-reason: "
                "next_stop_subreason is %s"
                % (REPLAY_NAME, describe(subreason)))
        if pc != "not-recorded" and not PC_RE.match(pc):
            findings.append(
                "%s: a guest stop needs a hex or not-recorded next_stop_pc"
                % REPLAY_NAME)
        if opcode != "not-recorded" and not PC_RE.match(opcode):
            findings.append(
                "%s: a guest stop needs a hex or not-recorded next_stop_opcode"
                % REPLAY_NAME)
        if swi != "none" and not SWI_RE.match(swi):
            findings.append(
                "%s: a guest stop needs a hex or none next_stop_swi" % REPLAY_NAME)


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

    for key in ("host", "toolchain"):
        value = header.get(key, "")
        if not value.strip():
            findings.append("%s: %s is empty" % (REPLAY_NAME, key))
        elif any(pattern.search(value) for pattern, _label in FORBIDDEN_PATTERNS):
            findings.append("%s: %s contains a forbidden path" % (REPLAY_NAME, key))

    state = header.get("frame_state", "")
    if state not in FRAME_STATES:
        findings.append(
            "%s: frame_state is not invalid, incomplete, or valid" % REPLAY_NAME)

    reason = header.get("frame_reason", "")
    if not TOKEN_RE.match(reason):
        findings.append(
            "%s: frame_reason is not a lowercase hyphenated token" % REPLAY_NAME)

    epoch = header.get("frame_epoch", "")
    if epoch != "not-recorded" and DECIMAL_RE.fullmatch(epoch) is None:
        findings.append(
            "%s: frame_epoch is not decimal or not-recorded" % REPLAY_NAME)

    _check_combination(header, findings)
    _check_next_stop(header, findings)

    flat = normalize(text)
    for phrase in REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append("%s: missing phrase %r" % (REPLAY_NAME, phrase))
    if (header.get("next_stop_pc") == "not-recorded"
            or header.get("status") == "BLOCKED") and "blocking-human" not in flat:
        findings.append("%s: missing phrase %r" % (REPLAY_NAME, "blocking-human"))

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
    parser.add_argument("replay", nargs="?", help="path to 56-REPLAY.md")
    parser.add_argument("--replay", dest="replay_flag", help="path to 56-REPLAY.md")
    args = parser.parse_args(argv)
    chosen = args.replay_flag or args.replay
    path = Path(chosen) if chosen else DEFAULT_REPLAY_PATH
    findings = validate(path)
    if findings:
        for finding in findings:
            print("phase56-replay: " + finding, file=sys.stderr)
        return 2
    print("phase56-replay ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
