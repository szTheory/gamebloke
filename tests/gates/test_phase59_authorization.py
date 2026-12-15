"""Hermetic tests for the Phase 59 HLE authorization gate.

The public tests read only tracked files and mutate in-memory copies; they run
in CI without the private planning submodule. The planning cross-check class is
skipped visibly when that submodule is absent and runs on the owner's machine.
"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

import phase59_authorization as authorization

import planning_guard

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT = REPO_ROOT / "contracts" / "hle-services.json"
AUTHORIZATION = REPO_ROOT / "contracts" / "hle-authorization.json"
REGISTRY = REPO_ROOT / "src" / "hle_services.h"
MASK = REPO_ROOT / "include" / "gamebloke" / "gamebloke.h"
PROFILE = REPO_ROOT / "profiles" / "agb-hle.json"
STOP_NAMES = REPO_ROOT / "src" / "stop_names.h"
CPU = REPO_ROOT / "src" / "cpu.c"
PLANNING_RECORD = (
    REPO_ROOT / ".planning" / "workstreams" / "bios-less-service-path"
    / "milestones" / "v16.0-G4-EXTENSION.md"
)
PLANNING_RECORD_V17 = PLANNING_RECORD.with_name("v17.0-G4-EXTENSION.md")


def real(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


def mutate_authorization(mutator) -> str:
    data = json.loads(real(AUTHORIZATION))
    mutator(data)
    return json.dumps(data, indent=2)


class AuthorizationGateTests(unittest.TestCase):
    def findings(self, *, contract=None, auth=None, registry=None, mask=None,
                 profile=None, stop_names=None, cpu=None):
        return authorization.check_authorization(
            contract if contract is not None else real(CONTRACT),
            auth if auth is not None else real(AUTHORIZATION),
            registry if registry is not None else real(REGISTRY),
            mask if mask is not None else real(MASK),
            profile if profile is not None else real(PROFILE),
            stop_names if stop_names is not None else real(STOP_NAMES),
            cpu if cpu is not None else real(CPU))

    def test_real_files_pass(self) -> None:
        self.assertEqual(self.findings(), [])

    def test_authorized_entry_removed_fails(self) -> None:
        def remove_cpuset(data):
            data["authorized"] = [
                entry for entry in data["authorized"]
                if entry["name"] != "cpuset"
            ]

        findings = self.findings(auth=mutate_authorization(remove_cpuset))
        self.assertTrue(any("registry: unauthorized service: cpuset" in finding
                            for finding in findings), findings)

    def test_extra_authorization_name_fails(self) -> None:
        def add_bogus(data):
            data["authorized"].append(
                {"name": "bogus", "authority": "v15_scope"})

        findings = self.findings(auth=mutate_authorization(add_bogus))
        self.assertTrue(any("authorization: unregistered service: bogus"
                            in finding for finding in findings), findings)

    def test_batch_name_removed_fails(self) -> None:
        def remove_sqrt(data):
            data["batch"] = [
                entry for entry in data["batch"] if entry["name"] != "sqrt"
            ]

        findings = self.findings(auth=mutate_authorization(remove_sqrt))
        self.assertTrue(any("batch: missing sqrt" in finding
                            for finding in findings), findings)

    def test_batch_order_swap_fails(self) -> None:
        def swap_first_two(data):
            data["batch"][0], data["batch"][1] = (
                data["batch"][1], data["batch"][0])

        findings = self.findings(auth=mutate_authorization(swap_first_two))
        self.assertTrue(any("batch: order mismatch" in finding
                            for finding in findings), findings)

    def test_unknown_authority_fails(self) -> None:
        def unknown_authority(data):
            for entry in data["authorized"]:
                if entry["name"] == "cpuset":
                    entry["authority"] = "v99_scope"

        findings = self.findings(auth=mutate_authorization(unknown_authority))
        self.assertTrue(any("authority: unknown authority for cpuset: v99_scope"
                            in finding for finding in findings), findings)

    def test_extension_date_change_fails(self) -> None:
        def change_date(data):
            data["authority"]["g4_extension"]["date"] = "2026-12-11"

        findings = self.findings(auth=mutate_authorization(change_date))
        self.assertTrue(any("extension: date is 2026-12-11, expected 2026-12-10"
                            in finding for finding in findings), findings)

    def test_extension_record_change_fails(self) -> None:
        def change_record(data):
            data["authority"]["g4_extension"]["record"] = (
                "workstreams/other/milestones/record.md")

        findings = self.findings(auth=mutate_authorization(change_record))
        self.assertTrue(any("extension: record is workstreams/other/milestones/"
                            "record.md, expected "
                            "workstreams/bios-less-service-path/milestones/"
                            "v16.0-G4-EXTENSION.md" in finding
                            for finding in findings), findings)

    def test_duplicate_mask_bit_fails(self) -> None:
        mask = edit(real(MASK), "UINT32_C(1u << 10)", "UINT32_C(1u << 9)")
        findings = self.findings(mask=mask)
        self.assertTrue(any("mask: duplicate bit 9" in finding
                            for finding in findings), findings)

    def test_profile_provider_missing_haltcnt_fails(self) -> None:
        profile = edit(real(PROFILE), ",haltcnt", "")
        findings = self.findings(profile=profile)
        self.assertTrue(any("profile: provider names do not match registry"
                            in finding for finding in findings), findings)

    def assert_auth_finding(self, mutator, expected: str) -> None:
        findings = self.findings(auth=mutate_authorization(mutator))
        self.assertIn(expected, findings)

    def test_v17_fifth_entry_fails(self) -> None:
        self.assert_auth_finding(
            lambda data: data["batch_v17"].append(
                {"name": "bogus", "record_name": "Bogus", "swi": 22}),
            "batch_v17: unexpected bogus")

    def test_v17_removed_entry_fails(self) -> None:
        self.assert_auth_finding(
            lambda data: data["batch_v17"].pop(),
            "batch_v17: missing huffuncomp")

    def test_v17_wrong_batch_swi_fails(self) -> None:
        self.assert_auth_finding(
            lambda data: data["batch_v17"][1].update(swi=21),
            "batch_v17: swi of rluncompwram is 21, expected 20")

    def test_v17_contract_swi_change_fails(self) -> None:
        contract = edit(real(CONTRACT), '"swi": 21,', '"swi": 22,')
        self.assertIn("batch_v17: contract swi of rluncompvram is 22, "
                      "expected 21", self.findings(contract=contract))

    def test_v17_date_change_fails(self) -> None:
        self.assert_auth_finding(
            lambda data: data["authority"]["g4_extension_v17"].update(
                date="2026-12-15"),
            "extension v17: date is 2026-12-15, expected 2026-12-14")

    def test_v17_record_change_fails(self) -> None:
        self.assert_auth_finding(
            lambda data: data["authority"]["g4_extension_v17"].update(
                record="other.md"),
            "extension v17: record is other.md, expected "
            "workstreams/bios-less-service-path/milestones/"
            "v17.0-G4-EXTENSION.md")

    def test_v17_service_under_other_authority_fails(self) -> None:
        def move(data):
            for entry in data["authorized"]:
                if entry["name"] == "rluncompvram":
                    entry["authority"] = "v15_scope"

        self.assert_auth_finding(
            move, "batch_v17: rluncompvram authorized under v15_scope")

    def test_v17_service_dropped_everywhere_fails(self) -> None:
        def drop(data):
            data["authorized"] = [
                entry for entry in data["authorized"]
                if entry["name"] != "huffuncomp"
            ]

        registry = edit(
            real(REGISTRY),
            " \\\n    X(huffuncomp, swi, 19u, GBL_HLE_SERVICE_HUFFUNCOMP, huff)",
            "")
        findings = self.findings(auth=mutate_authorization(drop),
                                 registry=registry)
        self.assertIn("batch_v17: huffuncomp is not authorized", findings)

    def test_missing_term_fails(self) -> None:
        def remove_term(data):
            data["terms"] = [
                term for term in data["terms"] if term != "no-bios-bytes"
            ]

        findings = self.findings(auth=mutate_authorization(remove_term))
        self.assertTrue(any("terms: missing no-bios-bytes" in finding
                            for finding in findings), findings)

    def test_missing_unsupported_hle_swi_name_fails(self) -> None:
        stop_names = edit(real(STOP_NAMES), '"unsupported-hle-swi"',
                          '"unsupported-hle"')
        findings = self.findings(stop_names=stop_names)
        self.assertTrue(any("refusal: named stop missing: unsupported-hle-swi"
                            in finding for finding in findings), findings)

    def test_missing_not_implemented_assignment_fails(self) -> None:
        cpu = edit(
            real(CPU),
            "unit->hle_stop_reason = GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED;",
            "unit->hle_stop_reason = GBL_CPU_STOP_UNSUPPORTED_HLE_SWI;")
        findings = self.findings(cpu=cpu)
        self.assertTrue(
            any("refusal: stop reason not assigned: "
                "GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED" in finding
                for finding in findings), findings)


@unittest.skipUnless(
    planning_guard.planning_available(),
    "private planning submodule is not checked out; run scripts/setup-planning.sh")
class PlanningRecordTests(unittest.TestCase):
    def findings(self, planning_text, planning_v17_text=None):
        return authorization.check_authorization(
            real(CONTRACT), real(AUTHORIZATION), real(REGISTRY), real(MASK),
            real(PROFILE), real(STOP_NAMES), real(CPU),
            planning_text=planning_text, planning_path=str(PLANNING_RECORD),
            planning_v17_text=planning_v17_text)

    def test_real_record_passes(self) -> None:
        self.assertEqual(self.findings(real(PLANNING_RECORD)), [])

    def v17_findings(self, text):
        return self.findings(real(PLANNING_RECORD), text)

    def test_real_v17_record_passes(self) -> None:
        self.assertEqual(self.v17_findings(real(PLANNING_RECORD_V17)), [])

    def test_v17_record_without_huffuncomp_fails(self) -> None:
        text = edit(real(PLANNING_RECORD_V17), "HuffUnComp", "removed")
        self.assertIn("planning v17: batch pair missing: "
                      "`HuffUnComp` (SWI 0x13)", self.v17_findings(text))

    def test_v17_record_with_swapped_swi_fails(self) -> None:
        text = real(PLANNING_RECORD_V17)
        text = edit(text, "SWI 0x15", "SWI 0x??")
        text = edit(text, "SWI 0x14", "SWI 0x15")
        text = edit(text, "SWI 0x??", "SWI 0x14")
        self.assertIn("planning v17: batch pair missing: "
                      "`RLUnCompVram` (SWI 0x15)", self.v17_findings(text))

    def test_dropped_haltcnt_is_reported(self) -> None:
        text = real(PLANNING_RECORD).replace("HALTCNT", "HALT")
        findings = self.findings(text)
        self.assertTrue(any("planning: batch name missing: HALTCNT" in finding
                            for finding in findings), findings)


if __name__ == "__main__":
    unittest.main()
