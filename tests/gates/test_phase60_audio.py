"""Hermetic tests for the Phase 60 audio characterization receipt validator.

Every case builds an in-memory receipt and mutates it. The test reads no
private content, no build tree, no harness, and no network: it proves the
validator's path, ceiling, allowlist, configuration, and counter refusals
directly.
"""
from __future__ import annotations

import copy
import os
import tempfile
import unittest
from typing import Any, Dict, List

import phase60_audio as audio

RUNS = audio.DEFAULT_RUNS
CYCLES = audio.guest_cycles(RUNS)
PRODUCED = CYCLES // audio.CYCLES_PER_AUDIO_FRAME
FIXTURE_SHA = "a" * 64
FIXTURE_BYTES = 2048
FRAME_SHA = "f" * 64


def distribute(total: int, count: int) -> List[int]:
    base, remainder = divmod(total, count)
    values = [base] * (count - 1)
    values.append(base + remainder)
    return values


def accepted_frames() -> List[int]:
    """One 385-frame first run and 548-frame later runs, summing to produced."""
    values = [385] + [548] * (RUNS - 2)
    values.append(PRODUCED - sum(values))
    return values


def starved_offers() -> List[int]:
    """The adapter queue grows to its 8192-frame capacity and then overruns."""
    return [385, 933, 1482, 2030, 2579, 3128, 3676, 4225, 4774, 5322, 5871,
            6419, 6968, 7517, 8065] + [audio.QUEUE_FRAMES] * 5


def session_document(label: str, sink: str, throttle_k: int, wall_ns: int,
                     core_ns: int, offered_total: int, consumed: int,
                     per_run_offered: List[int],
                     per_run_accepted: List[int],
                     overrun_runs: int) -> Dict[str, Any]:
    cores = distribute(core_ns, RUNS)
    walls = distribute(wall_ns, RUNS)
    samples = []
    for index in range(RUNS):
        samples.append({
            "run": index + 1,
            "frame_sha256": FRAME_SHA if index + 1 < RUNS else "",
            "audio_offered": per_run_offered[index],
            "audio_accepted": per_run_accepted[index],
            "wall_ns": walls[index],
            "core_ns": cores[index],
        })
    return {
        "schema": audio.SESSION_SCHEMA,
        "label": label,
        "build": {"core_version": ""},
        "fixture": {"image_sha256": FIXTURE_SHA, "bytes": FIXTURE_BYTES},
        "profile": dict(audio.PROFILE),
        "schedule": {"runs": RUNS, "sink_accept": sink,
                     "throttle_k": throttle_k},
        "deterministic": {"frames_delivered": RUNS,
                          "guest_cycles_derived": CYCLES},
        "audio": {
            "produced_derived": PRODUCED,
            "offered_total": offered_total,
            "consumed": consumed,
            "queued_end": offered_total - consumed,
            "overrun_runs": overrun_runs,
            "overrun_warning_seen": overrun_runs > 0,
            "single_sample_calls": 0,
        },
        "observation": {
            "clock": "CLOCK_MONOTONIC",
            "wall_ns": wall_ns,
            "core_run_ns": core_ns,
            "core_duty_permille": audio.expected_duty_permille(core_ns,
                                                              wall_ns),
            "ratio_ppm": int(audio.expected_ratio_ppm(CYCLES, wall_ns)),
        },
        "samples": samples,
    }


def valid_receipt() -> Dict[str, Any]:
    frames = accepted_frames()
    documents = {
        "normal": session_document(
            "normal", "all", 0, 500_000_000, 480_000_000, PRODUCED, PRODUCED,
            frames, frames, 0),
        "starved": session_document(
            "starved", "none", 0, 500_000_000, 480_000_000,
            audio.QUEUE_FRAMES, 0, starved_offers(), [0] * RUNS, 5),
        "slow": session_document(
            "slow", "all", audio.SLOW_THROTTLE_K, 2_000_000_000, 480_000_000,
            PRODUCED, PRODUCED, frames, frames, 0),
    }
    return {
        "schema": audio.SCHEMA,
        "status": audio.STATUS,
        "created_utc": "2026-12-12T00:00:00Z",
        "ceiling": copy.deepcopy(audio.CEILING),
        "binding": {
            "fixture": {
                "id": "owned-hle-input",
                "sha256": FIXTURE_SHA,
                "bytes": FIXTURE_BYTES,
            },
            "profile": dict(audio.PROFILE),
            "host": {"system": "Linux", "machine": "x86_64"},
            "module_sha256": "b" * 64,
            "harness_sha256": "c" * 64,
            "task_driver_sha256": "d" * 64,
        },
        "configurations": documents,
        "relationship": audio.build_relationship(documents),
        "error": None,
    }


class ValidateReceiptTest(unittest.TestCase):
    def assert_refused(self, mutate, code: str) -> None:
        receipt = valid_receipt()
        mutate(receipt)
        with tempfile.TemporaryDirectory() as scratch:
            with self.assertRaises(audio.Phase60AudioError) as raised:
                audio.validate_receipt(receipt)
            self.assertEqual(raised.exception.code, code,
                             "expected %s, got %s: %s" %
                             (code, raised.exception.code,
                              raised.exception.detail))
            self.assertEqual(os.listdir(scratch), [],
                             "a refused receipt must not write a file")

    def test_valid_receipt_passes(self) -> None:
        summary = audio.validate_receipt(valid_receipt())
        self.assertEqual(summary["status"], audio.STATUS)
        self.assertEqual(summary["configurations"],
                         ["normal", "slow", "starved"])
        self.assertEqual(summary["guest_cycles"], CYCLES)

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

    def test_speed_verdict_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("speed_verdict", "faster"),
            "receipt-ceiling-violated")

    def test_top_level_threshold_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("threshold", 12.0),
            "receipt-malformed")

    def test_top_level_unknown_key_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("verdict", "ok"),
            "receipt-malformed")

    def test_absolute_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].__setitem__(
                "module_sha256", "/usr/bin/gamebloke_libretro.so"),
            "receipt-path-escape")

    def test_home_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"]["fixture"].__setitem__("id", "~/owned"),
            "receipt-path-escape")

    def test_private_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"]["fixture"].__setitem__(
                "id", "private/owned.gba"),
            "receipt-path-escape")

    def test_missing_configuration_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["configurations"].pop("slow"),
            "receipt-malformed")

    def test_consumed_above_offered_is_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            document = receipt["configurations"]["normal"]
            document["audio"]["consumed"] = \
                document["audio"]["offered_total"] + 1
        self.assert_refused(mutate, "receipt-malformed")

    def test_zero_frames_delivered_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["configurations"]["normal"]["deterministic"].__setitem__(
                "frames_delivered", 0),
            "receipt-malformed")

    def test_empty_relationship_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("relationship", {}),
            "receipt-malformed")


if __name__ == "__main__":
    unittest.main()
