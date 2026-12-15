"""Hermetic gate for the Phase 59 HLE authorization record.

``contracts/hle-authorization.json`` is the public, tracked projection of the
owner-authorized HLE batch. This module compares it to the closed service
registry in ``src/hle_services.h``, the mask macros in
``include/gamebloke/gamebloke.h``, the live ``profiles/agb-hle.json`` provider,
and the named-stop vocabulary in ``src/stop_names.h`` and ``src/cpu.c``. Any
service beyond the authorized set, any set drift, any mask collision, and any
lost named stop fails closed.

The private planning record is read only when the caller supplies
``planning_text``; the public tests pass ``None`` so CI reads no private content.

No build tree, Docker, host runner, network, or private evidence is needed.
"""

from __future__ import annotations

import json
import re
from typing import Dict, List, Optional, Set

AUTH_SCHEMA = "gamebloke.hle-authorization/1"
EXTENSION_DATE = "2026-12-10"
EXTENSION_RECORD = (
    "workstreams/bios-less-service-path/milestones/v16.0-G4-EXTENSION.md")
V17_AUTHORITY = "g4_extension_v17"
V17_DATE = "2026-12-14"
V17_RECORD = (
    "workstreams/bios-less-service-path/milestones/v17.0-G4-EXTENSION.md")
# (name, record spelling, SWI number), in record order.
BATCH_V17 = (
    ("rluncompvram", "RLUnCompVram", 21),
    ("rluncompwram", "RLUnCompWram", 20),
    ("lz77uncompwram", "LZ77UnCompWram", 17),
    ("huffuncomp", "HuffUnComp", 19),
)
AUTHORITY_KEYS = ("v14_scope", "v15_scope", "g4_extension", V17_AUTHORITY)
BATCH_NAMES = ["lz77uncompvram", "div", "registerramreset", "haltcnt", "sqrt"]
RECORD_NAMES = {
    "lz77uncompvram": "LZ77UnCompVram",
    "div": "Div",
    "registerramreset": "RegisterRamReset",
    "haltcnt": "HALTCNT",
    "sqrt": "Sqrt",
}
TERMS = (
    "original-specification-based-hle-only",
    "no-bios-bytes",
    "owned-synthetic-fixtures-only",
    "no-nintendo-bios-equivalence",
    "no-compatibility-accuracy-playability-realtime-or-presentation-claim",
    "agb-v16-and-mask-0-unchanged",
)
EVIDENCE_CEILING = (
    "authorization bookkeeping only; no behavior, compatibility, accuracy, "
    "playability, real-time, or presentation claim")
PLANNING_DATE = "2026-12-10"
PLANNING_PHRASES = ("No BIOS bytes", "No Nintendo BIOS equivalence")
NAMED_STOPS = (
    ("unsupported-hle-swi", "GBL_CPU_STOP_UNSUPPORTED_HLE_SWI"),
    ("hle-service-not-implemented",
     "GBL_CPU_STOP_HLE_SERVICE_NOT_IMPLEMENTED"),
)

TABLE_RE = re.compile(
    r"#define\s+GBL_HLE_SERVICE_TABLE\(X\)(.*?)(?=\n#|\Z)", re.DOTALL)
ROW_RE = re.compile(
    r"X\(\s*([A-Za-z0-9_]+)\s*,\s*([A-Za-z0-9_]+)\s*,\s*([^,()]+?)\s*,"
    r"\s*([^,()]+?)\s*,\s*([A-Za-z0-9_]+)\s*\)")
MASK_RE = re.compile(
    r"#define\s+GBL_HLE_SERVICE_([A-Z0-9_]+)\s+"
    r"UINT32_C\(\s*1[uU]?\s*<<\s*(\d+)[uU]?\s*\)")


def _no_duplicate_pairs(pairs):
    """``object_pairs_hook`` that refuses duplicate JSON object keys."""
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key: %s" % key)
        result[key] = value
    return result


def loads_strict(text: str):
    """Parse JSON while refusing duplicate object keys."""
    return json.loads(text, object_pairs_hook=_no_duplicate_pairs)


def parse_registry(text: str) -> List[str]:
    """Return the registry service names in table order."""
    found = TABLE_RE.search(text)
    if found is None:
        return []
    body = found.group(1).replace("\\\n", "\n")
    names: List[str] = []
    for raw in body.split("\n"):
        line = raw.strip()
        if not line.startswith("X("):
            continue
        row = ROW_RE.fullmatch(line)
        if row is not None:
            names.append(row.group(1))
    return names


def parse_mask_bits(text: str) -> Dict[str, int]:
    """Return ``GBL_HLE_SERVICE_<NAME>`` macro suffixes mapped to shift bits."""
    return {
        match.group(1): int(match.group(2))
        for match in MASK_RE.finditer(text)
    }


def _check_contract(contract_text: str):
    """Return (findings, contract service names)."""
    try:
        contract = loads_strict(contract_text)
        services = contract["services"]
        names = [
            entry["name"] for entry in services
            if isinstance(entry, dict) and "name" in entry
        ]
        if not names:
            raise ValueError("no services")
    except (ValueError, KeyError, TypeError, AttributeError):
        return ["contract: cannot parse"], []
    return [], names


def _check_authorization(auth_text: str):
    """Return (findings, authorization dict or None)."""
    try:
        auth = loads_strict(auth_text)
    except (ValueError, TypeError):
        return ["authorization: cannot parse"], None
    if not isinstance(auth, dict):
        return ["authorization: cannot parse"], None
    findings: List[str] = []
    if auth.get("schema") != AUTH_SCHEMA:
        findings.append("authorization: bad schema")
    if auth.get("evidence_ceiling") != EVIDENCE_CEILING:
        findings.append("authorization: bad evidence ceiling")
    return findings, auth


def _check_v17(auth: dict, contract_text: Optional[str]) -> List[str]:
    """Findings for the v17 G4 extension: exactly four name and SWI pairs."""
    findings: List[str] = []

    record = auth.get("authority")
    record = record.get(V17_AUTHORITY) if isinstance(record, dict) else None
    if not isinstance(record, dict):
        record = {}
    for key, expected in (("date", V17_DATE), ("record", V17_RECORD)):
        if record.get(key) != expected:
            findings.append("extension v17: %s is %s, expected %s"
                            % (key, record.get(key), expected))

    batch = auth.get("batch_v17")
    entries = [
        entry for entry in (batch if isinstance(batch, list) else [])
        if isinstance(entry, dict)
    ]
    expected_names = [row[0] for row in BATCH_V17]
    names = [entry.get("name") for entry in entries]
    for name in expected_names:
        if name not in names:
            findings.append("batch_v17: missing %s" % name)
    for name in names:
        if name not in expected_names:
            findings.append("batch_v17: unexpected %s" % name)
    if batch != [
            {"name": name, "record_name": record_name, "swi": swi}
            for name, record_name, swi in BATCH_V17]:
        findings.append("batch_v17: list does not equal the record")
    for name, record_name, swi in BATCH_V17:
        for entry in entries:
            if entry.get("name") != name:
                continue
            if entry.get("record_name") != record_name:
                findings.append(
                    "batch_v17: record spelling mismatch: %s" % name)
            if entry.get("swi") != swi:
                findings.append("batch_v17: swi of %s is %s, expected %s"
                                % (name, entry.get("swi"), swi))

    if contract_text is not None:
        services = loads_strict(contract_text)["services"]
        for name, _, swi in BATCH_V17:
            for service in services:
                if (isinstance(service, dict) and service.get("name") == name
                        and service.get("swi") != swi):
                    findings.append(
                        "batch_v17: contract swi of %s is %s, expected %s"
                        % (name, service.get("swi"), swi))

    authorized = auth.get("authorized")
    authorized_names = [
        entry.get("name")
        for entry in (authorized if isinstance(authorized, list) else [])
        if isinstance(entry, dict)
    ]
    for name in expected_names:
        if name not in authorized_names:
            findings.append("batch_v17: %s is not authorized" % name)
    for entry in (authorized if isinstance(authorized, list) else []):
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        authority = entry.get("authority")
        if authority == V17_AUTHORITY and name not in expected_names:
            findings.append("batch_v17: unlisted authorization: %s" % name)
        if name in expected_names and authority != V17_AUTHORITY:
            findings.append("batch_v17: %s authorized under %s"
                            % (name, authority))
    return findings


def _check_v17_record(text: str) -> List[str]:
    """Cross-check the private v17 record; its lines wrap, so collapse space."""
    flat = " ".join(text.split())
    if not flat:
        return ["planning v17: record cannot be read"]
    findings: List[str] = []
    if V17_DATE not in flat:
        findings.append("planning v17: date missing")
    for _, record_name, swi in BATCH_V17:
        pair = "`%s` (SWI 0x%02X)" % (record_name, swi)
        if pair not in flat:
            findings.append("planning v17: batch pair missing: %s" % pair)
    for phrase in PLANNING_PHRASES:
        if phrase not in flat:
            findings.append("planning v17: phrase missing: %s" % phrase)
    return findings


def check_authorization(contract_text: str, auth_text: str,
                        registry_text: str, mask_text: str,
                        profile_text: str, stop_names_text: str,
                        cpu_text: str, planning_text: Optional[str] = None,
                        planning_path: Optional[str] = None,
                        planning_v17_text: Optional[str] = None) -> List[str]:
    """Every finding for the authorization set; empty means the gate passes.

    ``planning_text`` and ``planning_v17_text`` are the private G4 extension
    records. When ``None`` their checks are skipped, so CI never reads private
    content.
    ``planning_path`` is accepted for diagnostics and never required.
    """
    findings: List[str] = []

    contract_findings, contract_names = _check_contract(contract_text)
    findings.extend(contract_findings)
    contract_ok = not contract_findings

    registry_names = parse_registry(registry_text)
    registry_ok = bool(registry_names)
    if not registry_ok:
        findings.append("registry: cannot parse")

    if contract_ok and registry_ok and set(contract_names) != set(registry_names):
        findings.append("contract: service set does not match registry")

    auth_findings, auth = _check_authorization(auth_text)
    findings.extend(auth_findings)

    authority: Dict[str, object] = {}
    authorized: List[object] = []
    batch: List[object] = []
    terms: List[object] = []
    if auth is not None:
        raw_authority = auth.get("authority")
        if isinstance(raw_authority, dict):
            authority = raw_authority
        for key in authority:
            if key not in AUTHORITY_KEYS:
                findings.append("authority: unknown authority key: %s" % key)
        raw_authorized = auth.get("authorized")
        if isinstance(raw_authorized, list):
            authorized = raw_authorized
        raw_batch = auth.get("batch")
        if isinstance(raw_batch, list):
            batch = raw_batch
        raw_terms = auth.get("terms")
        if isinstance(raw_terms, list):
            terms = raw_terms

        authorized_names = [
            entry.get("name") for entry in authorized
            if isinstance(entry, dict)
        ]
        for entry in authorized:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            value = entry.get("authority")
            if value not in authority:
                findings.append(
                    "authority: unknown authority for %s: %s" % (name, value))

        if registry_ok:
            for name in authorized_names:
                if name not in registry_names:
                    findings.append(
                        "authorization: unregistered service: %s" % name)
            for name in registry_names:
                if name not in authorized_names:
                    findings.append(
                        "registry: unauthorized service: %s" % name)

        batch_names = [
            entry.get("name") for entry in batch
            if isinstance(entry, dict)
        ]
        seen: Set[str] = set()
        for name in batch_names:
            if name in seen:
                findings.append("batch: duplicate %s" % name)
            seen.add(name)
        for name in BATCH_NAMES:
            if name not in seen:
                findings.append("batch: missing %s" % name)
        for name in seen:
            if name not in BATCH_NAMES:
                findings.append("batch: unexpected %s" % name)
        if batch_names != BATCH_NAMES:
            findings.append("batch: order mismatch")
        for entry in batch:
            if not isinstance(entry, dict):
                continue
            name = entry.get("name")
            if name in RECORD_NAMES and entry.get("record_name") != RECORD_NAMES[name]:
                findings.append("batch: record spelling mismatch: %s" % name)

        # The authorized entries attributed to the G4 extension are exactly the
        # batch names; no other service may hide behind the extension.
        g4_names = [
            entry.get("name") for entry in authorized
            if isinstance(entry, dict) and entry.get("authority") == "g4_extension"
        ]
        for name in BATCH_NAMES:
            if name not in g4_names:
                findings.append("batch: missing %s" % name)
        for name in g4_names:
            if name not in BATCH_NAMES:
                findings.append("batch: unexpected %s" % name)

        g4 = authority.get("g4_extension")
        if not isinstance(g4, dict):
            g4 = {}
        if g4.get("date") != EXTENSION_DATE:
            findings.append(
                "extension: date is %s, expected %s"
                % (g4.get("date"), EXTENSION_DATE))
        if g4.get("record") != EXTENSION_RECORD:
            findings.append(
                "extension: record is %s, expected %s"
                % (g4.get("record"), EXTENSION_RECORD))

        term_set = set(terms)
        for term in TERMS:
            if term not in term_set:
                findings.append("terms: missing %s" % term)
        for term in term_set:
            if term not in TERMS:
                findings.append("terms: unexpected %s" % term)

    if auth is not None:
        findings.extend(
            _check_v17(auth, contract_text if contract_ok else None))

    # Mask bits: every registry service has a unique bit in 0-31.
    if registry_ok:
        mask_bits = parse_mask_bits(mask_text)
        bit_owner: Dict[int, str] = {}
        for name in registry_names:
            macro = name.upper()
            if macro not in mask_bits:
                findings.append("mask: GBL_HLE_SERVICE_%s missing" % macro)
                continue
            bit = mask_bits[macro]
            if bit < 0 or bit > 31:
                findings.append("mask: bit %d out of range" % bit)
                continue
            if bit in bit_owner:
                findings.append("mask: duplicate bit %d" % bit)
            else:
                bit_owner[bit] = name

    # The live profile provider and service list equal the registry set.
    if registry_ok:
        try:
            profile = loads_strict(profile_text)
            provider = profile["bios_provider"]
            if isinstance(provider, str) and provider.startswith("hle:"):
                provider_names = provider[len("hle:"):].split(",")
            else:
                provider_names = []
            service_names = list(profile["hle"]["services"])
        except (ValueError, KeyError, TypeError):
            findings.append("profile: cannot parse")
        else:
            if set(provider_names) != set(registry_names):
                findings.append(
                    "profile: provider names do not match registry")
            if set(service_names) != set(registry_names):
                findings.append(
                    "profile: hle.services names do not match registry")

    # The named refusal vocabulary exists and is assigned.
    for name, reason in NAMED_STOPS:
        if '"%s"' % name not in stop_names_text:
            findings.append("refusal: named stop missing: %s" % name)
        if re.search(r"hle_stop_reason\s*=\s*%s\b" % reason, cpu_text) is None:
            findings.append("refusal: stop reason not assigned: %s" % reason)

    # Private planning cross-check: skipped unless the caller supplies the text.
    if planning_text is not None:
        if not planning_text.strip():
            findings.append("planning: record cannot be read")
        else:
            if PLANNING_DATE not in planning_text:
                findings.append("planning: date missing")
            for entry in batch:
                if not isinstance(entry, dict):
                    continue
                record_name = entry.get("record_name")
                if record_name and record_name not in planning_text:
                    findings.append(
                        "planning: batch name missing: %s" % record_name)
            for phrase in PLANNING_PHRASES:
                if phrase not in planning_text:
                    findings.append("planning: phrase missing: %s" % phrase)

    if planning_v17_text is not None:
        findings.extend(_check_v17_record(planning_v17_text))

    return findings
