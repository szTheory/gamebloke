#!/usr/bin/env python3
"""Hermetic gate for the v14.0 evidence ceiling, non-claims and `agb` v16 pin.

It reads only tracked text and the pinned `profiles/agb.json` bytes. No private
evidence, Docker, host runner, network or build is needed.

The record must state the exact ceiling phrases and the explicit non-claim
phrases, and must not contain an assertive overclaim. The profile must be the
`agb` v16 profile with the pinned SHA-256. The `--docs` audit applies the same
assertive-overclaim regexes to each sentence of the named documentation files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import List, Optional, Sequence

RECORD_NAME = "v14.0-evidence-ceiling.md"
PROFILE_NAME = "agb.json"
_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_RECORD_PATH = _ROOT / "docs" / RECORD_NAME
DEFAULT_PROFILE_PATH = _ROOT / "profiles" / PROFILE_NAME
DEFAULT_DOCS_PATHS = (
    _ROOT / "docs" / "evidence-contract.md",
    _ROOT / "docs" / "profile-agb-hle.md",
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
    "hle:cpuset",
    "SWI 0x0B",
    "owned synthetic ROMs",
    "one owner-authorized local Golden Sun replay",
    "no-bios-irq",
    "0x08006866",
    "198,573",
    "one build/host",
    "no Nintendo BIOS equivalence",
    "compatibility",
    "accuracy",
    "playability",
    "real-time behavior",
    "presentation",
    "profiles/agb.json",
    "version 16",
    "unchanged",
)

# Assertive forms only. A bare noun ("compatibility"), a negated non-claim
# ("no compatibility claim") and an unrelated adjective use ("remain
# compatible") must all pass. Each pattern requires an assertion verb, so the
# noun-form "claims full compatibility" is caught even though the bare noun is
# required elsewhere in the record (WR-01). The adjective patterns accept
# stacked modifiers ("is now fully compatible") and hyphenated accuracy forms
# ("is hardware-accurate"). A match preceded by a negation cue in the same
# clause is skipped, so "not a Nintendo BIOS equivalent" passes (WR-02).
_CLAIM_VERB = r"\bclaims?\s+(?:(?:full|broad|hardware|interactive|complete|exact)\s+)?"
_STACKED_MODIFIERS = r"(?:(?:fully|broadly|now|highly|completely)\s+)*"

FORBIDDEN_OVERCLAIMS = (
    (re.compile(_CLAIM_VERB + r"compatibility\b", re.IGNORECASE),
     "compatibility"),
    (re.compile(_CLAIM_VERB + r"accuracy\b", re.IGNORECASE),
     "accuracy"),
    (re.compile(_CLAIM_VERB + r"playability\b", re.IGNORECASE),
     "playability"),
    (re.compile(_CLAIM_VERB + r"real[- ]time behavior\b", re.IGNORECASE),
     "real-time behavior"),
    (re.compile(_CLAIM_VERB + r"presentation\b", re.IGNORECASE),
     "presentation"),
    (re.compile(r"\b(?:is|are)\s+" + _STACKED_MODIFIERS + r"compatible\b",
                re.IGNORECASE),
     "compatibility"),
    (re.compile(r"\b(?:is|are)\s+" + _STACKED_MODIFIERS + r"playable\b",
                re.IGNORECASE),
     "playability"),
    (re.compile(r"\b(?:is|are)\s+" + _STACKED_MODIFIERS
                + r"(?:hardware-|bit-|cycle-|pixel-)?accurate\b",
                re.IGNORECASE),
     "accuracy"),
    (re.compile(r"\b(?:runs?|executes?|operates?|plays?)\s+(?:in|at)\s+"
                r"(?:full\s+)?real[- ]time\b", re.IGNORECASE),
     "real-time execution"),
    (re.compile(r"\b(?:is|are|becomes?|serves? as)\s+(?:a |the )?"
                r"(?:Nintendo )?BIOS equivalent\b", re.IGNORECASE),
     "BIOS equivalence"),
    (re.compile(r"\b(?:is|are|becomes?)\s+equivalent to (?:the )?Nintendo BIOS\b",
                re.IGNORECASE),
     "BIOS equivalence"),
)

_NEGATION_RE = re.compile(
    r"\b(?:not|no|never|without|cannot|neither|nor)\b|n't\b", re.IGNORECASE)
_CLAUSE_BREAK_RE = re.compile(r"[,;:—–]|--")

SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")


def normalize(text: str) -> str:
    """Collapse every run of whitespace so wrapped prose matches a pinned phrase."""
    return " ".join(text.split())


def _is_negated(sentence: str, match_start: int) -> bool:
    """True when a negation cue precedes the match inside the same clause."""
    clause = _CLAUSE_BREAK_RE.split(sentence[:match_start])[-1]
    return bool(_NEGATION_RE.search(clause))


def _sentence_overclaims(sentence: str) -> List[str]:
    """Labels for every non-negated overclaim match in one sentence."""
    labels: List[str] = []
    for pattern, label in FORBIDDEN_OVERCLAIMS:
        for match in pattern.finditer(sentence):
            if not _is_negated(sentence, match.start()):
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
    for sentence in SENTENCE_RE.split(flat):
        for label in _sentence_overclaims(sentence):
            findings.append(
                "%s: assertive overclaim: %s" % (RECORD_NAME, label))
    return findings


def check_docs(text: str) -> List[str]:
    """Assertive-overclaim findings for one documentation file's text."""
    findings: List[str] = []
    flat = normalize(text)
    for sentence in SENTENCE_RE.split(flat):
        for label in _sentence_overclaims(sentence):
            findings.append("assertive overclaim: %s" % label)
    return findings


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


def validate(
    record_path: Path,
    profile_path: Path,
    docs_paths: Sequence[Path] = (),
) -> List[str]:
    """Every finding for the record, profile and docs; empty means the gate passes."""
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
    parser.add_argument(
        "--docs", nargs="+", action="append", metavar="PATH",
        help="extra documentation file(s) to audit for assertive overclaims, "
             "in addition to the default docs set")
    args = parser.parse_args(argv)

    record = Path(args.record) if args.record else DEFAULT_RECORD_PATH
    profile = Path(args.profile) if args.profile else DEFAULT_PROFILE_PATH
    docs = list(DEFAULT_DOCS_PATHS)
    if args.docs:
        docs.extend(Path(item) for group in args.docs for item in group)

    findings = validate(record, profile, docs)
    if findings:
        for finding in findings:
            print("phase49-evidence: " + finding, file=sys.stderr)
        return 2
    print("phase49-evidence ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
