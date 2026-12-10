"""Hermetic parity gate for the Phase 46 HLE service registry.

The hand-maintained C table in ``src/hle_services.h`` is a mirror of the
authority in ``contracts/hle-services.json``. This gate parses both and fails on
any drift: a missing service, an extra service, a wrong SWI number, a wrong mask
bit, or a malformed table row. No build tree, Docker, host runner, network or
private evidence is needed; negative cases mutate in-memory copies, never the
tracked files.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Dict, List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
HEADER = REPO_ROOT / "src" / "hle_services.h"
CONTRACT = REPO_ROOT / "contracts" / "hle-services.json"
MASK_HEADER = REPO_ROOT / "include" / "gamebloke" / "gamebloke.h"
CPU_SOURCE = REPO_ROOT / "src" / "cpu.c"

TABLE_RE = re.compile(
    r"#define\s+GBL_HLE_SERVICE_TABLE\(X\)(.*?)(?=\n#|\Z)", re.DOTALL)
ROW_RE = re.compile(
    r"X\(\s*([A-Za-z0-9_]+)\s*,\s*([^,()]+?)\s*,\s*([^,()]+?)\s*\)")
SWI_SUFFIX_RE = re.compile(r"[uUlL]+$")
MASK_DEF_RE = re.compile(
    r"#define\s+GBL_HLE_SERVICE_CPUSET\s+"
    r"UINT32_C\(\s*1[uU]?\s*<<\s*(\d+)[uU]?\s*\)")
R3_DEF_RE = re.compile(
    r"#define\s+GBL_HLE_CPUSET_R3_RESULT\s+"
    r"UINT32_C\(\s*(0[xX][0-9A-Fa-f]+|\d+)[uUlL]*\s*\)")
# The r3 register-effect call must pass GBL_HLE_CPUSET_R3_RESULT, not a
# literal; a literal here would silently diverge from the documented constant.
R3_EFFECT_RE = re.compile(
    r"gbl_cpu_add_literal_register_effect\(\s*unit,\s*\(uint8_t\)3u,"
    r"[^;]*GBL_HLE_CPUSET_R3_RESULT")


def real(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def edit(text: str, old: str, new: str) -> str:
    assert old in text, old
    out = text.replace(old, new, 1)
    assert out != text
    return out


def drop_line(text: str, prefix: str) -> str:
    lines = text.split("\n")
    kept = [line for line in lines if not line.startswith(prefix)]
    assert len(kept) == len(lines) - 1, prefix
    return "\n".join(kept)


def parse_swi(text: str) -> int:
    return int(SWI_SUFFIX_RE.sub("", text.strip()), 0)


def mask_shift(text: str) -> int:
    found = MASK_DEF_RE.search(text)
    assert found is not None, "GBL_HLE_SERVICE_CPUSET definition is missing"
    return int(found.group(1))


def parse_table(text: str) -> Tuple[List[Tuple[str, str, str]], List[str]]:
    """Return the X(name, swi, mask) rows and any malformed-row findings."""
    found = TABLE_RE.search(text)
    if found is None:
        return [], ["table: GBL_HLE_SERVICE_TABLE macro is missing"]
    body = found.group(1).replace("\\\n", "\n")
    rows: List[Tuple[str, str, str]] = []
    findings: List[str] = []
    for raw in body.split("\n"):
        line = raw.strip()
        if not line or not line.startswith("X("):
            continue
        row = ROW_RE.fullmatch(line)
        if row is None:
            findings.append("table: malformed row: %r" % line)
            continue
        rows.append((row.group(1), row.group(2), row.group(3)))
    return rows, findings


def check_parity(table_text: str, contract_text: str, mask_text: str,
                 cpu_text: str | None = None) -> List[str]:
    """Every finding for a table/contract/mask triple; empty means the gate passes."""
    findings: List[str] = []
    rows, row_findings = parse_table(table_text)
    findings.extend(row_findings)

    try:
        contract = json.loads(contract_text)
        services = contract["services"]
    except (ValueError, KeyError, TypeError) as exc:
        return findings + ["contract: cannot parse services: %s" % exc]

    expected: Dict[str, int] = {}
    for entry in services:
        if not isinstance(entry, dict) or "name" not in entry or "swi" not in entry:
            findings.append("contract: malformed service entry")
            continue
        expected[entry["name"]] = int(entry["swi"])

    actual: Dict[str, int] = {}
    for name, swi_text, _mask in rows:
        if name in actual:
            findings.append("table: duplicate service: %s" % name)
        try:
            actual[name] = parse_swi(swi_text)
        except ValueError:
            findings.append("table: bad SWI literal for %s: %r" % (name, swi_text))

    for name in sorted(set(expected) - set(actual)):
        findings.append("table: missing service: %s" % name)
    for name in sorted(set(actual) - set(expected)):
        findings.append("table: extra service: %s" % name)
    for name in sorted(set(expected) & set(actual)):
        if expected[name] != actual[name]:
            findings.append(
                "table: wrong SWI number for %s: %d != %d"
                % (name, actual[name], expected[name]))

    cpuset = [row for row in rows if row[0] == "cpuset"]
    if not cpuset:
        findings.append("table: cpuset row is missing")
    else:
        _name, swi_text, mask = cpuset[0]
        try:
            if parse_swi(swi_text) != 11:
                findings.append("table: cpuset SWI is not 11")
        except ValueError:
            findings.append("table: cpuset SWI literal is malformed")
        if mask != "GBL_HLE_SERVICE_CPUSET":
            findings.append(
                "table: cpuset mask token is %r, expected GBL_HLE_SERVICE_CPUSET"
                % mask)

    if mask_shift(mask_text) != 0:
        findings.append(
            "mask: GBL_HLE_SERVICE_CPUSET is bit %d, expected bit 0"
            % mask_shift(mask_text))

    if cpu_text is not None:
        cpuset_entry = None
        for entry in services:
            if isinstance(entry, dict) and entry.get("name") == "cpuset":
                cpuset_entry = entry
                break
        if cpuset_entry is not None:
            return_value = str(cpuset_entry.get("return", ""))
            found = R3_DEF_RE.search(cpu_text)
            if found is None:
                findings.append(
                    "cpu: GBL_HLE_CPUSET_R3_RESULT definition is missing")
            else:
                r3 = int(found.group(1), 0)
                effect = format(r3, "#x")
                if effect.lower() not in return_value.lower():
                    findings.append(
                        "contract: cpuset return does not record r3 = %s"
                        % effect)
            if R3_EFFECT_RE.search(cpu_text) is None:
                findings.append(
                    "cpu: r3 effect site does not write "
                    "GBL_HLE_CPUSET_R3_RESULT")

    return findings


class HleParityTests(unittest.TestCase):
    def test_real_table_matches_contract(self) -> None:
        self.assertEqual(
            check_parity(real(HEADER), real(CONTRACT), real(MASK_HEADER),
                         real(CPU_SOURCE)), [])

    def test_missing_service_fails(self) -> None:
        table = drop_line(real(HEADER), "    X(cpuset")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("missing service: cpuset" in finding
                            for finding in findings), findings)

    def test_extra_service_fails(self) -> None:
        table = edit(real(HEADER),
                     "X(cpuset, 11u, GBL_HLE_SERVICE_CPUSET)",
                     "X(cpuset, 11u, GBL_HLE_SERVICE_CPUSET) \\\n"
                     "    X(fastset, 12u, GBL_HLE_SERVICE_CPUSET)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("extra service: fastset" in finding
                            for finding in findings), findings)

    def test_wrong_swi_number_fails(self) -> None:
        table = edit(real(HEADER), "11u", "12u")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("wrong SWI number for cpuset" in finding
                            for finding in findings), findings)

    def test_wrong_mask_token_fails(self) -> None:
        table = edit(real(HEADER), "GBL_HLE_SERVICE_CPUSET)",
                     "GBL_HLE_SERVICE_OTHER)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("cpuset mask token" in finding
                            for finding in findings), findings)

    def test_wrong_mask_bit_fails(self) -> None:
        mask = edit(real(MASK_HEADER), "UINT32_C(1u << 0)", "UINT32_C(1u << 1)")
        findings = check_parity(real(HEADER), real(CONTRACT), mask)
        self.assertTrue(any("expected bit 0" in finding
                            for finding in findings), findings)

    def test_malformed_table_row_fails(self) -> None:
        table = edit(real(HEADER), ", 11u,", ", 11u")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("malformed row" in finding
                            for finding in findings), findings)

    def test_r3_constant_drift_fails(self) -> None:
        cpu = edit(real(CPU_SOURCE), "UINT32_C(0x170)", "UINT32_C(0x171)")
        findings = check_parity(real(HEADER), real(CONTRACT), real(MASK_HEADER),
                                cpu)
        self.assertTrue(any("does not record r3" in finding
                            for finding in findings), findings)

    def test_contract_return_drift_fails(self) -> None:
        contract = edit(real(CONTRACT), "r3 = 0x170", "r3 = 0x171")
        findings = check_parity(real(HEADER), contract, real(MASK_HEADER),
                                real(CPU_SOURCE))
        self.assertTrue(any("does not record r3" in finding
                            for finding in findings), findings)

    def test_missing_r3_constant_fails(self) -> None:
        cpu = drop_line(real(CPU_SOURCE), "#define GBL_HLE_CPUSET_R3_RESULT")
        findings = check_parity(real(HEADER), real(CONTRACT), real(MASK_HEADER),
                                cpu)
        self.assertTrue(any("R3_RESULT definition is missing" in finding
                            for finding in findings), findings)

    def test_r3_effect_site_literal_fails(self) -> None:
        mutated, count = R3_EFFECT_RE.subn(
            "gbl_cpu_add_literal_register_effect(unit, (uint8_t)3u, "
            "cpu->cpsr, UINT32_C(0x171))",
            real(CPU_SOURCE), count=1)
        self.assertEqual(count, 1)
        findings = check_parity(real(HEADER), real(CONTRACT), real(MASK_HEADER),
                                mutated)
        self.assertTrue(any("r3 effect site" in finding
                            for finding in findings), findings)


if __name__ == "__main__":
    unittest.main()
