#!/usr/bin/env python3
"""In-game sampling profile of the Phase 40 workload (Phase 43).

Subcommand capture runs the unmodified Release driver rkanoid_measure in a fresh
process for a window that reaches at least 3.0 s of guest time after the bound
IN_GAME epoch, samples it with macOS sample(1) at 1 ms, parses the report by
regular expression into exclusive (self) sample counts per (symbol, image), and
prints a leaf table. The result is a dated characterization of one workload on
one host and it carries no speed verdict. It is local-only because the fixture
lives in the ignored private/ tree. Phase 41 helpers are imported, never copied.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import platform
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import phase41_measure as measure  # noqa: E402
from phase35_benchmark import (  # noqa: E402
    BenchError, atomic_write_private_file, read_regular, run_bounded, sha_file,
    strict_json_bytes,
)

MeasureError = measure.MeasureError
DEFAULT_EVIDENCE_ROOT = "private/phase43-profile/evidence"
DEFAULT_BUILD_DIR = "build/diagnostics-arm"
DEFAULT_LAST_EPOCH = 190
SAMPLE_TOOL = "/usr/bin/sample"
DWARFDUMP_TOOL = "/usr/bin/dwarfdump"
PS_TOOL = "/bin/ps"
SAMPLE_INTERVAL_MS = 1
MAX_SAMPLE_BYTES = 12000000
# Hang detector, not a performance expectation: the same binary ran 22 to 43 s
# depending on host load.
DEFAULT_TIMEOUT = 180.0
SAMPLER_SLACK_SECONDS = 20.0
DRIVER_IMAGE = "rkanoid_measure"
UNRESOLVED_SYMBOLS = ("<deduplicated_symbol>", "???", "<thread-without-frames>")
TOP_LEAVES_PRINTED = 10
CALL_GRAPH_COLUMN = 4
LAUNCH_TOLERANCE_SECONDS = 1.5
BOUND_EPOCH_NAME = "WITNESS_BOUND_EPOCH"
SCHEMA = "gamebloke.phase43-capture/1"
RECEIPT_NAME = "capture.json"
PRIVATE_DEPENDENT_COMMANDS = frozenset({"capture", "decide", "compare"})
PRIVATE_FREE_COMMANDS = frozenset({"validate-receipt", "validate-decision", "prof03-gate",
                                   "build-variant"})
PARTIAL_EXIT = measure.PARTIAL_EXIT
RECEIPT_LIMIT = measure.RECEIPT_LIMIT
MIN_CAPTURES = 2
PS_ENV = {"LC_ALL": "C", "LANG": "C", "PATH": "/usr/bin:/bin"}
UUID_LINE = re.compile(r"^UUID: ([0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-"
                       r"[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}) \(arm64\)")
WINDOW_TEXT = ("fresh machine state to the last epoch deadline; the sampled window includes "
               "the menu epochs before the in-game state (about 3 percent of the epochs) and "
               "the first tens of milliseconds of launch")

ROW = re.compile(r"^([ +!:|]*)([0-9]+) +(\S.*)$")
IMAGE_PART = re.compile(r"^(.*?)  \(in ([^)]*)\)")
HEADER_LINE = re.compile(r"^([A-Za-z][A-Za-z ]*?):[ \t]+(\S.*)$")
IMAGE_ROW = re.compile(
    r"^\s*0x[0-9a-fA-F]+ - +0x[0-9a-fA-F]+ (\+?)(\S+) \(([^)]*)\) "
    r"<([0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12})>")


def refuse(code: str, detail: str, stage: str = "capture") -> MeasureError:
    return MeasureError(stage, code, detail)


def bad_report(detail: str) -> MeasureError:
    return refuse("malformed-sample-report", detail, "parse")


def bad_counts(detail: str) -> MeasureError:
    return refuse("malformed-sample-counts", detail, "parse")


def parse_sample_report(text: str) -> Dict[str, Any]:
    """Parse a sample(1) report by regular expression only; fail closed on malformed counts.

    Returns header facts (never the Path line or an image path column), the thread count,
    the total samples, the exclusive-count map keyed by (symbol, image), the unresolved
    sample count, the nearest in-driver-image caller counts of each external leaf and the
    main image name and UUID from the Binary Images table."""
    lines = text.splitlines()
    header: Dict[str, str] = {}
    graph_start = -1
    for index, line in enumerate(lines):
        if line.strip() == "Call graph:":
            graph_start = index
            break
        found = HEADER_LINE.match(line)
        if found is not None and found.group(1) not in header:
            header[found.group(1)] = found.group(2).strip()
    if graph_start < 0:
        raise bad_report("no Call graph section")
    nodes: List[Dict[str, Any]] = []
    stack: List[int] = []
    cursor = graph_start + 1
    while cursor < len(lines):
        line = lines[cursor]
        cursor += 1
        if not line.strip():
            break
        found = ROW.match(line)
        if found is None:
            raise bad_report("call graph row does not match")
        column = len(found.group(1))
        if column < CALL_GRAPH_COLUMN or (column - CALL_GRAPH_COLUMN) % 2 != 0:
            raise bad_report("count column is not on a nesting level")
        level = (column - CALL_GRAPH_COLUMN) // 2
        count = int(found.group(2))
        rest = found.group(3)
        if level > len(stack):
            raise bad_report("nesting level skipped")
        del stack[level:]
        if level == 0:
            if not rest.startswith("Thread_"):
                raise bad_report("top-level row is not a thread")
            symbol, image = "Thread", ""
        else:
            part = IMAGE_PART.match(rest)
            if part is not None:
                symbol, image = part.group(1).strip(), part.group(2).strip()
            elif rest.startswith("???"):
                symbol, image = "???", "?"
            else:
                raise bad_report("row has no image part")
            if not symbol:
                raise bad_report("row has no symbol")
        parent = stack[level - 1] if level > 0 else -1
        nodes.append({"count": count, "symbol": symbol, "image": image, "parent": parent,
                      "level": level, "children": 0})
        if parent >= 0:
            nodes[parent]["children"] += count
        stack.append(len(nodes) - 1)
    else:
        raise bad_report("call graph is not terminated")
    if not nodes:
        raise bad_report("call graph is empty")
    exclusive: Dict[Tuple[str, str], int] = {}
    callers: Dict[Tuple[str, str], Dict[str, int]] = {}
    thread_totals = 0
    thread_count = 0
    exclusive_sum = 0
    for index, node in enumerate(nodes):
        own = node["count"] - node["children"]
        if own < 0:
            raise bad_counts("child counts exceed the parent count")
        if node["level"] == 0:
            thread_count += 1
            thread_totals += node["count"]
        exclusive_sum += own
        if own == 0:
            continue
        if node["level"] == 0:
            key = ("<thread-without-frames>", "-")
        else:
            key = (node["symbol"], node["image"])
        exclusive[key] = exclusive.get(key, 0) + own
        if key[1] != DRIVER_IMAGE and node["level"] > 0:
            walk = node["parent"]
            while walk >= 0 and nodes[walk]["image"] != DRIVER_IMAGE:
                walk = nodes[walk]["parent"]
            name = nodes[walk]["symbol"] if walk >= 0 else "<none>"
            table = callers.setdefault(key, {})
            table[name] = table.get(name, 0) + own
    if exclusive_sum != thread_totals:
        raise bad_counts("exclusive counts do not sum to the thread total")
    unresolved = sum(count for (symbol, _image), count in exclusive.items()
                     if symbol in UNRESOLVED_SYMBOLS)
    resolved = [count for (symbol, _image), count in exclusive.items()
                if symbol not in UNRESOLVED_SYMBOLS]
    if unresolved and (not resolved or unresolved >= max(resolved)):
        raise refuse("unresolved-symbols", "unresolved samples are at least as large as "
                     "the leading leaf", "parse")
    main_image: Optional[Tuple[str, str]] = None
    for line in lines[cursor:]:
        row = IMAGE_ROW.match(line)
        if row is not None and row.group(1) == "+":
            main_image = (row.group(2), row.group(4).upper())
            break
    return {
        "header": {key: header.get(key, "") for key in
                   ("Process", "Identifier", "Code Type", "Platform", "Launch Time")},
        "thread_count": thread_count, "total_samples": thread_totals,
        "exclusive": exclusive, "unresolved_samples": unresolved, "callers": callers,
        "main_image": main_image,
    }


def leaf_table(parsed: Dict[str, Any]) -> List[Tuple[str, str, int]]:
    rows = [(symbol, image, count) for (symbol, image), count in parsed["exclusive"].items()]
    rows.sort(key=lambda row: (-row[2], row[0], row[1]))
    return rows


def read_bound_epoch(root: Path) -> int:
    try:
        text = (root / measure.ORACLE_RELATIVE).read_text(encoding="utf-8", errors="replace")
    except OSError:
        raise MeasureError("schedule", "schedule-constant-missing", BOUND_EPOCH_NAME)
    found = re.search(r"^set\(" + BOUND_EPOCH_NAME + r"[ \t]+(\S+?)\)[ \t]*$", text, re.M)
    if found is None or measure.NUMBER.match(found.group(1)) is None:
        raise MeasureError("schedule", "schedule-constant-missing", BOUND_EPOCH_NAME)
    return measure.parse_number(found.group(1))


def long_schedule(root: Path, last_epoch: int) -> Dict[str, Any]:
    sched = dict(measure.derive_schedule(root))
    sched["last_epoch"] = last_epoch
    sched["deadline_cycle"] = last_epoch * sched["frame_cycles"] + sched["sample_offset"]
    sched["bound_epoch"] = read_bound_epoch(root)
    return sched


def meets_three_seconds(sched: Dict[str, Any], final_cycles: int) -> bool:
    need = sched["bound_epoch"] * sched["frame_cycles"] + 3 * measure.REALTIME_CYCLES_PER_SECOND
    return final_cycles >= need


def run_sampler(argv: Sequence[str], timeout: float) -> int:
    """Run the sampler to completion; the single seam for the sampler process."""
    try:
        code, _out, _err, _elapsed = run_bounded(list(argv), timeout=timeout, check=False)
    except BenchError as exc:
        if exc.code == "process-timeout":
            raise refuse("capture-timeout", "the sampler exceeded its time bound")
        raise refuse("sampler-failed", exc.code)
    return code


def tool_text(argv: Sequence[str], code: str) -> str:
    try:
        status, out, _err, _elapsed = run_bounded(list(argv), timeout=20.0, check=False,
                                                  env=dict(PS_ENV))
    except BenchError as exc:
        raise refuse(code, exc.code)
    if status != 0:
        raise refuse(code, "%s exit %d" % (os.path.basename(argv[0]), status))
    return out.decode("utf-8", "replace").strip()


def process_identity(pid: int) -> Tuple[str, str]:
    """Command text and start time text of a pid (the seam for the process table)."""
    command = tool_text([PS_TOOL, "-ww", "-o", "command=", "-p", str(pid)],
                        "pid-identity-mismatch")
    started = tool_text([PS_TOOL, "-o", "lstart=", "-p", str(pid)], "pid-identity-mismatch")
    return command, started


def mach_uuid(path: Path) -> str:
    """Upper-case Mach-O UUID of a binary (the seam for dwarfdump)."""
    try:
        status, out, _err, _elapsed = run_bounded([DWARFDUMP_TOOL, "--uuid", str(path)],
                                                  timeout=30.0, check=False)
    except BenchError as exc:
        raise refuse("uuid-mismatch", exc.code)
    first = out.decode("utf-8", "replace").splitlines()[:1]
    found = UUID_LINE.match(first[0]) if first else None
    if status != 0 or found is None:
        raise refuse("uuid-mismatch", "no Mach-O UUID for the driver")
    return found.group(1).upper()


def kill_group(child: "subprocess.Popen[bytes]") -> None:
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        child.wait(timeout=10)
    except subprocess.TimeoutExpired:
        pass
    for pipe in (child.stdout, child.stderr):
        if pipe is not None:
            pipe.close()


def spawn_driver(argv: Sequence[str], root: Path) -> "subprocess.Popen[bytes]":
    try:
        return subprocess.Popen(list(argv), cwd=str(root), stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                start_new_session=True)
    except OSError as exc:
        raise MeasureError("launch", "driver-missing", exc.__class__.__name__)


def bind_capture(sched: Dict[str, Any], capture: Dict[str, Any], identity: Tuple[str, str],
                 driver_uuid: str) -> None:
    """Bind one capture to what was launched; each mismatch has its own stable code."""
    parsed, record = capture["parsed"], capture["record"]
    argv = capture["argv"]
    command, started = identity
    if command != " ".join(argv):
        raise refuse("pid-identity-mismatch", "the pid command text differs from the argv",
                     "bind")
    header = parsed["header"]
    expected = {"Process": "%s [%d]" % (DRIVER_IMAGE, capture["pid"]),
                "Identifier": DRIVER_IMAGE, "Code Type": "ARM64", "Platform": "macOS"}
    for key, value in expected.items():
        if header.get(key) != value:
            raise refuse("sample-identity-mismatch", "report %s differs" % key, "bind")
    try:
        launched = datetime.datetime.strptime(header.get("Launch Time", ""),
                                              "%Y-%m-%d %H:%M:%S.%f %z")
        local = launched.astimezone().replace(tzinfo=None)
        process_start = datetime.datetime.strptime(started, "%a %b %d %H:%M:%S %Y")
    except ValueError:
        raise refuse("sample-identity-mismatch", "launch time is not readable", "bind")
    if abs((local - process_start).total_seconds()) > LAUNCH_TOLERANCE_SECONDS:
        raise refuse("sample-identity-mismatch", "report launch time differs from the process "
                     "start", "bind")
    main = parsed["main_image"]
    if main is None or main[0] != DRIVER_IMAGE or main[1] != driver_uuid:
        raise refuse("uuid-mismatch", "the report main image UUID differs from the driver",
                     "bind")
    if record["image_sha256"] != measure.FIXTURE_SHA256 or \
            record["events_sha256"] != measure.events_digest(sched["events"]):
        raise refuse("guest-output-mismatch", "driver record identity differs from the pinned "
                     "image or events", "bind")
    capture["start_identity"] = started


def capture_one(root: Path, *, driver: Path, fixture: Path, sched: Dict[str, Any],
                run_dir: Path, index: int, timeout: float,
                driver_uuid: Optional[str] = None) -> Dict[str, Any]:
    label = "capture-%02d" % index
    argv = measure.driver_argv(driver, sched, fixture, measure.FIXTURE_SHA256, "core", label)
    report_path = run_dir / "records" / (label + ".sample.txt")
    child = spawn_driver(argv, root)
    try:
        identity = process_identity(child.pid)
        sampler = [SAMPLE_TOOL, str(child.pid), str(int(math.ceil(timeout))),
                   str(SAMPLE_INTERVAL_MS), "-fullPaths", "-file", str(report_path)]
        sampler_code = run_sampler(sampler, timeout + SAMPLER_SLACK_SECONDS)
        try:
            out, err = child.communicate(timeout=SAMPLER_SLACK_SECONDS)
        except subprocess.TimeoutExpired:
            raise refuse("capture-timeout", "the driver did not exit within its time bound")
    except MeasureError:
        kill_group(child)
        raise
    exit_code = child.returncode
    raw_record = out
    if raw_record:
        atomic_write_private_file(run_dir / "records" / (label + ".json"), raw_record, 0o600)
    record, stop = measure.classify_sample(
        label, measure.Launch(exit_code, out, err.decode("utf-8", "replace"), False, False),
        sched)
    if stop is not None:
        raise refuse("capture-not-clean", "%s: %s" % (stop["kind"], stop["cause"]))
    assert record is not None
    if sampler_code != 0:
        raise refuse("sampler-failed", "sampler exit %d" % sampler_code)
    try:
        info = report_path.lstat()
    except OSError:
        raise refuse("sample-report-absent", label)
    if info.st_size == 0:
        raise refuse("sample-report-absent", label + " is empty")
    if info.st_size > MAX_SAMPLE_BYTES:
        raise refuse("sample-report-too-large", label)
    os.chmod(str(report_path), 0o600)
    raw_report = report_path.read_bytes()
    parsed = parse_sample_report(raw_report.decode("utf-8", "replace"))
    record["sample_id"] = label
    capture = {"label": label, "record": record, "parsed": parsed, "report_path": report_path,
               "record_path": run_dir / "records" / (label + ".json"),
               "pid": child.pid, "argv": argv, "raw_report_sha256": None}
    if driver_uuid is not None:
        bind_capture(sched, capture, identity, driver_uuid)
    return capture


def print_capture(index: int, sched: Dict[str, Any], capture: Dict[str, Any]) -> None:
    record, parsed = capture["record"], capture["parsed"]
    print("phase43-profile: capture %d label=%s epoch_reached=%d final_cycles=%d "
          "retired_instructions=%d meets_three_seconds=%d total_samples=%d "
          "unresolved_samples=%d" % (
              index, capture["label"], record["epoch_reached"], record["final_cycles"],
              record["retired_instructions"],
              1 if meets_three_seconds(sched, record["final_cycles"]) else 0,
              parsed["total_samples"], parsed["unresolved_samples"]))
    for rank, (symbol, image, count) in enumerate(leaf_table(parsed)[:TOP_LEAVES_PRINTED], 1):
        print("phase43-profile: leaf %d count=%d total=%d symbol=%s image=%s" % (
            rank, count, parsed["total_samples"], "_".join(symbol.split()),
            "_".join(image.split())))


def build_release_driver(build_dir: Path) -> Dict[str, str]:
    if not build_dir.is_dir():
        raise MeasureError("build", "driver-missing", "build directory is missing")
    cache = measure.read_cache(build_dir)
    if cache.get("CMAKE_BUILD_TYPE") != "Release":
        raise MeasureError("build", "build-not-release",
                           "CMAKE_BUILD_TYPE is %r" % cache.get("CMAKE_BUILD_TYPE"))
    try:
        run_bounded(["cmake", "--build", str(build_dir), "--target", measure.DRIVER_TARGET],
                    timeout=measure.BUILD_TIMEOUT, output_limit=8_000_000)
    except BenchError as exc:
        raise MeasureError("build", "driver-missing", "%s: %s" % (exc.code, exc.detail[-400:]))
    return cache


def ceiling_object() -> Dict[str, Any]:
    return {
        "scope": ("patched fast-boot image (sha256 %s), one host, headless, BIOS-none, "
                  "ROM-only, this sampled in-game workload on this host and nothing more"
                  % measure.FIXTURE_SHA256),
        "kind": "characterization-profile",
        "real_time_claim": False, "frontend_claim": False, "audio_claim": False,
        "adapter_claim": False, "hardware_claim": False, "hosted_claim": False,
        "speed_verdict": None,
    }


def retain_driver(run_dir: Path, built: Path) -> Path:
    """Copy the driver into the run directory; the copy is the binary that is profiled."""
    folder = run_dir / "driver"
    measure.mkdir_private(folder)
    copy = folder / measure.DRIVER_TARGET
    if copy.exists() or copy.is_symlink():
        raise refuse("receipt-already-exists", "retained driver already exists")
    shutil.copyfile(str(built), str(copy))
    os.chmod(str(copy), 0o700)
    info = copy.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise refuse("evidence-root-unsafe", "retained driver is not a regular file")
    return copy


def capture_entry(capture: Dict[str, Any]) -> Dict[str, Any]:
    parsed = capture["parsed"]
    external = []
    for (symbol, image), callers in sorted(parsed["callers"].items()):
        external.append({
            "symbol": symbol, "image": image,
            "callers": [{"caller": name, "count": count} for name, count in
                        sorted(callers.items(), key=lambda item: (-item[1], item[0]))]})
    return {
        "label": capture["label"],
        "sample_report_sha256": sha_file(capture["report_path"]),
        "sample_report_size": capture["report_path"].stat().st_size,
        "driver_record_sha256": sha_file(capture["record_path"]),
        "total_samples": parsed["total_samples"],
        "unresolved_samples": parsed["unresolved_samples"],
        "thread_count": parsed["thread_count"],
        "start_identity_checked": True,
        "leaves": [{"symbol": symbol, "image": image, "count": count}
                   for symbol, image, count in leaf_table(parsed)],
        "external_leaf_callers": external,
    }


def build_receipt(root: Path, sched: Dict[str, Any], guest: Dict[str, Any], driver: Path,
                  built: Path, fixture: Path, run_dir: Path, driver_sha: str, driver_uuid: str,
                  captures: Sequence[Dict[str, Any]], driver_override: bool,
                  cache: Dict[str, str], load_average: float) -> Dict[str, Any]:
    retained: Dict[str, Any] = {
        "driver": measure.file_row(driver, root), "fixture": measure.file_row(fixture, root),
        "oracle": measure.file_row(root / measure.ORACLE_RELATIVE, root),
        "facts": measure.file_row(root / measure.FACTS_RELATIVE, root),
    }
    for capture in captures:
        retained["sample:" + capture["label"]] = measure.file_row(capture["report_path"], root)
        retained["record:" + capture["label"]] = measure.file_row(capture["record_path"], root)
    return {
        "schema": SCHEMA,
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "ceiling": ceiling_object(),
        "workload": {
            "schedule": sched["events"], "events_sha256": measure.events_digest(sched["events"]),
            "last_epoch": sched["last_epoch"], "deadline_cycle": sched["deadline_cycle"],
            "bound_epoch": sched["bound_epoch"], "window": WINDOW_TEXT,
            "meets_three_seconds": meets_three_seconds(sched, guest["final_cycles"]),
            "image_sha256": measure.FIXTURE_SHA256,
            "oracle_sha256": sched["oracle_sha256"], "facts_sha256": sched["facts_sha256"],
        },
        "host": {"system": platform.system(), "machine": platform.machine(),
                 "load_average_1m": round(load_average, 2),
                 "build_type": cache.get("CMAKE_BUILD_TYPE"),
                 "c_flags_release": cache.get("CMAKE_C_FLAGS_RELEASE")},
        "driver": {"sha256": driver_sha, "macho_uuid": driver_uuid,
                   "path": measure.rel(driver, root), "override": driver_override},
        "guest_work": guest,
        "capture_count": len(captures),
        "captures": [capture_entry(capture) for capture in captures],
        "retained_reports": retained,
    }


def run_capture(root: Path, *, evidence_root: Path, build_dir: Path,
                driver_override: Optional[Path], captures: int, last_epoch: int,
                timeout: float) -> int:
    measure.require_private_evidence(root)
    if driver_override is not None:
        built = driver_override if driver_override.is_absolute() else root / driver_override
        cache: Dict[str, str] = {}
    else:
        build_dir = build_dir if build_dir.is_absolute() else root / build_dir
        cache = build_release_driver(build_dir)
        built = build_dir / measure.DRIVER_TARGET
    if not built.is_file():
        raise MeasureError("build", "driver-missing", "driver binary is missing")
    fixture = root / measure.FIXTURE_RELATIVE
    if sha_file(fixture) != measure.FIXTURE_SHA256:
        raise MeasureError("fixture", "image-sha-mismatch", measure.rel(fixture, root))
    sched = long_schedule(root, last_epoch)
    measure.preflight_paths(root, built, fixture, None)
    load_average = os.getloadavg()[0]
    run_dir = measure.make_run_dir(evidence_root)
    driver = retain_driver(run_dir, built)
    driver_sha = sha_file(driver)
    driver_uuid = mach_uuid(driver)
    results: List[Dict[str, Any]] = []
    for index in range(1, captures + 1):
        capture = capture_one(root, driver=driver, fixture=fixture, sched=sched,
                              run_dir=run_dir, index=index, timeout=timeout,
                              driver_uuid=driver_uuid)
        print_capture(index, sched, capture)
        results.append(capture)
    if sha_file(driver) != driver_sha:
        raise refuse("profile-binary-changed", "the retained driver digest changed during the run")
    guest = measure.check_guest_work_equal(
        [capture["record"] for capture in results], measure.FIXTURE_SHA256,
        measure.events_digest(sched["events"]))
    receipt_path = run_dir / RECEIPT_NAME
    measure.write_receipt(receipt_path, build_receipt(
        root, sched, guest, driver, built, fixture, run_dir, driver_sha, driver_uuid, results,
        driver_override is not None, cache, load_average))
    print("phase43-profile: capture ok receipt=%s captures=%d" % (
        measure.rel(receipt_path, root), len(results)))
    return 0


RECEIPT_KEYS = frozenset((
    "schema", "created_utc", "ceiling", "workload", "host", "driver", "guest_work",
    "capture_count", "captures", "retained_reports"))
WORKLOAD_KEYS = frozenset((
    "schedule", "events_sha256", "last_epoch", "deadline_cycle", "bound_epoch", "window",
    "meets_three_seconds", "image_sha256", "oracle_sha256", "facts_sha256"))
HOST_KEYS = frozenset(("system", "machine", "load_average_1m", "build_type", "c_flags_release"))
DRIVER_KEYS = frozenset(("sha256", "macho_uuid", "path", "override"))
CAPTURE_KEYS = frozenset((
    "label", "sample_report_sha256", "sample_report_size", "driver_record_sha256",
    "total_samples", "unresolved_samples", "thread_count", "start_identity_checked",
    "leaves", "external_leaf_callers"))
LEAF_KEYS = frozenset(("symbol", "image", "count"))
EXTERNAL_KEYS = frozenset(("symbol", "image", "callers"))
CALLER_KEYS = frozenset(("caller", "count"))
ROW_KEYS = frozenset(("path", "sha256", "size"))
FIXED_ROWS = ("driver", "fixture", "oracle", "facts")
EVIDENCE_ROOTS = ("private", "build")
UUID_TEXT = re.compile(r"^[0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12}$")


def exact_keys(node: Any, allowed: frozenset, where: str) -> None:
    if not isinstance(node, dict):
        raise measure.invalid("receipt-malformed", "%s is not an object" % (where or "receipt"))
    for key in sorted(node):
        if key not in allowed:
            raise measure.invalid("receipt-malformed", "unknown key %s%s" % (where, key))
    for key in sorted(allowed):
        if key not in node:
            raise measure.invalid("receipt-malformed", "missing key %s%s" % (where, key))


def typed(parent: Dict[str, Any], key: str, kind: Any, where: str) -> Any:
    return measure.need(parent, key, kind, where)


def check_shape(data: Dict[str, Any]) -> None:
    exact_keys(data, RECEIPT_KEYS, "")
    for key, kind in (("created_utc", str), ("ceiling", dict), ("workload", dict),
                      ("host", dict), ("driver", dict), ("guest_work", dict),
                      ("capture_count", int), ("captures", list), ("retained_reports", dict)):
        typed(data, key, kind, "")
    work, host, driver, guest = (data[name] for name in ("workload", "host", "driver",
                                                          "guest_work"))
    exact_keys(work, WORKLOAD_KEYS, "workload.")
    exact_keys(host, HOST_KEYS, "host.")
    exact_keys(driver, DRIVER_KEYS, "driver.")
    exact_keys(guest, measure.GUEST_WORK_KEYS, "guest_work.")
    for key, kind in (("schedule", str), ("events_sha256", "hex"), ("last_epoch", int),
                      ("deadline_cycle", int), ("bound_epoch", int), ("window", str),
                      ("meets_three_seconds", bool), ("image_sha256", "hex"),
                      ("oracle_sha256", "hex"), ("facts_sha256", "hex")):
        typed(work, key, kind, "workload.")
    for key, kind in (("system", str), ("machine", str), ("load_average_1m", "number"),
                      ("build_type", (str, type(None))),
                      ("c_flags_release", (str, type(None)))):
        typed(host, key, kind, "host.")
    for key, kind in (("sha256", "hex"), ("macho_uuid", str), ("path", str),
                      ("override", bool)):
        typed(driver, key, kind, "driver.")
    if UUID_TEXT.match(driver["macho_uuid"]) is None:
        raise measure.invalid("receipt-malformed", "driver.macho_uuid is not an upper-case UUID")
    typed(guest, "equal", bool, "guest_work.")
    for key, kind in (("image_sha256", "hex"), ("events_sha256", "hex"), ("epoch_reached", int),
                      ("final_cycles", int), ("retired_instructions", int),
                      ("frame_sha256", "hex"), ("ram_sha256", "hex")):
        typed(guest, key, kind, "guest_work.")
    if not 1 <= work["last_epoch"] <= 255:
        raise measure.invalid("receipt-malformed", "workload.last_epoch is outside 1..255")
    rows = data["retained_reports"]
    if not rows:
        raise measure.invalid("receipt-malformed", "retained_reports is empty")
    for name, entry in rows.items():
        where = "retained_reports.%s." % name
        exact_keys(entry, ROW_KEYS, where)
        typed(entry, "path", str, where)
        typed(entry, "sha256", "hex", where)
        if typed(entry, "size", int, where) < 0:
            raise measure.invalid("receipt-malformed", "key %ssize is negative" % where)


def check_ceiling(data: Dict[str, Any]) -> None:
    expected = ceiling_object()
    ceiling = data["ceiling"]
    for key in sorted(set(expected) | set(ceiling)):
        if key not in ceiling or key not in expected or ceiling[key] != expected[key] or \
                type(ceiling[key]) is not type(expected[key]):
            raise measure.invalid("receipt-ceiling-violated",
                                  "ceiling.%s differs from the pinned ceiling" % key)
    if data["guest_work"]["equal"] is not True:
        raise measure.invalid("receipt-ceiling-violated", "guest_work.equal is not true")
    if data["driver"]["override"] is False and data["host"]["build_type"] != "Release":
        raise measure.invalid("receipt-ceiling-violated", "host.build_type is not Release")


def check_workload(data: Dict[str, Any], sched: Dict[str, Any]) -> None:
    work, guest = data["workload"], data["guest_work"]
    expected: Dict[str, Any] = {
        "schedule": sched["events"], "events_sha256": measure.events_digest(sched["events"]),
        "last_epoch": sched["last_epoch"], "deadline_cycle": sched["deadline_cycle"],
        "bound_epoch": sched["bound_epoch"], "window": WINDOW_TEXT,
        "image_sha256": measure.FIXTURE_SHA256, "oracle_sha256": sched["oracle_sha256"],
        "facts_sha256": sched["facts_sha256"]}
    for key, value in expected.items():
        if work[key] != value:
            raise measure.mismatch("workload.%s" % key)
    for key, value in (("image_sha256", measure.FIXTURE_SHA256),
                       ("events_sha256", expected["events_sha256"]),
                       ("epoch_reached", sched["last_epoch"])):
        if guest[key] != value:
            raise measure.mismatch("guest_work.%s" % key)
    if work["meets_three_seconds"] is not True:
        raise measure.invalid("window-too-short", "the capture window is shorter than 3.0 s of "
                              "guest time after the bound IN_GAME epoch")
    if not meets_three_seconds(sched, guest["final_cycles"]):
        raise measure.mismatch("workload.meets_three_seconds",
                               "is not backed by guest_work.final_cycles")


def check_leaf_list(label: str, entry: Dict[str, Any]) -> None:
    where = "captures.%s." % label
    counts: Dict[Tuple[str, str], int] = {}
    if not entry["leaves"]:
        raise measure.invalid("receipt-malformed", "%sleaves is empty" % where)
    for leaf in entry["leaves"]:
        exact_keys(leaf, LEAF_KEYS, where + "leaves.")
        symbol = typed(leaf, "symbol", str, where + "leaves.")
        image = typed(leaf, "image", str, where + "leaves.")
        count = typed(leaf, "count", int, where + "leaves.")
        if count <= 0 or (symbol, image) in counts:
            raise measure.invalid("receipt-malformed", "%sleaves has a bad or repeated row" % where)
        counts[(symbol, image)] = count
    if sum(counts.values()) != entry["total_samples"]:
        raise measure.invalid("receipt-leaf-sum-mismatch",
                              "%sleaf counts do not sum to total_samples" % label)
    unresolved = sum(count for (symbol, _i), count in counts.items()
                     if symbol in UNRESOLVED_SYMBOLS)
    if unresolved != entry["unresolved_samples"]:
        raise measure.invalid("receipt-leaf-sum-mismatch",
                              "%sunresolved leaf counts differ from unresolved_samples" % label)
    resolved = [count for (symbol, _i), count in counts.items()
                if symbol not in UNRESOLVED_SYMBOLS]
    if unresolved and (not resolved or unresolved >= max(resolved)):
        raise measure.invalid("unresolved-symbols", "%sunresolved samples are at least as "
                              "large as the leading leaf" % label)
    for external in entry["external_leaf_callers"]:
        exact_keys(external, EXTERNAL_KEYS, where + "external_leaf_callers.")
        key = (typed(external, "symbol", str, where), typed(external, "image", str, where))
        callers = typed(external, "callers", list, where)
        total = 0
        for caller in callers:
            exact_keys(caller, CALLER_KEYS, where + "callers.")
            typed(caller, "caller", str, where)
            total += typed(caller, "count", int, where)
        if key not in counts or key[1] == DRIVER_IMAGE or total != counts[key]:
            raise measure.invalid("receipt-leaf-sum-mismatch",
                                  "%sexternal leaf callers do not sum to the leaf" % label)


def check_captures(data: Dict[str, Any]) -> List[str]:
    captures = data["captures"]
    if data["capture_count"] != len(captures):
        raise measure.invalid("receipt-malformed", "capture_count differs from captures")
    if len(captures) < MIN_CAPTURES:
        raise measure.invalid("receipt-captures-too-few",
                              "%d captures, at least %d are required" % (len(captures),
                                                                         MIN_CAPTURES))
    labels: List[str] = []
    for index, entry in enumerate(captures, 1):
        exact_keys(entry, CAPTURE_KEYS, "captures[%d]." % index)
        label = typed(entry, "label", str, "captures.")
        if label != "capture-%02d" % index:
            raise measure.invalid("receipt-malformed", "capture labels are not sequential")
        for key, kind in (("sample_report_sha256", "hex"), ("sample_report_size", int),
                          ("driver_record_sha256", "hex"), ("total_samples", int),
                          ("unresolved_samples", int), ("thread_count", int),
                          ("start_identity_checked", bool), ("leaves", list),
                          ("external_leaf_callers", list)):
            typed(entry, key, kind, "captures.%s." % label)
        if entry["start_identity_checked"] is not True or entry["total_samples"] <= 0 or \
                entry["thread_count"] < 1 or entry["unresolved_samples"] < 0 or \
                entry["sample_report_size"] < 0:
            raise measure.invalid("receipt-malformed", "captures.%s has a bad count or an "
                                  "unchecked start identity" % label)
        check_leaf_list(label, entry)
        labels.append(label)
    return labels


def evidence_path(root: Path, name: str, text: str) -> Path:
    path = measure.contained_path(root, text, name)
    first = text.split("/")[0]
    if name not in ("oracle", "facts") and first not in EVIDENCE_ROOTS:
        raise measure.invalid("receipt-path-escape", "retained_reports.%s.path is outside "
                              "private/ and build/" % name)
    return path


def check_rows(data: Dict[str, Any], sched: Dict[str, Any], labels: Sequence[str],
               root: Path) -> Dict[str, Path]:
    rows = data["retained_reports"]
    wanted = list(FIXED_ROWS)
    for label in labels:
        wanted += ["sample:" + label, "record:" + label]
    for name in wanted:
        if name not in rows:
            raise measure.invalid("receipt-malformed", "retained_reports lacks %s" % name)
    for name in sorted(rows):
        if name not in wanted:
            raise measure.invalid("receipt-malformed", "retained_reports has unknown row %s"
                                  % name)
    located = {name: evidence_path(root, name, rows[name]["path"]) for name in wanted}
    driver = data["driver"]
    if rows["driver"]["path"] != driver["path"] or rows["driver"]["sha256"] != driver["sha256"]:
        raise measure.invalid("stale-driver", "retained_reports.driver differs from "
                              "driver.path and driver.sha256")
    for name, path, digest in (("fixture", measure.FIXTURE_RELATIVE, measure.FIXTURE_SHA256),
                               ("oracle", measure.ORACLE_RELATIVE, sched["oracle_sha256"]),
                               ("facts", measure.FACTS_RELATIVE, sched["facts_sha256"])):
        if rows[name]["path"] != path:
            raise measure.mismatch("retained_reports.%s.path" % name)
        if rows[name]["sha256"] != digest:
            raise measure.mismatch("retained_reports.%s.sha256" % name)
    for entry in data["captures"]:
        label = entry["label"]
        sample, record = rows["sample:" + label], rows["record:" + label]
        if sample["sha256"] != entry["sample_report_sha256"] or \
                sample["size"] != entry["sample_report_size"] or \
                record["sha256"] != entry["driver_record_sha256"]:
            raise measure.invalid("receipt-record-mismatch",
                                  "%s retained rows differ from the capture entry" % label)
    return located


def check_backing(data: Dict[str, Any], sched: Dict[str, Any], located: Dict[str, Path]) -> None:
    """Every retained record and sample report that is present must back the receipt."""
    guest = data["guest_work"]
    for entry in data["captures"]:
        label = entry["label"]
        record_path, report_path = located["record:" + label], located["sample:" + label]
        if record_path.is_file():
            try:
                record = measure.parse_record(record_path.read_bytes(), sched)
            except MeasureError as exc:
                raise measure.invalid("receipt-record-mismatch", "%s: %s" % (label, exc.detail))
            expected = {
                "label": label, "image_sha256": measure.FIXTURE_SHA256,
                "events_sha256": guest["events_sha256"], "epoch_reached": guest["epoch_reached"],
                "final_cycles": guest["final_cycles"],
                "retired_instructions": guest["retired_instructions"],
                "frame_sha256": guest["frame_sha256"], "ram_sha256": guest["ram_sha256"]}
            for key, value in expected.items():
                if record[key] != value:
                    raise measure.invalid("receipt-record-mismatch",
                                          "%s %s differs from guest_work" % (label, key))
            if not measure.is_clean(record):
                raise measure.invalid("receipt-record-mismatch",
                                      "%s is not a clean window-complete record" % label)
        if report_path.is_file():
            try:
                parsed = parse_sample_report(report_path.read_text(encoding="utf-8",
                                                                   errors="replace"))
            except MeasureError as exc:
                raise measure.invalid("receipt-record-mismatch", "%s: %s" % (label, exc.code))
            leaves = {(leaf["symbol"], leaf["image"]): leaf["count"] for leaf in entry["leaves"]}
            if parsed["total_samples"] != entry["total_samples"] or \
                    parsed["unresolved_samples"] != entry["unresolved_samples"] or \
                    parsed["thread_count"] != entry["thread_count"] or \
                    parsed["exclusive"] != leaves:
                raise measure.invalid("receipt-record-mismatch",
                                      "%s sample report differs from the receipt" % label)


def validate_receipt(raw: bytes, root: Path, require_files: bool) -> Dict[str, Any]:
    """Check a capture receipt without private evidence; return a summary or refuse."""
    try:
        data = strict_json_bytes(raw, RECEIPT_LIMIT, "receipt")
    except BenchError as exc:
        raise measure.invalid("report-malformed", "%s: %s" % (exc.code, exc.detail[-200:]))
    if not isinstance(data, dict):
        raise measure.invalid("receipt-malformed", "receipt is not an object")
    if data.get("schema") != SCHEMA:
        raise measure.invalid("receipt-wrong-schema", "schema is not %s" % SCHEMA)
    check_shape(data)
    check_ceiling(data)
    sched = long_schedule(root, data["workload"]["last_epoch"])
    check_workload(data, sched)
    labels = check_captures(data)
    located = check_rows(data, sched, labels, root)
    absent: List[str] = []
    for name, entry in data["retained_reports"].items():
        path = located[name]
        if path.is_symlink():
            raise measure.invalid("receipt-path-escape", "retained report %s is a symlink" % name)
        if not path.is_file():
            if require_files:
                raise measure.invalid("retained-report-absent",
                                      "retained report %s is absent" % name)
            absent.append(name)
            continue
        if sha_file(path) != entry["sha256"] or path.stat().st_size != entry["size"]:
            raise measure.invalid("stale-digest", "retained report %s changed" % name)
    check_backing(data, sched, located)
    return {"sha256": hashlib.sha256(raw).hexdigest(), "absent": sorted(absent),
            "captures": len(data["captures"])}


def validate_command(args: argparse.Namespace) -> int:
    receipt = Path(args.receipt)
    path = receipt if receipt.is_absolute() else measure.ROOT / receipt
    try:
        raw = read_regular(path, RECEIPT_LIMIT, "receipt")
    except BenchError as exc:
        raise measure.invalid("report-malformed", "receipt %s cannot be read (%s)" % (
            measure.safe_rel(path), exc.code))
    result = validate_receipt(raw, measure.ROOT, args.require_files)
    absent = result["absent"]
    print("phase43-profile: validate %s path=%s sha256=%s captures=%d "
          "retained-reports-absent=%d%s" % (
              "partial" if absent else "ok", measure.safe_rel(path), result["sha256"],
              result["captures"], len(absent), " absent=" + ",".join(absent) if absent else ""))
    return PARTIAL_EXIT if absent else 0


# ---- decision record (PROF-02) -------------------------------------------------------------

DECISION_SCHEMA = "gamebloke.phase43-decision/1"
DECISION_LIMIT = 200000
BAR_PERCENT = 20
TOP_RECORD_LEAVES = 8
TOP_CALLER_LEAVES = 3
CLAIM = ("this fixture only (patched fast-boot Arkanoid image, sha256 %s), one host class "
         "(Darwin arm64) and the Release core profile (agb, direct-start, BIOS none, ROM only, "
         "no save); no real-time, frontend, audio, hardware or hosted-runner claim"
         % measure.FIXTURE_SHA256)
LIMITATIONS = (
    "The window runs from fresh machine state to the last epoch and includes the menu epochs "
    "(about 3 percent of the epochs).",
    "Names come from the symbol table with no line numbers; inlined callees are attributed to "
    "their host function.",
    "Leaves are exclusive (self) sample counts per symbol and image, merged across driver threads.",
    "The figures come from one host on one day and are a dated characterization of this "
    "workload only.",
)
FORBIDDEN_CLAIM_WORDS = re.compile(
    r"real-time|playab|audible|frontend|hardware|hosted|speed-up|faster|slower", re.I)
HEADER_KEYS = (
    "schema", "verdict", "bar_percent", "captures", "last_epoch", "window", "image_sha256",
    "driver_sha256", "macho_uuid", "events_sha256", "final_cycles", "retired_instructions",
    "frame_sha256", "ram_sha256", "promoted_leaves", "prof03", "claim")
SECTIONS = ("Captures", "Leaves", "Nearest callers", "Limitations")
CAPTURE_COLUMNS = ("capture", "sample_report_sha256", "driver_record_sha256", "total_samples",
                   "unresolved_samples")
LEAF_COLUMNS = ("symbol", "image", "capture", "count", "total", "percent")
CALLER_COLUMNS = ("leaf", "capture", "caller", "count")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
DIGITS = re.compile(r"^[0-9]{1,18}$")
PERCENT_TEXT = re.compile(r"^[0-9]{1,3}\.[0-9]$")
HEADER_LINE_TEXT = re.compile(r"^([a-z0-9_]+): (\S.*)$")
LEAF_REF = re.compile(r"^(.+) \(in ([^()]+)\)$")
VERDICTS = ("promote", "no-cheap-win")
KNOWN_FIX_LEAVES = ("_platform_memmove", "__bzero")
PROF03_STATES = ("triggered", "not-triggered")
# Hygiene intent of scripts/hygiene.sh; the literals are split so that this file is not a hit.
HOME_PATTERN = re.compile(
    "(/Us" + "ers/|/ho" + "me/)[A-Za-z0-9._-]+|[A-Za-z]:" + r"\\" + "Us" + "ers" + r"\\"
    + "[A-Za-z0-9._-]+|-Us" + "ers-[A-Za-z0-9._]+-")
EMAIL_PATTERN = re.compile(
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z][A-Za-z]+")
EMAIL_ALLOWED = re.compile(
    r"@users\.noreply\.github\.com$|noreply@github\.com$|noreply@anthropic\.com$|"
    r"@example\.(com|org|net)$|git@github\.com$")
CREDENTIAL_PATTERN = re.compile(
    "AK" + "IA[0-9A-Z]{16}|AS" + "IA[0-9A-Z]{16}|gh[pousr]_[A-Za-z0-9]{36,}|"
    "github_pat_[A-Za-z0-9_]{22,}|xox[baprs]-[A-Za-z0-9-]{10,}|AI" + "za[0-9A-Za-z_-]{35}|"
    "sk-ant-[A-Za-z0-9_-]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
CREDENTIAL_ASSIGN = re.compile(
    r"(api[_-]?key|secret|token|passw(or)?d)[A-Za-z0-9_-]*\s*[:=]\s*[\"']?[A-Za-z0-9/+_.-]{16,}",
    re.I)


def decision_refusal(code: str, detail: str) -> MeasureError:
    return measure.invalid(code, detail)


def malformed(detail: str) -> MeasureError:
    return decision_refusal("decision-malformed", detail)


def leaf_ref(symbol: str, image: str) -> str:
    return "%s (in %s)" % (symbol, image)


def split_leaf_ref(text: str) -> Tuple[str, str]:
    found = LEAF_REF.match(text)
    if found is None:
        raise malformed("a leaf reference is not 'symbol (in image)'")
    return found.group(1), found.group(2)


def format_percent(count: int, total: int) -> str:
    tenths = (count * 2000 + total) // (2 * total)
    return "%d.%d" % divmod(tenths, 10)


def recompute_verdict(captures_leaf_counts: Sequence[Dict[Tuple[str, str], Tuple[int, int]]]
                      ) -> Tuple[str, List[str]]:
    """The one verdict rule: a leaf is promoted when count * 100 >= bar * total in every capture
    and there are at least two captures; the verdict is promote iff any leaf is promoted."""
    if len(captures_leaf_counts) < MIN_CAPTURES:
        return "no-cheap-win", []
    keys = set(captures_leaf_counts[0])
    promoted: List[str] = []
    for key in sorted(keys):
        ok = True
        for grid in captures_leaf_counts:
            if key not in grid or grid[key][0] * 100 < BAR_PERCENT * grid[key][1]:
                ok = False
                break
        if ok:
            promoted.append(leaf_ref(key[0], key[1]))
    promoted.sort()
    return ("promote" if promoted else "no-cheap-win"), promoted


def check_hygiene(text: str) -> None:
    bad = HOME_PATTERN.search(text) is not None or CREDENTIAL_PATTERN.search(text) is not None \
        or CREDENTIAL_ASSIGN.search(text) is not None
    for found in EMAIL_PATTERN.finditer(text):
        if EMAIL_ALLOWED.search(found.group(0)) is None:
            bad = True
    if bad:
        raise decision_refusal("decision-hygiene", "the record holds a home path, an email "
                               "address or a credential-shaped token")


def front_matter(lines: Sequence[str]) -> Tuple[List[str], List[str]]:
    if not lines or lines[0] != "---":
        raise malformed("the record does not open with a front-matter block")
    for index in range(1, len(lines)):
        if lines[index] == "---":
            return list(lines[1:index]), list(lines[index + 1:])
    raise malformed("the front-matter block is not closed")


def parse_header(head: Sequence[str]) -> Dict[str, str]:
    pairs: List[Tuple[str, str]] = []
    for line in head:
        found = HEADER_LINE_TEXT.match(line)
        if found is None:
            raise malformed("a header line is not 'key: value'")
        pairs.append((found.group(1), found.group(2)))
    if tuple(key for key, _v in pairs) != HEADER_KEYS:
        raise malformed("the header keys are not the exact ordered key set")
    return dict(pairs)


def check_header_values(header: Dict[str, str]) -> None:
    if header["schema"] != DECISION_SCHEMA:
        raise malformed("schema is not %s" % DECISION_SCHEMA)
    if header["verdict"] not in VERDICTS:
        raise malformed("verdict is not promote or no-cheap-win")
    if header["bar_percent"] != str(BAR_PERCENT):
        raise malformed("bar_percent is not %d" % BAR_PERCENT)
    if header["window"] != WINDOW_TEXT:
        raise malformed("window text differs from the pinned window text")
    for key in ("captures", "last_epoch", "final_cycles", "retired_instructions"):
        if DIGITS.match(header[key]) is None:
            raise malformed("%s is not an integer" % key)
    for key in ("driver_sha256", "events_sha256", "frame_sha256", "ram_sha256"):
        if HEX64.match(header[key]) is None:
            raise malformed("%s is not 64 lower-case hex digits" % key)
    if UUID_TEXT.match(header["macho_uuid"]) is None:
        raise malformed("macho_uuid is not an upper-case UUID")
    if header["prof03"] not in PROF03_STATES:
        raise malformed("prof03 is not triggered or not-triggered")
    if not 1 <= int(header["last_epoch"]) <= 255:
        raise malformed("last_epoch is outside 1..255")


def split_sections(body: Sequence[str]) -> Dict[str, List[str]]:
    sections: Dict[str, List[str]] = {}
    current: Optional[List[str]] = None
    for line in body:
        if not line.strip():
            continue
        if line.startswith("## "):
            if len(sections) >= len(SECTIONS) or line[3:] != SECTIONS[len(sections)]:
                raise malformed("section headings are not the exact ordered set")
            current = []
            sections[line[3:]] = current
        elif current is None:
            raise malformed("text before the first section heading")
        else:
            current.append(line)
    if tuple(sections) != SECTIONS:
        raise malformed("a section heading is missing")
    return sections


def table_cells(line: str, width: int) -> List[str]:
    if not (line.startswith("|") and line.endswith("|")):
        raise malformed("a table row is not delimited by pipes")
    cells = [cell.strip() for cell in line[1:-1].split("|")]
    if len(cells) != width or any(not cell for cell in cells):
        raise malformed("a table row has the wrong cell count or an empty cell")
    return cells


def parse_table(lines: Sequence[str], columns: Sequence[str]) -> List[List[str]]:
    if len(lines) < 2:
        raise malformed("a table lacks its header or separator row")
    if tuple(table_cells(lines[0], len(columns))) != tuple(columns):
        raise malformed("table columns differ from the pinned columns")
    for cell in table_cells(lines[1], len(columns)):
        if re.match(r"^-+$", cell) is None:
            raise malformed("table separator row is malformed")
    return [table_cells(line, len(columns)) for line in lines[2:]]


def to_int(text: str, what: str) -> int:
    if DIGITS.match(text) is None:
        raise malformed("%s is not an integer" % what)
    return int(text)


def check_captures_table(header: Dict[str, str], rows: Sequence[Sequence[str]]
                         ) -> Dict[str, int]:
    totals: Dict[str, int] = {}
    for index, row in enumerate(rows, 1):
        if row[0] != "capture-%02d" % index:
            raise malformed("capture rows are not sequential")
        for cell in (row[1], row[2]):
            if HEX64.match(cell) is None:
                raise malformed("a capture digest is not 64 lower-case hex digits")
        total = to_int(row[3], "total_samples")
        if total <= 0 or to_int(row[4], "unresolved_samples") > total:
            raise malformed("a capture sample count is out of range")
        totals[row[0]] = total
    count = int(header["captures"])
    if count < MIN_CAPTURES or count != len(rows):
        raise decision_refusal("decision-captures-too-few", "%d header captures, %d rows, at "
                               "least %d are required" % (count, len(rows), MIN_CAPTURES))
    return totals


def check_leaves_table(rows: Sequence[Sequence[str]], totals: Dict[str, int]
                       ) -> Dict[Tuple[str, str], Dict[str, int]]:
    grid: Dict[Tuple[str, str], Dict[str, int]] = {}
    listed = {label: 0 for label in totals}
    if not rows:
        raise malformed("the Leaves table is empty")
    for symbol, image, label, count_text, total_text, percent in rows:
        count, total = to_int(count_text, "count"), to_int(total_text, "total")
        if PERCENT_TEXT.match(percent) is None:
            raise malformed("percent is not a one-decimal number")
        if label not in totals:
            raise decision_refusal("decision-leaf-grid", "a leaf row names an unknown capture")
        if total != totals[label] or count > total:
            raise decision_refusal("decision-percent-mismatch",
                                   "%s %s count or total disagrees with the Captures table"
                                   % (symbol, label))
        whole, tenth = percent.split(".")
        stated = Fraction(int(whole) * 10 + int(tenth), 10)
        if abs(stated - Fraction(count * 100, total)) > Fraction(5, 100):
            raise decision_refusal("decision-percent-mismatch",
                                   "%s %s stated percent differs from count over total"
                                   % (symbol, label))
        per = grid.setdefault((symbol, image), {})
        if label in per:
            raise decision_refusal("decision-leaf-grid", "a leaf has two rows for one capture")
        per[label] = count
        listed[label] += count
    for key, per in grid.items():
        if set(per) != set(totals):
            raise decision_refusal("decision-leaf-grid", "%s lacks a row for some capture"
                                   % key[0])
    for label, listed_total in listed.items():
        if listed_total > totals[label]:
            raise decision_refusal("decision-percent-mismatch",
                                   "listed leaf counts exceed %s total" % label)
    return grid


def unlisted_reaches_bar(totals: Dict[str, int], unresolved: Dict[str, int],
                         listed: Dict[str, int]) -> bool:
    """True when, in every capture, the samples the listed rows do not account for could still
    hold one leaf at or above the bar (the minimum row rule: this must be false)."""
    return all((totals[label] - unresolved[label] - listed[label]) * 100
               >= BAR_PERCENT * totals[label] for label in totals)


def check_leaf_completeness(grid: Dict[Tuple[str, str], Dict[str, int]],
                            totals: Dict[str, int], unresolved: Dict[str, int]) -> None:
    """Make an omitted leaf at or above the bar detectable from the record alone.

    A leaf is promoted only when it clears the bar in every capture, so a hidden promotable leaf
    needs, in each capture, at least ceil(bar * total / 100) samples that the listed rows and the
    unresolved count do not account for. The minimum row rule is therefore: in at least one
    capture the unaccounted samples (total - unresolved - listed) stay below the bar; `decide`
    lists leaves beyond the top-N until that holds."""
    listed = {label: sum(per[label] for per in grid.values()) for label in totals}
    if unlisted_reaches_bar(totals, unresolved, listed):
        raise decision_refusal("decision-leaves-incomplete",
                               "the unlisted samples could hold a leaf at or above the %d "
                               "percent bar in every capture" % BAR_PERCENT)


def check_callers_table(rows: Sequence[Sequence[str]],
                        grid: Dict[Tuple[str, str], Dict[str, int]]) -> None:
    sums: Dict[Tuple[str, str, str], int] = {}
    for leaf_text, label, _caller, count_text in rows:
        key = split_leaf_ref(leaf_text)
        count = to_int(count_text, "caller count")
        if key not in grid or label not in grid[key]:
            raise decision_refusal("decision-caller-count", "a caller row names an unlisted "
                                   "leaf or capture")
        sums[key + (label,)] = sums.get(key + (label,), 0) + count
        if count > grid[key][label] or sums[key + (label,)] > grid[key][label]:
            raise decision_refusal("decision-caller-count", "caller counts exceed the leaf "
                                   "count of %s in %s" % (key[0], label))


def validate_decision(text: str, root: Path) -> Dict[str, Any]:
    """Recompute a decision record from its counts; hermetic (the record and tracked files)."""
    check_hygiene(text)
    lines = text.split("\n")
    head, body = front_matter(lines)
    claims = [line for line in head if line.startswith("claim:")]
    if claims != ["claim: " + CLAIM]:
        raise decision_refusal("decision-claim-missing", "the claim line is absent or altered")
    for line in lines:
        if line.startswith("claim: ") or line.startswith("|"):
            continue
        if FORBIDDEN_CLAIM_WORDS.search(line) is not None:
            raise decision_refusal("decision-claim-overreach",
                                   "a claim word appears outside the claim line")
    header = parse_header(head)
    check_header_values(header)
    sections = split_sections(body)
    captures_rows = parse_table(sections["Captures"], CAPTURE_COLUMNS)
    leaves_rows = parse_table(sections["Leaves"], LEAF_COLUMNS)
    callers_rows = parse_table(sections["Nearest callers"], CALLER_COLUMNS)
    if sections["Limitations"] != ["- " + line for line in LIMITATIONS]:
        raise malformed("the Limitations bullets differ from the pinned lines")
    totals = check_captures_table(header, captures_rows)
    if HEX64.match(header["image_sha256"]) is None or header["image_sha256"] != \
            measure.FIXTURE_SHA256:
        raise decision_refusal("decision-image-mismatch", "image_sha256 is not the pinned image")
    sched = long_schedule(root, int(header["last_epoch"]))
    if not meets_three_seconds(sched, int(header["final_cycles"])):
        raise decision_refusal("decision-window-short", "final_cycles is below the bound IN_GAME "
                               "epoch plus 3.0 s of guest time")
    grid = check_leaves_table(leaves_rows, totals)
    check_leaf_completeness(grid, totals,
                            {row[0]: int(row[4]) for row in captures_rows})
    ordered = [{key: (per[label], totals[label]) for key, per in grid.items()}
               for label in totals]
    verdict, promoted = recompute_verdict(ordered)
    if header["verdict"] != verdict:
        raise decision_refusal("decision-verdict-mismatch", "the stated verdict is %s, the "
                               "counts give %s" % (header["verdict"], verdict))
    if header["promoted_leaves"] != (",".join(promoted) if promoted else "none") or \
            header["prof03"] != ("triggered" if promoted else "not-triggered"):
        raise decision_refusal("decision-prof03-mismatch",
                               "promoted_leaves or prof03 differs from the recomputed verdict")
    check_callers_table(callers_rows, grid)
    return {"verdict": verdict, "promoted": promoted, "captures": len(totals)}


def load_decision(record_text: str) -> Dict[str, Any]:
    record = Path(record_text)
    path = record if record.is_absolute() else measure.ROOT / record
    try:
        raw = read_regular(path, DECISION_LIMIT, "record")
    except BenchError as exc:
        raise decision_refusal("decision-malformed", "the record cannot be read (%s)" % exc.code)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise malformed("the record is not UTF-8 text")
    return validate_decision(text, measure.ROOT)


def validate_decision_command(args: argparse.Namespace) -> int:
    result = load_decision(args.record)
    print("phase43-profile: validate-decision ok verdict=%s promoted=%s" % (
        result["verdict"], ",".join(result["promoted"]) if result["promoted"] else "none"))
    return 0


def prof03_gate_command(args: argparse.Namespace) -> int:
    """Validate the tracked decision record, then state whether PROF-03 is triggered."""
    result = load_decision(args.decision)
    symbols = [split_leaf_ref(ref)[0] for ref in result["promoted"]]
    print("phase43-profile: prof03: %s" % ("triggered" if symbols else "not-triggered"))
    print("phase43-profile: promoted: %s" % (",".join(symbols) if symbols else "none"))
    if args.leaf is not None:
        print("phase43-profile: leaf %s: %s" % (
            args.leaf, "promoted" if args.leaf in symbols else "not-promoted"))
    unexpected = [name for name in symbols if name not in KNOWN_FIX_LEAVES]
    print("phase43-profile: unexpected-leaves: %s" % (",".join(unexpected) if unexpected
                                                      else "none"))
    return 0


def table_lines(columns: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    out = ["| " + " | ".join(columns) + " |", "| " + " | ".join("---" for _c in columns) + " |"]
    out += ["| " + " | ".join(row) + " |" for row in rows]
    return out


def render_record(header: Sequence[Tuple[str, str]], captures: Sequence[Sequence[str]],
                  leaves: Sequence[Sequence[str]], callers: Sequence[Sequence[str]],
                  limitations: Sequence[str]) -> str:
    """Pure text layout; the pinned format parsed by validate_decision."""
    lines = ["---"] + ["%s: %s" % pair for pair in header] + ["---", ""]
    for name, body in (("Captures", table_lines(CAPTURE_COLUMNS, captures)),
                       ("Leaves", table_lines(LEAF_COLUMNS, leaves)),
                       ("Nearest callers", table_lines(CALLER_COLUMNS, callers)),
                       ("Limitations", ["- " + line for line in limitations])):
        lines += ["## " + name, ""] + body + [""]
    return "\n".join(lines)


def render_from_receipt(data: Dict[str, Any]) -> Tuple[str, str, List[str]]:
    captures = data["captures"]
    labels = [entry["label"] for entry in captures]
    totals = {entry["label"]: entry["total_samples"] for entry in captures}
    counts: Dict[str, Dict[Tuple[str, str], int]] = {
        entry["label"]: {(leaf["symbol"], leaf["image"]): leaf["count"]
                         for leaf in entry["leaves"]} for entry in captures}
    union = set()
    for label in labels:
        ranked = sorted(counts[label].items(), key=lambda item: (-item[1], item[0]))
        union.update(key for key, _count in ranked[:TOP_RECORD_LEAVES])

    def mean_key(key: Tuple[str, str]) -> Tuple[Fraction, str, str]:
        share = sum(Fraction(counts[label].get(key, 0), totals[label]) for label in labels)
        return (-share, key[0], key[1])

    unresolved = {entry["label"]: entry["unresolved_samples"] for entry in captures}
    rest = sorted((key for label in labels for key in counts[label] if key not in union),
                  key=mean_key)
    listed = {label: sum(counts[label].get(key, 0) for key in union) for label in labels}
    for key in dict.fromkeys(rest):
        if not unlisted_reaches_bar(totals, unresolved, listed):
            break
        union.add(key)
        for label in labels:
            listed[label] += counts[label].get(key, 0)
    order = sorted(union, key=mean_key)
    leaf_rows: List[List[str]] = []
    grid: List[Dict[Tuple[str, str], Tuple[int, int]]] = [{} for _label in labels]
    for key in order:
        for index, label in enumerate(labels):
            count = counts[label].get(key, 0)
            grid[index][key] = (count, totals[label])
            leaf_rows.append([key[0], key[1], label, str(count), str(totals[label]),
                              format_percent(count, totals[label])])
    verdict, promoted = recompute_verdict(grid)
    caller_rows: List[List[str]] = []
    for key in order[:TOP_CALLER_LEAVES]:
        for entry in captures:
            for external in entry["external_leaf_callers"]:
                if (external["symbol"], external["image"]) == key:
                    for caller in external["callers"]:
                        caller_rows.append([leaf_ref(key[0], key[1]), entry["label"],
                                            caller["caller"], str(caller["count"])])
    guest, work = data["guest_work"], data["workload"]
    header = [
        ("schema", DECISION_SCHEMA), ("verdict", verdict), ("bar_percent", str(BAR_PERCENT)),
        ("captures", str(len(captures))), ("last_epoch", str(work["last_epoch"])),
        ("window", WINDOW_TEXT), ("image_sha256", measure.FIXTURE_SHA256),
        ("driver_sha256", data["driver"]["sha256"]),
        ("macho_uuid", data["driver"]["macho_uuid"]),
        ("events_sha256", work["events_sha256"]), ("final_cycles", str(guest["final_cycles"])),
        ("retired_instructions", str(guest["retired_instructions"])),
        ("frame_sha256", guest["frame_sha256"]), ("ram_sha256", guest["ram_sha256"]),
        ("promoted_leaves", ",".join(promoted) if promoted else "none"),
        ("prof03", "triggered" if promoted else "not-triggered"), ("claim", CLAIM)]
    capture_rows = [[entry["label"], entry["sample_report_sha256"], entry["driver_record_sha256"],
                     str(entry["total_samples"]), str(entry["unresolved_samples"])]
                    for entry in captures]
    return render_record(header, capture_rows, leaf_rows, caller_rows, LIMITATIONS), \
        verdict, promoted


def safe_output(root: Path, text: str) -> Path:
    base = Path(os.path.abspath(str(root)))
    raw = Path(text)
    path = Path(os.path.abspath(str(raw if raw.is_absolute() else base / raw)))
    try:
        parts = path.relative_to(base).parts
    except ValueError:
        raise decision_refusal("decision-path-unsafe", "the output is outside the repository")
    if not parts:
        raise decision_refusal("decision-path-unsafe", "the output is the repository root")
    current = base
    for part in parts[:-1]:
        current = current / part
        try:
            info = current.lstat()
        except OSError:
            raise decision_refusal("decision-path-unsafe", "an output directory is missing")
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
            raise decision_refusal("decision-path-unsafe", "an output directory is a symlink or "
                                   "not a directory")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return path
    if stat.S_ISLNK(info.st_mode):
        raise decision_refusal("decision-path-unsafe", "the output is a symlink")
    raise decision_refusal("decision-already-exists", "the output already exists")


def decide_command(args: argparse.Namespace) -> int:
    root = measure.ROOT
    receipt = Path(args.receipt)
    path = receipt if receipt.is_absolute() else root / receipt
    try:
        raw = read_regular(path, RECEIPT_LIMIT, "receipt")
    except BenchError as exc:
        raise measure.invalid("report-malformed", "receipt %s cannot be read (%s)" % (
            measure.safe_rel(path), exc.code))
    target = safe_output(root, args.out)
    validate_receipt(raw, root, True)
    data = strict_json_bytes(raw, RECEIPT_LIMIT, "receipt")
    if data["driver"]["override"] is not False or data["host"]["build_type"] != "Release":
        raise decision_refusal("decision-driver-override", "the receipt was captured from an "
                               "override driver or a non-Release build; a decision record is "
                               "made only from a Release build the capture built itself")
    text, verdict, promoted = render_from_receipt(data)
    validate_decision(text, root)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(str(target), flags, 0o644)
    except OSError:
        raise decision_refusal("decision-already-exists", "the output cannot be created")
    with os.fdopen(descriptor, "wb") as handle:
        handle.write(text.encode("utf-8"))
    os.chmod(str(target), 0o644)
    print("phase43-profile: decide ok out=%s verdict=%s promoted=%s" % (
        measure.safe_rel(target, root), verdict, ",".join(promoted) if promoted else "none"))
    return 0


COMPARE_SCHEMA = "gamebloke.phase43-compare/1"
COMPARE_RECEIPT_NAME = "compare.json"
PAIRS_MIN = 6
PAIRS_MAX = 12
REV_TEXT = re.compile(r"^[0-9a-f]{40}$")
REV_INPUT = re.compile(r"^[0-9a-f]{7,40}$")
VARIANT_NAME = re.compile(r"^[a-z0-9-]{1,40}$")
SIDES = ("baseline", "candidate")
COMPARE_CLAIM = ("this fixture only (patched fast-boot Arkanoid image, sha256 %s), one host "
                 "class (Darwin arm64), the Release core profile (agb, direct-start, BIOS none, "
                 "ROM only, no save) and the two named builds; a local paired characterization "
                 "with no real-time, frontend, audio, hardware or hosted-runner claim"
                 % measure.FIXTURE_SHA256)
RESULT_VERIFIED = "improvement-verified"
RESULT_REGRESSION = "regression"
RESULT_PENDING = "pending-gain-does-not-clear-spread"


def load_average() -> float:
    """The one-minute load average (the seam for the host load)."""
    return os.getloadavg()[0]


def compare_refusal(code: str, detail: str) -> MeasureError:
    return MeasureError("compare", code, detail)


def check_regular(path: Path, what: str) -> None:
    try:
        info = path.lstat()
    except OSError:
        raise compare_refusal("driver-missing", "%s is missing" % what)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise compare_refusal("driver-not-regular", "%s is not a regular non-symlink file" % what)


def retain_side(run_dir: Path, side: str, driver: Path, witness: Path) -> Tuple[Path, Path]:
    """Copy one side's binaries into its own run subdirectory (same filesystem)."""
    folder = run_dir / side
    measure.mkdir_private(folder)
    measure.mkdir_private(folder / "records")
    copies = []
    for source in (driver, witness):
        copy = folder / source.name
        if copy.exists() or copy.is_symlink():
            raise refuse("receipt-already-exists", "retained binary already exists", "compare")
        shutil.copyfile(str(source), str(copy))
        os.chmod(str(copy), 0o700)
        check_regular(copy, "retained binary")
        copies.append(copy)
    return copies[0], copies[1]


def launch_clean(driver: Path, fixture: Path, sched: Dict[str, Any], variant: str, label: str,
                 timeout: float, side_dir: Path,
                 clock_ns: Callable[[], int]) -> Tuple[Dict[str, Any], int, int]:
    """One fresh unsampled launch; a launch that is not clean is refused, never retried."""
    argv = measure.driver_argv(driver, sched, fixture, measure.FIXTURE_SHA256, variant, label)
    began = clock_ns()
    outcome = measure.launch_driver(argv, timeout)
    ended = clock_ns()
    measure.retain_raw(side_dir, label, outcome.stdout)
    record, stop = measure.classify_sample(label, outcome, sched)
    if stop is not None:
        raise compare_refusal("launch-not-clean", "%s: %s: %s" % (label, stop["kind"],
                                                                  stop["cause"]))
    assert record is not None
    if record["variant"] != variant:
        raise compare_refusal("launch-not-clean", "%s: variant differs" % label)
    record["sample_id"] = label
    record["record_sha256"] = hashlib.sha256(outcome.stdout).hexdigest()
    return record, began, ended


def reference_guest_work(root: Path, text: str, last_epoch: int) -> Dict[str, Any]:
    path = Path(text)
    path = path if path.is_absolute() else root / path
    try:
        raw = read_regular(path, RECEIPT_LIMIT, "receipt")
    except BenchError as exc:
        raise compare_refusal("reference-receipt-unreadable", exc.code)
    validate_receipt(raw, root, False)
    data = strict_json_bytes(raw, RECEIPT_LIMIT, "receipt")
    if data["workload"]["last_epoch"] != last_epoch:
        raise compare_refusal("guest-output-mismatch",
                              "the reference receipt covers a different last epoch")
    return {"path": measure.rel(path, root), "guest_work": data["guest_work"]}


def paired_statistics(base: Sequence[int], cand: Sequence[int]) -> Tuple[Dict[str, Any], str]:
    gains = [b - c for b, c in zip(base, cand)]
    gain_stats = measure.stats(gains)
    base_stats = measure.stats(base)
    cand_stats = measure.stats(cand)
    median_gain = gain_stats["median"]
    if median_gain > 0 and median_gain > base_stats["spread"]:
        result = RESULT_VERIFIED
    elif median_gain < 0 and -median_gain > base_stats["spread"]:
        result = RESULT_REGRESSION
    else:
        result = RESULT_PENDING
    return {
        "gains_ns": gains, "gain_signs": [measure.sign_of(g) for g in gains],
        "gain": gain_stats, "baseline_elapsed": base_stats, "candidate_elapsed": cand_stats,
        "relative_median_gain_percent": round(median_gain * 100.0 / base_stats["median"], 2),
    }, result


def check_revision(text: str, what: str) -> str:
    if not isinstance(text, str) or REV_TEXT.match(text) is None:
        raise MeasureError("arguments", "arguments-invalid",
                           "%s is not a full lowercase 40-hex commit" % what)
    return text


VARIANT_SCHEMA = "gamebloke.phase43-variant/1"
VARIANT_SIDECAR = "variant.json"
VARIANT_KEYS = frozenset(("schema", "rev", "driver_sha256", "witness_sha256"))


def rev_resolves(root: Path, rev: str) -> bool:
    """True when the full revision names a commit in this repository (the seam for git)."""
    code, _text = run_process(["git", "cat-file", "-e", rev + "^{commit}"], root, 60.0)
    return code == 0


def read_variant_identity(driver: Path) -> Optional[Dict[str, str]]:
    """The identity `build-variant` recorded next to a driver, or None when there is none."""
    path = driver.parent / VARIANT_SIDECAR
    try:
        info = path.lstat()
    except OSError:
        return None
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
        raise compare_refusal("variant-identity-invalid", "the variant sidecar is not a small "
                              "regular file")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise compare_refusal("variant-identity-invalid", "the variant sidecar is not JSON")
    if not isinstance(data, dict) or set(data) != VARIANT_KEYS or \
            data["schema"] != VARIANT_SCHEMA or any(not isinstance(v, str)
                                                    for v in data.values()):
        raise compare_refusal("variant-identity-invalid", "the variant sidecar keys differ")
    return data


def check_side_identity(root: Path, side: str, rev: str, driver: Path, witness: Path
                        ) -> str:
    """Bind a side's revision to its build: the revision must resolve, and when the driver
    came from `build-variant` its recorded revision and digests must equal the arguments."""
    if not rev_resolves(root, rev):
        raise compare_refusal("revision-unresolved", "%s revision is not a commit in this "
                              "repository" % side)
    identity = read_variant_identity(driver)
    if identity is None:
        return "unbound"
    if identity["rev"] != rev or identity["driver_sha256"] != sha_file(driver) or \
            identity["witness_sha256"] != sha_file(witness):
        raise compare_refusal("variant-identity-mismatch", "%s revision or binaries differ from "
                              "what build-variant recorded" % side)
    return "variant-sidecar"


def preflight_compare(root: Path, args: argparse.Namespace) -> Dict[str, Dict[str, Any]]:
    revs = {"baseline": check_revision(args.baseline_rev, "--baseline-rev"),
            "candidate": check_revision(args.candidate_rev, "--candidate-rev")}
    measure.require_private_evidence(root)
    paths: Dict[str, Dict[str, Any]] = {}
    for side in SIDES:
        entry: Dict[str, Any] = {}
        for kind in ("driver", "witness"):
            raw = Path(getattr(args, "%s_%s" % (side, kind)))
            path = raw if raw.is_absolute() else root / raw
            check_regular(path, "%s %s" % (side, kind))
            measure.rel(path, root)
            entry[kind] = path
        paths[side] = entry
        entry["binding"] = check_side_identity(root, side, revs[side], entry["driver"],
                                               entry["witness"])
    first, second = (paths[side]["driver"] for side in SIDES)
    if Path(os.path.abspath(str(first))).parent == Path(os.path.abspath(str(second))).parent or \
            first.resolve().parent == second.resolve().parent:
        raise compare_refusal("variants-share-directory",
                              "baseline and candidate drivers resolve into one directory")
    if sha_file(first) == sha_file(second):
        raise compare_refusal("variants-identical", "the two drivers have the same digest")
    fixture = root / measure.FIXTURE_RELATIVE
    if sha_file(fixture) != measure.FIXTURE_SHA256:
        raise MeasureError("fixture", "image-sha-mismatch", measure.rel(fixture, root))
    return paths


def run_compare(root: Path, args: argparse.Namespace, *, evidence_root: Path,
                sleep: Callable[[float], None] = time.sleep,
                clock_ns: Callable[[], int] = time.monotonic_ns) -> Dict[str, Any]:
    paths = preflight_compare(root, args)
    fixture = root / measure.FIXTURE_RELATIVE
    long_sched = long_schedule(root, args.last_epoch)
    short_sched = measure.derive_schedule(root)
    reference = reference_guest_work(root, args.reference_receipt, args.last_epoch)
    load_before = load_average()
    run_dir = measure.make_run_dir(evidence_root)
    retained: Dict[str, Dict[str, Path]] = {}
    for side in SIDES:
        driver, witness = retain_side(run_dir, side, paths[side]["driver"],
                                      paths[side]["witness"])
        retained[side] = {"driver": driver, "witness": witness, "dir": run_dir / side}
    measure.preflight_paths(root, retained["baseline"]["driver"], fixture,
                            retained["baseline"]["witness"], run_dir)
    digests = {side: {kind: sha_file(retained[side][kind]) for kind in ("driver", "witness")}
               for side in SIDES}
    uuids = {side: mach_uuid(retained[side]["driver"]) for side in SIDES}
    equality: List[Dict[str, Any]] = []
    launches: List[Dict[str, Any]] = []
    windows = (("phase41-window", short_sched, "core"), ("long-core", long_sched, "core"),
               ("long-core-pcm", long_sched, "core-pcm"))
    long_core: Dict[str, Dict[str, Any]] = {}
    for name, sched, variant in windows:
        records: Dict[str, Dict[str, Any]] = {}
        for side in SIDES:
            label = "eq-%s-%s" % (name, side)
            record, _began, _ended = launch_clean(
                retained[side]["driver"], fixture, sched, variant, label, args.timeout,
                retained[side]["dir"], clock_ns)
            records[side] = record
            launches.append({"id": label, "side": side, "stage": "equality", "window": name,
                             "elapsed_ns": record["elapsed_ns"],
                             "record_sha256": record["record_sha256"]})
        work = measure.check_guest_work_equal(
            [records["baseline"], records["candidate"]], measure.FIXTURE_SHA256,
            measure.events_digest(sched["events"]))
        if variant == "core-pcm":
            for field in ("pcm_bytes", "pcm_sha256"):
                work[field] = records["baseline"][field]
        if name == "phase41-window":
            for side in SIDES:
                measure.witness_crosscheck(
                    root, sched, retained[side]["witness"], fixture, measure.FIXTURE_SHA256,
                    records[side], retained[side]["dir"], args.timeout)
            work["witness_crosscheck"] = "both sides equal the witness"
        if name == "long-core":
            long_core = records
            ref = reference["guest_work"]
            for field in ("image_sha256", "events_sha256", "epoch_reached", "final_cycles",
                          "retired_instructions", "frame_sha256", "ram_sha256"):
                if records["baseline"][field] != ref[field]:
                    raise compare_refusal("guest-output-mismatch",
                                          "%s differs from the reference receipt" % field)
        equality.append({"window": name, "variant": variant, "last_epoch": sched["last_epoch"],
                         "work": work})
    series: List[Dict[str, Any]] = []
    base_elapsed: List[int] = []
    cand_elapsed: List[int] = []
    previous_end: Optional[int] = None
    first_launch = True
    pair_records: Dict[str, Dict[str, Any]] = {}
    for pair, slots in enumerate(measure.abba_order(args.pairs)):
        pair_records = {}
        for slot in slots:
            side = SIDES[0] if slot == "a" else SIDES[1]
            label = "series-pair%d-%s" % (pair, slot)
            if not first_launch:
                sleep(measure.LAUNCH_GAP_SECONDS)
            first_launch = False
            record, began, ended = launch_clean(
                retained[side]["driver"], fixture, long_sched, "core", label, args.timeout,
                retained[side]["dir"], clock_ns)
            if previous_end is not None and began - previous_end > measure.PAIR_GAP_MAX_NS:
                raise compare_refusal("pair-gap-invalid", "gap before %s exceeds the limit"
                                      % label)
            previous_end = ended
            measure.check_guest_work_equal([long_core["baseline"], record])
            pair_records[slot] = record
            launches.append({"id": label, "side": side, "stage": "series", "pair": pair,
                             "slot": slot, "elapsed_ns": record["elapsed_ns"],
                             "record_sha256": record["record_sha256"]})
        base_elapsed.append(pair_records["a"]["elapsed_ns"])
        cand_elapsed.append(pair_records["b"]["elapsed_ns"])
        series.append({"pair": pair, "order": "".join(slots),
                       "baseline_elapsed_ns": base_elapsed[-1],
                       "candidate_elapsed_ns": cand_elapsed[-1],
                       "gain_ns": base_elapsed[-1] - cand_elapsed[-1]})
    statistics, result = paired_statistics(base_elapsed, cand_elapsed)
    load_after = load_average()
    for entry in series:
        print("phase43-profile: compare pair=%d order=%s baseline_ns=%d candidate_ns=%d "
              "gain_ns=%d sign=%s" % (entry["pair"], entry["order"], entry["baseline_elapsed_ns"],
                                      entry["candidate_elapsed_ns"], entry["gain_ns"],
                                      measure.sign_of(entry["gain_ns"])))
    gain, base = statistics["gain"], statistics["baseline_elapsed"]
    print("phase43-profile: compare gain_ns median=%s min=%s max=%s" % (
        gain["median"], gain["min"], gain["max"]))
    print("phase43-profile: compare baseline_ns median=%s min=%s max=%s spread=%s" % (
        base["median"], base["min"], base["max"], base["spread"]))
    print("phase43-profile: compare candidate_spread_ns=%s relative_median_gain_percent=%s" % (
        statistics["candidate_elapsed"]["spread"], statistics["relative_median_gain_percent"]))
    print("phase43-profile: compare load_average before=%.2f after=%.2f" % (
        load_before, load_after))
    print("phase43-profile: compare result=%s" % result)
    receipt = {
        "schema": COMPARE_SCHEMA,
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "ceiling": compare_ceiling(), "claim": COMPARE_CLAIM, "pairs": args.pairs,
        "result": result, "equality": equality, "series": series, "statistics": statistics,
        "reference_receipt": reference["path"], "launches": launches,
        "host": {"system": platform.system(), "machine": platform.machine(),
                 "load_average_before": round(load_before, 2),
                 "load_average_after": round(load_after, 2)},
        "baseline_rev": args.baseline_rev, "baseline_rev_binding": paths["baseline"]["binding"],
        "baseline_driver_sha256": digests["baseline"]["driver"],
        "baseline_macho_uuid": uuids["baseline"],
        "baseline_witness_sha256": digests["baseline"]["witness"],
        "candidate_rev": args.candidate_rev, "candidate_rev_binding": paths["candidate"]["binding"],
        "candidate_driver_sha256": digests["candidate"]["driver"],
        "candidate_macho_uuid": uuids["candidate"],
        "candidate_witness_sha256": digests["candidate"]["witness"],
        "retained": {side: {kind: measure.rel(retained[side][kind], root)
                            for kind in ("driver", "witness")} for side in SIDES},
    }
    for side in SIDES:
        for kind in ("driver", "witness"):
            if sha_file(retained[side][kind]) != digests[side][kind]:
                raise compare_refusal("profile-binary-changed",
                                      "a retained binary changed during the run")
    target = run_dir / COMPARE_RECEIPT_NAME
    measure.write_receipt(target, receipt)
    print("phase43-profile: compare ok receipt=%s" % measure.rel(target, root))
    return receipt


def compare_ceiling() -> Dict[str, Any]:
    ceiling = ceiling_object()
    ceiling["kind"] = "characterization-compare"
    ceiling["scope"] = ("patched fast-boot image (sha256 %s), one host, headless, BIOS-none, "
                        "ROM-only, two named builds on this workload on this host and nothing "
                        "more" % measure.FIXTURE_SHA256)
    return ceiling


def compare_command(args: argparse.Namespace) -> int:
    run_compare(measure.ROOT, args, evidence_root=measure.resolve_evidence_root(
        args.evidence_root))
    return 0


def run_process(argv: Sequence[str], cwd: Path, timeout: float) -> Tuple[int, str]:
    """Run one argv list to completion (the seam for git and cmake); never a shell."""
    try:
        code, out, err, _elapsed = run_bounded(list(argv), cwd=cwd, timeout=timeout,
                                               output_limit=8_000_000, check=False)
    except BenchError as exc:
        raise MeasureError("build", "build-variant-failed", "%s: %s" % (exc.code,
                                                                       exc.detail[-300:]))
    return code, (out + err).decode("utf-8", "replace")


def must_run(argv: Sequence[str], cwd: Path, what: str) -> str:
    code, text = run_process(argv, cwd, measure.BUILD_TIMEOUT)
    if code != 0:
        raise MeasureError("build", "build-variant-failed", "%s exit %d: %s" % (
            what, code, text[-300:]))
    return text


def remove_worktree(root: Path, src_dir: Path) -> Optional[str]:
    """Remove the temporary worktree; return a description of a failure, never raise."""
    try:
        code, text = run_process(["git", "worktree", "remove", "--force", str(src_dir)],
                                 root, 120.0)
    except Exception as exc:  # noqa: BLE001 - cleanup must not replace the real error
        return "worktree remove: %s" % str(getattr(exc, "detail", exc))[-300:]
    if code != 0:
        return "worktree remove exit %d: %s" % (code, text[-300:])
    return None


def discard_variant(root: Path, out_dir: Path, src_dir: Path) -> None:
    """Leave no partial variant behind (a retry would refuse with variant-exists). Best effort
    and never raising: both paths are build/phase43-<validated name>[-src] children of build/
    that this call created, and a symlink is unlinked rather than followed."""
    had_src = os.path.lexists(str(src_dir))
    for path in (src_dir, out_dir):
        try:
            if os.path.islink(str(path)):
                os.unlink(str(path))
            elif os.path.isdir(str(path)):
                shutil.rmtree(str(path), ignore_errors=True)
        except OSError:
            pass
    if had_src:
        try:
            run_process(["git", "worktree", "prune"], root, 120.0)
        except Exception:  # noqa: BLE001 - best effort
            pass


def write_variant_identity(out_dir: Path, built: Dict[str, str]) -> None:
    payload = {"schema": VARIANT_SCHEMA, "rev": built["rev"],
               "driver_sha256": built["driver_sha256"],
               "witness_sha256": built["witness_sha256"]}
    path = out_dir / VARIANT_SIDECAR
    descriptor = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL |
                         getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, sort_keys=True) + "\n")


def build_variant(root: Path, rev: str, name: str) -> Dict[str, str]:
    if VARIANT_NAME.match(name) is None:
        raise MeasureError("arguments", "arguments-invalid",
                           "--name must be 1 to 40 lowercase letters, digits or hyphens")
    if REV_INPUT.match(rev) is None:
        raise MeasureError("arguments", "arguments-invalid",
                           "--rev must be 7 to 40 lowercase hex digits")
    build_root = root / "build"
    out_dir = build_root / ("phase43-" + name)
    src_dir = build_root / ("phase43-" + name + "-src")
    for path in (out_dir, src_dir):
        if os.path.lexists(str(path)):
            raise MeasureError("build", "variant-exists", measure.rel(path, root))
    full = must_run(["git", "rev-parse", "--verify", rev + "^{commit}"], root,
                    "git rev-parse").strip()
    check_revision(full, "the resolved revision")
    added = False
    built_ok = False
    try:
        must_run(["git", "worktree", "add", "--detach", str(src_dir), full], root,
                 "git worktree add")
        added = True
        must_run(["cmake", "--preset", "diagnostics-arm", "-B", str(out_dir),
                  "-DGBL_TOOLCHAIN_ROOT=" + str(build_root / "toolchains")], src_dir,
                 "cmake configure")
        cache = measure.read_cache(out_dir)
        if cache.get("CMAKE_BUILD_TYPE") != "Release":
            raise MeasureError("build", "build-not-release",
                               "CMAKE_BUILD_TYPE is %r" % cache.get("CMAKE_BUILD_TYPE"))
        must_run(["cmake", "--build", str(out_dir), "--target", measure.DRIVER_TARGET,
                  measure.WITNESS_TARGET], src_dir, "cmake build")
        built_ok = True
    finally:
        # Never raise from here: an exception in flight is the real failure and must survive.
        removal_error = remove_worktree(root, src_dir) if added else None
        if not built_ok or removal_error is not None:
            discard_variant(root, out_dir, src_dir)
    if removal_error is not None:
        raise MeasureError("build", "build-variant-failed", removal_error)
    driver = out_dir / measure.DRIVER_TARGET
    witness = out_dir / measure.WITNESS_TARGET
    for path in (driver, witness):
        if not path.is_file():
            raise MeasureError("build", "driver-missing", measure.rel(path, root))
    built = {"rev": full, "driver": measure.rel(driver, root),
             "driver_sha256": sha_file(driver), "witness": measure.rel(witness, root),
             "witness_sha256": sha_file(witness)}
    write_variant_identity(out_dir, built)
    return built


def build_variant_command(args: argparse.Namespace) -> int:
    built = build_variant(measure.ROOT, args.rev, args.name)
    print("phase43-profile: build-variant ok name=%s rev=%s driver=%s sha256=%s witness=%s "
          "sha256=%s" % (args.name, built["rev"], built["driver"], built["driver_sha256"],
                         built["witness"], built["witness_sha256"]))
    return 0


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        raise MeasureError("arguments", "arguments-invalid", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase43_profile.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    capture = sub.add_parser("capture", help="run and sample the in-game window locally")
    capture.add_argument("--evidence-root", default=DEFAULT_EVIDENCE_ROOT)
    capture.add_argument("--build-dir", default=DEFAULT_BUILD_DIR)
    capture.add_argument("--driver", default=None)
    capture.add_argument("--captures", type=measure.bounded_int(1, 8), default=2)
    capture.add_argument("--last-epoch", type=measure.bounded_int(1, 255),
                         default=DEFAULT_LAST_EPOCH)
    capture.add_argument("--timeout", type=measure.bounded_float(1, 600), default=DEFAULT_TIMEOUT)
    check = sub.add_parser("validate-receipt",
                           help="re-check a capture receipt without private evidence")
    check.add_argument("--receipt", required=True)
    check.add_argument("--require-files", action="store_true")
    decision = sub.add_parser("validate-decision",
                              help="recompute a decision record from its counts")
    decision.add_argument("--record", required=True)
    gate = sub.add_parser("prof03-gate",
                          help="validate the decision record and report whether PROF-03 is triggered")
    gate.add_argument("--decision", required=True)
    gate.add_argument("--leaf", default=None)
    cmp_ = sub.add_parser("compare", help="matched ABBA comparison of two Release builds")
    for side in SIDES:
        cmp_.add_argument("--%s-driver" % side, required=True)
        cmp_.add_argument("--%s-witness" % side, required=True)
        cmp_.add_argument("--%s-rev" % side, required=True)
    cmp_.add_argument("--reference-receipt", required=True)
    cmp_.add_argument("--pairs", type=measure.bounded_int(PAIRS_MIN, PAIRS_MAX),
                      default=PAIRS_MIN)
    cmp_.add_argument("--last-epoch", type=measure.bounded_int(1, 255),
                      default=DEFAULT_LAST_EPOCH)
    cmp_.add_argument("--timeout", type=measure.bounded_float(1, 600), default=DEFAULT_TIMEOUT)
    cmp_.add_argument("--evidence-root", default=DEFAULT_EVIDENCE_ROOT)
    variant = sub.add_parser("build-variant",
                             help="build one committed revision in its own build directory")
    variant.add_argument("--rev", required=True)
    variant.add_argument("--name", required=True)
    decide = sub.add_parser("decide", help="render the decision record from a capture receipt")
    decide.add_argument("--receipt", required=True)
    decide.add_argument("--out", required=True)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "capture":
            measure.require_private_evidence(measure.ROOT)
            return run_capture(
                measure.ROOT, evidence_root=measure.resolve_evidence_root(args.evidence_root),
                build_dir=Path(args.build_dir),
                driver_override=Path(args.driver) if args.driver else None,
                captures=args.captures, last_epoch=args.last_epoch, timeout=args.timeout)
        if args.command == "validate-receipt":
            return validate_command(args)
        if args.command == "validate-decision":
            return validate_decision_command(args)
        if args.command == "decide":
            return decide_command(args)
        if args.command == "prof03-gate":
            return prof03_gate_command(args)
        if args.command == "build-variant":
            return build_variant_command(args)
        if args.command == "compare":
            return compare_command(args)
        raise MeasureError("arguments", "arguments-invalid",
                           "subcommand not available: %s" % (args.command,))
    except MeasureError as exc:
        print("phase43-profile: refused %s: %s: %s" % (exc.stage, exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except BenchError as exc:
        print("phase43-profile: refused bench: %s: %s" % (exc.code, exc.detail[-400:]),
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
