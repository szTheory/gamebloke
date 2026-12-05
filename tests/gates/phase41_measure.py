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
    sha_file, strict_json_bytes,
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
DEFAULT_EVIDENCE_ROOT = "private/phase41-measurement/evidence"
DEFAULT_BUILD_DIR = "build/diagnostics-arm"
FIXTURE_RELATIVE = ("private/phase35-matched-release-baseline/evidence/fixture/"
                    "rkanoid-fast-smoke.bin")
ORACLE_RELATIVE = "tests/gates/rkanoid_witness_oracle.cmake"
FACTS_RELATIVE = "tests/witness/rkanoid-witness-facts.txt"
VARIANTS = ("core", "core-pcm", "core-video-hash")
STOPS_NONE = "no stop met; ended at cycle budget"
PRIVATE_DEPENDENT_COMMANDS = frozenset({"measure"})
PRIVATE_FREE_COMMANDS = frozenset({"validate", "control-stop"})
TIMEOUT_TERMINATION = 1
CYCLE_BUDGET_REASON = 2

RECORD_FIELDS = (
    "schema", "label", "variant", "image_sha256", "events_sha256", "last_epoch",
    "epoch_reached", "deadline_cycle", "stop", "final_cycles",
    "retired_instructions", "frame_sha256", "ram_sha256", "cpu_stopped",
    "cpu_stop_reason", "last_termination", "last_reason", "clock", "start_ns",
    "end_ns", "elapsed_ns", "pcm_bytes", "pcm_sha256", "video_hashes",
)
STRING_FIELDS = ("schema", "label", "variant", "image_sha256", "events_sha256",
                 "stop", "frame_sha256", "ram_sha256", "clock")
INT_FIELDS = ("last_epoch", "epoch_reached", "deadline_cycle", "final_cycles",
              "retired_instructions", "cpu_stopped", "cpu_stop_reason",
              "last_termination", "last_reason", "start_ns", "end_ns",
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


def rel(path: Path) -> str:
    """Repository-root-relative POSIX path; never absolute."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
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
            value["stop"] not in ("window-complete", "guest-stopped") or \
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


def unclean_cause(record: Dict[str, Any]) -> Optional[str]:
    if record["stop"] != "window-complete":
        return "guest stop at epoch %d" % record["epoch_reached"]
    if record["cpu_stopped"] != 0 or record["cpu_stop_reason"] != 0:
        return "cpu stopped (reason %d)" % record["cpu_stop_reason"]
    if record["last_termination"] != TIMEOUT_TERMINATION or \
            record["last_reason"] != CYCLE_BUDGET_REASON:
        return "run ended with termination %d reason %d" % (
            record["last_termination"], record["last_reason"])
    if record["epoch_reached"] != record["last_epoch"]:
        return "epoch reached %d of %d" % (record["epoch_reached"], record["last_epoch"])
    return None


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
        run_bounded(["cmake", "--build", str(build_dir), "--target", DRIVER_TARGET],
                    timeout=BUILD_TIMEOUT, output_limit=8_000_000)
    except BenchError as exc:
        raise MeasureError("build", "driver-missing", "%s: %s" % (exc.code, exc.detail[-400:]))
    return cache


def file_row(path: Path) -> Dict[str, Any]:
    return {"path": rel(path), "sha256": sha_file(path), "size": path.stat().st_size}


def sample_cause(launch: Launch) -> Tuple[str, str]:
    if launch.timed_out:
        return "timeout", "launch exceeded the per-launch timeout"
    if launch.too_large:
        return "malformed-output", "driver-output-malformed: output over the cap"
    if launch.exit_code != 0:
        words = launch.stderr.strip().splitlines()
        word = words[-1][:120] if words else "no stderr"
        return "refusal", "driver exit %d: %s" % (launch.exit_code, word)
    return "", ""


def ceiling_object() -> Dict[str, Any]:
    return {
        "scope": ("patched fast-boot build (sha256 %s), one host, headless, BIOS-none, "
                  "ROM-only, this workload on this host and nothing more" % FIXTURE_SHA256),
        "kind": "characterization",
        "real_time_claim": False, "frontend_claim": False, "audio_claim": False,
        "adapter_claim": False, "hardware_claim": False, "hosted_claim": False,
        "speed_verdict": None,
    }


def run_tracer(root: Path, driver: Path, fixture: Path, sched: Dict[str, Any],
               run_dir: Path, timeout: float) -> Tuple[Dict[str, Any], Optional[str]]:
    sample_id = "core-pcm-pair0-a"
    argv = driver_argv(driver, sched, fixture, FIXTURE_SHA256, "core", sample_id)
    outcome = launch_driver(argv, timeout)
    kind, cause = sample_cause(outcome)
    if outcome.stdout:
        atomic_write_private_file(run_dir / "records" / (sample_id + ".json"),
                                  outcome.stdout, 0o600)
    if kind:
        return {}, "%s: %s" % (sample_id, cause)
    try:
        record = parse_record(outcome.stdout, sched)
    except MeasureError as exc:
        if exc.code == "driver-output-malformed":
            return {}, "%s: driver-output-malformed: %s" % (sample_id, exc.detail)
        raise
    cause_text = unclean_cause(record)
    if cause_text:
        return {}, "%s: %s" % (sample_id, cause_text)
    return record, None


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
    else:
        build_dir = Path(args.build_dir)
        build_dir = build_dir if build_dir.is_absolute() else root / build_dir
        cache = build_driver(build_dir)
        driver = build_dir / DRIVER_TARGET
    if not driver.is_file():
        raise MeasureError("build", "driver-missing", "driver binary is missing")
    if sha_file(fixture) != FIXTURE_SHA256:
        raise MeasureError("fixture", "image-sha-mismatch", rel(fixture))
    run_dir = make_run_dir(evidence_root)
    record, stop = run_tracer(root, driver, fixture, sched, run_dir, args.timeout)
    if stop is not None:
        print("phase41-measure: stopped " + stop, file=sys.stderr)
        return 4
    receipt_path = run_dir / "measurement.json"
    if receipt_path.exists() or receipt_path.is_symlink():
        raise MeasureError("receipt", "receipt-already-exists", rel(receipt_path))
    receipt = {
        "schema": SCHEMA,
        "status": "measured",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ceiling": ceiling_object(),
        "workload": {"schedule": sched["events"], "last_epoch": sched["last_epoch"],
                     "deadline_cycle": sched["deadline_cycle"],
                     "image_sha256": FIXTURE_SHA256},
        "driver": {"path": rel(driver), "sha256": sha_file(driver),
                   "target": DRIVER_TARGET, "override": bool(args.driver)},
        "guest": {k: record[k] for k in ("final_cycles", "retired_instructions",
                                         "frame_sha256", "ram_sha256")},
        "stops": [], "stops_statement": STOPS_NONE, "error": None,
        "total_elapsed_seconds": round(time.monotonic() - started, 3),
    }
    atomic_write_private_file(
        receipt_path, (json.dumps(receipt, indent=2) + "\n").encode("utf-8"), 0o600)
    print("phase41-measure: measured receipt=%s samples=1 unique_guest_work=1" %
          rel(receipt_path))
    return 0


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


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase41_measure.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    measure = sub.add_parser("measure", help="run the local measurement")
    measure.add_argument("--evidence-root", default=DEFAULT_EVIDENCE_ROOT)
    measure.add_argument("--build-dir", default=DEFAULT_BUILD_DIR)
    measure.add_argument("--driver", default=None)
    measure.add_argument("--timeout", type=bounded_float(1, 120), default=DEFAULT_TIMEOUT)
    sub.add_parser("validate", help="validate a receipt (later plan)")
    sub.add_parser("control-stop", help="stop-path control (later plan)")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "measure":
            return measure_command(args)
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
