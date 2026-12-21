#!/usr/bin/env python3
"""Phase 75 attribution profile receipt for the measured workload.

Subcommand ``run`` profiles one build with two callgrind captures of the same
input schedule at 300 and 600 frames. Because the build and the schedule are
identical, the first 300 frames cancel by integer subtraction, leaving the
300..600 measured window. This is the documented fallback window from the
Phase 75 research: a 1200-frame total capture exceeds the bounded callgrind
process timeout on the native runner, so the producer states the shorter
window rather than clamping it silently. Subcommand ``parse`` performs the
same subtraction on two captured ``callgrind_annotate --inclusive=no
--auto=no`` reports.
Subcommand ``validate`` recomputes every derived field from the receipt's own
leaves and refuses an unknown key, a path-like token, a wrong build identity, a
mismatched fixture pair, a duplicate symbol, a dominance mismatch, or a cluster
mismatch.

The receipt is a dated characterization of one owned workload on one x86_64
host built with ``-fno-inline``. Its absolute instruction counts are not
comparable to the optimized build, it carries no real-time, frontend, audio,
hardware, Deck or speed verdict claim, and arm64 and x86_64 numbers are never
pooled. ``no-dominant-cost`` is a passing verdict, never an error.

Cost unit: a leaf's ``self`` is a callgrind instruction count and ``total_self``
is the sum of the recorded leaves. ``share_ppm = self * 1000000 // total_self``,
and a leaf is dominant when ``self * 100 >= 20 * total_self``.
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
from phase69_profile import (  # noqa: E402
    callgrind_annotate_argv, dominance as phase69_dominance,
    normalize_symbol, parse_callgrind_annotate, read_cmake_cache, sort_leaves,
    tool_version as phase69_tool_version,
)

SCHEMA = "gamebloke.phase75-profile/1"
WARMUP_FRAMES = 300
MEASURED_FRAMES = 300
TOTAL_FRAMES = 600
LEAVES_MAX = 128
BAR_PERCENT = 20
RECEIPT_LIMIT = 4_000_000
CALLGRIND_TIMEOUT = 1320.0
ANNOTATE_TIMEOUT = 300.0
TOOL = "callgrind"
CLUSTERS = (
    ("ppu", "gbl_ppu_"),
    ("bus", "gbl_bus_"),
    ("cpu_loop", "gbl_cpu_"),
    ("audio", "gbl_audio_"),
)
PINNED_FIXTURES = {
    "rkanoid-fast-smoke":
        "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48",
    "owned-halt-loop":
        "fe9e44216a4cb4ec84adcd8987451cb31025b6cd8ed3b3d1592650ac503cacbe",
}
ATTRIBUTION_TOKENS = frozenset(("-O3", "-DNDEBUG", "-g", "-fno-inline"))
CEILING_TEXT = (
    "no real-time, frontend, audio, hardware, Deck or speed verdict claim; "
    "attribution counts come from the -fno-inline build and are not comparable "
    "to the optimized build; arm64 and x86_64 numbers are never pooled")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CREATED_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

RECEIPT_KEYS = frozenset((
    "schema", "created_utc", "tool", "tool_version", "captures", "host",
    "build", "workload", "dominance", "clusters", "claim"))
HOST_KEYS = frozenset(("runner_image", "arch", "cpu_model", "kernel"))
BUILD_KEYS = frozenset(("build_type", "c_flags_release", "compiler"))
WORKLOAD_KEYS = frozenset((
    "fixture_sha256", "warmup_frames", "measured_frames", "total_frames",
    "schedule", "label"))
CLUSTER_KEYS = frozenset(("mapping", "counts", "shares_ppm", "total_self"))
DOMINANCE_KEYS = frozenset((
    "bar_percent", "unit", "total_self", "verdict", "dominant_leaf", "leaves"))
LEAF_KEYS = frozenset(("symbol", "self", "share_ppm"))
CLAIM_KEYS = frozenset(("fixture_only", "host_class", "tool", "ceiling"))


class Phase75Error(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise Phase75Error(code, detail)


def subtract_leaves(total: List[Dict[str, Any]],
                    warmup: List[Dict[str, Any]]
                    ) -> Tuple[List[Dict[str, Any]], int]:
    """Return total - warmup per symbol, preserving integer self counts.

    The warm-up capture counts from process start; the total capture counts the
    same start plus the measured window. Subtracting the per-symbol integer
    ``self`` counts cancels the warm-up exactly. A negative remainder means the
    two captures did not describe the same prefix, so it is refused rather than
    clamped. Shares are recomputed from the subtracted total, never subtracted.
    """
    warm = {leaf["symbol"]: leaf["self"] for leaf in warmup}
    measured: List[Dict[str, Any]] = []
    for leaf in total:
        remaining = leaf["self"] - warm.get(leaf["symbol"], 0)
        if remaining < 0:
            refuse("receipt-subtraction-mismatch",
                   "the warm-up capture exceeds the total for %s"
                   % leaf["symbol"])
        if remaining > 0:
            measured.append({"symbol": leaf["symbol"], "self": remaining})
    grand = sum(leaf["self"] for leaf in measured)
    if grand <= 0:
        refuse("receipt-subtraction-mismatch",
               "the measured window has no positive self count")
    for leaf in measured:
        leaf["share_ppm"] = leaf["self"] * 1_000_000 // grand
    return sort_leaves(measured), grand


def cluster_counts(leaves: List[Dict[str, Any]]) -> Dict[str, int]:
    """Sum each leaf's integer self count into its symbol-prefix cluster."""
    counts = {name: 0 for name, _prefix in CLUSTERS}
    counts["other"] = 0
    for leaf in leaves:
        symbol = leaf["symbol"]
        for name, prefix in CLUSTERS:
            if symbol.startswith(prefix):
                counts[name] += leaf["self"]
                break
        else:
            counts["other"] += leaf["self"]
    return counts


def cluster_shares(leaves: List[Dict[str, Any]]
                   ) -> Tuple[Dict[str, int], Dict[str, int], int]:
    """Return raw counts, integer ppm shares, and the classified total."""
    counts = cluster_counts(leaves)
    total = sum(counts.values())
    if total <= 0:
        refuse("profile-empty-capture", "no leaf self counts to classify")
    shares = {name: count * 1_000_000 // total
              for name, count in counts.items()}
    return counts, shares, total


def build_clusters(leaves: List[Dict[str, Any]]) -> Dict[str, Any]:
    counts, shares, total = cluster_shares(leaves)
    return {
        "mapping": {name: prefix for name, prefix in CLUSTERS},
        "counts": counts,
        "shares_ppm": shares,
        "total_self": total,
    }


def dominance(leaves: List[Dict[str, Any]], total_self: int,
              captures: int) -> Dict[str, Any]:
    """Apply the one verdict rule; ``no-dominant-cost`` is a passing verdict."""
    verdict = phase69_dominance(sort_leaves(leaves), total_self, captures)
    verdict["unit"] = "instructions"
    return verdict


def pinned_claim(tool: str, fixture_sha256: str,
                 runner_image: str) -> Dict[str, str]:
    """The pinned claim recomputed from the recorded tool and workload."""
    return {
        "fixture_only": "pinned fixture sha256 %s" % fixture_sha256,
        "host_class": "%s x86_64 hosted runner" % runner_image,
        "tool": tool,
        "ceiling": CEILING_TEXT,
    }


def created_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def build_receipt(*, tool_version: str, captures: int,
                  host: Dict[str, Any], build: Dict[str, Any],
                  workload: Dict[str, Any], leaves: List[Dict[str, Any]],
                  created_utc: Optional[str] = None) -> Dict[str, Any]:
    """Build and validate a receipt from the subtracted leaves.

    The receipt keeps at most ``LEAVES_MAX`` leaves, largest first, and derives
    ``total_self`` from those recorded leaves so the cluster counts and every
    share are recomputable from the receipt alone. A dominant leaf is always in
    the kept set, so trimming cannot change the verdict.
    """
    ordered = sort_leaves(leaves)[:LEAVES_MAX]
    total = sum(leaf["self"] for leaf in ordered)
    if total <= 0:
        refuse("profile-empty-capture", "the receipt has no leaves")
    recorded = [
        {"symbol": leaf["symbol"], "self": leaf["self"],
         "share_ppm": leaf["self"] * 1_000_000 // total}
        for leaf in ordered]
    verdict = dominance(recorded, total, captures)
    receipt = {
        "schema": SCHEMA,
        "created_utc": created_utc or created_now(),
        "tool": TOOL,
        "tool_version": tool_version,
        "captures": captures,
        "host": host,
        "build": build,
        "workload": workload,
        "dominance": verdict,
        "clusters": build_clusters(recorded),
        "claim": pinned_claim(TOOL, workload["fixture_sha256"],
                              host["runner_image"]),
    }
    validate_receipt(receipt)
    return receipt


def check_keys(node: Any, allowed: frozenset, where: str) -> Dict[str, Any]:
    if not isinstance(node, dict):
        refuse("receipt-schema-mismatch",
               "%s must be an object" % (where or "receipt"))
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
    if tool != TOOL:
        refuse("receipt-schema-mismatch", "tool must be callgrind")
    need_text(doc, "tool_version", "")
    captures = need_int(doc, "captures", "", 1)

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
    missing = sorted(ATTRIBUTION_TOKENS - set(flags.split()))
    if missing:
        refuse("wrong-build-identity",
               "build.c_flags_release is missing %s" % ",".join(missing))
    need_text(build, "compiler", "build.")

    workload = check_keys(doc.get("workload"), WORKLOAD_KEYS, "workload.")
    fixture_sha = need_text(workload, "fixture_sha256", "workload.")
    if HEX64.match(fixture_sha) is None:
        refuse("receipt-schema-mismatch",
               "workload.fixture_sha256 is not a SHA-256 digest")
    if need_int(workload, "warmup_frames", "workload.", 0) != WARMUP_FRAMES:
        refuse("receipt-schema-mismatch",
               "workload.warmup_frames differs from %d" % WARMUP_FRAMES)
    if need_int(workload, "measured_frames", "workload.", 0) != MEASURED_FRAMES:
        refuse("receipt-schema-mismatch",
               "workload.measured_frames differs from %d" % MEASURED_FRAMES)
    if need_int(workload, "total_frames", "workload.", 0) != TOTAL_FRAMES:
        refuse("receipt-schema-mismatch",
               "workload.total_frames differs from %d" % TOTAL_FRAMES)
    need_text(workload, "schedule", "workload.")
    label = need_text(workload, "label", "workload.")
    if PINNED_FIXTURES.get(label) != fixture_sha:
        refuse("receipt-fixture-mismatch",
               "label %s does not name the pinned fixture digest" % label)

    dominance_doc = check_keys(doc.get("dominance"), DOMINANCE_KEYS,
                               "dominance.")
    if need_int(dominance_doc, "bar_percent", "dominance.", 1) != BAR_PERCENT:
        refuse("receipt-dominance-mismatch",
               "dominance.bar_percent differs from %d" % BAR_PERCENT)
    if dominance_doc.get("unit") != "instructions":
        refuse("receipt-dominance-mismatch",
               "dominance.unit must be instructions")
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
                   "%sshare_ppm is %d, recomputed %d"
                   % (where, share, expected))
        leaves.append({"symbol": symbol, "self": self_value,
                       "share_ppm": share})
    if not leaves:
        refuse("profile-empty-capture", "the receipt has no leaves")
    normalized = [normalize_symbol(leaf["symbol"]) for leaf in leaves]
    if len(set(normalized)) != len(normalized):
        refuse("receipt-dominance-mismatch", "duplicate leaf symbols")
    if len(leaves) > LEAVES_MAX:
        refuse("profile-too-many-leaves",
               "%d leaves exceeds the %d-leaf limit"
               % (len(leaves), LEAVES_MAX))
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

    clusters = check_keys(doc.get("clusters"), CLUSTER_KEYS, "clusters.")
    if clusters.get("mapping") != {name: prefix for name, prefix in CLUSTERS}:
        refuse("receipt-cluster-mismatch",
               "clusters.mapping is not the pinned symbol-prefix map")
    counts, shares, cluster_total = cluster_shares(leaves)
    if clusters.get("counts") != counts:
        refuse("receipt-cluster-mismatch",
               "clusters.counts are not the recomputed raw counts")
    if clusters.get("shares_ppm") != shares:
        refuse("receipt-cluster-mismatch",
               "clusters.shares_ppm are not the recomputed shares")
    if need_int(clusters, "total_self", "clusters.", 1) != cluster_total:
        refuse("receipt-cluster-mismatch",
               "clusters.total_self is not the recomputed total")
    if cluster_total != total_self:
        refuse("receipt-cluster-mismatch",
               "clusters.total_self differs from dominance.total_self")

    claim = check_keys(doc.get("claim"), CLAIM_KEYS, "claim.")
    expected_claim = pinned_claim(TOOL, fixture_sha, host["runner_image"])
    if claim != expected_claim:
        refuse("receipt-ceiling-mismatch",
               "claim is not the pinned claim for this tool and workload")

    scan_paths(doc)
    return doc


# ---- build identity and host identity ----------------------------------------


def verify_attribution_cache(cache: Dict[str, str]) -> str:
    """Check the stored build fields and return the compiler path.

    The attribution build must carry ``-fno-inline`` in addition to the Phase 69
    profile flags; a missing token is refused rather than inferred. Kept pure so
    the hermetic unit test can prove the refusal without running a compiler.
    """
    if cache.get("CMAKE_BUILD_TYPE") != "Release":
        refuse("wrong-build-identity", "CMAKE_BUILD_TYPE is not Release")
    if cache.get("CMAKE_C_FLAGS", "") != "":
        refuse("wrong-build-identity", "CMAKE_C_FLAGS is not empty")
    flags = cache.get("CMAKE_C_FLAGS_RELEASE", "")
    missing = sorted(ATTRIBUTION_TOKENS - set(flags.split()))
    if missing:
        refuse("wrong-build-identity",
               "CMAKE_C_FLAGS_RELEASE is missing %s" % ",".join(missing))
    compiler = cache.get("CMAKE_C_COMPILER", "")
    if not compiler:
        refuse("wrong-build-identity", "CMAKE_C_COMPILER is not set")
    return compiler


def check_build_identity(build_dir: Path) -> Dict[str, str]:
    cache = read_cmake_cache(build_dir)
    compiler = verify_attribution_cache(cache)
    rc, out, _err, _elapsed = run_bounded(
        [compiler, "--version"], timeout=10, output_limit=100_000, check=False)
    if rc != 0:
        refuse("wrong-build-identity",
               "the build compiler cannot report its version")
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


# ---- run ---------------------------------------------------------------------


def session_command(args: argparse.Namespace, runs: int) -> List[str]:
    return [
        args.consumer,
        "--module", args.module,
        "--rom", args.rom,
        "--facts", args.facts,
        "--runs", str(runs),
        "--label", "profile",
        "--press-run", str(args.press_run),
        "--a-run", str(args.a_run),
        "--right-run", str(args.right_run),
    ]


def runner_command(args: argparse.Namespace, frames: int) -> List[str]:
    argv = [args.consumer, "--rom", args.rom, "--frames", str(frames)]
    if args.profile:
        argv.extend(["--profile", args.profile])
    return argv


def schedule_text(args: argparse.Namespace) -> str:
    if args.module:
        return ("runs=%d,start=%d:3,a=%d:2,right=%d:2"
                % (TOTAL_FRAMES, args.press_run, args.a_run, args.right_run))
    return "frames=%d,halt-loop-no-input" % TOTAL_FRAMES


def runner_status_ok(document: Any) -> bool:
    """A HALT-loop runner may end on its documented cycle budget.

    The Phase 70 HALT-loop workload runs to its cycle budget and reports
    ``TIMEOUT`` / ``cycle-budget``; that is the measured workload, not a stop.
    Any other non-``COMPLETE`` status is a real refusal.
    """
    if not isinstance(document, dict):
        return False
    status = document.get("status")
    if status == "COMPLETE":
        return True
    return status == "TIMEOUT" and document.get("reason") == "cycle-budget"


def capture_callgrind(work: Path, argv: List[str], name: str,
                      runner_mode: bool = False) -> List[Dict[str, Any]]:
    output = work / name
    rc, out, _err, _elapsed = run_bounded(
        ["valgrind", "--tool=callgrind", "--callgrind-out-file=" + str(output),
         "--"] + argv, timeout=CALLGRIND_TIMEOUT, check=False)
    if runner_mode:
        if rc not in (0, 1):
            refuse("profile-tool-failed",
                   "valgrind callgrind failed on %s (exit %d)" % (name, rc))
        try:
            document = strict_json_bytes(out, RECEIPT_LIMIT,
                                         name + " runner output")
        except BenchError:
            refuse("profile-tool-failed",
                   "the runner produced no JSON under %s" % name)
        if not runner_status_ok(document):
            refuse("profile-tool-failed",
                   "the runner stopped under %s" % name)
    elif rc != 0:
        refuse("profile-tool-failed", "valgrind callgrind failed on %s" % name)
    annotate_rc, annotate, _aerr, _aelapsed = run_bounded(
        callgrind_annotate_argv(output), timeout=ANNOTATE_TIMEOUT, check=False)
    if annotate_rc != 0:
        refuse("profile-tool-failed",
               "callgrind_annotate failed on %s" % name)
    return parse_callgrind_annotate(annotate.decode("utf-8", "replace"))


def run_profile(args: argparse.Namespace) -> None:
    if args.module:
        if not args.facts:
            refuse("arguments-invalid", "--facts is required in session mode")
        warmup_argv = session_command(args, WARMUP_FRAMES)
        total_argv = session_command(args, TOTAL_FRAMES)
    else:
        if not args.profile:
            refuse("arguments-invalid", "--profile is required in runner mode")
        warmup_argv = runner_command(args, WARMUP_FRAMES)
        total_argv = runner_command(args, TOTAL_FRAMES)
    if args.dry_run:
        print("warmup: " + " ".join(warmup_argv))
        print("total: " + " ".join(total_argv))
        return
    if not args.output:
        refuse("arguments-invalid", "--output is required unless --dry-run")
    host = host_identity(args.runner_image)
    build = check_build_identity(Path(args.build_dir))
    actual_sha = sha_file(Path(args.rom))
    if actual_sha != args.fixture_sha256:
        refuse("receipt-fixture-mismatch",
               "the ROM digest differs from --fixture-sha256")
    work = Path(args.work_dir) if args.work_dir else Path(args.build_dir) / \
        ("phase75-profile-work-%d" % os.getpid())
    work.mkdir(parents=True, exist_ok=True)
    warmup = capture_callgrind(work, warmup_argv, "callgrind-warmup.out",
                               runner_mode=not args.module)
    total = capture_callgrind(work, total_argv, "callgrind-total.out",
                              runner_mode=not args.module)
    leaves, _grand = subtract_leaves(total, warmup)
    workload = {
        "fixture_sha256": args.fixture_sha256,
        "warmup_frames": WARMUP_FRAMES,
        "measured_frames": MEASURED_FRAMES,
        "total_frames": TOTAL_FRAMES,
        "schedule": schedule_text(args),
        "label": args.label,
    }
    receipt = build_receipt(
        tool_version=phase69_tool_version(["valgrind", "--version"]),
        captures=2, host=host, build=build, workload=workload, leaves=leaves)
    payload = (json.dumps(receipt, indent=2, allow_nan=False)
               + "\n").encode("utf-8")
    atomic_write_private_file(Path(args.output), payload, 0o600)
    print("phase75-profile: %s captures=2 verdict=%s leaves=%d"
          % (TOOL, receipt["dominance"]["verdict"], len(leaves)))


# ---- CLI ---------------------------------------------------------------------


def command_parse(args: argparse.Namespace) -> None:
    total_text = read_regular(Path(args.total), RECEIPT_LIMIT,
                              "total callgrind report").decode(
                                  "utf-8", "replace")
    warmup_text = read_regular(Path(args.warmup), RECEIPT_LIMIT,
                               "warmup callgrind report").decode(
                                   "utf-8", "replace")
    total = parse_callgrind_annotate(total_text)
    warmup = parse_callgrind_annotate(warmup_text)
    leaves, _grand = subtract_leaves(total, warmup)
    workload = {
        "fixture_sha256": args.fixture_sha,
        "warmup_frames": WARMUP_FRAMES,
        "measured_frames": MEASURED_FRAMES,
        "total_frames": TOTAL_FRAMES,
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
        "c_flags_release": args.c_flags_release,
        "compiler": args.compiler,
    }
    receipt = build_receipt(
        tool_version=args.tool_version, captures=2, host=host, build=build,
        workload=workload, leaves=leaves)
    payload = (json.dumps(receipt, indent=2, allow_nan=False)
               + "\n").encode("utf-8")
    atomic_write_private_file(Path(args.output), payload, 0o600)
    print("phase75-profile: parsed leaves=%d verdict=%s"
          % (len(leaves), receipt["dominance"]["verdict"]))


def command_validate(args: argparse.Namespace) -> None:
    data = read_regular(Path(args.receipt), RECEIPT_LIMIT, "profile receipt")
    receipt = strict_json_bytes(data, RECEIPT_LIMIT, "profile receipt")
    validate_receipt(receipt)
    print("phase75-profile: validate ok")


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        refuse("arguments-invalid", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase75_profile.py", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    parse = commands.add_parser(
        "parse", help="build a receipt from two captured callgrind reports")
    parse.add_argument("--total", required=True)
    parse.add_argument("--warmup", required=True)
    parse.add_argument("--output", required=True)
    parse.add_argument("--tool-version", required=True)
    parse.add_argument("--runner-image", required=True)
    parse.add_argument("--arch", default="x86_64")
    parse.add_argument("--cpu-model", required=True)
    parse.add_argument("--kernel", required=True)
    parse.add_argument("--compiler", required=True)
    parse.add_argument("--c-flags-release",
                       default="-O3 -DNDEBUG -g -fno-inline")
    parse.add_argument("--fixture-sha", required=True)
    parse.add_argument("--schedule", required=True)
    parse.add_argument("--label", required=True)
    parse.set_defaults(func=command_parse)

    validate = commands.add_parser(
        "validate", help="validate a profile receipt (hermetic)")
    validate.add_argument("--receipt", required=True)
    validate.set_defaults(func=command_validate)

    run = commands.add_parser(
        "run", help="run two callgrind captures, subtract, and write the receipt")
    run.add_argument("--consumer", required=True)
    run.add_argument("--module", default=None)
    run.add_argument("--rom", required=True)
    run.add_argument("--facts", default=None)
    run.add_argument("--profile", default=None)
    run.add_argument("--build-dir", required=True)
    run.add_argument("--press-run", type=int, default=5)
    run.add_argument("--a-run", type=int, default=8)
    run.add_argument("--right-run", type=int, default=10)
    run.add_argument("--label", required=True)
    run.add_argument("--fixture-sha256", required=True)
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
    except Phase75Error as exc:
        print("phase75-profile: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except BenchError as exc:
        print("phase75-profile: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except Phase60Error as exc:
        print("phase75-profile: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except OSError as exc:
        print("phase75-profile: refused io-error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
