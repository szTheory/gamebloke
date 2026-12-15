"""Hermetic parity gate for the HLE service registry.

The hand-maintained C table in ``src/hle_services.h`` is a mirror of the
authority in ``contracts/hle-services.json``. This gate parses both and fails on
any drift: a missing service, an extra service, a wrong kind, a wrong SWI
number, a wrong mask bit, a wrong planner tag, or a malformed table row. It also
pins the ``GBL_HLE_BOOT_*`` constants to the ``bios_boot_state`` object in
``profiles/agb-hle.json``. No build tree, Docker, host runner, network or private
evidence is needed; negative cases mutate in-memory copies, never the tracked
files.
"""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parents[2]
HEADER = REPO_ROOT / "src" / "hle_services.h"
CONTRACT = REPO_ROOT / "contracts" / "hle-services.json"
MASK_HEADER = REPO_ROOT / "include" / "gamebloke" / "gamebloke.h"
CPU_SOURCE = REPO_ROOT / "src" / "cpu.c"
MACHINE_SOURCE = REPO_ROOT / "src" / "machine.c"
PROFILE = REPO_ROOT / "profiles" / "agb-hle.json"

TABLE_RE = re.compile(
    r"#define\s+GBL_HLE_SERVICE_TABLE\(X\)(.*?)(?=\n#|\Z)", re.DOTALL)
ROW_RE = re.compile(
    r"X\(\s*([A-Za-z0-9_]+)\s*,\s*([A-Za-z0-9_]+)\s*,\s*([^,()]+?)\s*,"
    r"\s*([^,()]+?)\s*,\s*([A-Za-z0-9_]+)\s*\)")
SWI_SUFFIX_RE = re.compile(r"[uUlL]+$")
R3_DEF_RE = re.compile(
    r"#define\s+GBL_HLE_CPUSET_R3_RESULT\s+"
    r"UINT32_C\(\s*(0[xX][0-9A-Fa-f]+|\d+)[uUlL]*\s*\)")
# The r3 register-effect call must pass GBL_HLE_CPUSET_R3_RESULT, not a
# literal; a literal here would silently diverge from the documented constant.
R3_EFFECT_RE = re.compile(
    r"gbl_cpu_add_literal_register_effect\(\s*unit,\s*\(uint8_t\)3u,"
    r"[^;]*GBL_HLE_CPUSET_R3_RESULT")
# The `haltcnt` register service's C address must equal the contract's pinned
# register.address, so the guest-writable register and the seam stay aligned.
HALTCNT_ADDRESS_RE = re.compile(
    r"#define\s+GBL_HLE_HALTCNT_ADDRESS\s+"
    r"UINT32_C\(\s*(0[xX][0-9A-Fa-f]+|\d+)[uUlL]*\s*\)")

BOOT_DEF_RE = re.compile(
    r"#define\s+(GBL_HLE_BOOT_[A-Z0-9_]+)\s+"
    r"UINT32_C\(\s*(0[xX][0-9A-Fa-f]+|\d+)[uUlL]*\s*\)")
# The machine boot-state apply must clear the flag word and handler pointer via
# the pinned constants, so its offsets cannot drift from the trampoline reader.
MACHINE_CLEAR_RE = re.compile(
    r"gbl_machine_clear_iwram_word\(\s*machine\s*,\s*"
    r"(GBL_HLE_BOOT_[A-Z0-9_]+)\s*\)")
MACHINE_TAIL_LITERAL_RE = re.compile(r"iwram\[\s*0[xX]7FF[89A-Fa-f]")
MACHINE_BOOT_CLEAR_FIELDS = (
    "GBL_HLE_BOOT_FLAG_WORD_ADDRESS",
    "GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS",
)
# The five C boot-state constants and the profile key each must equal.
BOOT_FIELDS = {
    "GBL_HLE_BOOT_SP_IRQ": "sp_irq",
    "GBL_HLE_BOOT_SP_SVC": "sp_svc",
    "GBL_HLE_BOOT_SP_USR": "sp_usr",
    "GBL_HLE_BOOT_FLAG_WORD_ADDRESS": "flag_word_address",
    "GBL_HLE_BOOT_HANDLER_POINTER_ADDRESS": "handler_pointer_address",
}
# Both profile word values are the "no handler installed" zero policy.
BOOT_ZERO_FIELDS = ("flag_word_value", "handler_pointer_value")

# The mask bit every service is pinned to, in registry order. A new service must
# add its bit here in the same change that adds the C macro.
MASK_BITS = {
    "cpuset": 0,
    "cpufastset": 1,
    "halt": 2,
    "intrwait": 3,
    "vblankintrwait": 4,
    "irq": 5,
    "div": 6,
    "sqrt": 7,
    "lz77uncompvram": 8,
    "registerramreset": 9,
    "haltcnt": 10,
    "rluncompvram": 11,
    "rluncompwram": 12,
    "lz77uncompwram": 13,
    "huffuncomp": 14,
}
# Explicit planner-tag mapping: `cpuset`, `cpufastset`, `irq`, `halt`,
# `intrwait`, and `vblankintrwait` are implemented planners; every other
# registered service is `none` and takes the named not-implemented stop. A new
# implemented planner must add an entry here in the same change that adds its C
# planner tag.
PLANNERS = {
    "cpuset": "cpuset",
    "cpufastset": "cpufastset",
    "irq": "irq",
    "halt": "halt",
    "intrwait": "intrwait",
    "vblankintrwait": "vblankintrwait",
    "div": "div",
    "sqrt": "sqrt",
    "lz77uncompvram": "lz77",
    "registerramreset": "registerramreset",
    "haltcnt": "halt",
    "rluncompvram": "rlvram",
    "rluncompwram": "rlwram",
    "lz77uncompwram": "lz77wram",
    "huffuncomp": "huff",
}
NONE_PLANNER = "none"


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


def parse_swi(text: str) -> Optional[int]:
    token = text.strip()
    if token == "GBL_HLE_NO_SWI":
        return None
    return int(SWI_SUFFIX_RE.sub("", token), 0)


def mask_shift(text: str, name: str) -> Optional[int]:
    pattern = re.compile(
        r"#define\s+GBL_HLE_SERVICE_%s\s+"
        r"\(\s*UINT32_C\(\s*1\s*\)\s*<<\s*(\d+)\s*\)"
        % re.escape(name.upper()))
    found = pattern.search(text)
    if found is None:
        return None
    return int(found.group(1))


def parse_table(text: str) -> Tuple[List[Tuple[str, str, str, str, str]], List[str]]:
    """Return the X(name, kind, swi, mask, planner) rows and malformed findings."""
    found = TABLE_RE.search(text)
    if found is None:
        return [], ["table: GBL_HLE_SERVICE_TABLE macro is missing"]
    body = found.group(1).replace("\\\n", "\n")
    rows: List[Tuple[str, str, str, str, str]] = []
    findings: List[str] = []
    for raw in body.split("\n"):
        line = raw.strip()
        if not line or not line.startswith("X("):
            continue
        row = ROW_RE.fullmatch(line)
        if row is None:
            findings.append("table: malformed row: %r" % line)
            continue
        rows.append(
            (row.group(1), row.group(2), row.group(3), row.group(4),
             row.group(5)))
    return rows, findings


def json_int(value: object) -> int:
    """Coerce a contract integer or numeric string to an int."""
    if isinstance(value, bool):
        raise TypeError("boolean is not an integer value")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value.strip(), 0)
    raise TypeError("value is neither an integer nor a numeric string")


# Every `register` service's pinned object fields. The address is compared to
# the matching C constant; the width and halt/stop byte values are pinned here.
REGISTER_PINS = {
    "haltcnt": {
        "address": 0x04000301,
        "width": 1,
        "halt_value": 0x00,
        "stop_value": 0x80,
    },
}


def check_register_services(contract_text: str, mask_text: str) -> List[str]:
    """Every finding for the contract's `register` entries against the header."""
    findings: List[str] = []
    try:
        services = json.loads(contract_text)["services"]
    except (ValueError, KeyError, TypeError) as exc:
        return ["contract: cannot parse services: %s" % exc]

    found_address = HALTCNT_ADDRESS_RE.search(mask_text)
    c_address = int(found_address.group(1), 0) if found_address else None

    for entry in services:
        if not isinstance(entry, dict) or entry.get("kind") != "register":
            continue
        name = entry.get("name")
        register = entry.get("register")
        if not isinstance(register, dict):
            findings.append("contract: %s register object is missing" % name)
            continue
        pins = REGISTER_PINS.get(name)
        if pins is None:
            continue
        if c_address is None:
            findings.append(
                "mask: GBL_HLE_HALTCNT_ADDRESS definition is missing")
        else:
            try:
                address = json_int(register.get("address"))
            except (TypeError, ValueError):
                findings.append(
                    "contract: haltcnt register.address is not an integer")
            else:
                if address != c_address:
                    findings.append(
                        "haltcnt register address is %s, expected %s"
                        % (format(address, "#x"), format(c_address, "#x")))
        for key in ("width", "halt_value", "stop_value"):
            expected = pins[key]
            try:
                value = json_int(register.get(key))
            except (TypeError, ValueError):
                findings.append(
                    "contract: haltcnt register.%s is missing or not an integer"
                    % key)
                continue
            if value != expected:
                shown = value if key == "width" else format(value, "#x")
                want = expected if key == "width" else format(expected, "#x")
                findings.append(
                    "contract: haltcnt register.%s is %s, expected %s"
                    % (key, shown, want))
    return findings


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

    expected: Dict[str, Tuple[str, Optional[int]]] = {}
    for entry in services:
        if (not isinstance(entry, dict) or "name" not in entry
                or "kind" not in entry):
            findings.append("contract: malformed service entry")
            continue
        kind = entry["kind"]
        if kind not in ("swi", "irq", "register"):
            findings.append(
                "contract: bad kind for %s: %r" % (entry["name"], kind))
            continue
        if kind == "swi" and "swi" not in entry:
            findings.append(
                "contract: swi service without SWI: %s" % entry["name"])
            continue
        if kind == "register" and "swi" in entry:
            findings.append(
                "contract: register service with SWI: %s" % entry["name"])
        expected[entry["name"]] = (
            kind, int(entry["swi"]) if kind == "swi" else None)

    actual: Dict[str, Tuple[str, Optional[int], str, str]] = {}
    for name, kind, swi_text, mask, planner in rows:
        if name in actual:
            findings.append("table: duplicate service: %s" % name)
        try:
            swi = parse_swi(swi_text)
        except ValueError:
            findings.append("table: bad SWI literal for %s: %r" % (name, swi_text))
            swi = None
        actual[name] = (kind, swi, mask, planner)

    for name in sorted(set(expected) - set(actual)):
        findings.append("table: missing service: %s" % name)
    for name in sorted(set(actual) - set(expected)):
        findings.append("table: extra service: %s" % name)
    for name in sorted(set(expected) & set(actual)):
        exp_kind, exp_swi = expected[name]
        act_kind, act_swi, _mask, _planner = actual[name]
        if exp_kind != act_kind:
            findings.append(
                "table: kind mismatch for %s: %s != %s"
                % (name, act_kind, exp_kind))
        if exp_kind == "swi" and act_swi != exp_swi:
            findings.append(
                "table: wrong SWI number for %s: %s != %s"
                % (name, act_swi, exp_swi))
        if exp_kind == "irq" and act_swi is not None:
            findings.append("table: irq row %s carries an SWI number" % name)
        if exp_kind == "register" and act_swi is not None:
            findings.append(
                "table: register row %s carries an SWI number" % name)

    for name, (_kind, _swi, mask, planner) in actual.items():
        expected_mask = "GBL_HLE_SERVICE_%s" % name.upper()
        if mask != expected_mask:
            findings.append(
                "table: %s mask token is %r, expected %s"
                % (name, mask, expected_mask))
        if name in MASK_BITS:
            shift = mask_shift(mask_text, name)
            if shift is None:
                findings.append(
                    "mask: GBL_HLE_SERVICE_%s definition is missing"
                    % name.upper())
            elif shift != MASK_BITS[name]:
                findings.append(
                    "mask: GBL_HLE_SERVICE_%s is bit %d, expected bit %d"
                    % (name.upper(), shift, MASK_BITS[name]))
        else:
            findings.append("mask: no pinned bit for service %s" % name)
        expected_planner = PLANNERS.get(name, NONE_PLANNER)
        if planner != expected_planner:
            findings.append(
                "table: %s planner tag is %r, expected %r"
                % (name, planner, expected_planner))

    findings.extend(check_register_services(contract_text, mask_text))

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


# HuffUnComp decodes under assumptions no cited source states. Dropping any
# record of them, or the qualified ceiling, is a finding.
HUFF_ASSUMPTION_IDS = (
    "huff-packing-order", "huff-bitstream-start", "strict-refusal-real-data",
)
HUFF_CEILING_PHRASE = "unconfirmed assumptions"


def check_huff_assumptions(contract_text: str) -> List[str]:
    """Every finding for the huffuncomp assumption record."""
    services = json.loads(contract_text)["services"]
    entry = next((item for item in services
                  if item.get("name") == "huffuncomp"), None)
    if entry is None:
        return ["huff: contract entry is missing"]
    findings: List[str] = []
    statuses = {item.get("id"): str(item.get("source_status", ""))
                for item in entry.get("assumptions", [])}
    for name in HUFF_ASSUMPTION_IDS:
        if not statuses.get(name, "").startswith("assumption"):
            findings.append("huff: assumption record missing: %s" % name)
    if HUFF_CEILING_PHRASE not in str(entry.get("evidence_ceiling", "")):
        findings.append("huff: evidence ceiling is not qualified")
    return findings


def parse_boot_constants(mask_text: str) -> Dict[str, int]:
    """Return the ``GBL_HLE_BOOT_*`` C constants keyed by macro name."""
    return {
        match.group(1): int(match.group(2), 0)
        for match in BOOT_DEF_RE.finditer(mask_text)
    }


def profile_int(value: object) -> int:
    if isinstance(value, bool):
        raise TypeError("boolean is not an integer value")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value.strip(), 0)
    raise TypeError("value is neither an integer nor a numeric string")


def check_boot_state_parity(mask_text: str,
                            profile_text: str) -> List[str]:
    """Every finding for the C boot-state constants vs the profile object."""
    findings: List[str] = []
    constants = parse_boot_constants(mask_text)
    for c_name in BOOT_FIELDS:
        if c_name not in constants:
            findings.append("boot: %s definition is missing" % c_name)

    try:
        profile = json.loads(profile_text)
        boot = profile["bios_boot_state"]
        if not isinstance(boot, dict):
            raise TypeError("bios_boot_state is not an object")
    except (ValueError, KeyError, TypeError) as exc:
        return findings + ["profile: cannot parse bios_boot_state: %s" % exc]

    for c_name, p_key in BOOT_FIELDS.items():
        if c_name not in constants:
            continue
        if p_key not in boot:
            findings.append(
                "profile: bios_boot_state.%s is missing" % p_key)
            continue
        try:
            p_value = profile_int(boot[p_key])
        except (ValueError, TypeError):
            findings.append(
                "profile: bios_boot_state.%s is not an integer" % p_key)
            continue
        if constants[c_name] != p_value:
            findings.append(
                "boot: %s is %s, profile bios_boot_state.%s is %s"
                % (c_name, format(constants[c_name], "#x"), p_key,
                   format(p_value, "#x")))

    for p_key in BOOT_ZERO_FIELDS:
        if p_key not in boot:
            findings.append(
                "profile: bios_boot_state.%s is missing" % p_key)
            continue
        try:
            p_value = profile_int(boot[p_key])
        except (ValueError, TypeError):
            findings.append(
                "profile: bios_boot_state.%s is not an integer" % p_key)
            continue
        if p_value != 0:
            findings.append(
                "profile: bios_boot_state.%s must be 0, got %s"
                % (p_key, format(p_value, "#x")))

    return findings


def check_machine_boot_state(machine_text: str) -> List[str]:
    """The machine boot-state clear must derive both offsets from the pinned
    ``GBL_HLE_BOOT_*`` constants, not hardcode the IWRAM tail indices."""
    findings: List[str] = []
    cleared = set(MACHINE_CLEAR_RE.findall(machine_text))
    for c_name in MACHINE_BOOT_CLEAR_FIELDS:
        if c_name not in cleared:
            findings.append(
                "machine: boot state does not clear %s from the constant"
                % c_name)
    if MACHINE_TAIL_LITERAL_RE.search(machine_text) is not None:
        findings.append(
            "machine: boot state hardcodes an IWRAM tail offset instead of "
            "the GBL_HLE_BOOT_* constant")
    return findings


class HleParityTests(unittest.TestCase):
    def test_real_table_matches_contract(self) -> None:
        self.assertEqual(
            check_parity(real(HEADER), real(CONTRACT), real(MASK_HEADER),
                         real(CPU_SOURCE)), [])

    def test_real_boot_state_matches_profile(self) -> None:
        self.assertEqual(
            check_boot_state_parity(real(MASK_HEADER), real(PROFILE)), [])

    def test_real_machine_boot_state_uses_constants(self) -> None:
        self.assertEqual(check_machine_boot_state(real(MACHINE_SOURCE)), [])

    def test_machine_boot_literal_offset_fails(self) -> None:
        machine = edit(
            real(MACHINE_SOURCE),
            "gbl_machine_clear_iwram_word(machine, "
            "GBL_HLE_BOOT_FLAG_WORD_ADDRESS);",
            "machine->iwram[0x7FF8] = 0u;")
        findings = check_machine_boot_state(machine)
        self.assertTrue(
            any("GBL_HLE_BOOT_FLAG_WORD_ADDRESS" in finding
                for finding in findings), findings)

    def test_machine_boot_hardcoded_tail_fails(self) -> None:
        machine = real(MACHINE_SOURCE) + "\n/* iwram[0x7FFC] */\n"
        findings = check_machine_boot_state(machine)
        self.assertTrue(
            any("hardcodes an IWRAM tail offset" in finding
                for finding in findings), findings)

    def test_boot_constant_drift_fails(self) -> None:
        mask = edit(real(MASK_HEADER), "UINT32_C(0x03007FA0)",
                    "UINT32_C(0x03007FA1)")
        findings = check_boot_state_parity(mask, real(PROFILE))
        self.assertTrue(any("GBL_HLE_BOOT_SP_IRQ is 0x3007fa1" in finding
                            for finding in findings), findings)

    def test_boot_profile_value_drift_fails(self) -> None:
        profile = edit(real(PROFILE), '"sp_usr": "0x03007F00"',
                       '"sp_usr": "0x03007F04"')
        findings = check_boot_state_parity(real(MASK_HEADER), profile)
        self.assertTrue(any("bios_boot_state.sp_usr" in finding
                            for finding in findings), findings)

    def test_boot_flag_word_nonzero_fails(self) -> None:
        profile = edit(real(PROFILE), '"flag_word_value": 0',
                       '"flag_word_value": 1')
        findings = check_boot_state_parity(real(MASK_HEADER), profile)
        self.assertTrue(any("flag_word_value must be 0" in finding
                            for finding in findings), findings)

    def test_boot_handler_pointer_nonzero_fails(self) -> None:
        profile = edit(real(PROFILE), '"handler_pointer_value": 0',
                       '"handler_pointer_value": 1')
        findings = check_boot_state_parity(real(MASK_HEADER), profile)
        self.assertTrue(any("handler_pointer_value must be 0" in finding
                            for finding in findings), findings)

    def test_boot_constant_missing_fails(self) -> None:
        mask = drop_line(real(MASK_HEADER), "#define GBL_HLE_BOOT_SP_SVC")
        findings = check_boot_state_parity(mask, real(PROFILE))
        self.assertTrue(any("GBL_HLE_BOOT_SP_SVC definition is missing" in finding
                            for finding in findings), findings)

    def test_missing_service_fails(self) -> None:
        table = drop_line(real(HEADER), "    X(cpuset")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("missing service: cpuset" in finding
                            for finding in findings), findings)

    def test_extra_service_fails(self) -> None:
        table = edit(real(HEADER),
                     "X(cpuset, swi, 11u, GBL_HLE_SERVICE_CPUSET, cpuset)",
                     "X(cpuset, swi, 11u, GBL_HLE_SERVICE_CPUSET, cpuset) \\\n"
                     "    X(fastset, swi, 12u, GBL_HLE_SERVICE_CPUSET, none)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("extra service: fastset" in finding
                            for finding in findings), findings)

    def test_wrong_kind_fails(self) -> None:
        table = edit(real(HEADER), "X(cpuset, swi, 11u", "X(cpuset, irq, 11u")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("kind mismatch for cpuset" in finding
                            for finding in findings), findings)

    def test_wrong_swi_number_fails(self) -> None:
        table = edit(real(HEADER), "11u", "12u")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("wrong SWI number for cpuset" in finding
                            for finding in findings), findings)

    def test_wrong_mask_token_fails(self) -> None:
        table = edit(real(HEADER), "GBL_HLE_SERVICE_CPUSET, cpuset)",
                     "GBL_HLE_SERVICE_OTHER, cpuset)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("cpuset mask token" in finding
                            for finding in findings), findings)

    def test_wrong_mask_bit_fails(self) -> None:
        mask = edit(real(MASK_HEADER), "UINT32_C(1) << 0)", "UINT32_C(1) << 1)")
        findings = check_parity(real(HEADER), real(CONTRACT), mask)
        self.assertTrue(any("expected bit 0" in finding
                            for finding in findings), findings)

    def test_cpufastset_mask_bit_fails(self) -> None:
        mask = edit(real(MASK_HEADER), "UINT32_C(1) << 1)", "UINT32_C(1) << 2)")
        findings = check_parity(real(HEADER), real(CONTRACT), mask)
        self.assertTrue(any("expected bit 1" in finding
                            for finding in findings), findings)

    def test_halt_mask_bit_fails(self) -> None:
        mask = edit(real(MASK_HEADER), "UINT32_C(1) << 2)", "UINT32_C(1) << 3)")
        findings = check_parity(real(HEADER), real(CONTRACT), mask)
        self.assertTrue(any("expected bit 2" in finding
                            for finding in findings), findings)

    def test_irq_mask_bit_fails(self) -> None:
        mask = edit(real(MASK_HEADER), "UINT32_C(1) << 5)", "UINT32_C(1) << 4)")
        findings = check_parity(real(HEADER), real(CONTRACT), mask)
        self.assertTrue(any("expected bit 5" in finding
                            for finding in findings), findings)

    def test_irq_row_with_swi_fails(self) -> None:
        table = edit(real(HEADER), "X(irq, irq, GBL_HLE_NO_SWI",
                     "X(irq, irq, 7u")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("irq row irq carries an SWI number" in finding
                            for finding in findings), findings)

    def test_irq_kind_drift_fails(self) -> None:
        table = edit(real(HEADER), "X(irq, irq,", "X(irq, swi,")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("kind mismatch for irq" in finding
                            for finding in findings), findings)

    def test_irq_planner_tag_fails(self) -> None:
        table = edit(real(HEADER), "GBL_HLE_SERVICE_IRQ, irq)",
                     "GBL_HLE_SERVICE_IRQ, none)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("irq planner tag" in finding
                            for finding in findings), findings)

    def test_halt_planner_tag_fails(self) -> None:
        table = edit(real(HEADER), "GBL_HLE_SERVICE_HALT, halt)",
                     "GBL_HLE_SERVICE_HALT, none)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("halt planner tag" in finding
                            for finding in findings), findings)

    def test_haltcnt_mask_bit_fails(self) -> None:
        mask = edit(real(MASK_HEADER), "UINT32_C(1) << 10)",
                    "UINT32_C(1) << 9)")
        findings = check_parity(real(HEADER), real(CONTRACT), mask)
        self.assertTrue(any("GBL_HLE_SERVICE_HALTCNT is bit 9, expected bit 10"
                            in finding for finding in findings), findings)

    def test_haltcnt_planner_tag_fails(self) -> None:
        table = edit(real(HEADER), "GBL_HLE_SERVICE_HALTCNT, halt)",
                     "GBL_HLE_SERVICE_HALTCNT, none)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("haltcnt planner tag" in finding
                            for finding in findings), findings)

    def test_haltcnt_register_address_fails(self) -> None:
        contract = edit(real(CONTRACT), '"address": "0x04000301"',
                        '"address": "0x04000300"')
        findings = check_parity(real(HEADER), contract, real(MASK_HEADER))
        self.assertTrue(any("haltcnt register address is 0x4000300, "
                            "expected 0x4000301" in finding
                            for finding in findings), findings)

    def test_haltcnt_stop_value_drift_fails(self) -> None:
        contract = edit(real(CONTRACT), '"stop_value": "0x80"',
                        '"stop_value": "0x81"')
        findings = check_parity(real(HEADER), contract, real(MASK_HEADER))
        self.assertTrue(any("haltcnt register.stop_value" in finding
                            for finding in findings), findings)

    def test_haltcnt_contract_kind_drift_fails(self) -> None:
        contract = edit(real(CONTRACT),
                        '"name": "haltcnt",\n      "kind": "register",',
                        '"name": "haltcnt",\n      "kind": "swi",')
        findings = check_parity(real(HEADER), contract, real(MASK_HEADER))
        self.assertTrue(any("swi service without SWI: haltcnt" in finding
                            for finding in findings), findings)

    def test_haltcnt_row_with_swi_fails(self) -> None:
        table = edit(real(HEADER), "X(haltcnt, register, GBL_HLE_NO_SWI",
                     "X(haltcnt, register, 6u")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("register row haltcnt carries an SWI number"
                            in finding for finding in findings), findings)

    def test_haltcnt_missing_register_object_fails(self) -> None:
        contract = edit(
            real(CONTRACT),
            '      "register": {\n'
            '        "address": "0x04000301",\n'
            '        "width": 1,\n'
            '        "halt_value": "0x00",\n'
            '        "stop_value": "0x80"\n'
            '      },\n',
            "")
        findings = check_parity(real(HEADER), contract, real(MASK_HEADER))
        self.assertTrue(any("haltcnt register object is missing" in finding
                            for finding in findings), findings)

    def test_intrwait_planner_tag_fails(self) -> None:
        table = edit(real(HEADER), "GBL_HLE_SERVICE_INTRWAIT, intrwait)",
                     "GBL_HLE_SERVICE_INTRWAIT, none)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("intrwait planner tag" in finding
                            for finding in findings), findings)

    def test_vblankintrwait_planner_tag_fails(self) -> None:
        table = edit(real(HEADER),
                     "GBL_HLE_SERVICE_VBLANKINTRWAIT, vblankintrwait)",
                     "GBL_HLE_SERVICE_VBLANKINTRWAIT, none)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("vblankintrwait planner tag" in finding
                            for finding in findings), findings)

    def test_wrong_planner_fails(self) -> None:
        table = edit(real(HEADER),
                     "GBL_HLE_SERVICE_CPUFASTSET, cpufastset)",
                     "GBL_HLE_SERVICE_CPUFASTSET, cpuset)")
        findings = check_parity(table, real(CONTRACT), real(MASK_HEADER))
        self.assertTrue(any("cpufastset planner tag" in finding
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


class HuffAssumptionTests(unittest.TestCase):
    def test_real_record_passes(self) -> None:
        self.assertEqual(check_huff_assumptions(real(CONTRACT)), [])

    def test_each_dropped_assumption_fails(self) -> None:
        for name in HUFF_ASSUMPTION_IDS:
            with self.subTest(name=name):
                data = json.loads(real(CONTRACT))
                for entry in data["services"]:
                    if entry["name"] == "huffuncomp":
                        entry["assumptions"] = [
                            item for item in entry["assumptions"]
                            if item["id"] != name]
                self.assertEqual(
                    check_huff_assumptions(json.dumps(data)),
                    ["huff: assumption record missing: %s" % name])

    def test_dropped_ceiling_phrase_fails(self) -> None:
        contract = edit(real(CONTRACT), ", which are unconfirmed assumptions",
                        "")
        self.assertEqual(check_huff_assumptions(contract),
                         ["huff: evidence ceiling is not qualified"])


if __name__ == "__main__":
    unittest.main()
