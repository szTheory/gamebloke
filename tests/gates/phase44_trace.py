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
import json
import os
import re
import stat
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
EEPROM_WINDOW = (0x0D000000, 0x0DFFFFFF)
TRACE_FULL = "trace-output-full"
CONTROL_KINDS = ("arm-swi", "thumb-swi")
CONTROL_ROM_SIZE = 512
PRIVATE_DEPENDENT_COMMANDS = frozenset()
PRIVATE_FREE_COMMANDS = frozenset({"observe", "write-control-roms"})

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
        if address >= SRAM_FLASH_BASE:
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
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.handler(args))
    except BenchError as exc:
        print("refused: %s" % exc.code, file=sys.stderr)
        return int(getattr(exc, "exit_code", 2))


if __name__ == "__main__":
    sys.exit(main())
