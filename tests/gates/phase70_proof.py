#!/usr/bin/env python3
"""Phase 70 identical-hash proof gate for the two speed steps.

Subcommand ``compare`` runs the bundled rkanoid fixture and the generated
HALT loop through a before runner built from the Phase 70 start revision and an
after runner built from the current tree. It requires each runner's own
repeated runs to be byte-identical, then requires before == after on the raw
video SHA-256, the PCM SHA-256, the semantic state, and the guest-work
counters. Subcommand ``validate`` re-checks a receipt against the pinned schema,
key allowlist, claim ceiling, both named fixtures, the build/profile/fast-path
bindings, and the identical rows.
Subcommand ``check`` runs one runner and compares its hashes to a pinned
expectation, which is the diagnostics-stage entry point. Subcommand ``guard``
reads the tracked CPU and bus source and refuses the structural regressions the
two steps rely on.

The receipt is a characterization of one owned workload per fixture on one
host. It carries no threshold, speed verdict, real-time, audio-quality,
presentation, or compatibility claim, and it is not a Deck measurement.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase35_benchmark import BenchError, read_regular, strict_json_bytes  # noqa: E402
from phase60_measure import (  # noqa: E402
    Phase60Error, atomic_write, compiler_identity, read_cache, regular_file,
    scan_paths,
)

SCHEMA = "gamebloke.phase70-proof/3"
ROOT = Path(__file__).resolve().parents[2]
# The documented profile for a fixture that runs without an explicit --profile.
# The runner's built-in default is the BIOS-none profile documented by this file.
DEFAULT_PROFILE = "profiles/agb.json"
EXPECTED_SCHEMA = "gamebloke.phase70-expected/1"
CHECK_SCHEMA = "gamebloke.phase70-check/1"
PHASE70_START_REVISION = "795dc49e384433b774790615e76f4b83ca034c14"
FRAME_CYCLES = 280896
DEFAULT_FRAMES = 20
DEFAULT_REPEATS = 2
MIN_REPEATS = 2
MAX_REPEATS = 6
PROCESS_TIMEOUT = 120.0
RECEIPT_LIMIT = 4 * 1024 * 1024
DRIVER_OUTPUT_LIMIT = 4 * 1024 * 1024
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CREATED_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
FIXTURE_IDS = ("rkanoid-fast-smoke", "owned-halt-loop")
# The tracked fixture bytes the proof must measure. The halt-loop digest is the
# regenerated screen-on HALT loop after the STRH acknowledgement fix.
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
COUNTER_FIELDS = (
    "cycles", "instructions", "bus_cycles", "internal_cycles", "wait_cycles")
SAMPLE_FIELDS = (
    "video_sha256", "pcm_sha256", "semantic_state", "semantic_case_id",
    "reported_bios_provider", "reported_contract_version") + COUNTER_FIELDS

CEILING = {
    "kind": "characterization",
    "scope": "one owned workload per fixture on one host, before and after "
             "binaries, identical video/PCM/semantic proof",
    "speed_verdict": None,
    "threshold": None,
    "real_time_claim": False,
    "audio_quality_claim": False,
    "presentation_claim": False,
    "compatibility_claim": False,
}

NOT_MEASURED = (
    {"id": "silent-pcm-both-fixtures",
     "reason": "both named fixtures emit all-zero PCM, so a matching PCM "
               "digest proves only that silence is unchanged"},
    {"id": "pre-swi-only-differential",
     "reason": "the in-process differential covers only the generated HALT "
               "loop's pre-SWI units"},
    {"id": "absent-semantic-state",
     "reason": "both named fixtures report semantic.state absent with case_id 0"},
    {"id": "no-literal-state-digest",
     "reason": "no literal machine-state SHA-256 is produced; full state is "
               "compared in-process by same_checkpoint"},
    {"id": "single-host",
     "reason": "one host, one build type, one workload per fixture"},
    {"id": "no-speed-verdict",
     "reason": "no threshold, speed verdict, real-time, audio-quality, "
               "presentation, or compatibility claim"},
)
NOT_MEASURED_IDS = frozenset(item["id"] for item in NOT_MEASURED)

RECEIPT_KEYS = frozenset((
    "schema", "status", "created_utc", "ceiling", "binding", "fixtures",
    "guest_work", "not_measured", "error", "repeats"))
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
    "id", "sha256", "bytes", "frames", "budget_cycles", "audio_cycles",
    "profile", "profile_binding", "fast_path", "before", "after", "identical"))
SAMPLE_KEYS = frozenset(SAMPLE_FIELDS)
CEILING_KEYS = frozenset(CEILING)
NOT_MEASURED_KEYS = frozenset(("id", "reason"))
CHECK_KEYS = frozenset(("schema", "status", "fixtures"))
CHECK_ROW_KEYS = frozenset(("id", "video_sha256", "pcm_sha256", "matched"))
SPEC_KEYS = frozenset((
    "id", "path", "frames", "cycles", "audio-cycles", "profile"))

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
    return hashlib.sha256(read_bounded(path, 2_000_000_000, label)).hexdigest()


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
    """Parse one id=path,frames=N[,cycles=N],audio-cycles=N[,profile=PATH] spec."""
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
    if not fields.get("id"):
        refuse("fixture-spec-invalid", "fixture id is required")
    fixture_id = fields["id"]
    if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", fixture_id) is None:
        refuse("fixture-spec-invalid", "fixture id is not a safe token")
    if not fields.get("path"):
        refuse("fixture-spec-invalid", "fixture path is required")
    if "audio-cycles" not in fields:
        refuse("fixture-spec-invalid", "audio-cycles is required")
    frames = parse_bound(fields.get("frames", str(DEFAULT_FRAMES)),
                         1, 1800, "frames")
    budget_cycles = frames * FRAME_CYCLES
    if "cycles" in fields:
        budget_cycles = parse_bound(fields["cycles"], 1, 1800 * FRAME_CYCLES,
                                    "cycles")
        if not (frames - 1) * FRAME_CYCLES < budget_cycles <= \
                frames * FRAME_CYCLES:
            refuse("fixture-spec-invalid",
                   "cycles is outside the documented %d-frame window" % frames)
    audio_cycles = parse_bound(fields["audio-cycles"], 1, 16_777_216,
                               "audio-cycles")
    if audio_cycles > budget_cycles:
        refuse("fixture-spec-invalid", "audio-cycles exceeds the cycle budget")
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
        "audio_cycles": audio_cycles,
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
    """Validate one bounded runner result and return its identical-hash row."""
    if document.get("schema") != "gamebloke.result/1":
        refuse("sample-malformed", "%s: unexpected result schema" % label)
    fixture = require_object(document.get("fixture"), label + ".fixture")
    if fixture.get("ran") is not True:
        refuse("sample-refused", "%s: fixture.ran is not true" % label)
    if fixture.get("rom_sha256") != fixture_sha256:
        refuse("sample-refused",
               "%s: fixture.rom_sha256 differs from the fixture digest" % label)
    if document.get("status") not in ("TIMEOUT", "PASS"):
        refuse("sample-refused", "%s: status is %r" %
               (label, document.get("status")))
    frame = require_object(
        get_path(document, ("phase10", "frame"), label + ".phase10.frame"),
        label + ".phase10.frame")
    if frame.get("state") != "valid":
        refuse("sample-refused", "%s: phase10.frame.state is %r" %
               (label, frame.get("state")))
    raw_video = require_object(document.get("raw_video"), label + ".raw_video")
    if raw_video.get("emitted") is not True:
        refuse("sample-refused", "%s: raw_video.emitted is not true" % label)
    video_sha256 = raw_video.get("sha256")
    if not isinstance(video_sha256, str) or HEX64.match(video_sha256) is None:
        refuse("sample-refused",
               "%s: raw_video.sha256 is not a lowercase SHA-256 digest" % label)
    audio = require_object(document.get("audio"), label + ".audio")
    artifact = require_object(audio.get("artifact"), label + ".audio.artifact")
    if artifact.get("state") != "emitted":
        refuse("sample-refused", "%s: audio.artifact.state is %r" %
               (label, artifact.get("state")))
    pcm_sha256 = artifact.get("sha256")
    if not isinstance(pcm_sha256, str) or HEX64.match(pcm_sha256) is None:
        refuse("sample-refused",
               "%s: audio.artifact.sha256 is not a lowercase SHA-256 digest" %
               label)
    semantic = require_object(document.get("semantic"), label + ".semantic")
    semantic_state = semantic.get("state")
    if not isinstance(semantic_state, str) or not semantic_state:
        refuse("sample-malformed", "%s: semantic.state is not a string" % label)
    semantic_case_id = parse_decimal(
        semantic.get("case_id"), label + ".semantic.case_id")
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
        "video_sha256": video_sha256,
        "pcm_sha256": pcm_sha256,
        "semantic_state": semantic_state,
        "semantic_case_id": semantic_case_id,
        "reported_bios_provider": reported_bios_provider,
        "reported_contract_version": reported_contract_version,
        "cycles": parse_decimal(time.get("cycles"), label + ".time.cycles"),
        "instructions": parse_decimal(
            time.get("instructions"), label + ".time.instructions"),
        "bus_cycles": parse_decimal(
            time.get("bus_cycles"), label + ".time.bus_cycles"),
        "internal_cycles": parse_decimal(
            time.get("internal_cycles"), label + ".time.internal_cycles"),
        "wait_cycles": parse_decimal(
            time.get("wait_cycles"), label + ".time.wait_cycles"),
    }


def run_runner(runner: Path, fixture: Path, budget_cycles: int,
               audio_cycles: int, profile: Optional[str], video_path: Path,
               pcm_path: Path, label: str, fixture_sha256: str) -> Dict[str, Any]:
    for path in (video_path, pcm_path):
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            refuse("scratch-unsafe", "%s: %s" % (label, exc.__class__.__name__))
    argv = [str(runner), "--rom", str(fixture), "--cycles", str(budget_cycles),
            "--video-output", str(video_path),
            "--audio-output", str(pcm_path),
            "--audio-cycles", str(audio_cycles)]
    if profile is not None:
        argv.extend(["--profile", profile])
    try:
        completed = subprocess.run(
            argv, capture_output=True, timeout=PROCESS_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        refuse("sample-timeout", "%s: the runner exceeded %.0fs" %
               (label, PROCESS_TIMEOUT))
    except OSError as exc:
        refuse("sample-launch-failed",
               "%s: %s" % (label, exc.__class__.__name__))
    if completed.returncode not in (0, 1):
        refuse("sample-refused", "%s: runner exit %d" %
               (label, completed.returncode))
    try:
        document = strict_json_bytes(
            completed.stdout, DRIVER_OUTPUT_LIMIT, label + " stdout")
    except BenchError as exc:
        _convert(exc)
    if not isinstance(document, dict):
        refuse("sample-malformed", "%s: output is not one JSON object" % label)
    return extract_sample(document, label, fixture_sha256)


def build_receipt(before_runner_sha256: str, after_runner_sha256: str,
                  before_revision: str, after_revision: str,
                  before_build: Dict[str, str], after_build: Dict[str, str],
                  rows: List[Dict[str, Any]],
                  repeats: int = DEFAULT_REPEATS) -> Dict[str, Any]:
    guest_work = {}
    for row in rows:
        guest_work[row["id"]] = {field: row["before"][field]
                                 for field in COUNTER_FIELDS}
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
        "fixtures": rows,
        "guest_work": guest_work,
        "not_measured": [dict(item) for item in NOT_MEASURED],
        "error": None,
        "repeats": repeats,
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
        scratch = output.parent / ("phase70-scratch-%d" % os.getpid())
        scratch.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    rows: List[Dict[str, Any]] = []
    for spec in specs:
        fixture = Path(spec["path"])
        require_regular(fixture, "fixture %s" % spec["id"])
        fixture_sha256 = sha_bounded(fixture, "fixture %s" % spec["id"])
        fixture_bytes = len(read_bounded(fixture, 16_000_000,
                                         "fixture %s" % spec["id"]))
        by_role: Dict[str, List[Dict[str, Any]]] = {}
        for role, runner in (("before", before_runner),
                             ("after", after_runner)):
            samples = []
            for repeat in range(args.repeats):
                label = "%s-%s-%d" % (spec["id"], role, repeat)
                video_path = scratch / (label + ".raw")
                pcm_path = scratch / (label + ".pcm")
                samples.append(run_runner(
                    runner, fixture, spec["budget_cycles"],
                    spec["audio_cycles"], spec["profile"], video_path,
                    pcm_path, label, fixture_sha256))
            first = samples[0]
            for index, sample in enumerate(samples[1:], 1):
                if sample != first:
                    refuse("repeat-mismatch",
                           "%s: %s repeat %d differs from repeat 0" %
                           (spec["id"], role, index))
            by_role[role] = first
        before = by_role["before"]
        after = by_role["after"]
        if before != after:
            differ = [field for field in SAMPLE_FIELDS
                      if before[field] != after[field]]
            refuse("fixture-mismatch",
                   "%s: before and after differ on %s" %
                   (spec["id"], ",".join(differ)))
        profile_binding, fast_path = expected_bindings(spec["profile"])
        for role, sample in (("before", before), ("after", after)):
            if sample["reported_bios_provider"] != \
                    profile_binding["bios_provider"]:
                refuse("binding-mismatch",
                       "%s: %s reported bios_provider differs from the "
                       "documented profile" % (spec["id"], role))
            contract = profile_binding.get(
                "contract_version", profile_binding["profile_version"])
            if sample["reported_contract_version"] != contract:
                refuse("binding-mismatch",
                       "%s: %s reported contract version differs from the "
                       "documented profile" % (spec["id"], role))
        rows.append({
            "id": spec["id"],
            "sha256": fixture_sha256,
            "bytes": fixture_bytes,
            "frames": spec["frames"],
            "budget_cycles": spec["budget_cycles"],
            "audio_cycles": spec["audio_cycles"],
            "profile": spec["profile"],
            "profile_binding": profile_binding,
            "fast_path": fast_path,
            "before": before,
            "after": after,
            "identical": True,
        })
    receipt = build_receipt(
        before_runner_sha256, after_runner_sha256, args.before_revision,
        args.after_revision, before_build, after_build, rows, args.repeats)
    # A receipt that would fail validation is never written.
    validate_receipt(receipt)
    payload = (json.dumps(receipt, indent=2, allow_nan=False) + "\n").encode(
        "utf-8")
    try:
        atomic_write(output, payload)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    print("phase70-proof: compared fixtures=%d identical=true" % len(rows))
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
    elif kind == "hex":
        if not isinstance(value, str) or HEX64.match(value) is None:
            refuse("receipt-malformed",
                   "key %s is not a lowercase SHA-256 digest" % name)
    elif kind == "int-or-null":
        if value is not None and (isinstance(value, bool) or
                                  not isinstance(value, int)):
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


def check_sample(sample: Any, where: str) -> Dict[str, Any]:
    check_keys(sample, SAMPLE_KEYS, where)
    result = {
        "video_sha256": need(sample, "video_sha256", "hex", where),
        "pcm_sha256": need(sample, "pcm_sha256", "hex", where),
        "semantic_state": need(sample, "semantic_state", str, where),
        "semantic_case_id": need(sample, "semantic_case_id", int, where),
        "reported_bios_provider": need(
            sample, "reported_bios_provider", str, where),
        "reported_contract_version": need(
            sample, "reported_contract_version", int, where),
    }
    if not result["semantic_state"]:
        refuse("receipt-malformed", "%ssemantic_state is empty" % where)
    if not result["reported_bios_provider"]:
        refuse("receipt-malformed", "%sreported_bios_provider is empty" % where)
    for field in COUNTER_FIELDS:
        result[field] = need(sample, field, int, where)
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
    repeats = need(receipt, "repeats", int, "")
    if not MIN_REPEATS <= repeats <= MAX_REPEATS:
        refuse("receipt-malformed",
               "repeats is outside %d..%d" % (MIN_REPEATS, MAX_REPEATS))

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
        check_keys(row, FIXTURE_ROW_KEYS, where)
        fixture_id = need(row, "id", str, where)
        if fixture_id in seen:
            refuse("receipt-malformed", "%sid is duplicated" % where)
        seen.append(fixture_id)
        pinned_sha256 = PINNED_FIXTURE_SHA256.get(fixture_id)
        if pinned_sha256 is None:
            refuse("receipt-fixture-missing",
                   "%sid is not a named fixture" % where)
        row_sha256 = need(row, "sha256", "hex", where)
        if row_sha256 != pinned_sha256:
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
        audio_cycles = need(row, "audio_cycles", int, where)
        if not 1 <= audio_cycles <= 16_777_216:
            refuse("receipt-malformed",
                   "%saudio_cycles is outside 1..16777216" % where)
        profile = need(row, "profile", _ANY, where)
        if profile is not None:
            if not isinstance(profile, str) or not profile:
                refuse("receipt-malformed",
                       "%sprofile is neither null nor a non-empty string" %
                       where)
            scan_receipt_paths(profile)
        if profile != PINNED_FIXTURE_PROFILE[fixture_id]:
            refuse("receipt-fixture-mismatch",
                   "%sprofile differs from the documented workload" % where)
        expected_binding = check_profile_binding(row, fixture_id, where)
        before = check_sample(need(row, "before", dict, where),
                              where + "before.")
        after = check_sample(need(row, "after", dict, where),
                             where + "after.")
        for side, sample in (("before", before), ("after", after)):
            check_reported_binding(sample, expected_binding,
                                   where + side + ".")
        if before != after:
            differ = [field for field in SAMPLE_FIELDS
                      if before[field] != after[field]]
            refuse("receipt-fixture-mismatch",
                   "%s before and after differ on %s" %
                   (where.rstrip("."), ",".join(differ)))
        if need(row, "identical", bool, where) is not True:
            refuse("receipt-fixture-mismatch",
                   "%sidentical is not true" % where)
        checked.append({"id": fixture_id, "sample": before})
    if set(seen) != set(FIXTURE_IDS):
        refuse("receipt-fixture-missing",
               "fixtures do not name exactly %s" % ",".join(FIXTURE_IDS))

    guest_work = need(receipt, "guest_work", dict, "")
    check_keys(guest_work, frozenset(FIXTURE_IDS), "guest_work.")
    for entry in checked:
        expected = {field: entry["sample"][field] for field in COUNTER_FIELDS}
        actual = need(guest_work, entry["id"], dict,
                      "guest_work.")
        check_keys(actual, frozenset(COUNTER_FIELDS),
                   "guest_work.%s." % entry["id"])
        for field in COUNTER_FIELDS:
            if need(actual, field, int, "guest_work.%s." % entry["id"]) != \
                    expected[field]:
                refuse("receipt-guest-work-mismatch",
                       "guest_work.%s.%s differs from the fixture row" %
                       (entry["id"], field))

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
            "guest_work": {entry["id"]: {field: entry["sample"][field]
                                        for field in COUNTER_FIELDS}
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
    print("phase70-proof: validate ok")
    return 0


def load_expected(path: Path) -> Dict[str, Tuple[str, str]]:
    raw = read_bounded(path, RECEIPT_LIMIT, "expected")
    try:
        value = strict_json_bytes(raw, RECEIPT_LIMIT, "expected")
    except BenchError as exc:
        _convert(exc)
    if not isinstance(value, dict):
        refuse("expected-malformed", "expected is not an object")
    if value.get("schema") != EXPECTED_SCHEMA:
        refuse("expected-malformed", "expected schema is not %s" %
               EXPECTED_SCHEMA)
    fixtures = value.get("fixtures")
    if not isinstance(fixtures, dict) or not fixtures:
        refuse("expected-malformed", "expected.fixtures is not an object")
    result: Dict[str, Tuple[str, str]] = {}
    for fixture_id, entry in fixtures.items():
        if not isinstance(fixture_id, str) or not fixture_id:
            refuse("expected-malformed", "expected fixture id is empty")
        if not isinstance(entry, dict):
            refuse("expected-malformed",
                   "expected fixture %s is not an object" % fixture_id)
        video = entry.get("video_sha256")
        pcm = entry.get("pcm_sha256")
        if not isinstance(video, str) or HEX64.match(video) is None or \
                not isinstance(pcm, str) or HEX64.match(pcm) is None:
            refuse("expected-malformed",
                   "expected fixture %s does not carry two SHA-256 digests" %
                   fixture_id)
        result[fixture_id] = (video, pcm)
    return result


def check_command(args: argparse.Namespace) -> int:
    expected = load_expected(Path(args.expected))
    runner = Path(args.runner)
    require_regular(runner, "runner")
    specs = [parse_fixture_spec(text) for text in args.fixture]
    ids = [spec["id"] for spec in specs]
    if len(set(ids)) != len(ids):
        refuse("fixture-spec-invalid", "fixture ids are not unique")
    output = Path(args.output)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        scratch = output.parent / ("phase70-check-%d" % os.getpid())
        scratch.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    rows = []
    for spec in specs:
        if spec["id"] not in expected:
            refuse("expected-malformed",
                   "expected has no entry for fixture %s" % spec["id"])
        fixture = Path(spec["path"])
        require_regular(fixture, "fixture %s" % spec["id"])
        fixture_sha256 = sha_bounded(fixture, "fixture %s" % spec["id"])
        label = "%s-check" % spec["id"]
        sample = run_runner(
            runner, fixture, spec["budget_cycles"], spec["audio_cycles"],
            spec["profile"], scratch / (label + ".raw"),
            scratch / (label + ".pcm"), label, fixture_sha256)
        want_video, want_pcm = expected[spec["id"]]
        if sample["video_sha256"] != want_video:
            refuse("check-mismatch",
                   "%s: video SHA-256 %s does not match pinned %s" %
                   (spec["id"], sample["video_sha256"], want_video))
        if sample["pcm_sha256"] != want_pcm:
            refuse("check-mismatch",
                   "%s: PCM SHA-256 %s does not match pinned %s" %
                   (spec["id"], sample["pcm_sha256"], want_pcm))
        rows.append({"id": spec["id"],
                     "video_sha256": sample["video_sha256"],
                     "pcm_sha256": sample["pcm_sha256"],
                     "matched": True})
    payload = (json.dumps({"schema": CHECK_SCHEMA, "status": "passed",
                           "fixtures": rows}, indent=2,
                          allow_nan=False) + "\n").encode("utf-8")
    try:
        atomic_write(output, payload)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    print("phase70-proof: check fixtures=%d matched=true" % len(rows))
    return 0


def find_function_body(text: str, name: str) -> Optional[str]:
    """Return the brace-delimited body of a function definition, or None."""
    pattern = re.compile(r"\b" + re.escape(name) + r"\s*\(")
    for match in pattern.finditer(text):
        open_paren = match.end() - 1
        depth = 0
        index = open_paren
        while index < len(text):
            char = text[index]
            if char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    break
            index += 1
        if depth != 0:
            continue
        brace = text.find("{", index)
        if brace < 0:
            continue
        if ";" in text[index + 1:brace]:
            continue
        depth = 0
        for position in range(brace, len(text)):
            char = text[position]
            if char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[brace:position + 1]
    return None


def find_block_after(text: str, anchor: str) -> Optional[str]:
    position = text.find(anchor)
    if position < 0:
        return None
    brace = text.find("{", position)
    if brace < 0:
        return None
    depth = 0
    for index in range(brace, len(text)):
        char = text[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[brace:index + 1]
    return None


def guard_sources(cpu_text: str, bus_text: str) -> None:
    """Refuse the structural regressions SPD-01 and SPD-02 rely on."""
    quoted = find_function_body(bus_text, "gbl_bus_direct_access_quoted")
    if quoted is None:
        refuse("source-guard-missing-function",
               "gbl_bus_direct_access_quoted is not defined")
    if re.search(r"\bgbl_bus_quote\s*\(", quoted) is not None:
        refuse("source-guard-requote",
               "gbl_bus_direct_access_quoted calls gbl_bus_quote again")

    fetch = find_function_body(cpu_text, "gbl_cpu_fetch_unit")
    if fetch is None:
        refuse("source-guard-missing-function", "gbl_cpu_fetch_unit is missing")
    if "gbl_bus_direct_access_quoted" not in fetch:
        refuse("source-guard-missing-direct-access",
               "gbl_cpu_fetch_unit does not use the quoted direct access")

    run_loop = find_function_body(cpu_text, "gbl_cpu_run_audio_path")
    if run_loop is None:
        refuse("source-guard-missing-function",
               "gbl_cpu_run_audio_path is missing")
    if "gbl_bus_direct_access_quoted" not in run_loop:
        refuse("source-guard-missing-direct-access",
               "the data read branch does not use the quoted direct access")

    preflight = find_function_body(cpu_text, "gbl_cpu_preflight")
    if preflight is None:
        refuse("source-guard-missing-function", "gbl_cpu_preflight is missing")
    if "machine_quoted" not in preflight:
        refuse("source-guard-missing-machine-quoted",
               "gbl_cpu_preflight has no machine_quoted branch")
    branch = find_block_after(preflight, "unit->machine_quoted")
    if branch is None:
        refuse("source-guard-missing-machine-quoted",
               "gbl_cpu_preflight has no machine_quoted branch body")
    if re.search(r"\bgbl_cpu_unit_cost\s*\(\s*machine\s*,", branch) is not None:
        refuse("source-guard-preflight-requote",
               "the machine_quoted branch re-quotes with gbl_cpu_unit_cost")
    fetch_max = branch.find("GBL_CPU_FETCH_SLOT_MAX")
    data_max = branch.find("GBL_CPU_DATA_SLOT_MAX")
    first_sum = min(
        [position for position in
         (branch.find("fetch_access_cycles["),
          branch.find("data_access_cycles[")) if position >= 0] or [-1])
    if fetch_max < 0 or data_max < 0 or first_sum < 0 or \
            not (fetch_max < first_sum and data_max < first_sum):
        refuse("source-guard-missing-capacity-check",
               "the machine_quoted branch sums without checking the slot "
               "maxima first")

    for anchor in ("gbl_cpu_plan_hle_irq_return",
                   "gbl_cpu_plan_hle_irq_entry",
                   "gbl_cpu_schedule_exception(&unit, GBL_EXCEPTION_IRQ)"):
        position = run_loop.find(anchor)
        if position < 0:
            refuse("source-guard-missing-reset",
                   "the run loop does not call %s" % anchor)
        reset = run_loop.rfind("gbl_cpu_unit_reset(&unit)", 0, position)
        if reset < 0 or position - reset > 400:
            refuse("source-guard-missing-reset",
                   "gbl_cpu_unit_reset does not precede %s" % anchor)


def guard_command(args: argparse.Namespace) -> int:
    cpu_text = read_bounded(Path(args.cpu_src), RECEIPT_LIMIT,
                            "cpu source").decode("utf-8", "replace")
    bus_text = read_bounded(Path(args.bus_src), RECEIPT_LIMIT,
                            "bus source").decode("utf-8", "replace")
    guard_sources(cpu_text, bus_text)
    print("phase70-proof: guard ok")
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
    parser = Parser(prog="phase70_proof.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    compare = sub.add_parser(
        "compare", help="run the before/after identical-hash proof")
    compare.add_argument("--before-runner", required=True)
    compare.add_argument("--after-runner", required=True)
    compare.add_argument("--before-revision", required=True)
    compare.add_argument("--after-revision", required=True)
    compare.add_argument("--before-build-dir", required=True,
                         help="before runner's CMake build directory")
    compare.add_argument("--after-build-dir", required=True,
                         help="after runner's CMake build directory")
    compare.add_argument("--fixture", action="append", required=True,
                         help="id=path,frames=N[,cycles=N],audio-cycles=N"
                              "[,profile=PATH]")
    compare.add_argument("--repeats", type=bounded_int(MIN_REPEATS,
                                                       MAX_REPEATS),
                         default=DEFAULT_REPEATS)
    compare.add_argument("--output", required=True)
    validate = sub.add_parser(
        "validate", help="validate a proof receipt (hermetic)")
    validate.add_argument("--receipt", required=True)
    validate.add_argument("--expect-sha256", default=None)
    check = sub.add_parser(
        "check", help="run one runner against pinned fixture hashes")
    check.add_argument("--runner", required=True)
    check.add_argument("--expected", required=True)
    check.add_argument("--fixture", action="append", required=True,
                       help="id=path,frames=N[,cycles=N],audio-cycles=N"
                            "[,profile=PATH]")
    check.add_argument("--output", required=True)
    guard = sub.add_parser(
        "guard", help="refuse a direct-path or zeroing regression")
    guard.add_argument("--cpu-src", default="src/cpu.c")
    guard.add_argument("--bus-src", default="src/bus.c")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "compare":
            return compare_command(args)
        if args.command == "validate":
            return validate_command(args)
        if args.command == "check":
            return check_command(args)
        if args.command == "guard":
            return guard_command(args)
        refuse("arguments-invalid", "subcommand not available: %s" %
               (args.command,))
    except Phase70Error as exc:
        print("phase70-proof: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
