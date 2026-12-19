"""Hermetic tests for the Phase 70 ABBA speed receipt validator.

Every case builds an in-memory receipt and mutates it. The test reads no
private content, no build tree, no fixture, and no network: it proves the
validator's path, guest-work, ceiling, revision, fixture-set, and recomputed
statistic refusals directly.
"""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

import phase70_measure as measure

BASE_CYCLES = {
    "rkanoid-fast-smoke": 5_617_914,
    "owned-halt-loop": 1_685_374,
}
HLE_SERVICES = [
    "cpuset", "cpufastset", "halt", "intrwait", "vblankintrwait", "irq",
    "div", "sqrt", "lz77uncompvram", "registerramreset", "haltcnt",
    "rluncompvram", "rluncompwram", "lz77uncompwram", "huffuncomp",
]
HLE_PROVIDER = "hle:" + ",".join(HLE_SERVICES)
BUILD = {
    "type": "Release",
    "compiler_id": "clang",
    "compiler_version": "21.0.0",
    "c_flags": "",
    "c_flags_release": "-O3 -DNDEBUG",
}


def sample_for(fixture_id: str, pair: int, role: str,
               elapsed_ns: int) -> Dict[str, Any]:
    return {
        "id": "%s-pair%d-%s" % (fixture_id, pair, role),
        "pair": pair,
        "role": role,
        "elapsed_ns": elapsed_ns,
        "cycles": BASE_CYCLES[fixture_id],
        "instructions": 625_567,
        "frame_epoch": 5,
        "semantic_state": "absent",
        "termination": "timeout",
        "reported_bios_provider": (
            HLE_PROVIDER if fixture_id == "owned-halt-loop" else "none"),
        "reported_contract_version": 16,
    }


def row_for(fixture_id: str, deltas: List[int]) -> Dict[str, Any]:
    halt = fixture_id == "owned-halt-loop"
    frames = 1800 if halt else 600
    samples: List[Dict[str, Any]] = []
    for pair, delta in enumerate(deltas):
        before_ns = 1_000_000 + pair * 10_000
        after_ns = before_ns + delta
        first, second = (("before", "after") if pair % 2 == 0
                         else ("after", "before"))
        for role in (first, second):
            elapsed = before_ns if role == "before" else after_ns
            samples.append(sample_for(fixture_id, pair, role, elapsed))
    profile_binding: Dict[str, Any] = {
        "profile": "profiles/agb-hle.json" if halt else None,
        "id": "agb",
        "profile_version": 8 if halt else 16,
        "bios_provider": HLE_PROVIDER if halt else "none",
    }
    if halt:
        profile_binding["contract_version"] = 16
    return {
        "id": fixture_id,
        "sha256": measure.PINNED_FIXTURE_SHA256[fixture_id],
        "bytes": 576 if halt else 182_816,
        "frames": frames,
        "budget_cycles": frames * measure.FRAME_CYCLES - (2 if halt else 0),
        "profile": "profiles/agb-hle.json" if halt else None,
        "profile_binding": profile_binding,
        "fast_path": {
            "cpu_path": "direct",
            "hle_services": list(HLE_SERVICES) if halt else [],
        },
        "pair_count": len(deltas),
        "samples": samples,
    }


def valid_receipt() -> Dict[str, Any]:
    rows = [
        row_for("rkanoid-fast-smoke", [-1_000, 0, 1_000]),
        row_for("owned-halt-loop", [-2_000, 2_000, 0]),
    ]
    return measure.build_compare_receipt(
        rows, "b" * 64, "c" * 64, measure.PHASE70_START_REVISION, "1" * 40,
        copy.deepcopy(BUILD), copy.deepcopy(BUILD))


class ValidateReceiptTest(unittest.TestCase):
    def assert_refused(self, mutate, code: str) -> None:
        receipt = valid_receipt()
        mutate(receipt)
        with self.assertRaises(measure.Phase70Error) as raised:
            measure.validate_receipt(receipt)
        self.assertEqual(raised.exception.code, code,
                         "expected %s, got %s: %s" %
                         (code, raised.exception.code, raised.exception.detail))

    def test_valid_receipt_passes(self) -> None:
        summary = measure.validate_receipt(valid_receipt())
        self.assertEqual(summary["status"], "measured")
        self.assertEqual(summary["fixtures"], 2)
        self.assertIn("rkanoid-fast-smoke", summary["guest_work"])
        self.assertIn("owned-halt-loop", summary["guest_work"])

    def test_guest_work_mismatch_is_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            receipt["fixtures"][0]["samples"][1]["cycles"] += 1
        self.assert_refused(mutate, "receipt-guest-work-mismatch")

    def test_guest_work_object_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0]["guest_work"].__setitem__(
                "cycles", 1),
            "receipt-guest-work-mismatch")

    def test_missing_second_fixture_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"].pop(), "receipt-fixture-missing")

    def test_unknown_fixture_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0].__setitem__("id", "other-title"),
            "receipt-malformed")

    def test_unknown_key_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("verdict", "ok"), "receipt-malformed")

    def test_threshold_key_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("threshold", 12.0),
            "receipt-claim-violated")

    def test_speed_verdict_key_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("speed_verdict", "faster"),
            "receipt-claim-violated")

    def test_ceiling_claim_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["ceiling"].__setitem__("real_time_claim", True),
            "receipt-ceiling-violated")

    def test_wrong_before_revision_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].__setitem__("before_revision", "0" * 40),
            "before-revision-mismatch")

    def test_identical_runner_digests_are_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].__setitem__(
                "after_runner_sha256", r["binding"]["before_runner_sha256"]),
            "binding-mismatch")

    def test_after_revision_equal_to_before_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].__setitem__(
                "after_revision", r["binding"]["before_revision"]),
            "binding-mismatch")

    def test_stale_driver_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].__setitem__(
                "task_driver_sha256", "0" * 64),
            "stale-driver")

    def test_unpinned_fixture_digest_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0].__setitem__("sha256", "0" * 64),
            "receipt-fixture-mismatch")

    def test_unpinned_fixture_profile_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][1].__setitem__("profile", None),
            "receipt-fixture-mismatch")

    def test_changed_fixture_profile_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0].__setitem__(
                "profile", "profiles/agb-hle.json"),
            "receipt-fixture-mismatch")

    def test_non_abba_sample_order_is_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            samples = receipt["fixtures"][0]["samples"]
            samples[0], samples[1] = samples[1], samples[0]
        self.assert_refused(mutate, "receipt-malformed")

    def test_single_pair_is_refused(self) -> None:
        rows = [
            row_for("rkanoid-fast-smoke", [-1_000]),
            row_for("owned-halt-loop", [2_000]),
        ]
        receipt = measure.build_compare_receipt(
            rows, "b" * 64, "c" * 64, measure.PHASE70_START_REVISION,
            "1" * 40, copy.deepcopy(BUILD), copy.deepcopy(BUILD))
        with self.assertRaises(measure.Phase70Error) as raised:
            measure.validate_receipt(receipt)
        self.assertEqual(raised.exception.code, "receipt-malformed")

    def test_absolute_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][1].__setitem__(
                "profile", "/usr/bin/profile.json"),
            "receipt-path-escape")

    def test_private_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0].__setitem__(
                "id", "private/fixture.gba"),
            "receipt-path-escape")

    def test_traversal_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][1].__setitem__(
                "profile", "../profiles/agb-hle.json"),
            "receipt-path-escape")

    def test_recomputed_median_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0]["paired_deltas"].__setitem__(
                "median", 1),
            "receipt-malformed")

    def test_recomputed_sign_count_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0]["paired_deltas"].__setitem__(
                "positive", 0),
            "receipt-malformed")

    def test_recomputed_observation_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0]["observation"]["before"][
                "guest_fps"].__setitem__("median", 0.0),
            "receipt-malformed")

    def test_mixed_sign_deltas_are_reported_without_a_verdict(self) -> None:
        receipt = valid_receipt()
        paired = receipt["fixtures"][0]["paired_deltas"]
        self.assertEqual(paired["negative"], 1)
        self.assertEqual(paired["zero"], 1)
        self.assertEqual(paired["positive"], 1)
        self.assertNotIn("speed_verdict", receipt)
        measure.validate_receipt(receipt)

    def test_missing_before_build_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].pop("before_build"),
            "receipt-malformed")

    def test_missing_after_build_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].pop("after_build"),
            "receipt-malformed")

    def test_missing_profile_binding_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0].pop("profile_binding"),
            "receipt-malformed")

    def test_missing_fast_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0].pop("fast_path"),
            "receipt-malformed")

    def test_changed_compiler_version_is_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            receipt["binding"]["after_build"]["compiler_version"] = "20.0.0"
        self.assert_refused(mutate, "binding-mismatch")

    def test_changed_profile_version_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][1]["profile_binding"].__setitem__(
                "profile_version", 9),
            "receipt-fixture-mismatch")

    def test_changed_hle_services_are_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            receipt["fixtures"][1]["fast_path"]["hle_services"].pop()
        self.assert_refused(mutate, "receipt-fixture-mismatch")

    def test_reported_provider_mismatch_is_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            for sample in receipt["fixtures"][0]["samples"]:
                sample["reported_bios_provider"] = HLE_PROVIDER
        self.assert_refused(mutate, "receipt-fixture-mismatch")

    def test_reported_contract_version_mismatch_is_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            for sample in receipt["fixtures"][1]["samples"]:
                sample["reported_contract_version"] = 99
        self.assert_refused(mutate, "receipt-fixture-mismatch")

    def test_missing_reported_provider_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0]["samples"][0].pop(
                "reported_bios_provider"),
            "receipt-malformed")

    def test_v2_schema_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__(
                "schema", "gamebloke.phase70-speed/2"),
            "receipt-schema-mismatch")


class FixtureSpecTest(unittest.TestCase):
    def test_frames_1800_is_accepted(self) -> None:
        spec = measure.parse_fixture_spec(
            "id=owned-halt-loop,path=build/halt.gba,frames=1800,"
            "profile=profiles/agb-hle.json")
        self.assertEqual(spec["frames"], 1800)
        self.assertEqual(spec["budget_cycles"],
                         1800 * measure.FRAME_CYCLES)
        self.assertEqual(spec["profile"], "profiles/agb-hle.json")

    def test_cycles_inside_the_frame_window_is_accepted(self) -> None:
        spec = measure.parse_fixture_spec(
            "id=owned-halt-loop,path=build/halt.gba,frames=1800,"
            "cycles=505612798,profile=profiles/agb-hle.json")
        self.assertEqual(spec["frames"], 1800)
        self.assertEqual(spec["budget_cycles"], 505_612_798)

    def test_cycles_outside_the_frame_window_is_refused(self) -> None:
        with self.assertRaises(measure.Phase70Error) as raised:
            measure.parse_fixture_spec(
                "id=owned-halt-loop,path=build/halt.gba,frames=1800,"
                "cycles=505331904")
        self.assertEqual(raised.exception.code, "fixture-spec-invalid")

    def test_frames_1801_is_refused(self) -> None:
        with self.assertRaises(measure.Phase70Error) as raised:
            measure.parse_fixture_spec(
                "id=owned-halt-loop,path=build/halt.gba,frames=1801")
        self.assertEqual(raised.exception.code, "fixture-spec-invalid")

    def test_unknown_key_is_refused(self) -> None:
        with self.assertRaises(measure.Phase70Error) as raised:
            measure.parse_fixture_spec(
                "id=x,path=y,frames=1,audio-cycles=1")
        self.assertEqual(raised.exception.code, "fixture-spec-invalid")

    def test_missing_frames_is_refused(self) -> None:
        with self.assertRaises(measure.Phase70Error) as raised:
            measure.parse_fixture_spec("id=x,path=y")
        self.assertEqual(raised.exception.code, "fixture-spec-invalid")

    def test_unsafe_fixture_id_is_refused(self) -> None:
        for fixture_id in ("../tmp/victim", "../../tmp/victim", "bad/id",
                           ".hidden", "with space"):
            with self.assertRaises(measure.Phase70Error) as raised:
                measure.parse_fixture_spec(
                    "id=%s,path=y,frames=1" % fixture_id)
            self.assertEqual(raised.exception.code, "fixture-spec-invalid")

    def test_absolute_profile_is_refused(self) -> None:
        with self.assertRaises(measure.Phase70Error) as raised:
            measure.parse_fixture_spec(
                "id=x,path=y,frames=1,profile=/usr/bin/profile.json")
        self.assertEqual(raised.exception.code, "receipt-path-escape")


class ExtractSampleTest(unittest.TestCase):
    def test_malformed_runner_json_is_refused(self) -> None:
        with self.assertRaises(measure.Phase70Error) as raised:
            measure.extract_sample({"schema": "other"}, "case", "c" * 64)
        self.assertEqual(raised.exception.code, "sample-malformed")

    def test_capture_fields_are_not_required(self) -> None:
        document = {
            "schema": "gamebloke.result/1",
            "fixture": {"ran": True, "rom_sha256": "c" * 64},
            "status": "TIMEOUT",
            "reason": "cycle-budget",
            "termination": "timeout",
            "semantic": {"state": "absent", "case_id": "0"},
            "phase10": {"frame": {"epoch": "5"}, "profile_version": 16},
            "time": {"cycles": "1685374", "instructions": "625567"},
            "claim": {"bios_provider": "none"},
            "raw_video": {"requested": False, "emitted": False},
        }
        row = measure.extract_sample(document, "case", "c" * 64)
        self.assertEqual(row["cycles"], 1_685_374)
        self.assertEqual(row["frame_epoch"], 5)
        self.assertNotIn("frame_sha256", row)


class LoadProfileTest(unittest.TestCase):
    """WR-03: a falsey malformed `hle` or `hle.services` is refused, not coerced."""

    def write_profile(self, value: Dict[str, Any]) -> Path:
        handle = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        with handle:
            json.dump(value, handle)
        path = Path(handle.name)
        self.addCleanup(path.unlink, missing_ok=True)
        return path

    def base_profile(self) -> Dict[str, Any]:
        return {"schema": "gamebloke.profile/1", "id": "agb",
                "profile_version": 16, "bios_provider": "none"}

    def assert_malformed(self, value: Dict[str, Any]) -> None:
        with self.assertRaises(measure.Phase70Error) as raised:
            measure.load_profile(self.write_profile(value))
        self.assertEqual(raised.exception.code, "profile-malformed")

    def test_falsey_hle_is_refused(self) -> None:
        for bad in ([], 0, False, ""):
            with self.subTest(hle=bad):
                value = self.base_profile()
                value["hle"] = bad
                self.assert_malformed(value)

    def test_falsey_services_is_refused(self) -> None:
        for bad in ({}, 0, False, ""):
            with self.subTest(services=bad):
                value = self.base_profile()
                value["hle"] = {"services": bad}
                self.assert_malformed(value)


if __name__ == "__main__":
    unittest.main()
