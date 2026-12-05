"""Hermetic tests for the Phase 41 measurement script (no private/ and no build needed)."""
from __future__ import annotations

import argparse
import contextlib
import io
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
REAL_FIXTURE_SHA256 = measure.FIXTURE_SHA256
MUTATE_ENV = "PHASE41_STUB_MUTATION"

STUB_LIB = '''
import hashlib


def events_digest(events):
    text = "".join(" ".join(item.split(":")) + "\\n" for item in events.split(","))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def option(argv, name):
    return argv[argv.index(name) + 1]


def measure_record(argv, change):
    variant = option(argv, "--variant")
    last_epoch = int(option(argv, "--last-epoch"))
    record = {
        "schema": "gamebloke.rkanoid-measure-run/1", "label": option(argv, "--label"),
        "variant": variant, "image_sha256": option(argv, "--image-sha256"),
        "events_sha256": events_digest(option(argv, "--events")),
        "last_epoch": last_epoch, "epoch_reached": last_epoch,
        "deadline_cycle": last_epoch * 280896 + 197384, "stop": "window-complete",
        "final_cycles": 3006350, "retired_instructions": 300001,
        "frame_sha256": "f" * 64, "ram_sha256": "a" * 64,
        "cpu_stopped": 0, "cpu_stop_reason": 0, "last_termination": 1, "last_reason": 2,
        "run_status": 0, "capture_status": 0,
        "clock": "CLOCK_MONOTONIC", "start_ns": 5000,
        "end_ns": 5000 + (2000 if variant == "core" else 2600),
        "elapsed_ns": (2000 if variant == "core" else 2600),
        "pcm_bytes": 2222 if variant == "core-pcm" else 0,
        "pcm_sha256": "b" * 64 if variant == "core-pcm" else None,
        "video_hashes": last_epoch + 1 if variant == "core-video-hash" else 0,
    }
    record.update({k: v for k, v in change.items() if not k.startswith("__")})
    return record


def witness_record(argv, change):
    last = int(option(argv, "--first-epoch")) + int(option(argv, "--epochs")) - 1
    sample = {"epoch": last, "frame_sha256": "f" * 64, "ram_sha256": "a" * 64}
    record = {"schema": "gamebloke.rkanoid-witness-run/1", "label": option(argv, "--label"),
              "image_sha256": option(argv, "--image-sha256"),
              "events_sha256": events_digest(option(argv, "--events")),
              "final_cycles": 3006350, "samples": [sample]}
    for key, value in change.items():
        if key in ("frame_sha256", "ram_sha256"):
            sample[key] = value
        elif not key.startswith("__"):
            record[key] = value
    return record
'''
STUB_NAMESPACE: Dict[str, Any] = {}
exec(STUB_LIB, STUB_NAMESPACE)

STUB_MAIN = '''
import json, os, sys, time

table = {}
path = os.environ.get("%(env)s")
if path:
    with open(path) as handle:
        table = json.load(handle)
change = table.get(option(sys.argv, "--label"), {})
if "__sleep" in change:
    time.sleep(change["__sleep"])
if "__exit" in change:
    sys.stderr.write("rkanoid-measure: run-failed\\n")
    sys.exit(change["__exit"])
if "__garbage" in change:
    sys.stdout.write("not json\\n")
    sys.exit(0)
sys.stdout.write(json.dumps(measure_record(sys.argv, change)) + "\\n")
''' % {"env": MUTATE_ENV}
STUB_SOURCE = STUB_LIB + STUB_MAIN

WITNESS_STUB_MAIN = '''
import json, os, sys

table = {}
path = os.environ.get("%(env)s")
if path:
    with open(path) as handle:
        table = json.load(handle)
change = table.get(option(sys.argv, "--label"), {})
if "__exit" in change:
    sys.stderr.write("rkanoid-witness: run-failed\\n")
    sys.exit(change["__exit"])
sys.stdout.write(json.dumps(witness_record(sys.argv, change)) + "\\n")
''' % {"env": MUTATE_ENV}
WITNESS_STUB_SOURCE = STUB_LIB + WITNESS_STUB_MAIN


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
    """A temp repository root with copied schedule sources and a stub driver.

    By default launches are answered in-process by the same record builder the stub
    scripts use, so most tests start no interpreter. A few tests pass real=True to go
    through the real subprocess path (the stub scripts and run_bounded)."""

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
        self.witness = self.root / "stub_witness.py"
        self.witness.write_text("#!%s\n%s" % (sys.executable, WITNESS_STUB_SOURCE))
        self.witness.chmod(0o755)
        self.sched = measure.derive_schedule(self.root)
        self.mutation: Dict[str, Any] = {}
        self.witness_argv: List[str] = []
        self.launches = 0

    def close(self) -> None:
        self.tmp.cleanup()

    def fake_launch(self, argv: Any, timeout: float) -> Any:
        self.launches += 1
        argv = list(argv)
        change = self.mutation.get(argv[argv.index("--label") + 1], {})
        if "__sleep" in change and change["__sleep"] > timeout:
            return measure.Launch(-1, b"", "", True, False)
        if "__exit" in change:
            return measure.Launch(change["__exit"], b"", "rkanoid-measure: run-failed\n",
                                  False, False)
        if "__garbage" in change:
            return measure.Launch(0, b"not json\n", "", False, False)
        if "--first-epoch" in argv:
            self.witness_argv = argv[1:]
            record = STUB_NAMESPACE["witness_record"](argv, change)
        else:
            record = STUB_NAMESPACE["measure_record"](argv, change)
        return measure.Launch(0, (json.dumps(record) + "\n").encode("utf-8"), "", False, False)

    @contextlib.contextmanager
    def patched(self, mutation: Optional[Dict[str, Any]] = None, real: bool = False) -> Any:
        """Route launches to the in-process fake (default) or the real stub scripts."""
        self.mutation = mutation if mutation is not None else {}
        with contextlib.ExitStack() as stack:
            if real:
                if mutation is not None:
                    self.table.write_text(json.dumps(mutation))
                    stack.enter_context(mock.patch.dict(os.environ, {MUTATE_ENV: str(self.table)}))
            else:
                stack.enter_context(mock.patch.object(measure, "launch_driver", self.fake_launch))
            yield

    def run(self, mutation: Optional[Dict[str, Any]] = None, pairs: int = 6,
            timeout: float = 30.0, clock: Optional[FakeClock] = None,
            real: bool = False) -> Dict[str, Any]:
        run_dir = self.root / ("run-%d" % len(list(self.root.glob("run-*"))))
        (run_dir / "records").mkdir(parents=True)
        with self.patched(mutation, real):
            return measure.run_measurement(
                self.root, driver=self.driver, fixture=self.fixture,
                fixture_sha256="c" * 64, sched=self.sched, run_dir=run_dir, pairs=pairs,
                timeout=timeout, sleep=lambda _s: None, clock_ns=clock or FakeClock())

    def finish(self, mutation: Optional[Dict[str, Any]] = None, pairs: int = 1,
               timeout: float = 30.0, real: bool = False, **extra: Any) -> "Finished":
        run_dir = self.root / ("fin-%d" % len(list(self.root.glob("fin-*"))))
        (run_dir / "records").mkdir(parents=True)
        out, err = io.StringIO(), io.StringIO()
        with self.patched(mutation, real), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = measure.finish_run(
                self.root, driver=self.driver, fixture=self.fixture, sched=self.sched,
                run_dir=run_dir, cache={"CMAKE_BUILD_TYPE": "Release"}, started=0.0,
                pairs=pairs, timeout=timeout, driver_override=True,
                sleep=lambda _s: None, clock_ns=FakeClock(), **extra)
        receipt_path = run_dir / "measurement.json"
        receipt = json.loads(receipt_path.read_text()) if receipt_path.exists() else None
        return Finished(code, out.getvalue(), err.getvalue(), run_dir, receipt)


class Finished:
    def __init__(self, code: int, out: str, err: str, run_dir: Path,
                 receipt: Optional[Dict[str, Any]]):
        self.code, self.out, self.err = code, out, err
        self.run_dir, self.receipt = run_dir, receipt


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

    def test_facts_image_digest_must_equal_the_pinned_fixture_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests/gates").mkdir(parents=True)
            (root / "tests/witness").mkdir(parents=True)
            shutil.copy2(REPO / measure.ORACLE_RELATIVE, root / measure.ORACLE_RELATIVE)
            facts = (REPO / measure.FACTS_RELATIVE).read_text()
            (root / measure.FACTS_RELATIVE).write_text(facts)
            self.assertEqual(measure.derive_schedule(root)["facts"]["image_sha256"],
                             measure.FIXTURE_SHA256)
            mutated = facts.replace(measure.FIXTURE_SHA256, "0" * 64)
            self.assertNotEqual(mutated, facts)
            (root / measure.FACTS_RELATIVE).write_text(mutated)
            with self.assertRaises(measure.MeasureError) as caught:
                measure.derive_schedule(root)
            self.assertEqual(caught.exception.code, "fixture-facts-mismatch")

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

    def test_real_subprocess_path_clean_timeout_exit_and_garbage(self):
        """The one place the real stub scripts and run_bounded are exercised: a short injected
        timeout kills a sleeping stub, so no test waits on a real multi-second sleep."""
        self.assertEqual(self.stub.run(mutation={}, pairs=1, real=True)["status"], "measured")
        killed = self.stub.run(mutation={"core-pcm-pair0-a": {"__sleep": 30}}, pairs=1,
                               timeout=0.5, real=True)
        self.assertEqual(killed["stops"][0]["kind"], "timeout")
        refused = self.stub.run(mutation={"core-pcm-pair0-a": {"__exit": 3}}, pairs=1, real=True)
        self.assertEqual(refused["stops"][0]["kind"], "refusal")
        garbage = self.stub.run(mutation={"core-pcm-pair0-a": {"__garbage": 1}}, pairs=1,
                                real=True)
        self.assertEqual(garbage["stops"][0]["kind"], "malformed-output")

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

    def test_identity_fields_are_compared_across_records_and_to_the_pins(self):
        self.assertEqual(self.stub.run(mutation={}, pairs=2)["status"], "measured")
        sample = "core-pcm-pair1-b"
        self.refuses(sample, {"events_sha256": "9" * 64}, "guest-output-mismatch",
                     "events_sha256")
        self.refuses(sample, {"image_sha256": "9" * 64}, "guest-output-mismatch",
                     "image_sha256")
        result = self.stub.run(mutation={}, pairs=1)
        records = [dict(r) for r in result["records"]]
        pinned_events = measure.events_digest(self.stub.sched["events"])
        self.assertTrue(measure.check_guest_work_equal(records, "c" * 64, pinned_events)["equal"])
        for field, kwargs in (("image_sha256", {"image_sha256": "d" * 64}),
                              ("events_sha256", {"events_sha256": "d" * 64})):
            with self.subTest(pin=field):
                with self.assertRaises(measure.MeasureError) as caught:
                    measure.check_guest_work_equal(records, **kwargs)
                self.assertEqual(caught.exception.code, "guest-output-mismatch")
                self.assertIn(field, caught.exception.detail)
        records[2]["epoch_reached"] += 1
        with self.assertRaises(measure.MeasureError) as caught:
            measure.check_guest_work_equal(records)
        self.assertIn("epoch_reached", caught.exception.detail)

    def test_events_digest_matches_the_canonical_text(self):
        text = "0 0\n1100000 8\n1942688 0\n"
        self.assertEqual(measure.events_digest("0:0,1100000:8,1942688:0"),
                         measure.hashlib.sha256(text.encode()).hexdigest())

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
        self.assertEqual(receipt["stops_statement"], measure.STOPS_EMPTY_STATEMENT)
        self.assertEqual(len(receipt["variants"]), 4)
        self.assertEqual(receipt["paired_deltas"]["core-pcm"]["signs"], ["+"] * 6)
        self.assertNotIn(str(self.stub.root), text)


HEADER = REPO / "include" / "gamebloke" / "gamebloke.h"
STOP_KEYS = ["sample_id", "kind", "class", "cpu_stop_reason", "cpu_stop_name", "termination",
             "termination_name", "reason", "reason_name", "epoch_reached", "final_cycles",
             "cause", "record"]


def header_enum(name: str) -> Dict[int, str]:
    text = HEADER.read_text()
    match = re.search(r"typedef enum " + name + r" \{(.*?)\} " + name + ";", text, re.S)
    assert match is not None, name
    pairs = re.findall(r"\b(GBL_[A-Z0-9_]+) = (\d+)", match.group(1))
    return {int(value): ident for ident, value in pairs}


class HeaderTableTests(unittest.TestCase):
    def test_cpu_stop_table_equals_header(self):
        parsed = header_enum("gbl_cpu_stop_reason")
        self.assertEqual(len(parsed), 17)
        self.assertEqual(measure.CPU_STOP, parsed)

    def test_bios_none_is_every_no_bios_member(self):
        parsed = header_enum("gbl_cpu_stop_reason")
        expected = frozenset(v for v, n in parsed.items() if n.endswith("_NO_BIOS"))
        self.assertEqual(expected, frozenset(range(4, 12)))
        self.assertEqual(measure.BIOS_NONE, expected)

    def test_termination_table_equals_header(self):
        self.assertEqual(measure.TERMINATION_NAMES, header_enum("gbl_run_termination"))

    def test_reason_table_equals_header(self):
        self.assertEqual(measure.REASON_NAMES, header_enum("gbl_run_reason"))


CPU_STOP_CASES = (1, 2, 3, 12, 13, 14, 15, 16)


def cpu_mutation(reason: int) -> Dict[str, Any]:
    return {"cpu_stopped": 1, "cpu_stop_reason": reason, "stop": "guest-stopped",
            "epoch_reached": 4, "last_termination": 2, "last_reason": 8}


class StopTableTests(StubCase):
    def test_clean_run_states_no_stop_met(self):
        done = self.stub.finish(mutation={})
        self.assertEqual(done.code, 0, done.err)
        self.assertEqual(done.receipt["status"], "measured")
        self.assertEqual(done.receipt["stops"], [])
        self.assertEqual(done.receipt["stops_statement"], measure.STOPS_EMPTY_STATEMENT)
        self.assertEqual(measure.STOPS_EMPTY_STATEMENT, "no stop met; ended at cycle budget")

    def test_stop_run_never_carries_the_empty_statement_or_measured(self):
        self.assertEqual(self.stub.finish(mutation={}).code, 0)
        done = self.stub.finish(mutation={"core-pcm-pair0-b": cpu_mutation(2)})
        self.assertEqual(done.code, 4)
        receipt = done.receipt
        self.assertEqual(receipt["status"], "stopped")
        self.assertNotEqual(receipt["stops_statement"], measure.STOPS_EMPTY_STATEMENT)
        self.assertEqual(receipt["stops_statement"], measure.STOPS_RECORDED_STATEMENT)
        self.assertTrue(receipt["stops"])
        self.assertIsNone(receipt["guest_work"])
        for key in ("variants", "paired_deltas", "separation"):
            self.assertEqual(receipt[key], {})
        self.assertEqual(list(receipt["stops"][0].keys()), STOP_KEYS)
        self.assertIn("record:core-pcm-pair0-a", receipt["retained_reports"])
        self.assertIn("record:core-pcm-pair0-b", receipt["retained_reports"])

    def test_unknown_number_is_named_unknown_never_mapped(self):
        self.assertEqual(self.stub.finish(mutation={}).code, 0)
        done = self.stub.finish(mutation={"core-pcm-pair0-a": cpu_mutation(99)})
        self.assertEqual(done.code, 4)
        stop = done.receipt["stops"][0]
        self.assertEqual(stop["cpu_stop_name"], "unknown-99")
        self.assertEqual(stop["class"], "core-stop")


class UnexpectedStopTests(StubCase):
    def check(self, mutation: Dict[str, Any], kind: str, klass: str,
              sample: str = "core-pcm-pair0-b", timeout: float = 30.0) -> Dict[str, Any]:
        self.assertEqual(self.stub.finish(mutation={}).code, 0)
        done = self.stub.finish(mutation={sample: mutation}, timeout=timeout)
        self.assertEqual(done.code, 4, done.err)
        self.assertEqual(done.receipt["status"], "stopped")
        self.assertEqual(len(done.receipt["stops"]), 1)
        stop = done.receipt["stops"][0]
        self.assertEqual(stop["kind"], kind)
        self.assertEqual(stop["class"], klass)
        self.assertEqual(stop["sample_id"], sample)
        self.assertTrue(stop["cause"])
        self.assertEqual(done.err, "phase41-measure: stopped %s: %s\n" % (sample, stop["cause"]))
        seen = {p.stem for p in (done.run_dir / "records").iterdir()}
        self.assertLessEqual(seen, {"core-pcm-pair0-a", "core-pcm-pair0-b"})
        self.assertFalse((done.run_dir / "OWNER-DECISION.md").exists())
        return stop

    def test_cpu_stops_that_are_not_bios_none(self):
        for reason in CPU_STOP_CASES:
            with self.subTest(reason=reason):
                stop = self.check(cpu_mutation(reason), "cpu-stop", "core-stop")
                self.assertEqual(stop["cpu_stop_reason"], reason)
                self.assertEqual(stop["cpu_stop_name"], measure.CPU_STOP[reason])
                self.assertEqual(stop["termination_name"], "GBL_RUN_STOPPED")
                self.assertEqual(stop["reason_name"], "GBL_RUN_REASON_GUEST_STOP")
                self.assertEqual(stop["epoch_reached"], 4)
                self.assertEqual(stop["record"], "records/core-pcm-pair0-b.json")

    def test_termination_stop_with_cpu_reason_zero(self):
        stop = self.check({"last_termination": 2, "last_reason": 8, "stop": "guest-stopped",
                           "epoch_reached": 5}, "run-termination", "core-stop")
        self.assertIn("GBL_RUN_STOPPED", stop["cause"])

    def test_cpu_stopped_without_a_reason_is_recorded(self):
        stop = self.check({"cpu_stopped": 1}, "run-termination", "core-stop")
        self.assertIn("missing reason", stop["cause"])

    def test_driver_exit_is_a_recorded_refusal_stop(self):
        stop = self.check({"__exit": 1}, "refusal", "harness-refusal")
        self.assertIsNone(stop["record"])

    def test_run_refusal_is_not_reported_as_a_guest_stop(self):
        refused = {"stop": "run-refused", "run_status": 1, "capture_status": 0,
                   "last_termination": 0, "last_reason": 0, "epoch_reached": 3}
        stop = self.check(refused, "run-refused", "harness-refusal")
        self.assertIn("run call refused (status 1)", stop["cause"])
        self.assertNotIn("guest", stop["cause"])
        self.assertEqual(stop["epoch_reached"], 3)

    def test_capture_begin_refusal_names_the_capture_status(self):
        refused = {"stop": "run-refused", "run_status": 0, "capture_status": 11,
                   "last_termination": 0, "last_reason": 0, "epoch_reached": 2}
        stop = self.check(refused, "run-refused", "harness-refusal")
        self.assertIn("audio capture begin refused (status 11)", stop["cause"])

    def test_nonzero_status_under_window_complete_is_not_clean(self):
        for field in ("run_status", "capture_status"):
            with self.subTest(field=field):
                stop = self.check({field: 1}, "run-termination", "core-stop")
                self.assertEqual(stop["sample_id"], "core-pcm-pair0-b")

    def test_malformed_output_is_a_stop_not_a_refusal(self):
        stop = self.check({"__garbage": 1}, "malformed-output", "harness-refusal")
        self.assertTrue(stop["cause"].startswith("driver-output-malformed"))

    def test_timeout_is_a_stop(self):
        self.check({"__sleep": 5}, "timeout", "harness-refusal", timeout=1.0)

    def test_first_sample_stop_leaves_no_later_launches(self):
        stop = self.check(cpu_mutation(2), "cpu-stop", "core-stop", sample="core-pcm-pair0-a")
        self.assertEqual(stop["sample_id"], "core-pcm-pair0-a")


NO_BIOS_VALUES = (4, 5, 6, 7, 8, 9, 10, 11)


class PathRefusalTests(StubCase):
    def outside_copy(self, source: Path) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        target = Path(tmp.name) / source.name
        shutil.copy2(source, target)
        return target

    def test_outside_driver_refuses_before_any_launch(self):
        self.assertEqual(self.stub.finish(mutation={}).code, 0)
        launches = self.stub.launches
        for name, kwargs in (("driver", {"driver": self.outside_copy(self.stub.driver)}),
                             ("witness", {"witness_driver":
                                          self.outside_copy(self.stub.witness)})):
            with self.subTest(path=name):
                before = list(self.stub.root.glob("fin-*"))
                with self.assertRaises(measure.MeasureError) as caught:
                    run_dir = self.stub.root / ("fin-x%s" % name)
                    (run_dir / "records").mkdir(parents=True)
                    base = dict(root=self.stub.root, driver=self.stub.driver,
                                fixture=self.stub.fixture, sched=self.stub.sched,
                                run_dir=run_dir, cache={}, started=0.0, pairs=1, timeout=30.0,
                                driver_override=True)
                    base.update(kwargs)
                    with self.stub.patched({}):
                        measure.finish_run(**base)
                self.assertEqual(caught.exception.code, "evidence-root-unsafe")
                self.assertEqual(self.stub.launches, launches)
                self.assertEqual(list((run_dir / "records").iterdir()), [])
                self.assertEqual(len(list(self.stub.root.glob("fin-*"))), len(before) + 1)

    def test_stop_receipt_failure_keeps_the_stop_exit_code_and_decision(self):
        self.assertEqual(self.stub.finish(mutation={}).code, 0)
        boom = measure.MeasureError("paths", "evidence-root-unsafe", "forced")
        with mock.patch.object(measure, "build_receipt", side_effect=boom):
            owner = self.stub.finish(mutation={"core-pcm-pair0-b": cpu_mutation(6)})
            plain = self.stub.finish(mutation={"core-pcm-pair0-b": cpu_mutation(2)})
        self.assertEqual(owner.code, 3)
        self.assertTrue((owner.run_dir / "OWNER-DECISION.md").is_file())
        self.assertIn("owner-decision bios-none-stop GBL_CPU_STOP_SWI_NO_BIOS", owner.err)
        self.assertIn("stop receipt not written (evidence-root-unsafe)", owner.err)
        self.assertIsNone(owner.receipt)
        self.assertEqual(plain.code, 4)
        self.assertIn("stopped core-pcm-pair0-b", plain.err)
        self.assertIn("stop receipt not written", plain.err)
        self.assertTrue((plain.run_dir / "records" / "core-pcm-pair0-b.json").is_file())


class OwnerDecisionTests(StubCase):
    def decision(self, reason: int) -> Finished:
        done = self.stub.finish(mutation={"core-pcm-pair0-b": cpu_mutation(reason)})
        self.assertEqual(done.code, 3, done.err)
        return done

    def test_every_no_bios_reason_is_an_owner_decision(self):
        self.assertEqual(self.stub.finish(mutation={}).code, 0)
        for reason in NO_BIOS_VALUES:
            with self.subTest(reason=reason):
                done = self.decision(reason)
                name = measure.CPU_STOP[reason]
                receipt = done.receipt
                self.assertEqual(receipt["status"], "owner-decision")
                self.assertEqual(len(receipt["stops"]), 1)
                stop = receipt["stops"][0]
                self.assertEqual(stop["class"], "bios-none")
                self.assertEqual(stop["cpu_stop_name"], name)
                self.assertEqual(stop["cpu_stop_reason"], reason)
                self.assertEqual(receipt["stops_statement"], measure.STOPS_RECORDED_STATEMENT)
                self.assertIsNone(receipt["guest_work"])
                file = done.run_dir / "OWNER-DECISION.md"
                self.assertTrue(file.is_file())
                self.assertEqual(stat.S_IMODE(file.stat().st_mode), 0o600)
                self.assertIn(name, file.read_text())
                seen = {p.stem for p in (done.run_dir / "records").iterdir()}
                self.assertLessEqual(seen, {"core-pcm-pair0-a", "core-pcm-pair0-b"})
                self.assertEqual(
                    done.err,
                    "phase41-measure: owner-decision bios-none-stop %s (see %s/OWNER-DECISION.md);"
                    " the GSD run must stop at a blocking-human gate\n" %
                    (name, done.run_dir.relative_to(self.stub.root).as_posix()))
                self.assertEqual(done.out, "")

    def test_swi_and_irq_are_told_apart(self):
        swi = (self.decision(6).run_dir / "OWNER-DECISION.md").read_text()
        irq = (self.decision(9).run_dir / "OWNER-DECISION.md").read_text()
        self.assertIn("GBL_CPU_STOP_SWI_NO_BIOS", swi)
        self.assertNotIn("GBL_CPU_STOP_IRQ_NO_BIOS", swi)
        self.assertIn("GBL_CPU_STOP_IRQ_NO_BIOS", irq)
        self.assertNotIn("GBL_CPU_STOP_SWI_NO_BIOS", irq)
        self.assertNotEqual(swi, irq)

    def test_file_has_template_headings_and_facts(self):
        done = self.decision(6)
        text = (done.run_dir / "OWNER-DECISION.md").read_text()
        lines = text.splitlines()
        self.assertEqual(lines[0], "# Owner decision required: BIOS-none stop met on the "
                                   "Arkanoid in-game path")
        self.assertTrue(lines[2].startswith("Status: OPEN (blocking-human)."))
        for heading in ("## What was observed (measurement, not inference)",
                        "## Why this is an owner decision", "## Options",
                        "## What was NOT done", "## Next action"):
            self.assertIn(heading, lines)
        for number in ("1. ", "2. ", "3. "):
            self.assertTrue(any(l.startswith(number) for l in lines))
        for fact in ("core-pcm-pair0-b", self.stub.sched["events"], "core-pcm", "GBL_RUN_STOPPED",
                     "GBL_RUN_REASON_GUEST_STOP", "3006350 cycles", "epoch 4", "300001 retired",
                     "records/core-pcm-pair0-b.json", "sha256 "):
            self.assertIn(fact, text)
        self.assertIn("No HLE, no BIOS bytes, no profile change, no retry", text)
        self.assertNotIn(str(self.stub.root), text)
        self.assertIsNone(re.search(r"/Users/|/home/|[A-Za-z]:\\|@", text))

    def test_clean_and_exit_4_runs_never_create_the_file(self):
        clean = self.stub.finish(mutation={})
        self.assertEqual(clean.code, 0)
        self.assertFalse((clean.run_dir / "OWNER-DECISION.md").exists())
        stopped = self.stub.finish(mutation={"core-pcm-pair0-b": cpu_mutation(12)})
        self.assertEqual(stopped.code, 4)
        self.assertFalse((stopped.run_dir / "OWNER-DECISION.md").exists())

    def test_no_continuation_code_names_a_workaround(self):
        text = SCRIPT_PATH.read_text()
        for word in ("retry", "hle(", "bios_bytes", "gba_bios"):
            self.assertNotIn(word, text.lower().replace("no retry", ""), word)


class WitnessCrosscheckTests(StubCase):
    def with_witness(self, mutation: Optional[Dict[str, Any]] = None) -> Finished:
        return self.stub.finish(mutation=mutation if mutation is not None else {},
                                witness_driver=self.stub.witness)

    def test_equal_witness_passes_and_is_recorded(self):
        done = self.with_witness()
        self.assertEqual(done.code, 0, done.err)
        self.assertTrue(done.out.rstrip().endswith("witness_crosscheck=equal"), done.out)
        check = done.receipt["workload"]["witness_crosscheck"]
        self.assertEqual(sorted(check), sorted(["performed", "equal", "final_cycles",
                                                "frame_sha256", "ram_sha256", "events_sha256",
                                                "not_compared", "record"]))
        self.assertIn("retired_instructions", check["not_compared"])
        self.assertTrue(check["performed"] and check["equal"])
        self.assertEqual(check["final_cycles"], 3006350)
        retained = done.receipt["retained_reports"]
        self.assertIn("witness_driver", retained)
        self.assertIn("witness_crosscheck", retained)
        self.assertTrue((done.run_dir / "records" / "witness-crosscheck.json").is_file())

    def test_each_guest_field_mismatch_refuses_without_a_receipt(self):
        self.assertEqual(self.with_witness().code, 0)
        cases = (("final_cycles", 3006351), ("frame_sha256", "9" * 64), ("ram_sha256", "9" * 64),
                 ("events_sha256", "9" * 64), ("image_sha256", "9" * 64))
        for field, value in cases:
            with self.subTest(field=field):
                with self.assertRaises(measure.MeasureError) as caught:
                    self.with_witness({"witness-crosscheck": {field: value}})
                self.assertEqual(caught.exception.code, "witness-crosscheck-mismatch")
                self.assertEqual(caught.exception.detail, field)
                newest = sorted(self.stub.root.glob("fin-*"), key=lambda p: int(p.name[4:]))[-1]
                self.assertFalse((newest / "measurement.json").exists())

    def test_witness_failure_and_missing_driver_refuse(self):
        self.assertEqual(self.with_witness().code, 0)
        with self.assertRaises(measure.MeasureError) as caught:
            self.with_witness({"witness-crosscheck": {"__exit": 1}})
        self.assertEqual(caught.exception.code, "witness-crosscheck-mismatch")
        with self.assertRaises(measure.MeasureError) as caught:
            self.stub.finish(mutation={}, witness_driver=self.stub.root / "absent")
        self.assertEqual(caught.exception.code, "witness-driver-missing")

    def test_skipped_path_records_performed_false(self):
        done = self.stub.finish(mutation={})
        self.assertEqual(done.code, 0)
        self.assertTrue(done.out.rstrip().endswith("witness_crosscheck=skipped"), done.out)
        check = done.receipt["workload"]["witness_crosscheck"]
        self.assertFalse(check["performed"])
        self.assertFalse(check["equal"])
        self.assertEqual(check["reason"], "driver-override")
        self.assertNotIn("witness_driver", done.receipt["retained_reports"])

    def test_witness_receives_the_derived_schedule(self):
        self.assertEqual(self.with_witness().code, 0)
        argv = self.stub.witness_argv

        def value(name: str) -> str:
            return argv[argv.index(name) + 1]
        self.assertEqual(value("--events"), self.stub.sched["events"])
        self.assertEqual(value("--first-epoch"), "3")
        self.assertEqual(value("--epochs"), "8")
        self.assertEqual(value("--block-size"), "40")
        self.assertEqual(value("--bonusx-offset"), "34")
        self.assertEqual(value("--ret-menu"), "0x0800018c")
        self.assertEqual(value("--ret-game"), "0x080001a8")
        self.assertEqual(value("--blocks-size"), "0x1950")
        self.assertEqual(value("--label"), "witness-crosscheck")

    def test_crosscheck_function_compares_every_exposed_field(self):
        run_dir = self.stub.root / "direct"
        (run_dir / "records").mkdir(parents=True)
        measured = {"final_cycles": 3006350, "frame_sha256": "f" * 64, "ram_sha256": "9" * 64,
                    "events_sha256": measure.events_digest(self.stub.sched["events"])}
        with self.stub.patched({}), self.assertRaises(measure.MeasureError) as caught:
            measure.witness_crosscheck(self.stub.root, self.stub.sched, self.stub.witness,
                                       self.stub.fixture, "c" * 64, measured, run_dir, 30.0)
        self.assertEqual(caught.exception.detail, "ram_sha256")


class ControlStopTests(StubCase):
    def setup_build(self, mutation: Dict[str, Any]) -> Path:
        build = self.stub.root / "build" / "diagnostics-arm"
        (build / "generated" / "fixtures").mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.stub.driver, build / measure.DRIVER_TARGET)
        (build / "generated" / "fixtures" / "owned-arm-swi.gba").write_bytes(b"synthetic swi")
        self.stub.mutation = mutation
        return build

    def run_control(self, mutation: Dict[str, Any], *extra: str) -> Any:
        self.setup_build(mutation)
        args = measure.build_parser().parse_args(["control-stop"] + list(extra))
        out = io.StringIO()
        with mock.patch.object(measure, "ROOT", self.stub.root), \
                self.stub.patched(mutation), contextlib.redirect_stdout(out):
            code = measure.control_stop_command(args)
        return code, out.getvalue()

    SWI = {"cpu_stopped": 1, "cpu_stop_reason": 6, "last_termination": 2, "last_reason": 8,
           "stop": "guest-stopped", "epoch_reached": 0}

    def test_swi_stop_is_observed_and_a_decision_is_written(self):
        code, out = self.run_control({"control-stop": self.SWI})
        self.assertEqual(code, 0)
        self.assertEqual(out, "phase41-measure: control-stop ok cpu_stop=GBL_CPU_STOP_SWI_NO_BIOS "
                              "class=bios-none owner_decision_written=yes\n")
        file = self.stub.root / "build" / "phase41-control" / "OWNER-DECISION.md"
        self.assertTrue(file.is_file())
        self.assertIn("GBL_CPU_STOP_SWI_NO_BIOS", file.read_text())
        self.assertEqual(list(self.stub.root.glob("private/**/OWNER-DECISION.md")), [])

    def test_no_stop_refuses_control_stop_not_observed(self):
        with self.assertRaises(measure.MeasureError) as caught:
            self.run_control({})
        self.assertEqual(caught.exception.code, "control-stop-not-observed")
        self.assertFalse((self.stub.root / "build" / "phase41-control").exists())

    def test_other_stop_does_not_pass_the_control(self):
        other = dict(self.SWI, cpu_stop_reason=9)
        with self.assertRaises(measure.MeasureError) as caught:
            self.run_control({"control-stop": other})
        self.assertEqual(caught.exception.code, "control-stop-not-observed")

    def test_scratch_inside_the_measurement_tree_is_refused(self):
        with self.assertRaises(measure.MeasureError) as caught:
            self.run_control({"control-stop": self.SWI}, "--scratch",
                             "private/phase41-measurement/evidence/control")
        self.assertEqual(caught.exception.code, "evidence-root-unsafe")


    def test_scratch_must_be_a_subdirectory_under_build(self):
        code, _out = self.run_control({"control-stop": self.SWI}, "--scratch", "build/ok-scratch")
        self.assertEqual(code, 0)
        self.assertTrue((self.stub.root / "build" / "ok-scratch" / "OWNER-DECISION.md").is_file())
        for scratch in ("build", "private", "private/other", "private/phase41-control",
                        "build/diagnostics-arm", "build/diagnostics-arm/inside", "docs/x"):
            with self.subTest(scratch=scratch):
                with self.assertRaises(measure.MeasureError) as caught:
                    self.run_control({"control-stop": self.SWI}, "--scratch", scratch)
                self.assertEqual(caught.exception.code, "evidence-root-unsafe")
                self.assertRegex(caught.exception.detail, r"scratch|under private/ or build/")
        self.assertFalse((self.stub.root / "private" / "OWNER-DECISION.md").exists())
        self.assertFalse((self.stub.root / "build" / "OWNER-DECISION.md").exists())


class ValidateCase(StubCase):
    """A hermetic valid receipt: stub driver under build/, run evidence under private/."""

    def setUp(self) -> None:
        super().setUp()
        root = self.stub.root
        # The hermetic fixture is not the real image: pin the stub fixture digest instead.
        pin = mock.patch.object(measure, "FIXTURE_SHA256",
                                measure.hashlib.sha256(FIXTURE_BYTES).hexdigest())
        pin.start()
        self.addCleanup(pin.stop)
        # The facts file names the real image digest; the stub root mirrors the pinned stub one.
        facts_path = root / measure.FACTS_RELATIVE
        facts_path.write_text(facts_path.read_text().replace(
            REAL_FIXTURE_SHA256, measure.FIXTURE_SHA256))
        self.stub.sched = measure.derive_schedule(root)
        build = root / "build" / "diagnostics-arm"
        build.mkdir(parents=True)
        self.driver = build / measure.DRIVER_TARGET
        self.witness = build / measure.WITNESS_TARGET
        shutil.copy2(self.stub.driver, self.driver)
        shutil.copy2(self.stub.witness, self.witness)
        self.run_dir = root / "private" / "phase41-measurement" / "evidence" / "run-0"
        (self.run_dir / "records").mkdir(parents=True)
        out, err = io.StringIO(), io.StringIO()
        with self.stub.patched({}), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(err):
            code = measure.finish_run(
                root, driver=self.driver, fixture=self.stub.fixture, sched=self.stub.sched,
                run_dir=self.run_dir, cache={"CMAKE_BUILD_TYPE": "Release"}, started=0.0,
                pairs=1, timeout=30.0, driver_override=True, witness_driver=self.witness,
                sleep=lambda _s: None, clock_ns=FakeClock())
        self.assertEqual(code, 0, err.getvalue())
        self.out = out.getvalue()
        self.receipt = json.loads((self.run_dir / "measurement.json").read_text())
        self.receipt["driver"]["override"] = False
        self.root = root

    def raw_of(self, receipt: Dict[str, Any]) -> bytes:
        return (json.dumps(receipt, indent=2) + "\n").encode("utf-8")

    def validate(self, receipt: Optional[Dict[str, Any]] = None, raw: Optional[bytes] = None,
                 require_files: bool = False, expect: Optional[str] = None) -> Dict[str, Any]:
        if raw is None:
            raw = self.raw_of(self.receipt if receipt is None else receipt)
        return measure.validate_receipt(raw, self.root, require_files, expect)

    def mutated(self, change: Any) -> Dict[str, Any]:
        copy = json.loads(json.dumps(self.receipt))
        change(copy)
        return copy

    def refused(self, code: str, fragment: str, **kwargs: Any) -> None:
        with self.assertRaises(measure.MeasureError) as caught:
            self.validate(**kwargs)
        self.assertEqual(caught.exception.code, code, caught.exception.detail)
        self.assertIn(fragment, caught.exception.detail)


def set_path(receipt: Dict[str, Any], path: str, value: Any) -> None:
    node = receipt
    parts = path.split(".")
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = value


def drop_path(receipt: Dict[str, Any], path: str) -> None:
    node = receipt
    parts = path.split(".")
    for part in parts[:-1]:
        node = node[part]
    del node[parts[-1]]


class ValidateNegativeTests(ValidateCase):
    def test_the_unmutated_twin_passes(self):
        result = self.validate(require_files=True)
        self.assertEqual(result["status"], "measured")
        self.assertEqual(result["absent"], [])
        self.assertEqual(result["sha256"], measure.hashlib.sha256(self.raw_of(self.receipt))
                         .hexdigest())

    def test_each_mutation_gives_exactly_its_code(self):
        self.validate(require_files=True)
        wrong_driver = "0" * 64
        record_key = [k for k in self.receipt["retained_reports"] if k.startswith("record:")][0]
        cases = (
            ("schema", "receipt-wrong-schema", "schema", lambda r: set_path(r, "schema", "x/1")),
            ("missing top key", "receipt-malformed", "task_driver_sha256",
             lambda r: drop_path(r, "task_driver_sha256")),
            ("missing nested key", "receipt-malformed", "workload.press_cycle",
             lambda r: drop_path(r, "workload.press_cycle")),
            ("mistyped key", "receipt-malformed", "workload.hold_frames",
             lambda r: set_path(r, "workload.hold_frames", "4")),
            ("bool as int", "receipt-malformed", "workload.press_cycle",
             lambda r: set_path(r, "workload.press_cycle", True)),
            ("empty stops other statement", "receipt-malformed", "stops_statement",
             lambda r: set_path(r, "stops_statement", "no stops")),
            ("owner decision", "receipt-owner-decision-open", "owner-decision",
             lambda r: set_path(r, "status", "owner-decision")),
            ("stopped", "receipt-not-passing", "stopped",
             lambda r: set_path(r, "status", "stopped")),
            ("stale driver", "stale-driver", "task_driver_sha256",
             lambda r: set_path(r, "task_driver_sha256", wrong_driver)),
            ("retained size", "stale-digest", "size",
             lambda r: set_path(r, "retained_reports.%s.size" % record_key,
                                r["retained_reports"][record_key]["size"] + 1)),
            ("retained digest", "stale-digest", "digest",
             lambda r: set_path(r, "retained_reports.%s.sha256" % record_key, "1" * 64)),
            ("escape dotdot", "receipt-path-escape", "retained_reports.driver.path",
             lambda r: set_path(r, "retained_reports.driver.path", "../outside")),
            ("escape absolute", "receipt-path-escape", "retained_reports.driver.path",
             lambda r: set_path(r, "retained_reports.driver.path", "/etc/hosts")),
            ("escape other root", "receipt-path-escape", "retained_reports.driver.path",
             lambda r: set_path(r, "retained_reports.driver.path", "docs/verification.md")),
            ("escape root itself", "receipt-path-escape", "retained_reports.driver.path",
             lambda r: set_path(r, "retained_reports.driver.path", "build")),
        )
        for name, code, fragment, change in cases:
            with self.subTest(case=name):
                self.refused(code, fragment, receipt=self.mutated(change))

    def test_duplicate_key_and_malformed_json(self):
        raw = self.raw_of(self.receipt)
        twin = raw.replace(b'"status": "measured"',
                           b'"status": "measured",\n  "status": "measured"', 1)
        self.assertNotEqual(raw, twin)
        for name, bad in (("duplicate key", twin), ("truncated", raw[:40]),
                          ("non-finite", raw.replace(b'"total_elapsed_seconds": ',
                                                     b'"total_elapsed_seconds": NaN, "x": ', 1))):
            with self.subTest(case=name):
                self.refused("report-malformed", "", raw=bad)
        self.refused("receipt-malformed", "object", raw=b"[1]")

    def test_expect_sha256_pin(self):
        raw = self.raw_of(self.receipt)
        digest = measure.hashlib.sha256(raw).hexdigest()
        self.assertEqual(self.validate(raw=raw, expect=digest)["sha256"], digest)
        self.refused("receipt-digest-mismatch", "digest", raw=raw, expect="0" * 64)

    def test_retained_byte_changes_are_stale(self):
        path = self.run_dir / "records" / "core-pcm-pair0-a.json"
        original = path.read_bytes()
        self.validate(require_files=True)
        try:
            path.write_bytes(original[:-2] + b"X\n")
            self.assertEqual(len(path.read_bytes()), len(original))
            self.refused("stale-digest", "digest", require_files=True)
            path.write_bytes(original + b" ")
            self.refused("stale-digest", "digest", require_files=True)
        finally:
            path.write_bytes(original)
        self.validate(require_files=True)

    def test_absent_retained_file_depends_on_require_files(self):
        path = self.run_dir / "records" / "core-pcm-pair0-a.json"
        original = path.read_bytes()
        path.unlink()
        try:
            self.refused("retained-report-absent", "record:core-pcm-pair0-a", require_files=True)
            result = self.validate(require_files=False)
            self.assertEqual(result["absent"], ["record:core-pcm-pair0-a"])
        finally:
            path.write_bytes(original)
        self.assertEqual(self.validate(require_files=True)["absent"], [])

    def test_symlink_escape_is_refused_before_hashing(self):
        outside = tempfile.TemporaryDirectory()
        self.addCleanup(outside.cleanup)
        (Path(outside.name) / "payload").write_bytes(b"x")
        link = self.root / "build" / "link"
        link.symlink_to(outside.name)
        receipt = self.mutated(lambda r: set_path(r, "retained_reports.driver.path",
                                                  "build/link/payload"))
        self.refused("receipt-path-escape", "retained_reports.driver.path", receipt=receipt)

    def test_validate_subcommand_lines(self):
        path = self.run_dir / "measurement.json"
        path.write_bytes(self.raw_of(self.receipt))
        args = measure.build_parser().parse_args(
            ["validate", "--kind", "measurement", "--receipt",
             path.relative_to(self.root).as_posix(), "--require-files"])
        out = io.StringIO()
        with mock.patch.object(measure, "ROOT", self.root), contextlib.redirect_stdout(out):
            self.assertEqual(measure.validate_command(args), 0)
        digest = measure.hashlib.sha256(path.read_bytes()).hexdigest()
        self.assertEqual(
            out.getvalue(),
            "phase41-measure: validate ok path=private/phase41-measurement/evidence/run-0/"
            "measurement.json sha256=%s kind=measurement status=measured "
            "retained-reports-absent=0\n" % digest)
        args = measure.build_parser().parse_args(
            ["validate", "--kind", "other", "--receipt", "x.json"])
        with self.assertRaises(measure.MeasureError) as caught:
            measure.validate_command(args)
        self.assertEqual(caught.exception.code, "unknown-kind")
        with mock.patch.object(measure, "ROOT", self.root), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            code = measure.main(["validate", "--kind", "measurement", "--receipt",
                                 "build/absent.json"])
        self.assertEqual(code, 2)
        self.assertIn("phase41-measure: refused validate: report-malformed", err.getvalue())


class ValidateContentTests(ValidateCase):
    """A receipt must carry the evidence the docs say it carries (review CR-01).

    Every case runs the unmutated twin first, then applies exactly one mutation and asserts
    the exact code and that the detail names the mutated field."""

    def check_cases(self, cases: Any, require_files: bool = True) -> None:
        self.assertEqual(self.validate(require_files=require_files)["status"], "measured")
        for name, code, fragment, change in cases:
            with self.subTest(case=name):
                self.refused(code, fragment, receipt=self.mutated(change),
                             require_files=require_files)

    def test_image_digest_is_pinned_everywhere_it_appears(self):
        zeros = "0" * 64
        self.check_cases((
            ("workload image", "receipt-workload-mismatch", "workload.image_sha256",
             lambda r: set_path(r, "workload.image_sha256", zeros)),
            ("guest_work image", "receipt-workload-mismatch", "guest_work.image_sha256",
             lambda r: set_path(r, "guest_work.image_sha256", zeros)),
            ("fixture row", "receipt-workload-mismatch", "retained_reports.fixture.sha256",
             lambda r: set_path(r, "retained_reports.fixture.sha256", zeros)),
        ))

    def test_schedule_is_rederived_from_the_repository(self):
        wrong = "1" * 64
        self.check_cases((
            ("schedule", "receipt-workload-mismatch", "workload.schedule",
             lambda r: set_path(r, "workload.schedule", "0:0,1:8,2:0")),
            ("press_cycle", "receipt-workload-mismatch", "workload.press_cycle",
             lambda r: set_path(r, "workload.press_cycle", r["workload"]["press_cycle"] + 1)),
            ("release_cycle", "receipt-workload-mismatch", "workload.release_cycle",
             lambda r: set_path(r, "workload.release_cycle", 1)),
            ("last_epoch", "receipt-workload-mismatch", "workload.last_epoch",
             lambda r: set_path(r, "workload.last_epoch", 3)),
            ("deadline_cycle", "receipt-workload-mismatch", "workload.deadline_cycle",
             lambda r: set_path(r, "workload.deadline_cycle", 1)),
            ("oracle digest", "receipt-workload-mismatch", "schedule_source.%s" %
             measure.ORACLE_RELATIVE,
             lambda r: set_path(r, "workload.schedule_source", dict(
                 r["workload"]["schedule_source"], **{measure.ORACLE_RELATIVE: wrong}))),
            ("facts digest", "receipt-workload-mismatch", "schedule_source.%s" %
             measure.FACTS_RELATIVE,
             lambda r: set_path(r, "workload.schedule_source", dict(
                 r["workload"]["schedule_source"], **{measure.FACTS_RELATIVE: wrong}))),
            ("extra source", "receipt-workload-mismatch", "schedule_source.other",
             lambda r: r["workload"]["schedule_source"].__setitem__("other", wrong)),
            ("oracle row", "receipt-workload-mismatch", "retained_reports.oracle.sha256",
             lambda r: set_path(r, "retained_reports.oracle.sha256", wrong)),
            ("events digest", "receipt-workload-mismatch", "guest_work.events_sha256",
             lambda r: set_path(r, "guest_work.events_sha256", wrong)),
            ("epoch reached", "receipt-workload-mismatch", "guest_work.epoch_reached",
             lambda r: set_path(r, "guest_work.epoch_reached", 4)),
            ("crosscheck frame", "receipt-workload-mismatch",
             "workload.witness_crosscheck.frame_sha256",
             lambda r: set_path(r, "workload.witness_crosscheck.frame_sha256", wrong)),
            ("crosscheck events", "receipt-workload-mismatch",
             "workload.witness_crosscheck.events_sha256",
             lambda r: set_path(r, "workload.witness_crosscheck.events_sha256", wrong)),
        ))

    def test_series_and_variants_must_be_complete(self):
        self.check_cases((
            ("empty variants", "receipt-malformed", "variants",
             lambda r: set_path(r, "variants", {})),
            ("missing variant", "receipt-malformed", "variants keys",
             lambda r: drop_path(r, "variants.core-pcm/core")),
            ("empty samples", "receipt-malformed", "variants.core-pcm/core.",
             lambda r: set_path(r, "variants.core-pcm/core.samples", [])),
            ("series order", "receipt-malformed", "series.core-pcm.order",
             lambda r: set_path(r, "series.core-pcm.order", ["ba"])),
            ("sample ids", "receipt-malformed", "series.core-video-hash.sample_ids",
             lambda r: set_path(r, "series.core-video-hash.sample_ids", ["x"])),
            ("series key", "receipt-malformed", "series keys",
             lambda r: drop_path(r, "series.core-pcm")),
        ))

    def test_every_required_retained_row_must_be_present(self):
        cases = [("drop %s" % name, "receipt-malformed", "retained_reports lacks %s" % name,
                  lambda r, n=name: drop_path(r, "retained_reports." + n))
                 for name in measure.FIXED_ROWS + ("record:core-pcm-pair0-b",
                                                   "record:core-video-hash-pair0-a")]
        cases.append(("single row only", "receipt-malformed", "retained_reports lacks",
                      lambda r: set_path(r, "retained_reports", {
                          "oracle": r["retained_reports"]["oracle"]})))
        cases.append(("unknown row", "receipt-malformed", "unknown row extra",
                      lambda r: r["retained_reports"].__setitem__(
                          "extra", r["retained_reports"]["oracle"])))
        self.check_cases(cases)

    def test_unknown_keys_including_a_verdict_are_rejected(self):
        self.check_cases((
            ("verdict", "receipt-malformed", "unknown key verdict",
             lambda r: set_path(r, "verdict", "fast")),
            ("claim", "receipt-malformed", "unknown key claim",
             lambda r: set_path(r, "claim", True)),
            ("workload extra", "receipt-malformed", "unknown key workload.verdict",
             lambda r: set_path(r, "workload.verdict", "pass")),
            ("driver extra", "receipt-malformed", "unknown key driver.extra",
             lambda r: set_path(r, "driver.extra", 1)),
            ("guest_work extra", "receipt-malformed", "unknown key guest_work.extra",
             lambda r: set_path(r, "guest_work.extra", 1)),
        ))

    def test_stale_driver_binds_the_built_binary_not_only_the_script(self):
        self.assertEqual(self.validate(require_files=True)["status"], "measured")
        self.assertEqual(self.receipt["task_driver_sha256"], measure.script_sha256())
        built = self.root / self.receipt["driver"]["path"]
        original = built.read_bytes()
        try:
            built.write_bytes(original + b"# rebuilt\n")
            for require in (True, False):
                with self.subTest(require_files=require):
                    self.refused("stale-driver", "built driver binary", require_files=require)
        finally:
            built.write_bytes(original)
        self.assertEqual(self.validate(require_files=True)["status"], "measured")
        self.refused("stale-driver", "retained_reports.driver",
                     receipt=self.mutated(lambda r: set_path(r, "driver.sha256", "2" * 64)))
        self.refused("stale-driver", "retained_reports.driver",
                     receipt=self.mutated(lambda r: set_path(r, "retained_reports.driver.sha256",
                                                             "2" * 64)))

    def test_retained_records_must_back_the_receipt_numbers(self):
        self.assertEqual(self.validate(require_files=True)["status"], "measured")
        sample = "core-pcm-pair0-b"
        path = self.run_dir / "records" / (sample + ".json")
        original = path.read_bytes()

        def reseal(change: Any, patch: Optional[bytes] = None) -> Dict[str, Any]:
            data = patch if patch is not None else original
            path.write_bytes(data)
            row = "retained_reports.record:" + sample
            return self.mutated(lambda r: (
                set_path(r, row + ".sha256", measure.hashlib.sha256(data).hexdigest()),
                set_path(r, row + ".size", len(data)), change(r)))

        try:
            frame = original.replace(b'"frame_sha256": "' + b"f" * 64, b'"frame_sha256": "' +
                                     b"9" * 64)
            self.assertNotEqual(frame, original)
            self.refused("receipt-record-mismatch", "record:%s frame_sha256" % sample,
                         receipt=reseal(lambda r: None, frame), require_files=True)
            self.refused("receipt-record-mismatch", "record:%s elapsed_ns" % sample,
                         receipt=reseal(lambda r: r["variants"]["core-pcm/core-pcm"][
                             "elapsed_ns_values"].__setitem__(0, 1)), require_files=True)
            self.refused("receipt-record-mismatch", "record:%s" % sample,
                         receipt=reseal(lambda r: None, b"not json\n"), require_files=True)
        finally:
            path.write_bytes(original)
        self.assertEqual(self.validate(require_files=True)["status"], "measured")


class PartialValidationTests(ValidateCase):
    def run_validate(self, *extra: str) -> Any:
        path = self.run_dir / "measurement.json"
        path.write_bytes(self.raw_of(self.receipt))
        args = measure.build_parser().parse_args(
            ["validate", "--kind", "measurement", "--receipt",
             path.relative_to(self.root).as_posix()] + list(extra))
        out = io.StringIO()
        with mock.patch.object(measure, "ROOT", self.root), contextlib.redirect_stdout(out):
            code = measure.validate_command(args)
        return code, out.getvalue()

    def test_absent_reports_are_partial_with_a_distinct_exit_code(self):
        code, out = self.run_validate()
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("phase41-measure: validate ok "), out)
        (self.run_dir / "records" / "core-pcm-pair0-a.json").unlink()
        code, out = self.run_validate()
        self.assertEqual(code, measure.PARTIAL_EXIT)
        self.assertNotEqual(code, 0)
        self.assertNotEqual(code, 2)
        self.assertTrue(out.startswith("phase41-measure: validate partial "), out)
        self.assertNotIn("validate ok", out)
        self.assertIn("retained-reports-absent=1 absent=record:core-pcm-pair0-a", out)
        with self.assertRaises(measure.MeasureError) as caught:
            self.run_validate("--require-files")
        self.assertEqual(caught.exception.code, "retained-report-absent")


class CeilingTests(ValidateCase):
    def test_each_ceiling_violation_is_refused(self):
        self.validate(require_files=True)
        cases = [("ceiling.%s" % flag, "ceiling.%s" % flag, True) for flag in (
            "real_time_claim", "frontend_claim", "audio_claim", "adapter_claim",
            "hardware_claim", "hosted_claim")]
        cases += [
            ("ceiling.speed_verdict", "ceiling.speed_verdict", "faster"),
            ("ceiling.kind", "ceiling.kind", "benchmark"),
            ("ceiling.scope", "ceiling.scope", "any host"),
            ("guest_work.equal", "guest_work.equal", False),
            ("driver.override", "driver.override", True),
            ("workload.witness_crosscheck.performed", "witness_crosscheck.performed", False),
            ("workload.witness_crosscheck.equal", "witness_crosscheck.equal", False),
            ("error", "error", "boom"),
            ("host.build_type", "host.build_type", "Debug"),
        ]
        for path, fragment, value in cases:
            with self.subTest(path=path):
                receipt = self.mutated(lambda r, p=path, v=value: set_path(r, p, v))
                self.refused("receipt-ceiling-violated", fragment, receipt=receipt)

    def test_ceiling_shape_and_stops(self):
        extra = self.mutated(lambda r: set_path(r, "ceiling.more", True))
        self.refused("receipt-ceiling-violated", "ceiling.more", receipt=extra)
        gone = self.mutated(lambda r: drop_path(r, "ceiling.hosted_claim"))
        self.refused("receipt-ceiling-violated", "ceiling.hosted_claim", receipt=gone)
        stops = self.mutated(lambda r: set_path(r, "stops", [{"sample_id": "x"}]))
        self.refused("receipt-ceiling-violated", "stops", receipt=stops)

    def test_ceiling_is_the_writer_constant(self):
        self.assertEqual(self.receipt["ceiling"], measure.ceiling_object())
        self.assertIsNone(self.receipt["ceiling"]["speed_verdict"])


class FollowOnTests(ValidateCase):
    def entry(self, receipt: Dict[str, Any], group: str, item_id: str) -> Dict[str, Any]:
        return [i for i in receipt[group] if i["id"] == item_id][0]

    def test_all_four_followon_items_are_recorded_not_started(self):
        ids = ["reprofile-in-game", "hosted-runner-variance", "real-time-throughput",
               "capture-path-cost"]
        self.assertEqual([i["id"] for i in self.receipt["followon"]], ids)
        for item in self.receipt["followon"]:
            for key in ("title", "evidence", "promote_when", "defer_because"):
                self.assertTrue(item[key], key)
            self.assertIs(item["started"], False)
        self.assertEqual([i["id"] for i in self.receipt["not_measured"]],
                         ["retro-min", "retro-video-hash", "retro-audio"])

    def test_missing_items_are_malformed(self):
        self.validate()
        for group, ids in (("followon", measure.FOLLOW_ON_IDS),
                           ("not_measured", measure.NOT_MEASURED_IDS)):
            for item_id in ids:
                with self.subTest(group=group, item=item_id):
                    receipt = self.mutated(lambda r, g=group, i=item_id: r.__setitem__(
                        g, [x for x in r[g] if x["id"] != i]))
                    self.refused("receipt-malformed", item_id, receipt=receipt)

    def test_started_item_violates_the_ceiling(self):
        for item_id in measure.FOLLOW_ON_IDS:
            with self.subTest(item=item_id):
                receipt = self.mutated(
                    lambda r, i=item_id: self.entry(r, "followon", i).__setitem__("started", True))
                self.refused("receipt-ceiling-violated", item_id, receipt=receipt)
        mistyped = self.mutated(
            lambda r: self.entry(r, "followon", "capture-path-cost").__setitem__("started", "no"))
        self.refused("receipt-malformed", "started", receipt=mistyped)
        blank = self.mutated(
            lambda r: drop_path(self.entry(r, "followon", "capture-path-cost"), "promote_when"))
        self.refused("receipt-malformed", "promote_when", receipt=blank)


class ReceiptShapeTests(ValidateCase):
    def test_writer_output_validates_after_patching_the_override_field_only(self):
        written = json.loads((self.run_dir / "measurement.json").read_text())
        self.assertIs(written["driver"]["override"], True)
        self.assertIs(written["workload"]["witness_crosscheck"]["performed"], True)
        self.assertIs(written["workload"]["witness_crosscheck"]["equal"], True)
        with self.assertRaises(measure.MeasureError) as caught:
            self.validate(receipt=written)
        self.assertEqual(caught.exception.code, "receipt-ceiling-violated")
        self.assertEqual(self.validate(require_files=True)["status"], "measured")

    def test_every_path_value_is_repository_relative(self):
        paths = [self.receipt["driver"]["path"]]
        paths += list(self.receipt["workload"]["schedule_source"])
        paths += [e["path"] for e in self.receipt["retained_reports"].values()]
        self.assertGreater(len(paths), 6)
        for text in paths:
            with self.subTest(path=text):
                self.assertFalse(text.startswith(("/", "~")), text)
                self.assertIsNone(re.match(r"^[A-Za-z]:", text), text)
                self.assertNotIn("\\", text)
                self.assertNotIn("..", text.split("/"))
                self.assertNotIn(str(self.root), text)
                self.assertIsNone(re.search(r"/Users/|/home/", text))
        dumped = json.dumps(self.receipt)
        self.assertNotIn(str(self.root), dumped)

    def test_success_line_receipt_is_relative(self):
        line = self.out.strip()
        match = re.match(r"^phase41-measure: measured receipt=(\S+) ", line)
        self.assertIsNotNone(match, line)
        self.assertEqual(match.group(1),
                         "private/phase41-measurement/evidence/run-0/measurement.json")

    def test_receipt_has_every_vocabulary_key(self):
        keys = {"schema", "status", "created_utc", "ceiling", "workload", "host", "driver",
                "task_driver_sha256", "series", "variants", "paired_deltas", "guest_work",
                "separation", "stops", "stops_statement", "not_measured", "followon",
                "retained_reports", "error", "total_elapsed_seconds"}
        self.assertEqual(set(self.receipt), keys)
        self.assertEqual(self.receipt["stops"], [])
        self.assertEqual(self.receipt["stops_statement"], measure.STOPS_EMPTY_STATEMENT)
        self.assertEqual(self.receipt["task_driver_sha256"], measure.script_sha256())


TEST_NAME = "gates.phase41.measure.unit"
INVENTORY_ROW = TEST_NAME + " gate,unit"
ROW_BEFORE = "gates.phase37.receipts.unit gate,unit"
ROW_AFTER = "gates.python.nc.broken_arm control,gate"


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
    if [row for row in rows if row.startswith("gates.phase41.")] != [INVENTORY_ROW]:
        return "other-phase41-row"
    return None


def check_registration(text: str) -> Optional[str]:
    """Return the first reason the cmake registration text is wrong, or None."""
    names = re.findall(r"gates\.phase41\.[A-Za-z0-9_.${}-]+", text)
    if names != [TEST_NAME] * len(names) or len(names) != 2:
        return "name-count"
    block = re.search(r"gbl_add_test\(\s*NAME " + re.escape(TEST_NAME) + r"\s+(.*?)\)\n", text, re.S)
    if block is None:
        return "not-registered"
    body = " ".join(block.group(1).split())
    for part in ("LABELS gate unit", "-B -m unittest -v test_phase41_measure",
                 'WORKING_DIRECTORY "${CMAKE_SOURCE_DIR}/tests/gates"'):
        if part not in body:
            return "missing-" + part.split()[0].lower()
    if "set_tests_properties(%s PROPERTIES TIMEOUT 60)" % TEST_NAME not in text:
        return "timeout"
    return None


class RegistrationTests(unittest.TestCase):
    def inventory(self) -> str:
        return (REPO / "tests" / "inventory" / "ci.txt").read_text()

    def registration(self) -> str:
        return (REPO / "tests" / "ci_gates.cmake").read_text()

    def test_repository_files_pass_the_checks(self):
        self.assertIsNone(check_inventory(self.inventory()))
        self.assertIsNone(check_registration(self.registration()))

    def test_inventory_mutations_are_refused(self):
        text = self.inventory()
        row = INVENTORY_ROW + "\n"
        rows = text.splitlines(keepends=True)
        swapped = list(rows)
        at = swapped.index(row)
        swapped[at - 1], swapped[at] = swapped[at], swapped[at - 1]
        extra = text.replace(row, row + "gates.phase41.other.unit gate,unit\n")
        cases = (("missing", text.replace(row, ""), "row-count"),
                 ("duplicated", text.replace(row, row + row), "row-count"),
                 ("out of order", "".join(swapped), "row-position"),
                 ("moved to the end", text.replace(row, "") + row, "row-position"),
                 ("another phase41 row", extra, "row-position"))
        for name, mutated, reason in cases:
            with self.subTest(case=name):
                self.assertEqual(check_inventory(mutated), reason)
        keys = [r.encode("utf-8") for r in text.splitlines()]
        self.assertEqual(keys, sorted(keys))

    def test_registration_mutations_are_refused(self):
        text = self.registration()
        cases = (
            ("not registered", text.replace("NAME " + TEST_NAME, "NAME gates.phase41.renamed"),
             "name-count"),
            ("wrong module", text.replace("-m unittest -v test_phase41_measure",
                                          "-m unittest -v test_phase37_arm"),
             "missing--b"),
            ("wrong labels", text.replace("NAME %s\n    LABELS gate unit" % TEST_NAME,
                                          "NAME %s\n    LABELS gate" % TEST_NAME),
             "missing-labels"),
            ("timeout", text.replace("set_tests_properties(%s PROPERTIES TIMEOUT 60)" % TEST_NAME,
                                     "set_tests_properties(%s PROPERTIES TIMEOUT 600)" % TEST_NAME),
             "timeout"),
            ("second test", text + "\ngbl_add_test(NAME gates.phase41.speed.unit)\n", "name-count"),
        )
        for name, mutated, reason in cases:
            with self.subTest(case=name):
                self.assertTrue(mutated != text)
                self.assertEqual(check_registration(mutated), reason)

    def test_no_threshold_or_measurement_test_is_registered(self):
        text = self.registration()
        self.assertEqual(len(re.findall(r"phase41", text)), 3)
        for path in (REPO / "tests").rglob("*.cmake"):
            if path.name == "ci_gates.cmake":
                continue
            self.assertNotIn("phase41", path.read_text(), path.name)

    def test_diagnostics_defines_one_driver_and_registers_no_test_for_it(self):
        text = (REPO / "tests" / "diagnostics.cmake").read_text()
        self.assertEqual(text.count("add_executable(rkanoid_measure"), 1)
        for line in text.splitlines():
            if "add_test" in line or "gbl_add_test" in line:
                self.assertNotIn("rkanoid_measure", line)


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
