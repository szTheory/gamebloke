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
import math
import os
import platform
import re
import shutil
import signal
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import phase41_measure as measure  # noqa: E402
from phase35_benchmark import (  # noqa: E402
    BenchError, atomic_write_private_file, run_bounded, sha_file,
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
