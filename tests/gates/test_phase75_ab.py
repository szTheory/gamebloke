"""Hermetic tests for the Phase 75 A/B receipt and decision gate.

Every case builds an in-memory receipt and mutates it, or calls a pure helper
with synthetic values. The test reads no fixture, runs no subprocess, uses no
network, and never touches a build tree.
"""
from __future__ import annotations

import copy
import io
import contextlib
import unittest
from fractions import Fraction
from typing import Any, Dict, List

import phase75_ab as ab

BUILD = {
    "type": "Release",
    "compiler_id": "gcc",
    "compiler_version": "15.2.0",
    "c_flags": "",
    "c_flags_release": "-O3 -DNDEBUG",
}
FIXTURE_BYTES = {"rkanoid-fast-smoke": 182816, "owned-halt-loop": 576}
PAIR_TIMES = {
    "lto": ([100, 200, 300], [90, 190, 290]),
    "march": ([100, 200, 300], [99, 199, 299]),
    "pgo": ([100, 200, 300], [80, 180, 280]),
}


def sample_for(fixture_id: str, **overrides: Any) -> Dict[str, Any]:
    row = dict(ab.PINNED_ROWS[fixture_id])
    row.update(overrides)
    return row


def paired_variant(name: str) -> Dict[str, Any]:
    baseline, variant = PAIR_TIMES[name]
    pairs: List[Dict[str, Any]] = []
    for index, (base, var) in enumerate(zip(baseline, variant)):
        delta = var - base
        pairs.append({
            "pair": index,
            "baseline_ns": base,
            "variant_ns": var,
            "delta_ns": delta,
            "sign": (delta > 0) - (delta < 0),
        })
    base_stats = ab.stats(baseline)
    var_stats = ab.stats(variant)
    return {
        "pairs": pairs,
        "stats": {"baseline": base_stats, "variant": var_stats},
        "raw_median_ns": {"baseline": base_stats["median"],
                          "variant": var_stats["median"]},
        "factor": ab.six(Fraction(str(base_stats["median"])) /
                         Fraction(str(var_stats["median"]))),
    }


def valid_receipt() -> Dict[str, Any]:
    fixture_bindings = {}
    for fixture_id in ab.FIXTURE_IDS:
        workload = ab.WORKLOADS[fixture_id]
        fixture_bindings[fixture_id] = {
            "sha256": ab.PINNED_FIXTURE_SHA256[fixture_id],
            "bytes": FIXTURE_BYTES[fixture_id],
            "frames": workload["frames"],
            "budget_cycles": workload["budget_cycles"],
            "audio_cycles": workload["audio_cycles"],
            "profile": workload["profile"],
        }
    variant_bindings = {}
    for index, name in enumerate(ab.VARIANT_NAMES):
        build = copy.deepcopy(BUILD)
        build["c_flags_release"] = " ".join(ab.VARIANTS[name]["flags"])
        variant_bindings[name] = {
            "flags": " ".join(ab.VARIANTS[name]["flags"]),
            "allowed_tokens": list(ab.VARIANTS[name]["allowed_tokens"]),
            "runner_sha256": ("%x" % (index + 1)) * 64,
            "build": build,
        }
    return {
        "schema": ab.SCHEMA,
        "status": "measured",
        "created_utc": "2026-12-22T00:00:00Z",
        "host": {"system": "Linux", "machine": "x86_64",
                 "python": "3.15.2"},
        "ceiling": copy.deepcopy(ab.CEILING),
        "binding": {
            "fixtures": fixture_bindings,
            "variants": variant_bindings,
            "task_driver_sha256": ab.script_sha256(),
        },
        "fixtures": [
            {"id": fixture_id,
             "rows": {name: sample_for(fixture_id)
                      for name in ab.VARIANT_NAMES}}
            for fixture_id in ab.FIXTURE_IDS
        ],
        "paired": {
            "frames": ab.TIMING_FRAMES,
            "pairs": 3,
            "variants": {name: paired_variant(name)
                         for name in ab.MEASURED_VARIANTS},
        },
        "identical": True,
        "not_measured": copy.deepcopy(list(ab.NOT_MEASURED)),
        "error": None,
    }


class ValidateReceiptTest(unittest.TestCase):
    def assert_refused(self, mutate, code: str) -> None:
        receipt = valid_receipt()
        mutate(receipt)
        with self.assertRaises(ab.Phase75Error) as raised:
            ab.validate_receipt(receipt)
        self.assertEqual(raised.exception.code, code,
                         "expected %s, got %s: %s"
                         % (code, raised.exception.code,
                            raised.exception.detail))

    def test_valid_receipt_passes(self) -> None:
        summary = ab.validate_receipt(valid_receipt())
        self.assertEqual(summary["status"], "measured")
        self.assertEqual(summary["fixtures"], 2)
        self.assertEqual(summary["variants"], 4)
        self.assertIn("lto", summary["factors"])

    def test_schema_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("schema", "gamebloke.phase75-ab/0"),
            "receipt-schema-mismatch")

    def test_unknown_key_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("verdict", "ok"),
            "receipt-malformed")

    def test_pinned_hash_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0]["rows"]["lto"].__setitem__(
                "video_sha256", "0" * 64),
            "receipt-fixture-mismatch")

    def test_semantic_state_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][1]["rows"]["march"].__setitem__(
                "semantic_state", "present"),
            "receipt-fixture-mismatch")

    def test_semantic_case_id_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][1]["rows"]["pgo"].__setitem__(
                "semantic_case_id", 7),
            "receipt-fixture-mismatch")

    def test_missing_identical_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.pop("identical"),
            "receipt-malformed")

    def test_false_identical_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("identical", False),
            "receipt-fixture-mismatch")

    def test_abba_order_alternates(self) -> None:
        self.assertEqual(ab.abba_order(4),
                         [("a", "b"), ("b", "a"), ("a", "b"), ("b", "a")])

    def test_factor_recompute_is_refused_when_tampered(self) -> None:
        self.assert_refused(
            lambda r: r["paired"]["variants"]["lto"].__setitem__(
                "factor", "1.000000"),
            "receipt-factor-mismatch")

    def test_pair_delta_is_recomputed(self) -> None:
        self.assert_refused(
            lambda r: r["paired"]["variants"]["pgo"]["pairs"][0].__setitem__(
                "delta_ns", 1),
            "receipt-malformed")

    def test_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"]["variants"]["lto"].__setitem__(
                "flags", "-O3 -DNDEBUG /usr/bin/gcc"),
            "receipt-path-escape")

    def test_threshold_claim_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("threshold", 1.0),
            "receipt-claim-violated")

    def test_ceiling_mutation_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("real_time_claim", True),
            "receipt-ceiling-violated")

    def test_duplicate_runner_digest_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"]["variants"]["lto"].__setitem__(
                "runner_sha256",
                r["binding"]["variants"]["baseline"]["runner_sha256"]),
            "binding-mismatch")

    def test_stale_driver_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].__setitem__(
                "task_driver_sha256", "0" * 64),
            "stale-driver")

    def test_missing_paired_variant_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["paired"]["variants"].pop("march"),
            "receipt-malformed")

    def test_missing_not_measured_entry_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["not_measured"].pop(),
            "receipt-malformed")

    def test_non_x86_64_host_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["host"].__setitem__("machine", "arm64"),
            "receipt-host-unsupported")


class VariantDeltaTest(unittest.TestCase):
    def test_one_flag_is_accepted(self) -> None:
        ab.check_variant_delta("-O3 -DNDEBUG", "-O3 -DNDEBUG -flto",
                               ("-flto",), "lto")

    def test_march_v2_is_accepted(self) -> None:
        ab.check_variant_delta("-O3 -DNDEBUG",
                               "-O3 -DNDEBUG -march=x86-64-v2",
                               ("-march=x86-64-v2",), "march")

    def test_pgo_pair_is_accepted(self) -> None:
        ab.check_variant_delta(
            "-O3 -DNDEBUG",
            "-O3 -DNDEBUG -fprofile-use=<pgo-data> -Wno-missing-profile",
            ("-fprofile-use=<pgo-data>", "-Wno-missing-profile"), "pgo")

    def test_two_flags_are_refused(self) -> None:
        with self.assertRaises(ab.Phase75Error) as raised:
            ab.check_variant_delta(
                "-O3 -DNDEBUG",
                "-O3 -DNDEBUG -flto -march=x86-64-v2", ("-flto",), "lto")
        self.assertEqual(raised.exception.code, "build-delta-mismatch")

    def test_march_native_is_refused(self) -> None:
        with self.assertRaises(ab.Phase75Error) as raised:
            ab.check_variant_delta(
                "-O3 -DNDEBUG", "-O3 -DNDEBUG -march=native",
                ("-march=native",), "march")
        self.assertEqual(raised.exception.code, "march-native-refused")

    def test_other_march_is_refused(self) -> None:
        with self.assertRaises(ab.Phase75Error) as raised:
            ab.check_variant_delta(
                "-O3 -DNDEBUG", "-O3 -DNDEBUG -march=x86-64-v3",
                ("-march=x86-64-v3",), "march")
        self.assertEqual(raised.exception.code, "march-unsupported")


class DecideTest(unittest.TestCase):
    def test_core_exactly_one_is_not_path_a(self) -> None:
        result = ab.decide("1.0", "0.5", 0, {"lto": "99.0"})
        self.assertEqual(result["path"], "B")

    def test_core_below_one_with_sufficient_sum_is_path_a(self) -> None:
        result = ab.decide("0.99", "0.50", 265000,
                           {"lto": "1.10", "march": "1.05"})
        self.assertEqual(result["path"], "A")
        self.assertEqual(result["required_lever_sum"], "1.262626")
        self.assertEqual(result["lever_sum"], "2.150000")

    def test_frontend_exactly_115_does_not_open_track(self) -> None:
        result = ab.decide("1.15", "1.0", 0, {})
        self.assertEqual(result["frontend_factor"], "1.150000")
        self.assertFalse(result["frontend_track"])

    def test_frontend_above_115_opens_track(self) -> None:
        result = ab.decide("1.1501", "1.0", 0, {})
        self.assertTrue(result["frontend_track"])

    def test_every_number_is_six_decimals(self) -> None:
        result = ab.decide("0.8", "0.5", 300000, {"lto": "1.1"})
        for key in ("core_ratio_deck", "retroarch_ratio", "frontend_factor",
                    "gap", "ppu_ceiling", "required_lever_sum", "lever_sum"):
            self.assertRegex(result[key], r"^[0-9]+\.[0-9]{6}$")

    def test_insufficient_sum_is_path_b(self) -> None:
        result = ab.decide("0.99", "0.50", 0, {"lto": "1.0"})
        self.assertEqual(result["path"], "B")

    def test_sub_one_lever_is_named_a_regression(self) -> None:
        # A factor below 1.0 measured a slowdown. D2 keeps the literal sum,
        # so it stays in the arithmetic, but the gate must name it.
        result = ab.decide("0.99", "0.50", 0,
                           {"lto": "1.048104", "march": "0.979112"})
        self.assertEqual(result["lever_regressions"], ["march"])
        self.assertEqual(result["lever_sum"], "2.027216")

    def test_all_levers_above_one_report_no_regression(self) -> None:
        result = ab.decide("0.99", "0.50", 0, {"lto": "1.1", "pgo": "1.02"})
        self.assertEqual(result["lever_regressions"], [])


class GateRefusalTest(unittest.TestCase):
    def test_gate_refuses_without_deck_inputs(self) -> None:
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            code = ab.main(["gate", "--profile", "/nonexistent/profile.json",
                            "--ab", "/nonexistent/ab.json"])
        self.assertEqual(code, 2)
        self.assertIn("gate-blocking-human", stderr.getvalue())


class PinnedRowTest(unittest.TestCase):
    def test_pinned_row_passes(self) -> None:
        for fixture_id in ab.FIXTURE_IDS:
            ab.verify_row(sample_for(fixture_id), fixture_id)

    def test_pcm_mismatch_is_refused(self) -> None:
        with self.assertRaises(ab.Phase75Error) as raised:
            ab.verify_row(
                sample_for("owned-halt-loop", pcm_sha256="0" * 64),
                "owned-halt-loop")
        self.assertEqual(raised.exception.code, "receipt-fixture-mismatch")

    def test_counter_mismatch_is_refused(self) -> None:
        with self.assertRaises(ab.Phase75Error) as raised:
            ab.verify_row(
                sample_for("rkanoid-fast-smoke", wait_cycles=1),
                "rkanoid-fast-smoke")
        self.assertEqual(raised.exception.code, "receipt-fixture-mismatch")


if __name__ == "__main__":
    unittest.main()
