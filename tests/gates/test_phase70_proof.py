"""Hermetic tests for the Phase 70 identical-hash proof gate.

Every case builds an in-memory receipt and mutates it. The source-guard cases
read the tracked ``src/cpu.c`` and ``src/bus.c`` and mutate copies in memory.
The test reads no private content, no build tree, no fixture, and no network.
"""
from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict

import phase70_proof as proof

ROOT = Path(__file__).resolve().parents[2]
COUNTERS = ("cycles", "instructions", "bus_cycles", "internal_cycles",
            "wait_cycles")


def sample_for(fixture_id: str, **overrides: Any) -> Dict[str, Any]:
    base = 5_617_917 if fixture_id == "rkanoid-fast-smoke" else 1_685_374
    row: Dict[str, Any] = {
        "video_sha256": "a" * 64,
        "pcm_sha256": "b" * 64,
        "semantic_state": "absent",
        "semantic_case_id": 0,
        "reported_bios_provider": (
            HLE_PROVIDER if fixture_id == "owned-halt-loop" else "none"),
        "reported_contract_version": 16,
        "cycles": base,
        "instructions": 633_535,
        "bus_cycles": 4_000_000,
        "internal_cycles": 1_000_000,
        "wait_cycles": 617_917,
    }
    row.update(overrides)
    return row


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


def fixture_row(fixture_id: str) -> Dict[str, Any]:
    halt = fixture_id == "owned-halt-loop"
    frames = 6 if halt else 20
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
        "sha256": proof.PINNED_FIXTURE_SHA256[fixture_id],
        "bytes": 576 if halt else 32768,
        "frames": frames,
        "budget_cycles": (1_685_374 if halt
                          else frames * proof.FRAME_CYCLES),
        "audio_cycles": 1_684_992 if halt else 5_616_640,
        "profile": "profiles/agb-hle.json" if halt else None,
        "profile_binding": profile_binding,
        "fast_path": {
            "cpu_path": "direct",
            "hle_services": list(HLE_SERVICES) if halt else [],
        },
        "before": sample_for(fixture_id),
        "after": sample_for(fixture_id),
        "identical": True,
    }


def valid_receipt() -> Dict[str, Any]:
    rows = [fixture_row("rkanoid-fast-smoke"), fixture_row("owned-halt-loop")]
    return {
        "schema": proof.SCHEMA,
        "status": "measured",
        "created_utc": "2026-12-19T00:00:00Z",
        "ceiling": copy.deepcopy(proof.CEILING),
        "binding": {
            "before_runner_sha256": "d" * 64,
            "after_runner_sha256": "e" * 64,
            "before_revision": proof.PHASE70_START_REVISION,
            "after_revision": "f" * 40,
            "before_build": copy.deepcopy(BUILD),
            "after_build": copy.deepcopy(BUILD),
            "task_driver_sha256": proof.script_sha256(),
        },
        "fixtures": rows,
        "guest_work": {
            row["id"]: {field: row["before"][field] for field in COUNTERS}
            for row in rows
        },
        "not_measured": copy.deepcopy(list(proof.NOT_MEASURED)),
        "error": None,
        "repeats": 2,
    }


class ValidateReceiptTest(unittest.TestCase):
    def assert_refused(self, mutate, code: str) -> None:
        receipt = valid_receipt()
        mutate(receipt)
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.validate_receipt(receipt)
        self.assertEqual(raised.exception.code, code,
                         "expected %s, got %s: %s" %
                         (code, raised.exception.code, raised.exception.detail))

    def test_valid_receipt_passes(self) -> None:
        summary = proof.validate_receipt(valid_receipt())
        self.assertEqual(summary["status"], "measured")
        self.assertEqual(summary["fixtures"], 2)
        self.assertIn("rkanoid-fast-smoke", summary["guest_work"])

    def test_missing_pcm_hash_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0]["before"].pop("pcm_sha256"),
            "receipt-malformed")

    def test_before_after_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0]["after"].__setitem__(
                "video_sha256", "9" * 64),
            "receipt-fixture-mismatch")

    def test_missing_second_fixture_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"].pop(),
            "receipt-fixture-missing")

    def test_unknown_key_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("verdict", "ok"),
            "receipt-malformed")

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

    def test_absolute_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][1].__setitem__(
                "profile", "/usr/bin/profile.json"),
            "receipt-path-escape")

    def test_private_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0].__setitem__("id", "private/fixture.gba"),
            "receipt-path-escape")

    def test_traversal_path_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][1].__setitem__(
                "profile", "../profiles/agb-hle.json"),
            "receipt-path-escape")

    def test_wrong_before_revision_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["binding"].__setitem__(
                "before_revision", "0" * 40),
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

    def test_single_repeat_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__("repeats", 1),
            "receipt-malformed")

    def test_missing_repeats_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.pop("repeats"),
            "receipt-malformed")

    def test_missing_not_measured_entry_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["not_measured"].pop(),
            "receipt-malformed")

    def test_guest_work_mismatch_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["guest_work"]["rkanoid-fast-smoke"].__setitem__(
                "cycles", 1),
            "receipt-guest-work-mismatch")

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
            for side in ("before", "after"):
                receipt["fixtures"][0][side]["reported_bios_provider"] = \
                    HLE_PROVIDER
        self.assert_refused(mutate, "receipt-fixture-mismatch")

    def test_reported_contract_version_mismatch_is_refused(self) -> None:
        def mutate(receipt: Dict[str, Any]) -> None:
            for side in ("before", "after"):
                receipt["fixtures"][1][side]["reported_contract_version"] = 99
        self.assert_refused(mutate, "receipt-fixture-mismatch")

    def test_missing_reported_provider_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r["fixtures"][0]["before"].pop("reported_bios_provider"),
            "receipt-malformed")

    def test_v2_schema_is_refused(self) -> None:
        self.assert_refused(
            lambda r: r.__setitem__(
                "schema", "gamebloke.phase70-proof/2"),
            "receipt-schema-mismatch")


class ExtractSampleTest(unittest.TestCase):
    def test_malformed_runner_json_is_refused(self) -> None:
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.extract_sample({"schema": "other"}, "case", "c" * 64)
        self.assertEqual(raised.exception.code, "sample-malformed")

    def test_missing_audio_artifact_is_refused(self) -> None:
        document = {
            "schema": "gamebloke.result/1",
            "fixture": {"ran": True, "rom_sha256": "c" * 64},
            "status": "TIMEOUT",
            "phase10": {"frame": {"state": "valid"}},
            "raw_video": {"emitted": True, "sha256": "a" * 64},
            "audio": {"artifact": {"state": "not-written", "sha256": None}},
            "semantic": {"state": "absent", "case_id": "0"},
            "time": {"cycles": "1", "instructions": "1", "bus_cycles": "1",
                     "internal_cycles": "0", "wait_cycles": "0"},
        }
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.extract_sample(document, "case", "c" * 64)
        self.assertEqual(raised.exception.code, "sample-refused")


class FixtureSpecTest(unittest.TestCase):
    def test_valid_spec_parses(self) -> None:
        spec = proof.parse_fixture_spec(
            "id=rkanoid-fast-smoke,path=build/x.bin,frames=20,"
            "audio-cycles=5616640")
        self.assertEqual(spec["id"], "rkanoid-fast-smoke")
        self.assertEqual(spec["frames"], 20)
        self.assertEqual(spec["budget_cycles"], 20 * proof.FRAME_CYCLES)
        self.assertEqual(spec["audio_cycles"], 5_616_640)
        self.assertIsNone(spec["profile"])

    def test_cycles_inside_the_frame_window_is_accepted(self) -> None:
        spec = proof.parse_fixture_spec(
            "id=owned-halt-loop,path=build/halt.gba,frames=6,"
            "cycles=1685374,audio-cycles=1684992")
        self.assertEqual(spec["frames"], 6)
        self.assertEqual(spec["budget_cycles"], 1_685_374)

    def test_cycles_outside_the_frame_window_is_refused(self) -> None:
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.parse_fixture_spec(
                "id=owned-halt-loop,path=build/halt.gba,frames=6,"
                "cycles=1404480,audio-cycles=1")
        self.assertEqual(raised.exception.code, "fixture-spec-invalid")

    def test_unsafe_fixture_id_is_refused(self) -> None:
        for fixture_id in ("../tmp/victim", "../../tmp/victim", "bad/id",
                           ".hidden", "with space"):
            with self.assertRaises(proof.Phase70Error) as raised:
                proof.parse_fixture_spec(
                    "id=%s,path=build/x.bin,frames=1,audio-cycles=1" %
                    fixture_id)
            self.assertEqual(raised.exception.code, "fixture-spec-invalid")

    def test_unknown_key_is_refused(self) -> None:
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.parse_fixture_spec(
                "id=x,path=y,frames=1,audio-cycles=1,extra=z")
        self.assertEqual(raised.exception.code, "fixture-spec-invalid")

    def test_missing_audio_cycles_is_refused(self) -> None:
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.parse_fixture_spec("id=x,path=y,frames=1")
        self.assertEqual(raised.exception.code, "fixture-spec-invalid")


class SourceGuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.cpu_text = (ROOT / "src" / "cpu.c").read_text(encoding="utf-8")
        self.bus_text = (ROOT / "src" / "bus.c").read_text(encoding="utf-8")

    def test_current_tree_passes(self) -> None:
        proof.guard_sources(self.cpu_text, self.bus_text)

    def test_requote_is_refused(self) -> None:
        mutated = self.bus_text.replace(
            "(void)role;",
            "(void)role;\n    gbl_bus_quote(machine, address, direction, "
            "width, access_class, role, &cost);", 1)
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.guard_sources(self.cpu_text, mutated)
        self.assertEqual(raised.exception.code, "source-guard-requote")

    def test_missing_capacity_check_is_refused(self) -> None:
        mutated = self.cpu_text.replace(
            "unit->fetch_count > GBL_CPU_FETCH_SLOT_MAX",
            "unit->fetch_count >= 0u")
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.guard_sources(mutated, self.bus_text)
        self.assertEqual(raised.exception.code,
                         "source-guard-missing-capacity-check")

    def test_missing_reset_is_refused(self) -> None:
        mutated = self.cpu_text.replace("gbl_cpu_unit_reset(&unit);", "")
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.guard_sources(mutated, self.bus_text)
        self.assertEqual(raised.exception.code, "source-guard-missing-reset")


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
        with self.assertRaises(proof.Phase70Error) as raised:
            proof.load_profile(self.write_profile(value))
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
