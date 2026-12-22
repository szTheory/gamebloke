#!/usr/bin/env python3
"""Phase 75 build-configuration A/B receipt and decision gate.

Subcommand ``compare`` runs each build variant against the baseline in one
session: it first proves the identical-hash gate (the pinned 20-frame rkanoid
workload and the 6-frame owned HALT loop must reproduce the Phase 70 video,
PCM, semantic state, and counter rows for every variant), then records a paired
ABBA over a longer 1200-frame rkanoid workload and the factor
``baseline_median / variant_median`` with the raw medians beside it. Subcommand
``hash`` runs only the identical-hash gate, which is the container smoke path.
Subcommand ``validate`` re-checks a receipt against the pinned schema, the
pinned fixtures and hashes, the one-flag build delta, the ABBA order, the
recomputed factor, the claim ceiling, and the path scan. Subcommand ``gate``
applies the corrected D2 arithmetic with exact ``Fraction`` numbers and refuses
``gate-blocking-human`` until the measured Deck headless receipt and the
RetroArch summary are present.

The receipt is a characterization of one native x86_64 host. Wall time is
reported and never gates; only identical output gates. It carries no real-time,
frontend, audio-quality, presentation, Deck, or speed verdict claim, and arm64
and x86_64 numbers are never pooled.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase35_benchmark import (  # noqa: E402
    BenchError, read_regular, sha_file, strict_json_bytes,
)
from phase60_measure import (  # noqa: E402
    Phase60Error, abba_order, atomic_write, scan_paths, stats,
)
from phase70_proof import (  # noqa: E402
    build_binding, extract_sample, run_runner,
)

SCHEMA = "gamebloke.phase75-ab/1"
GATE_SCHEMA = "gamebloke.phase75-gate/1"
DECK_HEADLESS_SCHEMA = "gamebloke.phase75-deck-headless/1"
FRAME_CYCLES = 280896
RECEIPT_LIMIT = 4 * 1024 * 1024
DRIVER_OUTPUT_LIMIT = 4 * 1024 * 1024
HASH_TIMEOUT = 120.0
TIMING_TIMEOUT = 600.0
TIMING_FRAMES = 1200
# The runner refuses an audio capture end beyond its 16,777,216-cycle bound.
AUDIO_MAX_CYCLES = 16_777_216
DEFAULT_PAIRS = 5
MIN_PAIRS = 3
MAX_PAIRS = 9
HEX64 = re.compile(r"^[0-9a-f]{64}$")
CREATED_UTC = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

FIXTURE_IDS = ("rkanoid-fast-smoke", "owned-halt-loop")
PINNED_FIXTURE_SHA256 = {
    "rkanoid-fast-smoke":
        "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48",
    "owned-halt-loop":
        "fe9e44216a4cb4ec84adcd8987451cb31025b6cd8ed3b3d1592650ac503cacbe",
}
# The Phase 70 identical rows, copied verbatim from 70-PROOF.md and mirrored in
# tests/fixtures/phase70-halt-NOTICE.md and tests/gates/rebuild_proof.py.
PINNED_VIDEO = (
    "d019495a08497d0bd61e6b510b09a9b7558bb4e80641e8bcc740717df8cf78ac")
PINNED_PCM = (
    "9bb2b6bbcd4f1973592a2dc602fa9da25af47645f2f8370df8ed160cb3ec8852")
PINNED_HALT_VIDEO = (
    "f2eb377a2aca14d3e6840e065501bc67ae9a68de0ec4dec028c4f188e95663ee")
PINNED_HALT_PCM = (
    "a01a1855cf9a1c7b03e6a2bc0d1f144038a3c1158fd33e8a4367cb47375021ba")
PINNED_ROWS = {
    "rkanoid-fast-smoke": {
        "video_sha256": PINNED_VIDEO,
        "pcm_sha256": PINNED_PCM,
        "semantic_state": "absent",
        "semantic_case_id": 0,
        "cycles": 5617914,
        "instructions": 625567,
        "bus_cycles": 5599985,
        "internal_cycles": 1,
        "wait_cycles": 0,
    },
    "owned-halt-loop": {
        "video_sha256": PINNED_HALT_VIDEO,
        "pcm_sha256": PINNED_HALT_PCM,
        "semantic_state": "absent",
        "semantic_case_id": 0,
        "cycles": 1685374,
        "instructions": 42,
        "bus_cycles": 440,
        "internal_cycles": 28,
        "wait_cycles": 1684906,
    },
}
# The documented workload per fixture, mirroring the Phase 70 proof record.
WORKLOADS = {
    "rkanoid-fast-smoke": {
        "frames": 20,
        "budget_cycles": 20 * FRAME_CYCLES,
        "audio_cycles": 5616640,
        "profile": None,
    },
    "owned-halt-loop": {
        "frames": 6,
        "budget_cycles": 1685374,
        "audio_cycles": 1684992,
        "profile": "profiles/agb-hle.json",
    },
}
SAMPLE_FIELDS = (
    "video_sha256", "pcm_sha256", "semantic_state", "semantic_case_id",
    "cycles", "instructions", "bus_cycles", "internal_cycles", "wait_cycles",
)
# One named factor per variant. The PGO pair is one lever: ``-fprofile-use``
# needs its companion ``-Wno-missing-profile`` because the ci preset turns
# warnings into errors, so the two tokens are accepted together.
VARIANTS = {
    "baseline": {
        "flags": ("-O3", "-DNDEBUG"),
        "allowed_tokens": (),
    },
    "lto": {
        "flags": ("-O3", "-DNDEBUG", "-flto"),
        "allowed_tokens": ("-flto",),
    },
    "march": {
        "flags": ("-O3", "-DNDEBUG", "-march=x86-64-v2"),
        "allowed_tokens": ("-march=x86-64-v2",),
    },
    "pgo": {
        "flags": ("-O3", "-DNDEBUG", "-fprofile-use=<pgo-data>",
                  "-Wno-missing-profile"),
        "allowed_tokens": ("-fprofile-use=<pgo-data>", "-Wno-missing-profile"),
    },
}
VARIANT_NAMES = ("baseline", "lto", "march", "pgo")
MEASURED_VARIANTS = ("lto", "march", "pgo")

CEILING = {
    "kind": "characterization",
    "scope": "one build-configuration comparison on one native x86_64 host",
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
     "reason": "one native x86_64 hosted runner; arm64 and x86_64 numbers are "
               "never pooled"},
    {"id": "wall-time-gate",
     "reason": "the A/B factor is characterization; only identical output "
               "gates"},
    {"id": "other-titles",
     "reason": "only the bundled rkanoid fixture and the generated HALT loop "
               "are measured"},
    {"id": "audio-presentation",
     "reason": "audio presentation and audio quality are not measured"},
)
NOT_MEASURED_IDS = frozenset(item["id"] for item in NOT_MEASURED)

RECEIPT_KEYS = frozenset((
    "schema", "status", "created_utc", "host", "ceiling", "binding",
    "fixtures", "paired", "identical", "not_measured", "error"))
HOST_KEYS = frozenset(("system", "machine", "python"))
BINDING_KEYS = frozenset(("fixtures", "variants", "task_driver_sha256"))
FIXTURE_BINDING_KEYS = frozenset((
    "sha256", "bytes", "frames", "budget_cycles", "audio_cycles", "profile"))
VARIANT_BINDING_KEYS = frozenset((
    "flags", "allowed_tokens", "runner_sha256", "build"))
BUILD_KEYS = frozenset((
    "type", "compiler_id", "compiler_version", "c_flags", "c_flags_release"))
FIXTURE_ROW_KEYS = frozenset(("id", "rows"))
PAIRED_KEYS = frozenset(("frames", "pairs", "variants"))
PAIRED_VARIANT_KEYS = frozenset((
    "pairs", "stats", "raw_median_ns", "factor"))
PAIR_KEYS = frozenset(("pair", "baseline_ns", "variant_ns", "delta_ns", "sign"))
STAT_KEYS = frozenset(("min", "median", "max", "spread"))
RAW_MEDIAN_KEYS = frozenset(("baseline", "variant"))
NOT_MEASURED_KEYS = frozenset(("id", "reason"))
CEILING_KEYS = frozenset(CEILING)

BANNED_CLAIM_KEYS = frozenset((
    "threshold", "speed_verdict", "real_time", "real_time_claim",
    "audio_quality", "audio_quality_claim", "presentation",
    "presentation_claim", "compatibility", "compatibility_claim"))
_ANY = object()


class Phase75Error(Exception):
    """A stable refusal code and a human-readable detail."""

    def __init__(self, code: str, detail: str):
        super().__init__("%s: %s" % (code, detail))
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise Phase75Error(code, detail)


def _convert(exc: Exception) -> None:
    refuse(getattr(exc, "code", "internal-error"),
           getattr(exc, "detail", str(exc)))


def now_utc() -> str:
    return datetime.datetime.now(datetime.timezone.utc).strftime(
        "%Y-%m-%dT%H:%M:%SZ")


def script_sha256() -> str:
    with open(Path(__file__).resolve(), "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def read_bounded(path: Path, limit: int, label: str) -> bytes:
    try:
        return read_regular(path, limit, label)
    except BenchError as exc:
        _convert(exc)


def scan_receipt_paths(value: Any) -> None:
    try:
        scan_paths(value)
    except Phase60Error as exc:
        _convert(exc)


def require_object(value: Any, label: str) -> Dict[str, Any]:
    if not isinstance(value, dict):
        refuse("sample-malformed", "%s is not an object" % label)
    return value


def parse_decimal(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, str) or \
            re.fullmatch(r"(0x[0-9a-fA-F]+|[0-9]+)", value) is None:
        refuse("sample-malformed", "%s is not an integer string" % label)
    return int(value, 16) if value.startswith("0x") else int(value, 10)


# ---- variant identity --------------------------------------------------------


def normalize_flags(flags: str) -> str:
    """Record the PGO data directory as one stable token, never a path."""
    tokens = []
    for token in flags.split():
        if token.startswith("-fprofile-use=") or \
                token.startswith("-fprofile-generate="):
            tokens.append(token.split("=", 1)[0] + "=<pgo-data>")
        else:
            tokens.append(token)
    return " ".join(tokens)


def check_variant_delta(baseline_flags: str, variant_flags: str,
                        allowed_tokens: Sequence[str], name: str) -> None:
    """Refuse anything but exactly the one named lever over the baseline."""
    baseline = baseline_flags.split()
    variant = variant_flags.split()
    for token in baseline + variant:
        if token == "-march=native":
            refuse("march-native-refused",
                   "%s uses -march=native; only -march=x86-64-v2 is allowed"
                   % name)
        if token.startswith("-march=") and token != "-march=x86-64-v2":
            refuse("march-unsupported",
                   "%s uses %s; only -march=x86-64-v2 is allowed"
                   % (name, token))
    remainder = list(variant)
    for token in allowed_tokens:
        if token not in remainder:
            refuse("build-delta-mismatch",
                   "%s is missing the allowed token %s" % (name, token))
        remainder.remove(token)
    if sorted(remainder) != sorted(baseline):
        refuse("build-delta-mismatch",
               "%s differs from the baseline by more than the one named "
               "factor" % name)


# ---- identical-hash gate -----------------------------------------------------


def check_sample_row(row: Any, where: str) -> Dict[str, Any]:
    if not isinstance(row, dict):
        refuse("receipt-malformed", "%s is not an object" % where)
    for key in sorted(row):
        if key not in SAMPLE_FIELDS:
            refuse("receipt-malformed", "unknown key %s%s" % (where, key))
    result: Dict[str, Any] = {}
    for field in SAMPLE_FIELDS:
        if field not in row:
            refuse("receipt-malformed", "missing key %s%s" % (where, field))
        value = row[field]
        if field in ("semantic_state",):
            if not isinstance(value, str) or not value:
                refuse("receipt-malformed",
                       "%s%s is not a non-empty string" % (where, field))
        elif field in ("video_sha256", "pcm_sha256"):
            if not isinstance(value, str) or HEX64.match(value) is None:
                refuse("receipt-malformed",
                       "%s%s is not a lowercase SHA-256 digest"
                       % (where, field))
        else:
            if isinstance(value, bool) or not isinstance(value, int):
                refuse("receipt-malformed",
                       "%s%s is not an integer" % (where, field))
        result[field] = value
    return result


def verify_row(row: Any, fixture_id: str) -> Dict[str, Any]:
    """Refuse any deviation from the pinned Phase 70 identical row."""
    sample = check_sample_row(row, "%s." % fixture_id)
    pinned = PINNED_ROWS[fixture_id]
    differ = [field for field in SAMPLE_FIELDS
              if sample[field] != pinned[field]]
    if differ:
        refuse("receipt-fixture-mismatch",
               "%s differs from the pinned Phase 70 row on %s"
               % (fixture_id, ",".join(differ)))
    return sample


def project_sample(sample: Dict[str, Any]) -> Dict[str, Any]:
    """Keep the documented identical-row fields from a runner sample."""
    return {field: sample[field] for field in SAMPLE_FIELDS}


# ---- the one pure gate function ----------------------------------------------


def six(value: Fraction) -> str:
    """Format an exact Fraction as a six-decimal string."""
    scaled = value * 1_000_000
    quotient, remainder = divmod(scaled.numerator, scaled.denominator)
    if 2 * remainder >= scaled.denominator:
        quotient += 1
    sign = "-" if quotient < 0 else ""
    magnitude = abs(quotient)
    return "%s%d.%06d" % (sign, magnitude // 1_000_000,
                          magnitude % 1_000_000)


def decide(core_ratio_deck: Any, retroarch_ratio: Any, ppu_share_ppm: int,
           levers: Dict[str, Any]) -> Dict[str, Any]:
    """Apply the corrected D2 arithmetic and return every intermediate number.

    Path A requires ``core_ratio_deck < 1`` and the literal arithmetic sum of
    the named lever factors to reach ``(1.0 / core_ratio_deck) x 1.25``. A
    ``frontend_factor`` above 1.15 opens a frontend track regardless. The
    operator is the literal sum, not a multiplicative product.
    """
    core = Fraction(str(core_ratio_deck))
    retro = Fraction(str(retroarch_ratio))
    if core <= 0 or retro <= 0:
        refuse("gate-input-invalid", "the ratios must be positive")
    if isinstance(ppu_share_ppm, bool) or not isinstance(ppu_share_ppm, int) \
            or not 0 <= ppu_share_ppm < 1_000_000:
        refuse("gate-input-invalid",
               "ppu_share_ppm must be an integer in 0..999999")
    frontend = core / retro
    gap = Fraction(1, 1) / core
    ppu_ceiling = Fraction(1_000_000, 1_000_000 - ppu_share_ppm)
    required_lever_sum = (Fraction(1, 1) / core) * Fraction(5, 4)
    lever_sum = sum((Fraction(str(value)) for value in levers.values()),
                    Fraction(0, 1))
    # A measured factor below 1.0 is a regression, not a gain. D2's rule is a
    # literal sum, so it stays in the arithmetic, but the gate names every
    # regression so a reader cannot mistake it for a win.
    lever_regressions = sorted(
        name for name, value in levers.items()
        if Fraction(str(value)) < Fraction(1, 1))
    path_a = core < 1 and lever_sum >= required_lever_sum
    return {
        "core_ratio_deck": six(core),
        "retroarch_ratio": six(retro),
        "frontend_factor": six(frontend),
        "gap": six(gap),
        "ppu_ceiling": six(ppu_ceiling),
        "required_lever_sum": six(required_lever_sum),
        "lever_sum": six(lever_sum),
        "levers": {name: six(Fraction(str(value)))
                   for name, value in levers.items()},
        "lever_regressions": lever_regressions,
        "path": "A" if path_a else "B",
        "frontend_track": bool(frontend > Fraction(115, 100)),
    }


# ---- receipt validation ------------------------------------------------------


def check_keys(node: Any, allowed: frozenset, where: str) -> None:
    if not isinstance(node, dict):
        refuse("receipt-malformed",
               "%s is not an object" % (where or "receipt"))
    for key in sorted(node):
        if key not in allowed:
            refuse("receipt-malformed", "unknown key %s%s" % (where, key))
    for key in sorted(allowed):
        if key not in node:
            refuse("receipt-malformed", "missing key %s%s" % (where, key))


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
    elif kind == "number":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            refuse("receipt-malformed", "key %s has the wrong type" % name)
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
                       "%s%s is a claim the ceiling forbids" % (where, key))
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


def check_build(value: Any, where: str) -> Dict[str, str]:
    check_keys(value, BUILD_KEYS, where)
    result = {key: need(value, key, str, where) for key in sorted(BUILD_KEYS)}
    for key in ("type", "compiler_id", "compiler_version"):
        if not result[key]:
            refuse("binding-mismatch", "%s%s is empty" % (where, key))
    if result["type"] != "Release":
        refuse("binding-mismatch", "%stype is not Release" % where)
    if result["c_flags"] != "":
        refuse("binding-mismatch", "%sc_flags is not empty" % where)
    return result


def check_fixture_binding(value: Any, fixture_id: str,
                          where: str) -> Dict[str, Any]:
    check_keys(value, FIXTURE_BINDING_KEYS, where)
    pinned = WORKLOADS[fixture_id]
    if need(value, "sha256", "hex", where) != PINNED_FIXTURE_SHA256[fixture_id]:
        refuse("receipt-fixture-mismatch",
               "%ssha256 differs from the pinned fixture digest" % where)
    if need(value, "bytes", int, where) <= 0:
        refuse("receipt-malformed", "%sbytes is not positive" % where)
    if need(value, "frames", int, where) != pinned["frames"]:
        refuse("receipt-fixture-mismatch",
               "%sframes differs from the documented workload" % where)
    if need(value, "budget_cycles", int, where) != pinned["budget_cycles"]:
        refuse("receipt-fixture-mismatch",
               "%sbudget_cycles differs from the documented workload" % where)
    if need(value, "audio_cycles", int, where) != pinned["audio_cycles"]:
        refuse("receipt-fixture-mismatch",
               "%saudio_cycles differs from the documented workload" % where)
    profile = need(value, "profile", _ANY, where)
    if profile is not None and (not isinstance(profile, str) or not profile):
        refuse("receipt-malformed",
               "%sprofile is neither null nor a non-empty string" % where)
    if profile != pinned["profile"]:
        refuse("receipt-fixture-mismatch",
               "%sprofile differs from the documented workload" % where)
    return {"sha256": PINNED_FIXTURE_SHA256[fixture_id],
            "bytes": need(value, "bytes", int, where),
            **{key: pinned[key] for key in
               ("frames", "budget_cycles", "audio_cycles", "profile")}}


def check_variant_binding(value: Any, name: str,
                          where: str) -> Dict[str, Any]:
    check_keys(value, VARIANT_BINDING_KEYS, where)
    flags = need(value, "flags", str, where)
    tokens = tuple(flags.split())
    if tokens != VARIANTS[name]["flags"]:
        refuse("build-delta-mismatch",
               "%sflags are not the documented variant flags" % where)
    allowed = need(value, "allowed_tokens", list, where)
    for index, token in enumerate(allowed):
        if not isinstance(token, str) or not token:
            refuse("receipt-malformed",
                   "%sallowed_tokens[%d] is not a non-empty string"
                   % (where, index))
    if tuple(allowed) != VARIANTS[name]["allowed_tokens"]:
        refuse("build-delta-mismatch",
               "%sallowed_tokens are not the documented lever tokens" % where)
    build = check_build(need(value, "build", dict, where), where + "build.")
    if build["c_flags_release"] != flags:
        refuse("build-delta-mismatch",
               "%sbuild.c_flags_release differs from the recorded flags"
               % where)
    runner_sha = need(value, "runner_sha256", "hex", where)
    return {"flags": flags, "allowed_tokens": list(allowed),
            "runner_sha256": runner_sha, "build": build}


def check_stats(value: Any, where: str) -> Dict[str, Any]:
    check_keys(value, STAT_KEYS, where)
    result: Dict[str, Any] = {}
    for key in sorted(STAT_KEYS):
        number = need(value, key, "number", where)
        if not math.isfinite(float(number)) or number < 0:
            refuse("receipt-malformed",
                   "%s%s is not a finite nonnegative number" % (where, key))
        result[key] = number
    if not (result["min"] <= result["median"] <= result["max"]):
        refuse("receipt-malformed",
               "%smin/median/max are not ordered" % where)
    if result["spread"] != result["max"] - result["min"]:
        refuse("receipt-malformed",
               "%sspread is not max minus min" % where)
    return result


def check_paired_variant(value: Any, name: str, pairs_count: int,
                         where: str) -> Dict[str, Any]:
    check_keys(value, PAIRED_VARIANT_KEYS, where)
    pairs = need(value, "pairs", list, where)
    if len(pairs) != pairs_count:
        refuse("receipt-malformed",
               "%spairs has %d entries, expected %d"
               % (where, len(pairs), pairs_count))
    baseline_ns: List[int] = []
    variant_ns: List[int] = []
    for index, row in enumerate(pairs):
        pair_where = "%spairs[%d]." % (where, index)
        check_keys(row, PAIR_KEYS, pair_where)
        if need(row, "pair", int, pair_where) != index:
            refuse("receipt-malformed", "%spair is not %d"
                   % (pair_where, index))
        base = need(row, "baseline_ns", int, pair_where)
        var = need(row, "variant_ns", int, pair_where)
        delta = need(row, "delta_ns", int, pair_where)
        if delta != var - base:
            refuse("receipt-malformed",
                   "%sdelta_ns is not variant minus baseline" % pair_where)
        sign = (delta > 0) - (delta < 0)
        if need(row, "sign", int, pair_where) != sign:
            refuse("receipt-malformed",
                   "%ssign does not match delta_ns" % pair_where)
        if base <= 0 or var <= 0:
            refuse("receipt-malformed",
                   "%snanoseconds are not positive" % pair_where)
        baseline_ns.append(base)
        variant_ns.append(var)
    baseline_stats = stats(baseline_ns)
    variant_stats = stats(variant_ns)
    recorded = need(value, "stats", dict, where)
    check_keys(recorded, frozenset(("baseline", "variant")),
               where + "stats.")
    for role, expected in (("baseline", baseline_stats),
                           ("variant", variant_stats)):
        actual = check_stats(need(recorded, role, dict,
                                  where + "stats."),
                             where + "stats.%s." % role)
        if actual != expected:
            refuse("receipt-factor-mismatch",
                   "%sstats.%s do not recompute from the pairs"
                   % (where, role))
    raw = need(value, "raw_median_ns", dict, where)
    check_keys(raw, RAW_MEDIAN_KEYS, where + "raw_median_ns.")
    if need(raw, "baseline", "number", where + "raw_median_ns.") != \
            baseline_stats["median"]:
        refuse("receipt-factor-mismatch",
               "%sraw_median_ns.baseline is not the pair median" % where)
    if need(raw, "variant", "number", where + "raw_median_ns.") != \
            variant_stats["median"]:
        refuse("receipt-factor-mismatch",
               "%sraw_median_ns.variant is not the pair median" % where)
    factor = need(value, "factor", str, where)
    expected_factor = six(Fraction(str(baseline_stats["median"])) /
                          Fraction(str(variant_stats["median"])))
    if factor != expected_factor:
        refuse("receipt-factor-mismatch",
               "%sfactor is not baseline_median / variant_median" % where)
    return {"factor": factor, "stats": {"baseline": baseline_stats,
                                        "variant": variant_stats},
            "raw_median_ns": {"baseline": baseline_stats["median"],
                              "variant": variant_stats["median"]}}


def validate_receipt(receipt: Any) -> Dict[str, Any]:
    """Recompute every derived field and refuse a dishonest receipt."""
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
    host = need(receipt, "host", dict, "")
    check_keys(host, HOST_KEYS, "host.")
    if need(host, "system", str, "host.") != "Linux":
        refuse("receipt-host-unsupported", "host.system is not Linux")
    if need(host, "machine", str, "host.") not in ("x86_64", "AMD64"):
        refuse("receipt-host-unsupported",
               "host.machine is not x86_64 or AMD64")
    need(host, "python", str, "host.")
    check_ceiling(need(receipt, "ceiling", dict, ""))

    binding = need(receipt, "binding", dict, "")
    check_keys(binding, BINDING_KEYS, "binding.")
    fixture_bindings = need(binding, "fixtures", dict, "binding.")
    if set(fixture_bindings) != set(FIXTURE_IDS):
        refuse("receipt-fixture-missing",
               "binding.fixtures do not name exactly %s"
               % ",".join(FIXTURE_IDS))
    for fixture_id in FIXTURE_IDS:
        check_fixture_binding(
            need(fixture_bindings, fixture_id, dict, "binding.fixtures."),
            fixture_id, "binding.fixtures.%s." % fixture_id)

    variant_bindings = need(binding, "variants", dict, "binding.")
    if set(variant_bindings) != set(VARIANT_NAMES):
        refuse("receipt-malformed",
               "binding.variants do not name exactly %s"
               % ",".join(VARIANT_NAMES))
    checked_variants: Dict[str, Dict[str, Any]] = {}
    for name in VARIANT_NAMES:
        checked_variants[name] = check_variant_binding(
            need(variant_bindings, name, dict, "binding.variants."),
            name, "binding.variants.%s." % name)
    baseline_flags = checked_variants["baseline"]["flags"]
    for name in MEASURED_VARIANTS:
        check_variant_delta(
            baseline_flags, checked_variants[name]["flags"],
            checked_variants[name]["allowed_tokens"], name)
    runner_shas = [checked_variants[name]["runner_sha256"]
                   for name in VARIANT_NAMES]
    if len(set(runner_shas)) != len(runner_shas):
        refuse("binding-mismatch",
               "two variants name the same runner binary")
    if need(binding, "task_driver_sha256", "hex", "binding.") != \
            script_sha256():
        refuse("stale-driver",
               "binding.task_driver_sha256 differs from this gate script")

    fixtures = need(receipt, "fixtures", list, "")
    if not fixtures:
        refuse("receipt-fixture-missing", "fixtures is empty")
    seen: List[str] = []
    for index, row in enumerate(fixtures):
        where = "fixtures[%d]." % index
        check_keys(row, FIXTURE_ROW_KEYS, where)
        fixture_id = need(row, "id", str, where)
        if fixture_id in seen:
            refuse("receipt-malformed", "%sid is duplicated" % where)
        if fixture_id not in FIXTURE_IDS:
            refuse("receipt-fixture-missing",
                   "%sid is not a named fixture" % where)
        seen.append(fixture_id)
        rows = need(row, "rows", dict, where)
        if set(rows) != set(VARIANT_NAMES):
            refuse("receipt-malformed",
                   "%srows do not name exactly %s"
                   % (where, ",".join(VARIANT_NAMES)))
        baseline_row: Optional[Dict[str, Any]] = None
        for name in VARIANT_NAMES:
            sample = verify_row(rows[name], fixture_id)
            if baseline_row is None:
                baseline_row = sample
            elif sample != baseline_row:
                differ = [field for field in SAMPLE_FIELDS
                          if sample[field] != baseline_row[field]]
                refuse("receipt-fixture-mismatch",
                       "%s%s differs from the baseline on %s"
                       % (where, name, ",".join(differ)))
    if set(seen) != set(FIXTURE_IDS):
        refuse("receipt-fixture-missing",
               "fixtures do not name exactly %s" % ",".join(FIXTURE_IDS))
    if need(receipt, "identical", bool, "") is not True:
        refuse("receipt-fixture-mismatch", "identical is not true")

    paired = need(receipt, "paired", dict, "")
    check_keys(paired, PAIRED_KEYS, "paired.")
    if need(paired, "frames", int, "paired.") != TIMING_FRAMES:
        refuse("receipt-malformed",
               "paired.frames is not %d" % TIMING_FRAMES)
    pairs_count = need(paired, "pairs", int, "paired.")
    if not MIN_PAIRS <= pairs_count <= MAX_PAIRS:
        refuse("receipt-malformed",
               "paired.pairs is outside %d..%d" % (MIN_PAIRS, MAX_PAIRS))
    paired_variants = need(paired, "variants", dict, "paired.")
    if set(paired_variants) != set(MEASURED_VARIANTS):
        refuse("receipt-malformed",
               "paired.variants do not name exactly %s"
               % ",".join(MEASURED_VARIANTS))
    factors: Dict[str, str] = {}
    for name in MEASURED_VARIANTS:
        checked = check_paired_variant(
            need(paired_variants, name, dict, "paired.variants."), name,
            pairs_count, "paired.variants.%s." % name)
        factors[name] = checked["factor"]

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
            "variants": len(VARIANT_NAMES), "factors": factors}


# ---- receipt construction ----------------------------------------------------


def collect_variants(args: argparse.Namespace) -> Dict[str, Dict[str, Any]]:
    """Resolve every variant runner and build directory from the arguments."""
    spec: Dict[str, Tuple[Path, Path]] = {
        "baseline": (Path(args.baseline_runner),
                     Path(args.baseline_build_dir))}
    for text in args.variant:
        name, sep, rest = text.partition("=")
        if not sep or not name:
            refuse("arguments-invalid",
                   "--variant must be NAME=RUNNER:BUILD_DIR")
        runner_text, sep, build_text = rest.rpartition(":")
        if not sep or not runner_text or not build_text:
            refuse("arguments-invalid",
                   "--variant must be NAME=RUNNER:BUILD_DIR")
        if name in spec:
            refuse("arguments-invalid", "duplicate variant %s" % name)
        spec[name] = (Path(runner_text), Path(build_text))
    if set(spec) != set(VARIANT_NAMES):
        refuse("arguments-invalid",
               "--variant must name exactly %s" % ",".join(MEASURED_VARIANTS))
    result: Dict[str, Dict[str, Any]] = {}
    for name in VARIANT_NAMES:
        runner, build_dir = spec[name]
        try:
            read_bounded(runner, 2_000_000_000, "%s runner" % name)
        except Phase75Error:
            raise
        binding = build_binding(build_dir, "%s build" % name)
        flags = normalize_flags(binding["c_flags_release"])
        if tuple(flags.split()) != VARIANTS[name]["flags"]:
            refuse("build-delta-mismatch",
                   "%s build flags are %r, expected %r"
                   % (name, flags, " ".join(VARIANTS[name]["flags"])))
        binding = dict(binding)
        binding["c_flags_release"] = flags
        result[name] = {
            "runner": runner,
            "build_dir": build_dir,
            "runner_sha256": sha_file(runner),
            "flags": flags,
            "allowed_tokens": list(VARIANTS[name]["allowed_tokens"]),
            "build": binding,
        }
    baseline_flags = result["baseline"]["flags"]
    for name in MEASURED_VARIANTS:
        check_variant_delta(baseline_flags, result[name]["flags"],
                            result[name]["allowed_tokens"], name)
    runner_shas = [result[name]["runner_sha256"] for name in VARIANT_NAMES]
    if len(set(runner_shas)) != len(runner_shas):
        refuse("binding-mismatch", "two variants name the same runner binary")
    return result


def resolve_fixtures(rkanoid: str, halt: str) -> Dict[str, Dict[str, Any]]:
    paths = {"rkanoid-fast-smoke": Path(rkanoid),
             "owned-halt-loop": Path(halt)}
    result: Dict[str, Dict[str, Any]] = {}
    for fixture_id in FIXTURE_IDS:
        path = paths[fixture_id]
        raw = read_bounded(path, 16_000_000, "fixture %s" % fixture_id)
        digest = hashlib.sha256(raw).hexdigest()
        if digest != PINNED_FIXTURE_SHA256[fixture_id]:
            refuse("receipt-fixture-mismatch",
                   "%s digest differs from the pinned fixture" % fixture_id)
        result[fixture_id] = {"id": fixture_id, "path": path,
                              "sha256": digest, "bytes": len(raw),
                              **WORKLOADS[fixture_id]}
    return result


def run_hash_gate(variants: Dict[str, Dict[str, Any]],
                  fixtures: Dict[str, Dict[str, Any]],
                  scratch: Path) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Run both pinned fixtures through every variant and prove identity."""
    rows: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for fixture_id in FIXTURE_IDS:
        spec = fixtures[fixture_id]
        rows[fixture_id] = {}
        baseline_row: Optional[Dict[str, Any]] = None
        for name in VARIANT_NAMES:
            label = "%s-%s" % (fixture_id, name)
            sample = run_runner(
                variants[name]["runner"], spec["path"],
                spec["budget_cycles"], spec["audio_cycles"], spec["profile"],
                scratch / (label + ".raw"), scratch / (label + ".pcm"),
                label, spec["sha256"])
            sample = project_sample(sample)
            verify_row(sample, fixture_id)
            if baseline_row is None:
                baseline_row = sample
            elif sample != baseline_row:
                differ = [field for field in SAMPLE_FIELDS
                          if sample[field] != baseline_row[field]]
                refuse("receipt-fixture-mismatch",
                       "%s %s differs from the baseline on %s"
                       % (fixture_id, name, ",".join(differ)))
            rows[fixture_id][name] = sample
    return rows


def run_timed_sample(runner: Path, fixture: Path, budget_cycles: int,
                     audio_cycles: int, profile: Optional[str],
                     video_path: Path, pcm_path: Path, label: str,
                     fixture_sha256: str) -> Tuple[int, Dict[str, Any]]:
    for path in (video_path, pcm_path):
        try:
            path.unlink()
        except FileNotFoundError:
            pass
        except OSError as exc:
            refuse("scratch-unsafe",
                   "%s: %s" % (label, exc.__class__.__name__))
    argv = [str(runner), "--rom", str(fixture), "--cycles", str(budget_cycles),
            "--video-output", str(video_path),
            "--audio-output", str(pcm_path),
            "--audio-cycles", str(audio_cycles)]
    if profile is not None:
        argv.extend(["--profile", profile])
    began = time.monotonic_ns()
    try:
        completed = subprocess.run(
            argv, capture_output=True, timeout=TIMING_TIMEOUT, check=False)
    except subprocess.TimeoutExpired:
        refuse("sample-timeout", "%s: the runner exceeded %.0fs"
               % (label, TIMING_TIMEOUT))
    except OSError as exc:
        refuse("sample-launch-failed",
               "%s: %s" % (label, exc.__class__.__name__))
    ended = time.monotonic_ns()
    if completed.returncode not in (0, 1):
        refuse("sample-refused", "%s: runner exit %d"
               % (label, completed.returncode))
    try:
        document = strict_json_bytes(
            completed.stdout, DRIVER_OUTPUT_LIMIT, label + " stdout")
    except BenchError as exc:
        _convert(exc)
    if not isinstance(document, dict):
        refuse("sample-malformed", "%s: output is not one JSON object" % label)
    return ended - began, project_sample(
        extract_sample(document, label, fixture_sha256))


def run_paired(variants: Dict[str, Dict[str, Any]],
               fixture: Dict[str, Any], scratch: Path,
               pairs: int) -> Dict[str, Any]:
    """Run the paired ABBA per variant in one session and record the factor."""
    budget_cycles = TIMING_FRAMES * FRAME_CYCLES
    audio_cycles = min(budget_cycles, AUDIO_MAX_CYCLES)
    recorded: Dict[str, Any] = {}
    for name in MEASURED_VARIANTS:
        baseline_ns: List[int] = []
        variant_ns: List[int] = []
        pair_rows: List[Dict[str, Any]] = []
        for pair_index, slots in enumerate(abba_order(pairs)):
            elapsed: Dict[str, int] = {}
            samples: Dict[str, Dict[str, Any]] = {}
            for slot in slots:
                role = "baseline" if slot == "a" else "variant"
                runner = variants["baseline"]["runner"] if role == "baseline" \
                    else variants[name]["runner"]
                label = "timing-%s-pair%d-%s" % (name, pair_index, role)
                ns, sample = run_timed_sample(
                    runner, fixture["path"], budget_cycles, audio_cycles,
                    fixture["profile"], scratch / (label + ".raw"),
                    scratch / (label + ".pcm"), label, fixture["sha256"])
                elapsed[role] = ns
                samples[role] = sample
            if samples["baseline"] != samples["variant"]:
                differ = [field for field in SAMPLE_FIELDS
                          if samples["baseline"][field]
                          != samples["variant"][field]]
                refuse("receipt-fixture-mismatch",
                       "%s pair %d differs from the baseline on %s"
                       % (name, pair_index, ",".join(differ)))
            base = elapsed["baseline"]
            var = elapsed["variant"]
            delta = var - base
            baseline_ns.append(base)
            variant_ns.append(var)
            pair_rows.append({
                "pair": pair_index,
                "baseline_ns": base,
                "variant_ns": var,
                "delta_ns": delta,
                "sign": (delta > 0) - (delta < 0),
            })
        base_stats = stats(baseline_ns)
        var_stats = stats(variant_ns)
        recorded[name] = {
            "pairs": pair_rows,
            "stats": {"baseline": base_stats, "variant": var_stats},
            "raw_median_ns": {"baseline": base_stats["median"],
                              "variant": var_stats["median"]},
            "factor": six(Fraction(str(base_stats["median"])) /
                          Fraction(str(var_stats["median"]))),
        }
    return {"frames": TIMING_FRAMES, "pairs": pairs, "variants": recorded}


def build_receipt(variants: Dict[str, Dict[str, Any]],
                  fixtures: Dict[str, Dict[str, Any]],
                  rows: Dict[str, Dict[str, Dict[str, Any]]],
                  paired: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "status": "measured",
        "created_utc": now_utc(),
        "host": {
            "system": "Linux",
            "machine": "x86_64",
            "python": "%d.%d.%d" % sys.version_info[:3],
        },
        "ceiling": dict(CEILING),
        "binding": {
            "fixtures": {
                fixture_id: {
                    "sha256": fixtures[fixture_id]["sha256"],
                    "bytes": fixtures[fixture_id]["bytes"],
                    "frames": fixtures[fixture_id]["frames"],
                    "budget_cycles": fixtures[fixture_id]["budget_cycles"],
                    "audio_cycles": fixtures[fixture_id]["audio_cycles"],
                    "profile": fixtures[fixture_id]["profile"],
                }
                for fixture_id in FIXTURE_IDS
            },
            "variants": {
                name: {
                    "flags": variants[name]["flags"],
                    "allowed_tokens": variants[name]["allowed_tokens"],
                    "runner_sha256": variants[name]["runner_sha256"],
                    "build": variants[name]["build"],
                }
                for name in VARIANT_NAMES
            },
            "task_driver_sha256": script_sha256(),
        },
        "fixtures": [
            {"id": fixture_id, "rows": rows[fixture_id]}
            for fixture_id in FIXTURE_IDS
        ],
        "paired": paired,
        "identical": True,
        "not_measured": [dict(item) for item in NOT_MEASURED],
        "error": None,
    }


def make_scratch(output: Path) -> Path:
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        scratch = output.parent / ("phase75-ab-scratch-%d" % os.getpid())
        scratch.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)
    return scratch


def write_receipt(receipt: Dict[str, Any], output: Path) -> None:
    validate_receipt(receipt)
    payload = (json.dumps(receipt, indent=2, allow_nan=False)
               + "\n").encode("utf-8")
    try:
        atomic_write(output, payload)
    except OSError as exc:
        refuse("output-unwritable", exc.__class__.__name__)


# ---- commands ----------------------------------------------------------------


def compare_command(args: argparse.Namespace) -> int:
    variants = collect_variants(args)
    fixtures = resolve_fixtures(args.rkanoid, args.halt)
    output = Path(args.output)
    scratch = make_scratch(output)
    rows = run_hash_gate(variants, fixtures, scratch)
    paired = run_paired(variants, fixtures["rkanoid-fast-smoke"], scratch,
                        args.pairs)
    receipt = build_receipt(variants, fixtures, rows, paired)
    write_receipt(receipt, output)
    factors = ", ".join("%s=%s" % (name, paired["variants"][name]["factor"])
                        for name in MEASURED_VARIANTS)
    print("phase75-ab: compared fixtures=%d variants=%d identical=true %s"
          % (len(rows), len(VARIANT_NAMES), factors))
    return 0


def hash_command(args: argparse.Namespace) -> int:
    variants = collect_variants(args)
    fixtures = resolve_fixtures(args.rkanoid, args.halt)
    scratch = make_scratch(Path(args.scratch) / "hash.json")
    rows = run_hash_gate(variants, fixtures, scratch)
    print("phase75-ab: hashed fixtures=%d variants=%d identical=true"
          % (len(rows), len(VARIANT_NAMES)))
    return 0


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
    print("phase75-ab: validate ok")
    return 0


def load_deck_ratio(path: Path) -> str:
    raw = read_bounded(path, RECEIPT_LIMIT, "Deck headless receipt")
    try:
        document = strict_json_bytes(raw, RECEIPT_LIMIT,
                                     "Deck headless receipt")
    except BenchError as exc:
        _convert(exc)
    if not isinstance(document, dict):
        refuse("gate-input-malformed",
               "the Deck headless receipt is not one JSON object")
    if document.get("schema") != DECK_HEADLESS_SCHEMA:
        refuse("gate-input-malformed",
               "the Deck headless receipt schema is not %s"
               % DECK_HEADLESS_SCHEMA)
    if document.get("status") != "measured":
        refuse("gate-input-malformed",
               "the Deck headless receipt is not measured")
    stats_block = document.get("stats")
    if not isinstance(stats_block, dict):
        refuse("gate-input-malformed",
               "the Deck headless receipt has no stats block")
    ratio = stats_block.get("median_core_ratio_deck")
    if not isinstance(ratio, str) or \
            re.fullmatch(r"[0-9]+\.[0-9]{6}", ratio) is None:
        refuse("gate-input-malformed",
               "stats.median_core_ratio_deck is not a six-decimal string")
    return ratio


_RETRO_RE = re.compile(
    r"^[ \t]*(?:realtime_ratio(?:_median)?)[ \t]*:[ \t]*([0-9]+(?:\.[0-9]+)?)"
    r"[ \t]*$", re.MULTILINE)


def load_retroarch_ratio(path: Path) -> str:
    raw = read_bounded(path, RECEIPT_LIMIT, "RetroArch summary")
    text = raw.decode("utf-8", "replace")
    try:
        document = strict_json_bytes(raw, RECEIPT_LIMIT, "RetroArch summary")
    except BenchError:
        document = None
    if isinstance(document, dict):
        value = _find_key(document, "realtime_ratio")
        if value is None:
            value = _find_key(document, "realtime_ratio_median")
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return "%.6f" % float(value)
        if isinstance(value, str) and \
                re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", value) is not None:
            return "%.6f" % float(value)
    match = _RETRO_RE.search(text)
    if match is None:
        refuse("gate-input-malformed",
               "the RetroArch summary has no realtime_ratio")
    return "%.6f" % float(match.group(1))


def _find_key(node: Any, key: str) -> Any:
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for value in node.values():
            found = _find_key(value, key)
            if found is not None:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _find_key(item, key)
            if found is not None:
                return found
    return None


def load_ppu_share_ppm(path: Path) -> int:
    from phase75_profile import (  # noqa: E402 - lazy: gate-only dependency
        Phase75Error as ProfileError, validate_receipt as validate_profile)

    raw = read_bounded(path, RECEIPT_LIMIT, "profile receipt")
    try:
        document = strict_json_bytes(raw, RECEIPT_LIMIT, "profile receipt")
    except BenchError as exc:
        _convert(exc)
    try:
        validate_profile(document)
    except ProfileError as exc:
        _convert(exc)
    clusters = document.get("clusters")
    if not isinstance(clusters, dict):
        refuse("gate-input-malformed", "the profile receipt has no clusters")
    shares = clusters.get("shares_ppm")
    if not isinstance(shares, dict):
        refuse("gate-input-malformed",
               "the profile receipt has no clusters.shares_ppm")
    value = shares.get("ppu")
    if isinstance(value, bool) or not isinstance(value, int):
        refuse("gate-input-malformed",
               "clusters.shares_ppm.ppu is not an integer")
    return value


def load_ab_factors(path: Path) -> Dict[str, str]:
    raw = read_bounded(path, RECEIPT_LIMIT, "A/B receipt")
    try:
        document = strict_json_bytes(raw, RECEIPT_LIMIT, "A/B receipt")
    except BenchError as exc:
        _convert(exc)
    validate_receipt(document)
    variants = document["paired"]["variants"]
    return {name: variants[name]["factor"] for name in MEASURED_VARIANTS}


def gate_command(args: argparse.Namespace) -> int:
    missing: List[str] = []
    if not args.deck or not Path(args.deck).is_file():
        missing.append("the Deck headless receipt (--deck)")
    if not args.retroarch or not Path(args.retroarch).is_file():
        missing.append("the RetroArch summary (--retroarch)")
    if missing:
        refuse("gate-blocking-human",
               "the measured Deck inputs are absent: %s; the verdict stays "
               "blocking-human until they return" % ", ".join(missing))
    ppu_share_ppm = load_ppu_share_ppm(Path(args.profile))
    levers = load_ab_factors(Path(args.ab))
    core_ratio = load_deck_ratio(Path(args.deck))
    retroarch_ratio = load_retroarch_ratio(Path(args.retroarch))
    result = decide(core_ratio, retroarch_ratio, ppu_share_ppm, levers)
    for name in sorted(result["levers"]):
        print("phase75-ab: lever %s=%s%s" % (
            name, result["levers"][name],
            " regression" if name in result["lever_regressions"] else ""))
    print("phase75-ab: gate core_ratio_deck=%s retroarch_ratio=%s "
          "frontend_factor=%s gap=%s ppu_ceiling=%s required_lever_sum=%s "
          "lever_sum=%s path=%s frontend_track=%s"
          % (result["core_ratio_deck"], result["retroarch_ratio"],
             result["frontend_factor"], result["gap"],
             result["ppu_ceiling"], result["required_lever_sum"],
             result["lever_sum"], result["path"],
             str(result["frontend_track"]).lower()))
    if args.output:
        record = {
            "schema": GATE_SCHEMA,
            "created_utc": now_utc(),
            "inputs": {
                "ppu_share_ppm": ppu_share_ppm,
                "core_ratio_deck": core_ratio,
                "retroarch_ratio": retroarch_ratio,
                "levers": dict(levers),
            },
            "result": result,
        }
        payload = (json.dumps(record, indent=2, allow_nan=False)
                   + "\n").encode("utf-8")
        try:
            atomic_write(Path(args.output), payload)
        except OSError as exc:
            refuse("output-unwritable", exc.__class__.__name__)
    return 0


def bounded_int(low: int, high: int):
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


def add_variant_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--baseline-runner", required=True)
    parser.add_argument("--baseline-build-dir", required=True)
    parser.add_argument("--variant", action="append", default=[],
                        help="NAME=RUNNER:BUILD_DIR for lto, march, and pgo")
    parser.add_argument("--rkanoid", required=True,
                        help="path to rkanoid-fast-smoke.bin")
    parser.add_argument("--halt", required=True,
                        help="path to owned-halt-loop.gba")


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(prog="phase75_ab.py", description=__doc__)
    sub = parser.add_subparsers(dest="command", parser_class=Parser)
    compare = sub.add_parser(
        "compare", help="identical-hash gate plus the paired ABBA factor")
    add_variant_arguments(compare)
    compare.add_argument("--pairs", type=bounded_int(MIN_PAIRS, MAX_PAIRS),
                         default=DEFAULT_PAIRS)
    compare.add_argument("--output", required=True)
    hash_parser = sub.add_parser(
        "hash", help="identical-hash gate only (the container smoke path)")
    add_variant_arguments(hash_parser)
    hash_parser.add_argument("--scratch", required=True)
    validate = sub.add_parser(
        "validate", help="validate an A/B receipt (hermetic)")
    validate.add_argument("--receipt", required=True)
    validate.add_argument("--expect-sha256", default=None)
    gate = sub.add_parser(
        "gate", help="apply the D2 arithmetic; refuse without the Deck inputs")
    gate.add_argument("--profile", required=True)
    gate.add_argument("--ab", required=True)
    gate.add_argument("--deck", default=None)
    gate.add_argument("--retroarch", default=None)
    gate.add_argument("--output", default=None)
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    try:
        args = build_parser().parse_args(argv)
        if args.command == "compare":
            return compare_command(args)
        if args.command == "hash":
            return hash_command(args)
        if args.command == "validate":
            return validate_command(args)
        if args.command == "gate":
            return gate_command(args)
        refuse("arguments-invalid",
               "subcommand not available: %s" % (args.command,))
    except Phase75Error as exc:
        print("phase75-ab: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except BenchError as exc:
        print("phase75-ab: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except Phase60Error as exc:
        print("phase75-ab: refused %s: %s" % (exc.code, exc.detail),
              file=sys.stderr)
        return 2
    except OSError as exc:
        print("phase75-ab: refused io-error: %s" % exc, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
