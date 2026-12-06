#!/usr/bin/env python3
"""Stop-attribution helper for Phase 44 (one commercial title, BIOS-none agb).

It turns one gamebloke-run result (stdout JSON plus an optional JSON Lines trace) into
a private-free observation object that keeps loader admission, guest stop, valid-frame
status, the first exception and a backup-region access scan separate. It prints symbols,
numbers and addresses only, never a fetched ROM word or a trace value field. The owner
run is local-only; validation of this module is hermetic and needs no private input.
Phase 35 and Phase 43 helpers are imported, never copied.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

sys.path.insert(0, str(Path(__file__).resolve().parent))

from phase35_benchmark import (  # noqa: E402
    BenchError, read_regular, sha_bytes, strict_json_bytes,
)
from phase43_profile import (  # noqa: E402,F401
    CREDENTIAL_ASSIGN, CREDENTIAL_PATTERN, EMAIL_ALLOWED, EMAIL_PATTERN, HOME_PATTERN,
)

TRACE_SCHEMA = "gamebloke.phase44-trace/1"
OPTIONS_SCHEMA = "gamebloke.phase44-options/1"
PRIVATE_ROOT = "private/phase44-golden-sun"
PROFILE_TEXT = "agb direct-start bios-none rom-only"
PROFILE_VERSION = 16
MAX_TRACE_RECORDS = 65536
STDOUT_LIMIT = 8 * 1024 * 1024
TRACE_LIMIT = 64 * 1024 * 1024
CATEGORY_BUS = 2
CATEGORY_EXCEPTION = 4
CATEGORY_DMA = 8
EXCEPTION_SWI = 3
SRAM_FLASH_BASE = 0x0E000000
SRAM_FLASH_END = 0x0FFFFFFF
RUNNER_STATUSES = ("PASS", "GUEST_FAIL", "GUEST_STOP", "HARNESS_FAIL", "TIMEOUT", "CANCELLED",
                   "MISSING", "SKIPPED", "REFUSED")
EEPROM_WINDOW = (0x0D000000, 0x0DFFFFFF)
TRACE_FULL = "trace-output-full"
CONTROL_KINDS = ("arm-swi", "thumb-swi")
CONTROL_ROM_SIZE = 512
PRIVATE_DEPENDENT_COMMANDS = frozenset()
PRIVATE_FREE_COMMANDS = frozenset({"observe", "write-control-roms", "render-record",
                                   "synthetic-observation", "validate-record",
                                   "render-options", "validate-options",
                                   "check-no-code-change", "needs-driver",
                                   "check-observation"})

OBSERVATION_SCHEMA = "gamebloke.phase44-observation/1"
CONTROL_IDS = (
    "inspect-config", "mount-write-denied", "sibling-sav-denied", "sibling-srm-denied",
    "rootfs-write-denied", "tmp-write-denied", "network-denied", "shm-absent",
    "scratch-writable", "decoy-readable", "parity-arm-swi", "parity-thumb-swi")
CONTROL_EXPECT = {
    "inspect-config": "ok", "mount-write-denied": "denied", "sibling-sav-denied": "denied",
    "sibling-srm-denied": "denied", "rootfs-write-denied": "denied",
    "tmp-write-denied": "denied", "network-denied": "denied", "shm-absent": "denied",
    "scratch-writable": "ok", "decoy-readable": "ok", "parity-arm-swi": "ok",
    "parity-thumb-swi": "ok"}
CONTROL_REASON = {
    "inspect-config": "inspect-mismatch", "mount-write-denied": "control-failed",
    "sibling-sav-denied": "control-failed", "sibling-srm-denied": "control-failed",
    "rootfs-write-denied": "control-failed", "tmp-write-denied": "control-failed",
    "network-denied": "control-failed", "shm-absent": "control-failed",
    "scratch-writable": "control-failed", "decoy-readable": "rom-unreadable-in-container",
    "parity-arm-swi": "parity-failed", "parity-thumb-swi": "parity-failed"}
BLOCKED_REASONS = (
    "docker-unavailable", "base-image-unavailable", "image-build-failed", "control-failed",
    "inspect-mismatch", "parity-failed", "rom-unreadable-in-container", "rom-missing")
NO_BUILD_REASONS = ("docker-unavailable", "base-image-unavailable", "image-build-failed")
HEADER_KEYS = (
    "schema", "outcome", "blocked_reason", "build_commit", "base_image_digest",
    "task_image_id", "binary_sha256", "toolchain", "container_user", "profile",
    "profile_version", "rom_sha256", "loader_admission", "stop_reason", "termination",
    "cycles", "instructions", "first_stop_kind", "swi_isa", "swi_opcode", "swi_comment",
    "stop_pc", "frame_state", "frame_reason", "presentation", "presentation_reason",
    "owner_observation", "backup_region_access", "backup_scope", "attempts", "controls",
    "cleanup", "claim")
IDENTITY_KEYS = ("build_commit", "base_image_digest", "task_image_id", "binary_sha256",
                 "toolchain", "container_user", "profile", "profile_version")
OBSERVATION_KEYS = (
    "loader_admission", "stop_reason", "termination", "cycles", "instructions",
    "first_stop_kind", "swi_isa", "swi_opcode", "swi_comment", "stop_pc", "frame_state",
    "frame_reason", "backup_region_access", "backup_scope")
ATTEMPT_ROLES = ("baseline", "exception", "bus-dma-exception", "driver")
ATTEMPT_TOOLS = ("runner", "runner", "runner", "driver")
PRESENTATION_REASON = "headless run, no frontend"
OWNER_OBSERVATION = "owner-reported black screen, not a measurement"
CLAIM = (
    "this run only, one local file named in the owner authorization, profile agb "
    "direct-start BIOS none rom-only, one Linux container build; the stop and trace say "
    "where the Gamebloke core stopped and make no compatibility, accuracy, playability or "
    "presentation claim")
LIMITATIONS = (
    "A stop under the BIOS-none profile names where the core stopped. It does not establish "
    "that the game needs a BIOS service, compatibility, accuracy or what a frontend would "
    "show.",
    "Save-device access is reported only as none observed up to the first stop or trace "
    "record N. It never establishes that the game lacks a save device. SRAM and Flash appear "
    "only as unmapped bus accesses and EEPROM only as a candidate address range.",
    "Valid-frame status is the Gamebloke capture contract (phase10.frame) and is not "
    "presentation.",
    "The container build is Linux and differs from earlier host builds. Parity on synthetic "
    "ARM and Thumb SWI ROMs is a control, not proof of equivalence.",
    "Save denial is a container configuration proven by decoy controls before the file was "
    "mounted, with a memory-only scratch filesystem accepted by the owner on 2026-12-06.")
SECTIONS = ("Observations", "Controls", "Attempts", "Limitations")
OBSERVATION_COLUMNS = ("observation", "result", "detail")
CONTROL_COLUMNS = ("control", "expect", "observed", "result")
ATTEMPT_COLUMNS = ("attempt", "tool", "role", "status", "reason", "cycles", "instructions",
                   "trace_count", "trace_complete", "stdout_sha256", "trace_sha256")

DECIMAL = re.compile(r"^(0|[1-9][0-9]{0,19})$")
HEX_TEXT = re.compile(r"^0x[0-9A-Fa-f]{1,8}$")
SHA256_TEXT = re.compile(r"^[0-9a-f]{64}$")


class TraceError(BenchError):
    """Stable-code refusal carrying the process exit status."""

    exit_code = 2


def refuse(code: str, detail: str) -> TraceError:
    return TraceError(code, detail)


def malformed(detail: str) -> TraceError:
    return refuse("runner-json-malformed", detail)


def _num(value: Any) -> int:
    """Integer from an int or a 0x hex text (record fields are one or the other)."""
    if isinstance(value, bool):
        raise refuse("trace-malformed", "boolean where a number is required")
    if isinstance(value, int):
        return value
    if isinstance(value, str) and HEX_TEXT.match(value):
        return int(value, 16)
    raise refuse("trace-malformed", "field is not a number or hex text")


def control_rom_bytes(kind: str) -> bytes:
    """Exact synthetic control image bytes for kind arm-swi or thumb-swi."""
    image = bytearray(CONTROL_ROM_SIZE)
    if kind == "arm-swi":
        image[0:4] = (0xEF0B0000).to_bytes(4, "little")
    elif kind == "thumb-swi":
        image[0:4] = (0xE28F0001).to_bytes(4, "little")
        image[4:8] = (0xE12FFF10).to_bytes(4, "little")
        image[8:10] = (0xDF0B).to_bytes(2, "little")
    else:
        raise refuse("unknown-control-rom", "kind must be one of " + ", ".join(CONTROL_KINDS))
    return bytes(image)


def write_control_roms(out_dir: Path) -> List[Path]:
    """Write arm-swi.gba and thumb-swi.gba with exclusive create and mode 0600."""
    written: List[Path] = []
    for kind in CONTROL_KINDS:
        path = out_dir / (kind + ".gba")
        try:
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except OSError as exc:
            raise refuse("control-rom-write-failed", "%s: %s" % (path.name, exc.strerror))
        with os.fdopen(fd, "wb") as stream:
            stream.write(control_rom_bytes(kind))
        written.append(path)
    return written


def _require(mapping: Any, key: str, label: str) -> Any:
    if not isinstance(mapping, dict) or key not in mapping:
        raise malformed("missing %s.%s" % (label, key))
    return mapping[key]


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        raise malformed(label + " must be a non-empty string")
    return value


def _decimal(value: Any, label: str) -> int:
    if not isinstance(value, str) or DECIMAL.match(value) is None:
        raise malformed(label + " must be a decimal string")
    return int(value)


def _bool(value: Any, label: str) -> bool:
    if not isinstance(value, bool):
        raise malformed(label + " must be a boolean")
    return value


def parse_run_json(raw: bytes) -> Dict[str, Any]:
    """Strictly parse one gamebloke-run result into a flat attempt dict."""
    doc = strict_json_bytes(raw, STDOUT_LIMIT, "runner stdout")
    if not isinstance(doc, dict):
        raise malformed("top level must be an object")
    status = _text(_require(doc, "status", "result"), "status")
    reason = _text(_require(doc, "reason", "result"), "reason")
    termination = _text(_require(doc, "termination", "result"), "termination")
    refusal = _require(doc, "refusal", "result")
    if refusal is None:
        refusal_code = None
    else:
        refusal_code = _text(_require(refusal, "code", "refusal"), "refusal.code")
    fixture = _require(doc, "fixture", "result")
    ran = _bool(_require(fixture, "ran", "fixture"), "fixture.ran")
    claim = _require(doc, "claim", "result")
    machine = _text(_require(claim, "machine", "claim"), "claim.machine")
    boot = _text(_require(claim, "boot", "claim"), "claim.boot")
    bios_provider = _text(_require(claim, "bios_provider", "claim"), "claim.bios_provider")
    cart = _require(claim, "cart", "claim")
    cart_kind = _text(_require(cart, "kind", "claim.cart"), "claim.cart.kind")
    sha = _require(cart, "rom_sha256", "claim.cart")
    if sha is not None and (not isinstance(sha, str) or SHA256_TEXT.match(sha) is None):
        raise malformed("claim.cart.rom_sha256 must be null or 64 lowercase hex")
    clock = _require(doc, "time", "result")
    cycles = _decimal(_require(clock, "cycles", "time"), "time.cycles")
    instructions = _decimal(_require(clock, "instructions", "time"), "time.instructions")
    phase10 = _require(doc, "phase10", "result")
    version = _require(phase10, "profile_version", "phase10")
    if isinstance(version, bool) or not isinstance(version, int):
        raise malformed("phase10.profile_version must be an integer")
    frame = _require(phase10, "frame", "phase10")
    if frame is None:
        if ran:
            raise malformed("phase10.frame is null although fixture.ran is true")
        frame_state = None
        frame_reason = None
    else:
        frame_state = _text(_require(frame, "state", "phase10.frame"), "frame.state")
        frame_reason = _text(_require(frame, "reason", "phase10.frame"), "frame.reason")
    trace_raw = _require(doc, "trace", "result")
    if trace_raw is None:
        trace = None
    else:
        trace = {
            "mask": _decimal(_require(trace_raw, "mask", "trace"), "trace.mask"),
            "count": _decimal(_require(trace_raw, "count", "trace"), "trace.count"),
            "capacity": _decimal(_require(trace_raw, "capacity", "trace"), "trace.capacity"),
            "complete": _bool(_require(trace_raw, "complete", "trace"), "trace.complete"),
            "emitted": _bool(_require(trace_raw, "emitted", "trace"), "trace.emitted"),
        }
    return {
        "status": status, "reason": reason, "termination": termination,
        "refusal_code": refusal_code, "ran": ran, "cycles": cycles,
        "instructions": instructions, "rom_sha256": sha, "machine": machine,
        "boot": boot, "bios_provider": bios_provider, "cart_kind": cart_kind,
        "profile_version": version, "frame_state": frame_state,
        "frame_reason": frame_reason, "trace": trace,
    }


def open_failure(attempt: Dict[str, Any]) -> bool:
    """True when the ROM was never opened for admission (no run and no refusal)."""
    return (not attempt["ran"]) and attempt["refusal_code"] is None


def open_failure_reason(attempt: Dict[str, Any]) -> Optional[str]:
    """Map an open failure to rom-missing or rom-unreadable-in-container, else None."""
    if not open_failure(attempt):
        return None
    return {"rom-file-not-found": "rom-missing",
            "rom-open-failed": "rom-unreadable-in-container"}.get(attempt["reason"])


def parse_trace_lines(raw: bytes, expected_count: Optional[int]) -> List[Dict[str, Any]]:
    """Strict JSON Lines trace parse keeping only non-value fields of each record."""
    if len(raw) > TRACE_LIMIT:
        raise refuse("trace-malformed", "trace exceeds the size cap")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise refuse("trace-malformed", "trace is not UTF-8")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    if len(lines) > MAX_TRACE_RECORDS:
        raise refuse("trace-malformed", "more than %d records" % MAX_TRACE_RECORDS)
    records: List[Dict[str, Any]] = []
    for index, line in enumerate(lines):
        try:
            item = strict_json_bytes(line.encode("utf-8"), TRACE_LIMIT, "trace line")
        except BenchError as exc:
            raise refuse("trace-malformed", "line %d: %s" % (index, exc.code))
        if not isinstance(item, dict):
            raise refuse("trace-malformed", "line %d is not an object" % index)
        for key in ("sequence", "category", "instruction_address", "opcode", "address",
                    "exception_kind"):
            if key not in item:
                raise refuse("trace-malformed", "line %d lacks %s" % (index, key))
        sequence = item["sequence"]
        if isinstance(sequence, str) and DECIMAL.match(sequence):
            sequence = int(sequence)
        if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence != index:
            raise refuse("trace-malformed", "line %d sequence is not %d" % (index, index))
        category = item["category"]
        kind = item["exception_kind"]
        if (isinstance(category, bool) or not isinstance(category, int)
                or isinstance(kind, bool) or not isinstance(kind, int)):
            raise refuse("trace-malformed", "line %d category or kind is not an integer" % index)
        record: Dict[str, Any] = {
            "sequence": sequence, "category": category, "exception_kind": kind,
            "instruction_address": _num(item["instruction_address"]),
            "opcode": _num(item["opcode"]), "address": _num(item["address"]),
            "dma": None,
        }
        dma = item.get("dma")
        if dma is not None:
            if not isinstance(dma, dict) or "source_address" not in dma \
                    or "destination_address" not in dma:
                raise refuse("trace-malformed", "line %d dma object is incomplete" % index)
            record["dma"] = {"source_address": _num(dma["source_address"]),
                             "destination_address": _num(dma["destination_address"])}
        records.append(record)
    if expected_count is not None and len(records) != expected_count:
        raise refuse("trace-count-mismatch",
                     "%d records for a declared count of %d" % (len(records), expected_count))
    return records


def decode_swi(record: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """Decode an SWI exception record; None for any other record.

    Thumb when the opcode fits in 16 bits (comment is the low byte), else ARM (comment is
    the low 24 bits). The conventional ARM BIOS service index is bits 23:16 of the comment
    but it is not asserted and no BIOS service is named.
    """
    if record.get("category") != CATEGORY_EXCEPTION or record.get("exception_kind") != EXCEPTION_SWI:
        return None
    opcode = _num(record["opcode"])
    if opcode <= 0xFFFF:
        isa, comment = "thumb", "0x%02x" % (opcode & 0xFF)
    else:
        isa, comment = "arm", "0x%06x" % (opcode & 0xFFFFFF)
    return {"kind": "swi", "isa": isa, "comment": comment,
            "opcode": "0x%08x" % opcode,
            "pc": "0x%08x" % _num(record["instruction_address"])}


def first_exception(records: Sequence[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """First exception record: decoded SWI, else kind other; None when there is none."""
    for record in records:
        if record.get("category") != CATEGORY_EXCEPTION:
            continue
        swi = decode_swi(record)
        if swi is not None:
            return swi
        return {"kind": "other", "exception_kind": record["exception_kind"],
                "opcode": "0x%08x" % _num(record["opcode"]),
                "pc": "0x%08x" % _num(record["instruction_address"])}
    return None


def scan_backup(records: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Count backup-region accesses by address; first addresses only, never a value."""
    sram = 0
    eeprom = 0
    first_sram: Optional[str] = None
    first_eeprom: Optional[str] = None

    def classify(address: int) -> None:
        nonlocal sram, eeprom, first_sram, first_eeprom
        if SRAM_FLASH_BASE <= address <= SRAM_FLASH_END:
            sram += 1
            if first_sram is None:
                first_sram = "0x%08x" % address
        elif EEPROM_WINDOW[0] <= address <= EEPROM_WINDOW[1]:
            eeprom += 1
            if first_eeprom is None:
                first_eeprom = "0x%08x" % address

    for record in records:
        category = record.get("category")
        if category == CATEGORY_BUS:
            classify(_num(record["address"]))
        elif category == CATEGORY_DMA:
            dma = record.get("dma")
            if isinstance(dma, dict):
                classify(_num(dma["source_address"]))
                classify(_num(dma["destination_address"]))
    return {"records_scanned": len(records), "sram_flash": sram,
            "eeprom_candidate": eeprom, "first_sram_flash": first_sram,
            "first_eeprom_candidate": first_eeprom}


def observe_attempt(stdout_bytes: bytes, trace_bytes: Optional[bytes]) -> Dict[str, Any]:
    """Separated observation: attempt, trace summary, first exception and backup scan."""
    attempt = parse_run_json(stdout_bytes)
    if trace_bytes is None:
        return {"attempt": attempt, "trace": None, "exception": None, "backup": None}
    declared = attempt["trace"]
    records = parse_trace_lines(trace_bytes, None if declared is None else declared["count"])
    complete = bool(declared["complete"]) if declared is not None else False
    return {
        "attempt": attempt,
        "trace": {"records": len(records), "complete": complete,
                  "mask": None if declared is None else declared["mask"]},
        "exception": first_exception(records),
        "backup": scan_backup(records),
    }


def _attempt_of(item: Dict[str, Any]) -> Dict[str, Any]:
    return item["attempt"] if "attempt" in item else item


def check_attempts(attempts: Sequence[Dict[str, Any]]) -> Optional[str]:
    """None when attempts agree, else attempt-profile-mismatch or attempt-mismatch."""
    flat = [_attempt_of(item) for item in attempts]
    if not flat:
        return None
    base = flat[0]
    for other in flat[1:]:
        for key in ("machine", "boot", "bios_provider", "cart_kind", "profile_version",
                    "rom_sha256"):
            if other[key] != base[key]:
                return "attempt-profile-mismatch"
    solid = [a for a in flat if a["termination"] != TRACE_FULL]
    for other in solid[1:]:
        for key in ("status", "reason", "cycles", "instructions"):
            if other[key] != solid[0][key]:
                return "attempt-mismatch"
    return None


def needs_driver(attempts: Sequence[Dict[str, Any]]) -> bool:
    """True only for a baseline GUEST_STOP whose bus trace overflowed or lacks an exception.

    attempts are ordered baseline (mask 0), exception (mask 4), bus (mask 14).
    """
    if len(attempts) < 3:
        return False
    baseline = _attempt_of(attempts[0])
    if baseline["status"] != "GUEST_STOP":
        return False
    bus = _attempt_of(attempts[2])
    if bus["termination"] == TRACE_FULL:
        return True
    return attempts[1].get("exception") is None


def _sha_word(word: str) -> str:
    return hashlib.sha256(word.encode("ascii")).hexdigest()


def _obs_bad(detail: str) -> TraceError:
    return refuse("observation-malformed", detail)


def _derive_controls(rows: Sequence[Dict[str, Any]]) -> str:
    results = [row["result"] for row in rows]
    if "fail" in results:
        return "fail"
    if results and all(result == "pass" for result in results):
        return "pass"
    return "not-run"


def _check_observation(obs: Any) -> Dict[str, Any]:
    """Structural checks of the observation object; returns it unchanged when sound."""
    if not isinstance(obs, dict) or obs.get("schema") != OBSERVATION_SCHEMA:
        raise _obs_bad("schema is not " + OBSERVATION_SCHEMA)
    outcome = obs.get("outcome")
    if outcome not in ("executed", "blocked"):
        raise _obs_bad("outcome must be executed or blocked")
    reason = obs.get("blocked_reason")
    if outcome == "blocked" and reason not in BLOCKED_REASONS:
        raise _obs_bad("a blocked observation needs a known blocked_reason")
    if outcome == "executed" and reason is not None:
        raise _obs_bad("an executed observation has no blocked_reason")
    if not isinstance(obs.get("identity"), dict):
        raise _obs_bad("identity must be an object")
    controls = obs.get("controls")
    if not isinstance(controls, list) or len(controls) != len(CONTROL_IDS):
        raise _obs_bad("controls needs one row per control id")
    for row, control_id in zip(controls, CONTROL_IDS):
        if not isinstance(row, dict) or row.get("id") != control_id \
                or row.get("expect") != CONTROL_EXPECT[control_id] \
                or row.get("result") not in ("pass", "fail", "not-run") \
                or not isinstance(row.get("observed"), str) \
                or re.match(r"^[a-z0-9]+(-[a-z0-9]+)*$", row["observed"]) is None:
            raise _obs_bad("controls row for " + control_id + " is malformed")
        if (row["result"] == "not-run") != (row["observed"] == "not-run"):
            raise _obs_bad("controls row for " + control_id + " mixes not-run")
    attempts = obs.get("attempts")
    if not isinstance(attempts, list):
        raise _obs_bad("attempts must be a list")
    if obs.get("cleanup") == "pending":
        raise refuse("observation-cleanup-pending", "cleanup is still pending")
    if obs.get("cleanup") not in ("image-removed", "nothing-created"):
        raise _obs_bad("cleanup must be image-removed or nothing-created")
    if outcome == "blocked":
        if attempts:
            raise _obs_bad("a blocked observation has no attempts")
        return obs
    if _derive_controls(controls) != "pass":
        raise refuse("observation-controls-not-passing", "an executed observation needs every "
                     "control to pass")
    if not attempts:
        raise _obs_bad("an executed observation needs attempts")
    for index, item in enumerate(attempts):
        if not isinstance(item, dict) or item.get("n") != index + 1 or index > 3 \
                or item.get("role") != ATTEMPT_ROLES[index] \
                or item.get("tool") != ATTEMPT_TOOLS[index]:
            raise _obs_bad("attempt %d has a wrong number, role or tool" % (index + 1))
        observed = item.get("observed")
        if not isinstance(observed, dict) or not isinstance(observed.get("attempt"), dict):
            raise _obs_bad("attempt %d lacks the observed object" % (index + 1))
        for key in ("stdout_sha256",):
            if not isinstance(item.get(key), str) or SHA256_TEXT.match(item[key]) is None:
                raise _obs_bad("attempt %d %s is not a digest" % (index + 1, key))
        tsha = item.get("trace_sha256")
        if tsha is not None and (not isinstance(tsha, str) or SHA256_TEXT.match(tsha) is None):
            raise _obs_bad("attempt %d trace_sha256 is not a digest or null" % (index + 1))
    baseline = attempts[0]["observed"]["attempt"]
    if baseline["refusal_code"] is None and not baseline["ran"]:
        raise refuse("observation-open-failure-not-blocked",
                     "an open failure must be a blocked record, not an executed one")
    refused = baseline["refusal_code"] is not None
    if refused and len(attempts) != 1:
        raise _obs_bad("a loader refusal has exactly one attempt")
    if not refused and len(attempts) not in (3, 4):
        raise _obs_bad("an admitted run has three or four attempts")
    for item in attempts:
        att = item["observed"]["attempt"]
        if (att["machine"], att["boot"], att["bios_provider"], att["cart_kind"]) != (
                "agb", "direct-start", "none", "rom-only") \
                or att["profile_version"] != PROFILE_VERSION:
            raise refuse("observation-profile-mismatch", "an attempt ran another profile")
    mismatch = check_attempts([item["observed"] for item in attempts])
    if mismatch is not None:
        raise refuse("observation-" + mismatch, "attempts disagree")
    return obs


def _pick_stop_pc(obs: Dict[str, Any], kind: str, exceptions: Sequence[Any]):
    """Return (record, source) for the first usable exception record, else (None, None)."""
    for record, source in zip(exceptions, ("exception-trace", "driver")):
        if record is None:
            continue
        if kind == "swi" and record["kind"] == "swi":
            return record, source
        if kind == "other":
            if record["kind"] == "swi":
                raise refuse("observation-stop-mismatch",
                             "an SWI exception record disagrees with a non-SWI stop reason")
            return record, source
    return None, None


def _header_from_observation(obs: Dict[str, Any]) -> Dict[str, str]:
    header = {key: "not-run" for key in HEADER_KEYS}
    header["schema"] = TRACE_SCHEMA
    header["outcome"] = obs["outcome"]
    header["blocked_reason"] = obs["blocked_reason"] or "none"
    header["presentation"] = "not-observed"
    header["presentation_reason"] = PRESENTATION_REASON
    header["owner_observation"] = OWNER_OBSERVATION
    header["claim"] = CLAIM
    header["controls"] = _derive_controls(obs["controls"])
    header["cleanup"] = obs["cleanup"]
    header["attempts"] = str(len(obs["attempts"]))
    identity = obs["identity"]

    def ident(key: str) -> str:
        value = identity.get(key)
        return "not-run" if value in (None, "") else str(value)

    if obs["outcome"] == "blocked":
        reason = obs["blocked_reason"]
        if reason == "image-build-failed":
            keys = ("build_commit", "base_image_digest")
        elif reason in NO_BUILD_REASONS:
            keys = ()
        else:
            keys = ("build_commit", "base_image_digest", "task_image_id", "binary_sha256",
                    "toolchain", "container_user")
        for key in keys:
            header[key] = ident(key)
        if reason not in NO_BUILD_REASONS:
            header["profile"] = PROFILE_TEXT
            header["profile_version"] = str(PROFILE_VERSION)
        return header
    for key in ("build_commit", "base_image_digest", "task_image_id", "binary_sha256",
                "toolchain", "container_user"):
        header[key] = ident(key)
    header["profile"] = PROFILE_TEXT
    header["profile_version"] = str(PROFILE_VERSION)
    attempts = obs["attempts"]
    base_obs = attempts[0]["observed"]
    base = base_obs["attempt"]
    policy = identity.get("rom_sha256_policy")
    if policy == "omit":
        header["rom_sha256"] = "omitted"
    elif policy == "record" and base["rom_sha256"] is not None:
        header["rom_sha256"] = base["rom_sha256"]
    else:
        raise refuse("observation-rom-sha-missing",
                     "rom_sha256_policy record needs a digest from the baseline attempt")
    na = "not-applicable"
    if base["refusal_code"] is not None:
        header["loader_admission"] = "refused:" + base["refusal_code"]
        for key in OBSERVATION_KEYS[1:]:
            header[key] = na
        return header
    header["loader_admission"] = "admitted"
    header["stop_reason"] = base["reason"]
    header["termination"] = base["termination"]
    header["cycles"] = str(base["cycles"])
    header["instructions"] = str(base["instructions"])
    header["frame_state"] = base["frame_state"] or na
    header["frame_reason"] = base["frame_reason"] or na
    if base["reason"] == "no-bios-swi":
        kind = "swi"
    elif base["status"] == "TIMEOUT":
        kind = "none"
    else:
        kind = "other"
    header["first_stop_kind"] = kind
    exceptions = [attempts[1]["observed"]["exception"],
                  attempts[3]["observed"]["exception"] if len(attempts) > 3 else None]
    record, source = _pick_stop_pc(obs, kind, exceptions)
    header["swi_isa"] = header["swi_opcode"] = header["swi_comment"] = na
    if kind == "swi":
        if record is None:
            raise refuse("observation-swi-unobserved",
                         "the SWI stop has no exception record in any attempt")
        header["swi_isa"] = record["isa"]
        header["swi_opcode"] = record["opcode"]
        header["swi_comment"] = record["comment"]
        header["stop_pc"] = "%s (%s)" % (record["pc"], source)
    elif kind == "other":
        header["stop_pc"] = "not-observed" if record is None else "%s (%s)" % (
            record["pc"], source)
    else:
        header["stop_pc"] = na
    source_attempt = attempts[3] if len(attempts) > 3 else attempts[2]
    observed = source_attempt["observed"]
    if observed["backup"] is None or observed["trace"] is None:
        header["backup_region_access"] = "indeterminate"
        header["backup_scope"] = "no-bus-trace"
    else:
        count = observed["backup"]["sram_flash"] + observed["backup"]["eeprom_candidate"]
        header["backup_region_access"] = "observed" if count > 0 else "none-observed"
        records = observed["trace"]["records"]
        if observed["trace"]["complete"] and kind in ("swi", "other"):
            header["backup_scope"] = "up-to-first-stop records=%d" % records
        else:
            header["backup_scope"] = "up-to-trace-record %d" % records
    return header


def observation_rows(header: Dict[str, str]) -> List[List[str]]:
    """Observations table rows, a pure function of the header (the validator reuses it)."""
    if header["first_stop_kind"] == "swi":
        first = "isa=%s opcode=%s comment=%s pc=%s" % (
            header["swi_isa"], header["swi_opcode"], header["swi_comment"], header["stop_pc"])
    else:
        first = "stop_pc=%s" % header["stop_pc"]
    return [
        ["loader admission", header["loader_admission"],
         "rom_sha256=" + header["rom_sha256"]],
        ["guest stop", header["stop_reason"],
         "termination=%s cycles=%s instructions=%s" % (
             header["termination"], header["cycles"], header["instructions"])],
        ["valid-frame status", header["frame_state"],
         "frame_reason=%s (Gamebloke capture contract phase10.frame, not presentation)"
         % header["frame_reason"]],
        ["presentation", header["presentation"],
         "%s; %s" % (header["presentation_reason"], header["owner_observation"])],
        ["first stop", header["first_stop_kind"], first],
        ["backup-region access", header["backup_region_access"], header["backup_scope"]],
    ]


def _table(columns: Sequence[str], rows: Sequence[Sequence[str]]) -> List[str]:
    out = ["| " + " | ".join(columns) + " |", "| " + " | ".join("---" for _ in columns) + " |"]
    for row in rows:
        out.append("| " + " | ".join(row) + " |")
    return out


def _attempt_rows(obs: Dict[str, Any]) -> List[List[str]]:
    rows: List[List[str]] = []
    for item in obs["attempts"]:
        observed = item["observed"]
        att = observed["attempt"]
        tr = observed.get("trace")
        if item["role"] == "baseline" or tr is None:
            count, complete = "none", "none"
        else:
            count = str(tr["records"])
            complete = "true" if tr["complete"] else "false"
        rows.append([str(item["n"]), item["tool"], item["role"], att["status"], att["reason"],
                     str(att["cycles"]), str(att["instructions"]), count, complete,
                     item["stdout_sha256"], item["trace_sha256"] or "none"])
    return rows


def render_record(observation: Any) -> str:
    """Full tracked record text from one observation object; never reads a value field."""
    obs = _check_observation(observation)
    header = _header_from_observation(obs)
    lines = ["---"] + ["%s: %s" % (key, header[key]) for key in HEADER_KEYS] + ["---", ""]
    lines += ["## Observations", ""] + _table(OBSERVATION_COLUMNS, observation_rows(header))
    lines += ["", "## Controls", ""] + _table(CONTROL_COLUMNS, [
        [row["id"], row["expect"], row["observed"], row["result"]] for row in obs["controls"]])
    lines += ["", "## Attempts", ""] + _table(ATTEMPT_COLUMNS, _attempt_rows(obs))
    lines += ["", "## Limitations", ""] + ["- " + text for text in LIMITATIONS]
    return "\n".join(lines) + "\n"


def _flat(status: str, reason: str, termination: str, cycles: int, instructions: int,
          frame: Optional[Sequence[str]], rom_sha: Optional[str],
          refusal: Optional[str] = None, ran: bool = True) -> Dict[str, Any]:
    return {
        "status": status, "reason": reason, "termination": termination,
        "refusal_code": refusal, "ran": ran, "cycles": cycles, "instructions": instructions,
        "rom_sha256": rom_sha, "machine": "agb", "boot": "direct-start",
        "bios_provider": "none", "cart_kind": "rom-only", "profile_version": PROFILE_VERSION,
        "frame_state": None if frame is None else frame[0],
        "frame_reason": None if frame is None else frame[1], "trace": None}


def _backup(scanned: int, sram: int = 0, eeprom: int = 0) -> Dict[str, Any]:
    return {"records_scanned": scanned, "sram_flash": sram, "eeprom_candidate": eeprom,
            "first_sram_flash": "0x0e000000" if sram else None,
            "first_eeprom_candidate": "0x0d000000" if eeprom else None}


def _observed(att: Dict[str, Any], records: Optional[int] = None, complete: bool = True,
              mask: int = 4, exception: Optional[Dict[str, Any]] = None,
              backup: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    return {"attempt": att,
            "trace": None if records is None else
            {"records": records, "complete": complete, "mask": mask},
            "exception": exception, "backup": backup}


def _swi_exception(kind: str) -> Dict[str, str]:
    if kind == "arm":
        record = {"category": CATEGORY_EXCEPTION, "exception_kind": EXCEPTION_SWI,
                  "opcode": 0xEF0B0000, "instruction_address": 0x08000000}
    else:
        record = {"category": CATEGORY_EXCEPTION, "exception_kind": EXCEPTION_SWI,
                  "opcode": 0x0000DF0B, "instruction_address": 0x08000008}
    decoded = decode_swi(record)
    assert decoded is not None
    return decoded


def _controls_rows(failing: Optional[str] = None, all_pass: bool = False) -> List[Dict[str, str]]:
    """Rows all pass, or all not-run, or pass until failing then fail then not-run."""
    rows: List[Dict[str, str]] = []
    state = "pass" if all_pass or failing is not None else "not-run"
    for control_id in CONTROL_IDS:
        expect = CONTROL_EXPECT[control_id]
        if failing == control_id:
            observed = "ok" if expect == "denied" else "denied"
            rows.append({"id": control_id, "expect": expect, "observed": observed,
                         "result": "fail"})
            state = "not-run"
            continue
        rows.append({"id": control_id, "expect": expect,
                     "observed": expect if state == "pass" else "not-run", "result": state})
    return rows


def synthetic_observation(kind: str) -> Dict[str, Any]:
    """Clearly synthetic observation objects; no owner content, fixed digests of fixed words."""
    identity: Dict[str, Any] = {
        "build_commit": hashlib.sha1(b"synthetic-commit").hexdigest(),
        "base_image_digest": "sha256:" + _sha_word("synthetic-base-image"),
        "task_image_id": "sha256:" + _sha_word("synthetic-task-image"),
        "binary_sha256": _sha_word("synthetic-binary"),
        "toolchain": "cmake=3.28.3;gcc=13.2.0;arch=x86_64",
        "container_user": "65534:65534", "rom_sha256_policy": "omit"}
    obs: Dict[str, Any] = {
        "schema": OBSERVATION_SCHEMA, "outcome": "executed", "blocked_reason": None,
        "identity": identity, "controls": _controls_rows(all_pass=True), "attempts": [],
        "cleanup": "image-removed"}
    blocked = {
        "blocked-docker-unavailable": ("docker-unavailable", _controls_rows(), "nothing-created"),
        "blocked-base-image-unavailable": ("base-image-unavailable", _controls_rows(),
                                           "nothing-created"),
        "blocked-image-build-failed": ("image-build-failed", _controls_rows(),
                                       "nothing-created"),
        "blocked-control-failed": ("control-failed", _controls_rows("mount-write-denied"),
                                   "image-removed"),
        "blocked-inspect-mismatch": ("inspect-mismatch", _controls_rows("inspect-config"),
                                     "image-removed"),
        "blocked-parity-failed": ("parity-failed", _controls_rows("parity-arm-swi"),
                                  "image-removed"),
        "blocked-rom-unreadable": ("rom-unreadable-in-container",
                                   _controls_rows(all_pass=True), "image-removed"),
        "blocked-rom-missing": ("rom-missing", _controls_rows(all_pass=True), "image-removed"),
    }
    if kind in blocked:
        reason, rows, cleanup = blocked[kind]
        obs.update({"outcome": "blocked", "blocked_reason": reason, "controls": rows,
                    "cleanup": cleanup})
        if reason in ("docker-unavailable", "base-image-unavailable"):
            obs["identity"] = {}
        elif reason == "image-build-failed":
            obs["identity"] = {key: identity[key]
                               for key in ("build_commit", "base_image_digest")}
            if kind == "blocked-base-image-unavailable":
                obs["identity"] = {}
        return obs
    thumb = kind in ("executed-thumb", "executed-driver")
    if kind in ("executed-thumb", "executed-driver"):
        identity["rom_sha256_policy"] = "record"
    sha = _sha_word("synthetic-rom-" + kind)
    arm = _swi_exception("thumb" if thumb else "arm")

    def entry(n: int, att: Dict[str, Any], **kw: Any) -> Dict[str, Any]:
        has_trace = kw.get("records") is not None
        return {"n": n, "tool": "driver" if n == 4 else "runner",
                "role": ATTEMPT_ROLES[n - 1], "observed": _observed(att, **kw),
                "stdout_sha256": _sha_word("synthetic-stdout-%s-%d" % (kind, n)),
                "trace_sha256": _sha_word("synthetic-trace-%s-%d" % (kind, n))
                if has_trace else None}

    if kind in ("executed-arm", "executed-thumb"):
        cycles, instructions = (29, 3) if thumb else (15, 1)
        att = _flat("GUEST_STOP", "no-bios-swi", "no-bios-swi", cycles, instructions,
                    ("incomplete", "incomplete"), sha)
        obs["attempts"] = [
            entry(1, att),
            entry(2, att, records=1, mask=4, exception=arm),
            entry(3, att, records=1, mask=14, exception=arm, backup=_backup(1))]
    elif kind == "executed-timeout":
        att = _flat("TIMEOUT", "cycle-budget-exhausted", "cycle-budget-exhausted", 1000000,
                    250000, ("incomplete", "incomplete"), sha)
        obs["attempts"] = [
            entry(1, att), entry(2, att, records=0, mask=4),
            entry(3, att, records=4096, mask=14, backup=_backup(4096))]
    elif kind == "executed-other-stop":
        att = _flat("GUEST_STOP", "unsupported-instruction", "unsupported-instruction", 40, 5,
                    ("incomplete", "incomplete"), sha)
        obs["attempts"] = [
            entry(1, att), entry(2, att, records=0, mask=4),
            entry(3, att, records=7, mask=14, backup=_backup(7))]
    elif kind == "executed-refused":
        att = _flat("REFUSED", "rom-refused-by-loader", "refused-before-run", 0, 0, None, None,
                    refusal="rom-too-short", ran=False)
        obs["attempts"] = [entry(1, att)]
    elif kind == "executed-driver":
        att = _flat("GUEST_STOP", "no-bios-swi", "no-bios-swi", 5000, 900,
                    ("incomplete", "incomplete"), sha)
        full = _flat("GUEST_STOP", TRACE_FULL, TRACE_FULL, 4000, 700,
                     ("incomplete", "incomplete"), sha)
        obs["attempts"] = [
            entry(1, att), entry(2, att, records=0, mask=4),
            entry(3, full, records=MAX_TRACE_RECORDS, complete=False, mask=14,
                  backup=_backup(MAX_TRACE_RECORDS)),
            entry(4, att, records=1200, mask=14, exception=arm, backup=_backup(1200, sram=2))]
    else:
        raise refuse("unknown-synthetic-kind", "kind is not a synthetic observation kind")
    return obs


SYNTHETIC_KINDS = (
    "executed-arm", "executed-thumb", "executed-timeout", "executed-other-stop",
    "executed-refused", "executed-driver", "blocked-docker-unavailable",
    "blocked-base-image-unavailable", "blocked-image-build-failed", "blocked-control-failed",
    "blocked-inspect-mismatch", "blocked-parity-failed", "blocked-rom-unreadable",
    "blocked-rom-missing")


# ---------------------------------------------------------------------------------------
# Record validator (hermetic: reads only the record text; no Docker, no private evidence)
# ---------------------------------------------------------------------------------------

TOKEN = r"[a-z0-9]+(?:-[a-z0-9]+)*"
NR = "not-run"
NA = "not-applicable"
HEX64 = r"[0-9a-f]{64}"
HEADER_GRAMMAR = {
    "schema": r"gamebloke\.phase44-trace/1",
    "outcome": r"executed|blocked",
    "blocked_reason": "none|" + "|".join(BLOCKED_REASONS),
    "build_commit": r"[0-9a-f]{40}|" + NR,
    "base_image_digest": r"sha256:" + HEX64 + "|" + NR,
    "task_image_id": r"sha256:" + HEX64 + "|" + NR,
    "binary_sha256": HEX64 + "|" + NR,
    "toolchain": r"cmake=[A-Za-z0-9.+~-]+;gcc=[A-Za-z0-9.+~-]+;arch=[A-Za-z0-9_.+~-]+|" + NR,
    "container_user": r"65534:65534|0:0|" + NR,
    "profile": re.escape(PROFILE_TEXT) + "|" + NR,
    "profile_version": str(PROFILE_VERSION) + "|" + NR,
    "rom_sha256": HEX64 + "|omitted|" + NR,
    "loader_admission": r"admitted|refused:" + TOKEN + "|" + NR,
    "stop_reason": TOKEN + "|" + NA + "|" + NR,
    "termination": TOKEN + "|" + NA + "|" + NR,
    "cycles": r"(?:0|[1-9][0-9]*)|" + NA + "|" + NR,
    "instructions": r"(?:0|[1-9][0-9]*)|" + NA + "|" + NR,
    "first_stop_kind": r"swi|other|none|" + NA + "|" + NR,
    "swi_isa": r"arm|thumb|" + NA + "|" + NR,
    "swi_opcode": r"0x[0-9a-f]{8}|" + NA + "|" + NR,
    "swi_comment": r"0x[0-9a-f]{6}|0x[0-9a-f]{2}|" + NA + "|" + NR,
    "stop_pc": r"0x[0-9a-f]{8} \((?:exception-trace|driver)\)|not-observed|" + NA + "|" + NR,
    "frame_state": r"invalid|incomplete|valid|" + NA + "|" + NR,
    "frame_reason": TOKEN + "|" + NA + "|" + NR,
    "presentation": r"not-observed",
    "backup_region_access": r"none-observed|observed|indeterminate|" + NA + "|" + NR,
    "backup_scope": r"[a-z0-9=-]+(?: [a-z0-9=-]+)*",
    "attempts": r"[0-9]+",
    "controls": r"pass|fail|not-run",
    "cleanup": r"image-removed|nothing-created",
}
HEADER_PINNED = {"presentation_reason": PRESENTATION_REASON,
                 "owner_observation": OWNER_OBSERVATION, "claim": CLAIM}
OVERREACH_TERMS = ("playab", "compatib", "accura", "hardware", "audible", "real-time",
                   "frontend", "black screen is", "caused by")
BACKUP_PHRASES = ("no save device", "does not use a save", "save-less", "uses no save",
                  "none observed")
PINNED_LINES = frozenset(
    ["claim: " + CLAIM, "presentation_reason: " + PRESENTATION_REASON,
     "| presentation | not-observed | %s; %s |" % (PRESENTATION_REASON, OWNER_OBSERVATION)]
    + ["- " + text for text in LIMITATIONS])
HEADER_RE = re.compile(r"^([a-z0-9_]+): (.+)$")
HASH_RE = re.compile("^" + HEX64 + "$")
FIRST_SCOPE = re.compile(r"^up-to-first-stop records=([0-9]+)$")
TRACE_SCOPE = re.compile(r"^up-to-trace-record ([0-9]+)$")


def record_refusal(code: str, detail: str) -> TraceError:
    return refuse(code, detail)


def check_record_hygiene(text: str) -> None:
    bad = HOME_PATTERN.search(text) is not None or CREDENTIAL_PATTERN.search(text) is not None \
        or CREDENTIAL_ASSIGN.search(text) is not None
    for found in EMAIL_PATTERN.finditer(text):
        if EMAIL_ALLOWED.search(found.group(0)) is None:
            bad = True
    if bad:
        raise record_refusal("record-hygiene", "the record holds a home path, an email "
                             "address or a credential-shaped token")


def _split_row(line: str) -> List[str]:
    if not (line.startswith("| ") and line.endswith(" |")):
        raise record_refusal("record-malformed", "a table row is not delimited by pipes")
    return line[2:-2].split(" | ")


def parse_record(text: str) -> Any:
    """Return (header dict, {section: [data rows]}, limitation bullets) or refuse."""
    if not text.endswith("\n"):
        raise record_refusal("record-malformed", "the record does not end in a newline")
    lines = text[:-1].split("\n")
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise record_refusal("record-malformed", "front matter is missing or unclosed")
    close = lines.index("---", 1)
    header: Dict[str, str] = {}
    order: List[str] = []
    for line in lines[1:close]:
        found = HEADER_RE.match(line)
        if found is None:
            raise record_refusal("record-malformed", "a header line is not 'key: value'")
        order.append(found.group(1))
        header[found.group(1)] = found.group(2)
    if len(set(order)) != len(order):
        raise record_refusal("record-malformed", "a header key is repeated")
    if order != list(HEADER_KEYS):
        if order == [k for k in HEADER_KEYS if k != "claim"]:
            raise record_refusal("record-claim-changed", "the claim line is missing")
        raise record_refusal("record-malformed", "header keys differ from the fixed ordered set")
    body = lines[close + 1:]
    sections: Dict[str, List[str]] = {}
    names: List[str] = []
    current: Optional[str] = None
    for line in body:
        if line.startswith("## "):
            current = line[3:]
            names.append(current)
            sections[current] = []
        elif line == "":
            continue
        elif current is None:
            raise record_refusal("record-malformed", "text before the first section")
        else:
            sections[current].append(line)
    if names != list(SECTIONS):
        raise record_refusal("record-malformed", "sections differ from the fixed ordered set")
    tables: Dict[str, List[List[str]]] = {}
    for name, columns in (("Observations", OBSERVATION_COLUMNS), ("Controls", CONTROL_COLUMNS),
                          ("Attempts", ATTEMPT_COLUMNS)):
        rows = sections[name]
        if len(rows) < 2 or _split_row(rows[0]) != list(columns) \
                or _split_row(rows[1]) != ["---"] * len(columns):
            raise record_refusal("record-malformed", name + " table columns are wrong")
        parsed = [_split_row(row) for row in rows[2:]]
        if any(len(row) != len(columns) for row in parsed):
            raise record_refusal("record-malformed", name + " table row width is wrong")
        tables[name] = parsed
    bullets = sections["Limitations"]
    if any(not bullet.startswith("- ") for bullet in bullets):
        raise record_refusal("record-malformed", "Limitations holds a non-bullet line")
    return header, tables, [bullet[2:] for bullet in bullets]


def _check_header_values(header: Dict[str, str]) -> None:
    for key, pattern in HEADER_GRAMMAR.items():
        if re.fullmatch(pattern, header[key]) is None:
            raise record_refusal("record-header-value", "grammar violation in " + key)
    if header["outcome"] != "executed":
        return
    if header["loader_admission"].startswith("refused:"):
        for key in OBSERVATION_KEYS[1:]:
            if header[key] != NA:
                raise record_refusal("record-header-value",
                                     "a refused loader leaves %s not-applicable" % key)
    elif header["loader_admission"] == "admitted":
        for key in ("stop_reason", "termination", "cycles", "instructions", "frame_state",
                    "frame_reason", "backup_region_access", "backup_scope"):
            if header[key] in (NA, NR):
                raise record_refusal("record-header-value", "an admitted run needs " + key)
        if header["first_stop_kind"] not in ("swi", "other", "none"):
            raise record_refusal("record-header-value", "an admitted run needs a stop kind")


def _derived_controls(rows: Sequence[Sequence[str]]) -> str:
    results = [row[3] for row in rows]
    if "fail" in results:
        return "fail"
    if results and all(result == "pass" for result in results):
        return "pass"
    return NR


def _check_blocked(header: Dict[str, str], controls: Sequence[Sequence[str]]) -> None:
    def bad(detail: str) -> TraceError:
        return record_refusal("record-blocked-inconsistent", detail)

    outcome, reason = header["outcome"], header["blocked_reason"]
    if outcome == "executed":
        if reason != "none":
            raise bad("an executed record carries a blocked_reason")
        for key in IDENTITY_KEYS + OBSERVATION_KEYS + ("rom_sha256",):
            if header[key] == NR:
                raise bad("an executed record holds a not-run value in " + key)
        return
    if reason == "none":
        raise bad("a blocked record needs a blocked_reason")
    for key in OBSERVATION_KEYS + ("rom_sha256",):
        if header[key] != NR:
            raise bad("a blocked record holds an observation value in " + key)
    if header["attempts"] != "0":
        raise bad("a blocked record has attempts")
    if reason in NO_BUILD_REASONS:
        allowed = ("build_commit", "base_image_digest") if reason == "image-build-failed" else ()
        for key in IDENTITY_KEYS:
            if header[key] != NR and key not in allowed:
                raise bad("identity key %s exists for a build that never happened" % key)
    else:
        # An inspect-config failure means the controls container was never started, so its
        # binary digest and toolchain were never read; they stay not-run (plan 07 decision).
        failing_ids = [row[0] for row in controls if row[3] == "fail"]
        unread = ("binary_sha256", "toolchain") \
            if reason == "inspect-mismatch" and failing_ids[:1] == ["inspect-config"] else ()
        for key in IDENTITY_KEYS:
            if header[key] == NR and key not in unread:
                raise bad("identity key %s is missing after the build" % key)
    derived = _derived_controls(controls)
    if derived != header["controls"]:
        raise bad("the controls header disagrees with the Controls table")
    if reason in NO_BUILD_REASONS:
        if header["controls"] != NR:
            raise bad("controls cannot have run for a build that never happened")
        return
    failing = [row[0] for row in controls if row[3] == "fail"]
    if reason in ("control-failed", "inspect-mismatch", "parity-failed"):
        # A real-file container whose inspect check failed leaves every decoy control passing.
        if reason == "inspect-mismatch" and not failing and derived == "pass":
            return
        if not failing or CONTROL_REASON.get(failing[0]) != reason:
            raise bad("blocked_reason does not match the first failing control")
    elif reason == "rom-unreadable-in-container":
        if failing and CONTROL_REASON.get(failing[0]) != reason:
            raise bad("blocked_reason does not match the first failing control")
        if not failing and derived != "pass":
            raise bad("rom-unreadable-in-container needs the controls to pass or decoy to fail")
    else:
        if derived != "pass":
            raise bad("rom-missing needs every control to pass")


def _check_controls(header: Dict[str, str], rows: Sequence[Sequence[str]]) -> None:
    def bad(detail: str) -> TraceError:
        return record_refusal("record-controls", detail)

    if [row[0] for row in rows] != list(CONTROL_IDS):
        raise bad("the Controls table lacks a control id or lists it out of order")
    for row in rows:
        control_id, expect, observed, result = row
        if expect != CONTROL_EXPECT[control_id]:
            raise bad("expect differs from the fixed value for " + control_id)
        if result not in ("pass", "fail", "not-run"):
            raise bad("result is not pass, fail or not-run for " + control_id)
        if result == "pass" and observed != expect:
            raise bad("a pass row observed something else for " + control_id)
        if result == "fail" and observed in (expect, NR):
            raise bad("a fail row observed the expected value for " + control_id)
        if result == "not-run" and observed != NR:
            raise bad("a not-run row has an observed value for " + control_id)
        if header["outcome"] == "executed" and result != "pass":
            raise bad("an executed record needs every control to pass")


def _check_swi(header: Dict[str, str]) -> None:
    def bad(detail: str) -> TraceError:
        return record_refusal("record-swi-mismatch", detail)

    if header["loader_admission"] != "admitted":
        return
    kind = header["first_stop_kind"]
    if (kind == "swi") != (header["stop_reason"] == "no-bios-swi"):
        raise bad("first_stop_kind and stop_reason disagree about an SWI stop")
    fields = (header["swi_isa"], header["swi_opcode"], header["swi_comment"])
    if kind != "swi":
        if any(value != NA for value in fields):
            raise bad("SWI fields are present although the first stop is not an SWI")
        return
    if any(value in (NA, NR) for value in fields):
        raise bad("an SWI stop needs the isa, opcode and comment")
    decoded = decode_swi({"category": CATEGORY_EXCEPTION, "exception_kind": EXCEPTION_SWI,
                          "opcode": int(header["swi_opcode"], 16), "instruction_address": 0})
    if decoded is None or decoded["isa"] != header["swi_isa"] \
            or decoded["comment"] != header["swi_comment"]:
        raise bad("isa and comment do not recompute from the opcode")
    if header["stop_pc"].startswith("0x") is False:
        raise bad("an SWI stop needs a stop_pc with its source")


def _check_attempts(header: Dict[str, str], rows: Sequence[Sequence[str]]) -> None:
    def bad(detail: str) -> TraceError:
        return record_refusal("record-attempts", detail)

    if header["outcome"] == "blocked":
        if rows:
            raise bad("a blocked record has attempt rows")
        return
    if [row[0] for row in rows] != [str(i + 1) for i in range(len(rows))] \
            or str(len(rows)) != header["attempts"]:
        raise bad("rows are not numbered 1..N or differ from the attempts header")
    refused = header["loader_admission"].startswith("refused:")
    if refused and len(rows) != 1:
        raise bad("a refused loader has exactly one attempt")
    if not refused and len(rows) not in (3, 4):
        raise bad("an admitted run has three or four attempts")
    for index, row in enumerate(rows):
        if row[1] != ATTEMPT_TOOLS[index] or row[2] != ATTEMPT_ROLES[index]:
            raise bad("attempt %d has the wrong tool or role" % (index + 1))
        if row[3] not in RUNNER_STATUSES or re.fullmatch(TOKEN, row[4]) is None:
            raise bad("status is not a runner status or reason is not a stable symbol")
        for cell in (row[5], row[6]):
            if DECIMAL.match(cell) is None:
                raise bad("cycles or instructions is not a decimal")
        if row[1] == "driver" or index > 0:
            counted = row[7] == "none"
            if counted != (row[8] == "none") or (not counted and (
                    DECIMAL.match(row[7]) is None or row[8] not in ("true", "false"))):
                raise bad("trace_count and trace_complete are inconsistent")
        elif row[7] != "none" or row[8] != "none":
            raise bad("the baseline trace columns must be none")
        if HASH_RE.match(row[9]) is None or (row[10] != "none"
                                              and HASH_RE.match(row[10]) is None):
            raise bad("a digest column is malformed")
    base = rows[0]
    if refused:
        return
    if base[4] != header["stop_reason"] or base[5] != header["cycles"] \
            or base[6] != header["instructions"]:
        raise bad("the baseline row differs from the header")
    if (header["first_stop_kind"] == "none") != (base[3] == "TIMEOUT"):
        raise bad("a cycle-budget stop and the baseline status disagree")
    solid = [row for row in rows if row[4] != TRACE_FULL]
    for other in solid[1:]:
        if (other[3], other[4], other[5], other[6]) != (solid[0][3], solid[0][4], solid[0][5],
                                                       solid[0][6]):
            raise bad("attempts disagree on status, reason, cycles or instructions")
    pc = header["stop_pc"]
    if pc.endswith("(exception-trace)"):
        if rows[1][7] == "none" or int(rows[1][7]) < 1:
            raise bad("the stop_pc source exception attempt has no trace record")
    elif pc.endswith("(driver)") and len(rows) != 4:
        raise bad("the stop_pc source is a driver attempt that does not exist")


def _check_backup(header: Dict[str, str], rows: Sequence[Sequence[str]]) -> None:
    def bad(detail: str) -> TraceError:
        return record_refusal("record-backup", detail)

    if header["outcome"] == "blocked" or header["loader_admission"].startswith("refused:"):
        return
    access, scope = header["backup_region_access"], header["backup_scope"]
    source = rows[3] if len(rows) > 3 else rows[2]
    if access == "indeterminate" or scope == "no-bus-trace":
        if access != "indeterminate" or scope != "no-bus-trace" or source[7] != "none":
            raise bad("indeterminate needs no-bus-trace and no bus trace row")
        return
    first, within = FIRST_SCOPE.match(scope), TRACE_SCOPE.match(scope)
    if access not in ("none-observed", "observed") or (first is None and within is None):
        raise bad("a backup statement needs a scope of the allowed grammar")
    found = first or within
    assert found is not None
    if source[7] == "none" or int(found.group(1)) != int(source[7]):
        raise bad("the scope record count differs from the source attempt row")
    if first is not None and (source[4] == TRACE_FULL or source[8] != "true"
                              or header["first_stop_kind"] not in ("swi", "other")):
        raise bad("up-to-first-stop needs a complete trace and a guest stop")


def validate_record(text: str) -> str:
    """Hermetic validation of one tracked record; returns a one-line summary or refuses."""
    check_record_hygiene(text)
    for line in text.split("\n"):
        if line in PINNED_LINES:
            continue
        lowered = line.lower()
        if any(term in lowered for term in OVERREACH_TERMS):
            raise record_refusal("record-claim-overreach",
                                 "a line outside the pinned text makes an unsupported claim")
        if any(phrase in lowered for phrase in BACKUP_PHRASES):
            raise record_refusal("record-backup-overclaim",
                                 "a line states a save-device conclusion the trace cannot support")
    header, tables, bullets = parse_record(text)
    _check_header_values(header)
    for key, pinned in HEADER_PINNED.items():
        if header[key] != pinned:
            raise record_refusal("record-claim-changed", key + " differs from the pinned text")
    if bullets != list(LIMITATIONS):
        raise record_refusal("record-claim-changed", "the Limitations bullets differ")
    _check_blocked(header, tables["Controls"])
    _check_controls(header, tables["Controls"])
    _check_swi(header)
    _check_attempts(header, tables["Attempts"])
    _check_backup(header, tables["Attempts"])
    if tables["Observations"] != observation_rows(header):
        raise record_refusal("record-observations",
                             "the Observations table differs from the header")
    if header["outcome"] == "executed" and header["cleanup"] != "image-removed":
        raise record_refusal("record-cleanup", "an executed record needs cleanup image-removed")
    if header["outcome"] == "blocked":
        return "outcome=blocked blocked_reason=" + header["blocked_reason"]
    return "outcome=executed stop_reason=" + header["stop_reason"] \
        if header["loader_admission"] == "admitted" else "outcome=executed " \
        + header["loader_admission"]


# ---------------------------------------------------------------------------------------
# G4 options note (hermetic: derived from one validated record; decides nothing)
# ---------------------------------------------------------------------------------------

OUTCOME_CLASSES = ("swi-stop", "swi-stop-after-backup", "bios-exception-stop", "core-stop",
                   "no-stop-within-budget", "loader-refusal", "blocked")
G4 = "G4 owner decision"
G4_RIGHTS = "G4 owner decision plus rights"
OWNER = "owner decision"
NO_GATE = "none"
OPTION_COLUMNS = ("option", "text", "needs", "does_not_establish", "gate")
OTHER_COLUMNS = ("class", "option ids")
OPTIONS_SECTIONS = ("Evidence", "Options for this outcome", "Other outcome classes",
                    "Boundaries")
OPTIONS_HEADER_KEYS = ("schema", "outcome_class", "trace_outcome", "trace_stop", "decision",
                       "status", "gate")
NO_SERVICE_LIMIT = "no service identity, compatibility, accuracy or playability claim"
OPTION_TAXONOMY = {
    "swi-stop": (
        ("S1", "Author a BIOS-less SWI or HLE path for the named service subset, replay the "
               "same route and advance to the next first stop.",
         "A G4 owner decision on authored BIOS-stub code, a profile change and a new gated "
         "plan.",
         "Not that the named subset is the one service the game needs, and " + NO_SERVICE_LIMIT
         + ".", G4),
        ("S2", "Take an owner-supplied BIOS file as a runtime input through a BIOS-support "
               "profile.",
         "A G4 owner decision, a rights confirmation beyond the 2026-11-30 file permission and "
         "a new profile.",
         "Not rights beyond file identity and local use, and " + NO_SERVICE_LIMIT + ".",
         G4_RIGHTS),
        ("S3", "Defer BIOS work and take the BIOS-free hardware floor of timer, DMA and IRQ "
               "test-ROM suites.",
         "A rights review for each suite and an owner choice of suites.",
         "Not that the game runs, and nothing about this game's first stop.", OWNER),
        ("S4", "Stop with the evidence recorded.", "Nothing further.",
         "Not any next step; the first stop stays unattributed beyond the recorded location.",
         NO_GATE)),
    "swi-stop-after-backup": (
        ("B1", "Model backup media first, with a persistence policy kept outside the "
               "deterministic core, then replay.",
         "An owner decision on the save-file stance and a new plan.",
         "Not that the game has or lacks a save device, and not that the SWI stop is resolved.",
         OWNER),
        ("B2", "Address the SWI stop first and revisit backup after.",
         "A G4 owner decision on authored BIOS-stub code.",
         "Not that backup access is harmless, and " + NO_SERVICE_LIMIT + ".", G4),
        ("B3", "Stop with the evidence recorded.", "Nothing further.",
         "Not any next step; backup-region access stays an unresolved observation.", NO_GATE)),
    "bios-exception-stop": (
        ("E1", "Author the BIOS exception entry and dispatch surface for the named exception, "
               "a different surface from a SWI service.",
         "A G4 owner decision on authored BIOS-stub code and a new gated plan.",
         "Not that the named exception is the only one the game raises, and "
         + NO_SERVICE_LIMIT + ".", G4),
        ("E2", "Take an owner-supplied BIOS file as a runtime input through a BIOS-support "
               "profile.",
         "A G4 owner decision, a rights confirmation beyond the 2026-11-30 file permission and "
         "a new profile.",
         "Not rights beyond file identity and local use, and " + NO_SERVICE_LIMIT + ".",
         G4_RIGHTS),
        ("E3", "Defer BIOS work and take the BIOS-free hardware floor of timer, DMA and IRQ "
               "test-ROM suites.",
         "A rights review for each suite and an owner choice of suites.",
         "Not that the game runs, and nothing about this game's first stop.", OWNER),
        ("E4", "Stop with the evidence recorded.", "Nothing further.",
         "Not any next step; the exception stays unattributed beyond the recorded location.",
         NO_GATE)),
    "core-stop": (
        ("C1", "Investigate the named instruction or bus stop as CPU or bus core work, which "
               "does not open G4.",
         "An owner decision on scope and a new plan.",
         "Not that the stop is a core defect rather than a guest need, and " + NO_SERVICE_LIMIT
         + ".", OWNER),
        ("C2", "Stop with the evidence recorded.", "Nothing further.",
         "Not any next step; the stop stays unattributed beyond the recorded reason.",
         NO_GATE)),
    "no-stop-within-budget": (
        ("R1", "Extend the cycle bound under the retail-triage useful-continuing-progress rule "
               "and replay with the same save-denial controls.",
         "An owner decision on the larger bound and a replay under the same authorization.",
         "Not that the guest makes progress or ever stops, and no frame, timing or "
         "compatibility claim.", OWNER),
        ("R2", "Investigate the valid-frame reason named by the capture contract.",
         "An owner decision on scope and a new plan.",
         "Not what a frontend would show and not that the valid-frame reason is a defect.",
         OWNER),
        ("R3", "Stop with the evidence recorded.", "Nothing further.",
         "Not any next step; the budget outcome stays the only observation.", NO_GATE)),
    "loader-refusal": (
        ("L1", "Not a guest finding: fix the input or harness and replay under the same "
               "authorization.",
         "A readable, admitted input and an unchanged authorization.",
         "Not any guest behavior; the guest did not run.", NO_GATE),
        ("L2", "Stop with the evidence recorded.", "Nothing further.",
         "Not any guest finding; the loader refusal is the only observation.", NO_GATE)),
    "blocked": (
        ("K1", "Restore the missing precondition (start Docker, make the pinned base image "
               "available, make the file readable) and replay unchanged.",
         "The named precondition restored and an unchanged replay.",
         "Not any guest behavior; no guest was observed.", NO_GATE),
        ("K2", "Owner approves an alternative host-enforced save-denial mechanism.",
         "An owner decision and a new control proof.",
         "Not that the alternative mechanism denies saves until its controls pass.", OWNER),
        ("K3", "Keep the trace blocked.", "Nothing further.",
         "Not any guest finding; the blocked reason is the only observation.", NO_GATE)),
}
BOUNDARY_BULLETS = (
    "No BIOS, HLE or save code was added by this phase.",
    "The 2026-11-30 permission for the local BIOS file covers file identity and local runtime "
    "input only; it does not authorize BIOS support, a profile change, or clearing G4.",
    "G4 remains an owner-gated decision on authored BIOS-stub code; this note lists options "
    "and decides nothing.",
    "A SWI comment field names where the Gamebloke core stopped without a BIOS; it does not "
    "name the service and establishes no compatibility, accuracy or playability.",
    "Presentation, including the owner's black screen, was not observed by this phase.")
DIGEST_OMITTED = ("The ROM digest is omitted from the tracked record and kept only in private "
                  "evidence; recording it is an owner-visible choice.")
DIGEST_RECORDED = ("The ROM digest in the trace record identifies the file and proves "
                   "identity, not rights; recording it was an owner-visible choice.")
PENDING_BULLET = ("Pending, blocking-human: the owner chooses among the options above after "
                  "reading this note.")
NO_CODE_SENTENCE = "No BIOS, HLE or save code was added by this phase."
DECISION_PHRASES = ("we will", "we recommend", "i recommend", "recommended",
                    "recommend adopting", "should adopt", "should implement",
                    "should choose", "should build", "decided", "selected option",
                    "preferred option", "best option")
CLAIM_VERBS = r"(?:implemented|added|wrote|written|shipped|included)"
CLAIM_SUBJECT = r"(?:BIOS|HLE|stub)"
BIOS_CLAIM = re.compile(r"\b%s\b.{0,60}\b%s\b|\b%s\b.{0,60}\b%s\b"
                        % (CLAIM_VERBS, CLAIM_SUBJECT, CLAIM_SUBJECT, CLAIM_VERBS),
                        re.IGNORECASE)
BASE_REV = re.compile(r"^[0-9a-f]{7,40}$")
CODE_PATHS = ("src", "include", "runner", "adapters")


def options_refusal(code: str, detail: str) -> TraceError:
    return refuse(code, detail)


def _digest_bullet(header: Dict[str, str]) -> str:
    return DIGEST_RECORDED if HASH_RE.match(header["rom_sha256"]) else DIGEST_OMITTED


def boundary_bullets(header: Dict[str, str]) -> List[str]:
    return list(BOUNDARY_BULLETS) + [_digest_bullet(header), PENDING_BULLET]


def outcome_class(header: Dict[str, str]) -> str:
    """Recompute the G4 outcome class from a parsed record header."""
    if header["outcome"] == "blocked":
        return "blocked"
    if header["loader_admission"].startswith("refused"):
        return "loader-refusal"
    kind = header["first_stop_kind"]
    if kind == "none":
        return "no-stop-within-budget"
    if kind == "other":
        return "bios-exception-stop" if header["stop_reason"].startswith("no-bios-") \
            else "core-stop"
    if header["backup_region_access"] == "observed":
        return "swi-stop-after-backup"
    return "swi-stop"


def _option_ids(klass: str) -> List[str]:
    return [item[0] for item in OPTION_TAXONOMY[klass]]


def _evidence_bullets(header: Dict[str, str]) -> List[str]:
    keys = ["first_stop_kind"]
    for key in ("swi_isa", "swi_comment", "stop_pc"):
        if header[key] not in (NA, NR):
            keys.append(key)
    out = ["- %s: %s" % (key, header[key]) for key in keys]
    out.append("- backup_region_access: %s (%s)" % (header["backup_region_access"],
                                                    header["backup_scope"]))
    out.append("- loader_admission: " + header["loader_admission"])
    out.append("- build_commit: " + header["build_commit"])
    out.append("- profile: " + header["profile"])
    out.append("- rom_sha256: " + (header["rom_sha256"] if HASH_RE.match(header["rom_sha256"])
                                   else "omitted"))
    return out


def render_options_from_header(header: Dict[str, str]) -> str:
    klass = outcome_class(header)
    blocked = header["outcome"] == "blocked"
    lines = ["---", "schema: " + OPTIONS_SCHEMA, "outcome_class: " + klass,
             "trace_outcome: " + header["outcome"],
             "trace_stop: " + (header["blocked_reason"] if blocked else header["stop_reason"]),
             "decision: owner-pending", "status: blocking-human", "gate: G4", "---", "",
             "## Evidence", ""]
    lines += _evidence_bullets(header)
    lines += ["", "## Options for this outcome", ""]
    lines += _table(OPTION_COLUMNS, [list(item) for item in OPTION_TAXONOMY[klass]])
    lines += ["", "## Other outcome classes", ""]
    lines += _table(OTHER_COLUMNS, [[name, " ".join(_option_ids(name))]
                                    for name in OUTCOME_CLASSES if name != klass])
    lines += ["", "## Boundaries", ""]
    lines += ["- " + bullet for bullet in boundary_bullets(header)]
    return "\n".join(lines) + "\n"


def render_options(record_text: str) -> str:
    """Render the options note from a record that first passes validate_record."""
    validate_record(record_text)
    header = parse_record(record_text)[0]
    return render_options_from_header(header)


def _parse_options(text: str) -> Any:
    def bad(detail: str) -> TraceError:
        return options_refusal("options-malformed", detail)

    if not text.endswith("\n"):
        raise bad("the note does not end in a newline")
    lines = text[:-1].split("\n")
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise bad("front matter is missing or unclosed")
    close = lines.index("---", 1)
    header: Dict[str, str] = {}
    order: List[str] = []
    for line in lines[1:close]:
        found = HEADER_RE.match(line)
        if found is None:
            raise bad("a header line is not 'key: value'")
        order.append(found.group(1))
        header[found.group(1)] = found.group(2)
    if order != list(OPTIONS_HEADER_KEYS):
        if any(order == [k for k in OPTIONS_HEADER_KEYS if k != gone]
               for gone in ("decision", "status", "gate")):
            raise options_refusal("options-status", "a decision, status or gate line is missing")
        raise bad("header keys differ from the fixed ordered set")
    sections: Dict[str, List[str]] = {}
    names: List[str] = []
    current: Optional[str] = None
    for line in lines[close + 1:]:
        if line.startswith("## "):
            current = line[3:]
            names.append(current)
            sections[current] = []
        elif line == "":
            continue
        elif current is None:
            raise bad("text before the first section")
        else:
            sections[current].append(line)
    if names != list(OPTIONS_SECTIONS):
        raise bad("sections differ from the fixed ordered set")
    tables: Dict[str, List[List[str]]] = {}
    for name, columns in (("Options for this outcome", OPTION_COLUMNS),
                          ("Other outcome classes", OTHER_COLUMNS)):
        rows = sections[name]
        try:
            head = [_split_row(rows[0]), _split_row(rows[1])] if len(rows) >= 2 else None
            parsed = [_split_row(row) for row in rows[2:]]
        except TraceError:
            raise bad(name + " table is not pipe delimited")
        if head is None or head[0] != list(columns) or head[1] != ["---"] * len(columns):
            raise bad(name + " table columns are wrong")
        if any(len(row) != len(columns) for row in parsed):
            raise bad(name + " table row width is wrong")
        tables[name] = parsed
    for name in ("Evidence", "Boundaries"):
        if any(not line.startswith("- ") for line in sections[name]):
            raise bad(name + " holds a non-bullet line")
    return header, sections, tables


def validate_options(record_text: str, options_text: str) -> str:
    """Recompute the whole note from the record; refuse any difference with a stable code."""
    validate_record(record_text)
    record_header = parse_record(record_text)[0]
    klass = outcome_class(record_header)
    expected = render_options_from_header(record_header)
    # options-hygiene
    bad = HOME_PATTERN.search(options_text) is not None \
        or CREDENTIAL_PATTERN.search(options_text) is not None \
        or CREDENTIAL_ASSIGN.search(options_text) is not None
    for found in EMAIL_PATTERN.finditer(options_text):
        if EMAIL_ALLOWED.search(found.group(0)) is None:
            bad = True
    if bad:
        raise options_refusal("options-hygiene", "the note holds a home path, an email "
                              "address or a credential-shaped token")
    pinned = {"- " + bullet for bullet in boundary_bullets(record_header)}
    for line in options_text.split("\n"):
        if line in pinned:
            continue
        lowered = line.lower()
        if any(phrase in lowered for phrase in DECISION_PHRASES):
            raise options_refusal("options-decision-language",
                                  "a line settles or recommends a choice for the owner")
        if BIOS_CLAIM.search(line) is not None:
            raise options_refusal("options-bios-claim", "a line claims BIOS, HLE or stub code "
                                  "was implemented, added or shipped")
    header, sections, tables = _parse_options(options_text)
    if header["decision"] != "owner-pending" or header["status"] != "blocking-human" \
            or header["gate"] != "G4":
        raise options_refusal("options-status", "decision, status or gate differs from "
                              "owner-pending, blocking-human, G4")
    others = [row[0] for row in tables["Other outcome classes"]]
    if header["outcome_class"] != klass \
            or others != [name for name in OUTCOME_CLASSES if name != klass]:
        raise options_refusal("options-class-mismatch", "the outcome class or the other-class "
                              "table differs from the class recomputed from the record")
    rows = tables["Options for this outcome"]
    if any(not row[3].strip() for row in rows) or [row[0] for row in rows] != _option_ids(klass):
        raise options_refusal("options-does-not-establish", "an option row lacks a "
                              "does_not_establish cell or the option ids differ from the "
                              "taxonomy")
    if sections["Boundaries"] != sorted_pinned(boundary_bullets(record_header)):
        raise options_refusal("options-boundaries", "a pinned Boundaries bullet is missing, "
                              "changed or duplicated")
    if options_text != expected:
        raise options_refusal("options-differs", "the note differs from the note rendered "
                              "from the record")
    return klass


def sorted_pinned(bullets: Sequence[str]) -> List[str]:
    return ["- " + bullet for bullet in bullets]


def check_no_code_change(base: str, repo: Optional[Path] = None) -> List[str]:
    """Paths under src, include, runner and adapters changed between base and HEAD."""
    if BASE_REV.match(base) is None:
        raise options_refusal("options-base-invalid", "the base revision is not 7 to 40 "
                              "lowercase hex characters")
    root = repo if repo is not None else Path(__file__).resolve().parents[2]
    try:
        done = subprocess.run(
            ["git", "diff", "--name-only", base, "HEAD", "--"] + list(CODE_PATHS),
            cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60,
            check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise options_refusal("options-git-failed", "git could not run: %s" % type(exc).__name__)
    if done.returncode != 0:
        raise options_refusal("options-git-failed", "git diff failed for the base revision")
    return [line for line in done.stdout.decode("utf-8", "replace").split("\n") if line]


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, indent=2, ensure_ascii=True, allow_nan=False)


def command_observe(args: argparse.Namespace) -> int:
    stdout_bytes = read_regular(Path(args.stdout), STDOUT_LIMIT, "stdout file")
    trace_bytes = None
    if args.trace is not None:
        trace_bytes = read_regular(Path(args.trace), TRACE_LIMIT, "trace file")
    print(canonical(observe_attempt(stdout_bytes, trace_bytes)))
    return 0


def command_write_control_roms(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    try:
        info = out_dir.lstat()
    except OSError as exc:
        raise refuse("control-rom-write-failed", "output directory: %s" % exc.strerror)
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise refuse("control-rom-write-failed", "output must be a real directory")
    for path in write_control_roms(out_dir):
        print(path.name)
    return 0


def command_synthetic_observation(args: argparse.Namespace) -> int:
    print(canonical(synthetic_observation(args.kind)))
    return 0


def command_render_record(args: argparse.Namespace) -> int:
    raw = read_regular(Path(args.observation), STDOUT_LIMIT, "observation file")
    text = render_record(strict_json_bytes(raw, STDOUT_LIMIT, "observation"))
    validate_record(text)
    try:
        fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except OSError as exc:
        raise refuse("record-write-failed", "output: %s" % exc.strerror)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    os.chmod(args.out, 0o644)
    return 0


def command_validate_record(args: argparse.Namespace) -> int:
    raw = read_regular(Path(args.record), STDOUT_LIMIT, "record file")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise record_refusal("record-malformed", "the record is not UTF-8")
    summary = validate_record(text)
    print("validate-record ok")
    print(summary)
    return 0


def _read_text(path: str, label: str, code: str) -> str:
    raw = read_regular(Path(path), STDOUT_LIMIT, label)
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise refuse(code, "the %s is not UTF-8" % label)


def command_render_options(args: argparse.Namespace) -> int:
    text = render_options(_read_text(args.record, "record file", "record-malformed"))
    try:
        fd = os.open(args.out, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
    except OSError as exc:
        raise refuse("options-write-failed", "output: %s" % exc.strerror)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    os.chmod(args.out, 0o644)
    return 0


def command_validate_options(args: argparse.Namespace) -> int:
    klass = validate_options(_read_text(args.record, "record file", "record-malformed"),
                             _read_text(args.options, "options file", "options-malformed"))
    print("validate-options ok")
    print("outcome_class=" + klass)
    return 0


def command_check_no_code_change(args: argparse.Namespace) -> int:
    changed = check_no_code_change(args.base)
    if changed:
        raise refuse("options-code-changed", "changed paths: " + " ".join(changed))
    print("no-code-change ok")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    observe = sub.add_parser("observe", help="print one separated observation object")
    observe.add_argument("--stdout", required=True, help="runner stdout JSON file")
    observe.add_argument("--trace", help="optional runner trace JSON Lines file")
    observe.set_defaults(handler=command_observe)
    control = sub.add_parser("write-control-roms",
                             help="write the synthetic ARM and Thumb SWI control ROMs")
    control.add_argument("--out", required=True, help="existing output directory")
    control.set_defaults(handler=command_write_control_roms)
    synth = sub.add_parser("synthetic-observation",
                           help="print a synthetic observation object of one kind")
    synth.add_argument("--kind", required=True, choices=SYNTHETIC_KINDS)
    synth.set_defaults(handler=command_synthetic_observation)
    check = sub.add_parser("validate-record", help="validate a tracked record hermetically")
    check.add_argument("--record", required=True)
    check.set_defaults(handler=command_validate_record)
    render = sub.add_parser("render-record", help="render a tracked record from an observation")
    render.add_argument("--observation", required=True)
    render.add_argument("--out", required=True)
    render.set_defaults(handler=command_render_record)
    render_opt = sub.add_parser("render-options", help="render the G4 options note")
    render_opt.add_argument("--record", required=True)
    render_opt.add_argument("--out", required=True)
    render_opt.set_defaults(handler=command_render_options)
    check_opt = sub.add_parser("validate-options", help="recompute and validate the note")
    check_opt.add_argument("--record", required=True)
    check_opt.add_argument("--options", required=True)
    check_opt.set_defaults(handler=command_validate_options)
    nocode = sub.add_parser("check-no-code-change",
                            help="list changed code paths between a base revision and HEAD")
    nocode.add_argument("--base", required=True)
    nocode.set_defaults(handler=command_check_no_code_change)
    # The container commands live in a second module; it is imported only here, so importing
    # this module alone never loads it. A command is private-dependent only through the
    # tuple its register_commands returns.
    global PRIVATE_DEPENDENT_COMMANDS
    import phase44_container
    PRIVATE_DEPENDENT_COMMANDS = PRIVATE_DEPENDENT_COMMANDS | frozenset(
        phase44_container.register_commands(sub))
    return parser


OBSERVATION_READERS = frozenset(("render-record", "render-options", "check-observation",
                                 "finalize-observation", "needs-driver"))


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except BenchError as exc:
        print("refused: %s: %s" % (exc.code, exc.detail), file=sys.stderr)
        return int(getattr(exc, "exit_code", 2))
    except (KeyError, TypeError, ValueError, AttributeError, IndexError):
        # A hand-edited or truncated observation must refuse with a stable code, not a
        # traceback that prints host paths. Only the commands that read one are covered.
        if args.command not in OBSERVATION_READERS:
            raise
        print("refused: observation-malformed: the observation file is malformed",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    # Run through the normal module so the container module and main() share one copy of
    # the error type (as __main__ this file would be loaded a second time on import).
    import phase44_trace as _entry
    sys.exit(_entry.main())
