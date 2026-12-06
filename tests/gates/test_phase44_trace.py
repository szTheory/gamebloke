"""Hermetic tests for the Phase 44 stop-attribution helper.

No private/ evidence, Docker or host runner is needed. Every runner result and trace line
is synthetic and built from the helper's own control ROM bytes.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

import phase44_trace as trace

ARM_SHA = "0c1fd1f1ea4d8cc99524a4ec2c318144eb3aeb9c841af22bb942a146341eb724"
OTHER_SHA = "91f0c83f750d5ba74fca373097247b8d1148f8c200a8b7bb72fa44433bf85ba0"
ARM_EXCEPTION_LINE = (
    '{"sequence":"0","guest_cycle":"15","category":4,"instruction_address":"0x08000000",'
    '"opcode":"0xef0b0000","address":"0x00000000","value":"0x00000000","width":0,'
    '"access_class":0,"bus_outcome":0,"exception_kind":3}')
THUMB_EXCEPTION_LINE = (
    '{"sequence":"0","guest_cycle":"29","category":4,"instruction_address":"0x08000008",'
    '"opcode":"0x0000df0b","address":"0x00000000","value":"0x00000000","width":0,'
    '"access_class":0,"bus_outcome":0,"exception_kind":3}')
PLANTED_VALUE = "0xDEADBEEF"


def run_json(**over: Any) -> Dict[str, Any]:
    """Fresh minimal runner result for the ARM SWI control stop."""
    doc: Dict[str, Any] = {
        "status": "GUEST_STOP", "reason": "no-bios-swi", "termination": "no-bios-swi",
        "refusal": None,
        "fixture": {"id": None, "ran": True, "rom_sha256": ARM_SHA},
        "claim": {"machine": "agb", "boot": "direct-start", "bios_provider": "none",
                  "cart": {"kind": "rom-only", "rom_sha256": ARM_SHA}},
        "time": {"cycles": "15", "instructions": "1"},
        "phase10": {"profile_version": 16,
                    "frame": {"state": "incomplete", "reason": "incomplete"}},
        "trace": None,
    }
    doc.update(over)
    return doc


def encode(doc: Any) -> bytes:
    return json.dumps(doc).encode("utf-8")


def refused_json() -> Dict[str, Any]:
    return run_json(
        status="REFUSED", reason="rom-refused-by-loader", termination="refused-before-run",
        refusal={"code": "rom-too-short", "postcondition": "guest-not-executed"},
        fixture={"id": None, "ran": False, "rom_sha256": None},
        claim={"machine": "agb", "boot": "direct-start", "bios_provider": "none",
               "cart": {"kind": "rom-only", "rom_sha256": None}},
        time={"cycles": "0", "instructions": "0"},
        phase10={"profile_version": 16, "frame": None})


def open_failure_json(status: str, reason: str) -> Dict[str, Any]:
    doc = refused_json()
    doc.update(status=status, reason=reason, termination="refused-before-run", refusal=None)
    return doc


def bus_line(index: int, address: int, value: str = "0x00000000") -> str:
    return json.dumps({
        "sequence": str(index), "guest_cycle": "1", "category": 2,
        "instruction_address": "0x08000000", "opcode": "0x00000000",
        "address": "0x%08x" % address, "value": value, "width": 4, "access_class": 0,
        "bus_outcome": 4, "exception_kind": 0})


def dma_line(index: int, source: str, destination: str) -> str:
    return json.dumps({
        "sequence": str(index), "guest_cycle": "1", "category": 8,
        "instruction_address": "0x08000000", "opcode": "0x00000000",
        "address": "0x00000000", "value": PLANTED_VALUE, "width": 4, "access_class": 0,
        "bus_outcome": 0, "exception_kind": 0,
        "dma": {"owner": "dma", "channel": 0, "source_address": source,
                "destination_address": destination, "value": PLANTED_VALUE}})


def lines(*items: str) -> bytes:
    return ("\n".join(items) + "\n").encode("utf-8")


def parsed(*items: str) -> List[Dict[str, Any]]:
    return trace.parse_trace_lines(lines(*items), None)


def attempt(**over: Any) -> Dict[str, Any]:
    base = trace.parse_run_json(encode(run_json()))
    base.update(over)
    return base


def observation(att: Dict[str, Any], exception: Optional[Dict[str, Any]] = None,
                with_trace: bool = True) -> Dict[str, Any]:
    return {"attempt": att, "trace": {"records": 1, "complete": True, "mask": 4}
            if with_trace else None, "exception": exception, "backup": None}


class RefusalCase(unittest.TestCase):
    def refusal(self, call: Any, code: str) -> None:
        with self.assertRaises(trace.TraceError if code.startswith(("runner-", "trace-"))
                               else trace.BenchError) as ctx:
            call()
        self.assertEqual(ctx.exception.code, code)


class DecodeTests(unittest.TestCase):
    def record(self, opcode: int, category: int = 4, kind: int = 3) -> Dict[str, Any]:
        return {"category": category, "exception_kind": kind, "opcode": opcode,
                "instruction_address": 0x08000000}

    def test_arm_comment(self) -> None:
        got = trace.decode_swi(self.record(0xEF0B0000))
        assert got is not None
        self.assertEqual((got["isa"], got["comment"]), ("arm", "0x0b0000"))
        self.assertEqual(got["pc"], "0x08000000")

    def test_thumb_comment(self) -> None:
        got = trace.decode_swi(self.record(0x0000DF0B))
        assert got is not None
        self.assertEqual((got["isa"], got["comment"]), ("thumb", "0x0b"))

    def test_boundary(self) -> None:
        low = trace.decode_swi(self.record(0x0000FFFF))
        high = trace.decode_swi(self.record(0x00010000))
        assert low is not None and high is not None
        self.assertEqual(low["isa"], "thumb")
        self.assertEqual(high["isa"], "arm")

    def test_not_swi(self) -> None:
        self.assertIsNone(trace.decode_swi(self.record(0xEF0B0000, kind=1)))
        self.assertIsNone(trace.decode_swi(self.record(0xEF0B0000, category=2)))

    def test_opcode_text_is_padded(self) -> None:
        got = trace.decode_swi(self.record(0x0000DF0B))
        assert got is not None
        self.assertEqual(got["opcode"], "0x0000df0b")

    def test_no_service_name(self) -> None:
        text = json.dumps(trace.decode_swi(self.record(0xEF0B0000))).lower()
        for name in ("cpuset", "vblank", "service", "halt", "div"):
            self.assertNotIn(name, text)

    def test_first_exception_other_kind(self) -> None:
        got = trace.first_exception([self.record(0xE7F000F0, kind=2)])
        assert got is not None
        self.assertEqual((got["kind"], got["exception_kind"]), ("other", 2))
        self.assertIsNone(trace.first_exception([]))

    def test_first_exception_from_trace_lines(self) -> None:
        got = trace.first_exception(parsed(ARM_EXCEPTION_LINE))
        assert got is not None
        self.assertEqual((got["isa"], got["comment"]), ("arm", "0x0b0000"))
        got = trace.first_exception(parsed(THUMB_EXCEPTION_LINE))
        assert got is not None
        self.assertEqual((got["isa"], got["pc"]), ("thumb", "0x08000008"))


class ObserveParseTests(RefusalCase):
    def test_minimal_parses(self) -> None:
        att = trace.parse_run_json(encode(run_json()))
        self.assertEqual((att["status"], att["cycles"], att["instructions"]),
                         ("GUEST_STOP", 15, 1))
        self.assertFalse(trace.open_failure(att))

    def test_duplicate_key(self) -> None:
        raw = b'{"status":"a","status":"b"}'
        self.refusal(lambda: trace.parse_run_json(raw), "duplicate-key")

    def test_nan(self) -> None:
        raw = encode(run_json()).replace(b'"cycles": "15"', b'"cycles": NaN')
        self.assertNotEqual(raw, encode(run_json()))
        self.refusal(lambda: trace.parse_run_json(raw), "invalid-json-constant")

    def test_oversize(self) -> None:
        raw = b" " * (trace.STDOUT_LIMIT + 1)
        self.refusal(lambda: trace.parse_run_json(raw), "input-too-large")

    def test_missing_claim(self) -> None:
        doc = run_json()
        del doc["claim"]
        self.refusal(lambda: trace.parse_run_json(encode(doc)), "runner-json-malformed")

    def test_non_decimal_cycles(self) -> None:
        doc = run_json(time={"cycles": "0x0f", "instructions": "1"})
        self.assertNotEqual(doc, run_json())
        self.refusal(lambda: trace.parse_run_json(encode(doc)), "runner-json-malformed")

    def test_count_mismatch(self) -> None:
        raw = lines(ARM_EXCEPTION_LINE)
        self.assertEqual(len(trace.parse_trace_lines(raw, 1)), 1)
        self.refusal(lambda: trace.parse_trace_lines(raw, 2), "trace-count-mismatch")

    def test_non_increasing_sequence(self) -> None:
        second = bus_line(0, 0x08000000)
        self.assertEqual(len(parsed(bus_line(0, 0x08000000), bus_line(1, 0x08000004))), 2)
        self.refusal(lambda: parsed(bus_line(0, 0x08000000), second), "trace-malformed")

    def test_line_not_object(self) -> None:
        self.refusal(lambda: trace.parse_trace_lines(b"[1]\n", None), "trace-malformed")

    def test_too_many_lines(self) -> None:
        raw = b"{}\n" * (trace.MAX_TRACE_RECORDS + 1)
        self.refusal(lambda: trace.parse_trace_lines(raw, None), "trace-malformed")

    def test_trace_output_full_keeps_partial(self) -> None:
        doc = run_json(status="HARNESS_FAIL", reason="trace-output-full",
                       termination="trace-output-full",
                       trace={"mask": "2", "count": "2", "capacity": "2",
                              "complete": False, "emitted": True})
        obs = trace.observe_attempt(
            encode(doc), lines(bus_line(0, 0x08000000), bus_line(1, 0x08000004)))
        self.assertFalse(obs["trace"]["complete"])
        self.assertEqual(obs["trace"]["records"], 2)

    def test_loader_refusal(self) -> None:
        att = trace.parse_run_json(encode(refused_json()))
        self.assertEqual(att["refusal_code"], "rom-too-short")
        self.assertIsNone(att["frame_state"])
        self.assertFalse(att["ran"])
        self.assertFalse(trace.open_failure(att))

    def test_open_failures(self) -> None:
        cases = (("MISSING", "rom-file-not-found", "rom-missing"),
                 ("HARNESS_FAIL", "rom-open-failed", "rom-unreadable-in-container"))
        for status, reason, mapped in cases:
            att = trace.parse_run_json(encode(open_failure_json(status, reason)))
            self.assertTrue(trace.open_failure(att))
            self.assertEqual(trace.open_failure_reason(att), mapped)
        other = trace.parse_run_json(encode(open_failure_json("HARNESS_FAIL", "something")))
        self.assertTrue(trace.open_failure(other))
        self.assertIsNone(trace.open_failure_reason(other))

    def test_ran_with_null_frame_is_malformed(self) -> None:
        doc = run_json(phase10={"profile_version": 16, "frame": None})
        self.refusal(lambda: trace.parse_run_json(encode(doc)), "runner-json-malformed")

    def test_not_ran_with_frame_parses(self) -> None:
        doc = refused_json()
        doc["phase10"]["frame"] = {"state": "invalid", "reason": "incomplete"}
        att = trace.parse_run_json(encode(doc))
        self.assertEqual(att["frame_state"], "invalid")

    def test_observe_without_trace(self) -> None:
        obs = trace.observe_attempt(encode(run_json()), None)
        self.assertIsNone(obs["trace"])
        self.assertIsNone(obs["exception"])
        self.assertIsNone(obs["backup"])

    def test_observe_with_exception(self) -> None:
        doc = run_json(trace={"mask": "4", "count": "1", "capacity": "8",
                              "complete": True, "emitted": True})
        obs = trace.observe_attempt(encode(doc), lines(ARM_EXCEPTION_LINE))
        self.assertEqual(obs["exception"]["isa"], "arm")
        self.assertEqual(obs["backup"]["sram_flash"], 0)

    def test_cli_observe_and_refusal(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p44-unit-") as tmp:
            good = Path(tmp) / "run.json"
            good.write_bytes(encode(run_json()))
            bad = Path(tmp) / "bad.json"
            bad.write_bytes(b"{}")
            with contextlib.redirect_stdout(io.StringIO()), \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(trace.main(["observe", "--stdout", str(good)]), 0)
                self.assertEqual(trace.main(["observe", "--stdout", str(bad)]), 2)


class BackupScanTests(unittest.TestCase):
    def test_sram_flash_and_first(self) -> None:
        got = trace.scan_backup(parsed(bus_line(0, 0x0E000010), bus_line(1, 0x0F000000)))
        self.assertEqual(got["sram_flash"], 2)
        self.assertEqual(got["first_sram_flash"], "0x0e000010")
        self.assertEqual(got["eeprom_candidate"], 0)

    def test_eeprom_candidate(self) -> None:
        got = trace.scan_backup(parsed(bus_line(0, 0x0D000004)))
        self.assertEqual((got["eeprom_candidate"], got["first_eeprom_candidate"]),
                         (1, "0x0d000004"))
        self.assertEqual(got["sram_flash"], 0)

    def test_rom_addresses_count_as_neither(self) -> None:
        got = trace.scan_backup(parsed(bus_line(0, 0x08000000), bus_line(1, 0x0C000000)))
        self.assertEqual((got["sram_flash"], got["eeprom_candidate"]), (0, 0))

    def test_dma_source_and_destination(self) -> None:
        got = trace.scan_backup(parsed(dma_line(0, "0x0E000000", "0x02000000"),
                                       dma_line(1, "0x08000000", "0x0D000100")))
        self.assertEqual(got["sram_flash"], 1)
        self.assertEqual(got["eeprom_candidate"], 1)
        got = trace.scan_backup(parsed(dma_line(0, "0x0e000000", "0x02000000")))
        self.assertEqual(got["sram_flash"], 1)

    def test_value_never_printed(self) -> None:
        records = parsed(bus_line(0, 0x0E000000, PLANTED_VALUE),
                         dma_line(1, "0x0E000000", "0x0D000100"))
        self.assertNotIn("DEADBEEF", json.dumps(trace.scan_backup(records)).upper())
        doc = run_json(trace={"mask": "14", "count": "2", "capacity": "8",
                              "complete": True, "emitted": True})
        obs = trace.observe_attempt(
            encode(doc), lines(bus_line(0, 0x0E000000, PLANTED_VALUE),
                               dma_line(1, "0x0E000000", "0x0D000100")))
        text = trace.canonical(obs)
        self.assertNotIn("DEADBEEF", text.upper())
        self.assertNotIn('"value"', text)

    def test_empty(self) -> None:
        got = trace.scan_backup([])
        self.assertEqual((got["records_scanned"], got["sram_flash"], got["eeprom_candidate"]),
                         (0, 0, 0))
        self.assertIsNone(got["first_sram_flash"])
        self.assertIsNone(got["first_eeprom_candidate"])


class AttemptConsistencyTests(unittest.TestCase):
    def test_equal_attempts_pass(self) -> None:
        self.assertIsNone(trace.check_attempts([attempt(), attempt(), attempt()]))

    def test_changed_execution_fields(self) -> None:
        for key, value in (("cycles", 16), ("instructions", 2), ("reason", "no-bios-irq"),
                           ("status", "TIMEOUT")):
            changed = attempt(**{key: value})
            self.assertNotEqual(changed, attempt())
            self.assertEqual(trace.check_attempts([attempt(), changed, attempt()]),
                             "attempt-mismatch", key)

    def test_changed_profile_fields(self) -> None:
        for key, value in (("rom_sha256", OTHER_SHA), ("profile_version", 17),
                           ("machine", "other"), ("boot", "bios"), ("bios_provider", "x"),
                           ("cart_kind", "flash")):
            changed = attempt(**{key: value})
            self.assertNotEqual(changed, attempt())
            self.assertEqual(trace.check_attempts([attempt(), changed]),
                             "attempt-profile-mismatch", key)

    def test_overflow_attempt_exempt_from_execution_fields_only(self) -> None:
        over = attempt(termination="trace-output-full", status="HARNESS_FAIL",
                       reason="trace-output-full", cycles=99, instructions=7)
        self.assertIsNone(trace.check_attempts([attempt(), attempt(), over]))
        over_profile = dict(over, rom_sha256=OTHER_SHA)
        self.assertEqual(trace.check_attempts([attempt(), attempt(), over_profile]),
                         "attempt-profile-mismatch")

    def test_accepts_observation_objects(self) -> None:
        self.assertIsNone(trace.check_attempts([observation(attempt()), observation(attempt())]))
        self.assertEqual(
            trace.check_attempts([observation(attempt()), observation(attempt(cycles=1))]),
            "attempt-mismatch")


class NeedsDriverTests(unittest.TestCase):
    SWI = {"kind": "swi", "isa": "arm"}

    def three(self, baseline: Dict[str, Any], exception: Optional[Dict[str, Any]],
              bus: Dict[str, Any], with_trace: bool = True) -> List[Dict[str, Any]]:
        return [observation(baseline, with_trace=False),
                observation(attempt(), exception, with_trace=with_trace),
                observation(bus)]

    def test_open_failure_and_refusal_false(self) -> None:
        for source in (open_failure_json("MISSING", "rom-file-not-found"), refused_json()):
            att = trace.parse_run_json(encode(source))
            self.assertFalse(trace.needs_driver(self.three(att, None, att)))

    def test_swi_stop_complete_bus_false(self) -> None:
        self.assertFalse(trace.needs_driver(self.three(attempt(), self.SWI, attempt())))

    def test_bus_overflow_true_then_false(self) -> None:
        over = attempt(termination="trace-output-full")
        self.assertTrue(trace.needs_driver(self.three(attempt(), self.SWI, over)))
        self.assertFalse(trace.needs_driver(self.three(attempt(), self.SWI, attempt())))

    def test_missing_exception_record_true_then_false(self) -> None:
        self.assertTrue(trace.needs_driver(self.three(attempt(), None, attempt())))
        self.assertFalse(trace.needs_driver(self.three(attempt(), self.SWI, attempt())))

    def test_timeout_with_overflow_false(self) -> None:
        timeout = attempt(status="TIMEOUT", termination="timeout")
        over = attempt(termination="trace-output-full")
        self.assertFalse(trace.needs_driver(self.three(timeout, None, over)))

    def test_refused_status_false(self) -> None:
        refused = attempt(status="REFUSED")
        self.assertFalse(trace.needs_driver(self.three(refused, None, attempt())))


class ControlRomTests(RefusalCase):
    def test_arm_image(self) -> None:
        image = trace.control_rom_bytes("arm-swi")
        self.assertEqual(len(image), 512)
        self.assertEqual(int.from_bytes(image[0:4], "little"), 0xEF0B0000)
        self.assertEqual(image[4:], bytes(508))

    def test_thumb_image(self) -> None:
        image = trace.control_rom_bytes("thumb-swi")
        self.assertEqual(len(image), 512)
        self.assertEqual(int.from_bytes(image[0:4], "little"), 0xE28F0001)
        self.assertEqual(int.from_bytes(image[4:8], "little"), 0xE12FFF10)
        self.assertEqual(int.from_bytes(image[8:10], "little"), 0xDF0B)
        self.assertEqual(image[10:], bytes(502))

    def test_unknown_kind_and_distinct(self) -> None:
        self.refusal(lambda: trace.control_rom_bytes("other"), "unknown-control-rom")
        self.assertNotEqual(trace.control_rom_bytes("arm-swi"),
                            trace.control_rom_bytes("thumb-swi"))

    def test_write_refuses_overwrite_and_sets_mode(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p44-unit-") as tmp:
            paths = trace.write_control_roms(Path(tmp))
            self.assertEqual([p.name for p in paths], ["arm-swi.gba", "thumb-swi.gba"])
            self.assertEqual(os.stat(paths[0]).st_mode & 0o777, 0o600)
            self.refusal(lambda: trace.write_control_roms(Path(tmp)),
                         "control-rom-write-failed")


if __name__ == "__main__":
    unittest.main()
