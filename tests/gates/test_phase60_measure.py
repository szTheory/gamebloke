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


if __name__ == "__main__":
    unittest.main()
