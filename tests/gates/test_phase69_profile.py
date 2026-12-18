"""Hermetic tests for the Phase 69 x86_64 profile receipt.

Every case parses synthetic profiler text or mutates an in-memory receipt. The
test reads no fixture, runs no subprocess, and uses no network: it proves the
parsers, the dominance rule, the path redaction, the pinned claim, the build
identity and the recomputation refusals directly.
"""
from __future__ import annotations

import copy
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict

import phase69_profile as profile

FIXTURE_SHA = "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48"

PERF_REPORT = """\
# Overhead  Shared Object       Symbol
# ........  .................  ..............................
#
    45.00%  libretro_session    [.] gbl_cpu_run
    15.00%  libc.so.6           [.] memcpy
     5.00%  [kernel.kallsyms]   [k] native_write_msr
"""

FLAT_REPORT = """\
# Overhead  Shared Object       Symbol
    10.00%  libretro_session    [.] first
    10.00%  libretro_session    [.] second
"""

CALLGRIND_REPORT = """\
--------------------------------------------------------------------------------
Profile data file 'callgrind.out' (creator: callgrind-3.22.0)
--------------------------------------------------------------------------------
Events shown:     Ir
Include (Ir):    no
--------------------------------------------------------------------------------
Ir                file:function
--------------------------------------------------------------------------------
 5,000,000 ( 50.00%)  /build/foo.c:gbl_cpu_run [/build/libretro_session]
 2,000,000 ( 20.00%)  /build/bar.c:memcpy [/build/libretro_session]
 1,000,000 ( 10.00%)  ???:helper
"""


def valid_receipt() -> Dict[str, Any]:
    leaves = [
        {"symbol": "gbl_cpu_run", "self": 450000, "share_ppm": 450000},
        {"symbol": "memcpy", "self": 150000, "share_ppm": 150000},
    ]
    return {
        "schema": profile.SCHEMA,
        "created_utc": "2026-12-18T00:00:00Z",
        "tool": "perf",
        "tool_version": "perf version 6.8.12",
        "fallback_reason": None,
        "captures": 2,
        "host": {
            "runner_image": "ubuntu-26.04",
            "arch": "x86_64",
            "cpu_model": "AMD EPYC 7763",
            "kernel": "6.8.0-1021-azure",
        },
        "build": {
            "build_type": "Release",
            "c_flags_release": "-O3 -DNDEBUG -g",
            "compiler": "gcc (Ubuntu 13.3.0-6ubuntu2~24.04) 13.3.0",
        },
        "workload": {
            "fixture_sha256": FIXTURE_SHA,
            "frames": 40,
            "schedule": "runs=40,start=5:3,a=8:2,right=10:2",
            "label": "profile",
        },
        "dominance": {
            "bar_percent": 20,
            "unit": "percent-ppm",
            "total_self": 1000000,
            "verdict": "dominant",
            "dominant_leaf": "gbl_cpu_run",
            "leaves": leaves,
        },
        "claim": profile.pinned_claim("perf", FIXTURE_SHA, "ubuntu-26.04"),
    }


class ParseTest(unittest.TestCase):
    def test_perf_dominant(self) -> None:
        leaves = profile.parse_perf_report(PERF_REPORT)
        self.assertEqual(leaves[0]["symbol"], "gbl_cpu_run")
        self.assertEqual(leaves[0]["self"], 450000)
        self.assertEqual(leaves[0]["share_ppm"], 450000)
        verdict = profile.dominance(leaves, 1000000, 2)
        self.assertEqual(verdict["verdict"], "dominant")
        self.assertEqual(verdict["dominant_leaf"], "gbl_cpu_run")

    def test_perf_flat_is_no_dominant_cost(self) -> None:
        leaves = profile.parse_perf_report(FLAT_REPORT)
        verdict = profile.dominance(leaves, 1000000, 2)
        self.assertEqual(verdict["verdict"], "no-dominant-cost")
        self.assertIsNone(verdict["dominant_leaf"])

    def test_boundary_is_inclusive(self) -> None:
        leaves = [{"symbol": "edge", "self": 200000, "share_ppm": 200000}]
        verdict = profile.dominance(leaves, 1000000, 1)
        self.assertEqual(verdict["verdict"], "dominant")
        self.assertEqual(verdict["dominant_leaf"], "edge")

    def test_receipt_trims_to_top_leaves_without_changing_the_verdict(self) -> None:
        leaves = [
            {"symbol": "f%03d" % index, "self": 1000 - index, "share_ppm": 0}
            for index in range(144)]
        total = sum(leaf["self"] for leaf in leaves)
        for leaf in leaves:
            leaf["share_ppm"] = leaf["self"] * 1_000_000 // total
        receipt = profile.build_receipt(
            tool="callgrind", tool_version="valgrind-3.22.0",
            fallback_reason="perf-unavailable", captures=1,
            host={
                "runner_image": "ubuntu-26.04",
                "arch": "x86_64",
                "cpu_model": "AMD EPYC 7763",
                "kernel": "6.8.0-1021-azure",
            },
            build={
                "build_type": "Release",
                "c_flags_release": "-O3 -DNDEBUG -g",
                "compiler": "gcc (Ubuntu 13.3.0-6ubuntu2~24.04) 13.3.0",
            },
            workload={
                "fixture_sha256": FIXTURE_SHA,
                "frames": 40,
                "schedule": "runs=40,start=5:3,a=8:2,right=10:2",
                "label": "profile",
            },
            leaves=leaves, total_self=total,
            created_utc="2026-12-18T00:00:00Z")
        self.assertEqual(len(receipt["dominance"]["leaves"]), profile.LEAVES_MAX)
        self.assertEqual(receipt["dominance"]["total_self"], total)
        self.assertEqual(receipt["dominance"]["leaves"][0]["symbol"], "f000")
        self.assertEqual(receipt["dominance"]["verdict"], "no-dominant-cost")
        profile.validate_receipt(receipt)

    def test_callgrind_comma_grouped_counts(self) -> None:
        leaves = profile.parse_callgrind_annotate(CALLGRIND_REPORT)
        self.assertEqual(leaves[0]["symbol"], "gbl_cpu_run")
        self.assertEqual(leaves[0]["self"], 5000000)
        self.assertEqual(leaves[0]["share_ppm"], 625000)
        total = sum(leaf["self"] for leaf in leaves)
        self.assertEqual(total, 8000000)

    def test_callgrind_duplicate_symbols_merge(self) -> None:
        report = (
            " 1,000,000 ( 50.00%)  /a/x.c:same [/a/lib]\n"
            "   500,000 ( 25.00%)  /b/y.c:same [/b/lib]\n"
            "   500,000 ( 25.00%)  /a/x.c:other [/a/lib]\n")
        leaves = profile.parse_callgrind_annotate(report)
        by_symbol = {leaf["symbol"]: leaf for leaf in leaves}
        self.assertEqual(by_symbol["same"]["self"], 1500000)
        self.assertEqual(by_symbol["same"]["share_ppm"], 750000)
        self.assertEqual(by_symbol["other"]["self"], 500000)

    def test_callgrind_program_totals_is_not_a_leaf(self) -> None:
        report = CALLGRIND_REPORT + " 8,000,000 (100.00%)  PROGRAM TOTALS\n"
        leaves = profile.parse_callgrind_annotate(report)
        self.assertEqual([leaf["symbol"] for leaf in leaves],
                         ["gbl_cpu_run", "memcpy", "helper"])
        self.assertEqual(sum(leaf["self"] for leaf in leaves), 8000000)

    def test_callgrind_annotate_disables_source_annotation(self) -> None:
        argv = profile.callgrind_annotate_argv(Path("callgrind.out"))
        self.assertIn("--auto=no", argv)
        self.assertIn("--inclusive=no", argv)

    def test_empty_perf_refused(self) -> None:
        with self.assertRaises(profile.Phase69Error) as raised:
            profile.parse_perf_report("")
        self.assertEqual(raised.exception.code, "profile-empty-capture")

    def test_empty_callgrind_refused(self) -> None:
        with self.assertRaises(profile.Phase69Error) as raised:
            profile.parse_callgrind_annotate("")
        self.assertEqual(raised.exception.code, "profile-empty-capture")


class ValidateReceiptTest(unittest.TestCase):
    def assert_refused(self, mutate, code: str) -> None:
        receipt = valid_receipt()
        mutate(receipt)
        with self.assertRaises((profile.Phase69Error, profile.Phase60Error)) as raised:
            profile.validate_receipt(receipt)
        self.assertEqual(raised.exception.code, code,
                         "expected %s, got %s" % (code, raised.exception.code))

    def test_valid_receipt_accepted(self) -> None:
        profile.validate_receipt(valid_receipt())

    def test_path_refused(self) -> None:
        self.assert_refused(
            lambda r: r["workload"].__setitem__("schedule", "/home/runner/work/x"),
            "receipt-path-escape")

    def test_unknown_key_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("extra", 1), "receipt-key-unknown")

    def test_changed_ceiling_refused(self) -> None:
        self.assert_refused(
            lambda r: r["claim"].__setitem__("ceiling", "faster than arm64"),
            "receipt-ceiling-mismatch")

    def test_changed_build_flag_refused(self) -> None:
        self.assert_refused(
            lambda r: r["build"].__setitem__("c_flags_release", "-O2 -DNDEBUG -g"),
            "wrong-build-identity")

    def test_debug_build_refused(self) -> None:
        self.assert_refused(
            lambda r: r["build"].__setitem__("build_type", "Debug"),
            "wrong-build-identity")

    def test_short_capture_count_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("captures", 1), "receipt-captures")

    def test_share_ppm_mismatch_refused(self) -> None:
        self.assert_refused(
            lambda r: r["dominance"]["leaves"][0].__setitem__("share_ppm", 450001),
            "receipt-dominance-mismatch")

    def test_verdict_mismatch_refused(self) -> None:
        self.assert_refused(
            lambda r: r["dominance"].__setitem__("verdict", "no-dominant-cost"),
            "receipt-dominance-mismatch")

    def test_duplicate_leaf_symbol_refused(self) -> None:
        # A dominant symbol split across three 15% rows would otherwise pass as
        # no-dominant-cost and hide the dominance the bar exists to detect.
        def mutate(receipt: Dict[str, Any]) -> None:
            receipt["dominance"]["leaves"] = [
                {"symbol": "gbl_cpu_run", "self": 150000, "share_ppm": 150000},
                {"symbol": "gbl_cpu_run", "self": 150000, "share_ppm": 150000},
                {"symbol": "memcpy", "self": 150000, "share_ppm": 150000},
            ]
            receipt["dominance"]["verdict"] = "no-dominant-cost"
            receipt["dominance"]["dominant_leaf"] = None
        self.assert_refused(mutate, "receipt-dominance-mismatch")

    def test_duplicate_leaf_symbol_variant_refused(self) -> None:
        # Formatting variants name the same symbol under normalize_symbol, so a
        # receipt cannot split one dominant function across whitespace and
        # marker variants to hide the dominance.
        def mutate(receipt: Dict[str, Any]) -> None:
            receipt["dominance"]["leaves"] = [
                {"symbol": " gbl_cpu_run", "self": 150000, "share_ppm": 150000},
                {"symbol": "[.] gbl_cpu_run", "self": 150000, "share_ppm": 150000},
                {"symbol": "gbl_cpu_run", "self": 150000, "share_ppm": 150000},
                {"symbol": "memcpy", "self": 150000, "share_ppm": 150000},
            ]
            receipt["dominance"]["verdict"] = "no-dominant-cost"
            receipt["dominance"]["dominant_leaf"] = None
        self.assert_refused(mutate, "receipt-dominance-mismatch")

    def test_duplicate_leaf_inline_suffix_variant_refused(self) -> None:
        # The "(in ...)" inline suffix is also stripped by normalize_symbol.
        def mutate(receipt: Dict[str, Any]) -> None:
            receipt["dominance"]["leaves"] = [
                {"symbol": "gbl_cpu_run", "self": 150000, "share_ppm": 150000},
                {"symbol": "gbl_cpu_run (in libfoo)", "self": 150000,
                 "share_ppm": 150000},
                {"symbol": "memcpy", "self": 150000, "share_ppm": 150000},
            ]
            receipt["dominance"]["verdict"] = "no-dominant-cost"
            receipt["dominance"]["dominant_leaf"] = None
        self.assert_refused(mutate, "receipt-dominance-mismatch")

    def test_no_dominant_cost_accepted(self) -> None:
        receipt = valid_receipt()
        receipt["dominance"]["verdict"] = "no-dominant-cost"
        receipt["dominance"]["dominant_leaf"] = None
        for leaf in receipt["dominance"]["leaves"]:
            leaf["self"] = 100000
            leaf["share_ppm"] = 100000
        profile.validate_receipt(receipt)

    def test_parse_then_validate_through_cli(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "perf.txt"
            output = Path(temp) / "receipt.json"
            source.write_text(PERF_REPORT, encoding="utf-8")
            status = profile.main([
                "parse", "--tool", "perf", "--input", str(source),
                "--output", str(output), "--tool-version", "perf version 6.8.12",
                "--captures", "2", "--runner-image", "ubuntu-26.04",
                "--arch", "x86_64", "--cpu-model", "AMD EPYC 7763",
                "--kernel", "6.8.0-1021-azure",
                "--compiler", "gcc (Ubuntu 13.3.0-6ubuntu2~24.04) 13.3.0",
                "--fixture-sha", FIXTURE_SHA, "--frames", "40",
                "--schedule", "runs=40,start=5:3,a=8:2,right=10:2",
                "--label", "profile",
            ])
            self.assertEqual(status, 0)
            self.assertTrue(output.is_file())
            self.assertEqual(profile.main(["validate", "--receipt", str(output)]), 0)


class RunHelpersTest(unittest.TestCase):
    def test_choose_perf_with_samples(self) -> None:
        self.assertEqual(profile.choose_tool(0, b"", PERF_REPORT),
                         ("perf", None))

    def test_choose_callgrind_when_perf_empty(self) -> None:
        self.assertEqual(profile.choose_tool(0, b"", "# no rows\n"),
                         ("callgrind", "perf-empty"))

    def test_choose_callgrind_when_perf_eperm(self) -> None:
        self.assertEqual(
            profile.choose_tool(1, b"perf_event_open: EPERM", ""),
            ("callgrind", "perf-failed"))

    def test_choose_callgrind_when_perf_missing(self) -> None:
        self.assertEqual(profile.choose_tool(None, b"", ""),
                         ("callgrind", "perf-unavailable"))

    def test_callgrind_inclusive_header_is_skipped(self) -> None:
        leaves = profile.parse_callgrind_annotate(CALLGRIND_REPORT)
        symbols = [leaf["symbol"] for leaf in leaves]
        self.assertEqual(symbols, ["gbl_cpu_run", "memcpy", "helper"])

    def test_debug_cache_refused(self) -> None:
        cache = {
            "CMAKE_BUILD_TYPE": "Debug",
            "CMAKE_C_FLAGS": "",
            "CMAKE_C_FLAGS_RELEASE": "-O3 -DNDEBUG -g",
            "CMAKE_C_COMPILER": "/usr/bin/cc",
        }
        with self.assertRaises(profile.Phase69Error) as raised:
            profile.verify_cache_identity(cache)
        self.assertEqual(raised.exception.code, "wrong-build-identity")

    def test_release_cache_accepted(self) -> None:
        cache = {
            "CMAKE_BUILD_TYPE": "Release",
            "CMAKE_C_FLAGS": "",
            "CMAKE_C_FLAGS_RELEASE": "-O3 -DNDEBUG -g",
            "CMAKE_C_COMPILER": "/usr/bin/cc",
        }
        self.assertEqual(profile.verify_cache_identity(cache), "/usr/bin/cc")


if __name__ == "__main__":
    unittest.main()
