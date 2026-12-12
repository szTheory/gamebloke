"""Hermetic tests for the Phase 60 baseline receipt validator.

Every case builds an in-memory Linux x86_64 receipt and mutates it. The test
reads no private content, no build tree, and no network: it proves the
validator's path, guest-work, ceiling, host, and allowlist refusals directly.
"""
from __future__ import annotations

import copy
import unittest
from typing import Any, Dict

import phase60_measure as measure

COUNTERS: Dict[str, Any] = {
    "cycles": 1685367,
    "instructions": 200641,
    "frame_epoch": 5,
    "frame_sha256": "7" * 64,
    "semantic_state": "pending",
    "termination": "timeout",
}


def sample(sample_id: str, elapsed_ns: int, **overrides: Any) -> Dict[str, Any]:
    row: Dict[str, Any] = {"id": sample_id, "elapsed_ns": elapsed_ns}
    row.update(COUNTERS)
    row.update(overrides)
    return row


def valid_receipt() -> Dict[str, Any]:
    return {
        "schema": measure.SCHEMA,
        "status": "measured",
        "created_utc": "2026-12-12T00:00:00Z",
        "host": {"system": "Linux", "machine": "x86_64", "python": "3.12.3"},
        "ceiling": copy.deepcopy(measure.CEILING),
        "binding": {
            "fixture": {
                "id": "owned-hle-input",
                "sha256": "a" * 64,
                "bytes": 2048,
            },
            "profile": dict(measure.PROFILE),
            "build": {
                "type": "Release",
                "compiler_id": "gcc",
                "compiler_version": "13.3.0",
                "c_flags": "",
                "c_flags_release": "-O3 -DNDEBUG",
            },
            "workload": {
                "frames": 6,
                "cycle_budget": 6 * measure.FRAME_CYCLES,
                "video_output": "not-retained",
            },
            "runner_sha256": "b" * 64,
            "task_driver_sha256": "c" * 64,
        },
        "samples": [sample("pair0-a", 1_000_000), sample("pair0-b", 1_100_000)],
        "guest_work": dict(COUNTERS),
        "observation": {
            "guest_fps": {"min": 5.0, "median": 5.5, "max": 6.0, "spread": 1.0},
            "realtime_ratio": {"min": 0.1, "median": 0.11, "max": 0.12,
                               "spread": 0.02},
        },
        "not_measured": copy.deepcopy(list(measure.NOT_MEASURED)),
        "error": None,
    }


class ValidateReceiptTest(unittest.TestCase):
    def assert_refused(self, mutate, code: str) -> None:
        receipt = valid_receipt()
        mutate(receipt)
        with self.assertRaises(measure.Phase60Error) as raised:
            measure.validate_receipt(receipt)
        self.assertEqual(raised.exception.code, code,
                         "expected %s, got %s: %s" %
                         (code, raised.exception.code, raised.exception.detail))

    def test_valid_receipt_passes(self) -> None:
        summary = measure.validate_receipt(valid_receipt())
        self.assertEqual(summary["status"], "measured")
        self.assertEqual(summary["samples"], 2)
        self.assertEqual(summary["guest_work"], COUNTERS)

    def test_absolute_runner_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"]["build"].__setitem__("c_flags", "/usr/bin/cc"),
            "receipt-path-escape")

    def test_home_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"]["build"].__setitem__("c_flags", "~/flags"),
            "receipt-path-escape")

    def test_private_fixture_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"]["fixture"].__setitem__(
                "id", "private/owned.gba"),
            "receipt-path-escape")

    def test_sample_cycle_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["samples"][1].__setitem__(
                "cycles", r["samples"][1]["cycles"] + 1),
            "receipt-guest-work-mismatch")

    def test_sample_frame_digest_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["samples"][1].__setitem__("frame_sha256", "8" * 64),
            "receipt-guest-work-mismatch")

    def test_missing_profile_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].pop("profile"),
            "receipt-malformed")

    def test_missing_guest_work_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.pop("guest_work"),
            "receipt-malformed")

    def test_real_time_claim_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("real_time_claim", True),
            "receipt-ceiling-violated")

    def test_audio_quality_claim_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("audio_quality_claim", True),
            "receipt-ceiling-violated")

    def test_presentation_claim_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("presentation_claim", True),
            "receipt-ceiling-violated")

    def test_compatibility_claim_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("compatibility_claim", True),
            "receipt-ceiling-violated")

    def test_speed_verdict_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("speed_verdict", "fast"),
            "receipt-ceiling-violated")

    def test_top_level_threshold_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("threshold", 12.0),
            "receipt-malformed")

    def test_top_level_unknown_key_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("verdict", "ok"),
            "receipt-malformed")

    def test_non_linux_host_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["host"].__setitem__("system", "Darwin"),
            "receipt-host-unsupported")

    def test_non_x86_64_machine_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["host"].__setitem__("machine", "arm64"),
            "receipt-host-unsupported")

    def test_empty_samples_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("samples", []),
            "receipt-empty-samples")


def valid_compare_receipt() -> Dict[str, Any]:
    pairs = []
    for index in range(3):
        before_ns = 1_000_000 + index
        after_ns = 900_000 + index
        delta = after_ns - before_ns
        pairs.append({"pair": index, "before_ns": before_ns,
                      "after_ns": after_ns, "delta_ns": delta,
                      "sign": (delta > 0) - (delta < 0)})
    deltas = [pair["delta_ns"] for pair in pairs]
    stats = measure.stats(deltas)

    def compare_sample(sample_id: str, role: str, elapsed_ns: int) -> Dict[str, Any]:
        row: Dict[str, Any] = {"id": sample_id, "role": role,
                               "elapsed_ns": elapsed_ns}
        row.update(COUNTERS)
        return row

    return {
        "schema": measure.COMPARE_SCHEMA,
        "status": "measured",
        "created_utc": "2026-12-12T00:00:00Z",
        "ceiling": copy.deepcopy(measure.COMPARE_CEILING),
        "binding": {
            "fixture": {
                "id": "owned-hle-input",
                "sha256": "a" * 64,
                "bytes": 2048,
            },
            "profile": dict(measure.PROFILE),
            "before_runner_sha256": "b" * 64,
            "after_runner_sha256": "c" * 64,
            "before_revision": "0" * 40,
            "after_revision": "1" * 40,
            "task_driver_sha256": "d" * 64,
        },
        "samples": [
            compare_sample("pair0-before", "before", pairs[0]["before_ns"]),
            compare_sample("pair0-after", "after", pairs[0]["after_ns"]),
            compare_sample("pair1-after", "after", pairs[1]["after_ns"]),
            compare_sample("pair1-before", "before", pairs[1]["before_ns"]),
            compare_sample("pair2-before", "before", pairs[2]["before_ns"]),
            compare_sample("pair2-after", "after", pairs[2]["after_ns"]),
        ],
        "guest_work": dict(COUNTERS),
        "paired_deltas": {
            "pairs": pairs,
            "median": stats["median"], "min": stats["min"],
            "max": stats["max"], "spread": stats["spread"],
            "negative": sum(1 for delta in deltas if delta < 0),
            "zero": sum(1 for delta in deltas if delta == 0),
            "positive": sum(1 for delta in deltas if delta > 0),
        },
        "observation": {
            "before": {
                "guest_fps": {"min": 5.0, "median": 5.5, "max": 6.0,
                              "spread": 1.0},
                "realtime_ratio": {"min": 0.1, "median": 0.11, "max": 0.12,
                                   "spread": 0.02},
            },
            "after": {
                "guest_fps": {"min": 5.0, "median": 5.5, "max": 6.0,
                              "spread": 1.0},
                "realtime_ratio": {"min": 0.1, "median": 0.11, "max": 0.12,
                                   "spread": 0.02},
            },
        },
        "error": None,
    }


class CompareReceiptTest(unittest.TestCase):
    def assert_refused(self, mutate, code: str) -> None:
        receipt = valid_compare_receipt()
        mutate(receipt)
        with self.assertRaises(measure.Phase60Error) as raised:
            measure.validate_receipt(receipt)
        self.assertEqual(raised.exception.code, code,
                         "expected %s, got %s: %s" %
                         (code, raised.exception.code, raised.exception.detail))

    def test_valid_compare_receipt_passes(self) -> None:
        summary = measure.validate_receipt(valid_compare_receipt())
        self.assertEqual(summary["status"], "measured")
        self.assertEqual(summary["samples"], 6)
        self.assertEqual(summary["guest_work"], COUNTERS)

    def test_before_after_guest_work_mismatch_is_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            receipt["samples"][1]["cycles"] = receipt["samples"][1]["cycles"] + 1
        self.assert_refused(mutate, "receipt-guest-work-mismatch")

    def test_missing_revision_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].pop("before_revision"), "receipt-malformed")

    def test_missing_runner_digest_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].pop("after_runner_sha256"),
            "receipt-malformed")

    def test_threshold_key_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("threshold", 0.9), "receipt-malformed")

    def test_speed_verdict_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("speed_verdict", "faster"),
            "receipt-ceiling-violated")

    def test_real_time_claim_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("real_time_claim", True),
            "receipt-ceiling-violated")

    def test_absolute_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].__setitem__(
                "before_revision", "/usr/bin/gamebloke-run"),
            "receipt-path-escape")

    def test_private_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"]["fixture"].__setitem__(
                "id", "private/owned.gba"),
            "receipt-path-escape")

    def test_delta_inconsistent_with_times_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["paired_deltas"]["pairs"][0].__setitem__(
                "delta_ns", 1),
            "receipt-malformed")

    def test_delta_sign_mismatch_is_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            pair = receipt["paired_deltas"]["pairs"][0]
            pair["sign"] = -pair["sign"] if pair["sign"] != 0 else 1
        self.assert_refused(mutate, "receipt-malformed")

    def test_delta_statistics_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["paired_deltas"].__setitem__("median", 0),
            "receipt-malformed")

    def test_unknown_role_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["samples"][0].__setitem__("role", "other"),
            "receipt-malformed")


if __name__ == "__main__":
    unittest.main()
