#!/usr/bin/env python3
"""Local in-game measurement of the Phase 40 workload (Phase 41).

Subcommand measure runs the headless driver rkanoid_measure against the
retained digest-pinned fixture, parses its single JSON line strictly and writes
a receipt under ignored storage. The measurement is a dated characterization of
one workload on one host: it carries no speed verdict, and it is local-only
because the fixture lives in the ignored private/ tree.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import platform
import re
import stat
import sys
import time
import uuid
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase35_benchmark import (  # noqa: E402
    FIXTURE_SHA256, BenchError, atomic_write_private_file, run_bounded,
    read_regular, sha_file, strict_json_bytes,
)

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = "gamebloke.phase41-measurement/1"
RUN_SCHEMA = "gamebloke.rkanoid-measure-run/1"
PAIR_GAP_MAX_NS = 10 * 1_000_000_000
LAUNCH_GAP_SECONDS = 0.05
DEFAULT_TIMEOUT = 30.0
DRIVER_OUTPUT_LIMIT = 65536
BUILD_TIMEOUT = 900.0
DRIVER_TARGET = "rkanoid_measure"
WITNESS_TARGET = "rkanoid_witness"
DEFAULT_CONTROL_SCRATCH = "build/phase41-control"
CONTROL_FIXTURE_RELATIVE = "generated/fixtures/owned-arm-swi.gba"
CONTROL_SAMPLE_ID = "control-stop"
SWI_NO_BIOS = 6
STOPPED_TERMINATION = 2
GUEST_STOP_REASON = 8
DEFAULT_EVIDENCE_ROOT = "private/phase41-measurement/evidence"
DEFAULT_BUILD_DIR = "build/diagnostics-arm"
FIXTURE_RELATIVE = ("private/phase35-matched-release-baseline/evidence/fixture/"
                    "rkanoid-fast-smoke.bin")
ORACLE_RELATIVE = "tests/gates/rkanoid_witness_oracle.cmake"
FACTS_RELATIVE = "tests/witness/rkanoid-witness-facts.txt"
VARIANTS = ("core", "core-pcm", "core-video-hash")
STOPS_EMPTY_STATEMENT = "no stop met; ended at cycle budget"
STOPS_RECORDED_STATEMENT = "stop recorded; the measurement did not complete"
CPU_STOP = {
    0: "GBL_CPU_STOP_NONE",
    1: "GBL_CPU_STOP_UNSUPPORTED_INSTRUCTION",
    2: "GBL_CPU_STOP_BUS_ERROR",
    3: "GBL_CPU_STOP_COUNTER_OVERFLOW",
    4: "GBL_CPU_STOP_RESET_NO_BIOS",
    5: "GBL_CPU_STOP_UNDEFINED_NO_BIOS",
    6: "GBL_CPU_STOP_SWI_NO_BIOS",
    7: "GBL_CPU_STOP_PREFETCH_ABORT_NO_BIOS",
    8: "GBL_CPU_STOP_DATA_ABORT_NO_BIOS",
    9: "GBL_CPU_STOP_IRQ_NO_BIOS",
    10: "GBL_CPU_STOP_FIQ_NO_BIOS",
    11: "GBL_CPU_STOP_COPROCESSOR_NO_BIOS",
    12: "GBL_CPU_STOP_UNPREDICTABLE_INSTRUCTION",
    13: "GBL_CPU_STOP_LATER_ARCHITECTURE_INSTRUCTION",
    14: "GBL_CPU_STOP_INTERNAL_ERROR",
    15: "GBL_CPU_STOP_STOP_REQUESTED",
    16: "GBL_CPU_STOP_HALT_DEADLOCK",
    17: "GBL_CPU_STOP_UNSUPPORTED_HLE_SWI",
    18: "GBL_CPU_STOP_HLE_CPUSET_GUARD",
    19: "GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED",
    20: "GBL_CPU_STOP_HLE_IRQ_HANDLER_ZERO",
    21: "GBL_CPU_STOP_HLE_IRQ_STACK_INVALID",
    22: "GBL_CPU_STOP_HLE_IRQ_HANDLER_BIOS",
    23: "GBL_CPU_STOP_HLE_IRQ_HANDLER_IO",
    24: "GBL_CPU_STOP_HLE_IRQ_HANDLER_UNALIGNED",
    25: "GBL_CPU_STOP_HLE_IRQ_HANDLER_UNMAPPED",
    26: "GBL_CPU_STOP_HLE_IRQ_NESTED",
    27: "GBL_CPU_STOP_HLE_CPUFASTSET_GUARD",
    28: "GBL_CPU_STOP_HLE_DIV_ZERO",
    29: "GBL_CPU_STOP_HLE_LZ77_GUARD",
    30: "GBL_CPU_STOP_HLE_RL_GUARD",
    31: "GBL_CPU_STOP_HLE_HUFF_GUARD",
}
BIOS_NONE = frozenset(range(4, 12))
TERMINATION_NAMES = {
    0: "GBL_RUN_PROGRESS", 1: "GBL_RUN_TIMEOUT", 2: "GBL_RUN_STOPPED",
    3: "GBL_RUN_TRACE_OUTPUT_FULL",
}
REASON_NAMES = {
    0: "GBL_RUN_REASON_NONE", 1: "GBL_RUN_REASON_UNIT_LIMIT",
    2: "GBL_RUN_REASON_CYCLE_BUDGET", 3: "GBL_RUN_REASON_UNSUPPORTED_INSTRUCTION",
    4: "GBL_RUN_REASON_BUS_ERROR", 5: "GBL_RUN_REASON_COUNTER_OVERFLOW",
    6: "GBL_RUN_REASON_INVALID_CPU_STATE", 7: "GBL_RUN_REASON_UNDEFINED_INSTRUCTION",
    8: "GBL_RUN_REASON_GUEST_STOP", 9: "GBL_RUN_REASON_TRACE_OUTPUT_FULL",
    10: "GBL_RUN_REASON_UNPREDICTABLE_INSTRUCTION",
    11: "GBL_RUN_REASON_LATER_ARCHITECTURE_INSTRUCTION",
    12: "GBL_RUN_REASON_TIME_REFUSAL", 13: "GBL_RUN_REASON_INTERNAL_ERROR",
}
SERIES_IDS = ("core-pcm", "core-video-hash")
REALTIME_CYCLES_PER_SECOND = 16777216
REALTIME_FRAME_RATE_CONTEXT = 59.7275
NOT_MEASURED = (
    {"id": "retro-min",
     "reason": "the frontend path sets a one-event input timeline at the current cycle every "
               "frame and cannot reproduce the cycle-exact schedule"},
    {"id": "retro-video-hash",
     "reason": "the frontend path sets a one-event input timeline at the current cycle every "
               "frame and cannot reproduce the cycle-exact schedule"},
    {"id": "retro-audio",
     "reason": "the frontend path sets a one-event input timeline at the current cycle every "
               "frame and cannot reproduce the cycle-exact schedule"},
)
_PROMOTE = ("a leaf above about 20 percent of sampled time on the in-game workload and "
            "same-runner repeatability")
FOLLOW_ON = (
    {"id": "reprofile-in-game", "title": "Re-profile the in-game workload",
     "evidence": "retained Phase 36 records owner-state-before.json and "
                 "profile-build-identity.json, and the Phase 37 comparison.json records "
                 "(file names only, no copied numbers)",
     "promote_when": _PROMOTE,
     "defer_because": "the Phase 36 profile used the title workload, not the in-game one",
     "started": False},
    {"id": "hosted-runner-variance", "title": "Hosted-runner variance study",
     "evidence": "this local characterization is one host only; Phase 37 comparison.json "
                 "records are local",
     "promote_when": _PROMOTE,
     "defer_because": "no speed gate exists yet, so hosted variance changes no decision",
     "started": False},
    {"id": "real-time-throughput", "title": "Real-time throughput toward the hardware frame rate",
     "evidence": "this receipt reports guest FPS as context only against the real-time "
                 "frame rate; it is not a claim",
     "promote_when": _PROMOTE,
     "defer_because": "a future requirement, outside this phase",
     "started": False},
    {"id": "capture-path-cost", "title": "Cost of the PCM and video-hash capture paths",
     "evidence": "this receipt separates the two capture series; Phase 37 comparison.json "
                 "records cover the title workload only",
     "promote_when": _PROMOTE,
     "defer_because": "capture cost is reported here as a characterization, not a target",
     "started": False},
)
PRIVATE_DEPENDENT_COMMANDS = frozenset({"measure"})
PRIVATE_FREE_COMMANDS = frozenset({"validate", "control-stop"})
TIMEOUT_TERMINATION = 1
CYCLE_BUDGET_REASON = 2

RECORD_FIELDS = (
    "schema", "label", "variant", "image_sha256", "events_sha256", "last_epoch",
    "epoch_reached", "deadline_cycle", "stop", "final_cycles",
    "retired_instructions", "frame_sha256", "ram_sha256", "cpu_stopped",
    "cpu_stop_reason", "last_termination", "last_reason", "run_status",
    "capture_status", "clock", "start_ns",
    "end_ns", "elapsed_ns", "pcm_bytes", "pcm_sha256", "video_hashes",
)
STRING_FIELDS = ("schema", "label", "variant", "image_sha256", "events_sha256",
                 "stop", "frame_sha256", "ram_sha256", "clock")
INT_FIELDS = ("last_epoch", "epoch_reached", "deadline_cycle", "final_cycles",
              "retired_instructions", "cpu_stopped", "cpu_stop_reason",
              "last_termination", "last_reason", "run_status", "capture_status",
              "start_ns", "end_ns",
              "elapsed_ns", "pcm_bytes", "video_hashes")
SCHEDULE_NAMES = (
    ("WITNESS_START_MASK", "start_mask"),
    ("WITNESS_FRAME_CYCLES", "frame_cycles"),
    ("WITNESS_SAMPLE_OFFSET", "sample_offset"),
    ("WITNESS_PRESS_CYCLE", "press_cycle"),
    ("WITNESS_HOLD_FRAMES", "hold_frames"),
    ("WITNESS_FIRST_EPOCH", "first_epoch"),
    ("WITNESS_EPOCHS", "epochs"),
    ("WITNESS_STACK_ADDRESS", "stack_address"),
    ("WITNESS_STACK_LENGTH", "stack_length"),
)
NUMBER = re.compile(r"^(0x[0-9a-fA-F]+|[0-9]+)$")


class MeasureError(Exception):
    def __init__(self, stage: str, code: str, detail: str):
        super().__init__(f"{stage}: {code}: {detail}")
        self.stage = stage
        self.code = code
        self.detail = detail


class Launch(NamedTuple):
    exit_code: int
    stdout: bytes
    stderr: str
    timed_out: bool
    too_large: bool


def rel(path: Path, root: Optional[Path] = None) -> str:
    """Repository-root-relative POSIX path; never absolute."""
    base = (root or ROOT).resolve()
    try:
        return path.resolve().relative_to(base).as_posix()
    except ValueError:
        raise MeasureError("paths", "evidence-root-unsafe",
                           "path is outside the repository root")


def parse_number(text: str) -> int:
    return int(text, 16) if text.startswith("0x") else int(text, 10)


def require_private_evidence(root: Path) -> None:
    missing = []
    fixture = root / FIXTURE_RELATIVE
    if not fixture.is_file():
        missing.append(FIXTURE_RELATIVE)
    if missing:
        raise MeasureError(
            "guard", "private-evidence-missing",
            "private evidence missing: " + ", ".join(missing) +
            " (private/ is gitignored, so this route is local-only and cannot "
            "run from a fresh clone)")


def derive_schedule(root: Path) -> Dict[str, Any]:
    oracle_path = root / ORACLE_RELATIVE
    facts_path = root / FACTS_RELATIVE
    try:
        oracle_bytes = oracle_path.read_bytes()
        facts_bytes = facts_path.read_bytes()
    except OSError as exc:
        raise MeasureError("schedule", "schedule-constant-missing",
                           f"unreadable schedule source: {exc.__class__.__name__}")
    oracle = oracle_bytes.decode("utf-8", "replace")
    facts_text = facts_bytes.decode("utf-8", "replace")
    out: Dict[str, Any] = {}
    for name, key in SCHEDULE_NAMES:
        match = re.search(r"^set\(" + name + r"[ \t]+(\S+?)\)[ \t]*$", oracle, re.M)
        if match is None or NUMBER.match(match.group(1)) is None:
            raise MeasureError("schedule", "schedule-constant-missing", name)
        out[key] = parse_number(match.group(1))
    facts: Dict[str, str] = {}
    for line in facts_text.splitlines():
        if line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        facts[key.strip()] = value.strip()
    if facts.get("image_sha256", "") != FIXTURE_SHA256:
        raise MeasureError("schedule", "fixture-facts-mismatch",
                           "image_sha256 in %s differs from the pinned fixture digest"
                           % FACTS_RELATIVE)
    for name in ("blocks_address", "blocks_size"):
        value = facts.get(name, "")
        if NUMBER.match(value) is None:
            raise MeasureError("schedule", "schedule-constant-missing", name)
        out[name] = parse_number(value)
    out["facts"] = facts
    out["release_cycle"] = out["press_cycle"] + out["hold_frames"] * out["frame_cycles"]
    out["last_epoch"] = out["first_epoch"] + out["epochs"] - 1
    out["deadline_cycle"] = out["last_epoch"] * out["frame_cycles"] + out["sample_offset"]
    out["events"] = "0:0,%d:%d,%d:0" % (out["press_cycle"], out["start_mask"],
                                       out["release_cycle"])
    out["oracle_sha256"] = hashlib.sha256(oracle_bytes).hexdigest()
    out["facts_sha256"] = hashlib.sha256(facts_bytes).hexdigest()
    return out


def driver_argv(driver: Path, sched: Dict[str, Any], fixture: Path, image_sha256: str,
                variant: str, label: str) -> List[str]:
    return [
        str(driver), "--rom", str(fixture), "--image-sha256", image_sha256,
        "--events", sched["events"], "--last-epoch", str(sched["last_epoch"]),
        "--variant", variant,
        "--blocks-address", "0x%08x" % sched["blocks_address"],
        "--blocks-size", "0x%x" % sched["blocks_size"],
        "--stack-address", "0x%08x" % sched["stack_address"],
        "--stack-length", str(sched["stack_length"]),
        "--label", label,
    ]


def parse_record(stdout: bytes, sched: Dict[str, Any]) -> Dict[str, Any]:
    try:
        value = strict_json_bytes(stdout, DRIVER_OUTPUT_LIMIT, "driver output")
    except BenchError as exc:
        raise MeasureError("record", "driver-output-malformed", exc.code)
    if not isinstance(value, dict) or tuple(value.keys()) != RECORD_FIELDS:
        raise MeasureError("record", "driver-output-malformed", "fields differ from vocabulary")
    for name in STRING_FIELDS:
        if not isinstance(value[name], str):
            raise MeasureError("record", "driver-output-malformed", name)
    for name in INT_FIELDS:
        if isinstance(value[name], bool) or not isinstance(value[name], int):
            raise MeasureError("record", "driver-output-malformed", name)
    pcm = value["pcm_sha256"]
    if pcm is not None and not isinstance(pcm, str):
        raise MeasureError("record", "driver-output-malformed", "pcm_sha256")
    if value["schema"] != RUN_SCHEMA or value["variant"] not in VARIANTS or \
            value["stop"] not in ("window-complete", "guest-stopped", "run-refused") or \
            value["clock"] != "CLOCK_MONOTONIC":
        raise MeasureError("record", "driver-output-malformed", "vocabulary value")
    if value["elapsed_ns"] <= 0 or value["end_ns"] - value["start_ns"] != value["elapsed_ns"]:
        raise MeasureError("record", "driver-output-malformed", "elapsed_ns")
    if value["deadline_cycle"] != sched["deadline_cycle"] or \
            value["last_epoch"] != sched["last_epoch"]:
        raise MeasureError("record", "driver-deadline-mismatch",
                           "driver deadline %d, derived %d" %
                           (value["deadline_cycle"], sched["deadline_cycle"]))
    return value


def name_of(table: Dict[int, str], value: int) -> str:
    """Header name of an enum value; an unknown number is never mapped silently."""
    return table.get(value, "unknown-%d" % value)


def stop_entry(sample_id: str, kind: str, klass: str, cause: str,
               record: Optional[Dict[str, Any]] = None, raw: bool = False) -> Dict[str, Any]:
    entry: Dict[str, Any] = {
        "sample_id": sample_id, "kind": kind, "class": klass,
        "cpu_stop_reason": None, "cpu_stop_name": None,
        "termination": None, "termination_name": None,
        "reason": None, "reason_name": None,
        "epoch_reached": None, "final_cycles": None,
        "cause": cause, "record": ("records/%s.json" % sample_id) if raw else None,
    }
    if record is not None:
        entry["cpu_stop_reason"] = record["cpu_stop_reason"]
        entry["cpu_stop_name"] = name_of(CPU_STOP, record["cpu_stop_reason"])
        entry["termination"] = record["last_termination"]
        entry["termination_name"] = name_of(TERMINATION_NAMES, record["last_termination"])
        entry["reason"] = record["last_reason"]
        entry["reason_name"] = name_of(REASON_NAMES, record["last_reason"])
        entry["epoch_reached"] = record["epoch_reached"]
        entry["final_cycles"] = record["final_cycles"]
    return entry


def is_clean(record: Dict[str, Any]) -> bool:
    return (record["stop"] == "window-complete" and record["cpu_stopped"] == 0 and
            record["cpu_stop_reason"] == 0 and
            record["last_termination"] == TIMEOUT_TERMINATION and
            record["last_reason"] == CYCLE_BUDGET_REASON and
            record["run_status"] == 0 and record["capture_status"] == 0 and
            record["epoch_reached"] == record["last_epoch"])


def classify_sample(sample_id: str, outcome: Launch, sched: Dict[str, Any]
                    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
    """(record, None) for a clean sample, else (None, stop_entry). Never skips a stop."""
    raw = bool(outcome.stdout)
    if outcome.timed_out:
        return None, stop_entry(sample_id, "timeout", "harness-refusal",
                                "launch exceeded the per-launch timeout", raw=raw)
    if outcome.too_large:
        return None, stop_entry(sample_id, "malformed-output", "harness-refusal",
                                "driver-output-malformed: output over the cap", raw=raw)
    if outcome.exit_code != 0:
        words = outcome.stderr.strip().splitlines()
        word = words[-1][:120] if words else "no stderr"
        return None, stop_entry(sample_id, "refusal", "harness-refusal",
                                "driver exit %d: %s" % (outcome.exit_code, word), raw=raw)
    try:
        record = parse_record(outcome.stdout, sched)
    except MeasureError as exc:
        if exc.code != "driver-output-malformed":
            raise
        return None, stop_entry(sample_id, "malformed-output", "harness-refusal",
                                "driver-output-malformed: " + exc.detail, raw=raw)
    if record["label"] != sample_id:
        return None, stop_entry(sample_id, "malformed-output", "harness-refusal",
                                "driver-output-malformed: label differs", raw=raw)
    if is_clean(record):
        return record, None
    if record["stop"] == "run-refused":
        source = ("audio capture begin refused (status %d)" % record["capture_status"]
                  if record["capture_status"] != 0
                  else "run call refused (status %d)" % record["run_status"])
        cause = "driver refused to continue: %s; epoch %d of %d" % (
            source, record["epoch_reached"], record["last_epoch"])
        return None, stop_entry(sample_id, "run-refused", "harness-refusal", cause, record, raw)
    reason = record["cpu_stop_reason"]
    if reason != 0:
        klass = "bios-none" if reason in BIOS_NONE else "core-stop"
        cause = "cpu stop %s (%d); run termination %s, run reason %s, epoch %d of %d" % (
            name_of(CPU_STOP, reason), reason,
            name_of(TERMINATION_NAMES, record["last_termination"]),
            name_of(REASON_NAMES, record["last_reason"]),
            record["epoch_reached"], record["last_epoch"])
        return None, stop_entry(sample_id, "cpu-stop", klass, cause, record, raw)
    if record["cpu_stopped"] != 0:
        cause = "cpu stopped with no stop reason (missing reason); "
    else:
        cause = ""
    cause += "run termination %s, run reason %s, stop %s, epoch %d of %d" % (
        name_of(TERMINATION_NAMES, record["last_termination"]),
        name_of(REASON_NAMES, record["last_reason"]), record["stop"],
        record["epoch_reached"], record["last_epoch"])
    return None, stop_entry(sample_id, "run-termination", "core-stop", cause, record, raw)


def launch_driver(argv: Sequence[str], timeout: float) -> Launch:
    """One fresh driver process; no BenchError escapes except a start failure."""
    try:
        code, out, err, _elapsed = run_bounded(
            list(argv), timeout=timeout, output_limit=DRIVER_OUTPUT_LIMIT, check=False)
    except BenchError as exc:
        if exc.code == "process-start-failed":
            raise MeasureError("launch", "driver-missing", exc.detail)
        if exc.code == "process-timeout":
            return Launch(-1, b"", "", True, False)
        if exc.code == "process-output-too-large":
            return Launch(-1, b"", "", False, True)
        return Launch(-1, b"", exc.detail, False, False)
    return Launch(code, out, err.decode("utf-8", "replace"), False, False)


def mkdir_private(path: Path) -> None:
    """Create path under the repository with a per-component lstat walk."""
    try:
        parts = path.relative_to(ROOT).parts
    except ValueError:
        raise MeasureError("evidence", "evidence-root-unsafe", "outside the repository")
    current = ROOT
    for part in parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            current.mkdir(mode=0o700)
            info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise MeasureError("evidence", "evidence-root-unsafe", rel(current))


def resolve_evidence_root(text: str) -> Path:
    path = Path(text)
    path = path if path.is_absolute() else ROOT / path
    path = Path(os.path.abspath(str(path)))
    allowed = (ROOT / "private", ROOT / "build")
    if not any(path == base or base in path.parents for base in allowed):
        raise MeasureError("evidence", "evidence-root-unsafe",
                           "evidence root must be under private/ or build/")
    return path


def make_run_dir(evidence_root: Path) -> Path:
    mkdir_private(evidence_root)
    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = evidence_root / ("run-%s-%s" % (stamp, uuid.uuid4().hex[:8]))
    mkdir_private(run_dir)
    mkdir_private(run_dir / "records")
    return run_dir


def read_cache(build_dir: Path) -> Dict[str, str]:
    cache = build_dir / "CMakeCache.txt"
    values: Dict[str, str] = {}
    try:
        text = cache.read_text(encoding="utf-8", errors="replace")
    except OSError:
        raise MeasureError("build", "driver-missing", "build directory has no CMakeCache.txt")
    for line in text.splitlines():
        match = re.match(r"^([A-Za-z0-9_]+):[A-Z]+=(.*)$", line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


def build_driver(build_dir: Path) -> Dict[str, str]:
    if not build_dir.is_dir():
        raise MeasureError("build", "driver-missing", "build directory is missing")
    cache = read_cache(build_dir)
    if cache.get("CMAKE_BUILD_TYPE") != "Release":
        raise MeasureError("build", "build-not-release",
                           "CMAKE_BUILD_TYPE is %r" % cache.get("CMAKE_BUILD_TYPE"))
    try:
        run_bounded(["cmake", "--build", str(build_dir), "--target", DRIVER_TARGET,
                     WITNESS_TARGET],
                    timeout=BUILD_TIMEOUT, output_limit=8_000_000)
    except BenchError as exc:
        raise MeasureError("build", "driver-missing", "%s: %s" % (exc.code, exc.detail[-400:]))
    return cache


def preflight_paths(root: Path, driver: Path, fixture: Path, witness_driver: Optional[Path],
                    run_dir: Optional[Path] = None) -> None:
    """Refuse every path the receipt will name before any launch spends measurement time.

    rel() raises evidence-root-unsafe for a path outside the repository root. Running it
    here means a long series is never discarded, and a recorded stop never loses its
    receipt, because of a path refusal that could have been known up front."""
    paths = [driver, fixture, root / ORACLE_RELATIVE, root / FACTS_RELATIVE]
    if witness_driver is not None:
        paths.append(witness_driver)
    if run_dir is not None:
        paths.append(run_dir / "records")
    for path in paths:
        rel(path, root)


def file_row(path: Path, root: Optional[Path] = None) -> Dict[str, Any]:
    return {"path": rel(path, root), "sha256": sha_file(path), "size": path.stat().st_size}


def ceiling_object() -> Dict[str, Any]:
    return {
        "scope": ("patched fast-boot build (sha256 %s), one host, headless, BIOS-none, "
                  "ROM-only, this workload on this host and nothing more" % FIXTURE_SHA256),
        "kind": "characterization",
        "real_time_claim": False, "frontend_claim": False, "audio_claim": False,
        "adapter_claim": False, "hardware_claim": False, "hosted_claim": False,
        "speed_verdict": None,
    }


def abba_order(pair_count: int) -> List[Tuple[str, str]]:
    return [("a", "b") if i % 2 == 0 else ("b", "a") for i in range(pair_count)]


def stats(values: Sequence[float]) -> Dict[str, float]:
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        raise MeasureError("stats", "arguments-invalid", "no values")
    middle = count // 2
    median = ordered[middle] if count % 2 == 1 else (ordered[middle - 1] + ordered[middle]) / 2
    return {"min": ordered[0], "median": median, "max": ordered[-1],
            "spread": ordered[-1] - ordered[0]}


def guest_fps(cycles: int, elapsed_ns: int, frame_cycles: int) -> float:
    return cycles / frame_cycles * 1e9 / elapsed_ns


def events_digest(events: str) -> str:
    """SHA-256 of the canonical events text the driver digests: one 'cycle mask' line each."""
    text = "".join("%d %d\n" % tuple(int(part) for part in item.split(":"))
                   for item in events.split(","))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def check_guest_work_equal(records: Sequence[Dict[str, Any]],
                           image_sha256: Optional[str] = None,
                           events_sha256: Optional[str] = None) -> Dict[str, Any]:
    """All records must agree on the guest work and on the identity of the work done.

    When the pinned image digest or the expected events digest is given, every record must
    also equal it, not only agree with the first record."""
    if not records:
        raise MeasureError("equality", "guest-output-mismatch", "no records")
    first = records[0]
    for field in ("image_sha256", "events_sha256", "epoch_reached", "final_cycles",
                  "retired_instructions", "frame_sha256", "ram_sha256"):
        for record in records:
            if record[field] != first[field]:
                raise MeasureError("equality", "guest-output-mismatch",
                                   "%s differs at %s" % (field, record.get("sample_id", "?")))
    for field, expected in (("image_sha256", image_sha256), ("events_sha256", events_sha256)):
        if expected is not None and first[field] != expected:
            raise MeasureError("equality", "guest-output-mismatch",
                               "%s differs from the pinned value at %s" %
                               (field, first.get("sample_id", "?")))
    pcm_records = [r for r in records if r["variant"] == "core-pcm"]
    for record in pcm_records:
        if record["pcm_bytes"] <= 0:
            raise MeasureError("equality", "capture-count-mismatch",
                               "pcm_bytes at %s" % record.get("sample_id", "?"))
        for field in ("pcm_bytes", "pcm_sha256"):
            if record[field] != pcm_records[0][field]:
                raise MeasureError("equality", "guest-output-mismatch",
                                   "%s differs at %s" % (field, record.get("sample_id", "?")))
    for record in records:
        name = record.get("sample_id", "?")
        if record["variant"] != "core-pcm" and \
                (record["pcm_bytes"] != 0 or record["pcm_sha256"] is not None):
            raise MeasureError("equality", "capture-count-mismatch", "pcm output at %s" % name)
        expected = record["last_epoch"] + 1 if record["variant"] == "core-video-hash" else 0
        if record["video_hashes"] != expected:
            raise MeasureError("equality", "capture-count-mismatch",
                               "video_hashes at %s" % name)
    return {"equal": True, "image_sha256": first["image_sha256"],
            "events_sha256": first["events_sha256"], "epoch_reached": first["epoch_reached"],
            "final_cycles": first["final_cycles"],
            "retired_instructions": first["retired_instructions"],
            "frame_sha256": first["frame_sha256"], "ram_sha256": first["ram_sha256"]}


def sign_of(value: int) -> str:
    return "+" if value > 0 else ("-" if value < 0 else "0")


def summarize(records: Sequence[Dict[str, Any]], sched: Dict[str, Any],
              pairs: int) -> Tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
    series_out: Dict[str, Any] = {}
    variants: Dict[str, Any] = {}
    deltas: Dict[str, Any] = {}
    separation: Dict[str, Any] = {}
    order = abba_order(pairs)
    for series in SERIES_IDS:
        mine = [r for r in records if r["series"] == series]
        by_slot: Dict[str, List[Dict[str, Any]]] = {"a": [], "b": []}
        for record in sorted(mine, key=lambda r: (r["pair"], r["slot"])):
            by_slot[record["slot"]].append(record)
        series_out[series] = {
            "pairs": pairs,
            "order": ["".join(pair) for pair in order],
            "sample_ids": [r["sample_id"] for r in mine],
        }
        for slot, variant in (("a", "core"), ("b", series)):
            rows = by_slot[slot]
            elapsed = [r["elapsed_ns"] for r in rows]
            fps = [guest_fps(r["final_cycles"], r["elapsed_ns"], sched["frame_cycles"])
                   for r in rows]
            ratio = [r["final_cycles"] / REALTIME_CYCLES_PER_SECOND /
                     (r["elapsed_ns"] / 1e9) for r in rows]
            variants["%s/%s" % (series, variant)] = {
                "series": series, "variant": variant, "slot": slot,
                "samples": [r["sample_id"] for r in rows],
                "elapsed_ns_values": elapsed, "elapsed_ns": stats(elapsed),
                "guest_fps_values": fps, "guest_fps": stats(fps),
                "realtime_ratio": stats(ratio),
                "realtime_context": {
                    "gba_cycles_per_second": REALTIME_CYCLES_PER_SECOND,
                    "realtime_frame_rate_context_only": REALTIME_FRAME_RATE_CONTEXT,
                },
            }
        delta = [b["elapsed_ns"] - a["elapsed_ns"] for a, b in zip(by_slot["a"], by_slot["b"])]
        signs = [sign_of(d) for d in delta]
        deltas[series] = {"b_minus_a_ns": delta, "median_ns": stats(delta)["median"],
                          "signs": signs}
        b_rows = by_slot["b"]
        entry: Dict[str, Any] = {
            "median_paired_delta_ns": stats(delta)["median"],
            "all_pairs_same_sign": len(set(signs)) == 1 and signs[0] != "0",
        }
        if series == "core-pcm":
            entry["pcm_bytes"] = b_rows[0]["pcm_bytes"]
            entry["pcm_sha256"] = b_rows[0]["pcm_sha256"]
        else:
            entry["video_hashes"] = b_rows[0]["video_hashes"]
        separation[series] = entry
    return series_out, variants, deltas, separation


def partial_series(records: Sequence[Dict[str, Any]], pairs: int) -> Dict[str, Any]:
    order = abba_order(pairs)
    return {series: {"pairs": pairs, "order": ["".join(pair) for pair in order],
                     "sample_ids": [r["sample_id"] for r in records if r["series"] == series]}
            for series in SERIES_IDS}


def retain_raw(run_dir: Path, sample_id: str, raw: bytes) -> None:
    if raw:
        atomic_write_private_file(run_dir / "records" / (sample_id + ".json"), raw, 0o600)


def run_measurement(root: Path, *, driver: Path, fixture: Path, fixture_sha256: str,
                    sched: Dict[str, Any], run_dir: Path, pairs: int = 6,
                    timeout: float = DEFAULT_TIMEOUT,
                    sleep: Callable[[float], None] = time.sleep,
                    clock_ns: Callable[[], int] = time.monotonic_ns) -> Dict[str, Any]:
    records: List[Dict[str, Any]] = []
    stops: List[Dict[str, Any]] = []
    order = abba_order(pairs)
    launched = 0
    for series in SERIES_IDS:
        previous_end: Optional[int] = None
        for pair, slots in enumerate(order):
            for slot in slots:
                sample_id = "%s-pair%d-%s" % (series, pair, slot)
                variant = "core" if slot == "a" else series
                argv = driver_argv(driver, sched, fixture, fixture_sha256, variant, sample_id)
                if launched:
                    sleep(LAUNCH_GAP_SECONDS)
                launched += 1
                began = clock_ns()
                outcome = launch_driver(argv, timeout)
                ended = clock_ns()
                if previous_end is not None and began - previous_end > PAIR_GAP_MAX_NS:
                    raise MeasureError("series", "pair-gap-invalid",
                                       "gap before %s exceeds the limit" % sample_id)
                previous_end = ended
                retain_raw(run_dir, sample_id, outcome.stdout)
                record, stop = classify_sample(sample_id, outcome, sched)
                if record is not None and record["variant"] != variant:
                    record = None
                    stop = stop_entry(sample_id, "malformed-output", "harness-refusal",
                                      "driver-output-malformed: variant differs",
                                      raw=bool(outcome.stdout))
                if stop is not None:
                    stops.append(stop)
                    return {"status": "owner-decision" if stop["class"] == "bios-none"
                            else "stopped",
                            "records": records, "stops": stops, "stop_sample_id": sample_id,
                            "series": partial_series(records, pairs), "variants": {},
                            "paired_deltas": {}, "separation": {}, "guest_work": None}
                assert record is not None
                record["sample_id"] = sample_id
                record["series"] = series
                record["slot"] = slot
                record["pair"] = pair
                record["launch_start_ns"] = began
                record["launch_end_ns"] = ended
                records.append(record)
    guest_work = check_guest_work_equal(records, fixture_sha256, events_digest(sched["events"]))
    series_out, variants, deltas, separation = summarize(records, sched, pairs)
    return {"status": "measured", "records": records, "stops": [], "stop_sample_id": None,
            "series": series_out, "variants": variants, "paired_deltas": deltas,
            "separation": separation, "guest_work": guest_work}


def witness_argv(witness: Path, sched: Dict[str, Any], fixture: Path,
                 image_sha256: str) -> List[str]:
    facts = sched["facts"]
    for name in ("block_size", "bonusx_offset", "ret_menu", "ret_game"):
        if NUMBER.match(facts.get(name, "")) is None:
            raise MeasureError("schedule", "schedule-constant-missing", name)
    return [
        str(witness), "--rom", str(fixture), "--image-sha256", image_sha256,
        "--events", sched["events"], "--first-epoch", str(sched["first_epoch"]),
        "--epochs", str(sched["epochs"]),
        "--blocks-address", "0x%08x" % sched["blocks_address"],
        "--blocks-size", "0x%x" % sched["blocks_size"],
        "--block-size", str(parse_number(facts["block_size"])),
        "--bonusx-offset", str(parse_number(facts["bonusx_offset"])),
        "--ret-menu", facts["ret_menu"], "--ret-game", facts["ret_game"],
        "--stack-address", "0x%08x" % sched["stack_address"],
        "--stack-length", str(sched["stack_length"]),
        "--label", "witness-crosscheck",
    ]


def witness_crosscheck(root: Path, sched: Dict[str, Any], witness_driver: Path, fixture: Path,
                       image_sha256: str, measured: Dict[str, Any], run_dir: Path,
                       timeout: float) -> Dict[str, Any]:
    """Run the Phase 40 witness on the same schedule; guest work must equal the measured work."""
    if not witness_driver.is_file():
        raise MeasureError("witness", "witness-driver-missing", "witness driver binary is missing")
    outcome = launch_driver(witness_argv(witness_driver, sched, fixture, image_sha256), timeout)
    retain_raw(run_dir, "witness-crosscheck", outcome.stdout)
    if outcome.timed_out or outcome.too_large or outcome.exit_code != 0:
        raise MeasureError("witness", "witness-crosscheck-mismatch",
                           "witness driver did not complete (exit %d)" % outcome.exit_code)
    try:
        value = strict_json_bytes(outcome.stdout, DRIVER_OUTPUT_LIMIT, "witness output")
    except BenchError as exc:
        raise MeasureError("witness", "witness-crosscheck-mismatch", "output " + exc.code)
    samples = value.get("samples") if isinstance(value, dict) else None
    if not isinstance(samples, list) or not samples or not isinstance(samples[-1], dict):
        raise MeasureError("witness", "witness-crosscheck-mismatch", "samples missing")
    last = samples[-1]
    seen = {"final_cycles": value.get("final_cycles"), "frame_sha256": last.get("frame_sha256"),
            "ram_sha256": last.get("ram_sha256"), "events_sha256": value.get("events_sha256"),
            "image_sha256": value.get("image_sha256")}
    if last.get("epoch") != sched["last_epoch"]:
        raise MeasureError("witness", "witness-crosscheck-mismatch",
                           "epoch: last sample %r, derived %d" % (last.get("epoch"),
                                                                   sched["last_epoch"]))
    if seen["image_sha256"] != image_sha256:
        raise MeasureError("witness", "witness-crosscheck-mismatch", "image_sha256")
    for field in ("events_sha256", "final_cycles", "frame_sha256", "ram_sha256"):
        if seen[field] != measured[field]:
            raise MeasureError("witness", "witness-crosscheck-mismatch", field)
    return {"performed": True, "equal": True, "final_cycles": seen["final_cycles"],
            "frame_sha256": seen["frame_sha256"], "ram_sha256": seen["ram_sha256"],
            "events_sha256": seen["events_sha256"],
            "not_compared": "retired_instructions (the witness output does not report it)",
            "record": "records/witness-crosscheck.json"}


def crosscheck_absent(reason: str) -> Dict[str, Any]:
    return {"performed": False, "equal": False, "final_cycles": None, "frame_sha256": None,
            "ram_sha256": None, "record": None, "reason": reason}


def script_sha256() -> str:
    """Digest of this script file: the task driver a receipt is bound to."""
    with open(__file__, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def build_receipt(root: Path, sched: Dict[str, Any], result: Dict[str, Any], driver: Path,
                  fixture: Path, run_dir: Path, cache: Dict[str, str], started: float,
                  driver_override: bool = False, crosscheck: Optional[Dict[str, Any]] = None,
                  witness_driver: Optional[Path] = None) -> Dict[str, Any]:
    retained: Dict[str, Any] = {
        "driver": file_row(driver, root), "fixture": file_row(fixture, root),
        "oracle": file_row(root / ORACLE_RELATIVE, root),
        "facts": file_row(root / FACTS_RELATIVE, root),
    }
    for record in result["records"]:
        retained["record:" + record["sample_id"]] = file_row(
            run_dir / "records" / (record["sample_id"] + ".json"), root)
    for stop in result["stops"]:
        if stop["record"] is not None:
            retained["record:" + stop["sample_id"]] = file_row(run_dir / stop["record"], root)
    if crosscheck is None:
        crosscheck = crosscheck_absent("series-not-completed" if result["status"] != "measured"
                                       else "driver-override")
    if crosscheck["performed"] and witness_driver is not None:
        retained["witness_driver"] = file_row(witness_driver, root)
        retained["witness_crosscheck"] = file_row(run_dir / crosscheck["record"], root)
    task_driver_sha = script_sha256()
    return {
        "schema": SCHEMA,
        "status": result["status"],
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ceiling": ceiling_object(),
        "workload": {
            "schedule": sched["events"], "press_cycle": sched["press_cycle"],
            "hold_frames": sched["hold_frames"], "release_cycle": sched["release_cycle"],
            "last_epoch": sched["last_epoch"], "deadline_cycle": sched["deadline_cycle"],
            "image_sha256": FIXTURE_SHA256,
            "profile": {"machine": "agb", "boot": "direct-start", "bios": "none",
                        "cartridge": "rom-only", "save": "none"},
            "window": ("fresh machine state to the epoch deadline; the timed region starts "
                       "after the input timeline is set and ends at the last deadline"),
            "schedule_source": {ORACLE_RELATIVE: sched["oracle_sha256"],
                                FACTS_RELATIVE: sched["facts_sha256"]},
            "witness_crosscheck": crosscheck,
        },
        "host": {"system": platform.system(), "machine": platform.machine(),
                 "python": platform.python_version(),
                 "build_type": cache.get("CMAKE_BUILD_TYPE"),
                 "c_flags": cache.get("CMAKE_C_FLAGS"),
                 "c_flags_release": cache.get("CMAKE_C_FLAGS_RELEASE")},
        "driver": {"path": rel(driver, root), "sha256": sha_file(driver),
                   "target": DRIVER_TARGET, "override": driver_override},
        "task_driver_sha256": task_driver_sha,
        "series": result["series"],
        "variants": result["variants"],
        "paired_deltas": result["paired_deltas"],
        "guest_work": result["guest_work"],
        "separation": result["separation"],
        "stops": result["stops"],
        "stops_statement": STOPS_RECORDED_STATEMENT if result["stops"] else STOPS_EMPTY_STATEMENT,
        "not_measured": list(NOT_MEASURED),
        "followon": list(FOLLOW_ON),
        "retained_reports": retained,
        "error": None,
        "total_elapsed_seconds": round(time.monotonic() - started, 3),
    }


def measure_command(args: argparse.Namespace) -> int:
    started = time.monotonic()
    root = ROOT
    require_private_evidence(root)
    sched = derive_schedule(root)
    fixture = root / FIXTURE_RELATIVE
    evidence_root = resolve_evidence_root(args.evidence_root)
    if args.driver:
        driver = Path(args.driver)
        driver = driver if driver.is_absolute() else root / driver
        cache: Dict[str, str] = {}
        witness_driver: Optional[Path] = None
    else:
        build_dir = Path(args.build_dir)
        build_dir = build_dir if build_dir.is_absolute() else root / build_dir
        cache = build_driver(build_dir)
        driver = build_dir / DRIVER_TARGET
        witness_driver = build_dir / WITNESS_TARGET
    if args.witness_driver:
        witness_driver = Path(args.witness_driver)
        witness_driver = witness_driver if witness_driver.is_absolute() else root / witness_driver
    if not driver.is_file():
        raise MeasureError("build", "driver-missing", "driver binary is missing")
    if witness_driver is not None and not witness_driver.is_file():
        raise MeasureError("witness", "witness-driver-missing", "witness driver binary is missing")
    if sha_file(fixture) != FIXTURE_SHA256:
        raise MeasureError("fixture", "image-sha-mismatch", rel(fixture))
    preflight_paths(root, driver, fixture, witness_driver)
    run_dir = make_run_dir(evidence_root)
    return finish_run(root, driver=driver, fixture=fixture, sched=sched, run_dir=run_dir,
                      cache=cache, started=started, pairs=args.pairs, timeout=args.timeout,
                      driver_override=bool(args.driver), witness_driver=witness_driver)


def safe_rel(path: Path, root: Optional[Path] = None) -> str:
    """Repository-relative POSIX path; a path outside the root is shown by its last parts."""
    try:
        return rel(path, root)
    except MeasureError:
        return "/".join(path.parts[-3:]).lstrip("/")


OWNER_DECISION_NAME = "OWNER-DECISION.md"


def write_owner_decision(run_dir: Path, stop: Dict[str, Any], workload: Dict[str, Any],
                         root: Optional[Path] = None) -> Path:
    """Write OWNER-DECISION.md (0600, atomic) for a BIOS-none stop. Nothing continues past it."""
    record_text = "none retained"
    instructions = "not reported"
    if stop.get("record"):
        record_path = run_dir / stop["record"]
        if record_path.is_file():
            record_text = "%s (sha256 %s)" % (safe_rel(record_path, root), sha_file(record_path))
            try:
                value = strict_json_bytes(record_path.read_bytes(), DRIVER_OUTPUT_LIMIT, "record")
                if isinstance(value, dict) and isinstance(value.get("retired_instructions"), int):
                    instructions = str(value["retired_instructions"])
            except BenchError:
                pass
    slot = re.search(r"-([ab])$", stop["sample_id"])
    series = re.sub(r"-pair\d+-[ab]$", "", stop["sample_id"])
    variant = "core" if slot is not None and slot.group(1) == "a" else series
    image_name = "rkanoid-fast-smoke"
    if workload.get("control"):
        variant, image_name = "core", "generated diagnostic (control)"
    text = "\n".join([
        "# Owner decision required: BIOS-none stop met on the Arkanoid in-game path",
        "",
        "Status: OPEN (blocking-human). Generated by tests/gates/phase41_measure.py. "
        "Do not work around.",
        "",
    ] + (["Note: written by the control-stop subcommand from a generated diagnostic; this is a "
          "recorder control, not an open owner decision.", ""] if workload.get("control") else []
         ) + [
        "## What was observed (measurement, not inference)",
        "- Image: %s, sha256 %s%s, profile %s." %
        (image_name, workload["image_sha256"],
         "" if workload.get("control") else " (patched fast-boot build)", workload["profile"]),
        "- Schedule: %s. Sample %s, variant %s." % (workload["schedule"], stop["sample_id"], variant),
        "- CPU stop: %s (cpu.stop_reason = %s), run termination %s, run reason %s." %
        (stop["cpu_stop_name"], stop["cpu_stop_reason"], stop["termination_name"],
         stop["reason_name"]),
        "- Guest progress when it stopped: %s cycles, epoch %s, %s retired instructions." %
        (stop["final_cycles"], stop["epoch_reached"], instructions),
        "- Raw record: %s." % record_text,
        "",
        "## Why this is an owner decision",
        "The emulator runs BIOS-none. A guest SWI or IRQ needs BIOS services or a vector handler "
        "that does not exist in",
        "this profile, so the core stops by design (stop reasons SWI_NO_BIOS / IRQ_NO_BIOS and "
        "the other *_NO_BIOS reasons).",
        "Providing them means either BIOS bytes (owner-authorized, rights-bearing) or an "
        "authored HLE/BIOS-stub (a separate",
        "authority gate in AGENTS.md). Neither is in scope for this milestone and neither was "
        "attempted.",
        "",
        "## Options",
        "1. Authorize a BIOS or HLE route for this fixture (owner BIOS/HLE authority; opens "
        "BIOS-less SWI/IRQ handling as a new requirement).",
        "2. Stay BIOS-none: record this stop as the in-game boundary of the patched fast-boot "
        "build and keep the measurement characterization limited to the path before it.",
        "3. Defer: leave the stop open, mark MEAS-01 as measured only up to epoch %s, and carry "
        "the question into the rolling roadmap." % stop["epoch_reached"],
        "",
        "## What was NOT done",
        "No HLE, no BIOS bytes, no profile change, no retry that hides the stop.",
        "",
        "## Next action",
        "Owner: choose 1, 2 or 3 and record the decision in the Phase 41 SUMMARY. Until then "
        "the phase stays at a blocking-human gate.",
        "",
    ])
    path = run_dir / OWNER_DECISION_NAME
    atomic_write_private_file(path, text.encode("utf-8"), 0o600)
    return path


def write_receipt(receipt_path: Path, receipt: Dict[str, Any]) -> None:
    if receipt_path.exists() or receipt_path.is_symlink():
        raise MeasureError("receipt", "receipt-already-exists", receipt_path.name)
    atomic_write_private_file(
        receipt_path, (json.dumps(receipt, indent=2, allow_nan=False) + "\n").encode("utf-8"),
        0o600)


def try_write_stop_receipt(receipt_path: Path, root: Path, sched: Dict[str, Any],
                           result: Dict[str, Any], driver: Path, fixture: Path, run_dir: Path,
                           cache: Dict[str, str], started: float, driver_override: bool) -> bool:
    """Write the receipt of a recorded stop; a failure here never hides the stop itself.

    The raw records and any OWNER-DECISION.md are already on disk and the caller still
    returns the stop exit code (3 or 4), so a recorded stop is not reported as a refusal."""
    try:
        write_receipt(receipt_path, build_receipt(root, sched, result, driver, fixture, run_dir,
                                                  cache, started, driver_override=driver_override))
    except (MeasureError, OSError) as exc:
        print("phase41-measure: stop receipt not written (%s); the retained records and the "
              "stop are kept" % (exc.code if isinstance(exc, MeasureError)
                                 else exc.__class__.__name__), file=sys.stderr)
        return False
    return True


def finish_run(root: Path, *, driver: Path, fixture: Path, sched: Dict[str, Any],
               run_dir: Path, cache: Dict[str, str], started: float, pairs: int,
               timeout: float, driver_override: bool, witness_driver: Optional[Path] = None,
               sleep: Callable[[float], None] = time.sleep,
               clock_ns: Callable[[], int] = time.monotonic_ns) -> int:
    """Run the series, record every stop, write the receipt, return the exit code."""
    preflight_paths(root, driver, fixture, witness_driver, run_dir)
    result = run_measurement(root, driver=driver, fixture=fixture, fixture_sha256=FIXTURE_SHA256,
                             sched=sched, run_dir=run_dir, pairs=pairs, timeout=timeout,
                             sleep=sleep, clock_ns=clock_ns)
    receipt_path = run_dir / "measurement.json"
    if result["status"] == "owner-decision":
        stop = result["stops"][0]
        workload = {"schedule": sched["events"], "image_sha256": FIXTURE_SHA256,
                    "profile": "agb/direct-start/none/rom-only"}
        decision = write_owner_decision(run_dir, stop, workload, root=root)
        try_write_stop_receipt(receipt_path, root, sched, result, driver, fixture, run_dir,
                               cache, started, driver_override)
        print("phase41-measure: owner-decision bios-none-stop %s (see %s); the GSD run must "
              "stop at a blocking-human gate" % (stop["cpu_stop_name"], safe_rel(decision, root)),
              file=sys.stderr)
        return 3
    if result["status"] != "measured":
        stop = result["stops"][0]
        try_write_stop_receipt(receipt_path, root, sched, result, driver, fixture, run_dir,
                               cache, started, driver_override)
        print("phase41-measure: stopped %s: %s" % (stop["sample_id"], stop["cause"]),
              file=sys.stderr)
        return 4
    if witness_driver is not None:
        crosscheck = witness_crosscheck(root, sched, witness_driver, fixture, FIXTURE_SHA256,
                                        result["guest_work"], run_dir, timeout)
        suffix = "witness_crosscheck=equal"
    else:
        crosscheck = crosscheck_absent("driver-override")
        suffix = "witness_crosscheck=skipped"
    receipt = build_receipt(root, sched, result, driver, fixture, run_dir, cache, started,
                            driver_override=driver_override, crosscheck=crosscheck,
                            witness_driver=witness_driver)
    write_receipt(receipt_path, receipt)
    print("phase41-measure: measured receipt=%s samples=%d unique_guest_work=1 %s" %
          (rel(receipt_path, root), len(result["records"]), suffix))
    return 0


def control_stop_command(args: argparse.Namespace) -> int:
    """Run the real driver on a generated SWI diagnostic: the recorder must see a real stop."""
    root = ROOT
    build_dir = Path(args.build_dir)
    build_dir = build_dir if build_dir.is_absolute() else root / build_dir
    driver = build_dir / DRIVER_TARGET
    if not driver.is_file():
        raise MeasureError("control", "driver-missing", "measurement driver binary is missing")
    fixture = Path(args.fixture) if args.fixture else build_dir / CONTROL_FIXTURE_RELATIVE
    fixture = fixture if fixture.is_absolute() else root / fixture
    if not fixture.is_file():
        raise MeasureError("control", "control-fixture-missing", safe_rel(fixture, root))
    scratch = resolve_evidence_root(args.scratch)
    build_root = root / "build"
    if build_root not in scratch.parents or scratch == build_dir or build_dir in scratch.parents:
        raise MeasureError("control", "evidence-root-unsafe",
                           "the control scratch must be a subdirectory under build/ and never "
                           "private/, build/ itself or the build tree; it never writes into the "
                           "measurement evidence tree")
    sched = derive_schedule(root)
    control = dict(sched)
    control["events"] = "0:0"
    control["last_epoch"] = 1
    control["deadline_cycle"] = sched["frame_cycles"] + sched["sample_offset"]
    image_sha256 = sha_file(fixture)
    outcome = launch_driver(
        driver_argv(driver, control, fixture, image_sha256, "core", CONTROL_SAMPLE_ID),
        args.timeout)
    record, stop = classify_sample(CONTROL_SAMPLE_ID, outcome, control)
    if stop is None:
        raise MeasureError("control", "control-stop-not-observed",
                           "no stop observed (cpu_stop_reason %d, termination %d, reason %d)" %
                           (record["cpu_stop_reason"], record["last_termination"],
                            record["last_reason"]))
    if stop["cpu_stop_reason"] != SWI_NO_BIOS or stop["termination"] != STOPPED_TERMINATION or \
            stop["reason"] != GUEST_STOP_REASON or stop["class"] != "bios-none":
        raise MeasureError("control", "control-stop-not-observed",
                           "saw kind %s class %s: %s" % (stop["kind"], stop["class"],
                                                         stop["cause"]))
    mkdir_private(scratch)
    mkdir_private(scratch / "records")
    retain_raw(scratch, CONTROL_SAMPLE_ID, outcome.stdout)
    workload = {"schedule": control["events"], "image_sha256": image_sha256,
                "profile": "agb/direct-start/none/rom-only", "control": True}
    write_owner_decision(scratch, stop, workload, root=root)
    print("phase41-measure: control-stop ok cpu_stop=%s class=%s owner_decision_written=yes" %
          (stop["cpu_stop_name"], stop["class"]))
    return 0


RECEIPT_LIMIT = 4 * 1024 * 1024
HEX64 = re.compile(r"^[0-9a-f]{64}$")
PERMITTED_ROOTS = (("private",), ("build",), ("tests", "gates"), ("tests", "witness"))
NOT_MEASURED_IDS = tuple(item["id"] for item in NOT_MEASURED)
FOLLOW_ON_IDS = tuple(item["id"] for item in FOLLOW_ON)
VALIDATE_KIND = "measurement"
RECEIPT_KEYS = frozenset((
    "schema", "status", "created_utc", "ceiling", "workload", "host", "driver",
    "task_driver_sha256", "series", "variants", "paired_deltas", "guest_work", "separation",
    "stops", "stops_statement", "not_measured", "followon", "retained_reports", "error",
    "total_elapsed_seconds"))
WORKLOAD_KEYS = frozenset((
    "schedule", "press_cycle", "hold_frames", "release_cycle", "last_epoch", "deadline_cycle",
    "image_sha256", "profile", "window", "schedule_source", "witness_crosscheck"))
DRIVER_KEYS = frozenset(("path", "sha256", "target", "override"))
GUEST_WORK_KEYS = frozenset((
    "equal", "image_sha256", "events_sha256", "epoch_reached", "final_cycles",
    "retired_instructions", "frame_sha256", "ram_sha256"))
FIXED_ROWS = ("driver", "fixture", "oracle", "facts", "witness_driver", "witness_crosscheck")
PARTIAL_EXIT = 5
_ANY = object()


def invalid(code: str, detail: str) -> MeasureError:
    return MeasureError("validate", code, detail)


def type_ok(value: Any, kind: Any) -> bool:
    if kind is _ANY:
        return True
    if kind is bool:
        return isinstance(value, bool)
    if kind is int:
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "hex":
        return isinstance(value, str) and HEX64.match(value) is not None
    if kind is None:
        return value is None
    return isinstance(value, kind) and not isinstance(value, bool)


def need(parent: Any, key: str, kind: Any, where: str) -> Any:
    name = where + key
    if not isinstance(parent, dict) or key not in parent:
        raise invalid("receipt-malformed", "missing key %s" % name)
    value = parent[key]
    if not type_ok(value, kind):
        raise invalid("receipt-malformed", "key %s has the wrong type" % name)
    return value


def check_shape(data: Dict[str, Any]) -> None:
    for key, kind in (("created_utc", str), ("ceiling", dict), ("workload", dict),
                      ("host", dict), ("driver", dict), ("task_driver_sha256", "hex"),
                      ("series", dict), ("variants", dict), ("paired_deltas", dict),
                      ("guest_work", dict), ("separation", dict), ("stops", list),
                      ("stops_statement", str), ("not_measured", list), ("followon", list),
                      ("retained_reports", dict), ("error", _ANY),
                      ("total_elapsed_seconds", "number")):
        need(data, key, kind, "")
    work = data["workload"]
    for key, kind in (("schedule", str), ("press_cycle", int), ("hold_frames", int),
                      ("release_cycle", int), ("last_epoch", int), ("deadline_cycle", int),
                      ("image_sha256", "hex"), ("profile", dict), ("window", str),
                      ("schedule_source", dict), ("witness_crosscheck", dict)):
        need(work, key, kind, "workload.")
    for key in ("performed", "equal"):
        need(work["witness_crosscheck"], key, bool, "workload.witness_crosscheck.")
    need(data["host"], "build_type", (str, type(None)), "host.")
    for key, kind in (("path", str), ("sha256", "hex"), ("target", str), ("override", bool)):
        need(data["driver"], key, kind, "driver.")
    need(data["guest_work"], "equal", bool, "guest_work.")
    for key, kind in (("image_sha256", "hex"), ("events_sha256", "hex"), ("epoch_reached", int),
                      ("final_cycles", int), ("retired_instructions", int),
                      ("frame_sha256", "hex"), ("ram_sha256", "hex")):
        need(data["guest_work"], key, kind, "guest_work.")
    for name, allowed, node in (("", RECEIPT_KEYS, data),
                                ("workload.", WORKLOAD_KEYS, work),
                                ("driver.", DRIVER_KEYS, data["driver"]),
                                ("guest_work.", GUEST_WORK_KEYS, data["guest_work"])):
        for key in sorted(node):
            if key not in allowed:
                raise invalid("receipt-malformed", "unknown key %s%s" % (name, key))
    for group in ("paired_deltas", "separation"):
        for series in SERIES_IDS:
            need(data[group], series, dict, group + ".")
    if not data["stops"] and data["stops_statement"] != STOPS_EMPTY_STATEMENT:
        raise invalid("receipt-malformed", "stops_statement is not the exact empty-stops statement")
    for group, ids in (("not_measured", NOT_MEASURED_IDS), ("followon", FOLLOW_ON_IDS)):
        seen = {}
        for item in data[group]:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                seen[item["id"]] = item
        for item_id in ids:
            if item_id not in seen:
                raise invalid("receipt-malformed", "%s lacks %s" % (group, item_id))
            if group == "followon":
                where = "followon.%s." % item_id
                for key in ("title", "evidence", "promote_when", "defer_because"):
                    need(seen[item_id], key, str, where)
                need(seen[item_id], "started", bool, where)
            else:
                need(seen[item_id], "reason", str, "not_measured.%s." % item_id)
    if not data["retained_reports"]:
        raise invalid("receipt-malformed", "retained_reports is empty")
    for name, entry in data["retained_reports"].items():
        where = "retained_reports.%s." % name
        need(entry, "path", str, where)
        need(entry, "sha256", "hex", where)
        if need(entry, "size", int, where) < 0:
            raise invalid("receipt-malformed", "key %ssize is negative" % where)


def check_ceiling(data: Dict[str, Any]) -> None:
    expected = ceiling_object()
    ceiling = data["ceiling"]
    for key in sorted(set(expected) | set(ceiling)):
        if key not in ceiling or key not in expected or ceiling[key] != expected[key] or \
                type(ceiling[key]) is not type(expected[key]):
            raise invalid("receipt-ceiling-violated", "ceiling.%s differs from the pinned ceiling" % key)
    if data["stops"]:
        raise invalid("receipt-ceiling-violated", "stops is not empty under status measured")
    if data["error"] is not None:
        raise invalid("receipt-ceiling-violated", "error is not null")
    if data["guest_work"]["equal"] is not True:
        raise invalid("receipt-ceiling-violated", "guest_work.equal is not true")
    if data["driver"]["override"] is not False:
        raise invalid("receipt-ceiling-violated", "driver.override is not false")
    if data["host"]["build_type"] != "Release":
        raise invalid("receipt-ceiling-violated", "host.build_type is not Release")
    check = data["workload"]["witness_crosscheck"]
    for key in ("performed", "equal"):
        if check[key] is not True:
            raise invalid("receipt-ceiling-violated",
                          "workload.witness_crosscheck.%s is not true" % key)
    for item in data["followon"]:
        if isinstance(item, dict) and item.get("started") is not False:
            raise invalid("receipt-ceiling-violated",
                          "followon %s is started" % item.get("id"))


def mismatch(field: str, what: str = "differs from the pinned or re-derived value") -> MeasureError:
    return invalid("receipt-workload-mismatch", "%s %s" % (field, what))


def check_workload(data: Dict[str, Any], sched: Dict[str, Any]) -> List[str]:
    """Compare the receipt's workload to the repository; return the expected sample ids."""
    work = data["workload"]
    expected: Dict[str, Any] = {
        "schedule": sched["events"], "press_cycle": sched["press_cycle"],
        "hold_frames": sched["hold_frames"], "release_cycle": sched["release_cycle"],
        "last_epoch": sched["last_epoch"], "deadline_cycle": sched["deadline_cycle"],
        "image_sha256": FIXTURE_SHA256}
    for key, value in expected.items():
        if work[key] != value:
            raise mismatch("workload.%s" % key)
    sources = {ORACLE_RELATIVE: sched["oracle_sha256"], FACTS_RELATIVE: sched["facts_sha256"]}
    for key in sorted(set(sources) | set(work["schedule_source"])):
        if work["schedule_source"].get(key) != sources.get(key):
            raise mismatch("workload.schedule_source.%s" % key)
    guest = data["guest_work"]
    for key, value in (("image_sha256", FIXTURE_SHA256),
                       ("events_sha256", events_digest(sched["events"])),
                       ("epoch_reached", sched["last_epoch"])):
        if guest[key] != value:
            raise mismatch("guest_work.%s" % key)
    check = work["witness_crosscheck"]
    for key in ("events_sha256", "final_cycles", "frame_sha256", "ram_sha256"):
        if check.get(key) != guest[key]:
            raise mismatch("workload.witness_crosscheck.%s" % key,
                           "differs from guest_work.%s" % key)
    ids: List[str] = []
    series = data["series"]
    if set(series) != set(SERIES_IDS):
        raise invalid("receipt-malformed", "series keys are not exactly %s" % ", ".join(SERIES_IDS))
    for sid in SERIES_IDS:
        where = "series.%s." % sid
        entry = series[sid]
        pairs = need(entry, "pairs", int, where)
        if not 1 <= pairs <= 12:
            raise invalid("receipt-malformed", "%spairs is outside 1..12" % where)
        order = abba_order(pairs)
        if need(entry, "order", list, where) != ["".join(pair) for pair in order]:
            raise invalid("receipt-malformed", "%sorder differs from the ABBA order" % where)
        labels = ["%s-pair%d-%s" % (sid, i, slot) for i, slots in enumerate(order)
                  for slot in slots]
        if need(entry, "sample_ids", list, where) != labels:
            raise invalid("receipt-malformed", "%ssample_ids differ from the matched-pair labels"
                          % where)
        ids.extend(labels)
    variants = data["variants"]
    names = {"%s/%s" % (sid, variant) for sid in SERIES_IDS for variant in ("core", sid)}
    if not variants:
        raise invalid("receipt-malformed", "variants is empty")
    if set(variants) != names:
        raise invalid("receipt-malformed", "variants keys are not exactly %s" %
                      ", ".join(sorted(names)))
    for name in sorted(names):
        where = "variants.%s." % name
        entry = variants[name]
        samples = need(entry, "samples", list, where)
        values = need(entry, "elapsed_ns_values", list, where)
        if not samples or len(samples) != len(values) or \
                any(type(v) is not int for v in values):
            raise invalid("receipt-malformed", "%ssamples and elapsed_ns_values are not a "
                          "matching nonempty list" % where)
    return ids


def check_required_rows(data: Dict[str, Any], ids: Sequence[str]) -> None:
    rows = data["retained_reports"]
    wanted = list(FIXED_ROWS) + ["record:" + sample for sample in ids]
    for name in wanted:
        if name not in rows:
            raise invalid("receipt-malformed", "retained_reports lacks %s" % name)
    for name in sorted(rows):
        if name not in wanted:
            raise invalid("receipt-malformed", "retained_reports has unknown row %s" % name)


def check_bound_rows(data: Dict[str, Any], sched: Dict[str, Any],
                     located: Dict[str, Path]) -> None:
    """Bind the retained rows to the receipt and the repository, driver first."""
    rows = data["retained_reports"]
    driver = data["driver"]
    if rows["driver"]["path"] != driver["path"] or rows["driver"]["sha256"] != driver["sha256"]:
        raise invalid("stale-driver", "retained_reports.driver differs from driver.path and "
                      "driver.sha256")
    built = located["driver"]
    if built.is_file() and sha_file(built) != driver["sha256"]:
        raise invalid("stale-driver", "the built driver binary differs from driver.sha256; "
                      "re-measure after a rebuild")
    pins = (("fixture", FIXTURE_RELATIVE, FIXTURE_SHA256),
            ("oracle", ORACLE_RELATIVE, sched["oracle_sha256"]),
            ("facts", FACTS_RELATIVE, sched["facts_sha256"]))
    for name, path, digest in pins:
        if rows[name]["path"] != path:
            raise mismatch("retained_reports.%s.path" % name)
        if rows[name]["sha256"] != digest:
            raise mismatch("retained_reports.%s.sha256" % name)


def check_record_backing(data: Dict[str, Any], sched: Dict[str, Any],
                         located: Dict[str, Path], ids: Sequence[str]) -> None:
    """Every record file that is present must back the receipt numbers for its sample."""
    guest = data["guest_work"]
    by_sample: Dict[str, Tuple[str, int]] = {}
    for name, entry in data["variants"].items():
        for index, sample in enumerate(entry["samples"]):
            by_sample[sample] = (name, entry["elapsed_ns_values"][index])
    for sample in ids:
        path = located["record:" + sample]
        if not path.is_file():
            continue
        where = "record:%s" % sample
        try:
            record = parse_record(path.read_bytes(), sched)
        except MeasureError as exc:
            raise invalid("receipt-record-mismatch", "%s: %s" % (where, exc.detail))
        name, elapsed = by_sample.get(sample, ("", -1))
        expected = {
            "label": sample, "variant": name.split("/")[-1],
            "image_sha256": FIXTURE_SHA256, "events_sha256": guest["events_sha256"],
            "elapsed_ns": elapsed, "final_cycles": guest["final_cycles"],
            "retired_instructions": guest["retired_instructions"],
            "frame_sha256": guest["frame_sha256"], "ram_sha256": guest["ram_sha256"]}
        for key, value in expected.items():
            if record[key] != value:
                raise invalid("receipt-record-mismatch",
                              "%s %s differs from the receipt" % (where, key))
        if not is_clean(record):
            raise invalid("receipt-record-mismatch", "%s is not a clean window-complete record"
                          % where)


def contained_path(root: Path, text: str, name: str) -> Path:
    where = "retained_reports.%s.path" % name
    parts = text.split("/")
    if not text or text.startswith(("/", "~")) or "\\" in text or ":" in parts[0] or \
            any(part in ("", ".", "..") for part in parts):
        raise invalid("receipt-path-escape", "%s is not a repository-relative path" % where)
    if not any(tuple(parts[:len(prefix)]) == prefix and len(parts) > len(prefix)
               for prefix in PERMITTED_ROOTS):
        raise invalid("receipt-path-escape", "%s is outside the permitted roots" % where)
    path = root.joinpath(*parts)
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        raise invalid("receipt-path-escape", "%s resolves outside the repository" % where)
    return path


def validate_receipt(raw: bytes, root: Path, require_files: bool,
                     expect_sha256: Optional[str]) -> Dict[str, Any]:
    """Check a measurement receipt; return a summary or raise MeasureError (stage validate)."""
    try:
        data = strict_json_bytes(raw, RECEIPT_LIMIT, "receipt")
    except BenchError as exc:
        raise invalid("report-malformed", "%s: %s" % (exc.code, exc.detail[-200:]))
    if not isinstance(data, dict):
        raise invalid("receipt-malformed", "receipt is not an object")
    if data.get("schema") != SCHEMA:
        raise invalid("receipt-wrong-schema", "schema is not %s" % SCHEMA)
    status = need(data, "status", str, "")
    if status == "owner-decision":
        raise invalid("receipt-owner-decision-open",
                      "status owner-decision: an owner decision is open")
    if status != "measured":
        raise invalid("receipt-not-passing", "status is %s, not measured" % status)
    check_shape(data)
    digest = hashlib.sha256(raw).hexdigest()
    if expect_sha256 is not None and expect_sha256 != digest:
        raise invalid("receipt-digest-mismatch", "receipt digest differs from the pinned digest")
    check_ceiling(data)
    if data["task_driver_sha256"] != script_sha256():
        raise invalid("stale-driver", "task_driver_sha256 differs from this script")
    sched = derive_schedule(root)
    ids = check_workload(data, sched)
    check_required_rows(data, ids)
    located = {name: contained_path(root, entry["path"], name)
               for name, entry in data["retained_reports"].items()}
    check_bound_rows(data, sched, located)
    absent: List[str] = []
    for name, entry in data["retained_reports"].items():
        path = located[name]
        if not (path.is_file() or path.is_symlink()):
            if require_files:
                raise invalid("retained-report-absent", "retained report %s is absent" % name)
            absent.append(name)
            continue
        if sha_file(path) != entry["sha256"]:
            raise invalid("stale-digest", "retained report %s digest changed" % name)
        if path.stat().st_size != entry["size"]:
            raise invalid("stale-digest", "retained report %s size changed" % name)
    check_record_backing(data, sched, located, ids)
    return {"sha256": digest, "status": status, "absent": absent}


def validate_command(args: argparse.Namespace) -> int:
    if args.kind != VALIDATE_KIND:
        raise invalid("unknown-kind", "kind %s is not supported" % args.kind)
    receipt = Path(args.receipt)
    path = receipt if receipt.is_absolute() else ROOT / receipt
    try:
        raw = read_regular(path, RECEIPT_LIMIT, "receipt")
    except BenchError as exc:
        raise invalid("report-malformed", "receipt %s cannot be read (%s)" %
                      (safe_rel(path), exc.code))
    result = validate_receipt(raw, ROOT, args.require_files, args.expect_sha256)
    absent = result["absent"]
    # A receipt whose retained evidence is not on disk was only checked against itself and the
    # repository. That is a partial outcome with its own exit code, never a plain ok.
    print("phase41-measure: validate %s path=%s sha256=%s kind=%s status=%s "
          "retained-reports-absent=%d%s" % (
              "partial" if absent else "ok", safe_rel(path), result["sha256"], VALIDATE_KIND,
              result["status"], len(absent),
              " absent=" + ",".join(absent) if absent else ""))
    return PARTIAL_EXIT if absent else 0


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise MeasureError("arguments", "arguments-invalid", message)


def bounded_float(low: float, high: float) -> Callable[[str], float]:
    def convert(text: str) -> float:
        try:
            value = float(text)
        except ValueError:
            raise argparse.ArgumentTypeError("not a number")
        if not (low <= value <= high):
            raise argparse.ArgumentTypeError("outside %g..%g" % (low, high))
        return value
    return convert


def bounded_int(low: int, high: int) -> Callable[[str], int]:
    def convert(text: str) -> int:
        try:
            value = int(text, 10)
        except ValueError:
            raise argparse.ArgumentTypeError("not an integer")
        if not (low <= value <= high):
            raise argparse.ArgumentTypeError("outside %d..%d" % (low, high))
        return value
    return convert


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase41_measure.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    measure = sub.add_parser("measure", help="run the local measurement")
    measure.add_argument("--evidence-root", default=DEFAULT_EVIDENCE_ROOT)
    measure.add_argument("--build-dir", default=DEFAULT_BUILD_DIR)
    measure.add_argument("--driver", default=None)
    measure.add_argument("--witness-driver", default=None)
    measure.add_argument("--pairs", type=bounded_int(1, 12), default=6)
    measure.add_argument("--timeout", type=bounded_float(1, 120), default=DEFAULT_TIMEOUT)
    validate = sub.add_parser("validate", help="validate a measurement receipt (private-free)")
    validate.add_argument("--kind", required=True)
    validate.add_argument("--receipt", required=True)
    validate.add_argument("--expect-sha256", default=None)
    validate.add_argument("--require-files", action="store_true")
    control = sub.add_parser("control-stop", help="prove the stop recorder against a real SWI stop")
    control.add_argument("--build-dir", default=DEFAULT_BUILD_DIR)
    control.add_argument("--fixture", default=None)
    control.add_argument("--scratch", default=DEFAULT_CONTROL_SCRATCH)
    control.add_argument("--timeout", type=bounded_float(1, 120), default=DEFAULT_TIMEOUT)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "measure":
            return measure_command(args)
        if args.command == "control-stop":
            return control_stop_command(args)
        if args.command == "validate":
            return validate_command(args)
        raise MeasureError("arguments", "arguments-invalid",
                           "subcommand not available: %s" % (args.command,))
    except MeasureError as exc:
        print("phase41-measure: refused %s: %s: %s" % (exc.stage, exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except BenchError as exc:
        print("phase41-measure: refused bench: %s: %s" % (exc.code, exc.detail[-400:]),
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
