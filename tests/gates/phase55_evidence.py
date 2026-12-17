#!/usr/bin/env python3
"""Hermetic gate for the v15.0 evidence ceiling and the three Phase 55 lanes.

It reads only tracked text and the pinned `profiles/agb.json` bytes. No private
evidence, Docker, host runner, network or build is needed.

The record must state the exact ceiling phrases and the explicit non-claim
phrases, and must not contain an assertive overclaim. The profile must be the
`agb` v16 profile with the pinned SHA-256. The three Phase 55 lane records
(`55-REPROFILE.md`, `55-JSMOLKA.md`, `55-LIBFUTURO.md`) must carry their pinned
flat frontmatter, required statements and no forbidden content. The `--docs`
audit applies the Phase 49 assertive-overclaim regexes to each sentence of the
named documentation files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import phase49_evidence as overclaim

RECORD_NAME = "v15.0-evidence-ceiling.md"
PROFILE_NAME = "agb.json"
PHASE_DIR = "55-re-profile-jsmolka-libfuturo-and-close-out"
REPROFILE_NAME = "55-REPROFILE.md"
JSMOLKA_NAME = "55-JSMOLKA.md"
LIBFUTURO_NAME = "55-LIBFUTURO.md"

_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RECORD_PATH = _ROOT / "docs" / RECORD_NAME
DEFAULT_PROFILE_PATH = _ROOT / "profiles" / PROFILE_NAME
DEFAULT_DOCS_PATHS = (
    _ROOT / "docs" / "evidence-contract.md",
    _ROOT / "docs" / "profile-agb-hle.md",
    _ROOT / "docs" / "verification.md",
    _ROOT / "docs" / "verify.md",
    _ROOT / "docs" / "jsmolka-source-audit.md",
)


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


_PHASE_DIR = _resolve_phase_dir(PHASE_DIR)
DEFAULT_REPROFILE_PATH = _PHASE_DIR / REPROFILE_NAME
DEFAULT_JSMOLKA_PATH = _PHASE_DIR / JSMOLKA_NAME
DEFAULT_LIBFUTURO_PATH = _PHASE_DIR / LIBFUTURO_NAME
DEFAULT_LANE_PATHS = (
    (REPROFILE_NAME, DEFAULT_REPROFILE_PATH),
    (JSMOLKA_NAME, DEFAULT_JSMOLKA_PATH),
    (LIBFUTURO_NAME, DEFAULT_LIBFUTURO_PATH),
)

EXPECTED_PROFILE_VERSION = 16
# Audio model 5 changed only the `agb` audio policy rows. The dated v14.0 and
# v15.0 records name the earlier bytes; this pins the live file.
EXPECTED_PROFILE_SHA256 = (
    "da72f9adcf2ea9ab07a285811824df37286470ecb48335b4ca4c486a72fe2f18"
)
EXPECTED_PROFILE_ID = "agb"
EXPECTED_PROFILE_SCHEMA = "gamebloke.profile/1"

REQUIRED_PHRASES = (
    "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq",
    "agb-hle",
    "owned synthetic ROMs",
    "HARNESS_FAIL",
    "cpu-time-refused",
    "759,909",
    "no recorded next stop",
    "epoch 2",
    "no speed threshold",
    "passed before a named profile stop",
    "BGR555LE",
    "RGB24",
    "115,200",
    "720",
    "no Nintendo BIOS equivalence",
    "compatibility",
    "accuracy",
    "playability",
    "real-time behavior",
    "presentation",
    "profiles/agb.json",
    "version 16",
    "unchanged",
    "no tag",
    "no release",
    "no publication",
    "blocking-human",
)

# A 64-hex digest must not appear in the jsmolka or libfuturo records; the
# lookarounds keep a 40-hex build commit or a longer run of hex from matching.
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

# The re-profile record legitimately carries owned fixture and guest-work
# SHA-256 digests; every other forbidden pattern still applies.
REPROFILE_FORBIDDEN_PATTERNS = tuple(
    (pattern, label)
    for pattern, label in FORBIDDEN_PATTERNS
    if pattern is not DIGEST_RE
)

# Phase 55 restored the Phase 21 planning archive. Only the absolute-path
# patterns apply there: the archive's own prose legitimately says "no BIOS
# bytes" and carries SHA-256 digests.
ARCHIVE_RESTORE_DIR = (
    _ROOT / ".planning" / "milestones" / "v5.0-phases"
    / "21-installed-consumer-proof-and-libfuturo-fit"
)
ARCHIVE_PATH_PATTERNS = tuple(
    (pattern, label)
    for pattern, label in FORBIDDEN_PATTERNS
    if label == "home path" or pattern.pattern == "/private/"
)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")
BUILD_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
# NUL and C0 controls other than tab, newline and carriage return.
CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")

REPROFILE_REQUIRED_VALUES = (
    ("schema", "gamebloke.phase55-reprofile/1"),
    ("phase", "55"),
    ("profile", "agb/direct-start/none/rom-only"),
    ("threshold", "none"),
    ("verdict", "characterization-only"),
)
REPROFILE_STATUSES = ("measured", "skipped-arm-toolchain-absent")
REPROFILE_COUNTERS = (
    "image_sha256",
    "events_sha256",
    "epoch_reached",
    "final_cycles",
    "retired_instructions",
    "frame_sha256",
    "ram_sha256",
)
REPROFILE_REQUIRED_PHRASES = ("59.7275", "59.737", "no speed threshold")

JSMOLKA_REQUIRED_VALUES = (
    ("schema", "gamebloke.phase55-jsmolka/1"),
    ("phase", "55"),
    ("status", "observed"),
    ("revision", "a7113b67e63f83a9b321696ddd7042ccfad6c881"),
    ("ci_gate", "none"),
)
JSMOLKA_REQUIRED_PHRASES = (
    "passed before a named profile stop",
    "not a full-suite pass",
    "test 234",
    "test 227",
    "0xE15FF000",
    "0xC800",
    "91",
    "102",
    "13",
)
FULL_SUITE_CLAIM_PATTERNS = (
    (re.compile(
        r"\b(?:is|was|counts as|achieves?|reports?|records?)\s+"
        r"(?:a\s+)?(?:full-)?suite pass\b", re.IGNORECASE), "full-suite pass"),
    (re.compile(
        r"\b(?:the\s+)?(?:full\s+)?suite\s+passes\b", re.IGNORECASE),
     "full-suite pass"),
    (re.compile(r"\ball (?:the )?tests? pass\b", re.IGNORECASE), "full-suite pass"),
)

LIBFUTURO_REQUIRED_VALUES = (
    ("schema", "gamebloke.phase55-libfuturo/1"),
    ("phase", "55"),
    ("status", "validated"),
    ("archive_tip", "614d1c1082e59112699e5115d4cd92c2949558a3"),
    ("libfuturo_head", "73bc051596985eb1532ed2398e24a49bbe1a9be6"),
    ("link", "none"),
    ("vendored_header", "none"),
    ("gba_profile", "none"),
    ("extension_request", "none"),
    ("stride", "720"),
    ("extent", "115200"),
)
LIBFUTURO_REQUIRED_PHRASES = (
    "BGR555LE",
    "RGB24",
    "115,200",
    "720",
    "197,285",
    "17,957",
    "1f 00 e0 03 00 00",
    "ff 00 00 00 ff 00 00 00 00",
    "84 00 00",
    "no adoption",
)
ADOPTION_CLAIM_PATTERNS = (
    (re.compile(
        r"\blibfuturo(?:\s+player)?\s+(?:adopts?|has adopted|is adopting)\b",
        re.IGNORECASE), "adoption claim"),
    (re.compile(
        r"\b(?:adopts?|adopted|adopting)\s+(?:the\s+)?(?:gamebloke\s+)?"
        r"(?:core|adapter|conversion)\b", re.IGNORECASE), "adoption claim"),
    (re.compile(r"\bis (?:now )?adopted\b", re.IGNORECASE), "adoption claim"),
)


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
    exist to keep private, because CI captures stderr in public logs.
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


def _overclaim_labels(text: str) -> List[str]:
    """Assertive-overclaim labels for every sentence in one record."""
    labels: List[str] = []
    flat = overclaim.normalize(text)
    for sentence in overclaim.SENTENCE_RE.split(flat):
        labels.extend(overclaim._sentence_overclaims(sentence))
    return labels


def _claim_labels(text: str, patterns) -> List[str]:
    """Labels for non-negated matches of a per-record claim pattern list."""
    labels: List[str] = []
    flat = overclaim.normalize(text)
    for sentence in overclaim.SENTENCE_RE.split(flat):
        for pattern, label in patterns:
            for match in pattern.finditer(sentence):
                if not overclaim._is_negated(sentence, match.start()):
                    labels.append(label)
                    break
    return labels


def check_record(text: str) -> List[str]:
    """Every finding for the ceiling record text; an empty list means it passes."""
    findings: List[str] = []
    flat = normalize(text)
    for phrase in REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append("%s: missing phrase %r" % (RECORD_NAME, phrase))
    for label in _overclaim_labels(text):
        findings.append("%s: assertive overclaim: %s" % (RECORD_NAME, label))
    return findings


def check_docs(text: str) -> List[str]:
    """Assertive-overclaim findings for one documentation file's text."""
    return overclaim.check_docs(text)


def check_profile(profile_bytes: bytes) -> List[str]:
    """Every finding for the profile bytes; an empty list means it passes."""
    findings: List[str] = []
    digest = hashlib.sha256(profile_bytes).hexdigest()
    if digest != EXPECTED_PROFILE_SHA256:
        findings.append(
            "%s: sha256 is %s, expected %s"
            % (PROFILE_NAME, digest, EXPECTED_PROFILE_SHA256))
    try:
        document = json.loads(profile_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        findings.append("%s: not valid JSON: %s" % (PROFILE_NAME, exc))
        return findings
    if not isinstance(document, dict):
        findings.append("%s: top level is not an object" % PROFILE_NAME)
        return findings
    version = document.get("profile_version")
    if version != EXPECTED_PROFILE_VERSION:
        findings.append(
            "%s: profile_version is %r, expected %d"
            % (PROFILE_NAME, version, EXPECTED_PROFILE_VERSION))
    profile_id = document.get("id")
    if profile_id != EXPECTED_PROFILE_ID:
        findings.append(
            "%s: id is %r, expected %r"
            % (PROFILE_NAME, profile_id, EXPECTED_PROFILE_ID))
    schema = document.get("schema")
    if schema != EXPECTED_PROFILE_SCHEMA:
        findings.append(
            "%s: schema is %r, expected %r"
            % (PROFILE_NAME, schema, EXPECTED_PROFILE_SCHEMA))
    return findings


def _common_lane_findings(
    name: str,
    text: str,
    patterns,
    scan_digest: bool,
) -> List[str]:
    """Control-character, forbidden-content and wrapped-digest findings."""
    findings: List[str] = []
    if CONTROL_RE.search(text):
        findings.append("%s: contains NUL or a disallowed control character" % name)
    for pattern, label in patterns:
        if pattern.search(text):
            findings.append("%s: forbidden content: %s" % (name, label))
    if scan_digest and DIGEST_RE.search(text) is None and DIGEST_RE.search(
            re.sub(r"\s+", "", text)):
        findings.append("%s: forbidden content: a 64-hex digest" % name)
    return findings


def check_reprofile(text: str) -> List[str]:
    """Every finding for `55-REPROFILE.md`; empty means it passes."""
    findings: List[str] = []
    try:
        header, _order = parse_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (REPROFILE_NAME, exc.reason)]

    for key, value in REPROFILE_REQUIRED_VALUES:
        if key not in header:
            findings.append("%s: missing required key %s" % (REPROFILE_NAME, key))
        elif header[key] != value:
            findings.append(
                "%s: %s is %s, expected %r"
                % (REPROFILE_NAME, key, describe(header[key]), value))

    status = header.get("status", "")
    if status not in REPROFILE_STATUSES:
        findings.append(
            "%s: status is %s, expected one of %r"
            % (REPROFILE_NAME, describe(status), REPROFILE_STATUSES))
    elif status == "measured":
        for counter in REPROFILE_COUNTERS:
            if counter not in text:
                findings.append(
                    "%s: measured record is missing guest-work counter %s"
                    % (REPROFILE_NAME, counter))

    flat = normalize(text)
    for phrase in REPROFILE_REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append("%s: missing phrase %r" % (REPROFILE_NAME, phrase))

    for label in _overclaim_labels(text):
        findings.append("%s: assertive overclaim: %s" % (REPROFILE_NAME, label))

    findings.extend(_common_lane_findings(
        REPROFILE_NAME, text, REPROFILE_FORBIDDEN_PATTERNS, False))
    return findings


def check_jsmolka(text: str) -> List[str]:
    """Every finding for `55-JSMOLKA.md`; empty means it passes."""
    findings: List[str] = []
    try:
        header, _order = parse_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (JSMOLKA_NAME, exc.reason)]

    for key, value in JSMOLKA_REQUIRED_VALUES:
        if key not in header:
            findings.append("%s: missing required key %s" % (JSMOLKA_NAME, key))
        elif header[key] != value:
            findings.append(
                "%s: %s is %s, expected %r"
                % (JSMOLKA_NAME, key, describe(header[key]), value))

    flat = normalize(text)
    for phrase in JSMOLKA_REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append("%s: missing phrase %r" % (JSMOLKA_NAME, phrase))

    for label in _overclaim_labels(text):
        findings.append("%s: assertive overclaim: %s" % (JSMOLKA_NAME, label))
    for label in _claim_labels(text, FULL_SUITE_CLAIM_PATTERNS):
        findings.append("%s: full-suite claim: %s" % (JSMOLKA_NAME, label))

    findings.extend(_common_lane_findings(
        JSMOLKA_NAME, text, FORBIDDEN_PATTERNS, True))
    return findings


def check_libfuturo(text: str) -> List[str]:
    """Every finding for `55-LIBFUTURO.md`; empty means it passes."""
    findings: List[str] = []
    try:
        header, _order = parse_frontmatter(text)
    except RecordError as exc:
        return ["%s: %s" % (LIBFUTURO_NAME, exc.reason)]

    for key, value in LIBFUTURO_REQUIRED_VALUES:
        if key not in header:
            findings.append(
                "%s: missing required key %s" % (LIBFUTURO_NAME, key))
        elif header[key] != value:
            findings.append(
                "%s: %s is %s, expected %r"
                % (LIBFUTURO_NAME, key, describe(header[key]), value))

    head = header.get("libfuturo_head", "")
    if not BUILD_COMMIT_RE.match(head):
        findings.append(
            "%s: libfuturo_head is not 40 lowercase hex" % LIBFUTURO_NAME)

    flat = normalize(text)
    for phrase in LIBFUTURO_REQUIRED_PHRASES:
        if phrase not in flat:
            findings.append(
                "%s: missing phrase %r" % (LIBFUTURO_NAME, phrase))

    for label in _overclaim_labels(text):
        findings.append("%s: assertive overclaim: %s" % (LIBFUTURO_NAME, label))
    for label in _claim_labels(text, ADOPTION_CLAIM_PATTERNS):
        findings.append("%s: adoption claim: %s" % (LIBFUTURO_NAME, label))

    findings.extend(_common_lane_findings(
        LIBFUTURO_NAME, text, FORBIDDEN_PATTERNS, True))
    return findings


_LANE_CHECKS = {
    REPROFILE_NAME: check_reprofile,
    JSMOLKA_NAME: check_jsmolka,
    LIBFUTURO_NAME: check_libfuturo,
}


def check_archive_restore(root: Path = ARCHIVE_RESTORE_DIR) -> List[str]:
    """Reject absolute home and `/private/` paths in the restored archive."""
    findings: List[str] = []
    if not root.is_dir():
        return ["%s: restored archive directory is missing" % root.name]
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        relative = path.relative_to(root)
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            findings.append("%s: not valid UTF-8 text" % relative)
            continue
        except OSError as exc:
            findings.append("%s: unreadable: %s" % (relative, exc.strerror))
            continue
        for pattern, label in ARCHIVE_PATH_PATTERNS:
            if pattern.search(text):
                findings.append("%s: forbidden content: %s" % (relative, label))
    return findings


def check_lane_records(records: Dict[str, str]) -> List[str]:
    """Every finding for the supplied lane-record texts; empty means they pass."""
    findings: List[str] = []
    for name, text in records.items():
        check = _LANE_CHECKS.get(name)
        if check is None:
            findings.append("%s: unknown lane record" % name)
            continue
        findings.extend(check(text))
    return findings


def validate(
    record_path: Path,
    profile_path: Path,
    lane_paths: Optional[Sequence[Tuple[str, Path]]] = None,
    docs_paths: Sequence[Path] = (),
) -> List[str]:
    """Every finding for the record, profile, lanes and docs; empty means pass."""
    findings: List[str] = []

    try:
        record_text = record_path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        findings.append("%s: not valid UTF-8 text" % RECORD_NAME)
    except OSError as exc:
        findings.append("%s: unreadable: %s" % (RECORD_NAME, exc.strerror))
    else:
        findings.extend(check_record(record_text))

    try:
        profile_bytes = profile_path.read_bytes()
    except OSError as exc:
        findings.append("%s: unreadable: %s" % (PROFILE_NAME, exc.strerror))
    else:
        findings.extend(check_profile(profile_bytes))

    chosen_lanes = DEFAULT_LANE_PATHS if lane_paths is None else lane_paths
    records: Dict[str, str] = {}
    for name, path in chosen_lanes:
        try:
            records[name] = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            findings.append("%s: not valid UTF-8 text" % name)
        except OSError as exc:
            findings.append("%s: unreadable: %s" % (name, exc.strerror))
    findings.extend(check_lane_records(records))
    findings.extend(check_archive_restore())

    for docs_path in docs_paths:
        try:
            docs_text = docs_path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            findings.append("%s: not valid UTF-8 text" % docs_path.name)
            continue
        except OSError as exc:
            findings.append("%s: unreadable: %s" % (docs_path.name, exc.strerror))
            continue
        findings.extend(
            "%s: %s" % (docs_path.name, finding)
            for finding in check_docs(docs_text))

    return findings


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", help="path to %s" % RECORD_NAME)
    parser.add_argument("--profile", help="path to %s" % PROFILE_NAME)
    parser.add_argument("--reprofile", help="path to %s" % REPROFILE_NAME)
    parser.add_argument("--jsmolka", help="path to %s" % JSMOLKA_NAME)
    parser.add_argument("--libfuturo", help="path to %s" % LIBFUTURO_NAME)
    parser.add_argument(
        "--docs", nargs="+", action="append", metavar="PATH",
        help="extra documentation file(s) to audit for assertive overclaims, "
             "in addition to the default docs set")
    args = parser.parse_args(argv)

    record = Path(args.record) if args.record else DEFAULT_RECORD_PATH
    profile = Path(args.profile) if args.profile else DEFAULT_PROFILE_PATH
    lanes = (
        (REPROFILE_NAME,
         Path(args.reprofile) if args.reprofile else DEFAULT_REPROFILE_PATH),
        (JSMOLKA_NAME,
         Path(args.jsmolka) if args.jsmolka else DEFAULT_JSMOLKA_PATH),
        (LIBFUTURO_NAME,
         Path(args.libfuturo) if args.libfuturo else DEFAULT_LIBFUTURO_PATH),
    )
    docs = list(DEFAULT_DOCS_PATHS)
    if args.docs:
        docs.extend(Path(item) for group in args.docs for item in group)

    findings = validate(record, profile, lanes, docs)
    if findings:
        for finding in findings:
            print("phase55-evidence: " + finding, file=sys.stderr)
        return 2
    print("phase55-evidence ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
