#!/usr/bin/env python3
"""Phase 60 audio characterization on one owned workload.

Subcommand ``characterize`` runs the headless ``phase60_session`` consumer in
three configurations against the same generated owned fixture and module:
normal (accepting sink, no throttle), starved (sink accepts nothing), and slow
(accepting sink with a bounded slow-motion sleep). Each run prints one
``gamebloke.phase60-session/1`` JSON line; the script stores the three
documents under ``configurations`` and writes a sanitized
``gamebloke.phase60-audio/1`` receipt.

Subcommand ``validate`` checks a receipt against the pinned schema, the exact
key allowlist, the pinned characterization ceiling, the path rules, and the
structural counter consistency.

The receipt characterizes one owned workload on one host under a slow-motion
control. It is not the Deck and makes no audio-quality, real-time,
presentation, speed-verdict, or threshold claim.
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
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase35_benchmark import (  # noqa: E402
    BenchError, read_regular, sha_file, strict_json_bytes,
)

SCHEMA = "gamebloke.phase60-audio/1"
SESSION_SCHEMA = "gamebloke.phase60-session/1"
STATUS = "characterized"

FRAME_CYCLES = 280896
FIRST_RUN_CYCLES = 197120
CPU_HZ = 16777216
CYCLES_PER_AUDIO_FRAME = 512
QUEUE_FRAMES = 8192
AUDIO_FRAMES_PER_GUEST_FRAME = 548
DEFAULT_RUNS = 20
SLOW_THROTTLE_K = 4
RUNS_MAX = 64
THROTTLE_MAX = 16
PROCESS_TIMEOUT = 15.0
RECEIPT_LIMIT = 4 * 1024 * 1024
SESSION_LIMIT = 4 * 1024 * 1024
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CREATED_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

PROFILE = {"machine": "agb", "boot": "direct-start", "bios": "none"}

CEILING = {
    "kind": "characterization",
    "scope": "one owned workload on one host, slow-motion control only, "
             "not the Deck",
    "real_time_claim": False,
    "audio_quality_claim": False,
    "presentation_claim": False,
    "speed_verdict": None,
    "threshold": None,
}

# (name, sink_accept, throttle_k) in run order. The slow configuration uses a
# bounded multiple of the measured core time; the throttle never appears in the
# core-time counter.
CONFIGURATIONS = (
    ("normal", "all", 0),
    ("starved", "none", 0),
    ("slow", "all", SLOW_THROTTLE_K),
)

RECEIPT_KEYS = frozenset((
    "schema", "status", "created_utc", "ceiling", "binding", "configurations",
    "relationship", "error"))
BINDING_KEYS = frozenset((
    "fixture", "profile", "host", "module_sha256", "harness_sha256",
    "task_driver_sha256"))
BINDING_FIXTURE_KEYS = frozenset(("id", "sha256", "bytes"))
HOST_KEYS = frozenset(("system", "machine"))
RELATIONSHIP_KEYS = frozenset((
    "guest_cycles", "normal_ratio_ppm", "slow_ratio_ppm",
    "normal_core_duty_permille", "slow_core_duty_permille",
    "slow_wall_exceeds_core", "audio_frames_per_guest_frame", "audio_note",
    "starved_overrun_warning_seen", "starved_overrun_runs", "note"))

SESSION_KEYS = frozenset((
    "schema", "label", "build", "fixture", "profile", "schedule",
    "deterministic", "audio", "observation", "samples"))
BUILD_KEYS = frozenset(("core_version",))
SESSION_FIXTURE_KEYS = frozenset(("image_sha256", "bytes"))
PROFILE_KEYS = frozenset(PROFILE)
SCHEDULE_KEYS = frozenset(("runs", "sink_accept", "throttle_k"))
DETERMINISTIC_KEYS = frozenset(("frames_delivered", "guest_cycles_derived"))
AUDIO_KEYS = frozenset((
    "produced_derived", "offered_total", "consumed", "queued_end",
    "overrun_runs", "overrun_warning_seen", "single_sample_calls"))
OBSERVATION_KEYS = frozenset((
    "clock", "wall_ns", "core_run_ns", "core_duty_permille", "ratio_ppm"))
SESSION_SAMPLE_KEYS = frozenset((
    "run", "frame_sha256", "audio_offered", "audio_accepted", "wall_ns",
    "core_ns"))

# A path-looking token is refused anywhere in a receipt: an absolute POSIX path,
# a home path, a Windows drive or backslash path, a traversal segment, or any
# token under a private/ directory.
_ABS_PATH = re.compile(
    r"(?:^|[\s=:,;(\[{'\"])(?:/|~(?=[/\\]|$)|\.[/\\]|[A-Za-z]:[\\/])")
_PRIVATE_PATH = re.compile(r"(?:^|[/\\])private[/\\]")
_BACKSLASH = re.compile(r"\\")
_TRAVERSAL = re.compile(r"(?:^|[/\\])\.\.(?:[/\\]|$)")
_ANY = object()


class Phase60AudioError(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise Phase60AudioError(code, detail)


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


def script_sha256() -> str:
    with open(Path(__file__).resolve(), "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def guest_cycles(runs: int) -> int:
    return FIRST_RUN_CYCLES + (runs - 1) * FRAME_CYCLES


def expected_ratio_ppm(cycles: int, wall_ns: int) -> float:
    guest_ns = float(cycles) * 1e9 / float(CPU_HZ)
    return guest_ns / float(wall_ns) * 1e6


def expected_duty_permille(core_ns: int, wall_ns: int) -> int:
    return min(1000, core_ns * 1000 // wall_ns)


# --------------------------------------------------------------- validation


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
    elif kind == "hex":
        if not isinstance(value, str) or HEX64.match(value) is None:
            refuse("receipt-malformed",
                   "key %s is not a lowercase SHA-256 digest" % name)
    else:
        if not isinstance(value, kind) or isinstance(value, bool):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
    return value


def bounded(value: int, low: int, high: int, label: str) -> int:
    if value < low or value > high:
        refuse("receipt-malformed",
               "%s is outside %d..%d" % (label, low, high))
    return value


def check_ceiling(ceiling: Any) -> None:
    if not isinstance(ceiling, dict):
        refuse("receipt-malformed", "ceiling is not an object")
    for key in sorted(set(ceiling) | set(CEILING)):
        if key not in ceiling or key not in CEILING or \
                type(ceiling[key]) is not type(CEILING[key]) or \
                ceiling[key] != CEILING[key]:
            refuse("receipt-ceiling-violated",
                   "ceiling.%s differs from the pinned ceiling" % key)


def check_profile(profile: Any, where: str) -> None:
    check_keys(profile, PROFILE_KEYS, where)
    for key, value in PROFILE.items():
        if profile.get(key) != value:
            refuse("receipt-malformed",
                   "%s%s is not %r" % (where, key, value))


def check_session_document(document: Any, where: str) -> Dict[str, Any]:
    """Validate one harness JSON line and return it unchanged."""
    check_keys(document, SESSION_KEYS, where)
    if need(document, "schema", str, where) != SESSION_SCHEMA:
        refuse("receipt-malformed",
               "%sschema is not %s" % (where, SESSION_SCHEMA))
    if not need(document, "label", str, where):
        refuse("receipt-malformed", "%slabel is empty" % where)

    build = need(document, "build", dict, where)
    check_keys(build, BUILD_KEYS, where + "build.")
    need(build, "core_version", str, where + "build.")

    fixture = need(document, "fixture", dict, where)
    check_keys(fixture, SESSION_FIXTURE_KEYS, where + "fixture.")
    need(fixture, "image_sha256", "hex", where + "fixture.")
    if need(fixture, "bytes", int, where + "fixture.") <= 0:
        refuse("receipt-malformed", "%sfixture.bytes is not positive" % where)

    check_profile(need(document, "profile", dict, where), where + "profile.")

    schedule = need(document, "schedule", dict, where)
    check_keys(schedule, SCHEDULE_KEYS, where + "schedule.")
    runs = bounded(need(schedule, "runs", int, where + "schedule."), 1, RUNS_MAX,
                   where + "schedule.runs")
    if need(schedule, "sink_accept", str, where + "schedule.") not in \
            ("all", "none"):
        refuse("receipt-malformed",
               "%sschedule.sink_accept is not all or none" % where)
    bounded(need(schedule, "throttle_k", int, where + "schedule."), 0,
            THROTTLE_MAX, where + "schedule.throttle_k")

    deterministic = need(document, "deterministic", dict, where)
    check_keys(deterministic, DETERMINISTIC_KEYS, where + "deterministic.")
    frames = need(deterministic, "frames_delivered", int,
                  where + "deterministic.")
    if frames != runs:
        refuse("receipt-malformed",
               "%sdeterministic.frames_delivered is not the run count" % where)
    cycles = need(deterministic, "guest_cycles_derived", int,
                  where + "deterministic.")
    if cycles != guest_cycles(runs):
        refuse("receipt-malformed",
               "%sdeterministic.guest_cycles_derived is not the derived "
               "run cadence" % where)

    audio = need(document, "audio", dict, where)
    check_keys(audio, AUDIO_KEYS, where + "audio.")
    produced = need(audio, "produced_derived", int, where + "audio.")
    if produced != cycles // CYCLES_PER_AUDIO_FRAME:
        refuse("receipt-malformed",
               "%saudio.produced_derived is not guest cycles over %d" %
               (where, CYCLES_PER_AUDIO_FRAME))
    offered = need(audio, "offered_total", int, where + "audio.")
    consumed = need(audio, "consumed", int, where + "audio.")
    queued = need(audio, "queued_end", int, where + "audio.")
    if consumed > offered:
        refuse("receipt-malformed",
               "%saudio.consumed exceeds offered_total" % where)
    if offered > produced:
        refuse("receipt-malformed",
               "%saudio.offered_total exceeds produced_derived" % where)
    if queued != offered - consumed:
        refuse("receipt-malformed",
               "%saudio.queued_end is not offered_total minus consumed" % where)
    overrun_runs = bounded(need(audio, "overrun_runs", int, where + "audio."),
                           0, runs, where + "audio.overrun_runs")
    need(audio, "overrun_warning_seen", bool, where + "audio.")
    need(audio, "single_sample_calls", int, where + "audio.")

    observation = need(document, "observation", dict, where)
    check_keys(observation, OBSERVATION_KEYS, where + "observation.")
    if need(observation, "clock", str, where + "observation.") != \
            "CLOCK_MONOTONIC":
        refuse("receipt-malformed",
               "%sobservation.clock is not CLOCK_MONOTONIC" % where)
    wall_ns = need(observation, "wall_ns", int, where + "observation.")
    core_ns = need(observation, "core_run_ns", int, where + "observation.")
    duty = need(observation, "core_duty_permille", int,
                where + "observation.")
    ratio = need(observation, "ratio_ppm", int, where + "observation.")
    if wall_ns <= 0 or core_ns <= 0:
        refuse("receipt-malformed",
               "%sobservation timing counters are not positive" % where)
    if core_ns > wall_ns:
        refuse("receipt-malformed",
               "%sobservation.core_run_ns exceeds wall_ns" % where)
    if duty != expected_duty_permille(core_ns, wall_ns):
        refuse("receipt-malformed",
               "%sobservation.core_duty_permille is not core over wall" % where)
    if abs(ratio - expected_ratio_ppm(cycles, wall_ns)) > 1.0:
        refuse("receipt-malformed",
               "%sobservation.ratio_ppm is not guest time over wall time" %
               where)

    samples = need(document, "samples", list, where)
    if len(samples) != runs:
        refuse("receipt-malformed",
               "%ssamples does not have one row per run" % where)
    accepted_sum = 0
    offered_sum = 0
    core_sum = 0
    wall_sum = 0
    offered_runs = 0
    for index, row in enumerate(samples):
        row_where = "%ssamples[%d]." % (where, index)
        check_keys(row, SESSION_SAMPLE_KEYS, row_where)
        if need(row, "run", int, row_where) != index + 1:
            refuse("receipt-malformed",
                   "%ssamples[%d].run is not %d" % (where, index, index + 1))
        digest = need(row, "frame_sha256", str, row_where)
        if digest and HEX64.match(digest) is None:
            refuse("receipt-malformed",
                   "%ssamples[%d].frame_sha256 is not a digest" %
                   (where, index))
        row_offered = need(row, "audio_offered", int, row_where)
        row_accepted = need(row, "audio_accepted", int, row_where)
        row_wall = need(row, "wall_ns", int, row_where)
        row_core = need(row, "core_ns", int, row_where)
        if row_accepted > row_offered:
            refuse("receipt-malformed",
                   "%ssamples[%d].audio_accepted exceeds audio_offered" %
                   (where, index))
        if row_core > row_wall:
            refuse("receipt-malformed",
                   "%ssamples[%d].core_ns exceeds wall_ns" % (where, index))
        if row_offered == QUEUE_FRAMES:
            offered_runs += 1
        accepted_sum += row_accepted
        offered_sum += row_offered
        core_sum += row_core
        wall_sum += row_wall
    if accepted_sum != consumed:
        refuse("receipt-malformed",
               "%ssamples do not sum to audio.consumed" % where)
    if offered_sum < offered:
        refuse("receipt-malformed",
               "%ssamples do not sum to audio.offered_total" % where)
    if core_sum != core_ns:
        refuse("receipt-malformed",
               "%ssamples do not sum to observation.core_run_ns" % where)
    if wall_sum > wall_ns:
        refuse("receipt-malformed",
               "%ssamples sum past observation.wall_ns" % where)
    if offered_runs != overrun_runs:
        refuse("receipt-malformed",
               "%saudio.overrun_runs does not match the full-queue runs" % where)
    return document


def check_configurations(configurations: Any) -> Dict[str, Dict[str, Any]]:
    """Validate the three configurations and their cross-configuration facts."""
    names = {name for name, _, _ in CONFIGURATIONS}
    if not isinstance(configurations, dict) or set(configurations) != names:
        refuse("receipt-malformed",
               "configurations does not name exactly normal, starved, and slow")
    documents: Dict[str, Dict[str, Any]] = {}
    for name, sink, throttle in CONFIGURATIONS:
        document = check_session_document(
            configurations[name], "configurations.%s." % name)
        schedule = document["schedule"]
        if document["label"] != name:
            refuse("receipt-malformed",
                   "configurations.%s.label is not %s" % (name, name))
        if schedule["sink_accept"] != sink or schedule["throttle_k"] != throttle:
            refuse("receipt-malformed",
                   "configurations.%s does not carry its control flags" % name)
        documents[name] = document

    cycles = {document["deterministic"]["guest_cycles_derived"]
              for document in documents.values()}
    if len(cycles) != 1:
        refuse("configuration-inconsistent",
               "the configurations do not share the same guest cycles")
    for name, document in documents.items():
        audio = document["audio"]
        if audio["offered_total"] <= 0:
            refuse("configuration-inconsistent",
                   "configurations.%s offered no audio frames" % name)
        if document["observation"]["ratio_ppm"] <= 0:
            refuse("configuration-inconsistent",
                   "configurations.%s reported a non-positive ratio" % name)

    normal = documents["normal"]
    if normal["audio"]["consumed"] != normal["audio"]["offered_total"] or \
            normal["audio"]["queued_end"] != 0:
        refuse("configuration-inconsistent",
               "the normal configuration did not consume its whole queue")
    starved = documents["starved"]
    if starved["audio"]["consumed"] != 0 or \
            starved["audio"]["queued_end"] != \
            starved["audio"]["offered_total"] or \
            starved["audio"]["queued_end"] <= 0:
        refuse("configuration-inconsistent",
               "the starved configuration did not leave a positive backlog")
    slow = documents["slow"]
    if slow["observation"]["wall_ns"] <= slow["observation"]["core_run_ns"]:
        refuse("configuration-inconsistent",
               "the slow-motion wall time does not exceed core time")
    if slow["observation"]["ratio_ppm"] >= normal["observation"]["ratio_ppm"]:
        refuse("configuration-inconsistent",
               "the slow-motion ratio is not below the normal ratio")
    return documents


def build_relationship(documents: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    normal = documents["normal"]
    starved = documents["starved"]
    slow = documents["slow"]
    return {
        "guest_cycles": normal["deterministic"]["guest_cycles_derived"],
        "normal_ratio_ppm": normal["observation"]["ratio_ppm"],
        "slow_ratio_ppm": slow["observation"]["ratio_ppm"],
        "normal_core_duty_permille": normal["observation"][
            "core_duty_permille"],
        "slow_core_duty_permille": slow["observation"]["core_duty_permille"],
        "slow_wall_exceeds_core":
            slow["observation"]["wall_ns"] > slow["observation"]["core_run_ns"],
        "audio_frames_per_guest_frame": AUDIO_FRAMES_PER_GUEST_FRAME,
        "audio_note": "the exact cadence is %d guest cycles per %d-cycle "
                      "sample" % (FRAME_CYCLES, CYCLES_PER_AUDIO_FRAME),
        "starved_overrun_warning_seen":
            starved["audio"]["overrun_warning_seen"],
        "starved_overrun_runs": starved["audio"]["overrun_runs"],
        "note": "characterization of one host and one owned workload under a "
                "slow-motion control; not the Deck, and not an audio-quality "
                "or real-time measurement",
    }


def check_relationship(relationship: Any,
                       documents: Dict[str, Dict[str, Any]]) -> None:
    check_keys(relationship, RELATIONSHIP_KEYS, "relationship.")
    normal = documents["normal"]
    starved = documents["starved"]
    slow = documents["slow"]
    cycles = normal["deterministic"]["guest_cycles_derived"]
    if need(relationship, "guest_cycles", int, "relationship.") != cycles:
        refuse("receipt-malformed",
               "relationship.guest_cycles differs from the configurations")
    if need(relationship, "normal_ratio_ppm", int, "relationship.") != \
            normal["observation"]["ratio_ppm"]:
        refuse("receipt-malformed",
               "relationship.normal_ratio_ppm differs from the normal "
               "observation")
    if need(relationship, "slow_ratio_ppm", int, "relationship.") != \
            slow["observation"]["ratio_ppm"]:
        refuse("receipt-malformed",
               "relationship.slow_ratio_ppm differs from the slow observation")
    if need(relationship, "normal_core_duty_permille", int,
            "relationship.") != normal["observation"]["core_duty_permille"]:
        refuse("receipt-malformed",
               "relationship.normal_core_duty_permille differs from the normal "
               "observation")
    if need(relationship, "slow_core_duty_permille", int,
            "relationship.") != slow["observation"]["core_duty_permille"]:
        refuse("receipt-malformed",
               "relationship.slow_core_duty_permille differs from the slow "
               "observation")
    if need(relationship, "slow_wall_exceeds_core", bool, "relationship.") != \
            (slow["observation"]["wall_ns"] > slow["observation"]["core_run_ns"]):
        refuse("receipt-malformed",
               "relationship.slow_wall_exceeds_core differs from the slow "
               "observation")
    if need(relationship, "audio_frames_per_guest_frame", int,
            "relationship.") != AUDIO_FRAMES_PER_GUEST_FRAME:
        refuse("receipt-malformed",
               "relationship.audio_frames_per_guest_frame is not %d" %
               AUDIO_FRAMES_PER_GUEST_FRAME)
    if not need(relationship, "audio_note", str, "relationship."):
        refuse("receipt-malformed", "relationship.audio_note is empty")
    if need(relationship, "starved_overrun_warning_seen", bool,
            "relationship.") != starved["audio"]["overrun_warning_seen"]:
        refuse("receipt-malformed",
               "relationship.starved_overrun_warning_seen differs from the "
               "starved observation")
    if need(relationship, "starved_overrun_runs", int, "relationship.") != \
            starved["audio"]["overrun_runs"]:
        refuse("receipt-malformed",
               "relationship.starved_overrun_runs differs from the starved "
               "observation")
    if not need(relationship, "note", str, "relationship."):
        refuse("receipt-malformed", "relationship.note is empty")


def validate_receipt(receipt: Any) -> Dict[str, Any]:
    """Check a receipt and return a summary; raise Phase60AudioError on refusal."""
    if not isinstance(receipt, dict):
        refuse("receipt-malformed", "receipt is not an object")
    if receipt.get("schema") != SCHEMA:
        refuse("receipt-schema-mismatch", "schema is not %s" % SCHEMA)
    scan_paths(receipt)
    check_keys(receipt, RECEIPT_KEYS, "")
    if need(receipt, "status", str, "") != STATUS:
        refuse("receipt-not-characterized", "status is not characterized")
    created = need(receipt, "created_utc", str, "")
    if CREATED_UTC.match(created) is None:
        refuse("receipt-malformed", "created_utc is not a UTC timestamp")

    check_ceiling(need(receipt, "ceiling", dict, ""))

    binding = need(receipt, "binding", dict, "")
    check_keys(binding, BINDING_KEYS, "binding.")
    fixture = need(binding, "fixture", dict, "binding.")
    check_keys(fixture, BINDING_FIXTURE_KEYS, "binding.fixture.")
    if not need(fixture, "id", str, "binding.fixture."):
        refuse("receipt-malformed", "binding.fixture.id is empty")
    need(fixture, "sha256", "hex", "binding.fixture.")
    if need(fixture, "bytes", int, "binding.fixture.") <= 0:
        refuse("receipt-malformed", "binding.fixture.bytes is not positive")
    check_profile(need(binding, "profile", dict, "binding."), "binding.profile.")
    host = need(binding, "host", dict, "binding.")
    check_keys(host, HOST_KEYS, "binding.host.")
    if not need(host, "system", str, "binding.host."):
        refuse("receipt-malformed", "binding.host.system is empty")
    if not need(host, "machine", str, "binding.host."):
        refuse("receipt-malformed", "binding.host.machine is empty")
    for key in ("module_sha256", "harness_sha256", "task_driver_sha256"):
        need(binding, key, "hex", "binding.")

    documents = check_configurations(need(receipt, "configurations", dict, ""))
    for name, document in documents.items():
        fixture_row = document["fixture"]
        if fixture_row["image_sha256"] != fixture["sha256"] or \
                fixture_row["bytes"] != fixture["bytes"]:
            refuse("receipt-malformed",
                   "configurations.%s fixture differs from the binding" % name)
        if document["profile"] != binding["profile"]:
            refuse("receipt-malformed",
                   "configurations.%s profile differs from the binding" % name)

    check_relationship(need(receipt, "relationship", dict, ""), documents)

    if need(receipt, "error", _ANY, "") is not None:
        refuse("receipt-malformed", "error is not null")

    return {"status": STATUS,
            "configurations": sorted(documents),
            "guest_cycles": documents["normal"]["deterministic"][
                "guest_cycles_derived"]}


# ------------------------------------------------------------- characterize


def run_session(harness: Path, module: Path, fixture: Path,
                fixture_sha256: str, name: str, sink: str,
                throttle: int) -> Dict[str, Any]:
    argv = [
        str(harness),
        "--module", str(module),
        "--rom", str(fixture),
        "--expect-sha", fixture_sha256,
        "--label", name,
        "--runs", str(DEFAULT_RUNS),
        "--sink-accept", sink,
        "--throttle-k", str(throttle),
    ]
    try:
        completed = subprocess.run(
            argv, capture_output=True, timeout=PROCESS_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        refuse("session-timeout",
               "%s: the harness exceeded %.0fs" % (name, PROCESS_TIMEOUT))
    except OSError as exc:
        refuse("session-launch-failed",
               "%s: %s" % (name, exc.__class__.__name__))
    if completed.returncode != 0:
        refuse("session-refused", "%s: harness exit %d" %
               (name, completed.returncode))
    try:
        document = strict_json_bytes(
            completed.stdout, SESSION_LIMIT, name + " stdout")
    except BenchError as exc:
        refuse("session-malformed", "%s: %s" % (name, exc.code))
    if not isinstance(document, dict):
        refuse("session-malformed", "%s: output is not one JSON object" % name)
    return document


def build_receipt(documents: Dict[str, Dict[str, Any]], fixture: Path,
                  fixture_sha256: str, fixture_bytes: int,
                  module_sha256: str, harness_sha256: str) -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "status": STATUS,
        "created_utc": datetime.datetime.now(datetime.timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ"),
        "ceiling": dict(CEILING),
        "binding": {
            "fixture": {
                "id": fixture.stem,
                "sha256": fixture_sha256,
                "bytes": fixture_bytes,
            },
            "profile": dict(PROFILE),
            "host": {
                "system": platform.system(),
                "machine": platform.machine(),
            },
            "module_sha256": module_sha256,
            "harness_sha256": harness_sha256,
            "task_driver_sha256": script_sha256(),
        },
        "configurations": {
            name: documents[name] for name, _, _ in CONFIGURATIONS
        },
        "relationship": build_relationship(documents),
        "error": None,
    }


def characterize_command(args: argparse.Namespace) -> int:
    module = Path(args.module)
    harness = Path(args.harness)
    fixture = Path(args.fixture)
    output = Path(args.output)
    regular_file(module, "module")
    regular_file(harness, "harness")
    regular_file(fixture, "fixture")
    fixture_data = read_regular(fixture, 16_000_000, "fixture")
    fixture_sha256 = hashlib.sha256(fixture_data).hexdigest()
    module_sha256 = sha_file(module)
    harness_sha256 = sha_file(harness)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)

    documents: Dict[str, Dict[str, Any]] = {}
    for name, sink, throttle in CONFIGURATIONS:
        documents[name] = run_session(
            harness, module, fixture, fixture_sha256, name, sink, throttle)
    check_configurations(documents)
    receipt = build_receipt(documents, fixture, fixture_sha256,
                            len(fixture_data), module_sha256, harness_sha256)
    # A receipt that would fail validation is never written.
    validate_receipt(receipt)
    payload = (json.dumps(receipt, indent=2, allow_nan=False) + "\n").encode(
        "utf-8")
    try:
        atomic_write(output, payload)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    relationship = receipt["relationship"]
    print("phase60-audio: characterized guest_cycles=%d normal_ratio_ppm=%d "
          "slow_ratio_ppm=%d starved_backlog=%d" %
          (relationship["guest_cycles"], relationship["normal_ratio_ppm"],
           relationship["slow_ratio_ppm"],
           documents["starved"]["audio"]["queued_end"]))
    return 0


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
    print("phase60-audio: validate ok")
    return 0


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # type: ignore[override]
        refuse("arguments-invalid", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase60_audio.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    characterize = sub.add_parser(
        "characterize", help="run the three audio configurations")
    characterize.add_argument("--module", required=True)
    characterize.add_argument("--harness", required=True)
    characterize.add_argument("--fixture", required=True)
    characterize.add_argument("--output", required=True)
    validate = sub.add_parser(
        "validate", help="validate an audio characterization receipt (hermetic)")
    validate.add_argument("--receipt", required=True)
    validate.add_argument("--expect-sha256", default=None)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "characterize":
            return characterize_command(args)
        if args.command == "validate":
            return validate_command(args)
        refuse("arguments-invalid", "subcommand not available: %s" %
               (args.command,))
    except Phase60AudioError as exc:
        print("phase60-audio: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except BenchError as exc:
        print("phase60-audio: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
