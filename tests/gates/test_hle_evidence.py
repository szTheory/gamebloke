"""Hermetic evidence gate for the Phase 47 HLE check inventory.

``contracts/hle-evidence.json`` is the public authority listing the HLE check
ids that public CI must run, plus the pinned ``agb`` v16 profile digest and the
opt-in ``agb-hle`` profile identity. This gate reconciles that manifest against
``tests/inventory/ci.txt`` in both directions so a dropped HLE check fails, and
pins the live profile files so re-pinning or drift is itself a failure.

No build tree, Docker, host runner, network or private evidence is needed;
negative cases mutate in-memory copies and never write a tracked file. The
manifest records which checks ran — never Nintendo BIOS equivalence,
compatibility, accuracy, playability, real-time behaviour or presentation.
"""

from __future__ import annotations

import hashlib
import json
import re
import unittest
from pathlib import Path
from typing import Dict, List, Set

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST = REPO_ROOT / "contracts" / "hle-evidence.json"
CI_INVENTORY = REPO_ROOT / "tests" / "inventory" / "ci.txt"
AGB_PROFILE = REPO_ROOT / "profiles" / "agb.json"
AGB_HLE_PROFILE = REPO_ROOT / "profiles" / "agb-hle.json"

SCHEMA = "gamebloke.hle-evidence/1"
AGB_SHA256 = ("da72f9adcf2ea9ab07a285811824df37286470ecb48335b4ca4c486a72fe2f18")
AGB_VERSION = 16
AGB_HLE_VERSION = 8
AGB_HLE_CONTRACT_VERSION = 16
AGB_HLE_PROVIDER = "hle:cpuset,cpufastset,halt,intrwait,vblankintrwait,irq,div,sqrt,lz77uncompvram,registerramreset,haltcnt,rluncompvram,rluncompwram,lz77uncompwram,huffuncomp"
EXPECTED_PROFILE = "agb-hle"
EXPECTED_FIXTURE_GENERATOR = "tests/fixtures/instruction_image.c"
EXPECTED_FIXTURE_ARTIFACT = "generated/fixtures/owned-hle-cpuset.gba"
AGB_PROFILE_PATH = "profiles/agb.json"
AGB_HLE_PROFILE_PATH = "profiles/agb-hle.json"

KNOWN_TOP_KEYS = frozenset({
    "schema", "profile", "fixture", "agb_profile", "agb_hle_profile", "checks",
})
# The gate's own id is bookkeeping, not an HLE behaviour check; the reverse rule
# must never demand that the manifest list it.
EVIDENCE_GATE_ID = "gates.hle.evidence.unit"

CHECK_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
EXCLUDED_LABELS = frozenset({"control", "positive"})
# Reverse-rule scope: every non-control, non-positive HLE-ish CI row.
HLE_ID_PREFIXES = ("cpu.hle", "hle.", "gates.hle.")
HLE_ID_EXACT = frozenset({"profile.lint.agb-hle", "runner.relocation"})


def real(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


def loads_no_dup(text: str):
    """Parse JSON, refusing duplicate object keys (untrusted-tamper guard)."""

    def hook(pairs):
        seen: Set[str] = set()
        for key, _value in pairs:
            if key in seen:
                raise ValueError("duplicate JSON key: %s" % key)
            seen.add(key)
        return dict(pairs)

    return json.loads(text, object_pairs_hook=hook)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_ci_rows(text: str) -> Dict[str, Set[str]]:
    rows: Dict[str, Set[str]] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        labels: Set[str] = set()
        for field in parts[1:]:
            labels.update(field.split(","))
        rows[parts[0]] = labels
    return rows


def is_hle_check_id(check_id: str) -> bool:
    if check_id in HLE_ID_EXACT:
        return True
    return any(check_id.startswith(prefix) for prefix in HLE_ID_PREFIXES)


def check_evidence(manifest_text: str, ci_text: str, agb_text: str,
                   agb_hle_text: str) -> List[str]:
    """Every finding for a manifest/inventory/profile set; empty means pass."""
    findings: List[str] = []

    try:
        manifest = loads_no_dup(manifest_text)
    except ValueError as exc:
        return ["manifest: cannot parse: %s" % exc]

    if not isinstance(manifest, dict):
        return ["manifest: top level is not an object"]

    for key in sorted(set(manifest) - KNOWN_TOP_KEYS):
        findings.append("manifest: unknown manifest key: %s" % key)
    for key in sorted(KNOWN_TOP_KEYS - set(manifest)):
        findings.append("manifest: missing manifest key: %s" % key)

    if manifest.get("schema") != SCHEMA:
        findings.append(
            "manifest: schema is %r, expected %s" % (manifest.get("schema"), SCHEMA))

    # The manifest is the authority for which profile/fixture the evidence
    # record describes; a wrong profile or fixture pin must fail the gate.
    if manifest.get("profile") != EXPECTED_PROFILE:
        findings.append(
            "manifest: profile is %r, expected %s"
            % (manifest.get("profile"), EXPECTED_PROFILE))
    fixture = manifest.get("fixture")
    if not isinstance(fixture, dict):
        findings.append("manifest: fixture is not an object")
    else:
        for key in sorted(set(fixture) - {"generator", "artifact"}):
            findings.append("manifest: unknown fixture key: %s" % key)
        for key in sorted({"generator", "artifact"} - set(fixture)):
            findings.append("manifest: missing fixture key: %s" % key)
        if fixture.get("generator") != EXPECTED_FIXTURE_GENERATOR:
            findings.append(
                "manifest: fixture.generator is %r, expected %s"
                % (fixture.get("generator"), EXPECTED_FIXTURE_GENERATOR))
        if fixture.get("artifact") != EXPECTED_FIXTURE_ARTIFACT:
            findings.append(
                "manifest: fixture.artifact is %r, expected %s"
                % (fixture.get("artifact"), EXPECTED_FIXTURE_ARTIFACT))

    checks = manifest.get("checks")
    check_ids: List[str] = []
    if not isinstance(checks, list) or not checks:
        findings.append("manifest: checks is not a non-empty list")
        checks = []
    seen: Set[str] = set()
    for check in checks:
        if not isinstance(check, str) or not CHECK_ID_RE.match(check):
            findings.append("manifest: invalid check id: %r" % (check,))
            continue
        if check in seen:
            findings.append("manifest: duplicate check id: %s" % check)
            continue
        seen.add(check)
        check_ids.append(check)

    rows = parse_ci_rows(ci_text)

    # Forward: every manifest check id must be a first field in ci.txt.
    for check in check_ids:
        if check not in rows:
            findings.append(
                "manifest: check missing from ci inventory: %s" % check)

    # Reverse: every HLE-ish, non-control/positive ci row must be in the manifest.
    for check in sorted(rows):
        if check == EVIDENCE_GATE_ID:
            continue
        if not is_hle_check_id(check):
            continue
        if rows[check] & EXCLUDED_LABELS:
            continue
        if check not in check_ids:
            findings.append(
                "manifest: ci HLE check missing from manifest: %s" % check)

    # Pin the live agb profile bytes and the manifest's mirror of them.
    agb_digest = sha256(agb_text)
    if agb_digest != AGB_SHA256:
        findings.append(
            "agb_profile: sha256 drift: %s != %s" % (agb_digest, AGB_SHA256))
    try:
        agb = json.loads(agb_text)
        if agb.get("profile_version") != AGB_VERSION:
            findings.append(
                "agb_profile: profile_version is %r, expected %d"
                % (agb.get("profile_version"), AGB_VERSION))
    except ValueError as exc:
        findings.append("agb_profile: cannot parse: %s" % exc)
    agb_pin = manifest.get("agb_profile")
    if not isinstance(agb_pin, dict):
        findings.append("manifest: agb_profile is not an object")
    else:
        if agb_pin.get("path") != AGB_PROFILE_PATH:
            findings.append(
                "manifest: agb_profile.path is %r, expected %s"
                % (agb_pin.get("path"), AGB_PROFILE_PATH))
        if agb_pin.get("sha256") != AGB_SHA256:
            findings.append(
                "manifest: agb_profile.sha256 is %r, expected %s"
                % (agb_pin.get("sha256"), AGB_SHA256))
        if agb_pin.get("profile_version") != AGB_VERSION:
            findings.append(
                "manifest: agb_profile.profile_version is %r, expected %d"
                % (agb_pin.get("profile_version"), AGB_VERSION))

    # Pin the opt-in agb-hle profile identity against the live file.
    try:
        agb_hle = json.loads(agb_hle_text)
    except ValueError as exc:
        findings.append("agb_hle_profile: cannot parse: %s" % exc)
        agb_hle = {}
    if agb_hle.get("profile_version") != AGB_HLE_VERSION:
        findings.append(
            "agb_hle_profile: profile_version is %r, expected %d"
            % (agb_hle.get("profile_version"), AGB_HLE_VERSION))
    if agb_hle.get("contract_version") != AGB_HLE_CONTRACT_VERSION:
        findings.append(
            "agb_hle_profile: contract_version is %r, expected %d"
            % (agb_hle.get("contract_version"), AGB_HLE_CONTRACT_VERSION))
    if agb_hle.get("bios_provider") != AGB_HLE_PROVIDER:
        findings.append(
            "agb_hle_profile: bios_provider is %r, expected %s"
            % (agb_hle.get("bios_provider"), AGB_HLE_PROVIDER))
    hle_pin = manifest.get("agb_hle_profile")
    if not isinstance(hle_pin, dict):
        findings.append("manifest: agb_hle_profile is not an object")
    else:
        if hle_pin.get("path") != AGB_HLE_PROFILE_PATH:
            findings.append(
                "manifest: agb_hle_profile.path is %r, expected %s"
                % (hle_pin.get("path"), AGB_HLE_PROFILE_PATH))
        if hle_pin.get("profile_version") != AGB_HLE_VERSION:
            findings.append("manifest: agb_hle_profile.profile_version drift")
        if hle_pin.get("contract_version") != AGB_HLE_CONTRACT_VERSION:
            findings.append("manifest: agb_hle_profile.contract_version drift")
        if hle_pin.get("bios_provider") != AGB_HLE_PROVIDER:
            findings.append("manifest: agb_hle_profile.bios_provider drift")

    return findings


class HleEvidenceTests(unittest.TestCase):
    def real_args(self):
        return (real(MANIFEST), real(CI_INVENTORY), real(AGB_PROFILE),
                real(AGB_HLE_PROFILE))

    def test_real_tree_passes(self) -> None:
        self.assertEqual(check_evidence(*self.real_args()), [])

    def test_dropped_check_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, '    "hle.runner.cpuset",\n', "")
        findings = check_evidence(manifest, ci, agb, agb_hle)
        # Removing the manifest row trips the reverse rule: the ci row has no
        # manifest counterpart.
        self.assertTrue(any("hle.runner.cpuset" in finding for finding in findings),
                        findings)

    def test_unknown_check_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, '    "runner.relocation"\n',
                        '    "runner.relocation",\n    "hle.notreal"\n')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("check missing from ci inventory: hle.notreal"
                            in finding for finding in findings), findings)

    def test_changed_digest_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, AGB_SHA256, "0" * 64)
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("agb_profile.sha256" in finding for finding in findings),
                        findings)

    def test_duplicate_check_id_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, '    "cpu.hle",\n',
                        '    "cpu.hle",\n    "cpu.hle",\n')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("duplicate check id: cpu.hle" in finding
                            for finding in findings), findings)

    def test_illegal_check_id_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, '"hle.lint"', '"hle bad"')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("invalid check id" in finding for finding in findings),
                        findings)

    def test_unknown_top_key_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, '"checks": [',
                        '"extra": true,\n  "checks": [')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("unknown manifest key: extra" in finding
                            for finding in findings), findings)

    def test_duplicate_json_key_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, '"schema": "gamebloke.hle-evidence/1",',
                        '"schema": "gamebloke.hle-evidence/1",\n'
                        '  "schema": "gamebloke.hle-evidence/1",')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("cannot parse" in finding for finding in findings),
                        findings)

    def test_agb_version_drift_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        agb = edit(agb, '"profile_version": 16', '"profile_version": 15')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("agb_profile" in finding for finding in findings),
                        findings)

    def test_agb_hle_provider_drift_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        agb_hle = edit(
            agb_hle,
            '"bios_provider": "hle:cpuset,cpufastset,halt,intrwait,'
            'vblankintrwait,irq,div,sqrt,lz77uncompvram,registerramreset,'
            'haltcnt,rluncompvram,rluncompwram,lz77uncompwram,huffuncomp"',
            '"bios_provider": "none"')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("agb_hle_profile: bios_provider" in finding
                            for finding in findings), findings)

    def test_wrong_profile_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, '"profile": "agb-hle"', '"profile": "agb"')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("manifest: profile is" in finding
                            for finding in findings), findings)

    def test_wrong_fixture_generator_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, EXPECTED_FIXTURE_GENERATOR,
                        "tests/fixtures/other_image.c")
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("fixture.generator" in finding
                            for finding in findings), findings)

    def test_wrong_fixture_artifact_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, EXPECTED_FIXTURE_ARTIFACT,
                        "generated/fixtures/other.gba")
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("fixture.artifact" in finding
                            for finding in findings), findings)

    def test_wrong_agb_profile_path_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, '"path": "%s"' % AGB_PROFILE_PATH,
                        '"path": "profiles/other.json"')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("agb_profile.path" in finding
                            for finding in findings), findings)

    def test_wrong_agb_hle_profile_path_fails(self) -> None:
        manifest, ci, agb, agb_hle = self.real_args()
        manifest = edit(manifest, '"path": "%s"' % AGB_HLE_PROFILE_PATH,
                        '"path": "profiles/other-hle.json"')
        findings = check_evidence(manifest, ci, agb, agb_hle)
        self.assertTrue(any("agb_hle_profile.path" in finding
                            for finding in findings), findings)


if __name__ == "__main__":
    unittest.main()
