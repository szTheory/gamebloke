#!/usr/bin/env python3
"""Hermetic gate for the Phase 63 invalid-argument diagnosis record.

It reads only the tracked `63-DIAGNOSIS.md`. No private evidence, Docker, host
runner, network or build is needed. The record must carry the save-access
proof, the owned attribution rows, separate replay observations, an open human
gate for the owner retest and a bounded evidence ceiling, with a status that
agrees with the observed replay. It is scanned for owner-observed content,
private content, assertive overclaims and destination-widening claims.
"""

from __future__ import annotations

import argparse
import re
import sys
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

# `python3 -I tests/gates/phase63_diagnosis.py` drops the script directory from
# sys.path; restore it so the sibling guards are importable in both modes.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import phase49_evidence  # noqa: E402
import planning_guard  # noqa: E402

DIAGNOSIS_NAME = "63-DIAGNOSIS.md"
PHASE_DIR_NAME = "63-golden-sun-invalid-argument-diagnosis"
ALIAS = "golden-sun-usa-europe"

FIXED_HEADER = {
    "schema": "gamebloke.phase63-invalid-argument-diagnosis/1",
    "phase": "63",
    "fixture_gate": "passed",
    "profile": "agb-hle",
    "profile_version": "7",
    "claims": "none",
}
HEADER_KEYS = (
    "schema", "phase", "status", "fixture_gate", "profile", "profile_version",
    "local_replay", "claims",
)
STATUS_FOR_REPLAY = {
    "advanced": "fixed",
    "stopped-at-new-cause": "fixed",
    "still-refused": "named-limitation",
    "not-reproduced-locally": "named-limitation",
    "blocked": "named-limitation",
}
PROOF_LINES = ("source", "dry-run", "enforcement", "bios", "outcome")

ATTRIBUTION_HEADER = (
    "fixture", "kind", "address", "width", "value", "pre_fix", "post_fix",
)
# fixture: (kind, address, width, value, pre_fix, post_fix)
OWNED_ROWS = {
    "synthetic-control-dma-source-control-refusal":
        ("bus-write", "0x040000B8", "4", "0xA7800001", "refused", "refused"),
    "synthetic-control-dma-hblank-reload":
        ("bus-write", "0x040000B8", "4", "0xA6600001", "refused", "pass"),
}
ROUTE_OPERATION = ("bus-write", "0x040000B8", "4", "0xA6600001")

REPLAY_HEADER = (
    "build", "commit", "script", "frames_run", "loader_admission",
    "guest_stop_reason", "frame_status", "presentation",
)
FORMER_STOP = ("invalid-argument", "0x0808F520", "0x0000C307")

CEILING_PHRASES = (
    "No compatibility, accuracy, playability, real-time, or presentation "
    "claim.",
    "No Nintendo BIOS equivalence claim.",
    "The local replay is not an owner observation.",
    "The owner retest belongs to Phase 66.",
)

PRIVATE_PATTERNS = (
    (r"(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])", "a 64-hex digest"),
    (r"/private/", "/private/ path"),
    (r"/tmp/", "scratch path"),
    (r"/Users/|/home/[A-Za-z0-9._-]+|~/|[A-Za-z]:\\Users\\", "home path"),
    (r"owner-roms|gameplay-test", "local content directory"),
    (r"bios\.bin", "BIOS file name"),
    (r"\.(?:gba|agb|sav|srm|bin)\b", "content or save file name"),
    (r"\((?:USA|Europe|Japan)(?:, ?(?:USA|Europe|Japan))*\)",
     "content name with a region tag"),
)
WIDENING_RE = re.compile(
    r"destination\s+(?:windows?|polic(?:y|ies)|regions?)\s+"
    r"(?:was|were|is|are|has\s+been|have\s+been)\s+widened"
    r"|widened\s+the\s+destination"
    r"|added\s+(?:a\s+)?new\s+I/O\s+window",
    re.IGNORECASE)
OWNER_OBSERVED_RE = re.compile(r"owner[-_ ]observed", re.IGNORECASE)

HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")
COMMIT_RE = re.compile(r"^[0-9a-f]{7,40}$")
SEPARATOR_RE = re.compile(r"^:?-{2,}:?$")


def split_record(text: str) -> Tuple[Dict[str, str], List[str], str]:
    """Header mapping, key order and body; an empty order means malformed."""
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:]:
        return {}, [], text
    close = lines.index("---", 1)
    header: Dict[str, str] = {}
    order: List[str] = []
    for line in lines[1:close]:
        found = HEADER_RE.match(line)
        if found is None or found.group(1) in header:
            return {}, [], text
        header[found.group(1)] = found.group(2)
        order.append(found.group(1))
    return header, order, "\n".join(lines[close + 1:])


def sections(body: str) -> Dict[str, str]:
    """Text of each level-two section by its title."""
    out: Dict[str, str] = {}
    for part in re.split(r"(?m)^## ", body)[1:]:
        title, _, rest = part.partition("\n")
        out[title.strip()] = rest
    return out


def table(text: str) -> Tuple[Tuple[str, ...], List[List[str]]]:
    """Header cells and data rows of the Markdown table in one section."""
    rows: List[List[str]] = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped.startswith("|"):
            continue
        cells = [cell.strip() for cell in stripped.strip("|").split("|")]
        if not all(SEPARATOR_RE.match(cell) for cell in cells):
            rows.append(cells)
    if not rows:
        return (), []
    return tuple(rows[0]), rows[1:]


def is_former_stop(value: str) -> bool:
    return all(token.lower() in value.lower() for token in FORMER_STOP)


def _check_header(header: Dict[str, str], order: List[str],
                  findings: List[str]) -> None:
    if tuple(order) != HEADER_KEYS:
        findings.append("header keys differ from the fixed ordered set")
    for key, value in FIXED_HEADER.items():
        if header.get(key) != value:
            findings.append("%s is not %r" % (key, value))
    status = header.get("status")
    replay = header.get("local_replay")
    if status not in ("fixed", "named-limitation"):
        findings.append("status is outside the vocabulary")
    if replay not in STATUS_FOR_REPLAY:
        findings.append("local_replay is outside the vocabulary")
    elif status != STATUS_FOR_REPLAY[replay]:
        findings.append("local_replay %s requires status %s"
                        % (replay, STATUS_FOR_REPLAY[replay]))


def _check_proof(replay: str, text: str, findings: List[str]) -> None:
    lines = dict(re.findall(r"(?m)^- ([a-z-]+): (.+)$", text))
    for name in PROOF_LINES:
        if name not in lines:
            findings.append("save-access proof lacks the %s line" % name)
    outcome = lines.get("outcome", "")
    if outcome not in ("proven", "blocked"):
        findings.append("save-access proof outcome is not proven or blocked")
    if replay != "blocked" and outcome != "proven":
        findings.append("local_replay %s needs a proven save-access proof"
                        % replay)


def _check_attribution(replay: str, text: str, findings: List[str]) -> None:
    head, rows = table(text)
    if head != ATTRIBUTION_HEADER:
        findings.append("attribution table header differs")
        return
    seen = {row[0]: tuple(row[1:]) for row in rows}
    if len(seen) != len(rows):
        findings.append("attribution rows repeat a fixture")
    for fixture, expected in OWNED_ROWS.items():
        if seen.get(fixture) != expected:
            findings.append("attribution row %s differs from the owned result"
                            % fixture)
    for fixture in seen:
        if fixture not in OWNED_ROWS and fixture != ALIAS:
            findings.append("attribution row has an unknown fixture")
    route = seen.get(ALIAS)
    if route is not None and len(route) != len(ATTRIBUTION_HEADER) - 1:
        findings.append("attribution row %s is incomplete" % ALIAS)
    elif route is not None:
        if route[:4] != ROUTE_OPERATION or not is_former_stop(route[4]):
            findings.append("attribution row %s differs from the former stop"
                            % ALIAS)
        if replay == "advanced" and not route[5].startswith("no stop"):
            findings.append("route post_fix contradicts advanced")
    if replay == "advanced" and route is None:
        findings.append("advanced needs the route attribution row")


def _check_replay(replay: str, text: str, findings: List[str]) -> None:
    head, rows = table(text)
    if head != REPLAY_HEADER:
        findings.append("local replay table header differs")
        return
    by_build: Dict[str, Dict[str, str]] = {}
    for cells in rows:
        if len(cells) != len(REPLAY_HEADER) or not all(cells):
            findings.append("a local replay row is incomplete")
            continue
        row = dict(zip(REPLAY_HEADER, cells))
        if row["build"] not in ("pre-fix", "post-fix") or \
                row["build"] in by_build:
            findings.append("a local replay build is unknown or repeated")
            continue
        by_build[row["build"]] = row
        if COMMIT_RE.match(row["commit"]) is None:
            findings.append("a local replay build is not named by commit id")
        if row["presentation"] != "not-observed":
            findings.append("presentation must be not-observed")

    if replay in ("blocked", "not-reproduced-locally"):
        pre = by_build.get("pre-fix")
        if pre is not None and is_former_stop(pre["guest_stop_reason"]):
            findings.append("pre-fix reproduced the former stop, so %s is wrong"
                            % replay)
        if replay == "blocked" and by_build:
            findings.append("a blocked record must have no replay rows")
        return
    for build in ("pre-fix", "post-fix"):
        if build not in by_build:
            findings.append("local_replay %s needs a %s replay row"
                            % (replay, build))
    if len(by_build) != 2:
        return
    before = by_build["pre-fix"]
    after = by_build["post-fix"]
    if before["script"] != after["script"]:
        findings.append("pre-fix and post-fix used different scripts")
    # Commit ids may be abbreviated to different lengths.
    if before["commit"].startswith(after["commit"]) or \
            after["commit"].startswith(before["commit"]):
        findings.append("pre-fix and post-fix name the same commit")
    if any(row["loader_admission"] != "admitted" for row in (before, after)):
        findings.append("a replay row was not admitted")
    if replay == "advanced" and not (
            before["frames_run"].isdecimal()
            and after["frames_run"].isdecimal()
            and int(after["frames_run"]) > int(before["frames_run"])):
        findings.append("post-fix did not run past the pre-fix run")
    if not is_former_stop(before["guest_stop_reason"]):
        findings.append("pre-fix row did not reproduce the former stop")
    stop = after["guest_stop_reason"]
    agrees = {
        "advanced": stop == "none",
        "stopped-at-new-cause": stop != "none" and not is_former_stop(stop),
        "still-refused": is_former_stop(stop),
    }
    if not agrees.get(replay, False):
        findings.append("post-fix stop contradicts %s" % replay)


def check_diagnosis(text: str) -> List[str]:
    """Every finding for the record text; empty means it passes."""
    findings: List[str] = []
    header, order, body = split_record(text)
    _check_header(header, order, findings)
    replay = header.get("local_replay", "")
    parts = sections(body)

    for name in ("Outcome", "Save-access proof", "Attribution",
                 "Local replay", "Open human gates", "Known limitations",
                 "Evidence ceiling"):
        if name not in parts:
            findings.append("missing section " + name)
    _check_proof(replay, parts.get("Save-access proof", ""), findings)
    _check_attribution(replay, parts.get("Attribution", ""), findings)
    _check_replay(replay, parts.get("Local replay", ""), findings)

    if header.get("status") == "named-limitation" and \
            not parts.get("Named limitation", "").strip():
        findings.append("named-limitation needs a Named limitation section")

    _head, gates = table(parts.get("Open human gates", ""))
    if ["Deck retest", ALIAS, "blocking-human", "Phase 66", "not run"] \
            not in gates:
        findings.append("missing blocking-human Deck retest row")

    flat = " ".join(parts.get("Evidence ceiling", "").split()).lower()
    for phrase in CEILING_PHRASES:
        if phrase.lower() not in flat:
            findings.append("missing evidence-ceiling sentence %r" % phrase)

    findings.extend(phase49_evidence.check_docs(text))
    for pattern, label in PRIVATE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            findings.append("private content: " + label)
    if OWNER_OBSERVED_RE.search(text):
        findings.append("owner-observed content in a local-only record")
    if WIDENING_RE.search(text):
        findings.append("destination widening claim")
    return ["%s: %s" % (DIAGNOSIS_NAME, finding) for finding in findings]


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


DEFAULT_DIAGNOSIS_PATH = _resolve_phase_dir(PHASE_DIR_NAME) / DIAGNOSIS_NAME


def validate(path: Path) -> List[str]:
    """Every finding for the record at path; an empty list means it passes."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ["%s: unreadable or not UTF-8" % DIAGNOSIS_NAME]
    return check_diagnosis(text)


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        planning_guard.require_planning()
    except unittest.SkipTest as exc:
        print("phase63-diagnosis: skipped: %s" % exc)
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnosis", help="path to 63-DIAGNOSIS.md")
    args = parser.parse_args(argv)

    findings = validate(Path(args.diagnosis) if args.diagnosis
                        else DEFAULT_DIAGNOSIS_PATH)
    if findings:
        for finding in findings:
            print("phase63-diagnosis: " + finding, file=sys.stderr)
        return 2
    print("phase63-diagnosis ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
