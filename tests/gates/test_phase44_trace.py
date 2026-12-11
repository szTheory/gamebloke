"""Hermetic tests for the Phase 44 stop-attribution helper.

No private/ evidence, Docker or host runner is needed. Every runner result and trace line
is synthetic and built from the helper's own control ROM bytes.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional

import phase44_testutil as testutil
import phase44_trace as trace
import planning_guard
import test_phase44_container as _container_tests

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

    def test_sram_flash_window_is_bounded(self) -> None:
        got = trace.scan_backup(parsed(bus_line(0, 0x0FFFFFFF)))
        self.assertEqual((got["sram_flash"], got["first_sram_flash"]), (1, "0x0fffffff"))
        for address in (0x10000000, 0x7FFFFFFF, 0xFFFFFFFF):
            got = trace.scan_backup(parsed(bus_line(0, address)))
            self.assertEqual((got["sram_flash"], got["eeprom_candidate"]), (0, 0), hex(address))
        got = trace.scan_backup(parsed(bus_line(0, 0x0DFFFFFF), bus_line(1, 0x0E000000)))
        self.assertEqual((got["eeprom_candidate"], got["sram_flash"]), (1, 1))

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


HOME_EXAMPLE = "/Us" + "ers/someone/x"
EMAIL_EXAMPLE = "someone@" + "corp.invalid"


def rendered(kind: str) -> str:
    return trace.render_record(trace.synthetic_observation(kind))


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


def edit_line(text: str, prefix: str, old: str, new: str) -> str:
    lines = text.split("\n")
    hits = [i for i, line in enumerate(lines) if line.startswith(prefix)]
    assert len(hits) == 1, prefix
    assert old in lines[hits[0]], old
    lines[hits[0]] = lines[hits[0]].replace(old, new, 1)
    return "\n".join(lines)


def header_of(text: str) -> Dict[str, str]:
    return trace.parse_record(text)[0]


class RenderTests(RefusalCase):
    def test_every_kind_renders_and_validates(self) -> None:
        for kind in trace.SYNTHETIC_KINDS:
            with self.subTest(kind=kind):
                text = rendered(kind)
                self.assertTrue(text.startswith("---\nschema: gamebloke.phase44-trace/1\n"))
                self.assertIn(trace.validate_record(text).split()[0], ("outcome=executed",
                                                                        "outcome=blocked"))

    def test_rendering_is_deterministic(self) -> None:
        for kind in trace.SYNTHETIC_KINDS:
            self.assertEqual(rendered(kind), rendered(kind))

    def test_header_key_order_and_sections(self) -> None:
        text = rendered("executed-arm")
        keys = [line.split(":", 1)[0] for line in text.split("\n")[1:34]]
        self.assertEqual(keys, list(trace.HEADER_KEYS))
        sections = [line for line in text.split("\n") if line.startswith("## ")]
        self.assertEqual(sections, ["## Observations", "## Controls", "## Attempts",
                                    "## Limitations"])

    def test_blocked_records_hold_only_not_run_observation_values(self) -> None:
        for kind in trace.SYNTHETIC_KINDS:
            if not kind.startswith("blocked-"):
                continue
            header = header_of(rendered(kind))
            with self.subTest(kind=kind):
                for key in trace.OBSERVATION_KEYS + ("rom_sha256",):
                    self.assertEqual(header[key], "not-run")
                self.assertEqual(header["attempts"], "0")
                self.assertEqual(header["presentation"], "not-observed")

    def test_no_home_path_or_email(self) -> None:
        for kind in trace.SYNTHETIC_KINDS:
            text = rendered(kind)
            self.assertIsNone(trace.HOME_PATTERN.search(text))
            self.assertIsNone(trace.EMAIL_PATTERN.search(text))

    def test_observation_rows_match_header(self) -> None:
        for kind in trace.SYNTHETIC_KINDS:
            text = rendered(kind)
            header, tables, _ = trace.parse_record(text)
            self.assertEqual(tables["Observations"], trace.observation_rows(header))

    def test_presentation_is_never_observed(self) -> None:
        for kind in trace.SYNTHETIC_KINDS:
            self.assertEqual(header_of(rendered(kind))["presentation"], "not-observed")

    def test_rom_digest_policy(self) -> None:
        self.assertEqual(header_of(rendered("executed-arm"))["rom_sha256"], "omitted")
        self.assertRegex(header_of(rendered("executed-thumb"))["rom_sha256"], "^[0-9a-f]{64}$")
        self.assertRegex(header_of(rendered("executed-driver"))["rom_sha256"],
                         "^[0-9a-f]{64}$")

    def test_isa_and_comment(self) -> None:
        arm = header_of(rendered("executed-arm"))
        thumb = header_of(rendered("executed-thumb"))
        self.assertEqual((arm["swi_isa"], arm["swi_comment"], arm["stop_pc"]),
                         ("arm", "0x0b0000", "0x08000000 (exception-trace)"))
        self.assertEqual((thumb["swi_isa"], thumb["swi_comment"]), ("thumb", "0x0b"))

    def test_stop_pc_sources_and_kinds(self) -> None:
        driver = header_of(rendered("executed-driver"))
        self.assertTrue(driver["stop_pc"].endswith("(driver)"))
        self.assertEqual(driver["backup_region_access"], "observed")
        other = header_of(rendered("executed-other-stop"))
        self.assertEqual((other["first_stop_kind"], other["stop_pc"], other["swi_isa"]),
                         ("other", "not-observed", "not-applicable"))
        timeout = header_of(rendered("executed-timeout"))
        self.assertEqual((timeout["first_stop_kind"], timeout["stop_pc"]),
                         ("none", "not-applicable"))
        self.assertEqual(timeout["backup_scope"], "up-to-trace-record 4096")

    def test_loader_refusal_renders_not_applicable(self) -> None:
        header = header_of(rendered("executed-refused"))
        self.assertEqual(header["loader_admission"], "refused:rom-too-short")
        for key in trace.OBSERVATION_KEYS[1:]:
            self.assertEqual(header[key], "not-applicable")
        self.assertEqual(header["attempts"], "1")

    def test_cleanup_pending_refused(self) -> None:
        obs = trace.synthetic_observation("executed-arm")
        obs["cleanup"] = "pending"
        self.refusal(lambda: trace.render_record(obs), "observation-cleanup-pending")

    def test_open_failure_is_not_an_executed_record(self) -> None:
        obs = trace.synthetic_observation("executed-arm")
        att = obs["attempts"][0]["observed"]["attempt"]
        att["ran"] = False
        att["status"] = "MISSING"
        self.refusal(lambda: trace.render_record(obs), "observation-open-failure-not-blocked")

    def test_other_observation_refusals(self) -> None:
        obs = trace.synthetic_observation("executed-arm")
        obs["attempts"][1]["observed"]["exception"] = None
        self.refusal(lambda: trace.render_record(obs), "observation-swi-unobserved")
        obs = trace.synthetic_observation("executed-arm")
        obs["attempts"][2]["observed"]["attempt"] = dict(
            obs["attempts"][2]["observed"]["attempt"], cycles=99)
        self.refusal(lambda: trace.render_record(obs), "observation-attempt-mismatch")
        obs = trace.synthetic_observation("executed-arm")
        obs["attempts"][1]["observed"]["attempt"]["profile_version"] = 15
        self.refusal(lambda: trace.render_record(obs), "observation-profile-mismatch")
        obs = trace.synthetic_observation("executed-arm")
        obs["controls"][1]["result"] = "fail"
        obs["controls"][1]["observed"] = "ok"
        self.refusal(lambda: trace.render_record(obs), "observation-controls-not-passing")
        obs = trace.synthetic_observation("executed-thumb")
        obs["attempts"][0]["observed"]["attempt"]["rom_sha256"] = None
        self.refusal(lambda: trace.render_record(obs), "observation-rom-sha-missing")
        obs = trace.synthetic_observation("executed-other-stop")
        obs["attempts"][1]["observed"]["exception"] = trace._swi_exception("arm")
        self.refusal(lambda: trace.render_record(obs), "observation-stop-mismatch")
        obs = trace.synthetic_observation("executed-arm")
        obs["schema"] = "other"
        self.refusal(lambda: trace.render_record(obs), "observation-malformed")

    def test_no_bus_trace_is_indeterminate(self) -> None:
        obs = trace.synthetic_observation("executed-arm")
        bus = obs["attempts"][2]
        bus["observed"]["trace"] = None
        bus["observed"]["backup"] = None
        bus["trace_sha256"] = None
        text = trace.render_record(obs)
        trace.validate_record(text)
        header = header_of(text)
        self.assertEqual((header["backup_region_access"], header["backup_scope"]),
                         ("indeterminate", "no-bus-trace"))

    def test_trace_cut_short_uses_trace_record_scope(self) -> None:
        obs = trace.synthetic_observation("executed-arm")
        obs["attempts"][2]["observed"]["trace"]["complete"] = False
        header = header_of(trace.render_record(obs))
        self.assertEqual(header["backup_scope"], "up-to-trace-record 1")

    def test_blocked_reasons_and_controls_covered(self) -> None:
        reasons = set()
        for kind in trace.SYNTHETIC_KINDS:
            if kind.startswith("blocked-"):
                reasons.add(trace.synthetic_observation(kind)["blocked_reason"])
        self.assertEqual(reasons, set(trace.BLOCKED_REASONS))
        self.assertEqual(set(trace.CONTROL_REASON), set(trace.CONTROL_IDS))
        self.assertEqual(set(trace.CONTROL_EXPECT), set(trace.CONTROL_IDS))
        self.assertEqual(len(trace.CONTROL_IDS), 12)

    def test_decoy_unreadable_control_maps_to_rom_unreadable(self) -> None:
        obs = trace.synthetic_observation("blocked-rom-unreadable")
        obs["controls"] = trace._controls_rows("decoy-readable")
        text = trace.render_record(obs)
        self.assertEqual(trace.validate_record(text),
                         "outcome=blocked blocked_reason=rom-unreadable-in-container")

    def test_cli_render_never_overwrites_and_validates(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p44-unit-") as tmp:
            src = Path(tmp) / "obs.json"
            src.write_text(trace.canonical(trace.synthetic_observation("executed-arm")))
            out = Path(tmp) / "record.md"
            self.assertEqual(trace.main(["render-record", "--observation", str(src),
                                         "--out", str(out)]), 0)
            self.assertEqual(os.stat(out).st_mode & 0o777, 0o644)
            self.assertEqual(out.read_text(), rendered("executed-arm"))
            stderr = io.StringIO()
            with contextlib.redirect_stderr(stderr):
                code = trace.main(["render-record", "--observation", str(src),
                                   "--out", str(out)])
            self.assertEqual(code, 2)
            self.assertIn("record-write-failed", stderr.getvalue())

    def test_cli_validate_reports_stable_code(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-p44-unit-") as tmp:
            good = Path(tmp) / "good.md"
            good.write_text(rendered("executed-arm"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(trace.main(["validate-record", "--record", str(good)]), 0)
            self.assertIn("validate-record ok", out.getvalue())
            bad = Path(tmp) / "bad.md"
            bad.write_text(edit(rendered("executed-arm"), "swi_comment: 0x0b0000",
                                "swi_comment: 0x0c0000"))
            err = io.StringIO()
            out = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
                self.assertEqual(trace.main(["validate-record", "--record", str(bad)]), 2)
            self.assertIn("record-swi-mismatch", err.getvalue())
            self.assertNotIn("validate-record ok", out.getvalue())


def _row_edit(text: str, attempt: str, old: str, new: str) -> str:
    return edit_line(text, "| %s | " % attempt, old, new)


def _refused_with_three_rows() -> str:
    text = rendered("executed-refused")
    text = edit(text, "attempts: 1", "attempts: 3")
    row = [line for line in text.split("\n") if line.startswith("| 1 | runner")][0]
    extra = row.replace("| 1 | runner | baseline", "| 2 | runner | exception", 1) + "\n" \
        + row.replace("| 1 | runner | baseline", "| 3 | runner | bus-dma-exception", 1)
    return text.replace(row, row + "\n" + extra, 1)


def _claim_changed() -> str:
    text = rendered("executed-arm")
    line = [x for x in text.split("\n") if x.startswith("claim: ")][0]
    return text.replace(line, "claim: this run only", 1)


def mutation_cases() -> List[Any]:
    arm = rendered("executed-arm")
    return [
        ("swi comment changed", edit(arm, "swi_comment: 0x0b0000", "swi_comment: 0x0c0000"),
         "record-swi-mismatch"),
        ("swi isa flipped", edit(arm, "swi_isa: arm", "swi_isa: thumb"), "record-swi-mismatch"),
        ("swi opcode changed", edit(arm, "swi_opcode: 0xef0b0000", "swi_opcode: 0xef0c0000"),
         "record-swi-mismatch"),
        ("swi kind with other reason",
         edit(arm, "stop_reason: no-bios-swi", "stop_reason: unsupported-instruction"),
         "record-swi-mismatch"),
        ("other kind with swi fields",
         edit(rendered("executed-other-stop"), "swi_isa: not-applicable", "swi_isa: arm"),
         "record-swi-mismatch"),
        ("presentation changed", edit(arm, "presentation: not-observed",
                                      "presentation: observed-black"), "record-header-value"),
        ("presentation reason changed", edit(
            arm, "presentation_reason: headless run, no frontend", "presentation_reason: headless"),
         "record-claim-changed"),
        ("owner observation changed", edit(
            arm, "owner_observation: owner-reported black screen, not a measurement",
            "owner_observation: owner reported"), "record-claim-changed"),
        ("claim changed", _claim_changed(), "record-claim-changed"),
        ("claim deleted", drop_line(arm, "claim: "), "record-claim-changed"),
        ("limitation deleted", drop_line(arm, "- Save denial is"), "record-claim-changed"),
        ("playable claim inserted", arm + "The game is playable.\n", "record-claim-overreach"),
        ("compatibility claim inserted", arm + "Good compatibility.\n", "record-claim-overreach"),
        ("no save device phrase", arm + "The game has no save device.\n",
         "record-backup-overclaim"),
        ("save-less phrase", arm + "A save-less game.\n", "record-backup-overclaim"),
        ("none observed free text", arm + "None observed anywhere.\n", "record-backup-overclaim"),
        ("executed with blocked reason", edit(arm, "blocked_reason: none",
                                              "blocked_reason: rom-missing"),
         "record-blocked-inconsistent"),
        ("blocked with cycles", edit(rendered("blocked-docker-unavailable"), "cycles: not-run",
                                     "cycles: 12"), "record-blocked-inconsistent"),
        ("blocked with admission", edit(rendered("blocked-docker-unavailable"),
                                        "loader_admission: not-run", "loader_admission: admitted"),
         "record-blocked-inconsistent"),
        ("blocked reason mismatch", edit(rendered("blocked-inspect-mismatch"),
                                         "blocked_reason: inspect-mismatch",
                                         "blocked_reason: control-failed"),
         "record-blocked-inconsistent"),
        ("blocked controls header disagrees", edit(
            rendered("blocked-control-failed"), "controls: fail", "controls: pass"),
         "record-blocked-inconsistent"),
        ("blocked rom-missing with a failing control", edit(
            rendered("blocked-control-failed"), "blocked_reason: control-failed",
            "blocked_reason: rom-missing"), "record-blocked-inconsistent"),
        ("no-build reason with controls run", edit(
            rendered("blocked-control-failed"), "blocked_reason: control-failed",
            "blocked_reason: docker-unavailable"), "record-blocked-inconsistent"),
        ("blocked with attempts", edit(rendered("blocked-rom-missing"), "attempts: 0",
                                       "attempts: 1"), "record-blocked-inconsistent"),
        ("executed with not-run identity", edit(
            arm, "container_user: 65534:65534", "container_user: not-run"),
         "record-blocked-inconsistent"),
        ("control row deleted", drop_line(arm, "| parity-thumb-swi |"), "record-controls"),
        ("control pass changed to fail", edit(
            arm, "| inspect-config | ok | ok | pass |", "| inspect-config | ok | denied | fail |"),
         "record-controls"),
        ("control expect changed", edit(
            arm, "| shm-absent | denied | denied | pass |", "| shm-absent | ok | ok | pass |"),
         "record-controls"),
        ("attempt cycles differ", _row_edit(arm, "2", "| 15 | 1 |", "| 16 | 1 |"),
         "record-attempts"),
        ("baseline reason differs", _row_edit(arm, "1", "| no-bios-swi |", "| other-stop |"),
         "record-attempts"),
        ("free-text status on every runner row", arm.replace(
            "| GUEST_STOP |", "| GUEST_STOP the game reads its cartridge save fine |"),
         "record-attempts"),
        ("free-text reason on every runner row", arm.replace(
            "| no-bios-swi | 15 |", "| No BIOS SWI here | 15 |"), "record-attempts"),
        ("unknown status token", arm.replace("| GUEST_STOP |", "| STOPPED |"),
         "record-attempts"),
        ("refused loader with three rows", _refused_with_three_rows(), "record-attempts"),
        ("attempts header count", edit(arm, "attempts: 3", "attempts: 4"), "record-attempts"),
        ("exception row without trace", _row_edit(arm, "2", "| 1 | true |", "| 0 | true |"),
         "record-attempts"),
        ("timeout kind with a guest status", _row_edit(
            rendered("executed-timeout"), "1", "| TIMEOUT |", "| GUEST_STOP |"),
         "record-attempts"),
        ("backup scope invented", edit(arm, "backup_scope: up-to-first-stop records=1",
                                       "backup_scope: never-any-save"), "record-backup"),
        ("backup scope count differs", edit(arm, "records=1", "records=2"), "record-backup"),
        ("first-stop scope after a timeout", edit(
            rendered("executed-timeout"), "up-to-trace-record 4096",
            "up-to-first-stop records=4096"), "record-backup"),
        ("indeterminate with a scope", edit(
            arm, "backup_region_access: none-observed", "backup_region_access: indeterminate"),
         "record-backup"),
        ("cleanup nothing created", edit(arm, "cleanup: image-removed",
                                         "cleanup: nothing-created"), "record-cleanup"),
        ("observations edited", edit(arm, "termination=no-bios-swi cycles=15",
                                     "termination=no-bios-swi cycles=16"),
         "record-observations"),
        ("home path in a detail", edit(arm, "rom_sha256=omitted", "rom_sha256=omitted "
                                       + HOME_EXAMPLE), "record-hygiene"),
        ("email in a detail", edit(arm, "rom_sha256=omitted", "rom_sha256=omitted "
                                   + EMAIL_EXAMPLE), "record-hygiene"),
        ("extra header key", edit(arm, "outcome: executed", "extra: 1\noutcome: executed"),
         "record-malformed"),
        ("missing header key", drop_line(arm, "cleanup: "), "record-malformed"),
        ("header keys swapped", edit(arm, "outcome: executed\nblocked_reason: none",
                                     "blocked_reason: none\noutcome: executed"),
         "record-malformed"),
        ("section removed", edit(arm, "## Attempts", "## Other"), "record-malformed"),
        ("stray line in limitations", arm + "text without bullet\n", "record-malformed"),
        ("bad toolchain grammar", edit(
            arm, "toolchain: cmake=3.28.3;gcc=13.2.0;arch=x86_64", "toolchain: cmake 3"),
         "record-header-value"),
        ("bad profile version", edit(arm, "profile_version: 16", "profile_version: 15"),
         "record-header-value"),
        ("refused loader with a stop reason", edit(
            rendered("executed-refused"), "stop_reason: not-applicable",
            "stop_reason: no-bios-swi"), "record-header-value"),
    ]


class RecordTests(RefusalCase):
    def assert_code(self, text: str, code: str) -> None:
        self.refusal(lambda: trace.validate_record(text), code)

    def test_mutation_battery(self) -> None:
        for name, text, code in mutation_cases():
            with self.subTest(case=name):
                self.assertNotIn(text, [rendered(k) for k in trace.SYNTHETIC_KINDS])
                self.assert_code(text, code)

    def test_every_record_code_in_the_module_is_exercised(self) -> None:
        source = Path(trace.__file__).read_text()
        in_module = set(re.findall(r'"(record-[a-z-]+)"', source))
        exercised = {code for _, _, code in mutation_cases()}
        exercised.add("record-write-failed")
        self.assertEqual(in_module - exercised, set())
        self.assertGreaterEqual(len(in_module), 12)

    def test_pristine_records_validate(self) -> None:
        for kind in trace.SYNTHETIC_KINDS:
            trace.validate_record(rendered(kind))

    def test_validate_is_hermetic(self) -> None:
        text = rendered("executed-arm")
        cwd = os.getcwd()
        with tempfile.TemporaryDirectory(prefix="gamebloke-p44-unit-") as tmp:
            os.chdir(tmp)
            try:
                trace.validate_record(text)
            finally:
                os.chdir(cwd)

    def test_pinned_text_is_free_of_banned_phrases(self) -> None:
        for bullet in trace.LIMITATIONS:
            lowered = bullet.lower()
            for phrase in ("no save device", "does not use a save", "save-less",
                           "uses no save"):
                self.assertNotIn(phrase, lowered)

    def test_truncated_and_empty_records(self) -> None:
        self.assert_code("", "record-malformed")
        self.assert_code(rendered("executed-arm")[:-1], "record-malformed")
        self.assert_code("---\nschema: x\n", "record-malformed")


GATES = Path(__file__).resolve().parent
REPO = GATES.parents[1]
P44 = "phase" + "44"
P43 = "phase" + "43"
P41 = "phase" + "41"
TEST_NAME = "gates." + P44 + ".trace.unit"
INVENTORY_ROW = TEST_NAME + " gate,unit"
ROW_BEFORE = "gates." + P43 + ".profile.unit gate,unit"
ROW_AFTER = "gates.phase45.records.routing gate,hygiene"
SCRIPT_PATH = GATES / (P44 + "_trace.py")
ALLOWED_TIMEOUTS = ("45", "60", "90", "120")


def current_timeout(text: str) -> str:
    """Return the registered TIMEOUT value for the Phase 44 trace gate."""
    found = re.findall(r"set_tests_properties\(" + re.escape(TEST_NAME) +
                       r" PROPERTIES TIMEOUT ([0-9]+)\)", text)
    if len(found) != 1:
        raise AssertionError("expected one registered timeout for " + TEST_NAME)
    return found[0]


def check_inventory(text: str) -> Optional[str]:
    """Return the first reason the inventory text is wrong, or None."""
    rows = text.splitlines()
    if rows.count(INVENTORY_ROW) != 1:
        return "row-count"
    index = rows.index(INVENTORY_ROW)
    if index == 0 or index + 1 >= len(rows) or rows[index - 1] != ROW_BEFORE or \
            rows[index + 1] != ROW_AFTER:
        return "row-position"
    keys = [row.encode("utf-8") for row in rows]
    if keys != sorted(keys):
        return "not-sorted"
    if [row for row in rows if row.startswith("gates." + P44 + ".")] != [INVENTORY_ROW]:
        return "other-" + P44 + "-row"
    return None


def check_registration(text: str) -> Optional[str]:
    """Return the first reason the cmake registration text is wrong, or None."""
    names = re.findall(r"gates\." + P44 + r"\.[A-Za-z0-9_.${}-]+", text)
    if names != [TEST_NAME] * len(names) or len(names) != 2:
        return "name-count"
    block = re.search(r"gbl_add_test\(\s*NAME " + re.escape(TEST_NAME) + r"\s+(.*?)\)\n", text,
                      re.S)
    if block is None:
        return "not-registered"
    body = " ".join(block.group(1).split())
    for part in ("LABELS gate unit", "-B -m unittest -v test_" + P44 + "_trace",
                 'WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates"'):
        if part not in body:
            return "missing-" + part.split()[0].lower()
    found = re.findall(r"set_tests_properties\(" + re.escape(TEST_NAME) +
                       r" PROPERTIES TIMEOUT ([0-9]+)\)", text)
    if len(found) != 1 or found[0] not in ALLOWED_TIMEOUTS:
        return "timeout"
    return None


class InspectMismatchIdentityTests(RefusalCase):
    """Plan 07 decision: a container that failed inspect was never started, so its digest and
    toolchain stay not-run; the other identity fields remain required."""

    def blocked(self, kind: str, drop: tuple = ()) -> str:
        obs = trace.synthetic_observation(kind)
        for key in drop:
            del obs["identity"][key]
        return trace.render_record(obs)

    def test_unread_digest_and_toolchain_validate_for_the_first_row_inspect_failure(self) -> None:
        text = self.blocked("blocked-inspect-mismatch", ("binary_sha256", "toolchain"))
        self.assertIn("binary_sha256: not-run", text)
        trace.validate_record(text)

    def test_the_other_identity_fields_stay_required(self) -> None:
        for key in ("task_image_id", "container_user", "build_commit", "base_image_digest"):
            text = self.blocked("blocked-inspect-mismatch", (key,))
            self.refusal(lambda t=text: trace.validate_record(t), "record-blocked-inconsistent")

    def test_other_reasons_still_need_digest_and_toolchain(self) -> None:
        for kind in ("blocked-control-failed", "blocked-parity-failed",
                     "blocked-rom-unreadable", "blocked-rom-missing"):
            text = self.blocked(kind, ("binary_sha256",))
            self.refusal(lambda t=text: trace.validate_record(t), "record-blocked-inconsistent")

    def test_an_attempt_time_inspect_mismatch_with_passing_controls_validates(self) -> None:
        obs = trace.synthetic_observation("blocked-rom-missing")
        obs["blocked_reason"] = "inspect-mismatch"
        trace.validate_record(trace.render_record(obs))

    def test_inspect_mismatch_needs_a_pass_or_an_inspect_failure(self) -> None:
        obs = trace.synthetic_observation("blocked-control-failed")
        obs["blocked_reason"] = "inspect-mismatch"
        self.refusal(lambda: trace.validate_record(trace.render_record(obs)),
                     "record-blocked-inconsistent")
        obs = trace.synthetic_observation("blocked-docker-unavailable")
        obs["blocked_reason"] = "inspect-mismatch"
        self.refusal(lambda: trace.validate_record(trace.render_record(obs)),
                     "record-blocked-inconsistent")


class RegistrationTests(unittest.TestCase):
    def inventory(self) -> str:
        return (REPO / "tests" / "inventory" / "ci.txt").read_text()

    def registration(self) -> str:
        return (REPO / "tests" / "ci_gates.cmake").read_text()

    def test_repository_files_pass_the_checks(self) -> None:
        self.assertIsNone(check_inventory(self.inventory()))
        self.assertIsNone(check_registration(self.registration()))

    def test_inventory_mutations_are_refused(self) -> None:
        text = self.inventory()
        row = INVENTORY_ROW + "\n"
        rows = text.splitlines(keepends=True)
        swapped = list(rows)
        at = swapped.index(row)
        swapped[at - 1], swapped[at] = swapped[at], swapped[at - 1]
        extra = text.replace(row, "gates." + P44 + ".other.unit gate,unit\n" + row)
        cases = (("missing", text.replace(row, ""), "row-count"),
                 ("duplicated", text.replace(row, row + row), "row-count"),
                 ("swapped", "".join(swapped), "row-position"),
                 ("moved to the end", text.replace(row, "") + row, "row-position"),
                 ("second row", extra, "row-position"))
        for name, mutated, reason in cases:
            with self.subTest(case=name):
                self.assertTrue(mutated != text)
                self.assertEqual(check_inventory(mutated), reason)
        other = text.replace(rows[0], "", 1) + rows[0]
        self.assertTrue(other != text)
        self.assertEqual(check_inventory(other), "not-sorted")
        keys = [r.encode("utf-8") for r in text.splitlines()]
        self.assertEqual(keys, sorted(keys))

    def test_registration_mutations_are_refused(self) -> None:
        text = self.registration()
        base = current_timeout(text)
        props = "set_tests_properties(%s PROPERTIES TIMEOUT %s)" % (TEST_NAME, base)
        module = "-m unittest -v test_" + P44 + "_trace"
        cases = (
            ("renamed", text.replace("NAME " + TEST_NAME, "NAME gates." + P44 + ".renamed"),
             "name-count"),
            ("wrong module", text.replace(module, "-m unittest -v test_phase37_arm"),
             "missing--b"),
            ("wrong labels", text.replace("NAME %s\n    LABELS gate unit" % TEST_NAME,
                                          "NAME %s\n    LABELS gate" % TEST_NAME),
             "missing-labels"),
            ("timeout 600", text.replace(props, props.replace(base, "600")), "timeout"),
            ("timeout 61", text.replace(props, props.replace(base, "61")), "timeout"),
            ("second test", text + "\ngbl_add_test(NAME gates." + P44 + ".speed.unit)\n",
             "name-count"),
        )
        for name, mutated, reason in cases:
            with self.subTest(case=name):
                self.assertTrue(mutated != text)
                self.assertEqual(check_registration(mutated), reason)

    def test_allowed_timeouts_pass_and_others_are_refused(self) -> None:
        text = self.registration()
        base = current_timeout(text)
        props = "set_tests_properties(%s PROPERTIES TIMEOUT %s)" % (TEST_NAME, base)
        for value in range(1, 700):
            mutated = text.replace(props, props.replace(base, str(value)))
            expected = None if str(value) in ALLOWED_TIMEOUTS else "timeout"
            self.assertEqual(check_registration(mutated), expected, value)


class Phase43CouplingTests(unittest.TestCase):
    def test_coupling_from_this_side(self) -> None:
        text = (REPO / "tests" / "inventory" / "ci.txt").read_text()
        rows = text.splitlines()
        index = rows.index(ROW_BEFORE)
        self.assertEqual(rows[index + 1], INVENTORY_ROW)
        old = (GATES / ("test_" + P43 + "_profile.py")).read_text()
        self.assertIn('ROW_AFTER = "%s"' % INVENTORY_ROW, old)
        self.assertNotIn('ROW_AFTER = "%s"' % ROW_AFTER, old)
        cmake = (REPO / "tests" / "ci_gates.cmake").read_text()
        for token in (P44, P43, P41):
            self.assertEqual(len(re.findall(token, cmake)), 3, token)
        for path in (REPO / "tests").rglob("*.cmake"):
            if path.name == "ci_gates.cmake":
                continue
            body = path.read_text()
            for token in (P44, P43, P41):
                self.assertNotIn(token, body, path.name)

    def test_pasted_token_is_detected(self) -> None:
        cmake = (REPO / "tests" / "ci_gates.cmake").read_text()
        mutated = cmake.replace("# Phase 44 trace", "# " + P43 + " trace")
        self.assertTrue(mutated != cmake)
        self.assertEqual(len(re.findall(P43, mutated)), 4)
        mutated = cmake.replace("# Phase 44 trace", "# " + P41 + " trace")
        self.assertTrue(mutated != cmake)
        self.assertEqual(len(re.findall(P41, mutated)), 4)


class NoThresholdTests(unittest.TestCase):
    def test_no_threshold_or_speedup_option_or_name(self) -> None:
        options: List[str] = []
        for action in trace.build_parser()._actions:
            if isinstance(action, argparse._SubParsersAction):
                for sub in action.choices.values():
                    for inner in sub._actions:
                        options.extend(inner.option_strings)
        self.assertTrue(options)
        for text in options:
            self.assertNotRegex(text, r"(?i)threshold|speedup")
        names = [n for n in dir(trace) if re.search(r"threshold|speedup", n, re.I)]
        self.assertEqual(names, [])

    def test_registered_test_carries_no_extras(self) -> None:
        text = (REPO / "tests" / "ci_gates.cmake").read_text()
        start = text.index("NAME " + TEST_NAME)
        end = text.index("PROPERTIES TIMEOUT ", start)
        region = text[start:end]
        self.assertNotIn("ENVIRONMENT", region)
        self.assertNotIn("budget", region.lower())
        self.assertNotIn("docker", region.lower())
        self.assertEqual(len(re.findall(r"set_tests_properties\(", text[start:end + 40])), 1)
        self.assertIn("-B -m unittest -v test_" + P44 + "_trace\n", region)
        timeout = re.match(r"PROPERTIES TIMEOUT ([0-9]+)\)", text[end:])
        self.assertIsNotNone(timeout)
        assert timeout is not None
        self.assertIn(timeout.group(1), ALLOWED_TIMEOUTS)
        base = current_timeout(text)
        mutated = text.replace("PROPERTIES TIMEOUT %s)" % base,
                               "PROPERTIES ENVIRONMENT X=1 TIMEOUT %s)" % base)
        self.assertTrue(mutated != text)
        self.assertEqual(check_registration(mutated), "timeout")
        self.assertEqual(check_registration(text), None)

    def test_threshold_scan_detects_a_planted_option(self) -> None:
        self.assertRegex("--min-" + "speed" + "up", r"(?i)threshold|speedup")
        self.assertRegex("--" + "Thresh" + "old", r"(?i)threshold|speedup")


class CompatTests(unittest.TestCase):
    def pattern(self) -> "re.Pattern[str]":
        parts = [
            r"\." + "remove" + "prefix" + r"\(", r"\." + "remove" + "suffix" + r"\(",
            "math" + r"\." + "pro" + "d", "math" + r"\." + "lc" + "m",
            "functools" + r"\." + "cache" + r"\b", "zone" + "info", "is_relative" + "_to",
            r"\." + "read" + "link" + r"\(", "waitstatus" + "_to_exitcode", "rand" + "bytes",
            "itertools" + r"\." + "pair" + "wise", "datetime" + r"\." + "U" + "TC",
            "str" + "ict=", r"\b(li" + "st|dic" + "t|tup" + "le|s" + "et|frozen" + "set|ty" + "pe)" + r"\[",
            r"\} *\| *\{", r"\|= *\{", r"^ *ma" + "tch +.*:$",
        ]
        return re.compile("|".join(parts))

    def test_future_annotations_first_statement(self) -> None:
        for path in (SCRIPT_PATH, Path(__file__)):
            lines = path.read_text().splitlines()
            self.assertEqual(sum(1 for l in lines if l == "from __future__ import annotations"), 1,
                             str(path))

    def test_no_python39_api_outside_comments(self) -> None:
        pattern = self.pattern()
        for path in (SCRIPT_PATH, Path(__file__)):
            text = path.read_text()
            self.assertTrue(text)
            for number, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                self.assertIsNone(pattern.search(line), "%s:%d" % (path.name, number))

    def test_scan_pattern_detects_a_planted_api(self) -> None:
        planted = "x = y." + "remove" + "prefix(" + "'a')"
        self.assertIsNotNone(self.pattern().search(planted))
        self.assertIsNotNone(self.pattern().search("v: li" + "st[int] = []"))


def options_record(klass: str) -> str:
    """A validated record text whose header recomputes to the named outcome class."""
    kinds = {"swi-stop": "executed-arm", "no-stop-within-budget": "executed-timeout",
             "core-stop": "executed-other-stop", "loader-refusal": "executed-refused",
             "blocked": "blocked-docker-unavailable"}
    if klass in kinds:
        return rendered(kinds[klass])
    obs = trace.synthetic_observation("executed-arm")
    if klass == "swi-stop-after-backup":
        obs["attempts"][2]["observed"]["backup"] = trace._backup(1, sram=1)
    else:
        for item in obs["attempts"]:
            item["observed"]["attempt"]["reason"] = "no-bios-irq"
            item["observed"]["attempt"]["termination"] = "no-bios-irq"
        obs["attempts"][1]["observed"]["exception"] = None
    return trace.render_record(obs)


def options_note(klass: str) -> str:
    return trace.render_options(options_record(klass))


def row_cell_edit(note: str, option: str, column: int, value: str) -> str:
    lines = note.split("\n")
    hits = [i for i, line in enumerate(lines) if line.startswith("| %s | " % option)]
    assert len(hits) == 1, option
    cells = lines[hits[0]][2:-2].split(" | ")
    cells[column] = value
    lines[hits[0]] = "| " + " | ".join(cells) + " |"
    out = "\n".join(lines)
    assert out != note
    return out


def options_cases() -> List[Any]:
    base = options_note("swi-stop")
    bullet = "- The 2026-11-30 permission for the local BIOS file covers"
    return [
        ("decision changed", edit(base, "decision: owner-pending", "decision: option-S1"),
         "options-status"),
        ("status approved", edit(base, "status: blocking-human", "status: approved"),
         "options-status"),
        ("status missing", drop_line(base, "status: "), "options-status"),
        ("gate changed", edit(base, "gate: G4\n", "gate: none\n"), "options-status"),
        ("class forged", edit(base, "outcome_class: swi-stop", "outcome_class: core-stop"),
         "options-class-mismatch"),
        ("other classes row removed", drop_line(base, "| core-stop | "),
         "options-class-mismatch"),
        ("does_not_establish emptied", row_cell_edit(base, "S1", 3, ""),
         "options-does-not-establish"),
        ("does_not_establish blank", row_cell_edit(base, "S2", 3, " "),
         "options-does-not-establish"),
        ("option row removed", drop_line(base, "| S3 | "), "options-does-not-establish"),
        ("boundary deleted", drop_line(base, "- G4 remains an owner-gated"),
         "options-boundaries"),
        ("boundary reworded", edit(base, "- No BIOS, HLE or save code was added by this phase.",
                                   "- No BIOS, HLE or save code is planned by this phase."),
         "options-boundaries"),
        ("permission softened", edit(base, "it does not authorize BIOS support, a profile "
                                     "change, or clearing G4.", "it does not authorize "
                                     "BIOS support."), "options-boundaries"),
        ("permission widened", base + "- The permission also covers BIOS support.\n",
         "options-boundaries"),
        ("permission bullet deleted", drop_line(base, bullet), "options-boundaries"),
        ("recommendation appended", base + "We recommend adopting S1.\n",
         "options-decision-language"),
        ("selected option appended", base + "The selected option is S2.\n",
         "options-decision-language"),
        ("implementation claim appended", base + "The HLE stub was added.\n",
         "options-bios-claim"),
        ("claim before subject", base + "We shipped an HLE layer.\n", "options-bios-claim"),
        ("home path appended", base + "See " + HOME_EXAMPLE + " for details.\n",
         "options-hygiene"),
        ("extra header key", edit(base, "gate: G4\n---", "gate: G4\nextra: x\n---"),
         "options-malformed"),
        ("hand-written paragraph", base + "This is a hand-written paragraph.\n",
         "options-malformed"),
        ("section removed", drop_line(base, "## Other outcome classes"),
         "options-malformed"),
        ("no trailing newline", base[:-1], "options-malformed"),
        ("evidence value changed", edit(base, "- swi_isa: arm", "- swi_isa: thumb"),
         "options-differs"),
        ("option text changed", row_cell_edit(base, "S4", 1, "Stop and go on."),
         "options-differs"),
    ]


class OptionsTests(RefusalCase):
    def test_classes_are_the_taxonomy_keys(self) -> None:
        self.assertEqual(list(trace.OPTION_TAXONOMY), list(trace.OUTCOME_CLASSES))
        self.assertEqual(len(trace.OUTCOME_CLASSES), 7)

    def test_every_class_renders_validates_and_round_trips(self) -> None:
        for klass in trace.OUTCOME_CLASSES:
            with self.subTest(klass=klass):
                record = options_record(klass)
                header = trace.parse_record(record)[0]
                self.assertEqual(trace.outcome_class(header), klass)
                note = trace.render_options(record)
                self.assertEqual(note, trace.render_options(record))
                self.assertEqual(trace.validate_options(record, note), klass)
                self.assertIn("outcome_class: %s\n" % klass, note)

    def test_fixed_header_and_boundaries(self) -> None:
        for klass in trace.OUTCOME_CLASSES:
            note = options_note(klass)
            for line in ("decision: owner-pending", "status: blocking-human", "gate: G4"):
                self.assertEqual(note.split("\n").count(line), 1)
            self.assertEqual(note.count("No BIOS, HLE or save code was added by this phase."), 1)
            self.assertEqual(note.count("does not authorize BIOS support"), 1)
            self.assertEqual(note.count(trace.PENDING_BULLET), 1)

    def test_digest_sentence_follows_the_record(self) -> None:
        self.assertIn(trace.DIGEST_OMITTED, options_note("swi-stop"))
        self.assertIn(trace.DIGEST_RECORDED, trace.render_options(rendered("executed-thumb")))
        self.assertIn(trace.DIGEST_OMITTED, options_note("blocked"))

    def test_blocked_class_covers_open_failures(self) -> None:
        for kind in ("blocked-rom-missing", "blocked-rom-unreadable"):
            header = trace.parse_record(rendered(kind))[0]
            self.assertEqual(trace.outcome_class(header), "blocked")

    def test_taxonomy_invariants(self) -> None:
        seen: List[str] = []
        forbidden = re.compile(r"\b(implemented|added|wrote|written|shipped|included)\b", re.I)
        risky = re.compile(r"BIOS[- ]support|HLE|stub", re.I)
        for klass, items in trace.OPTION_TAXONOMY.items():
            self.assertIn(NONE_GATE, [item[4] for item in items], klass)
            for ident, text, needs, limit, gate in items:
                seen.append(ident)
                self.assertTrue(needs.strip() and limit.strip(), ident)
                self.assertGreater(len(limit), 20, ident)
                self.assertNotIn(" | ", text + needs + limit + gate)
                for cell in (text, needs, limit, gate):
                    self.assertIsNone(forbidden.search(cell), ident)
                if risky.search(text) or risky.search(needs):
                    self.assertTrue(gate.startswith("G4 owner decision"), ident)
        self.assertEqual(len(seen), len(set(seen)))

    def test_mutation_battery(self) -> None:
        record = options_record("swi-stop")
        pristine = options_note("swi-stop")
        for name, text, code in options_cases():
            with self.subTest(case=name):
                self.assertNotEqual(text, pristine)
                self.refusal(lambda: trace.validate_options(record, text), code)

    def test_note_against_a_record_of_another_class(self) -> None:
        note = options_note("swi-stop")
        for klass in trace.OUTCOME_CLASSES:
            if klass == "swi-stop":
                continue
            with self.subTest(klass=klass):
                self.refusal(lambda: trace.validate_options(options_record(klass), note),
                             "options-class-mismatch")

    def test_every_options_code_is_exercised(self) -> None:
        source = Path(trace.__file__).read_text()
        in_module = set(re.findall(r'"(options-[a-z-]+)"', source))
        exercised = {code for _, _, code in options_cases()}
        exercised.update(["options-write-failed", "options-base-invalid", "options-git-failed",
                          "options-code-changed"])
        self.assertEqual(in_module - exercised, set())
        self.assertGreaterEqual(len(in_module - {"options-write-failed"}), 9)

    def test_invalid_record_is_refused_first(self) -> None:
        note = options_note("swi-stop")
        bad = edit(rendered("executed-arm"), "swi_comment: 0x0b0000", "swi_comment: 0x0c0000")
        self.refusal(lambda: trace.validate_options(bad, note), "record-swi-mismatch")
        self.refusal(lambda: trace.render_options(bad), "record-swi-mismatch")

    def test_cli_render_validate_and_never_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            record = Path(tmp) / "r.md"
            record.write_text(rendered("executed-arm"))
            out = Path(tmp) / "n.md"
            sink = io.StringIO()
            with contextlib.redirect_stdout(sink):
                self.assertEqual(trace.main(["render-options", "--record", str(record),
                                             "--out", str(out)]), 0)
                self.assertEqual(trace.main(["validate-options", "--record", str(record),
                                             "--options", str(out)]), 0)
            self.assertIn("validate-options ok", sink.getvalue())
            self.assertEqual(out.stat().st_mode & 0o777, 0o644)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(trace.main(["render-options", "--record", str(record),
                                             "--out", str(out)]), 2)
            self.assertIn("options-write-failed", err.getvalue())
            out.write_text(out.read_text().replace("owner-pending", "approved"))
            err = io.StringIO()
            with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(trace.main(["validate-options", "--record", str(record),
                                             "--options", str(out)]), 2)
            self.assertIn("options-status", err.getvalue())

    def test_commands_are_private_free(self) -> None:
        for name in ("render-options", "validate-options", "check-no-code-change"):
            self.assertIn(name, trace.PRIVATE_FREE_COMMANDS)

    def test_note_text_is_hygienic_and_private_free(self) -> None:
        for klass in trace.OUTCOME_CLASSES:
            note = options_note(klass)
            self.assertIsNone(trace.HOME_PATTERN.search(note))
            self.assertIsNone(trace.CREDENTIAL_PATTERN.search(note))
            self.assertNotIn("private/", note)


NONE_GATE = "none"


class NoCodeChangeTests(RefusalCase):
    def test_changed_and_unchanged_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = testutil.make_temp_repo(Path(tmp) / "repo")
            first = testutil.commit_files(repo, ["README.md", "src/a.c"], "first")
            testutil.commit_files(repo, ["docs/notes.md"], "docs only")
            self.assertEqual(trace.check_no_code_change(first, repo), [])
            second = testutil.commit_files(repo, ["src/b.c", "runner/r.c"], "code")
            self.assertEqual(trace.check_no_code_change(first, repo),
                             ["runner/r.c", "src/b.c"])
            self.assertEqual(trace.check_no_code_change(second[:12], repo), [])
            testutil.commit_files(repo, ["adapters/x.c", "include/y.h"], "more code")
            self.assertEqual(trace.check_no_code_change(second, repo),
                             ["adapters/x.c", "include/y.h"])

    def test_base_must_be_hex_before_git_runs(self) -> None:
        for base in ("", "abc", "HEAD", "main", "0" * 41, "g" * 8, "--output=x", "abc123 x"):
            with self.subTest(base=base):
                self.refusal(lambda: trace.check_no_code_change(base), "options-base-invalid")

    def test_unknown_revision_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = testutil.make_temp_repo(Path(tmp) / "repo")
            testutil.commit_files(repo, ["README.md"], "first")
            self.refusal(lambda: trace.check_no_code_change("a" * 40, repo), "options-git-failed")

    def test_git_is_called_with_an_argument_list(self) -> None:
        source = Path(trace.__file__).read_text()
        self.assertNotIn("shell=" + "True", source)
        self.assertIn('["git", "diff", "--name-only", base, "HEAD", "--"]', source)

    def test_cli_reports_ok_and_changed_paths(self) -> None:
        head = testutil.git(Path(trace.__file__).resolve().parents[2], "rev-parse", "HEAD").strip()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(trace.main(["check-no-code-change", "--base", head]), 0)
        self.assertIn("no-code-change ok", out.getvalue())
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(trace.main(["check-no-code-change", "--base", "nothex"]), 2)
        self.assertIn("options-base-invalid", err.getvalue())

    def test_changed_paths_exit_code(self) -> None:
        original = trace.check_no_code_change
        trace.check_no_code_change = lambda base, repo=None: ["src/x.c"]
        try:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                self.assertEqual(trace.main(["check-no-code-change", "--base", "a" * 7]), 2)
        finally:
            trace.check_no_code_change = original
        self.assertIn("options-code-changed", err.getvalue())


# The one registered CTest module runs the container tests too: import only the TestCase
# subclasses defined there (never a star import, so no helper or base class is duplicated).
for _name, _obj in sorted(vars(_container_tests).items()):
    if isinstance(_obj, type) and issubclass(_obj, unittest.TestCase) and \
            _obj.__module__ == _container_tests.__name__:
        globals()[_name] = _obj


def _case_classes(module: Any) -> Dict[str, Any]:
    return {name: obj for name, obj in vars(module).items()
            if isinstance(obj, type) and issubclass(obj, unittest.TestCase)
            and obj.__module__ == module.__name__}


def _test_count(classes: Dict[str, Any]) -> int:
    loader = unittest.TestLoader()
    return sum(loader.loadTestsFromTestCase(cls).countTestCases() for cls in classes.values())


class ImportedSuiteTests(unittest.TestCase):
    def test_class_names_are_disjoint(self) -> None:
        own = set(_case_classes(sys.modules[__name__]))
        other = set(_case_classes(_container_tests))
        self.assertTrue(other)
        self.assertEqual(own & other, set())

    def test_loaded_count_equals_the_two_modules_definitions(self) -> None:
        loaded = unittest.TestLoader().loadTestsFromModule(sys.modules[__name__]).countTestCases()
        own = _test_count(_case_classes(sys.modules[__name__]))
        other = _test_count(_case_classes(_container_tests))
        self.assertGreater(other, 50)
        self.assertEqual(loaded, own + other)

    def test_the_container_classes_are_reachable_here(self) -> None:
        for name in ("ContainerArgvTests", "InspectTests", "CleanupTests", "StubSmokeTests"):
            self.assertIs(globals()[name], getattr(_container_tests, name))


PHASE44_RECORD = "44-TRACE.md"
PHASE44_OPTIONS = "44-G4-OPTIONS.md"
PHASE44_DIR = "44-golden-sun-stop-attribution"
PHASE44_BASE = "workstreams/libretro-session-throughput/phases/" + PHASE44_DIR + "/"


def locate_tracked(planning: Path, name: str) -> Path:
    """One tracked Phase 44 file, found deterministically.

    The phase directory path is the answer while the phase is active. After a milestone archive
    moves the directory, the file is the single distinct copy at <anything>/<phase dir>/<name>
    under the planning root; identical archived copies are tolerated, different ones, a missing
    file, and copies outside a Phase 44 directory are not. A phase archive or a second
    workstream copy therefore cannot turn the gate red by itself."""
    primary = planning / (PHASE44_BASE + name)
    if primary.is_file():
        return primary
    found = sorted(path for path in planning.glob("**/" + PHASE44_DIR + "/" + name)
                   if path.is_file())
    if not found:
        raise AssertionError("no %s at %s or in a phase archive" % (name, PHASE44_BASE + name))
    if len({path.read_bytes() for path in found}) != 1:
        raise AssertionError("archived %s copies differ: %s" % (name, ", ".join(
            str(path.relative_to(planning)) for path in found)))
    return found[0]


def locate_tracked_record(planning: Path) -> Path:
    return locate_tracked(planning, PHASE44_RECORD)


class TrackedRecordTests(unittest.TestCase):
    """Validates the real tracked 44-TRACE.md hermetically (no private/ and no Docker)."""

    @classmethod
    def setUpClass(cls) -> None:
        planning_guard.require_planning()
        cls.text = locate_tracked_record(REPO / ".planning").read_text(encoding="utf-8")
        head = cls.text.split("\n---\n")[0].split("\n")
        cls.fields = dict(line.split(": ", 1) for line in head if ": " in line)

    def refused(self, codes: Any, text: str) -> None:
        self.assertNotEqual(text, self.text)
        with self.assertRaises(trace.TraceError) as caught:
            trace.validate_record(text)
        allowed = (codes,) if isinstance(codes, str) else tuple(codes)
        self.assertIn(caught.exception.code, allowed)

    def swap(self, old: str, new: str) -> str:
        self.assertIn(old, self.text)
        return self.text.replace(old, new, 1)

    def test_locator_is_deterministic_and_archive_aware(self) -> None:
        for name in (PHASE44_RECORD, PHASE44_OPTIONS):
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                with self.assertRaises(AssertionError):
                    locate_tracked(root, name)
                live = root / (PHASE44_BASE + name)
                live.parent.mkdir(parents=True)
                live.write_text("live")
                old = root / "milestones" / "v1" / PHASE44_DIR / name
                old.parent.mkdir(parents=True)
                old.write_text("old")
                self.assertEqual(locate_tracked(root, name), live)
                live.unlink()
                self.assertEqual(locate_tracked(root, name), old)
                twin = root / "milestones" / "v2" / PHASE44_DIR / name
                twin.parent.mkdir(parents=True)
                twin.write_text("old")
                self.assertTrue(locate_tracked(root, name).is_file())
                twin.write_text("different")
                with self.assertRaises(AssertionError):
                    locate_tracked(root, name)
                twin.unlink()
                stray = root / "notes" / name
                stray.parent.mkdir(parents=True)
                stray.write_text("stray")
                self.assertEqual(locate_tracked(root, name), old)

    def test_the_real_tree_resolves_to_the_phase_directory(self) -> None:
        planning = REPO / ".planning"
        for name in (PHASE44_RECORD, PHASE44_OPTIONS):
            self.assertEqual(locate_tracked(planning, name), planning / (PHASE44_BASE + name))

    def test_tracked_record_validates_and_is_consistent(self) -> None:
        trace.validate_record(self.text)
        self.assertEqual(self.fields["presentation"], "not-observed")
        observed = self.text.split("## Observations")[1].split("## Controls")[0].split("\n")
        rows = [l for l in observed if l.startswith("| ") and not l.startswith("| ---")
                and not l.startswith("| observation")]
        self.assertEqual(len(rows), 6)
        self.assertEqual(self.fields["claim"], trace.HEADER_PINNED["claim"])
        self.assertNotIn("/" + "Users" + "/", self.text)
        if self.fields["outcome"] == "blocked":
            self.assertEqual(self.fields["loader_admission"], "not-run")
            self.assertEqual(self.fields["stop_reason"], "not-run")
        else:
            self.assertIn(self.fields["first_stop_kind"], ("swi", "other", "none", "refused",
                                                         "timeout"))
            rows = [l for l in self.text.split("## Attempts")[1].split("## Limitations")[0]
                    .split("\n") if re.match(r"^\| [123] \|", l)]
            self.assertEqual(len(rows), int(self.fields["attempts"]))
            self.assertTrue(all(("| " + self.fields["stop_reason"] + " |") in r for r in rows))

    def test_flipped_outcome_is_refused(self) -> None:
        other = "blocked" if self.fields["outcome"] == "executed" else "executed"
        self.refused("record-blocked-inconsistent",
                     self.swap("outcome: " + self.fields["outcome"], "outcome: " + other))

    def test_swi_comment_and_stop_reason_are_enforced(self) -> None:
        with self.subTest("swi_comment"):
            if "swi_comment" not in self.fields:
                self.skipTest("no swi_comment in this record")
            old = "swi_comment: " + self.fields["swi_comment"]
            self.refused(("record-swi-mismatch", "record-attempts"),
                         self.swap(old, "swi_comment: 0x7f"))
        with self.subTest("stop_reason"):
            if self.fields["stop_reason"] == "not-run":
                self.skipTest("no stop_reason in a blocked record")
            self.refused(("record-swi-mismatch", "record-attempts", "record-header-value"),
                         self.swap("stop_reason: " + self.fields["stop_reason"],
                                   "stop_reason: bad-opcode"))

    def test_presentation_is_pinned(self) -> None:
        self.refused("record-header-value",
                     self.swap("presentation: not-observed", "presentation: shown"))

    def test_claim_is_pinned_and_overreach_is_refused(self) -> None:
        # An edited claim line is no longer a pinned line, so the overreach scan may name it first.
        self.refused(("record-claim-changed", "record-claim-overreach"),
                     self.swap("claim: this run only", "claim: this run mostly"))
        self.refused("record-claim-overreach",
                     self.text + "\nThe game is playable on this core.\n")

    def test_save_device_overclaim_is_refused(self) -> None:
        self.refused("record-backup-overclaim",
                     self.text + "\nThe cartridge has no save device.\n")

    def test_home_path_is_refused(self) -> None:
        self.refused("record-hygiene", self.text + "\n/" + "Users" + "/someone/private\n")


class TrackedOptionsTests(RefusalCase):
    """Validates the real tracked G4 options note against the tracked record, hermetically."""

    @classmethod
    def setUpClass(cls) -> None:
        planning_guard.require_planning()
        planning = REPO / ".planning"
        cls.record = locate_tracked(planning, PHASE44_RECORD).read_text(encoding="utf-8")
        cls.note = locate_tracked(planning, PHASE44_OPTIONS).read_text(encoding="utf-8")
        cls.header = trace.parse_record(cls.record)[0]

    def refused_note(self, text: str, code: str) -> None:
        self.assertNotEqual(text, self.note)
        self.refusal(lambda: trace.validate_options(self.record, text), code)

    def test_note_validates_and_decides_nothing(self) -> None:
        klass = trace.outcome_class(self.header)
        self.assertEqual(trace.validate_options(self.record, self.note), klass)
        self.assertIn("outcome_class: %s\n" % klass, self.note)
        for line in ("decision: owner-pending", "status: blocking-human", "gate: G4"):
            self.assertEqual(self.note.split("\n").count(line), 1)
        self.assertEqual(self.note, trace.render_options(self.record))

    def test_every_option_row_states_what_it_does_not_establish(self) -> None:
        section = self.note.split("## Options for this outcome")[1].split("## Other")[0]
        rows = [l for l in section.split("\n") if l.startswith("| ")
                and not l.startswith("| ---") and not l.startswith("| option")]
        self.assertGreaterEqual(len(rows), 2)
        for row in rows:
            cells = row[2:-2].split(" | ")
            self.assertEqual(len(cells), 5, row)
            self.assertTrue(cells[3].strip(), row)

    def test_mutations_of_the_real_note_are_refused(self) -> None:
        first = self.note.split("## Options for this outcome")[1].split("\n| ")[3].split(" | ")[0]
        bullet = "- The 2026-11-30 permission for the local BIOS file covers"
        cases = [
            ("decision", edit(self.note, "decision: owner-pending", "decision: option-S1"),
             "options-status"),
            ("status", edit(self.note, "status: blocking-human", "status: approved"),
             "options-status"),
            ("class forged", edit(self.note, "outcome_class: swi-stop",
                                  "outcome_class: core-stop"), "options-class-mismatch"),
            ("emptied cell", row_cell_edit(self.note, first, 3, ""),
             "options-does-not-establish"),
            ("no-code sentence", drop_line(self.note, "- No BIOS, HLE or save code was added"),
             "options-boundaries"),
            ("permission softened", edit(self.note, "it does not authorize BIOS support, a "
                                         "profile change, or clearing G4.",
                                         "it does not authorize BIOS support."),
             "options-boundaries"),
            ("permission bullet deleted", drop_line(self.note, bullet), "options-boundaries"),
            ("decision language", self.note + "We recommend adopting S1.\n",
             "options-decision-language"),
            ("implementation claim", self.note + "The HLE stub was added.\n",
             "options-bios-claim"),
            ("home path", self.note + "See " + HOME_EXAMPLE + " for details.\n",
             "options-hygiene"),
        ]
        for name, text, code in cases:
            with self.subTest(case=name):
                self.refused_note(text, code)

    def test_note_against_a_record_of_another_class_is_refused(self) -> None:
        self.refusal(lambda: trace.validate_options(options_record("core-stop"), self.note),
                     "options-class-mismatch")

    def test_note_is_hygienic(self) -> None:
        self.assertIsNone(trace.HOME_PATTERN.search(self.note))
        self.assertIsNone(trace.CREDENTIAL_PATTERN.search(self.note))


DOCS_FILE = "docs/verification.md"
DOCS_HEADING = "## Golden Sun stop attribution"
DOCS_SUBHEADINGS = ("### Stop attribution claim ceiling", "### Stop attribution method",
                    "### How to run the stop attribution", "### Recorded stop attribution",
                    "### Stop attribution CI scope")
DOCS_COMMANDS = ("build", "controls", "run", "cleanup", "finalize-observation",
                 "render-record", "validate-record", "render-options", "validate-options",
                 "check-no-code-change")
DOCS_FORBIDDEN = re.compile(r"compatib|accura|playab|audible|hardware|real-time|frontend|"
                            r"presentation", re.I)
DOCS_NEGATION = re.compile(r"\b(no|not|never|without|nothing|neither|none)\b", re.I)
DOCS_PENDING = "is a pending `blocking-human` owner decision"


def docs_section(text: str) -> str:
    """The section from its heading to the next second-level heading or end of file."""
    parts = text.split("\n" + DOCS_HEADING + "\n")
    if len(parts) != 2:
        raise AssertionError("expected exactly one %s heading" % DOCS_HEADING)
    return DOCS_HEADING + "\n" + re.split(r"\n## ", parts[1])[0]


def docs_sentences(section: str) -> List[str]:
    """Simple punctuation, blank-line and list-item splitting; deliberately conservative."""
    out: List[str] = []
    for block in re.split(r"\n\s*\n|\n- ", section):
        for piece in re.split(r"(?<=[.!?])\s+", " ".join(block.split())):
            if piece:
                out.append(piece)
    return out


def check_docs(section: str, fields: Dict[str, str], klass: str, commands: Any) -> Optional[str]:
    """Claim-ceiling guard over the docs section; not a prose grader."""
    positions = [section.find("\n" + h + "\n") for h in DOCS_SUBHEADINGS]
    if min(positions) < 0 or positions != sorted(positions):
        return "docs-heading"
    if trace.CLAIM not in " ".join(section.split()):
        return "docs-claim-missing"
    if "gates.phase44.trace.unit" not in section:
        return "docs-ci-scope"
    if DOCS_PENDING not in " ".join(section.split()):
        return "docs-pending"
    for sentence in docs_sentences(section):
        if trace.CLAIM in sentence:
            continue
        if DOCS_FORBIDDEN.search(sentence) and not DOCS_NEGATION.search(sentence):
            return "docs-claim-overreach"
    used = set(re.findall(r"phase44_trace\.py ([a-z][a-z-]*)", section))
    if not used <= set(commands):
        return "docs-subcommand"
    if not set(DOCS_COMMANDS) <= used:
        return "docs-subcommand"
    for key in ("outcome", "stop_reason", "first_stop_kind"):
        if "%s: %s" % (key, fields[key]) not in section:
            return "docs-outcome"
    if "outcome class %s" % klass not in " ".join(section.split()):
        return "docs-outcome"
    if trace.HOME_PATTERN.search(section) or trace.CREDENTIAL_PATTERN.search(section):
        return "docs-hygiene"
    if re.search(r"ratio_ppm|core_duty|threshold of", section):
        return "docs-threshold"
    return None


class DocsTests(unittest.TestCase):
    """Claim-ceiling guard for the docs section; it is not a prose grader."""

    @classmethod
    def setUpClass(cls) -> None:
        planning_guard.require_planning()
        cls.section = docs_section((REPO / DOCS_FILE).read_text(encoding="utf-8"))
        record = locate_tracked(REPO / ".planning", PHASE44_RECORD).read_text(encoding="utf-8")
        cls.header = trace.parse_record(record)[0]
        cls.klass = trace.outcome_class(cls.header)
        action = trace.build_parser()._subparsers._group_actions[0]  # type: ignore
        cls.commands = set(action.choices)

    def check(self, text: str) -> Optional[str]:
        return check_docs(text, self.header, self.klass, self.commands)

    def refused(self, text: str, code: str) -> None:
        self.assertNotEqual(text, self.section)
        self.assertEqual(self.check(text), code)

    def swap(self, old: str, new: str) -> str:
        self.assertIn(old, self.section)
        return self.section.replace(old, new, 1)

    def test_real_section_passes(self) -> None:
        self.assertIsNone(self.check(self.section))
        self.assertEqual(self.section.count(DOCS_HEADING), 1)

    def test_section_is_the_last_one(self) -> None:
        text = (REPO / DOCS_FILE).read_text(encoding="utf-8")
        self.assertEqual(text.split(DOCS_HEADING)[1].count("\n## "), 0)

    def test_headings_are_in_order(self) -> None:
        for heading in DOCS_SUBHEADINGS:
            self.assertEqual(self.section.count("\n" + heading + "\n"), 1)

    def test_documented_subcommands_exist_in_the_parser(self) -> None:
        used = set(re.findall(r"phase44_trace\.py ([a-z][a-z-]*)", self.section))
        self.assertTrue(set(DOCS_COMMANDS) <= used)
        self.assertTrue(used <= self.commands, used - self.commands)

    def test_outcome_and_class_equal_the_tracked_record(self) -> None:
        for key in ("outcome", "stop_reason", "first_stop_kind"):
            self.assertIn("%s: %s" % (key, self.header[key]), self.section)
        self.assertEqual(self.klass, "swi-stop")

    def test_mutation_invented_subcommand(self) -> None:
        self.refused(self.swap("phase44_trace.py cleanup", "phase44_trace.py conquer"),
                     "docs-subcommand")

    def test_mutation_overclaim_sentences(self) -> None:
        self.refused(self.section + "\nThe profile shows playability.\n",
                     "docs-claim-overreach")
        self.refused(self.section + "\nHardware compatibility is established.\n",
                     "docs-claim-overreach")

    def test_negated_sentence_is_allowed(self) -> None:
        self.assertIsNone(self.check(self.section + "\nThere is no hardware claim.\n"))

    def test_mutation_changed_outcome(self) -> None:
        self.refused(self.swap("outcome: executed", "outcome: blocked"), "docs-outcome")
        self.refused(self.swap("stop_reason: no-bios-swi", "stop_reason: no-bios-irq"),
                     "docs-outcome")
        self.refused(self.swap("outcome class swi-stop", "outcome class core-stop"),
                     "docs-outcome")

    def test_mutation_missing_heading(self) -> None:
        self.refused(self.swap("\n### Stop attribution method\n", "\n"), "docs-heading")

    def test_mutation_missing_claim_sentence(self) -> None:
        self.refused(self.swap("profile agb direct-start BIOS none rom-only",
                               "profile agb"), "docs-claim-missing")

    def test_mutation_missing_pending_sentence(self) -> None:
        self.refused(self.swap(DOCS_PENDING, "is settled"), "docs-pending")

    def test_mutation_missing_ci_scope(self) -> None:
        self.refused(self.section.replace("gates.phase44.trace.unit", "gates.other"),
                     "docs-ci-scope")

    def test_mutation_hygiene_and_threshold(self) -> None:
        self.refused(self.section + "\nSee " + HOME_EXAMPLE + ".\n", "docs-hygiene")
        self.refused(self.section + "\nA threshold of 2 applies.\n", "docs-threshold")


class SubprocessEntryTests(unittest.TestCase):
    SCRIPT = str(Path(trace.__file__).resolve())

    def run_script(self, cwd: str, *args: str) -> Any:
        return subprocess.run([sys.executable, "-B", self.SCRIPT] + list(args), cwd=cwd,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)

    def test_container_raised_refusal_exits_two_with_its_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            done = self.run_script(tmp, "cleanup", "--private-root",
                                   os.path.join(tmp, "absent", "root"))
        self.assertEqual(done.returncode, 2)
        self.assertIn("private-evidence-missing", done.stderr.decode())
        self.assertNotIn("Traceback", done.stderr.decode())

    def test_cleanup_default_root_refuses_in_a_fresh_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            done = self.run_script(tmp, "cleanup")
        self.assertEqual(done.returncode, 2)
        self.assertIn("private-evidence-missing", done.stderr.decode())

    def test_modified_rom_exits_three_with_no_observation_and_no_value(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            layout = _container_tests.build_entry_layout(Path(tmp))
            env = dict(os.environ)
            env.update(layout["env"])
            env.update(GBL_STUB_STATE=str(layout["state"]), GBL_STUB_SCENARIO="rom-touch")
            done = subprocess.run(
                [sys.executable, "-B", self.SCRIPT, "run", "--docker",
                 str(_container_tests.WRAPPER), "--private-root", str(layout["root"]),
                 "--repo-root", str(layout["repo"]), "--host-runner", str(layout["host"])],
                cwd=tmp, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
            observation_written = (layout["root"] / "observation.json").exists()
            rom_text = str(layout["rom"])
            output = done.stdout.decode() + done.stderr.decode()
        self.assertEqual(done.returncode, 3, output)
        self.assertIn("rom-modified", done.stderr.decode())
        self.assertFalse(observation_written)
        for word in (rom_text, "no-bios-swi", "0xef0b0000", "GBL44"):
            self.assertNotIn(word, output)

    def test_unknown_subcommand_exits_two(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            done = self.run_script(tmp, "no-such-command")
        self.assertEqual(done.returncode, 2)

    def test_observe_still_works_through_the_entry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "out.json")
            with open(path, "w") as stream:
                json.dump(run_json(), stream)
            done = self.run_script(tmp, "observe", "--stdout", path)
        self.assertEqual(done.returncode, 0, done.stderr.decode())
        self.assertIn("GUEST_STOP", done.stdout.decode())

    def test_importing_the_trace_module_alone_does_not_load_the_container_module(self) -> None:
        code = ("import sys; sys.path.insert(0, %r); import phase44_trace; "
                "assert 'phase44_container' not in sys.modules" % os.path.dirname(self.SCRIPT))
        done = subprocess.run([sys.executable, "-B", "-c", code], stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr.decode())


if __name__ == "__main__":
    unittest.main()
