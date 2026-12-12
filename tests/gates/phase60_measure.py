#!/usr/bin/env python3
"""Portable Phase 60 Deck baseline and paired comparison receipts.

Subcommand ``baseline`` runs the bounded ``gamebloke-run`` workload on the
generated owned fixture in ABBA pairs on a Linux x86_64 host, binds the
observation to the fixture digest, build row, profile, and guest-work counters,
and writes a sanitized receipt. Subcommand ``compare`` runs the same owned
workload on a before and an after runner in ABBA pairs, requires identical
guest work, and records paired elapsed-time deltas. Subcommand ``validate``
checks a receipt against the pinned schema, key allowlist, claim ceiling, host
class, and guest-work equality.

Both receipts are characterizations of one owned workload on one host. They
carry no speed verdict, threshold, real-time, audio-quality, presentation, or
compatibility claim, and they are not a measurement of the owner Deck.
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
import stat
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase35_benchmark import (  # noqa: E402
    BenchError, read_regular, sha_file, strict_json_bytes,
)

SCHEMA = "gamebloke.phase60-baseline/1"
COMPARE_SCHEMA = "gamebloke.phase60-compare/1"
FRAME_CYCLES = 280896
REALTIME_CYCLES_PER_SECOND = 16777216
DEFAULT_PAIRS = 3
DEFAULT_FRAMES = 6
PROCESS_TIMEOUT = 30.0
RECEIPT_LIMIT = 4 * 1024 * 1024
DRIVER_OUTPUT_LIMIT = 4 * 1024 * 1024
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CREATED_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
SKIP_LINE = "SKIPPED: phase60 baseline receipt requires Linux x86_64"

PROFILE = {
    "machine": "agb",
    "boot": "direct-start",
    "bios": "none",
    "cartridge": "rom-only",
    "save": "none",
}

CEILING = {
    "kind": "characterization",
    "scope": "one owned workload on one host, not the Deck",
    "speed_verdict": None,
    "threshold": None,
    "real_time_claim": False,
    "audio_quality_claim": False,
    "presentation_claim": False,
    "compatibility_claim": False,
}

# The paired comparison is a before/after characterization of the same owned
# workload on one host. The pinned ceiling is identical in shape to the baseline
# ceiling; the scope names both binaries without naming a verdict.
COMPARE_CEILING = {
    "kind": "characterization",
    "scope": "one owned workload on one host, before and after binaries",
    "speed_verdict": None,
    "threshold": None,
    "real_time_claim": False,
    "audio_quality_claim": False,
    "presentation_claim": False,
    "compatibility_claim": False,
}

NOT_MEASURED = (
    {"id": "deck",
     "reason": "the owner Deck is a different host; this receipt is not a Deck "
               "measurement"},
    {"id": "rkanoid-fast-smoke",
     "reason": "the private rkanoid fixture is not measured here; the measured "
               "fixture is the generated owned image"},
    {"id": "audio-presentation",
     "reason": "audio presentation is not measured here"},
)
NOT_MEASURED_IDS = frozenset(item["id"] for item in NOT_MEASURED)

RECEIPT_KEYS = frozenset((
    "schema", "status", "created_utc", "host", "ceiling", "binding", "samples",
    "guest_work", "observation", "not_measured", "error"))
HOST_KEYS = frozenset(("system", "machine", "python"))
BINDING_KEYS = frozenset((
    "fixture", "profile", "build", "workload", "runner_sha256",
    "task_driver_sha256"))
FIXTURE_KEYS = frozenset(("id", "sha256", "bytes"))
PROFILE_KEYS = frozenset(PROFILE)
BUILD_KEYS = frozenset((
    "type", "compiler_id", "compiler_version", "c_flags", "c_flags_release"))
WORKLOAD_KEYS = frozenset(("frames", "cycle_budget", "video_output"))
SAMPLE_KEYS = frozenset((
    "id", "elapsed_ns", "cycles", "instructions", "frame_epoch", "frame_sha256",
    "semantic_state", "termination"))
GUEST_WORK_KEYS = frozenset((
    "cycles", "instructions", "frame_epoch", "frame_sha256", "semantic_state",
    "termination"))
OBSERVATION_KEYS = frozenset(("guest_fps", "realtime_ratio"))
STAT_KEYS = frozenset(("min", "median", "max", "spread"))
NOT_MEASURED_KEYS = frozenset(("id", "reason"))
COUNTER_FIELDS = (
    "cycles", "instructions", "frame_epoch", "frame_sha256", "semantic_state",
    "termination")

COMPARE_RECEIPT_KEYS = frozenset((
    "schema", "status", "created_utc", "ceiling", "binding", "samples",
    "guest_work", "paired_deltas", "observation", "error"))
COMPARE_BINDING_KEYS = frozenset((
    "fixture", "profile", "before_runner_sha256", "after_runner_sha256",
    "before_revision", "after_revision", "task_driver_sha256"))
COMPARE_SAMPLE_KEYS = frozenset((
    "id", "role", "elapsed_ns", "cycles", "instructions", "frame_epoch",
    "frame_sha256", "semantic_state", "termination"))
PAIRED_DELTA_KEYS = frozenset((
    "pairs", "median", "min", "max", "spread", "negative", "zero", "positive"))
PAIR_KEYS = frozenset(("pair", "before_ns", "after_ns", "delta_ns", "sign"))
COMPARE_OBSERVATION_KEYS = frozenset(("before", "after"))
ROLES = ("before", "after")

# A path-looking token is refused anywhere in a receipt: an absolute POSIX path,
# a home path, a Windows drive or backslash path, a traversal segment, or any
# token under a private/ directory.
_ABS_PATH = re.compile(
    r"(?:^|[\s=:,;(\[{'\"])(?:/|~(?=[/\\]|$)|\.[/\\]|[A-Za-z]:[\\/])")
_PRIVATE_PATH = re.compile(r"(?:^|[/\\])private[/\\]")
_BACKSLASH = re.compile(r"\\")
_TRAVERSAL = re.compile(r"(?:^|[/\\])\.\.(?:[/\\]|$)")
_ANY = object()


class Phase60Error(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise Phase60Error(code, detail)


def is_linux_x86_64() -> bool:
    return platform.system() == "Linux" and platform.machine() in ("x86_64", "AMD64")


def regular_file(path: Path, label: str) -> None:
    try:
        info = path.lstat()
    except OSError as exc:
        refuse("input-missing", "%s: %s" % (label, exc.__class__.__name__))
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        refuse("input-unsafe", "%s must be a regular non-symlink file" % label)


def atomic_write(path: Path, data: bytes) -> None:
    temp = path.with_name(path.name + ".tmp-%d" % os.getpid())
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except BaseException:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass
        raise


def read_cache(build_dir: Path) -> Dict[str, str]:
    cache = build_dir / "CMakeCache.txt"
    try:
        text = read_regular(cache, 8_000_000, "CMakeCache.txt").decode(
            "utf-8", "replace")
    except BenchError as exc:
        refuse("build-missing", "build directory has no readable CMakeCache.txt "
               "(%s)" % exc.code)
    values: Dict[str, str] = {}
    for line in text.splitlines():
        match = re.match(r"^([A-Za-z0-9_]+):[A-Z]+=(.*)$", line)
        if match:
            values[match.group(1)] = match.group(2)
    return values


def compiler_identity(compiler: str) -> Tuple[str, str]:
    if not compiler:
        refuse("build-missing", "CMAKE_C_COMPILER is not set in the build cache")
    chunks: List[bytes] = []
    for flag in ("--version", "-v"):
        try:
            completed = subprocess.run(
                [compiler, flag], capture_output=True, timeout=10.0, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            if flag == "--version":
                refuse("build-compiler-missing",
                       "the build compiler cannot be run (%s)" %
                       exc.__class__.__name__)
            continue
        chunks.append(completed.stdout or b"")
        chunks.append(completed.stderr or b"")
    text = b"\n".join(chunks).decode("utf-8", "replace")
    lowered = text.lower()
    real = os.path.realpath(compiler).lower()
    if "clang" in lowered or "clang" in real:
        compiler_id = "clang"
    elif "gcc" in lowered or "gnu" in lowered or "gcc" in real:
        compiler_id = "gcc"
    else:
        compiler_id = "unknown"
    match = re.search(r"\d+\.\d+(?:\.\d+)?", text)
    version = match.group(0) if match else "unknown"
    return compiler_id, version


def abba_order(pair_count: int) -> List[Tuple[str, str]]:
    return [("a", "b") if index % 2 == 0 else ("b", "a")
            for index in range(pair_count)]


def stats(values: Sequence[float]) -> Dict[str, float]:
    ordered = sorted(values)
    count = len(ordered)
    if count == 0:
        refuse("observation-empty", "no values to summarize")
    middle = count // 2
    median = (ordered[middle] if count % 2 == 1
              else (ordered[middle - 1] + ordered[middle]) / 2)
    return {"min": ordered[0], "median": median, "max": ordered[-1],
            "spread": ordered[-1] - ordered[0]}


def script_sha256() -> str:
    with open(Path(__file__).resolve(), "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def parse_number(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, str) or \
            re.fullmatch(r"(0x[0-9a-fA-F]+|[0-9]+)", value) is None:
        refuse("sample-malformed", "%s is not a decimal integer string" % label)
    return int(value, 16) if value.startswith("0x") else int(value, 10)


def require_object(value: Any, label: str) -> Dict[str, Any]:
    if not isinstance(value, dict):
        refuse("sample-malformed", "%s is not an object" % label)
    return value


def get_path(document: Dict[str, Any], path: Sequence[str], label: str) -> Any:
    node: Any = document
    for key in path:
        node = require_object(node, label)
        if key not in node:
            refuse("sample-malformed", "%s is missing %s" % (label, ".".join(path)))
        node = node[key]
    return node


def extract_sample(document: Dict[str, Any], sample_id: str, frames: int,
                   fixture_sha256: str) -> Dict[str, Any]:
    """Validate one bounded runner result and return its receipt row."""
    if document.get("schema") != "gamebloke.result/1":
        refuse("sample-malformed", "%s: unexpected result schema" % sample_id)
    fixture = require_object(document.get("fixture"), sample_id + ".fixture")
    if fixture.get("ran") is not True:
        refuse("sample-refused", "%s: fixture.ran is not true" % sample_id)
    if fixture.get("rom_sha256") != fixture_sha256:
        refuse("sample-refused",
               "%s: fixture.rom_sha256 differs from the fixture digest" % sample_id)
    if document.get("status") != "TIMEOUT":
        refuse("sample-refused", "%s: status is %r" %
               (sample_id, document.get("status")))
    if document.get("reason") != "cycle-budget":
        refuse("sample-refused", "%s: reason is %r" %
               (sample_id, document.get("reason")))
    if document.get("termination") != "timeout":
        refuse("sample-refused", "%s: termination is %r" %
               (sample_id, document.get("termination")))
    frame = require_object(
        get_path(document, ("phase10", "frame"), sample_id + ".phase10.frame"),
        sample_id + ".phase10.frame")
    if frame.get("state") != "valid":
        refuse("sample-refused", "%s: phase10.frame.state is %r" %
               (sample_id, frame.get("state")))
    raw_video = require_object(document.get("raw_video"), sample_id + ".raw_video")
    if raw_video.get("emitted") is not True:
        refuse("sample-refused", "%s: raw_video.emitted is not true" % sample_id)
    frame_sha256 = raw_video.get("sha256")
    if not isinstance(frame_sha256, str) or HEX64.match(frame_sha256) is None:
        refuse("sample-refused",
               "%s: raw_video.sha256 is not a lowercase SHA-256 digest" % sample_id)
    budget = parse_number(
        get_path(document, ("time", "budget_cycles"), sample_id + ".time.budget_cycles"),
        sample_id + ".time.budget_cycles")
    if budget != frames * FRAME_CYCLES:
        refuse("sample-refused", "%s: time.budget_cycles is %d, expected %d" %
               (sample_id, budget, frames * FRAME_CYCLES))
    semantic = require_object(document.get("semantic"), sample_id + ".semantic")
    semantic_state = semantic.get("state")
    if not isinstance(semantic_state, str) or not semantic_state:
        refuse("sample-malformed", "%s: semantic.state is not a string" % sample_id)
    return {
        "cycles": parse_number(
            get_path(document, ("time", "cycles"), sample_id + ".time.cycles"),
            sample_id + ".time.cycles"),
        "instructions": parse_number(
            get_path(document, ("time", "instructions"),
                     sample_id + ".time.instructions"),
            sample_id + ".time.instructions"),
        "frame_epoch": parse_number(
            get_path(document, ("phase10", "frame", "epoch"),
                     sample_id + ".phase10.frame.epoch"),
            sample_id + ".phase10.frame.epoch"),
        "frame_sha256": frame_sha256,
        "semantic_state": semantic_state,
        "termination": document["termination"],
    }


def run_sample(runner: Path, fixture: Path, frames: int, video_path: Path,
               sample_id: str) -> Dict[str, Any]:
    try:
        video_path.unlink()
    except FileNotFoundError:
        pass
    except OSError as exc:
        refuse("scratch-unsafe", "%s: %s" % (sample_id, exc.__class__.__name__))
    argv = [str(runner), "--rom", str(fixture), "--frames", str(frames),
            "--video-output", str(video_path)]
    began = time.monotonic_ns()
    try:
        completed = subprocess.run(
            argv, capture_output=True, timeout=PROCESS_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        refuse("sample-timeout", "%s: the runner exceeded %.0fs" %
               (sample_id, PROCESS_TIMEOUT))
    except OSError as exc:
        refuse("sample-launch-failed",
               "%s: %s" % (sample_id, exc.__class__.__name__))
    ended = time.monotonic_ns()
    if completed.returncode not in (0, 1):
        refuse("sample-refused", "%s: runner exit %d" %
               (sample_id, completed.returncode))
    try:
        document = strict_json_bytes(
            completed.stdout, DRIVER_OUTPUT_LIMIT, sample_id + " stdout")
    except BenchError as exc:
        refuse("sample-malformed", "%s: %s" % (sample_id, exc.code))
    if not isinstance(document, dict):
        refuse("sample-malformed", "%s: output is not one JSON object" % sample_id)
    return {"id": sample_id, "elapsed_ns": ended - began, "document": document}


def build_receipt(runner: Path, fixture: Path, build_dir: Path, samples: List[Dict[str, Any]],
                  frames: int, fixture_sha256: str, fixture_bytes: int,
                  cache: Dict[str, str], compiler_id: str,
                  compiler_version: str) -> Dict[str, Any]:
    counters = [{field: sample["document"][field] for field in COUNTER_FIELDS}
                for sample in samples]
    first = counters[0]
    for index, counter in enumerate(counters[1:], 1):
        if counter != first:
            refuse("guest-work-mismatch",
                   "sample %s differs on the guest-work counters" %
                   samples[index]["id"])
    elapsed = [sample["elapsed_ns"] for sample in samples]
    guest_fps = [first["cycles"] / FRAME_CYCLES / (value / 1e9)
                 for value in elapsed]
    realtime_ratio = [first["cycles"] / REALTIME_CYCLES_PER_SECOND / (value / 1e9)
                      for value in elapsed]
    return {
        "schema": SCHEMA,
        "status": "measured",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "host": {
            "system": platform.system(),
            "machine": platform.machine(),
            "python": platform.python_version(),
        },
        "ceiling": dict(CEILING),
        "binding": {
            "fixture": {
                "id": fixture.stem,
                "sha256": fixture_sha256,
                "bytes": fixture_bytes,
            },
            "profile": dict(PROFILE),
            "build": {
                "type": cache.get("CMAKE_BUILD_TYPE", ""),
                "compiler_id": compiler_id,
                "compiler_version": compiler_version,
                "c_flags": cache.get("CMAKE_C_FLAGS", ""),
                "c_flags_release": cache.get("CMAKE_C_FLAGS_RELEASE", ""),
            },
            "workload": {
                "frames": frames,
                "cycle_budget": frames * FRAME_CYCLES,
                "video_output": "not-retained",
            },
            "runner_sha256": sha_file(runner),
            "task_driver_sha256": script_sha256(),
        },
        "samples": [
            {"id": sample["id"], "elapsed_ns": sample["elapsed_ns"],
             **{field: sample["document"][field] for field in COUNTER_FIELDS}}
            for sample in samples
        ],
        "guest_work": dict(first),
        "observation": {
            "guest_fps": stats(guest_fps),
            "realtime_ratio": stats(realtime_ratio),
        },
        "not_measured": [dict(item) for item in NOT_MEASURED],
        "error": None,
    }


def baseline_command(args: argparse.Namespace) -> int:
    if not is_linux_x86_64():
        print(SKIP_LINE)
        return 0
    runner = Path(args.runner)
    fixture = Path(args.fixture)
    build_dir = Path(args.build_dir)
    output = Path(args.output)
    regular_file(runner, "runner")
    regular_file(fixture, "fixture")
    if not build_dir.is_dir():
        refuse("build-missing", "build directory is missing")
    cache = read_cache(build_dir)
    if cache.get("CMAKE_BUILD_TYPE") != "Release":
        refuse("build-not-release", "CMAKE_BUILD_TYPE is %r" %
               cache.get("CMAKE_BUILD_TYPE"))
    for key in ("CMAKE_C_FLAGS", "CMAKE_C_FLAGS_RELEASE"):
        if key not in cache:
            refuse("build-missing", "%s is not set in the build cache" % key)
    compiler_id, compiler_version = compiler_identity(
        cache.get("CMAKE_C_COMPILER", ""))
    fixture_data = read_regular(fixture, 16_000_000, "fixture")
    fixture_sha256 = hashlib.sha256(fixture_data).hexdigest()
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        scratch = output.parent / "scratch"
        scratch.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    samples: List[Dict[str, Any]] = []
    for pair_index, slots in enumerate(abba_order(args.pairs)):
        for slot in slots:
            sample_id = "pair%d-%s" % (pair_index, slot)
            video_path = scratch / (sample_id + ".bin")
            sample = run_sample(runner, fixture, args.frames, video_path, sample_id)
            try:
                extracted = extract_sample(
                    sample["document"], sample_id, args.frames, fixture_sha256)
            finally:
                try:
                    video_path.unlink()
                except FileNotFoundError:
                    pass
            sample["document"] = extracted
            samples.append(sample)
    receipt = build_receipt(runner, fixture, build_dir, samples, args.frames,
                            fixture_sha256, len(fixture_data), cache,
                            compiler_id, compiler_version)
    # A receipt that would fail validation is never written.
    validate_receipt(receipt)
    payload = (json.dumps(receipt, indent=2, allow_nan=False) + "\n").encode("utf-8")
    try:
        atomic_write(output, payload)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    print("phase60-measure: measured samples=%d guest_work=equal" % len(samples))
    return 0


def observation_stats(cycles: int, samples: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    elapsed = [sample["elapsed_ns"] for sample in samples]
    guest_fps = [cycles / FRAME_CYCLES / (value / 1e9) for value in elapsed]
    realtime_ratio = [cycles / REALTIME_CYCLES_PER_SECOND / (value / 1e9)
                      for value in elapsed]
    return {"guest_fps": stats(guest_fps),
            "realtime_ratio": stats(realtime_ratio)}


def delta_sign(value: int) -> int:
    return (value > 0) - (value < 0)


def build_compare_receipt(samples: List[Dict[str, Any]], pair_count: int,
                          fixture: Path, fixture_sha256: str,
                          fixture_bytes: int, before_runner_sha256: str,
                          after_runner_sha256: str, before_revision: str,
                          after_revision: str) -> Dict[str, Any]:
    counters = [{field: sample["document"][field] for field in COUNTER_FIELDS}
                for sample in samples]
    first = counters[0]
    for index, counter in enumerate(counters[1:], 1):
        if counter != first:
            refuse("guest-work-mismatch",
                   "sample %s differs on the guest-work counters" %
                   samples[index]["id"])
    elapsed = {(sample["pair"], sample["role"]): sample["elapsed_ns"]
               for sample in samples}
    pairs = []
    deltas = []
    for pair_index in range(pair_count):
        before_ns = elapsed[(pair_index, "before")]
        after_ns = elapsed[(pair_index, "after")]
        delta = after_ns - before_ns
        deltas.append(delta)
        pairs.append({"pair": pair_index, "before_ns": before_ns,
                      "after_ns": after_ns, "delta_ns": delta,
                      "sign": delta_sign(delta)})
    spread = stats(deltas)
    by_role = {role: [sample for sample in samples if sample["role"] == role]
               for role in ROLES}
    return {
        "schema": COMPARE_SCHEMA,
        "status": "measured",
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "ceiling": dict(COMPARE_CEILING),
        "binding": {
            "fixture": {
                "id": fixture.stem,
                "sha256": fixture_sha256,
                "bytes": fixture_bytes,
            },
            "profile": dict(PROFILE),
            "before_runner_sha256": before_runner_sha256,
            "after_runner_sha256": after_runner_sha256,
            "before_revision": before_revision,
            "after_revision": after_revision,
            "task_driver_sha256": script_sha256(),
        },
        "samples": [
            {"id": sample["id"], "role": sample["role"],
             "elapsed_ns": sample["elapsed_ns"],
             **{field: sample["document"][field] for field in COUNTER_FIELDS}}
            for sample in samples
        ],
        "guest_work": dict(first),
        "paired_deltas": {
            "pairs": pairs,
            "median": spread["median"], "min": spread["min"],
            "max": spread["max"], "spread": spread["spread"],
            "negative": sum(1 for delta in deltas if delta < 0),
            "zero": sum(1 for delta in deltas if delta == 0),
            "positive": sum(1 for delta in deltas if delta > 0),
        },
        "observation": {
            "before": observation_stats(first["cycles"], by_role["before"]),
            "after": observation_stats(first["cycles"], by_role["after"]),
        },
        "error": None,
    }


def compare_command(args: argparse.Namespace) -> int:
    before_runner = Path(args.before_runner)
    after_runner = Path(args.after_runner)
    fixture = Path(args.fixture)
    output = Path(args.output)
    regular_file(before_runner, "before runner")
    regular_file(after_runner, "after runner")
    regular_file(fixture, "fixture")
    if not isinstance(args.before_revision, str) or \
            not args.before_revision.strip():
        refuse("binding-missing", "before revision is empty")
    if not isinstance(args.after_revision, str) or \
            not args.after_revision.strip():
        refuse("binding-missing", "after revision is empty")
    fixture_data = read_regular(fixture, 16_000_000, "fixture")
    fixture_sha256 = hashlib.sha256(fixture_data).hexdigest()
    before_runner_sha256 = sha_file(before_runner)
    after_runner_sha256 = sha_file(after_runner)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        scratch = output.parent / "scratch"
        scratch.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    samples: List[Dict[str, Any]] = []
    for pair_index, slots in enumerate(abba_order(args.pairs)):
        for slot in slots:
            role = "before" if slot == "a" else "after"
            runner = before_runner if role == "before" else after_runner
            sample_id = "pair%d-%s" % (pair_index, role)
            video_path = scratch / (sample_id + ".bin")
            sample = run_sample(runner, fixture, args.frames, video_path,
                                sample_id)
            try:
                extracted = extract_sample(
                    sample["document"], sample_id, args.frames, fixture_sha256)
            finally:
                try:
                    video_path.unlink()
                except FileNotFoundError:
                    pass
            samples.append({"id": sample_id, "pair": pair_index, "role": role,
                            "elapsed_ns": sample["elapsed_ns"],
                            "document": extracted})
    receipt = build_compare_receipt(
        samples, args.pairs, fixture, fixture_sha256, len(fixture_data),
        before_runner_sha256, after_runner_sha256, args.before_revision,
        args.after_revision)
    # A receipt that would fail validation is never written.
    validate_receipt(receipt)
    payload = (json.dumps(receipt, indent=2, allow_nan=False) + "\n").encode("utf-8")
    try:
        atomic_write(output, payload)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    print("phase60-measure: compared pairs=%d guest_work=equal" % args.pairs)
    return 0


def scan_paths(value: Any, where: str = "") -> None:
    """Refuse a path-looking token anywhere in the receipt."""
    if isinstance(value, dict):
        for key, item in value.items():
            scan_paths(key, where + "<key>")
            scan_paths(item, where + str(key) + ".")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            scan_paths(item, "%s[%d]." % (where, index))
    elif isinstance(value, str):
        for pattern in (_ABS_PATH, _PRIVATE_PATH, _BACKSLASH, _TRAVERSAL):
            if pattern.search(value) is not None:
                refuse("receipt-path-escape",
                       "%s contains a path-like token" % where.rstrip("."))


def check_keys(node: Any, allowed: frozenset, where: str) -> None:
    if not isinstance(node, dict):
        refuse("receipt-malformed", "%s is not an object" % (where or "receipt"))
    for key in sorted(node):
        if key not in allowed:
            refuse("receipt-malformed", "unknown key %s%s" % (where, key))


def need(parent: Any, key: str, kind: Any, where: str) -> Any:
    name = where + key
    if not isinstance(parent, dict) or key not in parent:
        refuse("receipt-malformed", "missing key %s" % name)
    value = parent[key]
    if kind is _ANY:
        return value
    if kind is bool:
        if not isinstance(value, bool):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
    elif kind is int:
        if isinstance(value, bool) or not isinstance(value, int):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
    elif kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
    elif kind == "hex":
        if not isinstance(value, str) or HEX64.match(value) is None:
            refuse("receipt-malformed",
                   "key %s is not a lowercase SHA-256 digest" % name)
    else:
        if not isinstance(value, kind) or isinstance(value, bool):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
    return value


def check_ceiling(ceiling: Any, pinned: Dict[str, Any]) -> None:
    if not isinstance(ceiling, dict):
        refuse("receipt-malformed", "ceiling is not an object")
    for key in sorted(set(ceiling) | set(pinned)):
        if key not in ceiling or key not in pinned or \
                type(ceiling[key]) is not type(pinned[key]) or \
                ceiling[key] != pinned[key]:
            refuse("receipt-ceiling-violated",
                   "ceiling.%s differs from the pinned ceiling" % key)


def check_stat_object(value: Any, where: str) -> None:
    check_keys(value, STAT_KEYS, where)
    for key in sorted(STAT_KEYS):
        number = need(value, key, "number", where)
        if not math.isfinite(float(number)) or number < 0:
            refuse("receipt-malformed",
                   "%s%s is not a finite nonnegative number" % (where, key))


def check_counters(counters: Sequence[Dict[str, Any]], where: str) -> Dict[str, Any]:
    first = counters[0]
    for index, counter in enumerate(counters[1:], 1):
        if counter != first:
            refuse("receipt-guest-work-mismatch",
                   "%s[%d] differs on the guest-work counters" % (where, index))
    return first


def validate_receipt(receipt: Any) -> Dict[str, Any]:
    """Check a receipt and return a summary; raise Phase60Error on refusal."""
    if not isinstance(receipt, dict):
        refuse("receipt-malformed", "receipt is not an object")
    schema = receipt.get("schema")
    if schema == SCHEMA:
        return validate_baseline_receipt(receipt)
    if schema == COMPARE_SCHEMA:
        return validate_compare_receipt(receipt)
    refuse("receipt-schema-mismatch",
           "schema is not %s or %s" % (SCHEMA, COMPARE_SCHEMA))


def validate_baseline_receipt(receipt: Dict[str, Any]) -> Dict[str, Any]:
    scan_paths(receipt)
    check_keys(receipt, RECEIPT_KEYS, "")
    if need(receipt, "status", str, "") != "measured":
        refuse("receipt-not-measured", "status is not measured")
    created = need(receipt, "created_utc", str, "")
    if CREATED_UTC.match(created) is None:
        refuse("receipt-malformed", "created_utc is not a UTC timestamp")

    host = need(receipt, "host", dict, "")
    check_keys(host, HOST_KEYS, "host.")
    if need(host, "system", str, "host.") != "Linux":
        refuse("receipt-host-unsupported", "host.system is not Linux")
    if need(host, "machine", str, "host.") not in ("x86_64", "AMD64"):
        refuse("receipt-host-unsupported", "host.machine is not x86_64 or AMD64")
    need(host, "python", str, "host.")

    check_ceiling(need(receipt, "ceiling", dict, ""), CEILING)

    binding = need(receipt, "binding", dict, "")
    check_keys(binding, BINDING_KEYS, "binding.")
    fixture = need(binding, "fixture", dict, "binding.")
    check_keys(fixture, FIXTURE_KEYS, "binding.fixture.")
    if not need(fixture, "id", str, "binding.fixture."):
        refuse("receipt-malformed", "binding.fixture.id is empty")
    need(fixture, "sha256", "hex", "binding.fixture.")
    if need(fixture, "bytes", int, "binding.fixture.") <= 0:
        refuse("receipt-malformed", "binding.fixture.bytes is not positive")
    profile = need(binding, "profile", dict, "binding.")
    check_keys(profile, PROFILE_KEYS, "binding.profile.")
    for key, expected in PROFILE.items():
        if profile.get(key) != expected:
            refuse("receipt-malformed", "binding.profile.%s is not %r" %
                   (key, expected))
    build = need(binding, "build", dict, "binding.")
    check_keys(build, BUILD_KEYS, "binding.build.")
    for key in sorted(BUILD_KEYS):
        need(build, key, str, "binding.build.")
    if build["type"] != "Release":
        refuse("receipt-malformed", "binding.build.type is not Release")
    workload = need(binding, "workload", dict, "binding.")
    check_keys(workload, WORKLOAD_KEYS, "binding.workload.")
    frames = need(workload, "frames", int, "binding.workload.")
    if frames <= 0:
        refuse("receipt-malformed", "binding.workload.frames is not positive")
    if need(workload, "cycle_budget", int, "binding.workload.") != \
            frames * FRAME_CYCLES:
        refuse("receipt-malformed",
               "binding.workload.cycle_budget is not frames times %d" % FRAME_CYCLES)
    if need(workload, "video_output", str, "binding.workload.") != "not-retained":
        refuse("receipt-malformed",
               "binding.workload.video_output is not not-retained")
    need(binding, "runner_sha256", "hex", "binding.")
    need(binding, "task_driver_sha256", "hex", "binding.")

    samples = need(receipt, "samples", list, "")
    if not samples:
        refuse("receipt-empty-samples", "samples is empty")
    counters: List[Dict[str, Any]] = []
    for index, row in enumerate(samples):
        where = "samples[%d]." % index
        check_keys(row, SAMPLE_KEYS, where)
        if not need(row, "id", str, where):
            refuse("receipt-malformed", "%sid is empty" % where)
        need(row, "elapsed_ns", int, where)
        counter = {
            "cycles": need(row, "cycles", int, where),
            "instructions": need(row, "instructions", int, where),
            "frame_epoch": need(row, "frame_epoch", int, where),
            "frame_sha256": need(row, "frame_sha256", "hex", where),
            "semantic_state": need(row, "semantic_state", str, where),
            "termination": need(row, "termination", str, where),
        }
        counters.append(counter)
    first = check_counters(counters, "samples")

    guest_work = need(receipt, "guest_work", dict, "")
    check_keys(guest_work, GUEST_WORK_KEYS, "guest_work.")
    expected_guest = {
        "cycles": need(guest_work, "cycles", int, "guest_work."),
        "instructions": need(guest_work, "instructions", int, "guest_work."),
        "frame_epoch": need(guest_work, "frame_epoch", int, "guest_work."),
        "frame_sha256": need(guest_work, "frame_sha256", "hex", "guest_work."),
        "semantic_state": need(guest_work, "semantic_state", str, "guest_work."),
        "termination": need(guest_work, "termination", str, "guest_work."),
    }
    if expected_guest != first:
        refuse("receipt-guest-work-mismatch",
               "guest_work differs from the samples")

    observation = need(receipt, "observation", dict, "")
    check_keys(observation, OBSERVATION_KEYS, "observation.")
    for name in sorted(OBSERVATION_KEYS):
        entry = need(observation, name, dict, "observation.")
        check_keys(entry, STAT_KEYS, "observation.%s." % name)
        for key in sorted(STAT_KEYS):
            value = need(entry, key, "number", "observation.%s." % name)
            if not math.isfinite(float(value)) or value < 0:
                refuse("receipt-malformed",
                       "observation.%s.%s is not a finite nonnegative number" %
                       (name, key))

    not_measured = need(receipt, "not_measured", list, "")
    ids = set()
    for index, item in enumerate(not_measured):
        where = "not_measured[%d]." % index
        check_keys(item, NOT_MEASURED_KEYS, where)
        item_id = need(item, "id", str, where)
        if not item_id:
            refuse("receipt-malformed", "%sid is empty" % where)
        if not need(item, "reason", str, where):
            refuse("receipt-malformed", "%sreason is empty" % where)
        ids.add(item_id)
    if ids != NOT_MEASURED_IDS:
        refuse("receipt-malformed",
               "not_measured does not name exactly the Deck, the private "
               "rkanoid fixture, and audio presentation")

    if need(receipt, "error", _ANY, "") is not None:
        refuse("receipt-malformed", "error is not null")

    return {"status": "measured", "samples": len(samples),
            "guest_work": dict(first)}


def validate_compare_receipt(receipt: Dict[str, Any]) -> Dict[str, Any]:
    scan_paths(receipt)
    check_keys(receipt, COMPARE_RECEIPT_KEYS, "")
    if need(receipt, "status", str, "") != "measured":
        refuse("receipt-not-measured", "status is not measured")
    created = need(receipt, "created_utc", str, "")
    if CREATED_UTC.match(created) is None:
        refuse("receipt-malformed", "created_utc is not a UTC timestamp")
    check_ceiling(need(receipt, "ceiling", dict, ""), COMPARE_CEILING)

    binding = need(receipt, "binding", dict, "")
    check_keys(binding, COMPARE_BINDING_KEYS, "binding.")
    fixture = need(binding, "fixture", dict, "binding.")
    check_keys(fixture, FIXTURE_KEYS, "binding.fixture.")
    if not need(fixture, "id", str, "binding.fixture."):
        refuse("receipt-malformed", "binding.fixture.id is empty")
    need(fixture, "sha256", "hex", "binding.fixture.")
    if need(fixture, "bytes", int, "binding.fixture.") <= 0:
        refuse("receipt-malformed", "binding.fixture.bytes is not positive")
    profile = need(binding, "profile", dict, "binding.")
    check_keys(profile, PROFILE_KEYS, "binding.profile.")
    for key, expected in PROFILE.items():
        if profile.get(key) != expected:
            refuse("receipt-malformed", "binding.profile.%s is not %r" %
                   (key, expected))
    for key in ("before_runner_sha256", "after_runner_sha256"):
        need(binding, key, "hex", "binding.")
    for key in ("before_revision", "after_revision"):
        if not need(binding, key, str, "binding."):
            refuse("receipt-malformed", "binding.%s is empty" % key)
    need(binding, "task_driver_sha256", "hex", "binding.")

    samples = need(receipt, "samples", list, "")
    if not samples:
        refuse("receipt-empty-samples", "samples is empty")
    counters: List[Dict[str, Any]] = []
    roles = set()
    for index, row in enumerate(samples):
        where = "samples[%d]." % index
        check_keys(row, COMPARE_SAMPLE_KEYS, where)
        if not need(row, "id", str, where):
            refuse("receipt-malformed", "%sid is empty" % where)
        role = need(row, "role", str, where)
        if role not in ROLES:
            refuse("receipt-malformed", "%srole is not before or after" % where)
        roles.add(role)
        need(row, "elapsed_ns", int, where)
        counters.append({
            "cycles": need(row, "cycles", int, where),
            "instructions": need(row, "instructions", int, where),
            "frame_epoch": need(row, "frame_epoch", int, where),
            "frame_sha256": need(row, "frame_sha256", "hex", where),
            "semantic_state": need(row, "semantic_state", str, where),
            "termination": need(row, "termination", str, where),
        })
    if roles != set(ROLES):
        refuse("receipt-malformed", "samples do not cover both roles")
    first = check_counters(counters, "samples")

    guest_work = need(receipt, "guest_work", dict, "")
    check_keys(guest_work, GUEST_WORK_KEYS, "guest_work.")
    expected_guest = {
        "cycles": need(guest_work, "cycles", int, "guest_work."),
        "instructions": need(guest_work, "instructions", int, "guest_work."),
        "frame_epoch": need(guest_work, "frame_epoch", int, "guest_work."),
        "frame_sha256": need(guest_work, "frame_sha256", "hex", "guest_work."),
        "semantic_state": need(guest_work, "semantic_state", str, "guest_work."),
        "termination": need(guest_work, "termination", str, "guest_work."),
    }
    if expected_guest != first:
        refuse("receipt-guest-work-mismatch",
               "guest_work differs from the samples")

    paired = need(receipt, "paired_deltas", dict, "")
    check_keys(paired, PAIRED_DELTA_KEYS, "paired_deltas.")
    pairs = need(paired, "pairs", list, "paired_deltas.")
    if not pairs:
        refuse("receipt-malformed", "paired_deltas.pairs is empty")
    deltas: List[int] = []
    signs = {"negative": 0, "zero": 0, "positive": 0}
    for index, row in enumerate(pairs):
        where = "paired_deltas.pairs[%d]." % index
        check_keys(row, PAIR_KEYS, where)
        if need(row, "pair", int, where) != index:
            refuse("receipt-malformed", "%spair is not %d" % (where, index))
        before_ns = need(row, "before_ns", int, where)
        after_ns = need(row, "after_ns", int, where)
        delta_ns = need(row, "delta_ns", int, where)
        if delta_ns != after_ns - before_ns:
            refuse("receipt-malformed",
                   "%sdelta_ns is not after minus before" % where)
        if need(row, "sign", int, where) != delta_sign(delta_ns):
            refuse("receipt-malformed", "%ssign does not match delta_ns" % where)
        deltas.append(delta_ns)
        if delta_ns < 0:
            signs["negative"] += 1
        elif delta_ns > 0:
            signs["positive"] += 1
        else:
            signs["zero"] += 1
    if len(pairs) * 2 != len(samples):
        refuse("receipt-malformed", "paired_deltas do not pair every sample")
    summary = stats(deltas)
    for key in sorted(STAT_KEYS):
        value = need(paired, key, "number", "paired_deltas.")
        if not math.isfinite(float(value)) or value != summary[key]:
            refuse("receipt-malformed",
                   "paired_deltas.%s does not match the deltas" % key)
    for key in ("negative", "zero", "positive"):
        if need(paired, key, int, "paired_deltas.") != signs[key]:
            refuse("receipt-malformed",
                   "paired_deltas.%s does not match the deltas" % key)

    observation = need(receipt, "observation", dict, "")
    check_keys(observation, COMPARE_OBSERVATION_KEYS, "observation.")
    for role in ROLES:
        entry = need(observation, role, dict, "observation.")
        check_keys(entry, OBSERVATION_KEYS, "observation.%s." % role)
        for name in sorted(OBSERVATION_KEYS):
            check_stat_object(need(entry, name, dict,
                                   "observation.%s." % role),
                              "observation.%s.%s." % (role, name))

    if need(receipt, "error", _ANY, "") is not None:
        refuse("receipt-malformed", "error is not null")

    return {"status": "measured", "samples": len(samples),
            "guest_work": dict(first)}


def validate_command(args: argparse.Namespace) -> int:
    path = Path(args.receipt)
    try:
        raw = read_regular(path, RECEIPT_LIMIT, "receipt")
    except BenchError as exc:
        refuse("receipt-malformed", "receipt cannot be read (%s)" % exc.code)
    digest = hashlib.sha256(raw).hexdigest()
    try:
        value = strict_json_bytes(raw, RECEIPT_LIMIT, "receipt")
    except BenchError as exc:
        refuse("receipt-malformed", exc.code)
    validate_receipt(value)
    if args.expect_sha256 is not None and args.expect_sha256 != digest:
        refuse("receipt-digest-mismatch",
               "receipt digest differs from the expected digest")
    print("phase60-measure: validate ok")
    return 0


def bounded_int(low: int, high: int) -> Callable[[str], int]:
    def convert(text: str) -> int:
        try:
            value = int(text, 10)
        except ValueError:
            raise argparse.ArgumentTypeError("not an integer")
        if not low <= value <= high:
            raise argparse.ArgumentTypeError("outside %d..%d" % (low, high))
        return value
    return convert


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        refuse("arguments-invalid", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase60_measure.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    baseline = sub.add_parser(
        "baseline", help="run the portable Linux x86_64 baseline receipt")
    baseline.add_argument("--runner", required=True)
    baseline.add_argument("--fixture", required=True)
    baseline.add_argument("--build-dir", required=True)
    baseline.add_argument("--output", required=True)
    baseline.add_argument("--pairs", type=bounded_int(1, 12),
                          default=DEFAULT_PAIRS)
    baseline.add_argument("--frames", type=bounded_int(1, 120),
                          default=DEFAULT_FRAMES)
    compare = sub.add_parser(
        "compare", help="paired before/after comparison (characterization)")
    compare.add_argument("--before-runner", required=True)
    compare.add_argument("--after-runner", required=True)
    compare.add_argument("--before-revision", required=True)
    compare.add_argument("--after-revision", required=True)
    compare.add_argument("--fixture", required=True)
    compare.add_argument("--pairs", type=bounded_int(1, 12), default=6)
    compare.add_argument("--frames", type=bounded_int(1, 120), default=3)
    compare.add_argument("--output", required=True)
    validate = sub.add_parser(
        "validate", help="validate a baseline or compare receipt (hermetic)")
    validate.add_argument("--receipt", required=True)
    validate.add_argument("--expect-sha256", default=None)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "baseline":
            return baseline_command(args)
        if args.command == "compare":
            return compare_command(args)
        if args.command == "validate":
            return validate_command(args)
        refuse("arguments-invalid", "subcommand not available: %s" % (args.command,))
    except Phase60Error as exc:
        print("phase60-measure: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except BenchError as exc:
        print("phase60-measure: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
