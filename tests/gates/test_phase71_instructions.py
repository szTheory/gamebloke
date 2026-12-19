"""Hermetic tests for the Phase 71 instruction-count gate.

Every case builds an in-memory runner result and mutates it. The constants case
reads the tracked fixture manifest for the pinned digest. The test reads no
private content, no build tree, no runner, no fixture, and no network.
"""
from __future__ import annotations

import copy
import inspect
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict

import phase71_instructions as gate

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "tests" / "fixtures" / "manifest.json"
FRAME_CYCLES = 280_896


def valid_document() -> Dict[str, Any]:
    return {
        "schema": "gamebloke.result/1",
        "status": "TIMEOUT",
        "reason": "cycle-budget",
        "fixture": {"ran": True, "rom_sha256": gate.PINNED_FIXTURE_SHA256},
        "phase10": {"frame": {"state": "valid"}},
        "time": {
            "instructions": str(gate.MEASURED_20_FRAMES),
            "budget_cycles": str(gate.PINNED_BUDGET_CYCLES),
        },
    }


def with_instructions(document: Dict[str, Any], value: Any) -> Dict[str, Any]:
    document["time"]["instructions"] = value
    return document


class ConstantsTest(unittest.TestCase):
    def test_ceiling_derivation(self) -> None:
        self.assertEqual(gate.MEASURED_20_FRAMES, 625_567)
        self.assertEqual(gate.MARGIN_PERCENT, 2)
        self.assertEqual(gate.CEILING_20_FRAMES, 638_078)
        self.assertEqual(
            gate.derive_ceiling(gate.MEASURED_20_FRAMES, gate.MARGIN_PERCENT),
            gate.CEILING_20_FRAMES)
        self.assertEqual(gate.derive_ceiling(625_567, 2), 638_078)

    def test_pinned_revision(self) -> None:
        self.assertEqual(gate.PHASE70_COMPLETION_REVISION,
                         "75e3d7562f4851f3cbe67bbfb0f8a4387b460f28")
        self.assertEqual(len(gate.PHASE70_COMPLETION_REVISION), 40)

    def test_pinned_window_and_budget(self) -> None:
        self.assertEqual(gate.PINNED_FRAMES, 20)
        self.assertEqual(gate.PINNED_BUDGET_CYCLES,
                         gate.PINNED_FRAMES * FRAME_CYCLES)

    def test_pinned_digest_matches_manifest(self) -> None:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        rows = {row["id"]: row for row in manifest["fixtures"]}
        self.assertIn("rkanoid-fast-smoke", rows)
        self.assertEqual(rows["rkanoid-fast-smoke"]["build"]["artifact"]["sha256"],
                         gate.PINNED_FIXTURE_SHA256)


class VerdictTest(unittest.TestCase):
    def assert_passes(self, document: Dict[str, Any], seed: int = 0,
                      wall_ms: int = 5) -> str:
        line, code = gate.evaluate(document, gate.PINNED_FRAMES, seed, wall_ms)
        self.assertEqual(code, 0, line)
        self.assertIn("result=PASS", line)
        return line

    def assert_fails(self, document: Dict[str, Any], seed: int = 0,
                     code: str = "instruction-ceiling-exceeded") -> str:
        line, exit_code = gate.evaluate(
            document, gate.PINNED_FRAMES, seed, 5)
        self.assertEqual(exit_code, 1, line)
        self.assertIn("result=FAIL", line)
        self.assertIn(code, line)
        return line

    def test_clean_value_passes(self) -> None:
        line = self.assert_passes(valid_document())
        self.assertIn("instructions=625567", line)
        self.assertIn("seed=0", line)
        self.assertIn("ceiling=638078", line)
        self.assertIn("margin_percent=2", line)

    def test_zero_seed_passes(self) -> None:
        self.assert_passes(valid_document(), seed=0)

    def test_exact_ceiling_boundary_passes(self) -> None:
        document = with_instructions(
            valid_document(), str(gate.CEILING_20_FRAMES))
        self.assert_passes(document)

    def test_ceiling_plus_one_fails(self) -> None:
        document = with_instructions(
            valid_document(), str(gate.CEILING_20_FRAMES + 1))
        self.assert_fails(document)

    def test_seed_of_100000_fails(self) -> None:
        line = self.assert_fails(valid_document(), seed=100_000)
        self.assertIn("seed=100000", line)

    def test_verdict_helper_takes_no_wall_time(self) -> None:
        parameters = inspect.signature(gate.ceiling_verdict).parameters
        self.assertEqual(list(parameters), ["effective_instructions"])
        for name in parameters:
            self.assertNotIn("wall", name)
            self.assertNotIn("time", name)

    def test_verdict_boundary(self) -> None:
        self.assertIsNone(gate.ceiling_verdict(gate.CEILING_20_FRAMES))
        self.assertEqual(gate.ceiling_verdict(gate.CEILING_20_FRAMES + 1),
                         "instruction-ceiling-exceeded")

    def test_wall_time_is_report_only(self) -> None:
        document = valid_document()
        fast_line, fast_code = gate.evaluate(document, gate.PINNED_FRAMES, 0, 1)
        slow_line, slow_code = gate.evaluate(
            document, gate.PINNED_FRAMES, 0, 9_999_999)
        self.assertEqual(fast_code, 0)
        self.assertEqual(slow_code, 0)
        self.assertIn("wall_ms=1 ", fast_line)
        self.assertIn("wall_ms=9999999 ", slow_line)
        self.assertIn("result=PASS", fast_line)
        self.assertIn("result=PASS", slow_line)
        self.assertNotEqual(fast_line, slow_line)


class MalformedInputTest(unittest.TestCase):
    def assert_refused(self, mutate, code: str) -> None:
        document = valid_document()
        mutate(document)
        with self.assertRaises(gate.Phase71Error) as raised:
            gate.evaluate(document, gate.PINNED_FRAMES, 0, 5)
        self.assertEqual(raised.exception.code, code,
                         "expected %s, got %s: %s" %
                         (code, raised.exception.code,
                          raised.exception.detail))

    def test_malformed_instruction_string_refused(self) -> None:
        self.assert_refused(
            lambda d: with_instructions(d, "625,567"), "sample-malformed")

    def test_missing_instructions_refused(self) -> None:
        self.assert_refused(
            lambda d: d["time"].pop("instructions"), "sample-malformed")

    def test_wrong_frame_count_refused(self) -> None:
        document = valid_document()
        with self.assertRaises(gate.Phase71Error) as raised:
            gate.evaluate(document, gate.PINNED_FRAMES - 1, 0, 5)
        self.assertEqual(raised.exception.code, "frame-count-mismatch")
        with self.assertRaises(gate.Phase71Error) as raised:
            gate.validate_frames(10)
        self.assertEqual(raised.exception.code, "frame-count-mismatch")

    def test_mutated_valid_result_is_refused(self) -> None:
        mutations = {
            "status": ("sample-refused",
                       lambda d: d.__setitem__("status", "PASS")),
            "reason": ("sample-refused",
                       lambda d: d.__setitem__("reason", "frame-budget")),
            "fixture-digest": (
                "sample-refused",
                lambda d: d["fixture"].__setitem__("rom_sha256", "0" * 64)),
            "frame-state": (
                "sample-refused",
                lambda d: d["phase10"]["frame"].__setitem__("state", "blank")),
            "budget": (
                "sample-refused",
                lambda d: d["time"].__setitem__(
                    "budget_cycles", str(gate.PINNED_BUDGET_CYCLES - 1))),
        }
        for name, (code, mutate) in mutations.items():
            with self.subTest(mutation=name):
                self.assert_refused(mutate, code)

    def test_seed_out_of_range_refused(self) -> None:
        with self.assertRaises(gate.Phase71Error) as raised:
            gate.evaluate(valid_document(), gate.PINNED_FRAMES, -1, 5)
        self.assertEqual(raised.exception.code, "seed-invalid")


class PathGuardTest(unittest.TestCase):
    def test_directory_runner_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(gate.Phase71Error) as raised:
                gate.require_regular(Path(directory), "runner")
            self.assertEqual(raised.exception.code, "unsafe-file")

    def test_symlink_fixture_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "fixture.bin"
            target.write_bytes(b"x")
            link = Path(directory) / "fixture-link.bin"
            link.symlink_to(target)
            with self.assertRaises(gate.Phase71Error) as raised:
                gate.require_regular(link, "fixture")
            self.assertEqual(raised.exception.code, "unsafe-file")

    def test_missing_runner_refused(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(gate.Phase71Error) as raised:
                gate.require_regular(Path(directory) / "absent", "runner")
            self.assertEqual(raised.exception.code, "missing-file")

    def test_regular_file_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "runner"
            target.write_bytes(b"x")
            gate.require_regular(target, "runner")


class LineShapeTest(unittest.TestCase):
    def test_success_line_contains_report_fields(self) -> None:
        line, code = gate.evaluate(valid_document(), gate.PINNED_FRAMES, 0, 42)
        self.assertEqual(code, 0)
        for field in ("frames=20", "instructions=625567", "seed=0",
                      "ceiling=638078", "margin_percent=2", "wall_ms=42",
                      "result=PASS"):
            self.assertIn(field, line)

    def test_failure_line_uses_the_same_shape(self) -> None:
        document = with_instructions(
            valid_document(), str(gate.CEILING_20_FRAMES + 1))
        line, code = gate.evaluate(document, gate.PINNED_FRAMES, 0, 42)
        self.assertEqual(code, 1)
        for field in ("frames=20", "instructions=638079", "seed=0",
                      "ceiling=638078", "margin_percent=2", "wall_ms=42",
                      "result=FAIL",
                      "reason=instruction-ceiling-exceeded"):
            self.assertIn(field, line)


if __name__ == "__main__":
    unittest.main()
