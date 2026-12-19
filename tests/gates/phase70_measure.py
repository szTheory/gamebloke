#!/usr/bin/env python3
"""Paired ABBA speed characterization for the Phase 70 speed steps.

Subcommand ``compare`` runs a before and an after ``gamebloke-run`` binary on
one or more owned fixtures in ABBA pairs, requires identical guest work across
every sample of each fixture, and records paired elapsed-time deltas. Subcommand
``validate`` checks a receipt against the pinned schema, key allowlist, claim
ceiling, fixture set, build/profile/fast-path bindings, guest-work equality,
and recomputed statistics.

The receipt is a characterization of one workload per fixture on one host. It
carries no speed verdict, threshold, real-time, audio-quality, presentation, or
compatibility claim, and it is not a measurement of the owner Deck. Wall time is
reported and never gates. arm64 and x86_64 numbers are never pooled.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase35_benchmark import (  # noqa: E402
    BenchError, read_regular, sha_file, strict_json_bytes,
)
from phase60_measure import (  # noqa: E402
    Phase60Error, abba_order, atomic_write, compiler_identity, read_cache,
    regular_file, scan_paths, stats,
)

SCHEMA = "gamebloke.phase70-speed/3"
ROOT = Path(__file__).resolve().parents[2]
# The documented profile for a fixture that runs without an explicit --profile.
# The runner's built-in default is the BIOS-none profile documented by this file.
DEFAULT_PROFILE = "profiles/agb.json"
PHASE70_START_REVISION = "795dc49e384433b774790615e76f4b83ca034c14"
FRAME_CYCLES = 280896
REALTIME_CYCLES_PER_SECOND = 16777216
DEFAULT_PAIRS = 6
MIN_PAIRS = 2
MAX_PAIRS = 12
PROCESS_TIMEOUT = 180.0
RECEIPT_LIMIT = 4 * 1024 * 1024
DRIVER_OUTPUT_LIMIT = 4 * 1024 * 1024
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CREATED_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
FIXTURE_IDS = ("rkanoid-fast-smoke", "owned-halt-loop")
# The tracked fixture bytes the characterization must measure. The halt-loop
# digest is the regenerated screen-on HALT loop after the STRH acknowledgement
# fix.
PINNED_FIXTURE_SHA256 = {
    "rkanoid-fast-smoke":
        "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48",
    "owned-halt-loop":
        "fe9e44216a4cb4ec84adcd8987451cb31025b6cd8ed3b3d1592650ac503cacbe",
}
# The documented workload per fixture. The HALT loop must run with the HLE
# profile; without it the runner stops no-bios-swi before the loop, so a receipt
# that omits or changes the profile does not evidence the documented coverage.
PINNED_FIXTURE_PROFILE = {
    "rkanoid-fast-smoke": None,
    "owned-halt-loop": "profiles/agb-hle.json",
}
GUEST_WORK_FIELDS = (
    "cycles", "instructions", "frame_epoch", "semantic_state", "termination")
SAMPLE_KEYS = frozenset(
    ("id", "pair", "role", "elapsed_ns", "reported_bios_provider",
     "reported_contract_version") + GUEST_WORK_FIELDS)
ROLES = ("before", "after")

CEILING = {
    "kind": "characterization",
    "scope": "one owned workload per fixture on one host, before and after "
             "binaries",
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
    {"id": "other-hosts",
     "reason": "one development Mac arm64 host; arm64 and x86_64 numbers are "
               "never pooled"},
    {"id": "other-titles",
     "reason": "only the bundled rkanoid fixture and the generated HALT loop "
               "are measured"},
    {"id": "audio-presentation",
     "reason": "audio presentation and audio quality are not measured"},
    {"id": "pre-swi-differential",
     "reason": "the in-process differential covers only the generated HALT "
               "loop's pre-SWI units"},
    {"id": "no-speed-verdict",
     "reason": "no threshold, speed verdict, real-time, audio-quality, "
               "presentation, or compatibility claim"},
)
NOT_MEASURED_IDS = frozenset(item["id"] for item in NOT_MEASURED)

RECEIPT_KEYS = frozenset((
    "schema", "status", "created_utc", "ceiling", "binding", "fixtures",
    "not_measured", "error"))
BINDING_KEYS = frozenset((
    "before_runner_sha256", "after_runner_sha256", "before_revision",
    "after_revision", "before_build", "after_build", "task_driver_sha256"))
BUILD_KEYS = frozenset((
    "type", "compiler_id", "compiler_version", "c_flags", "c_flags_release"))
PROFILE_BINDING_KEYS = frozenset((
    "profile", "id", "profile_version", "bios_provider"))
PROFILE_BINDING_CONTRACT_KEYS = PROFILE_BINDING_KEYS | frozenset(
    ("contract_version",))
FAST_PATH_KEYS = frozenset(("cpu_path", "hle_services"))
FIXTURE_ROW_KEYS = frozenset((
    "id", "sha256", "bytes", "frames", "budget_cycles", "profile",
    "profile_binding", "fast_path", "samples", "guest_work", "paired_deltas",
    "observation"))
PAIRED_DELTA_KEYS = frozenset((
    "pairs", "median", "min", "max", "spread", "negative", "zero", "positive"))
PAIR_KEYS = frozenset(("pair", "before_ns", "after_ns", "delta_ns", "sign"))
OBSERVATION_KEYS = frozenset(ROLES)
OBSERVATION_ROLE_KEYS = frozenset(("guest_fps", "realtime_ratio"))
STAT_KEYS = frozenset(("min", "median", "max", "spread"))
NOT_MEASURED_KEYS = frozenset(("id", "reason"))
SPEC_KEYS = frozenset(("id", "path", "frames", "cycles", "profile"))
CEILING_KEYS = frozenset(CEILING)
GUEST_WORK_KEYS = frozenset(GUEST_WORK_FIELDS)

# Keys that would turn the characterization into a claim. The pinned ceiling
# carries the same names with None/False values, so only keys outside the
# ceiling object are refused here; the ceiling itself is compared exactly.
BANNED_CLAIM_KEYS = frozenset((
    "threshold", "speed_verdict", "real_time", "real_time_claim",
    "audio_quality", "audio_quality_claim", "presentation",
    "presentation_claim", "compatibility", "compatibility_claim"))
_ANY = object()


class Phase70Error(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise Phase70Error(code, detail)


def _convert(exc: Exception) -> None:
    code = getattr(exc, "code", "internal-error")
    detail = getattr(exc, "detail", str(exc))
    refuse(code, detail)


def require_regular(path: Path, label: str) -> None:
    try:
        regular_file(path, label)
    except Phase60Error as exc:
        _convert(exc)


def read_bounded(path: Path, limit: int, label: str) -> bytes:
    try:
        return read_regular(path, limit, label)
    except BenchError as exc:
        _convert(exc)


def sha_bounded(path: Path, label: str) -> str:
    try:
        return sha_file(path)
    except BenchError as exc:
        _convert(exc)


def scan_receipt_paths(value: Any) -> None:
    try:
        scan_paths(value)
    except Phase60Error as exc:
        _convert(exc)


def script_sha256() -> str:
    with open(Path(__file__).resolve(), "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def now_utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def require_object(value: Any, label: str) -> Dict[str, Any]:
    if not isinstance(value, dict):
        refuse("sample-malformed", "%s is not an object" % label)
    return value


def get_path(document: Dict[str, Any], path: Sequence[str], label: str) -> Any:
    node: Any = document
    for key in path:
        node = require_object(node, label)
        if key not in node:
            refuse("sample-malformed",
                   "%s is missing %s" % (label, ".".join(path)))
        node = node[key]
    return node


def parse_decimal(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, str) or \
            re.fullmatch(r"(0x[0-9a-fA-F]+|[0-9]+)", value) is None:
        refuse("sample-malformed", "%s is not an integer string" % label)
    return int(value, 16) if value.startswith("0x") else int(value, 10)


def parse_bound(text: str, low: int, high: int, label: str) -> int:
    if re.fullmatch(r"[0-9]+", text) is None:
        refuse("fixture-spec-invalid", "%s is not a decimal integer" % label)
    value = int(text, 10)
    if not low <= value <= high:
        refuse("fixture-spec-invalid",
               "%s is outside %d..%d" % (label, low, high))
    return value


def parse_fixture_spec(text: str) -> Dict[str, Any]:
    """Parse one id=path,frames=N[,cycles=N][,profile=PATH] spec."""
    fields: Dict[str, str] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            refuse("fixture-spec-invalid", "empty field in fixture spec")
        if "=" not in part:
            refuse("fixture-spec-invalid",
                   "field %r has no '=' in fixture spec" % part)
        key, value = part.split("=", 1)
        key = key.strip()
        if key not in SPEC_KEYS:
            refuse("fixture-spec-invalid", "unknown fixture key %r" % key)
        if key in fields:
            refuse("fixture-spec-invalid", "duplicate fixture key %r" % key)
        fields[key] = value.strip()
    for key in ("id", "path", "frames"):
        if not fields.get(key):
            refuse("fixture-spec-invalid",
                   "fixture %s is required" % key)
    fixture_id = fields["id"]
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", fixture_id) is None:
        refuse("fixture-spec-invalid", "fixture id is not a safe token")
    frames = parse_bound(fields["frames"], 1, 1800, "frames")
    budget_cycles = frames * FRAME_CYCLES
    if "cycles" in fields:
        budget_cycles = parse_bound(fields["cycles"], 1, 1800 * FRAME_CYCLES,
                                    "cycles")
        if not (frames - 1) * FRAME_CYCLES < budget_cycles <= \
                frames * FRAME_CYCLES:
            refuse("fixture-spec-invalid",
                   "cycles is outside the documented %d-frame window" % frames)
    profile = fields.get("profile") or None
    if profile is not None:
        scan_receipt_paths(profile)
        if profile.startswith("/") or profile.startswith("\\"):
            refuse("fixture-spec-invalid", "profile must be repo-relative")
    return {
        "id": fixture_id,
        "path": fields["path"],
        "frames": frames,
        "budget_cycles": budget_cycles,
        "profile": profile,
    }


def load_profile(path: Path) -> Dict[str, Any]:
    """Read one documented profile file and return its binding facts."""
    raw = read_bounded(path, RECEIPT_LIMIT, "profile")
    try:
        value = strict_json_bytes(raw, RECEIPT_LIMIT, "profile")
    except BenchError as exc:
        _convert(exc)
    if not isinstance(value, dict):
        refuse("profile-malformed", "profile is not one JSON object")
    if value.get("schema") != "gamebloke.profile/1":
        refuse("profile-malformed", "profile schema is not gamebloke.profile/1")
    profile_id = value.get("id")
    if not isinstance(profile_id, str) or not profile_id:
        refuse("profile-malformed", "profile id is not a non-empty string")
    version = value.get("profile_version")
    if isinstance(version, bool) or not isinstance(version, int):
        refuse("profile-malformed", "profile_version is not an integer")
    contract = value.get("contract_version")
    if contract is not None and (isinstance(contract, bool) or
                                 not isinstance(contract, int)):
        refuse("profile-malformed", "contract_version is not an integer")
    provider = value.get("bios_provider")
    if not isinstance(provider, str) or not provider:
        refuse("profile-malformed", "bios_provider is not a non-empty string")
    hle = value.get("hle")
    if hle is None:
        hle = {}
    if not isinstance(hle, dict):
        refuse("profile-malformed", "hle is not an object")
    services = hle.get("services")
    if services is None:
        services = []
    if not isinstance(services, list):
        refuse("profile-malformed", "hle.services is not a list")
    for service in services:
        if not isinstance(service, str) or not service:
            refuse("profile-malformed",
                   "hle.services contains a non-string entry")
    return {"id": profile_id, "profile_version": version,
            "contract_version": contract, "bios_provider": provider,
            "hle_services": list(services)}


def expected_bindings(
        profile: Optional[str]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Derive the documented profile and fast-path binding for one profile."""
    data = load_profile(ROOT / (profile or DEFAULT_PROFILE))
    binding = {
        "profile": profile,
        "id": data["id"],
        "profile_version": data["profile_version"],
        "bios_provider": data["bios_provider"],
    }
    if data["contract_version"] is not None:
        binding["contract_version"] = data["contract_version"]
    fast_path = {"cpu_path": "direct",
                 "hle_services": list(data["hle_services"])}
    return binding, fast_path


def build_binding(build_dir: Path, label: str) -> Dict[str, str]:
    """Read one build tree's cache and return the pinned build fields."""
    if not build_dir.is_dir():
        refuse("build-missing", "%s directory is missing" % label)
    try:
        cache = read_cache(build_dir)
        compiler_id, compiler_version = compiler_identity(
            cache.get("CMAKE_C_COMPILER", ""))
    except Phase60Error as exc:
        _convert(exc)
    for key in ("CMAKE_C_FLAGS", "CMAKE_C_FLAGS_RELEASE"):
        if key not in cache:
            refuse("build-missing", "%s: %s is not set in the build cache" %
                   (label, key))
    return {
        "type": cache.get("CMAKE_BUILD_TYPE", ""),
        "compiler_id": compiler_id,
        "compiler_version": compiler_version,
        "c_flags": cache.get("CMAKE_C_FLAGS", ""),
        "c_flags_release": cache.get("CMAKE_C_FLAGS_RELEASE", ""),
    }


def extract_sample(document: Dict[str, Any], label: str,
                   fixture_sha256: str) -> Dict[str, Any]:
    """Validate one bounded no-capture runner result and return its row."""
    if document.get("schema") != "gamebloke.result/1":
        refuse("sample-malformed", "%s: unexpected result schema" % label)
    fixture = require_object(document.get("fixture"), label + ".fixture")
    if fixture.get("ran") is not True:
        refuse("sample-refused", "%s: fixture.ran is not true" % label)
    if fixture.get("rom_sha256") != fixture_sha256:
        refuse("sample-refused",
               "%s: fixture.rom_sha256 differs from the fixture digest" % label)
    if document.get("status") != "TIMEOUT":
        refuse("sample-refused", "%s: status is %r" %
               (label, document.get("status")))
    if document.get("reason") != "cycle-budget":
        refuse("sample-refused", "%s: reason is %r" %
               (label, document.get("reason")))
    if document.get("termination") != "timeout":
        refuse("sample-refused", "%s: termination is %r" %
               (label, document.get("termination")))
    semantic = require_object(document.get("semantic"), label + ".semantic")
    semantic_state = semantic.get("state")
    if not isinstance(semantic_state, str) or not semantic_state:
        refuse("sample-malformed", "%s: semantic.state is not a string" % label)
    frame_epoch = parse_decimal(
        get_path(document, ("phase10", "frame", "epoch"),
                 label + ".phase10.frame.epoch"),
        label + ".phase10.frame.epoch")
    time = require_object(document.get("time"), label + ".time")
    claim = require_object(document.get("claim"), label + ".claim")
    reported_bios_provider = claim.get("bios_provider")
    if not isinstance(reported_bios_provider, str) or \
            not reported_bios_provider:
        refuse("sample-malformed",
               "%s: claim.bios_provider is not a non-empty string" % label)
    # phase10.profile_version is the runner contract version
    # (GBL_RUNNER_PROFILE_VERSION), not the profile file's profile_version, so
    # it is bound to the profile's declared contract version.
    reported_contract_version = get_path(
        document, ("phase10", "profile_version"),
        label + ".phase10.profile_version")
    if isinstance(reported_contract_version, bool) or \
            not isinstance(reported_contract_version, int):
        refuse("sample-malformed",
               "%s: phase10.profile_version is not an integer" % label)
    return {
        "cycles": parse_decimal(time.get("cycles"), label + ".time.cycles"),
        "instructions": parse_decimal(
            time.get("instructions"), label + ".time.instructions"),
        "frame_epoch": frame_epoch,
        "semantic_state": semantic_state,
        "termination": document["termination"],
        "reported_bios_provider": reported_bios_provider,
        "reported_contract_version": reported_contract_version,
    }


def run_sample(runner: Path, fixture: Path, budget_cycles: int,
               profile: Optional[str], sample_id: str,
               fixture_sha256: str) -> Dict[str, Any]:
    argv = [str(runner), "--rom", str(fixture), "--cycles",
            str(budget_cycles)]
    if profile is not None:
        argv.extend(["--profile", profile])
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
    if ended <= began:
        refuse("sample-malformed", "%s: elapsed time is not positive" %
               sample_id)
    if completed.returncode not in (0, 1):
        refuse("sample-refused", "%s: runner exit %d" %
               (sample_id, completed.returncode))
    try:
        document = strict_json_bytes(
            completed.stdout, DRIVER_OUTPUT_LIMIT, sample_id + " stdout")
    except BenchError as exc:
        _convert(exc)
    if not isinstance(document, dict):
        refuse("sample-malformed", "%s: output is not one JSON object" %
               sample_id)
    return {"id": sample_id, "elapsed_ns": ended - began,
            "sample": extract_sample(document, sample_id, fixture_sha256)}


def observation_stats(cycles: int,
                      samples: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    elapsed = [sample["elapsed_ns"] for sample in samples]
    guest_fps = [cycles / FRAME_CYCLES / (value / 1e9) for value in elapsed]
    realtime_ratio = [cycles / REALTIME_CYCLES_PER_SECOND / (value / 1e9)
                      for value in elapsed]
    return {"guest_fps": stats(guest_fps),
            "realtime_ratio": stats(realtime_ratio)}


def delta_sign(value: int) -> int:
    return (value > 0) - (value < 0)


def build_compare_receipt(rows: List[Dict[str, Any]],
                          before_runner_sha256: str,
                          after_runner_sha256: str,
                          before_revision: str,
                          after_revision: str,
                          before_build: Dict[str, str],
                          after_build: Dict[str, str]) -> Dict[str, Any]:
    fixtures: List[Dict[str, Any]] = []
    for row in rows:
        samples = row["samples"]
        counters = [{field: sample[field] for field in GUEST_WORK_FIELDS}
                    for sample in samples]
        first = counters[0]
        for index, counter in enumerate(counters[1:], 1):
            if counter != first:
                refuse("guest-work-mismatch",
                       "%s sample %s differs on the guest-work counters" %
                       (row["id"], samples[index]["id"]))
        elapsed = {(sample["pair"], sample["role"]): sample["elapsed_ns"]
                   for sample in samples}
        pairs = []
        deltas: List[int] = []
        for pair_index in range(row["pair_count"]):
            before_ns = elapsed[(pair_index, "before")]
            after_ns = elapsed[(pair_index, "after")]
            delta = after_ns - before_ns
            deltas.append(delta)
            pairs.append({"pair": pair_index, "before_ns": before_ns,
                          "after_ns": after_ns, "delta_ns": delta,
                          "sign": delta_sign(delta)})
        spread = stats(deltas)
        by_role = {role: [sample for sample in samples
                          if sample["role"] == role]
                   for role in ROLES}
        fixtures.append({
            "id": row["id"],
            "sha256": row["sha256"],
            "bytes": row["bytes"],
            "frames": row["frames"],
            "budget_cycles": row["budget_cycles"],
            "profile": row["profile"],
            "profile_binding": dict(row["profile_binding"]),
            "fast_path": {
                "cpu_path": row["fast_path"]["cpu_path"],
                "hle_services": list(row["fast_path"]["hle_services"]),
            },
            "samples": [dict(sample) for sample in samples],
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
        })
    return {
        "schema": SCHEMA,
        "status": "measured",
        "created_utc": now_utc(),
        "ceiling": dict(CEILING),
        "binding": {
            "before_runner_sha256": before_runner_sha256,
            "after_runner_sha256": after_runner_sha256,
            "before_revision": before_revision,
            "after_revision": after_revision,
            "before_build": dict(before_build),
            "after_build": dict(after_build),
            "task_driver_sha256": script_sha256(),
        },
        "fixtures": fixtures,
        "not_measured": [dict(item) for item in NOT_MEASURED],
        "error": None,
    }


def compare_command(args: argparse.Namespace) -> int:
    if args.before_revision != PHASE70_START_REVISION:
        refuse("before-revision-mismatch",
               "before revision is %r, expected the Phase 70 start revision %s" %
               (args.before_revision, PHASE70_START_REVISION))
    if not isinstance(args.after_revision, str) or \
            not args.after_revision.strip():
        refuse("binding-missing", "after revision is empty")
    specs = [parse_fixture_spec(text) for text in args.fixture]
    ids = [spec["id"] for spec in specs]
    if len(set(ids)) != len(ids):
        refuse("fixture-spec-invalid", "fixture ids are not unique")
    before_runner = Path(args.before_runner)
    after_runner = Path(args.after_runner)
    require_regular(before_runner, "before runner")
    require_regular(after_runner, "after runner")
    before_build = build_binding(Path(args.before_build_dir), "before build")
    after_build = build_binding(Path(args.after_build_dir), "after build")
    output = Path(args.output)
    before_runner_sha256 = sha_bounded(before_runner, "before runner")
    after_runner_sha256 = sha_bounded(after_runner, "after runner")
    if before_runner_sha256 == after_runner_sha256:
        refuse("binding-mismatch",
               "before and after runners are the same binary")
    if args.after_revision == args.before_revision:
        refuse("binding-mismatch",
               "after revision is the pinned start revision")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    rows: List[Dict[str, Any]] = []
    for spec in specs:
        fixture = Path(spec["path"])
        require_regular(fixture, "fixture %s" % spec["id"])
        fixture_sha256 = sha_bounded(fixture, "fixture %s" % spec["id"])
        fixture_bytes = len(read_bounded(fixture, 16_000_000,
                                         "fixture %s" % spec["id"]))
        samples: List[Dict[str, Any]] = []
        for pair_index, slots in enumerate(abba_order(args.pairs)):
            for slot in slots:
                role = "before" if slot == "a" else "after"
                runner = before_runner if role == "before" else after_runner
                sample_id = "%s-pair%d-%s" % (spec["id"], pair_index, role)
                result = run_sample(runner, fixture, spec["budget_cycles"],
                                    spec["profile"], sample_id,
                                    fixture_sha256)
                samples.append({
                    "id": sample_id,
                    "pair": pair_index,
                    "role": role,
                    "elapsed_ns": result["elapsed_ns"],
                    **result["sample"],
                })
        profile_binding, fast_path = expected_bindings(spec["profile"])
        for sample in samples:
            if sample["reported_bios_provider"] != \
                    profile_binding["bios_provider"]:
                refuse("binding-mismatch",
                       "%s: %s reported bios_provider differs from the "
                       "documented profile" %
                       (spec["id"], sample["id"]))
            contract = profile_binding.get(
                "contract_version", profile_binding["profile_version"])
            if sample["reported_contract_version"] != contract:
                refuse("binding-mismatch",
                       "%s: %s reported contract version differs from the "
                       "documented profile" % (spec["id"], sample["id"]))
        rows.append({
            "id": spec["id"],
            "sha256": fixture_sha256,
            "bytes": fixture_bytes,
            "frames": spec["frames"],
            "budget_cycles": spec["budget_cycles"],
            "profile": spec["profile"],
            "profile_binding": profile_binding,
            "fast_path": fast_path,
            "pair_count": args.pairs,
            "samples": samples,
        })
    receipt = build_compare_receipt(
        rows, before_runner_sha256, after_runner_sha256,
        args.before_revision, args.after_revision, before_build, after_build)
    # A receipt that would fail validation is never written.
    validate_receipt(receipt)
    payload = (json.dumps(receipt, indent=2, allow_nan=False) + "\n").encode(
        "utf-8")
    try:
        atomic_write(output, payload)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    print("phase70-measure: compared fixtures=%d pairs=%d guest_work=equal" %
          (len(rows), args.pairs))
    return 0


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
    elif kind == "str-or-null":
        if value is not None and not isinstance(value, str):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
    else:
        if not isinstance(value, kind) or isinstance(value, bool):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
    return value


def check_claims(node: Any, where: str = "", in_ceiling: bool = False) -> None:
    if isinstance(node, dict):
        for key, item in node.items():
            if not in_ceiling and key in BANNED_CLAIM_KEYS:
                refuse("receipt-claim-violated",
                       "%s%s is a claim the ceiling forbids" %
                       (where, key))
            check_claims(item, where + str(key) + ".",
                         in_ceiling or key == "ceiling")
    elif isinstance(node, list):
        for index, item in enumerate(node):
            check_claims(item, "%s[%d]." % (where, index), in_ceiling)


def check_ceiling(ceiling: Any) -> None:
    if not isinstance(ceiling, dict):
        refuse("receipt-malformed", "ceiling is not an object")
    for key in sorted(set(ceiling) | set(CEILING)):
        if key not in ceiling or key not in CEILING or \
                type(ceiling[key]) is not type(CEILING[key]) or \
                ceiling[key] != CEILING[key]:
            refuse("receipt-ceiling-violated",
                   "ceiling.%s differs from the pinned ceiling" % key)


def check_stat_object(value: Any, where: str) -> None:
    check_keys(value, STAT_KEYS, where)
    for key in sorted(STAT_KEYS):
        number = need(value, key, "number", where)
        if not math.isfinite(float(number)) or number < 0:
            refuse("receipt-malformed",
                   "%s%s is not a finite nonnegative number" % (where, key))


def check_guest_work(value: Any, where: str) -> Dict[str, Any]:
    check_keys(value, GUEST_WORK_KEYS, where)
    result = {
        "cycles": need(value, "cycles", int, where),
        "instructions": need(value, "instructions", int, where),
        "frame_epoch": need(value, "frame_epoch", int, where),
        "semantic_state": need(value, "semantic_state", str, where),
        "termination": need(value, "termination", str, where),
    }
    if not result["semantic_state"]:
        refuse("receipt-malformed", "%ssemantic_state is empty" % where)
    if not result["termination"]:
        refuse("receipt-malformed", "%stermination is empty" % where)
    return result


def check_sample(sample: Any, where: str) -> Dict[str, Any]:
    check_keys(sample, SAMPLE_KEYS, where)
    result = {
        "id": need(sample, "id", str, where),
        "pair": need(sample, "pair", int, where),
        "role": need(sample, "role", str, where),
        "elapsed_ns": need(sample, "elapsed_ns", int, where),
        "cycles": need(sample, "cycles", int, where),
        "instructions": need(sample, "instructions", int, where),
        "frame_epoch": need(sample, "frame_epoch", int, where),
        "semantic_state": need(sample, "semantic_state", str, where),
        "termination": need(sample, "termination", str, where),
        "reported_bios_provider": need(
            sample, "reported_bios_provider", str, where),
        "reported_contract_version": need(
            sample, "reported_contract_version", int, where),
    }
    if not result["id"]:
        refuse("receipt-malformed", "%sid is empty" % where)
    if not result["reported_bios_provider"]:
        refuse("receipt-malformed", "%sreported_bios_provider is empty" % where)
    if result["pair"] < 0:
        refuse("receipt-malformed", "%spair is negative" % where)
    if result["role"] not in ROLES:
        refuse("receipt-malformed", "%srole is not before or after" % where)
    if result["elapsed_ns"] <= 0:
        refuse("receipt-malformed", "%selapsed_ns is not positive" % where)
    if result["cycles"] < 0 or result["instructions"] < 0 or \
            result["frame_epoch"] < 0:
        refuse("receipt-malformed", "%sguest-work counters are negative" % where)
    if not result["semantic_state"]:
        refuse("receipt-malformed", "%ssemantic_state is empty" % where)
    if not result["termination"]:
        refuse("receipt-malformed", "%stermination is empty" % where)
    return result


def check_build(value: Any, where: str) -> Dict[str, str]:
    check_keys(value, BUILD_KEYS, where)
    result = {key: need(value, key, str, where) for key in sorted(BUILD_KEYS)}
    for key in ("type", "compiler_id", "compiler_version"):
        if not result[key]:
            refuse("binding-mismatch", "%s%s is empty" % (where, key))
    return result


def check_profile_binding(row: Any, fixture_id: str,
                          where: str) -> Dict[str, Any]:
    expected, expected_fast = expected_bindings(
        PINNED_FIXTURE_PROFILE[fixture_id])
    keys = (PROFILE_BINDING_CONTRACT_KEYS if "contract_version" in expected
            else PROFILE_BINDING_KEYS)
    binding = need(row, "profile_binding", dict, where)
    check_keys(binding, keys, where + "profile_binding.")
    for key in sorted(expected):
        actual = need(binding, key, _ANY, where + "profile_binding.")
        if type(actual) is not type(expected[key]) or actual != expected[key]:
            refuse("receipt-fixture-mismatch",
                   "%sprofile_binding.%s differs from the documented profile" %
                   (where, key))

    fast_path = need(row, "fast_path", dict, where)
    check_keys(fast_path, FAST_PATH_KEYS, where + "fast_path.")
    if need(fast_path, "cpu_path", str, where + "fast_path.") != "direct":
        refuse("receipt-fixture-mismatch",
               "%sfast_path.cpu_path is not direct" % where)
    services = need(fast_path, "hle_services", list, where + "fast_path.")
    for index, service in enumerate(services):
        if not isinstance(service, str) or not service:
            refuse("receipt-malformed",
                   "%sfast_path.hle_services[%d] is not a non-empty string" %
                   (where, index))
    if services != expected_fast["hle_services"]:
        refuse("receipt-fixture-mismatch",
               "%sfast_path.hle_services differs from the documented profile" %
               where)
    return expected


def check_reported_binding(sample: Dict[str, Any], expected: Dict[str, Any],
                           where: str) -> None:
    """WR-02: the observed run must report the bound profile, not just declare it."""
    if sample["reported_bios_provider"] != expected["bios_provider"]:
        refuse("receipt-fixture-mismatch",
               "%sreported_bios_provider differs from the documented profile" %
               where)
    contract = expected.get("contract_version", expected["profile_version"])
    if sample["reported_contract_version"] != contract:
        refuse("receipt-fixture-mismatch",
               "%sreported_contract_version differs from the documented "
               "profile" % where)


def validate_fixture_row(row: Any, where: str) -> Dict[str, Any]:
    check_keys(row, FIXTURE_ROW_KEYS, where)
    fixture_id = need(row, "id", str, where)
    if fixture_id not in FIXTURE_IDS:
        refuse("receipt-malformed", "%sid is not a named fixture" % where)
    row_sha256 = need(row, "sha256", "hex", where)
    if row_sha256 != PINNED_FIXTURE_SHA256[fixture_id]:
        refuse("receipt-fixture-mismatch",
               "%ssha256 differs from the pinned fixture digest" % where)
    if need(row, "bytes", int, where) <= 0:
        refuse("receipt-malformed", "%sbytes is not positive" % where)
    frames = need(row, "frames", int, where)
    if not 1 <= frames <= 1800:
        refuse("receipt-malformed", "%sframes is outside 1..1800" % where)
    budget_cycles = need(row, "budget_cycles", int, where)
    if not (frames - 1) * FRAME_CYCLES < budget_cycles <= \
            frames * FRAME_CYCLES:
        refuse("receipt-malformed",
               "%sbudget_cycles is outside the %d-frame window" %
               (where, frames))
    profile = need(row, "profile", "str-or-null", where)
    if profile is not None:
        if not profile:
            refuse("receipt-malformed", "%sprofile is empty" % where)
        scan_receipt_paths(profile)
    if profile != PINNED_FIXTURE_PROFILE[fixture_id]:
        refuse("receipt-fixture-mismatch",
               "%sprofile differs from the documented workload" % where)
    expected_binding = check_profile_binding(row, fixture_id, where)

    samples = need(row, "samples", list, where + "samples.")
    if not samples:
        refuse("receipt-empty-samples", "%ssamples is empty" % where)
    checked: List[Dict[str, Any]] = []
    seen_ids = set()
    for index, sample in enumerate(samples):
        sample_where = "%ssamples[%d]." % (where, index)
        result = check_sample(sample, sample_where)
        if result["id"] in seen_ids:
            refuse("receipt-malformed", "%sid is duplicated" % sample_where)
        seen_ids.add(result["id"])
        check_reported_binding(result, expected_binding, sample_where)
        checked.append(result)
    counters = [{field: sample[field] for field in GUEST_WORK_FIELDS}
                for sample in checked]
    first = counters[0]
    for index, counter in enumerate(counters[1:], 1):
        if counter != first:
            refuse("receipt-guest-work-mismatch",
                   "%ssamples[%d] differs on the guest-work counters" %
                   (where, index))

    guest_work = check_guest_work(need(row, "guest_work", dict, where),
                                  where + "guest_work.")
    if guest_work != first:
        refuse("receipt-guest-work-mismatch",
               "%sguest_work differs from the samples" % where)

    elapsed: Dict[Tuple[int, str], int] = {}
    for sample in checked:
        key = (sample["pair"], sample["role"])
        if key in elapsed:
            refuse("receipt-malformed",
                   "%spair %d has a duplicate %s sample" %
                   (where, sample["pair"], sample["role"]))
        elapsed[key] = sample["elapsed_ns"]

    paired = need(row, "paired_deltas", dict, where + "paired_deltas.")
    check_keys(paired, PAIRED_DELTA_KEYS, where + "paired_deltas.")
    pairs = need(paired, "pairs", list, where + "paired_deltas.")
    if not pairs:
        refuse("receipt-malformed", "%spaired_deltas.pairs is empty" % where)
    if len(pairs) * 2 != len(samples):
        refuse("receipt-malformed",
               "%spaired_deltas do not pair every sample" % where)
    if not MIN_PAIRS <= len(pairs) <= MAX_PAIRS:
        refuse("receipt-malformed",
               "%spaired_deltas.pairs is outside %d..%d" %
               (where, MIN_PAIRS, MAX_PAIRS))
    expected_roles = [
        "before" if slot == "a" else "after"
        for slots in abba_order(len(pairs)) for slot in slots]
    if [sample["role"] for sample in checked] != expected_roles:
        refuse("receipt-malformed",
               "%ssamples are not in ABBA order" % where)
    deltas: List[int] = []
    signs = {"negative": 0, "zero": 0, "positive": 0}
    for index, pair in enumerate(pairs):
        pair_where = "%spaired_deltas.pairs[%d]." % (where, index)
        check_keys(pair, PAIR_KEYS, pair_where)
        if need(pair, "pair", int, pair_where) != index:
            refuse("receipt-malformed", "%spair is not %d" %
                   (pair_where, index))
        before_ns = need(pair, "before_ns", int, pair_where)
        after_ns = need(pair, "after_ns", int, pair_where)
        if elapsed.get((index, "before")) != before_ns:
            refuse("receipt-malformed",
                   "%sbefore_ns differs from the before sample" % pair_where)
        if elapsed.get((index, "after")) != after_ns:
            refuse("receipt-malformed",
                   "%safter_ns differs from the after sample" % pair_where)
        delta_ns = need(pair, "delta_ns", int, pair_where)
        if delta_ns != after_ns - before_ns:
            refuse("receipt-malformed",
                   "%sdelta_ns is not after minus before" % pair_where)
        if need(pair, "sign", int, pair_where) != delta_sign(delta_ns):
            refuse("receipt-malformed",
                   "%ssign does not match delta_ns" % pair_where)
        deltas.append(delta_ns)
        if delta_ns < 0:
            signs["negative"] += 1
        elif delta_ns > 0:
            signs["positive"] += 1
        else:
            signs["zero"] += 1
    summary = stats(deltas)
    for key in sorted(STAT_KEYS):
        value = need(paired, key, "number", where + "paired_deltas.")
        if not math.isfinite(float(value)) or value != summary[key]:
            refuse("receipt-malformed",
                   "%spaired_deltas.%s does not match the deltas" %
                   (where, key))
    for key in ("negative", "zero", "positive"):
        if need(paired, key, int, where + "paired_deltas.") != signs[key]:
            refuse("receipt-malformed",
                   "%spaired_deltas.%s does not match the deltas" %
                   (where, key))

    observation = need(row, "observation", dict, where + "observation.")
    check_keys(observation, OBSERVATION_KEYS, where + "observation.")
    for role in ROLES:
        entry = need(observation, role, dict, where + "observation.")
        role_where = "%sobservation.%s." % (where, role)
        check_keys(entry, OBSERVATION_ROLE_KEYS, role_where)
        for name in sorted(OBSERVATION_ROLE_KEYS):
            check_stat_object(need(entry, name, dict, role_where),
                              role_where + name + ".")
        role_samples = [sample for sample in checked
                        if sample["role"] == role]
        expected = observation_stats(first["cycles"], role_samples)
        for name in sorted(OBSERVATION_ROLE_KEYS):
            actual = entry[name]
            for key in sorted(STAT_KEYS):
                if actual[key] != expected[name][key]:
                    refuse("receipt-malformed",
                           "%s%s.%s does not match the samples" %
                           (role_where, name, key))

    return {"id": fixture_id, "guest_work": guest_work}


def validate_receipt(receipt: Any) -> Dict[str, Any]:
    """Check a receipt and return a summary; raise Phase70Error on refusal."""
    if not isinstance(receipt, dict):
        refuse("receipt-malformed", "receipt is not an object")
    if receipt.get("schema") != SCHEMA:
        refuse("receipt-schema-mismatch", "schema is not %s" % SCHEMA)
    scan_receipt_paths(receipt)
    check_claims(receipt)
    check_keys(receipt, RECEIPT_KEYS, "")
    if need(receipt, "status", str, "") != "measured":
        refuse("receipt-not-measured", "status is not measured")
    created = need(receipt, "created_utc", str, "")
    if CREATED_UTC.match(created) is None:
        refuse("receipt-malformed", "created_utc is not a UTC timestamp")
    check_ceiling(need(receipt, "ceiling", dict, ""))

    binding = need(receipt, "binding", dict, "")
    check_keys(binding, BINDING_KEYS, "binding.")
    for key in ("before_runner_sha256", "after_runner_sha256",
                "task_driver_sha256"):
        need(binding, key, "hex", "binding.")
    if binding["before_runner_sha256"] == binding["after_runner_sha256"]:
        refuse("binding-mismatch",
               "binding before and after runner digests are identical")
    # Both runners are built from the same configuration; the delta isolates
    # source changes. A build that differs in compiler, type, or flags would
    # make the comparison confounded, so it is refused.
    before_build = check_build(
        need(binding, "before_build", dict, "binding."),
        "binding.before_build.")
    after_build = check_build(
        need(binding, "after_build", dict, "binding."),
        "binding.after_build.")
    if before_build != after_build:
        differ = [key for key in sorted(BUILD_KEYS)
                  if before_build[key] != after_build[key]]
        refuse("binding-mismatch",
               "binding before and after builds differ on %s" %
               ",".join(differ))
    if binding["task_driver_sha256"] != script_sha256():
        refuse("stale-driver",
               "binding.task_driver_sha256 differs from this gate script")
    before_revision = need(binding, "before_revision", str, "binding.")
    if before_revision != PHASE70_START_REVISION:
        refuse("before-revision-mismatch",
               "binding.before_revision is not the Phase 70 start revision")
    after_revision = need(binding, "after_revision", str, "binding.")
    if not after_revision:
        refuse("receipt-malformed", "binding.after_revision is empty")
    if after_revision == before_revision:
        refuse("binding-mismatch",
               "binding.after_revision is the pinned start revision")

    fixtures = need(receipt, "fixtures", list, "")
    if not fixtures:
        refuse("receipt-fixture-missing", "fixtures is empty")
    seen: List[str] = []
    checked: List[Dict[str, Any]] = []
    for index, row in enumerate(fixtures):
        where = "fixtures[%d]." % index
        result = validate_fixture_row(row, where)
        if result["id"] in seen:
            refuse("receipt-malformed", "%sid is duplicated" % where)
        seen.append(result["id"])
        checked.append(result)
    if set(seen) != set(FIXTURE_IDS):
        refuse("receipt-fixture-missing",
               "fixtures do not name exactly %s" % ",".join(FIXTURE_IDS))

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
               "not_measured does not name exactly the documented limits")

    if need(receipt, "error", _ANY, "") is not None:
        refuse("receipt-malformed", "error is not null")

    return {"status": "measured", "fixtures": len(fixtures),
            "guest_work": {entry["id"]: dict(entry["guest_work"])
                           for entry in checked}}


def validate_command(args: argparse.Namespace) -> int:
    path = Path(args.receipt)
    raw = read_bounded(path, RECEIPT_LIMIT, "receipt")
    digest = hashlib.sha256(raw).hexdigest()
    try:
        value = strict_json_bytes(raw, RECEIPT_LIMIT, "receipt")
    except BenchError as exc:
        _convert(exc)
    validate_receipt(value)
    if args.expect_sha256 is not None and args.expect_sha256 != digest:
        refuse("receipt-digest-mismatch",
               "receipt digest differs from the expected digest")
    print("phase70-measure: validate ok")
    return 0


def bounded_int(low: int, high: int) -> Callable[[str], int]:
    def parse(text: str) -> int:
        if re.fullmatch(r"[0-9]+", text) is None:
            raise argparse.ArgumentTypeError("not a decimal integer")
        value = int(text, 10)
        if not low <= value <= high:
            raise argparse.ArgumentTypeError(
                "outside %d..%d" % (low, high))
        return value
    return parse


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        refuse("arguments-invalid", message)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase70_measure.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    compare = sub.add_parser(
        "compare", help="paired before/after ABBA characterization")
    compare.add_argument("--before-runner", required=True)
    compare.add_argument("--after-runner", required=True)
    compare.add_argument("--before-revision", required=True)
    compare.add_argument("--after-revision", required=True)
    compare.add_argument("--before-build-dir", required=True,
                         help="before runner's CMake build directory")
    compare.add_argument("--after-build-dir", required=True,
                         help="after runner's CMake build directory")
    compare.add_argument("--fixture", action="append", required=True,
                         help="id=path,frames=N[,profile=PATH]")
    compare.add_argument("--pairs", type=bounded_int(MIN_PAIRS, MAX_PAIRS),
                         default=DEFAULT_PAIRS)
    compare.add_argument("--output", required=True)
    validate = sub.add_parser(
        "validate", help="validate a speed receipt (hermetic)")
    validate.add_argument("--receipt", required=True)
    validate.add_argument("--expect-sha256", default=None)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "compare":
            return compare_command(args)
        if args.command == "validate":
            return validate_command(args)
        refuse("arguments-invalid", "subcommand not available: %s" %
               (args.command,))
    except Phase70Error as exc:
        print("phase70-measure: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except Phase60Error as exc:
        print("phase70-measure: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except BenchError as exc:
        print("phase70-measure: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
