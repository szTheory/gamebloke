"""Hermetic tests for the Phase 75 attribution profile receipt.

Every case parses synthetic callgrind text or mutates an in-memory receipt. The
test reads no fixture, runs no subprocess, and uses no network: it proves the
two-capture subtraction, the cluster classifier, the recompute-on-validate
refusals, the pinned fixture pairs, the -fno-inline build identity, the path
redaction, the duplicate-symbol refusal, and the dominance boundary directly.
"""
from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

import phase75_profile as profile

FIXTURE_SHA = "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48"
HALT_FIXTURE_SHA = (
    "fe9e44216a4cb4ec84adcd8987451cb31025b6cd8ed3b3d1592650ac503cacbe")

WARMUP_REPORT = """\
--------------------------------------------------------------------------------
Profile data file 'callgrind-warmup.out' (creator: callgrind-3.26.0)
--------------------------------------------------------------------------------
Ir                file:function
--------------------------------------------------------------------------------
 2,000,000 ( 40.00%)  /build/foo.c:gbl_ppu_project_composed_row [/build/libretro_session]
 1,000,000 ( 20.00%)  /build/bar.c:gbl_bus_quote_waitcnt [/build/libretro_session]
   500,000 ( 10.00%)  /build/baz.c:gbl_cpu_run_audio_path [/build/libretro_session]
   500,000 ( 10.00%)  /build/qux.c:memcpy [/build/libretro_session]
   500,000 ( 10.00%)  /build/quux.c:gbl_audio_mix [/build/libretro_session]
"""

TOTAL_REPORT = """\
--------------------------------------------------------------------------------
Profile data file 'callgrind-total.out' (creator: callgrind-3.26.0)
--------------------------------------------------------------------------------
Ir                file:function
--------------------------------------------------------------------------------
 6,000,000 ( 44.44%)  /build/foo.c:gbl_ppu_project_composed_row [/build/libretro_session]
 3,000,000 ( 22.22%)  /build/bar.c:gbl_bus_quote_waitcnt [/build/libretro_session]
 1,500,000 ( 11.11%)  /build/baz.c:gbl_cpu_run_audio_path [/build/libretro_session]
 1,500,000 ( 11.11%)  /build/qux.c:memcpy [/build/libretro_session]
 1,500,000 ( 11.11%)  /build/quux.c:gbl_audio_mix [/build/libretro_session]
"""


def subtract_reports() -> tuple[List[Dict[str, Any]], int]:
    total = profile.parse_callgrind_annotate(TOTAL_REPORT)
    warmup = profile.parse_callgrind_annotate(WARMUP_REPORT)
    return profile.subtract_leaves(total, warmup)


def base_leaves() -> List[Dict[str, Any]]:
    return [
        {"symbol": "gbl_ppu_project_composed_row", "self": 4_000_000},
        {"symbol": "gbl_bus_quote_waitcnt", "self": 2_000_000},
        {"symbol": "gbl_cpu_run_audio_path", "self": 1_000_000},
        {"symbol": "memcpy", "self": 1_000_000},
        {"symbol": "gbl_audio_mix", "self": 1_000_000},
    ]


def valid_receipt(label: str = "rkanoid-fast-smoke",
                  fixture_sha: str = FIXTURE_SHA) -> Dict[str, Any]:
    return profile.build_receipt(
        tool_version="valgrind-3.26.0",
        captures=2,
        host={
            "runner_image": "ubuntu-26.04",
            "arch": "x86_64",
            "cpu_model": "AMD EPYC 9V74 80-Core Processor",
            "kernel": "7.0.0-1024-azure",
        },
        build={
            "build_type": "Release",
            "c_flags_release": "-O3 -DNDEBUG -g -fno-inline",
            "compiler": "cc (Ubuntu 15.2.0-16ubuntu1) 15.2.0",
        },
        workload={
            "fixture_sha256": fixture_sha,
            "warmup_frames": profile.WARMUP_FRAMES,
            "measured_frames": profile.MEASURED_FRAMES,
            "total_frames": profile.TOTAL_FRAMES,
            "schedule": "runs=600,start=5:3,a=8:2,right=10:2",
            "label": label,
        },
        leaves=base_leaves(),
        created_utc="2026-12-21T00:00:00Z")


def receipt_from_leaves(leaves: List[Dict[str, Any]]) -> Dict[str, Any]:
    return profile.build_receipt(
        tool_version="valgrind-3.26.0",
        captures=2,
        host={
            "runner_image": "ubuntu-26.04",
            "arch": "x86_64",
            "cpu_model": "AMD EPYC 9V74 80-Core Processor",
            "kernel": "7.0.0-1024-azure",
        },
        build={
            "build_type": "Release",
            "c_flags_release": "-O3 -DNDEBUG -g -fno-inline",
            "compiler": "cc (Ubuntu 15.2.0-16ubuntu1) 15.2.0",
        },
        workload={
            "fixture_sha256": FIXTURE_SHA,
            "warmup_frames": profile.WARMUP_FRAMES,
            "measured_frames": profile.MEASURED_FRAMES,
            "total_frames": profile.TOTAL_FRAMES,
            "schedule": "runs=600,start=5:3,a=8:2,right=10:2",
            "label": "rkanoid-fast-smoke",
        },
        leaves=leaves,
        created_utc="2026-12-21T00:00:00Z")


class SubtractionTest(unittest.TestCase):
    def test_exact_integer_subtraction(self) -> None:
        leaves, grand = subtract_reports()
        by_symbol = {leaf["symbol"]: leaf for leaf in leaves}
        self.assertEqual(by_symbol["gbl_ppu_project_composed_row"]["self"],
                         4_000_000)
        self.assertEqual(by_symbol["gbl_bus_quote_waitcnt"]["self"], 2_000_000)
        self.assertEqual(by_symbol["gbl_cpu_run_audio_path"]["self"], 1_000_000)
        self.assertEqual(by_symbol["memcpy"]["self"], 1_000_000)
        self.assertEqual(by_symbol["gbl_audio_mix"]["self"], 1_000_000)
        self.assertEqual(grand, 9_000_000)
        for leaf in leaves:
            self.assertEqual(leaf["share_ppm"],
                             leaf["self"] * 1_000_000 // grand)

    def test_negative_subtraction_refused(self) -> None:
        warmup = [{"symbol": "gbl_ppu_x", "self": 10, "share_ppm": 0}]
        total = [{"symbol": "gbl_ppu_x", "self": 5, "share_ppm": 0}]
        with self.assertRaises(profile.Phase75Error) as raised:
            profile.subtract_leaves(total, warmup)
        self.assertEqual(raised.exception.code, "receipt-subtraction-mismatch")

    def test_zero_remainder_refused(self) -> None:
        warmup = [{"symbol": "gbl_ppu_x", "self": 10, "share_ppm": 0}]
        total = [{"symbol": "gbl_ppu_x", "self": 10, "share_ppm": 0}]
        with self.assertRaises(profile.Phase75Error) as raised:
            profile.subtract_leaves(total, warmup)
        self.assertEqual(raised.exception.code, "receipt-subtraction-mismatch")


class ClusterTest(unittest.TestCase):
    def test_raw_counts_sum_to_total(self) -> None:
        leaves, grand = subtract_reports()
        counts, shares, total = profile.cluster_shares(leaves)
        self.assertEqual(total, grand)
        self.assertEqual(sum(counts.values()), grand)
        self.assertEqual(counts["ppu"], 4_000_000)
        self.assertEqual(counts["bus"], 2_000_000)
        self.assertEqual(counts["cpu_loop"], 1_000_000)
        self.assertEqual(counts["audio"], 1_000_000)
        self.assertEqual(counts["other"], 1_000_000)
        self.assertEqual(set(counts),
                         {"ppu", "bus", "cpu_loop", "audio", "other"})

    def test_shares_recomputed_from_counts(self) -> None:
        leaves, _grand = subtract_reports()
        counts, shares, total = profile.cluster_shares(leaves)
        for name, count in counts.items():
            self.assertEqual(shares[name], count * 1_000_000 // total)

    def test_cpu_prefix_wins_over_audio_prefix(self) -> None:
        # gbl_cpu_run_audio_path is the CPU interpreter loop, not audio.
        counts, _shares, _total = profile.cluster_shares(
            [{"symbol": "gbl_cpu_run_audio_path", "self": 10,
              "share_ppm": 0}])
        self.assertEqual(counts["cpu_loop"], 10)
        self.assertEqual(counts["audio"], 0)


class ValidateReceiptTest(unittest.TestCase):
    def assert_refused(self, mutate, code: str) -> None:
        receipt = valid_receipt()
        mutate(receipt)
        with self.assertRaises((profile.Phase75Error,
                                profile.Phase60Error)) as raised:
            profile.validate_receipt(receipt)
        self.assertEqual(raised.exception.code, code,
                         "expected %s, got %s"
                         % (code, raised.exception.code))

    def test_valid_receipt_accepted(self) -> None:
        profile.validate_receipt(valid_receipt())

    def test_owned_halt_loop_pair_accepted(self) -> None:
        receipt = valid_receipt(label="owned-halt-loop",
                                fixture_sha=HALT_FIXTURE_SHA)
        profile.validate_receipt(receipt)

    def test_mismatched_fixture_pair_refused(self) -> None:
        self.assert_refused(
            lambda r: r["workload"].__setitem__(
                "fixture_sha256", HALT_FIXTURE_SHA),
            "receipt-fixture-mismatch")

    def test_unknown_key_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("extra", 1), "receipt-key-unknown")

    def test_path_refused(self) -> None:
        self.assert_refused(
            lambda r: r["workload"].__setitem__(
                "schedule", "/" + "home/runner/work/x"),
            "receipt-path-escape")

    def test_missing_fno_inline_refused(self) -> None:
        self.assert_refused(
            lambda r: r["build"].__setitem__(
                "c_flags_release", "-O3 -DNDEBUG -g"),
            "wrong-build-identity")

    def test_debug_build_refused(self) -> None:
        self.assert_refused(
            lambda r: r["build"].__setitem__("build_type", "Debug"),
            "wrong-build-identity")

    def test_share_ppm_mismatch_refused(self) -> None:
        self.assert_refused(
            lambda r: r["dominance"]["leaves"][0].__setitem__(
                "share_ppm", 1),
            "receipt-dominance-mismatch")

    def test_cluster_count_mismatch_refused(self) -> None:
        self.assert_refused(
            lambda r: r["clusters"]["counts"].__setitem__("ppu", 1),
            "receipt-cluster-mismatch")

    def test_cluster_share_mismatch_refused(self) -> None:
        self.assert_refused(
            lambda r: r["clusters"]["shares_ppm"].__setitem__("bus", 1),
            "receipt-cluster-mismatch")

    def test_cluster_mapping_mismatch_refused(self) -> None:
        self.assert_refused(
            lambda r: r["clusters"]["mapping"].__setitem__("ppu", "gbl_cpu_"),
            "receipt-cluster-mismatch")

    def test_cluster_total_mismatch_refused(self) -> None:
        self.assert_refused(
            lambda r: r["clusters"].__setitem__("total_self", 1),
            "receipt-cluster-mismatch")

    def test_duplicate_symbol_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            receipt["dominance"]["leaves"] = [
                {"symbol": "gbl_ppu_x", "self": 300_000, "share_ppm": 300_000},
                {"symbol": "gbl_ppu_x", "self": 300_000, "share_ppm": 300_000},
                {"symbol": "memcpy", "self": 400_000, "share_ppm": 400_000},
            ]
            receipt["dominance"]["verdict"] = "dominant"
            receipt["dominance"]["dominant_leaf"] = "memcpy"
            receipt["dominance"]["total_self"] = 1_000_000
            receipt["clusters"] = profile.build_clusters(
                receipt["dominance"]["leaves"])
        self.assert_refused(mutate, "receipt-dominance-mismatch")

    def test_unsorted_leaves_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            receipt["dominance"]["leaves"] = list(
                reversed(receipt["dominance"]["leaves"]))
        self.assert_refused(mutate, "receipt-dominance-mismatch")

    def test_warmup_window_mismatch_refused(self) -> None:
        self.assert_refused(
            lambda r: r["workload"].__setitem__("warmup_frames", 60),
            "receipt-schema-mismatch")

    def test_changed_claim_refused(self) -> None:
        self.assert_refused(
            lambda r: r["claim"].__setitem__("ceiling", "faster than arm64"),
            "receipt-ceiling-mismatch")

    def test_non_x86_64_host_refused(self) -> None:
        self.assert_refused(
            lambda r: r["host"].__setitem__("arch", "arm64"),
            "receipt-schema-mismatch")


class DominanceTest(unittest.TestCase):
    def test_boundary_is_inclusive(self) -> None:
        receipt = receipt_from_leaves([
            {"symbol": "gbl_ppu_edge", "self": 200_000},
            {"symbol": "memcpy", "self": 160_000},
            {"symbol": "memset", "self": 160_000},
            {"symbol": "memmove", "self": 160_000},
            {"symbol": "strlen", "self": 160_000},
            {"symbol": "strcmp", "self": 160_000},
        ])
        self.assertEqual(receipt["dominance"]["verdict"], "dominant")
        self.assertEqual(receipt["dominance"]["dominant_leaf"], "gbl_ppu_edge")

    def test_no_dominant_cost(self) -> None:
        receipt = receipt_from_leaves([
            {"symbol": "gbl_ppu_a", "self": 190_000},
            {"symbol": "gbl_bus_a", "self": 190_000},
            {"symbol": "gbl_cpu_a", "self": 190_000},
            {"symbol": "gbl_audio_a", "self": 190_000},
            {"symbol": "memcpy", "self": 190_000},
            {"symbol": "memset", "self": 50_000},
        ])
        self.assertEqual(receipt["dominance"]["verdict"], "no-dominant-cost")
        self.assertIsNone(receipt["dominance"]["dominant_leaf"])
        profile.validate_receipt(receipt)


class BuildIdentityTest(unittest.TestCase):
    def test_attribution_cache_accepted(self) -> None:
        cache = {
            "CMAKE_BUILD_TYPE": "Release",
            "CMAKE_C_FLAGS": "",
            "CMAKE_C_FLAGS_RELEASE": "-O3 -DNDEBUG -g -fno-inline",
            "CMAKE_C_COMPILER": "/usr/bin/cc",
        }
        self.assertEqual(profile.verify_attribution_cache(cache), "/usr/bin/cc")

    def test_optimized_cache_refused(self) -> None:
        cache = {
            "CMAKE_BUILD_TYPE": "Release",
            "CMAKE_C_FLAGS": "",
            "CMAKE_C_FLAGS_RELEASE": "-O3 -DNDEBUG -g",
            "CMAKE_C_COMPILER": "/usr/bin/cc",
        }
        with self.assertRaises(profile.Phase75Error) as raised:
            profile.verify_attribution_cache(cache)
        self.assertEqual(raised.exception.code, "wrong-build-identity")


class RunnerStatusTest(unittest.TestCase):
    def test_complete_accepted(self) -> None:
        self.assertTrue(profile.runner_status_ok({"status": "COMPLETE"}))

    def test_cycle_budget_timeout_accepted(self) -> None:
        self.assertTrue(profile.runner_status_ok(
            {"status": "TIMEOUT", "reason": "cycle-budget"}))

    def test_named_stop_refused(self) -> None:
        self.assertFalse(profile.runner_status_ok(
            {"status": "TIMEOUT", "reason": "named-stop"}))
        self.assertFalse(profile.runner_status_ok(
            {"status": "REFUSED", "reason": "bad-profile"}))
        self.assertFalse(profile.runner_status_ok(None))


class CliTest(unittest.TestCase):
    def test_parse_then_validate_through_cli(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            total = Path(temp) / "total.txt"
            warmup = Path(temp) / "warmup.txt"
            output = Path(temp) / "receipt.json"
            total.write_text(TOTAL_REPORT, encoding="utf-8")
            warmup.write_text(WARMUP_REPORT, encoding="utf-8")
            status = profile.main([
                "parse",
                "--total", str(total),
                "--warmup", str(warmup),
                "--output", str(output),
                "--tool-version", "valgrind-3.26.0",
                "--runner-image", "ubuntu-26.04",
                "--arch", "x86_64",
                "--cpu-model", "AMD EPYC 9V74 80-Core Processor",
                "--kernel", "7.0.0-1024-azure",
                "--compiler", "cc (Ubuntu 15.2.0-16ubuntu1) 15.2.0",
                "--fixture-sha", FIXTURE_SHA,
                "--schedule", "runs=600,start=5:3,a=8:2,right=10:2",
                "--label", "rkanoid-fast-smoke",
            ])
            self.assertEqual(status, 0)
            self.assertTrue(output.is_file())
            self.assertEqual(
                profile.main(["validate", "--receipt", str(output)]), 0)

    def test_parse_refuses_optimized_flags_through_cli(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            total = Path(temp) / "total.txt"
            warmup = Path(temp) / "warmup.txt"
            output = Path(temp) / "receipt.json"
            total.write_text(TOTAL_REPORT, encoding="utf-8")
            warmup.write_text(WARMUP_REPORT, encoding="utf-8")
            status = profile.main([
                "parse",
                "--total", str(total),
                "--warmup", str(warmup),
                "--output", str(output),
                "--tool-version", "valgrind-3.26.0",
                "--runner-image", "ubuntu-26.04",
                "--arch", "x86_64",
                "--cpu-model", "AMD EPYC 9V74 80-Core Processor",
                "--kernel", "7.0.0-1024-azure",
                "--compiler", "cc (Ubuntu 15.2.0-16ubuntu1) 15.2.0",
                "--c-flags-release", "-O3 -DNDEBUG -g",
                "--fixture-sha", FIXTURE_SHA,
                "--schedule", "runs=600,start=5:3,a=8:2,right=10:2",
                "--label", "rkanoid-fast-smoke",
            ])
            self.assertEqual(status, 2)
            self.assertFalse(output.is_file())


if __name__ == "__main__":
    unittest.main()
