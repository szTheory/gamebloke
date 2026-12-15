#!/usr/bin/env python3
"""Hermetic gate for the Phase 64 post-Start diagnosis record.

It reads only the tracked `64-DIAGNOSIS.md`. No private evidence, Docker, host
runner, network or build is needed. The record must carry the save-access
proof, the run observations, a class that follows from the recorded counters
(or none), an open human gate for the Deck retest and a bounded evidence
ceiling. It is scanned for owner-observed content, private content, unsupported
state words and assertive overclaims.
"""

from __future__ import annotations

import argparse
import re
import sys
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Sequence

# `python3 -I tests/gates/phase64_diagnosis.py` drops the script directory from
# sys.path; restore it so the sibling guards are importable in both modes.
sys.path.insert(0, str(Path(__file__).resolve().parent))

import phase49_evidence  # noqa: E402
import phase63_diagnosis as phase63  # noqa: E402
import planning_guard  # noqa: E402

DIAGNOSIS_NAME = "64-DIAGNOSIS.md"
PHASE_DIR_NAME = "64-post-start-black-screen-diagnosis"
ALIAS = "owner-title-a"
MIN_BLANK_FRAMES = 300

FIXED_HEADER = {
    "schema": "gamebloke.phase64-post-start-diagnosis/1",
    "phase": "64",
    "profile": "agb-hle",
    "profile_version": "7",
    "input_route": "stand-in",
    "claims": "none",
}
HEADER_KEYS = (
    "schema", "phase", "status", "profile", "profile_version", "input_route",
    "local_run", "class", "bound_frames", "min_blank_frames",
    "blank_sustained", "new_content_after_blank", "final_uniform",
    "stopped_before_anchor", "claims",
)
LOCAL_RUNS = ("classified", "different-observation", "blocked")
CLASSES = ("named-stop", "slow-progress", "guest-stall", "none")
RUNS_HEADER = (
    "run", "commit", "script", "anchor_frame", "bound_frames", "class",
    "stopped_before_anchor", "frames_completed", "published", "unsampled",
    "content_changes", "new_content", "baseline_present", "black_onset_frame",
    "onset_frame_absolute", "new_content_after", "final_uniform",
    "invalid_reason_mask",
)
# header key: Runs column of the recorded (last) run
ROW_AGREEMENT = {
    "bound_frames": "bound_frames",
    "new_content_after_blank": "new_content_after",
    "final_uniform": "final_uniform",
    "stopped_before_anchor": "stopped_before_anchor",
}
STALL_FACTS = (
    "static screen awaiting input", "long load", "unpublishable video mode",
)
CEILING_PHRASES = (
    "No compatibility, accuracy, playability, real-time, or presentation "
    "claim.",
    "The local run is not an owner observation.",
    "No change within the bound is not never.",
)
REPORT_STEP = ("docs/feedback.md", "Progress report")
STATE_WORD_RE = re.compile(r"\b(?:hung|frozen)\b", re.IGNORECASE)


def _count(value: str) -> Optional[int]:
    return int(value) if re.fullmatch(r"[0-9]+", value) else None


def _check_header(header: Dict[str, str], order: List[str],
                  findings: List[str]) -> None:
    if tuple(order) != HEADER_KEYS:
        findings.append("header keys differ from the fixed ordered set")
    for key, value in FIXED_HEADER.items():
        if header.get(key) != value:
            findings.append("%s is not %r" % (key, value))
    local_run = header.get("local_run", "")
    cls = header.get("class", "")
    status = header.get("status", "")
    if local_run not in LOCAL_RUNS:
        findings.append("local_run is outside the vocabulary")
        return
    if cls not in CLASSES:
        findings.append("class is outside the vocabulary")
    wanted = "classified" if local_run == "classified" else "named-limitation"
    if status != wanted:
        findings.append("%s requires status %s" % (local_run, wanted))
    if local_run == "classified" and cls == "none":
        findings.append("classified requires a class")
    if local_run != "classified" and cls != "none":
        findings.append("%s requires class none" % local_run)


def _check_class(header: Dict[str, str], findings: List[str]) -> None:
    """The class must follow from the recorded counters."""
    local_run = header.get("local_run")
    if local_run == "blocked":
        return
    cls = header.get("class")
    sustained = header.get("blank_sustained") == "true"
    stopped = header.get("stopped_before_anchor") != "false"
    uniform = header.get("final_uniform") == "true"
    after = _count(header.get("new_content_after_blank", ""))
    minimum = _count(header.get("min_blank_frames", "")) or 0

    if minimum < MIN_BLANK_FRAMES:
        findings.append("a run needs min_blank_frames of at least %d"
                        % MIN_BLANK_FRAMES)
    if local_run == "different-observation":
        # Only an unqualified run or a returned pre-blank screen is unclassed.
        if sustained and not stopped and not (after == 0 and not uniform):
            findings.append("a qualified run must be classified")
        return
    if local_run != "classified":
        return
    if not _count(header.get("bound_frames", "")):
        findings.append("a class needs a bound")
    if not sustained:
        findings.append("classified needs a sustained blank")
    if stopped:
        findings.append("classified cannot stop before the anchor")
    if cls == "guest-stall":
        if not uniform:
            findings.append("guest-stall needs final_uniform true")
        if after != 0:
            findings.append("guest-stall needs no new content after the blank")
    if cls == "slow-progress" and not after:
        findings.append("slow-progress needs new content after the blank")


def _check_runs(header: Dict[str, str], text: str,
                findings: List[str]) -> None:
    head, rows = phase63.table(text)
    if header.get("local_run") == "blocked":
        if rows:
            findings.append("a blocked record must have no run rows")
        return
    if head != RUNS_HEADER:
        findings.append("runs table header differs")
        return
    if not rows or any(len(cells) != len(RUNS_HEADER) or not all(cells)
                       for cells in rows):
        findings.append("runs table is empty or has an incomplete row")
        return
    row = dict(zip(RUNS_HEADER, rows[-1]))
    for key, column in ROW_AGREEMENT.items():
        if header.get(key) != row[column]:
            findings.append("%s differs from the run row" % key)
    sustained = "true" if row["onset_frame_absolute"] != "none" else "false"
    if header.get("blank_sustained") != sustained:
        findings.append("blank_sustained differs from the run row")
    if header.get("class") == "named-stop" and row["class"] != "named-stop":
        findings.append("named-stop differs from the run row")
    # A named stop outranks every class in a qualified run. A run without a
    # sustained blank, or stopped before the anchor, stays unclassed.
    qualified = (header.get("blank_sustained") == "true"
                 and header.get("stopped_before_anchor") == "false")
    if qualified and row["class"] == "named-stop" \
            and header.get("class") != "named-stop":
        findings.append("a named stop in the run row must be the recorded class")
    if header.get("class") == "guest-stall":
        if row["unsampled"] != "0":
            findings.append("guest-stall needs no unsampled frames")
        completed = _count(row["frames_completed"])
        bound = _count(row["bound_frames"])
        if completed is None or bound is None or completed < bound:
            findings.append("guest-stall needs frames_completed at the bound")


def _check_proof(local_run: str, text: str, findings: List[str]) -> None:
    lines = dict(re.findall(r"(?m)^- ([a-z-]+): (.+)$", text))
    for name in phase63.PROOF_LINES:
        if name not in lines:
            findings.append("save-access proof lacks the %s line" % name)
    proof = lines.get("outcome", "")
    if not proof.startswith(("proven", "blocked")):
        findings.append("save-access proof outcome is not proven or blocked")
    if local_run != "blocked" and proof != "proven":
        findings.append("local_run %s needs a proven save-access proof"
                        % local_run)


def check_diagnosis(text: str) -> List[str]:
    """Every finding for the record text; empty means it passes."""
    findings: List[str] = []
    header, order, body = phase63.split_record(text)
    _check_header(header, order, findings)
    _check_class(header, findings)
    local_run = header.get("local_run", "")
    parts = phase63.sections(body)

    for name in ("Outcome", "Save-access proof", "Runs", "Stall facts",
                 "Audio", "Open human gates", "Known limitations",
                 "Evidence ceiling"):
        if name not in parts:
            findings.append("missing section " + name)
    _check_proof(local_run, parts.get("Save-access proof", ""), findings)
    _check_runs(header, parts.get("Runs", ""), findings)

    if header.get("class") == "guest-stall":
        facts = parts.get("Stall facts", "")
        for fact in STALL_FACTS:
            if not re.search(r"(?m)^- %s: \S" % re.escape(fact), facts):
                findings.append("guest-stall needs the stall fact: " + fact)
    if header.get("status") == "named-limitation" and \
            not parts.get("Named limitation", "").strip():
        findings.append("named-limitation needs a Named limitation section")

    gates = parts.get("Open human gates", "")
    if ["Deck retest", ALIAS, "blocking-human", "Phase 66", "not run"] \
            not in phase63.table(gates)[1]:
        findings.append("missing blocking-human Deck retest row")
    step = " ".join(gates.split())
    if not all(token in step for token in REPORT_STEP):
        findings.append("open gate lacks the progress report step")

    flat = " ".join(parts.get("Evidence ceiling", "").split()).lower()
    for phrase in CEILING_PHRASES:
        if phrase.lower() not in flat:
            findings.append("missing evidence-ceiling sentence %r" % phrase)

    findings.extend(phase49_evidence.check_docs(text))
    for pattern, label in phase63.PRIVATE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            findings.append("private content: " + label)
    if phase63.OWNER_OBSERVED_RE.search(text):
        findings.append("owner-observed content in a local-only record")
    if STATE_WORD_RE.search(text):
        findings.append("unsupported state word")
    return ["%s: %s" % (DIAGNOSIS_NAME, finding) for finding in findings]


DEFAULT_DIAGNOSIS_PATH = (
    phase63._resolve_phase_dir(PHASE_DIR_NAME) / DIAGNOSIS_NAME)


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
        print("phase64-diagnosis: skipped: %s" % exc)
        return 0

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--diagnosis", help="path to 64-DIAGNOSIS.md")
    args = parser.parse_args(argv)

    findings = validate(Path(args.diagnosis) if args.diagnosis
                        else DEFAULT_DIAGNOSIS_PATH)
    if findings:
        for finding in findings:
            print("phase64-diagnosis: " + finding, file=sys.stderr)
        return 2
    print("phase64-diagnosis ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
