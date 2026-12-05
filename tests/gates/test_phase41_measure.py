"""Hermetic tests for the Phase 41 measurement script (no private/ and no build needed)."""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest import mock

import phase41_measure as measure

GATES = Path(__file__).resolve().parent
REPO = GATES.parents[1]
SCRIPT_PATH = GATES / "phase41_measure.py"
FIXTURE_BYTES = b"synthetic stub fixture"
MUTATE_ENV = "PHASE41_STUB_MUTATION"

STUB_SOURCE = '''
import json, os, sys, time

def option(name):
    return sys.argv[sys.argv.index(name) + 1]

label = option("--label")
variant = option("--variant")
last_epoch = int(option("--last-epoch"))
table = {}
path = os.environ.get("%(env)s")
if path:
    with open(path) as handle:
        table = json.load(handle)
change = table.get(label, {})
if "__sleep" in change:
    time.sleep(change["__sleep"])
if "__exit" in change:
    sys.stderr.write("rkanoid-measure: run-failed\\n")
    sys.exit(change["__exit"])
if "__garbage" in change:
    sys.stdout.write("not json\\n")
    sys.exit(0)
record = {
    "schema": "gamebloke.rkanoid-measure-run/1", "label": label, "variant": variant,
    "image_sha256": option("--image-sha256"), "events_sha256": "e" * 64,
    "last_epoch": last_epoch, "epoch_reached": last_epoch,
    "deadline_cycle": last_epoch * 280896 + 197384, "stop": "window-complete",
    "final_cycles": 3006350, "retired_instructions": 300001,
    "frame_sha256": "f" * 64, "ram_sha256": "a" * 64,
    "cpu_stopped": 0, "cpu_stop_reason": 0, "last_termination": 1, "last_reason": 2,
    "clock": "CLOCK_MONOTONIC", "start_ns": 5000,
    "end_ns": 5000 + (2000 if variant == "core" else 2600), "elapsed_ns":
    (2000 if variant == "core" else 2600),
    "pcm_bytes": 2222 if variant == "core-pcm" else 0,
    "pcm_sha256": "b" * 64 if variant == "core-pcm" else None,
    "video_hashes": last_epoch + 1 if variant == "core-video-hash" else 0,
}
record.update({k: v for k, v in change.items() if not k.startswith("__")})
sys.stdout.write(json.dumps(record) + "\\n")
''' % {"env": MUTATE_ENV}


class FakeClock:
    def __init__(self, jump_at: int = -1):
        self.calls = 0
        self.now = 0
        self.jump_at = jump_at

    def __call__(self) -> int:
        self.calls += 1
        self.now += 1_000_000
        if self.calls == self.jump_at:
            self.now += 11_000_000_000
        return self.now


class StubRoot:
    """A temp repository root with copied schedule sources and a stub driver."""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "tests/gates").mkdir(parents=True)
        (self.root / "tests/witness").mkdir(parents=True)
        shutil.copy2(REPO / measure.ORACLE_RELATIVE, self.root / measure.ORACLE_RELATIVE)
        shutil.copy2(REPO / measure.FACTS_RELATIVE, self.root / measure.FACTS_RELATIVE)
        fixture_dir = (self.root / measure.FIXTURE_RELATIVE).parent
        fixture_dir.mkdir(parents=True)
        self.fixture = self.root / measure.FIXTURE_RELATIVE
        self.fixture.write_bytes(FIXTURE_BYTES)
        self.driver = self.root / "stub_driver.py"
        self.driver.write_text("#!%s\n%s" % (sys.executable, STUB_SOURCE))
        self.driver.chmod(0o755)
        self.table = self.root / "mutation.json"
        self.sched = measure.derive_schedule(self.root)

    def close(self) -> None:
        self.tmp.cleanup()

    def run(self, mutation: Optional[Dict[str, Any]] = None, pairs: int = 6,
            timeout: float = 30.0, clock: Optional[FakeClock] = None) -> Dict[str, Any]:
        run_dir = self.root / ("run-%d" % len(list(self.root.glob("run-*"))))
        (run_dir / "records").mkdir(parents=True)
        env = {}
        if mutation is not None:
            self.table.write_text(json.dumps(mutation))
            env[MUTATE_ENV] = str(self.table)
        with mock.patch.dict(os.environ, env):
            return measure.run_measurement(
                self.root, driver=self.driver, fixture=self.fixture,
                fixture_sha256="c" * 64, sched=self.sched, run_dir=run_dir, pairs=pairs,
                timeout=timeout, sleep=lambda _s: None, clock_ns=clock or FakeClock())


class StubCase(unittest.TestCase):
    def setUp(self) -> None:
        self.stub = StubRoot()
        self.addCleanup(self.stub.close)


class ScheduleTests(unittest.TestCase):
    def test_schedule_literals_from_repository_sources(self):
        sched = measure.derive_schedule(REPO)
        self.assertEqual(sched["events"], "0:0,1100000:8,1942688:0")
        self.assertEqual(sched["last_epoch"], 10)
        self.assertEqual(sched["release_cycle"], 1942688)
        self.assertEqual(sched["deadline_cycle"], 3006344)

    def test_hex_values_parse_and_case_does_not_matter(self):
        sched = measure.derive_schedule(REPO)
        self.assertEqual(sched["stack_address"], 50363904)
        self.assertEqual(sched["blocks_address"], 50332584)
        self.assertEqual(sched["blocks_size"], 6480)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests/gates").mkdir(parents=True)
            (root / "tests/witness").mkdir(parents=True)
            shutil.copy2(REPO / measure.FACTS_RELATIVE, root / measure.FACTS_RELATIVE)
            text = (REPO / measure.ORACLE_RELATIVE).read_text()
            (root / measure.ORACLE_RELATIVE).write_text(text)
            self.assertEqual(measure.derive_schedule(root)["stack_address"], 50363904)
            upper = text.replace("0x03007e00", "0x03007E00")
            self.assertNotEqual(upper, text)
            (root / measure.ORACLE_RELATIVE).write_text(upper)
            self.assertEqual(measure.derive_schedule(root)["stack_address"], 50363904)
            bad = text.replace("0x03007e00", "0xZZ")
            (root / measure.ORACLE_RELATIVE).write_text(bad)
            with self.assertRaises(measure.MeasureError) as caught:
                measure.derive_schedule(root)
            self.assertEqual(caught.exception.code, "schedule-constant-missing")
            self.assertIn("WITNESS_STACK_ADDRESS", caught.exception.detail)

    def test_missing_constant_refuses_naming_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests/gates").mkdir(parents=True)
            (root / "tests/witness").mkdir(parents=True)
            shutil.copy2(REPO / measure.FACTS_RELATIVE, root / measure.FACTS_RELATIVE)
            text = (REPO / measure.ORACLE_RELATIVE).read_text()
            (root / measure.ORACLE_RELATIVE).write_text(text)
            self.assertEqual(measure.derive_schedule(root)["press_cycle"], 1100000)
            (root / measure.ORACLE_RELATIVE).write_text(
                text.replace("set(WITNESS_PRESS_CYCLE 1100000)", "# removed"))
            with self.assertRaises(measure.MeasureError) as caught:
                measure.derive_schedule(root)
            self.assertEqual(caught.exception.code, "schedule-constant-missing")
            self.assertIn("WITNESS_PRESS_CYCLE", caught.exception.detail)

    def test_argv_renders_hex_size_and_decimal_length(self):
        sched = measure.derive_schedule(REPO)
        argv = measure.driver_argv(Path("drv"), sched, Path("rom.bin"), "d" * 64, "core", "lab")
        self.assertEqual(argv[argv.index("--blocks-size") + 1], "0x1950")
        self.assertEqual(argv[argv.index("--stack-length") + 1], "256")
        self.assertEqual(argv[argv.index("--blocks-address") + 1], "0x030003a8")
        self.assertEqual(argv[argv.index("--last-epoch") + 1], "10")
        self.assertEqual(len(argv), 21)


class LaunchOutcomeTests(StubCase):
    def test_clean_run_then_each_launch_failure_is_a_recorded_stop(self):
        clean = self.stub.run(mutation={}, pairs=1)
        self.assertEqual(clean["status"], "measured")
        timed = self.stub.run(mutation={"core-pcm-pair0-a": {"__sleep": 5}}, pairs=1, timeout=1)
        self.assertEqual(timed["status"], "stopped")
        self.assertEqual(timed["stops"][0]["kind"], "timeout")
        self.assertEqual(timed["stop_sample_id"], "core-pcm-pair0-a")
        refused = self.stub.run(mutation={"core-pcm-pair0-a": {"__exit": 3}}, pairs=1)
        self.assertEqual(refused["status"], "stopped")
        self.assertEqual(refused["stops"][0]["kind"], "refusal")
        self.assertIn("3", refused["stops"][0]["cause"])

    def test_malformed_output_is_a_recorded_stop_not_a_refusal(self):
        self.assertEqual(self.stub.run(mutation={}, pairs=1)["status"], "measured")
        result = self.stub.run(mutation={"core-pcm-pair0-a": {"__garbage": 1}}, pairs=1)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["stops"][0]["kind"], "malformed-output")
        self.assertTrue(result["stops"][0]["cause"].startswith("driver-output-malformed"))

    def test_guest_stop_ends_the_series(self):
        self.assertEqual(self.stub.run(mutation={}, pairs=1)["status"], "measured")
        result = self.stub.run(
            mutation={"core-pcm-pair0-b": {"stop": "guest-stopped", "epoch_reached": 4}}, pairs=1)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["stops"][0]["sample_id"], "core-pcm-pair0-b")

    def test_deadline_mismatch_is_a_refusal(self):
        self.assertEqual(self.stub.run(mutation={}, pairs=1)["status"], "measured")
        with self.assertRaises(measure.MeasureError) as caught:
            self.stub.run(mutation={"core-pcm-pair0-a": {"deadline_cycle": 1}}, pairs=1)
        self.assertEqual(caught.exception.code, "driver-deadline-mismatch")


class FreshCloneTests(unittest.TestCase):
    def test_measure_refuses_first_and_creates_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests/gates").mkdir(parents=True)
            for name in ("phase35_benchmark.py", "phase41_measure.py"):
                shutil.copy2(GATES / name, root / "tests/gates" / name)
            env = dict(os.environ)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            done = subprocess.run(
                [sys.executable, "-B", "tests/gates/phase41_measure.py", "measure"],
                cwd=str(root), capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertIn("private-evidence-missing", done.stderr)
            self.assertIn("local-only", done.stderr)
            self.assertIn(measure.FIXTURE_RELATIVE, done.stderr)
            self.assertEqual(done.stdout, "")
            self.assertNotIn("Traceback", done.stderr)
            self.assertFalse((root / "private").exists())
            self.assertFalse((root / "build").exists())

    def test_complete_fixture_passes_the_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(measure.MeasureError):
                measure.require_private_evidence(root)
            fixture = root / measure.FIXTURE_RELATIVE
            fixture.parent.mkdir(parents=True)
            fixture.write_bytes(b"x")
            measure.require_private_evidence(root)

    def test_command_classification_matches_the_parser(self):
        parser = measure.build_parser()
        choices = set()
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                choices = set(action.choices)
        self.assertEqual(measure.PRIVATE_DEPENDENT_COMMANDS, frozenset({"measure"}))
        self.assertEqual(measure.PRIVATE_FREE_COMMANDS, frozenset({"validate", "control-stop"}))
        self.assertEqual(measure.PRIVATE_DEPENDENT_COMMANDS | measure.PRIVATE_FREE_COMMANDS,
                         choices)

    def test_no_threshold_or_verdict_option_or_constant(self):
        parser = measure.build_parser()
        options: List[str] = []
        for action in parser._actions:
            if isinstance(action, argparse._SubParsersAction):
                for sub in action.choices.values():
                    for inner in sub._actions:
                        options.extend(inner.option_strings)
        self.assertTrue(options)
        for text in options:
            self.assertNotRegex(text, r"threshold|verdict|speedup")
        names = [n for n in dir(measure) if "THRESHOLD" in n.upper() or "VERDICT" in n.upper()]
        self.assertEqual(names, [])


class PairTests(StubCase):
    def test_gap_limit_constant_is_ten_seconds(self):
        self.assertEqual(measure.PAIR_GAP_MAX_NS, 10_000_000_000)

    def test_abba_order_is_balanced(self):
        order = measure.abba_order(6)
        self.assertEqual(order, [("a", "b"), ("b", "a")] * 3)
        self.assertEqual(sum(1 for pair in order if pair[0] == "a"), 3)
        self.assertEqual(measure.abba_order(1), [("a", "b")])

    def test_clean_run_has_24_vocabulary_labels(self):
        result = self.stub.run(mutation={})
        self.assertEqual(result["status"], "measured")
        labels = [r["sample_id"] for r in result["records"]]
        self.assertEqual(len(labels), 24)
        self.assertEqual(labels[:4], ["core-pcm-pair0-a", "core-pcm-pair0-b",
                                      "core-pcm-pair1-b", "core-pcm-pair1-a"])
        self.assertEqual(labels[12], "core-video-hash-pair0-a")
        self.assertEqual(len(set(labels)), 24)

    def test_gap_beyond_limit_refuses_naming_the_sample(self):
        self.assertEqual(self.stub.run(mutation={}, clock=FakeClock())["status"], "measured")
        with self.assertRaises(measure.MeasureError) as caught:
            self.stub.run(mutation={}, clock=FakeClock(jump_at=11))
        self.assertEqual(caught.exception.code, "pair-gap-invalid")
        self.assertIn("core-pcm-pair", caught.exception.detail)


class EqualityTests(StubCase):
    def refuses(self, sample: str, change: Dict[str, Any], code: str, needle: str) -> None:
        with self.assertRaises(measure.MeasureError) as caught:
            self.stub.run(mutation={sample: change}, pairs=2)
        self.assertEqual(caught.exception.code, code)
        self.assertIn(needle, caught.exception.detail)

    def test_single_field_mutations_refuse_naming_the_field(self):
        self.assertEqual(self.stub.run(mutation={}, pairs=2)["status"], "measured")
        sample = "core-pcm-pair1-b"
        self.refuses(sample, {"final_cycles": 3006351}, "guest-output-mismatch", "final_cycles")
        self.refuses(sample, {"retired_instructions": 300002}, "guest-output-mismatch",
                     "retired_instructions")
        self.refuses(sample, {"frame_sha256": "9" * 64}, "guest-output-mismatch", "frame_sha256")
        self.refuses(sample, {"ram_sha256": "9" * 64}, "guest-output-mismatch", "ram_sha256")

    def test_pcm_digest_and_capture_count_mismatch(self):
        self.assertEqual(self.stub.run(mutation={}, pairs=2)["status"], "measured")
        self.refuses("core-pcm-pair1-b", {"pcm_sha256": "9" * 64}, "guest-output-mismatch",
                     "pcm_sha256")
        self.refuses("core-video-hash-pair1-b", {"video_hashes": 3}, "capture-count-mismatch",
                     "video_hashes")

    def test_unit_level_cycles_plus_one_is_caught(self):
        result = self.stub.run(mutation={}, pairs=1)
        records = [dict(r) for r in result["records"]]
        self.assertTrue(measure.check_guest_work_equal(records)["equal"])
        records[3]["final_cycles"] += 1
        with self.assertRaises(measure.MeasureError) as caught:
            measure.check_guest_work_equal(records)
        self.assertEqual(caught.exception.code, "guest-output-mismatch")
        self.assertIn("final_cycles", caught.exception.detail)


class StatsTests(StubCase):
    def test_stats_known_vectors(self):
        self.assertEqual(measure.stats([3, 1, 2]), {"min": 1, "median": 2, "max": 3, "spread": 2})
        self.assertEqual(measure.stats([4, 1, 2, 3]),
                         {"min": 1, "median": 2.5, "max": 4, "spread": 3})

    def test_guest_fps_known_vector(self):
        self.assertAlmostEqual(measure.guest_fps(561792, 500_000_000, 280896), 4.0)

    def test_receipt_has_no_verdict_and_every_key(self):
        result = self.stub.run(mutation={})
        run_dir = self.stub.root / "run-0"
        receipt = measure.build_receipt(
            self.stub.root, self.stub.sched, result, self.stub.driver, self.stub.fixture,
            run_dir, {"CMAKE_BUILD_TYPE": "Release"}, 0.0)
        keys = ("schema status created_utc ceiling workload host driver task_driver_sha256 "
                "series variants paired_deltas guest_work separation stops stops_statement "
                "not_measured followon retained_reports error total_elapsed_seconds").split()
        for key in keys:
            self.assertIn(key, receipt)
        self.assertIsNone(receipt["ceiling"]["speed_verdict"])
        text = json.dumps(receipt)
        self.assertIsNone(re.search(r"faster|slower|speedup|regression", text, re.I))
        self.assertEqual(receipt["stops_statement"], "no stop met; ended at cycle budget")
        self.assertEqual(len(receipt["variants"]), 4)
        self.assertEqual(receipt["paired_deltas"]["core-pcm"]["signs"], ["+"] * 6)
        self.assertNotIn(str(self.stub.root), text)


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

    def test_future_annotations_first_statement(self):
        for path in (SCRIPT_PATH, Path(__file__)):
            lines = path.read_text().splitlines()
            self.assertEqual(sum(1 for l in lines if l == "from __future__ import annotations"), 1,
                             str(path))

    def test_no_python39_api_outside_comments(self):
        pattern = self.pattern()
        for path in (SCRIPT_PATH, Path(__file__)):
            text = path.read_text()
            self.assertTrue(text)
            for number, line in enumerate(text.splitlines(), 1):
                if line.lstrip().startswith("#"):
                    continue
                self.assertIsNone(pattern.search(line), "%s:%d" % (path.name, number))


if __name__ == "__main__":
    unittest.main()
