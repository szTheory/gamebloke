#!/usr/bin/env python3
"""x86_64 profile receipt for the Phase 69 scripted-play workload.

Subcommand ``parse`` turns a captured ``perf report --stdio`` or
``callgrind_annotate --inclusive=no --auto=no`` report into a sanitized receipt.
Subcommand ``run`` probes ``perf record -g``, falls back to
``valgrind --tool=callgrind`` on a failed, empty or unavailable perf capture,
and writes the receipt. Subcommand ``validate`` recomputes the receipt from its
own leaves and refuses an unknown key, a path-like token, an overclaim, a wrong
build identity or a dominance mismatch.

The receipt is a dated characterization of one owned workload on one host. It
carries no real-time, frontend, audio, hardware, Deck or speed verdict claim,
and arm64 and x86_64 numbers are never pooled. ``no-dominant-cost`` is a
passing verdict that forces a Phase 70 revision; it is never an error.

Cost unit, stated once for every consumer: for ``perf`` a leaf's ``self`` is the
row percentage in parts per million (ppm) of total cost and ``total_self`` is
1,000,000; for ``callgrind`` a leaf's ``self`` is an instruction count and
``total_self`` is the sum. ``share_ppm = self * 1000000 // total_self`` in both
cases, and a leaf is dominant when ``self * 100 >= 20 * total_self``.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import platform
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase35_benchmark import (  # noqa: E402
    BenchError, atomic_write_private_file, read_regular, run_bounded, sha_file,
    strict_json_bytes,
)
from phase60_measure import Phase60Error, scan_paths  # noqa: E402

SCHEMA = "gamebloke.phase69-profile/1"
BAR_PERCENT = 20
LEAVES_MAX = 128
RECEIPT_LIMIT = 1_000_000
PERF_CAPTURES = 2
CALLGRIND_CAPTURES = 1
PERF_TOTAL_SELF = 1_000_000
PERF_TIMEOUT = 120.0
CALLGRIND_TIMEOUT = 900.0
ANNOTATE_TIMEOUT = 300.0
FALLBACK_REASONS = frozenset(("perf-failed", "perf-empty", "perf-unavailable"))
TOOLS = ("perf", "callgrind")
UNITS = {"perf": "percent-ppm", "callgrind": "instructions"}
CEILING_TEXT = ("no real-time, frontend, audio, hardware, Deck or speed verdict "
                "claim; arm64 and x86_64 numbers are never pooled")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CREATED_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
PERF_ROW = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)%\s+(\S+)\s{2,}(.+?)\s*$")
CALLGRIND_ROW = re.compile(
    r"^\s*([0-9][0-9,]*)\s+\(\s*([0-9]+(?:\.[0-9]+)?)%\)\s+(\S.*?)\s*$")
SYMBOL_MARKER = re.compile(r"^\[[.ku]\]\s*")
INLINE_SUFFIX = re.compile(r"\s*\(in [^)]*\)\s*$")
OBJECT_SUFFIX = re.compile(r"\s*\[[^\]]*\]\s*$")

RECEIPT_KEYS = frozenset((
    "schema", "created_utc", "tool", "tool_version", "fallback_reason",
    "captures", "host", "build", "workload", "dominance", "claim"))
HOST_KEYS = frozenset(("runner_image", "arch", "cpu_model", "kernel"))
BUILD_KEYS = frozenset(("build_type", "c_flags_release", "compiler"))
WORKLOAD_KEYS = frozenset(("fixture_sha256", "frames", "schedule", "label"))
DOMINANCE_KEYS = frozenset((
    "bar_percent", "unit", "total_self", "verdict", "dominant_leaf", "leaves"))
LEAF_KEYS = frozenset(("symbol", "self", "share_ppm"))
CLAIM_KEYS = frozenset(("fixture_only", "host_class", "tool", "ceiling"))


class Phase69Error(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise Phase69Error(code, detail)


def percent_to_ppm(text: str) -> int:
    """Convert a decimal percentage to integer parts per million, never a float."""
    whole, dot, frac = text.partition(".")
    if not whole.isdigit() or (dot and not frac.isdigit()):
        refuse("profile-tool-failed", "a percentage is not a decimal number: %r" % text)
    numerator = int(whole) * (10 ** len(frac)) + (int(frac) if frac else 0)
    scale = 10 ** len(frac)
    return numerator * 1_000_000 // (100 * scale)


def normalize_symbol(text: str) -> str:
    symbol = INLINE_SUFFIX.sub("", text.strip())
    symbol = SYMBOL_MARKER.sub("", symbol)
    return symbol.strip()


def sort_leaves(leaves: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return sorted(leaves, key=lambda leaf: (-leaf["self"], leaf["symbol"]))


def parse_perf_report(text: str) -> List[Dict[str, Any]]:
    """Parse ``perf report --stdio --no-children --sort dso,symbol`` rows.

    Each leaf's ``self`` is the row percentage in ppm of total cost. Rows for
    the same symbol are merged by summing their ppm shares.
    """
    merged: Dict[str, int] = {}
    for line in text.splitlines():
        match = PERF_ROW.match(line)
        if match is None:
            continue
        symbol = normalize_symbol(match.group(3))
        if not symbol:
            continue
        merged[symbol] = merged.get(symbol, 0) + percent_to_ppm(match.group(1))
    if not merged:
        refuse("profile-empty-capture", "perf report has no sample rows")
    return sort_leaves([
        {"symbol": symbol, "self": value, "share_ppm": value}
        for symbol, value in merged.items()])


def parse_callgrind_annotate(text: str) -> List[Dict[str, Any]]:
    """Parse ``callgrind_annotate --inclusive=no --auto=no`` self rows.

    Each leaf's ``self`` is an instruction count; ``total_self`` is the sum.
    The summary ``PROGRAM TOTALS`` row is not a function and is skipped. With
    ``--auto=no`` the annotated-source section is absent, so source lines,
    ``<counts for unidentified lines ...>`` rows and call-count rows never
    reach this parser.
    """
    merged: Dict[str, int] = {}
    for line in text.splitlines():
        match = CALLGRIND_ROW.match(line)
        if match is None:
            continue
        entry = OBJECT_SUFFIX.sub("", match.group(3).strip())
        if entry.startswith("PROGRAM TOTALS"):
            continue
        if ":" in entry:
            _file, _sep, function = entry.partition(":")
            symbol = function.strip() or entry
        else:
            symbol = entry
        count = int(match.group(1).replace(",", ""))
        if not symbol or count <= 0:
            continue
        merged[symbol] = merged.get(symbol, 0) + count
    total = sum(merged.values())
    if not merged or total <= 0:
        refuse("profile-empty-capture", "callgrind report has no self rows")
    leaves = [
        {"symbol": symbol, "self": count,
         "share_ppm": count * 1_000_000 // total}
        for symbol, count in merged.items()]
    return sort_leaves(leaves)


def merge_perf_leaves(first: List[Dict[str, Any]],
                      second: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Merge two perf captures by keeping the smaller share per symbol."""
    left = {leaf["symbol"]: leaf["self"] for leaf in first}
    right = {leaf["symbol"]: leaf["self"] for leaf in second}
    merged: List[Dict[str, Any]] = []
    for symbol in set(left) | set(right):
        value = min(left.get(symbol, 0), right.get(symbol, 0))
        if value <= 0:
            continue
        merged.append({"symbol": symbol, "self": value, "share_ppm": value})
    if not merged:
        refuse("profile-empty-capture", "the two perf captures share no dominant row")
    return sort_leaves(merged)


def dominance(leaves: List[Dict[str, Any]], total_self: int,
              captures: int) -> Dict[str, Any]:
    """Apply the one verdict rule; ``no-dominant-cost`` is a passing verdict."""
    if captures < 1:
        refuse("profile-empty-capture", "no capture was recorded")
    if not leaves or total_self <= 0:
        refuse("profile-empty-capture", "a capture has no leaves or a zero total")
    if len(leaves) > LEAVES_MAX:
        refuse("profile-too-many-leaves",
               "%d leaves exceeds the %d-leaf limit" % (len(leaves), LEAVES_MAX))
    ordered = sort_leaves(leaves)
    dominant: Optional[str] = None
    for leaf in ordered:
        if leaf["self"] * 100 >= BAR_PERCENT * total_self:
            dominant = leaf["symbol"]
            break
    return {
        "bar_percent": BAR_PERCENT,
        "total_self": total_self,
        "verdict": "dominant" if dominant is not None else "no-dominant-cost",
        "dominant_leaf": dominant,
        "leaves": ordered,
    }


def pinned_claim(tool: str, fixture_sha256: str, runner_image: str) -> Dict[str, str]:
    """The pinned claim recomputed from the recorded tool and workload."""
    return {
        "fixture_only": "rkanoid-fast-smoke sha256 %s" % fixture_sha256,
        "host_class": "%s x86_64 hosted runner" % runner_image,
        "tool": tool,
        "ceiling": CEILING_TEXT,
    }


def created_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def build_receipt(*, tool: str, tool_version: str,
                  fallback_reason: Optional[str], captures: int,
                  host: Dict[str, Any], build: Dict[str, Any],
                  workload: Dict[str, Any], leaves: List[Dict[str, Any]],
                  total_self: int,
                  created_utc: Optional[str] = None) -> Dict[str, Any]:
    if tool not in TOOLS:
        refuse("arguments-invalid", "tool must be perf or callgrind")
    # The receipt keeps only the most expensive leaves. A leaf outside the top
    # LEAVES_MAX cannot clear the 20 percent bar, and share_ppm stays relative to
    # the full total_self, so trimming cannot change the verdict.
    verdict = dominance(sort_leaves(leaves)[:LEAVES_MAX], total_self, captures)
    verdict["unit"] = UNITS[tool]
    receipt = {
        "schema": SCHEMA,
        "created_utc": created_utc or created_now(),
        "tool": tool,
        "tool_version": tool_version,
        "fallback_reason": fallback_reason,
        "captures": captures,
        "host": host,
        "build": build,
        "workload": workload,
        "dominance": verdict,
        "claim": pinned_claim(tool, workload["fixture_sha256"],
                              host["runner_image"]),
    }
    validate_receipt(receipt)
    return receipt


def check_keys(node: Any, allowed: frozenset, where: str) -> Dict[str, Any]:
    if not isinstance(node, dict):
        refuse("receipt-schema-mismatch", "%s must be an object" % (where or "receipt"))
    for key in sorted(node):
        if key not in allowed:
            refuse("receipt-key-unknown", "unknown key %s%s" % (where, key))
    for key in sorted(allowed):
        if key not in node:
            refuse("receipt-key-unknown", "missing key %s%s" % (where, key))
    return node


def need_text(parent: Dict[str, Any], key: str, where: str) -> str:
    value = parent.get(key)
    if not isinstance(value, str) or not value:
        refuse("receipt-schema-mismatch",
               "%s%s must be a nonempty string" % (where, key))
    return value


def need_int(parent: Dict[str, Any], key: str, where: str,
             minimum: int = 0) -> int:
    value = parent.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        refuse("receipt-schema-mismatch",
               "%s%s must be an integer >= %d" % (where, key, minimum))
    return value


def validate_receipt(receipt: Any) -> Dict[str, Any]:
    """Recompute every derived field and refuse a dishonest receipt."""
    doc = check_keys(receipt, RECEIPT_KEYS, "")
    if doc.get("schema") != SCHEMA:
        refuse("receipt-schema-mismatch", str(doc.get("schema")))
    if not isinstance(doc.get("created_utc"), str) or \
            CREATED_UTC.match(doc["created_utc"]) is None:
        refuse("receipt-schema-mismatch", "created_utc is not a UTC timestamp")
    tool = need_text(doc, "tool", "")
    if tool not in TOOLS:
        refuse("receipt-schema-mismatch", "unknown tool %r" % tool)
    need_text(doc, "tool_version", "")
    fallback = doc.get("fallback_reason")
    if tool == "perf":
        if fallback is not None:
            refuse("receipt-schema-mismatch", "perf carries no fallback reason")
    elif fallback not in FALLBACK_REASONS:
        refuse("receipt-schema-mismatch",
               "callgrind fallback reason is not a stable code")
    captures = need_int(doc, "captures", "", 0)
    required = PERF_CAPTURES if tool == "perf" else CALLGRIND_CAPTURES
    if captures < required:
        refuse("receipt-captures",
               "%s requires at least %d captures, got %d"
               % (tool, required, captures))

    host = check_keys(doc.get("host"), HOST_KEYS, "host.")
    need_text(host, "runner_image", "host.")
    if host.get("arch") != "x86_64":
        refuse("receipt-schema-mismatch", "host.arch must be x86_64")
    need_text(host, "cpu_model", "host.")
    need_text(host, "kernel", "host.")

    build = check_keys(doc.get("build"), BUILD_KEYS, "build.")
    if build.get("build_type") != "Release":
        refuse("wrong-build-identity", "build.build_type must be Release")
    flags = need_text(build, "c_flags_release", "build.")
    tokens = set(flags.split())
    missing = sorted({"-O3", "-DNDEBUG", "-g"} - tokens)
    if missing:
        refuse("wrong-build-identity",
               "build.c_flags_release is missing %s" % ",".join(missing))
    need_text(build, "compiler", "build.")

    workload = check_keys(doc.get("workload"), WORKLOAD_KEYS, "workload.")
    fixture_sha = need_text(workload, "fixture_sha256", "workload.")
    if HEX64.match(fixture_sha) is None:
        refuse("receipt-schema-mismatch",
               "workload.fixture_sha256 is not a SHA-256 digest")
    need_int(workload, "frames", "workload.", 1)
    need_text(workload, "schedule", "workload.")
    need_text(workload, "label", "workload.")

    dominance_doc = check_keys(doc.get("dominance"), DOMINANCE_KEYS,
                               "dominance.")
    if need_int(dominance_doc, "bar_percent", "dominance.", 1) != BAR_PERCENT:
        refuse("receipt-dominance-mismatch",
               "dominance.bar_percent differs from %d" % BAR_PERCENT)
    if dominance_doc.get("unit") != UNITS[tool]:
        refuse("receipt-dominance-mismatch",
               "dominance.unit does not match the recorded tool")
    total_self = need_int(dominance_doc, "total_self", "dominance.", 1)
    leaves_any = dominance_doc.get("leaves")
    if not isinstance(leaves_any, list):
        refuse("receipt-schema-mismatch", "dominance.leaves must be an array")
    leaves: List[Dict[str, Any]] = []
    for index, leaf_any in enumerate(leaves_any):
        where = "dominance.leaves[%d]." % index
        leaf = check_keys(leaf_any, LEAF_KEYS, where)
        symbol = need_text(leaf, "symbol", where)
        self_value = need_int(leaf, "self", where, 0)
        share = need_int(leaf, "share_ppm", where, 0)
        expected = self_value * 1_000_000 // total_self
        if share != expected:
            refuse("receipt-dominance-mismatch",
                   "%sshare_ppm is %d, recomputed %d" % (where, share, expected))
        leaves.append({"symbol": symbol, "self": self_value, "share_ppm": share})
    if not leaves:
        refuse("profile-empty-capture", "the receipt has no leaves")
    # The run path merges duplicate symbols before the verdict, so a validated
    # receipt must carry one leaf per symbol. Symbol identity is defined by
    # normalize_symbol, so compare normalized values: formatting variants such
    # as " gbl_cpu_run", "[.] gbl_cpu_run" and "gbl_cpu_run (in libfoo)" name
    # the same function. Comparing raw strings would let a receipt split one
    # dominant symbol across variant rows and hide the dominance.
    normalized = [normalize_symbol(leaf["symbol"]) for leaf in leaves]
    if len(set(normalized)) != len(normalized):
        refuse("receipt-dominance-mismatch", "duplicate leaf symbols")
    if len(leaves) > LEAVES_MAX:
        refuse("profile-too-many-leaves",
               "%d leaves exceeds the %d-leaf limit" % (len(leaves), LEAVES_MAX))
    ordered = sort_leaves(leaves)
    if ordered != leaves:
        refuse("receipt-dominance-mismatch",
               "dominance.leaves is not sorted by self then symbol")
    dominant: Optional[str] = None
    for leaf in ordered:
        if leaf["self"] * 100 >= BAR_PERCENT * total_self:
            dominant = leaf["symbol"]
            break
    expected_verdict = "dominant" if dominant is not None else "no-dominant-cost"
    if dominance_doc.get("verdict") != expected_verdict:
        refuse("receipt-dominance-mismatch",
               "dominance.verdict is not the recomputed %s" % expected_verdict)
    if dominance_doc.get("dominant_leaf") != dominant:
        refuse("receipt-dominance-mismatch",
               "dominance.dominant_leaf is not the recomputed leaf")

    claim = check_keys(doc.get("claim"), CLAIM_KEYS, "claim.")
    expected_claim = pinned_claim(tool, fixture_sha, host["runner_image"])
    if claim != expected_claim:
        refuse("receipt-ceiling-mismatch",
               "claim is not the pinned claim for this tool and workload")

    scan_paths(doc)
    return doc


# ---- run: probe perf, fall back to callgrind ----------------------------------


def choose_tool(perf_exit: Optional[int], perf_output: Any,
                perf_report_text: str) -> Tuple[str, Optional[str]]:
    """Choose the tool that actually ran and its fallback reason."""
    if perf_exit is None:
        return "callgrind", "perf-unavailable"
    if perf_exit != 0:
        return "callgrind", "perf-failed"
    try:
        parse_perf_report(perf_report_text)
    except Phase69Error:
        return "callgrind", "perf-empty"
    return "perf", None


def read_cmake_cache(build_dir: Path) -> Dict[str, str]:
    cache_path = build_dir / "CMakeCache.txt"
    try:
        text = read_regular(cache_path, 8_000_000, "CMakeCache.txt").decode(
            "utf-8", "replace")
    except BenchError as exc:
        refuse("wrong-build-identity",
               "build directory has no readable CMakeCache.txt (%s)" % exc.code)
    values: Dict[str, str] = {}
    for line in text.splitlines():
        match = re.match(r"^([A-Za-z0-9_]+):[A-Z]+=(.*)$", line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


def verify_cache_identity(cache: Dict[str, str]) -> str:
    """Check the stored build fields and return the compiler path.

    Kept pure so the hermetic unit test can prove the refusal without running a
    compiler.
    """
    if cache.get("CMAKE_BUILD_TYPE") != "Release":
        refuse("wrong-build-identity", "CMAKE_BUILD_TYPE is not Release")
    if cache.get("CMAKE_C_FLAGS", "") != "":
        refuse("wrong-build-identity", "CMAKE_C_FLAGS is not empty")
    flags = cache.get("CMAKE_C_FLAGS_RELEASE", "")
    missing = sorted({"-O3", "-DNDEBUG", "-g"} - set(flags.split()))
    if missing:
        refuse("wrong-build-identity",
               "CMAKE_C_FLAGS_RELEASE is missing %s" % ",".join(missing))
    compiler = cache.get("CMAKE_C_COMPILER", "")
    if not compiler:
        refuse("wrong-build-identity", "CMAKE_C_COMPILER is not set")
    return compiler


def check_build_identity(build_dir: Path) -> Dict[str, str]:
    cache = read_cmake_cache(build_dir)
    compiler = verify_cache_identity(cache)
    rc, out, _err, _elapsed = run_bounded(
        [compiler, "--version"], timeout=10, output_limit=100_000, check=False)
    if rc != 0:
        refuse("wrong-build-identity", "the build compiler cannot report its version")
    lines = out.decode("utf-8", "replace").splitlines()
    if not lines or not lines[0].strip():
        refuse("wrong-build-identity", "the build compiler has no version line")
    return {
        "build_type": "Release",
        "c_flags_release": cache.get("CMAKE_C_FLAGS_RELEASE", ""),
        "compiler": lines[0].strip(),
    }


def host_identity(runner_image: str) -> Dict[str, str]:
    arch = platform.machine()
    if arch not in ("x86_64", "AMD64"):
        refuse("wrong-build-identity",
               "the profile host must be x86_64, got %s" % arch)
    try:
        cpuinfo = Path("/proc/cpuinfo").read_text(
            encoding="utf-8", errors="replace")
    except OSError as exc:
        refuse("wrong-build-identity",
               "cannot read the CPU model (%s)" % exc.__class__.__name__)
    cpu_model = ""
    for line in cpuinfo.splitlines():
        if line.startswith("model name"):
            _key, _sep, value = line.partition(":")
            cpu_model = value.strip()
            break
    if not cpu_model:
        refuse("wrong-build-identity", "the host has no CPU model name")
    return {
        "runner_image": runner_image,
        "arch": "x86_64",
        "cpu_model": cpu_model,
        "kernel": platform.release(),
    }


def consumer_command(args: argparse.Namespace) -> List[str]:
    return [
        args.consumer,
        "--module", args.module,
        "--rom", args.rom,
        "--facts", args.facts,
        "--runs", str(args.runs),
        "--label", "profile",
        "--press-run", str(args.press_run),
        "--a-run", str(args.a_run),
        "--right-run", str(args.right_run),
    ]


def tool_version(argv: List[str]) -> str:
    rc, out, _err, _elapsed = run_bounded(
        argv, timeout=10, output_limit=100_000, check=False)
    if rc != 0:
        refuse("profile-tool-failed", "%s did not report its version" % argv[0])
    lines = out.decode("utf-8", "replace").splitlines()
    if not lines or not lines[0].strip():
        refuse("profile-tool-failed", "%s has no version line" % argv[0])
    return lines[0].strip()


def perf_capture(work: Path, consumer: List[str], data_name: str) -> List[Dict[str, Any]]:
    data = work / data_name
    rc, _out, _err, _elapsed = run_bounded(
        ["perf", "record", "-g", "--call-graph", "dwarf", "-o", str(data), "--"]
        + consumer, timeout=PERF_TIMEOUT, check=False)
    if rc != 0:
        refuse("profile-tool-failed", "perf record failed on a working capture")
    report_rc, report, _rerr, _relapsed = run_bounded(
        ["perf", "report", "--stdio", "--no-children", "--sort", "dso,symbol",
         "-i", str(data)], timeout=PERF_TIMEOUT, check=False)
    if report_rc != 0:
        refuse("profile-tool-failed", "perf report failed on a working capture")
    return parse_perf_report(report.decode("utf-8", "replace"))


def capture(work: Path, consumer: List[str]
            ) -> Tuple[str, Optional[str], List[Dict[str, Any]], int, str, int]:
    """Run the workload under perf, or callgrind when perf cannot sample."""
    data = work / "perf.data"
    try:
        rc, _out, err, _elapsed = run_bounded(
            ["perf", "record", "-g", "--call-graph", "dwarf", "-o", str(data),
             "--"] + consumer, timeout=PERF_TIMEOUT, check=False)
    except BenchError as exc:
        if exc.code == "process-start-failed":
            return callgrind_capture(work, consumer, "perf-unavailable")
        raise
    report_text = ""
    if rc == 0:
        report_rc, report, _rerr, _relapsed = run_bounded(
            ["perf", "report", "--stdio", "--no-children", "--sort",
             "dso,symbol", "-i", str(data)],
            timeout=PERF_TIMEOUT, check=False)
        if report_rc == 0:
            report_text = report.decode("utf-8", "replace")
    tool, reason = choose_tool(rc, err, report_text)
    if tool == "perf":
        first = parse_perf_report(report_text)
        second = perf_capture(work, consumer, "perf-2.data")
        merged = merge_perf_leaves(first, second)
        return ("perf", None, merged, PERF_TOTAL_SELF,
                tool_version(["perf", "--version"]), PERF_CAPTURES)
    return callgrind_capture(work, consumer, reason)


def callgrind_annotate_argv(output: Path) -> List[str]:
    """The function-list-only annotate invocation.

    ``--auto=no`` keeps the annotated-source section out of the output: its
    source lines, ``<counts for unidentified lines ...>`` rows and call counts
    would otherwise be parsed as functions and double-count the cost.
    """
    return ["callgrind_annotate", "--inclusive=no", "--auto=no",
            "--threshold=99.9", str(output)]


def callgrind_capture(work: Path, consumer: List[str], reason: str
                      ) -> Tuple[str, Optional[str], List[Dict[str, Any]], int, str, int]:
    output = work / "callgrind.out"
    rc, _out, _err, _elapsed = run_bounded(
        ["valgrind", "--tool=callgrind", "--callgrind-out-file=" + str(output),
         "--"] + consumer, timeout=CALLGRIND_TIMEOUT, check=False)
    if rc != 0:
        refuse("profile-tool-failed", "valgrind callgrind failed")
    annotate_rc, annotate, _aerr, _aelapsed = run_bounded(
        callgrind_annotate_argv(output), timeout=ANNOTATE_TIMEOUT, check=False)
    if annotate_rc != 0:
        refuse("profile-tool-failed", "callgrind_annotate failed")
    leaves = parse_callgrind_annotate(annotate.decode("utf-8", "replace"))
    total = sum(leaf["self"] for leaf in leaves)
    return ("callgrind", reason, leaves, total,
            tool_version(["valgrind", "--version"]), CALLGRIND_CAPTURES)


def run_profile(args: argparse.Namespace) -> None:
    consumer = consumer_command(args)
    if args.dry_run:
        work = Path(args.work_dir) if args.work_dir else Path(args.build_dir) / \
            "phase69-profile-work"
        perf = ["perf", "record", "-g", "--call-graph", "dwarf",
                "-o", str(work / "perf.data"), "--"] + consumer
        print("consumer: " + " ".join(consumer))
        print("perf: " + " ".join(perf))
        return
    if not args.output:
        refuse("arguments-invalid", "--output is required unless --dry-run")
    host = host_identity(args.runner_image)
    build = check_build_identity(Path(args.build_dir))
    fixture_sha = sha_file(Path(args.rom))
    work = Path(args.work_dir) if args.work_dir else Path(args.build_dir) / \
        ("phase69-profile-work-%d" % os.getpid())
    work.mkdir(parents=True, exist_ok=True)
    preflight_rc, _pout, _perr, _pelapsed = run_bounded(
        consumer, timeout=PERF_TIMEOUT, check=False)
    if preflight_rc != 0:
        refuse("profile-tool-failed", "the consumer did not exit 0")
    tool, reason, leaves, total, version, captures = capture(work, consumer)
    workload = {
        "fixture_sha256": fixture_sha,
        "frames": args.runs,
        "schedule": "runs=%d,start=%d:3,a=%d:2,right=%d:2"
                    % (args.runs, args.press_run, args.a_run, args.right_run),
        "label": "profile",
    }
    receipt = build_receipt(
        tool=tool, tool_version=version, fallback_reason=reason,
        captures=captures, host=host, build=build, workload=workload,
        leaves=leaves, total_self=total)
    payload = (json.dumps(receipt, indent=2, allow_nan=False)
               + "\n").encode("utf-8")
    atomic_write_private_file(Path(args.output), payload, 0o600)
    print("phase69-profile: %s captures=%d verdict=%s leaves=%d"
          % (tool, captures, receipt["dominance"]["verdict"], len(leaves)))



# ---- CLI ---------------------------------------------------------------------


def command_parse(args: argparse.Namespace) -> None:
    text = read_regular(Path(args.input), RECEIPT_LIMIT,
                        "profile report").decode("utf-8", "replace")
    if args.tool == "perf":
        leaves = parse_perf_report(text)
        total = PERF_TOTAL_SELF
    else:
        leaves = parse_callgrind_annotate(text)
        total = sum(leaf["self"] for leaf in leaves)
    workload = {
        "fixture_sha256": args.fixture_sha,
        "frames": args.frames,
        "schedule": args.schedule,
        "label": args.label,
    }
    host = {
        "runner_image": args.runner_image,
        "arch": args.arch,
        "cpu_model": args.cpu_model,
        "kernel": args.kernel,
    }
    build = {
        "build_type": "Release",
        "c_flags_release": "-O3 -DNDEBUG -g",
        "compiler": args.compiler,
    }
    receipt = build_receipt(
        tool=args.tool, tool_version=args.tool_version,
        fallback_reason=args.fallback_reason, captures=args.captures,
        host=host, build=build, workload=workload, leaves=leaves,
        total_self=total)
    payload = (json.dumps(receipt, indent=2, allow_nan=False)
               + "\n").encode("utf-8")
    atomic_write_private_file(Path(args.output), payload, 0o600)
    print("phase69-profile: parsed %s leaves=%d verdict=%s"
          % (args.tool, len(leaves), receipt["dominance"]["verdict"]))


def command_validate(args: argparse.Namespace) -> None:
    data = read_regular(Path(args.receipt), RECEIPT_LIMIT, "profile receipt")
    receipt = strict_json_bytes(data, RECEIPT_LIMIT, "profile receipt")
    validate_receipt(receipt)
    print("phase69-profile: validate ok")


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        refuse("arguments-invalid", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase69_profile.py", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    parse = commands.add_parser(
        "parse", help="build a receipt from a captured profiler report")
    parse.add_argument("--tool", required=True, choices=TOOLS)
    parse.add_argument("--input", required=True)
    parse.add_argument("--output", required=True)
    parse.add_argument("--tool-version", required=True)
    parse.add_argument("--captures", required=True, type=int)
    parse.add_argument("--runner-image", required=True)
    parse.add_argument("--arch", required=True)
    parse.add_argument("--cpu-model", required=True)
    parse.add_argument("--kernel", required=True)
    parse.add_argument("--compiler", required=True)
    parse.add_argument("--fixture-sha", required=True)
    parse.add_argument("--frames", required=True, type=int)
    parse.add_argument("--schedule", required=True)
    parse.add_argument("--label", required=True)
    parse.add_argument("--fallback-reason", default=None)
    parse.set_defaults(func=command_parse)

    validate = commands.add_parser(
        "validate", help="validate a profile receipt (hermetic)")
    validate.add_argument("--receipt", required=True)
    validate.set_defaults(func=command_validate)

    run = commands.add_parser(
        "run", help="probe perf, fall back to callgrind, write the receipt")
    run.add_argument("--consumer", required=True)
    run.add_argument("--module", required=True)
    run.add_argument("--rom", required=True)
    run.add_argument("--facts", required=True)
    run.add_argument("--build-dir", required=True)
    run.add_argument("--runs", type=int, default=40)
    run.add_argument("--press-run", type=int, default=5)
    run.add_argument("--a-run", type=int, default=8)
    run.add_argument("--right-run", type=int, default=10)
    run.add_argument("--runner-image", required=True)
    run.add_argument("--output", default=None)
    run.add_argument("--work-dir", default=None)
    run.add_argument("--dry-run", action="store_true")
    run.set_defaults(func=run_profile)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        args.func(args)
    except Phase69Error as exc:
        print("phase69-profile: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except BenchError as exc:
        print("phase69-profile: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except Phase60Error as exc:
        print("phase69-profile: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except OSError as exc:
        print("phase69-profile: refused io-error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
