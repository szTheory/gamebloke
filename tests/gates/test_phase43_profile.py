"""Hermetic tests for the Phase 43 in-game profile harness.

No private/ evidence, build, real sample(1), dwarfdump, ps or driver is needed. Every host
tool path is replaced for the whole module by a path that does not exist, so a missed patch
fails closed instead of running a real tool. Synthetic report text builds any home-like path
from concatenated fragments, so this file carries no home-directory literal.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import datetime
import hashlib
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
from typing import Any, Dict, List, Optional, Tuple
from unittest import mock

import phase41_measure as measure
import phase43_profile as profile
import planning_guard

GATES = Path(__file__).resolve().parent
REPO = GATES.parents[1]
MISSING_TOOL = "/" + "nonexistent" + "/phase43-test-tool"
# A home-like absolute path assembled from fragments (research Pitfall 5).
HOME_LIKE = "/".join(["", "Us" + "ers", "someone", "work", "rkanoid_measure"])
DRIVER_UUID = "93E73534-2517-380A-B489-1A45AB84DC9E"
LIBC_UUID = "11111111-2222-3333-4444-555555555555"
PS_FORMAT = "%a %b %d %H:%M:%S %Y"

_PATCHES: List[Any] = []


def setUpModule() -> None:
    for name in ("SAMPLE_TOOL", "DWARFDUMP_TOOL", "PS_TOOL"):
        patch = mock.patch.object(profile, name, MISSING_TOOL)
        patch.start()
        _PATCHES.append(patch)


def tearDownModule() -> None:
    while _PATCHES:
        _PATCHES.pop().stop()


# ---- synthetic sample(1) report -------------------------------------------------------


def node(count: int, symbol: str, image: Optional[str], *children: Any) -> Tuple[Any, ...]:
    return (count, symbol, image, list(children))


def thread(count: int, *children: Any, tid: int = 1) -> Tuple[Any, ...]:
    return (count, "Thread_%d" % (1000 + tid), None, list(children))


def standard_tree() -> Tuple[Any, ...]:
    """One thread of 100 samples: gbl_a 20, memmove 40 under gbl_a, gbl_b 10, bzero 30."""
    return thread(100, node(
        100, "start", "dyld", node(
            100, "main", "rkanoid_measure",
            node(60, "gbl_a", "rkanoid_measure",
                 node(40, "_platform_memmove", "libsystem_platform.dylib")),
            node(40, "gbl_b", "rkanoid_measure",
                 node(30, "__bzero", "libsystem_platform.dylib")))))


def local_start() -> datetime.datetime:
    return datetime.datetime.now().astimezone().replace(microsecond=0)


def launch_text(moment: datetime.datetime) -> str:
    return "%s.%03d %s" % (moment.strftime("%Y-%m-%d %H:%M:%S"),
                           moment.microsecond // 1000, moment.strftime("%z"))


def rows(tree: Tuple[Any, ...], level: int, out: List[str]) -> None:
    count, symbol, image, children = tree
    if level == 0:
        out.append("    %d %s   DispatchQueue_1: com.apple.main-thread  (serial)"
                   % (count, symbol))
    else:
        out.append("%s+ %d %s  (in %s) + 12" % (" " * (2 + 2 * level), count, symbol, image))
    for child in children:
        rows(child, level + 1, out)


def render_report(threads: List[Tuple[Any, ...]], *, pid: Any = 4242,
                  identifier: str = "rkanoid_measure", code_type: str = "ARM64",
                  platform_name: str = "macOS", launch: str = "2026-12-05 21:09:09.777 -0500",
                  uuid: str = DRIVER_UUID, with_graph: bool = True) -> str:
    graph: List[str] = []
    for item in threads:
        rows(item, 0, graph)
    lines = [
        "Analysis of sampling rkanoid_measure (pid %s) every 1 millisecond" % pid,
        "Process:         rkanoid_measure [%s]" % pid,
        "Path:            " + HOME_LIKE,
        "Identifier:      " + identifier,
        "Code Type:       " + code_type,
        "Platform:        " + platform_name,
        "Launch Time:     " + launch,
        "",
    ]
    if with_graph:
        lines.append("Call graph:")
        lines.extend(graph)
    lines += [
        "",
        "Total number in stack (recursive counted multiple, when >=5):",
        "",
        "Sort by top of stack, same collapsed (when >= 5):",
        "        _platform_memmove  (in libsystem_platform.dylib)        40",
        "",
        "Binary Images:",
        "   0x102204000 - 0x10222330f +rkanoid_measure (0) <%s> %s" % (uuid, HOME_LIKE),
        "   0x1a0000000 - 0x1a0001fff  libsystem_platform.dylib (1.0) <%s> %s" % (
            LIBC_UUID, "/".join(["", "usr", "lib", "system", "libsystem_platform.dylib"])),
        "",
    ]
    return "\n".join(lines)


def refuses(case: unittest.TestCase, code: str, call: Any, *args: Any) -> Any:
    with case.assertRaises(measure.MeasureError) as caught:
        call(*args)
    case.assertEqual(caught.exception.code, code, caught.exception.detail)
    return caught.exception


# ---- parser -----------------------------------------------------------------------------


class ParserTests(unittest.TestCase):
    def test_host_tool_paths_are_replaced_for_the_whole_module(self):
        for name in ("SAMPLE_TOOL", "DWARFDUMP_TOOL", "PS_TOOL"):
            self.assertEqual(getattr(profile, name), MISSING_TOOL)
        self.assertFalse(Path(MISSING_TOOL).exists())
        refuses(self, "uuid-mismatch", profile.mach_uuid, Path("anything"))
        refuses(self, "pid-identity-mismatch", profile.process_identity, 1)

    def test_well_formed_report_yields_conserved_exclusive_counts(self):
        parsed = profile.parse_sample_report(render_report([standard_tree()]))
        exclusive = parsed["exclusive"]
        self.assertEqual(exclusive[("_platform_memmove", "libsystem_platform.dylib")], 40)
        self.assertEqual(exclusive[("__bzero", "libsystem_platform.dylib")], 30)
        self.assertEqual(exclusive[("gbl_a", "rkanoid_measure")], 20)
        self.assertEqual(exclusive[("gbl_b", "rkanoid_measure")], 10)
        self.assertEqual(sum(exclusive.values()), 100)
        self.assertEqual(parsed["total_samples"], 100)
        self.assertEqual(parsed["thread_count"], 1)
        self.assertEqual(parsed["unresolved_samples"], 0)
        self.assertEqual(parsed["main_image"], ("rkanoid_measure", DRIVER_UUID))
        self.assertEqual(parsed["header"]["Process"], "rkanoid_measure [4242]")
        table = profile.leaf_table(parsed)
        self.assertEqual(table[0], ("_platform_memmove", "libsystem_platform.dylib", 40))

    def test_two_threads_merge_by_summing_per_symbol_and_image(self):
        second = thread(50, node(50, "start", "dyld", node(
            50, "main", "rkanoid_measure", node(
                50, "gbl_a", "rkanoid_measure",
                node(30, "_platform_memmove", "libsystem_platform.dylib")))), tid=2)
        parsed = profile.parse_sample_report(render_report([standard_tree(), second]))
        self.assertEqual(parsed["thread_count"], 2)
        self.assertEqual(parsed["total_samples"], 150)
        exclusive = parsed["exclusive"]
        self.assertEqual(exclusive[("_platform_memmove", "libsystem_platform.dylib")], 70)
        self.assertEqual(exclusive[("gbl_a", "rkanoid_measure")], 40)
        self.assertEqual(sum(exclusive.values()), 150)

    def indented(self, needle: str, extra: int) -> str:
        text = render_report([standard_tree()])
        out = []
        changed = 0
        for line in text.splitlines():
            if needle in line and "(in " in line and "+ " in line and "Binary" not in line \
                    and "0x" not in line:
                line = " " * extra + line
                changed += 1
            out.append(line)
        self.assertEqual(changed, 1)
        return "\n".join(out)

    def test_indentation_off_by_one_column_fails_closed(self):
        refuses(self, "malformed-sample-report", profile.parse_sample_report,
                self.indented("_platform_memmove", 1))

    def test_indentation_off_by_three_columns_fails_closed(self):
        refuses(self, "malformed-sample-report", profile.parse_sample_report,
                self.indented("_platform_memmove", 3))

    def test_indentation_that_skips_a_nesting_level_fails_closed(self):
        error = refuses(self, "malformed-sample-report", profile.parse_sample_report,
                        self.indented("_platform_memmove", 2))
        self.assertIn("skipped", error.detail)

    def test_child_sum_above_parent_fails_closed(self):
        tree = thread(100, node(100, "start", "dyld", node(
            100, "main", "rkanoid_measure",
            node(30, "gbl_a", "rkanoid_measure",
                 node(40, "_platform_memmove", "libsystem_platform.dylib")),
            node(40, "gbl_b", "rkanoid_measure"))))
        refuses(self, "malformed-sample-counts", profile.parse_sample_report,
                render_report([tree]))

    def test_exclusive_counts_always_equal_the_thread_total(self):
        # The conservation check holds by construction for any parsed tree whose rows keep
        # their parents; assert the property on a deep unbalanced tree rather than a mutation.
        tree = thread(90, node(90, "start", "dyld", node(
            70, "main", "rkanoid_measure",
            node(33, "gbl_a", "rkanoid_measure", node(5, "_platform_memmove",
                                                       "libsystem_platform.dylib")),
            node(2, "gbl_b", "rkanoid_measure")), node(20, "init", "dyld")))
        parsed = profile.parse_sample_report(render_report([tree]))
        self.assertEqual(sum(parsed["exclusive"].values()), parsed["total_samples"])
        self.assertEqual(parsed["total_samples"], 90)

    def test_missing_call_graph_fails_closed(self):
        refuses(self, "malformed-sample-report", profile.parse_sample_report,
                render_report([standard_tree()], with_graph=False))

    def test_non_integral_count_fails_closed(self):
        for bad in ("4x0", "4.5", "-3"):
            text = render_report([standard_tree()]).replace(" 30 __bzero", " %s __bzero" % bad)
            self.assertIn(bad, text)
            refuses(self, "malformed-sample-report", profile.parse_sample_report, text)

    def test_top_level_row_that_is_not_a_thread_fails_closed(self):
        text = render_report([standard_tree()]).replace("Thread_1001", "Worker_1001")
        refuses(self, "malformed-sample-report", profile.parse_sample_report, text)

    def test_unresolved_samples_at_least_the_leader_fail_closed(self):
        def tree(unresolved: int, memmove: int) -> Tuple[Any, ...]:
            return thread(100, node(100, "start", "dyld", node(
                100, "main", "rkanoid_measure", node(
                    100, "gbl_a", "rkanoid_measure",
                    node(unresolved, "<deduplicated_symbol>", "rkanoid_measure"),
                    node(memmove, "_platform_memmove", "libsystem_platform.dylib")))))
        refuses(self, "unresolved-symbols", profile.parse_sample_report,
                render_report([tree(50, 30)]))
        refuses(self, "unresolved-symbols", profile.parse_sample_report,
                render_report([tree(40, 40)]))
        parsed = profile.parse_sample_report(render_report([tree(10, 40)]))
        self.assertEqual(parsed["unresolved_samples"], 10)

    def test_external_leaf_reports_its_nearest_driver_image_caller(self):
        parsed = profile.parse_sample_report(render_report([standard_tree()]))
        key = ("_platform_memmove", "libsystem_platform.dylib")
        self.assertEqual(parsed["callers"][key], {"gbl_a": 40})
        self.assertEqual(parsed["callers"][("__bzero", "libsystem_platform.dylib")],
                         {"gbl_b": 30})

    def test_nearest_caller_is_the_innermost_driver_function(self):
        tree = thread(100, node(100, "start", "dyld", node(
            100, "main", "rkanoid_measure", node(
                100, "gbl_a", "rkanoid_measure", node(
                    100, "gbl_c", "rkanoid_measure",
                    node(60, "_platform_memmove", "libsystem_platform.dylib"))))))
        parsed = profile.parse_sample_report(render_report([tree]))
        self.assertEqual(parsed["callers"][("_platform_memmove", "libsystem_platform.dylib")],
                         {"gbl_c": 60})

    def test_external_leaf_with_no_driver_ancestor_reports_no_caller(self):
        tree = thread(100, node(100, "start", "dyld",
                                node(100, "malloc", "libsystem_malloc.dylib")))
        parsed = profile.parse_sample_report(render_report([tree]))
        self.assertEqual(parsed["callers"][("malloc", "libsystem_malloc.dylib")],
                         {"<none>": 100})

    def test_parsed_result_carries_no_path_value(self):
        parsed = profile.parse_sample_report(render_report([standard_tree()]))
        strings: List[str] = []

        def collect(value: Any) -> None:
            if isinstance(value, str):
                strings.append(value)
            elif isinstance(value, dict):
                for key, item in value.items():
                    collect(key)
                    collect(item)
            elif isinstance(value, (list, tuple)):
                for item in value:
                    collect(item)
        collect(parsed)
        self.assertTrue(strings)
        for text in strings:
            self.assertNotIn("/", text)
        self.assertNotIn("Path", parsed["header"])
        self.assertNotIn("someone", repr(parsed))

    def test_test_source_builds_the_home_like_path_from_fragments(self):
        source = Path(__file__).read_text(encoding="utf-8")
        needle = "/" + "Us" + "ers/"
        self.assertNotIn(needle, source)
        self.assertNotIn("/" + "home" + "/", source)
        self.assertTrue(HOME_LIKE.startswith(needle))


# ---- identity binding --------------------------------------------------------------------


class BindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sched = measure.derive_schedule(REPO)

    def setUp(self) -> None:
        self.start = local_start()
        self.ps_text = self.start.strftime(PS_FORMAT)
        self.argv = ["driver", "--rom", "image", "--label", "capture-01"]

    def bind(self, driver_uuid: str = DRIVER_UUID, offset: float = 0.4,
             command: Optional[str] = None, record: Optional[Dict[str, Any]] = None,
             pid: int = 4242, **report: Any) -> Dict[str, Any]:
        moment = self.start + datetime.timedelta(seconds=offset)
        report.setdefault("pid", 4242)
        report.setdefault("launch", launch_text(moment))
        text = render_report([standard_tree()], **report)
        events = measure.events_digest(self.sched["events"])
        capture = {"parsed": profile.parse_sample_report(text), "pid": pid, "argv": self.argv,
                   "record": record or {"image_sha256": measure.FIXTURE_SHA256,
                                        "events_sha256": events}}
        identity = (command if command is not None else " ".join(self.argv), self.ps_text)
        profile.bind_capture(self.sched, capture, identity, driver_uuid)
        return capture

    def test_matching_report_binds_and_records_the_start_identity(self):
        capture = self.bind()
        self.assertEqual(capture["start_identity"], self.ps_text)

    def test_launch_time_one_second_from_the_ps_start_is_accepted(self):
        self.bind(offset=1.0)
        self.bind(offset=-1.0)

    def test_wrong_pid_in_the_process_line_is_refused(self):
        refuses(self, "sample-identity-mismatch", lambda: self.bind(pid=4243))
        refuses(self, "sample-identity-mismatch", lambda: self.bind(pid=7))

    def test_wrong_identifier_is_refused(self):
        refuses(self, "sample-identity-mismatch",
                lambda: self.bind(identifier="other_binary"))

    def test_wrong_code_type_is_refused(self):
        refuses(self, "sample-identity-mismatch", lambda: self.bind(code_type="X86-64"))

    def test_wrong_platform_is_refused(self):
        refuses(self, "sample-identity-mismatch", lambda: self.bind(platform_name="iOS"))

    def test_launch_time_two_seconds_from_the_ps_start_is_refused(self):
        refuses(self, "sample-identity-mismatch", lambda: self.bind(offset=2.0))
        refuses(self, "sample-identity-mismatch", lambda: self.bind(offset=-2.0))

    def test_unreadable_launch_time_is_refused(self):
        refuses(self, "sample-identity-mismatch", lambda: self.bind(launch="yesterday"))

    def test_uuid_that_differs_from_the_retained_driver_is_refused(self):
        other = "00000000-0000-0000-0000-000000000000"
        refuses(self, "uuid-mismatch", lambda: self.bind(driver_uuid=other))
        refuses(self, "uuid-mismatch", lambda: self.bind(uuid=other))

    def test_uuid_case_is_not_significant(self):
        self.bind(uuid=DRIVER_UUID.lower())

    def test_pid_command_text_that_differs_from_the_argv_is_refused(self):
        refuses(self, "pid-identity-mismatch",
                lambda: self.bind(command=" ".join(self.argv) + " --extra"))

    def test_driver_record_identity_must_equal_the_pins(self):
        events = measure.events_digest(self.sched["events"])
        refuses(self, "guest-output-mismatch", lambda: self.bind(
            record={"image_sha256": "0" * 64, "events_sha256": events}))
        refuses(self, "guest-output-mismatch", lambda: self.bind(
            record={"image_sha256": measure.FIXTURE_SHA256, "events_sha256": "1" * 64}))



# ---- capture orchestration with a stub driver and a stub sampler ----------------------------

FIXTURE_BYTES = b"synthetic stub fixture"
MUTATE_ENV = "PHASE43_STUB_MUTATION"
REPORT_ENV = "PHASE43_STUB_REPORT"
SAMPLER_MODE_ENV = "PHASE43_STUB_SAMPLER"
STUB_DRIVER_RELATIVE = "build/stub/rkanoid_measure"
STUB_SAMPLER_RELATIVE = "build/stub/sample"
REAL_SHA_FILE = profile.sha_file

DRIVER_STUB = r"""
import hashlib, json, os, sys, time


def events_digest(events):
    text = "".join(" ".join(item.split(":")) + "\n" for item in events.split(","))
    return hashlib.sha256(text.encode("ascii")).hexdigest()


def option(argv, name):
    return argv[argv.index(name) + 1]


table = {}
path = os.environ.get("%(env)s")
if path:
    with open(path) as handle:
        table = json.load(handle)
argv = sys.argv
label = option(argv, "--label")
change = table.get(label, {})
if "__sleep" in change:
    time.sleep(change["__sleep"])
if "__exit" in change:
    sys.stderr.write("rkanoid-measure: run-failed\n")
    sys.exit(change["__exit"])
if "__garbage" in change:
    sys.stdout.write("not json\n")
    sys.exit(0)
variant = option(argv, "--variant")
last_epoch = int(option(argv, "--last-epoch"))
deadline = last_epoch * 280896 + 197384
record = {
    "schema": "gamebloke.rkanoid-measure-run/1", "label": label, "variant": variant,
    "image_sha256": option(argv, "--image-sha256"),
    "events_sha256": events_digest(option(argv, "--events")),
    "last_epoch": last_epoch, "epoch_reached": last_epoch, "deadline_cycle": deadline,
    "stop": "window-complete", "final_cycles": deadline + 3, "retired_instructions": 300001,
    "frame_sha256": "f" * 64, "ram_sha256": "a" * 64,
    "cpu_stopped": 0, "cpu_stop_reason": 0, "last_termination": 1, "last_reason": 2,
    "run_status": 0, "capture_status": 0,
    "clock": "CLOCK_MONOTONIC", "start_ns": 5000, "end_ns": 7000, "elapsed_ns": 2000,
    "pcm_bytes": 0, "pcm_sha256": None, "video_hashes": 0,
}
record.update({k: v for k, v in change.items() if not k.startswith("__")})
sys.stdout.write(json.dumps(record) + "\n")
""" % {"env": MUTATE_ENV}

SAMPLER_STUB = r"""
import os, sys

argv = sys.argv
if os.environ.get("%(mode)s") == "fail":
    sys.exit(7)
report = argv[argv.index("-file") + 1]
with open(os.environ["%(report)s"]) as handle:
    template = handle.read()
with open(report, "w") as handle:
    handle.write(template.replace("@PID@", argv[1]))
""" % {"mode": SAMPLER_MODE_ENV, "report": REPORT_ENV}


class StubRoot:
    """A temp repository root with copied schedule sources, a stub driver and a stub sampler.

    Every host tool is replaced: ps and dwarfdump by in-process fakes, the sampler by a fake
    run_sampler (or, once, by the stub sampler script through run_bounded), and the pinned
    fixture digest by a wrapper that maps the stub fixture bytes to the pin."""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        (self.root / "tests/gates").mkdir(parents=True)
        (self.root / "tests/witness").mkdir(parents=True)
        shutil.copy2(REPO / measure.ORACLE_RELATIVE, self.root / measure.ORACLE_RELATIVE)
        shutil.copy2(REPO / measure.FACTS_RELATIVE, self.root / measure.FACTS_RELATIVE)
        self.fixture = self.root / measure.FIXTURE_RELATIVE
        self.fixture.parent.mkdir(parents=True)
        self.fixture.write_bytes(FIXTURE_BYTES)
        stub_dir = self.root / "build" / "stub"
        stub_dir.mkdir(parents=True)
        self.driver = self.root / STUB_DRIVER_RELATIVE
        self.driver.write_text("#!%s\n%s" % (sys.executable, DRIVER_STUB))
        self.driver.chmod(0o755)
        self.sampler = self.root / STUB_SAMPLER_RELATIVE
        self.sampler.write_text("#!%s\n%s" % (sys.executable, SAMPLER_STUB))
        self.sampler.chmod(0o755)
        self.table = self.root / "mutation.json"
        self.template = self.root / "report-template.txt"
        self.start = local_start()
        self.ps_text = self.start.strftime(PS_FORMAT)
        self.template.write_text(render_report(
            [standard_tree()], pid="@PID@",
            launch=launch_text(self.start + datetime.timedelta(seconds=0.4))))
        self.mutation: Dict[str, Any] = {}
        self.last_argv: List[str] = []
        self.children: List[Any] = []
        self.sampler_calls = 0
        self.driver_uuid = DRIVER_UUID

    def close(self) -> None:
        self.tmp.cleanup()

    # fakes -------------------------------------------------------------------------------

    def wrapped_sha(self, path: Any) -> str:
        target = Path(path)
        if target.resolve() == self.fixture.resolve() and \
                target.read_bytes() == FIXTURE_BYTES:
            return measure.FIXTURE_SHA256
        return REAL_SHA_FILE(path)

    def fake_identity(self, pid: int) -> Tuple[str, str]:
        return " ".join(self.last_argv), self.ps_text

    def fake_uuid(self, path: Path) -> str:
        return self.driver_uuid

    def fake_sampler(self, argv: Any, timeout: float) -> int:
        self.sampler_calls += 1
        argv = list(argv)
        report = Path(argv[argv.index("-file") + 1])
        change = self.mutation.get(report.name.split(".")[0], {})
        if "__sampler_rc" in change:
            return int(change["__sampler_rc"])
        if "__append_driver" in change:
            with open(self.last_argv[0], "a") as handle:
                handle.write("\n# changed during the run\n")
        if "__no_report" in change:
            return 0
        if "__empty_report" in change:
            report.write_text("")
            return 0
        report.write_text(self.template.read_text().replace("@PID@", argv[1]))
        return 0

    @contextlib.contextmanager
    def patched(self, mutation: Optional[Dict[str, Any]] = None, real_sampler: bool = False,
                sampler_fails: bool = False) -> Any:
        self.mutation = mutation if mutation is not None else {}
        self.table.write_text(json.dumps(self.mutation))
        real_spawn = profile.spawn_driver

        def spawn(argv: Any, root: Path) -> Any:
            self.last_argv = list(argv)
            child = real_spawn(argv, root)
            self.children.append(child)
            return child

        env = {MUTATE_ENV: str(self.table), REPORT_ENV: str(self.template)}
        if sampler_fails:
            env[SAMPLER_MODE_ENV] = "fail"
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(measure, "ROOT", self.root))
            stack.enter_context(mock.patch.object(profile, "sha_file", self.wrapped_sha))
            stack.enter_context(mock.patch.object(measure, "sha_file", self.wrapped_sha))
            stack.enter_context(mock.patch.object(profile, "process_identity",
                                                  self.fake_identity))
            stack.enter_context(mock.patch.object(profile, "mach_uuid", self.fake_uuid))
            stack.enter_context(mock.patch.object(profile, "spawn_driver", spawn))
            stack.enter_context(mock.patch.object(profile, "SAMPLER_SLACK_SECONDS", 5.0))
            stack.enter_context(mock.patch.dict(os.environ, env))
            if real_sampler:
                stack.enter_context(mock.patch.object(profile, "SAMPLE_TOOL",
                                                      str(self.sampler)))
            else:
                stack.enter_context(mock.patch.object(profile, "run_sampler",
                                                      self.fake_sampler))
            yield

    def run_main(self, mutation: Optional[Dict[str, Any]] = None, *, captures: int = 2,
                 last_epoch: int = 190, timeout: float = 60.0, driver: Optional[str] = None,
                 real_sampler: bool = False, sampler_fails: bool = False,
                 extra_patches: Optional[List[Any]] = None) -> "Outcome":
        argv = ["capture", "--driver", driver or STUB_DRIVER_RELATIVE,
                "--captures", str(captures), "--last-epoch", str(last_epoch),
                "--timeout", str(timeout)]
        out, err = io.StringIO(), io.StringIO()
        with self.patched(mutation, real_sampler, sampler_fails), \
                contextlib.ExitStack() as stack, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            for patch in extra_patches or []:
                stack.enter_context(patch)
            code = profile.main(argv)
        return Outcome(code, out.getvalue(), err.getvalue(), self.receipts())

    def run_dirs(self) -> List[Path]:
        base = self.root / profile.DEFAULT_EVIDENCE_ROOT
        return sorted(base.glob("run-*")) if base.is_dir() else []

    def receipts(self) -> List[Path]:
        return [run / profile.RECEIPT_NAME for run in self.run_dirs()
                if (run / profile.RECEIPT_NAME).exists()]


class Outcome:
    def __init__(self, code: int, out: str, err: str, receipts: List[Path]):
        self.code, self.out, self.err, self.receipts = code, out, err, receipts


class StubCase(unittest.TestCase):
    def setUp(self) -> None:
        self.stub = StubRoot()
        self.addCleanup(self.stub.close)

    def assertRefused(self, outcome: "Outcome", code: str) -> None:
        self.assertEqual(outcome.code, 2, outcome.err)
        self.assertIn(code, outcome.err)
        self.assertNotIn("Traceback", outcome.err)
        self.assertEqual(outcome.receipts, [], "a refused capture must not leave a receipt")


class CaptureControlTests(StubCase):
    def test_clean_two_capture_run_writes_a_private_repository_relative_receipt(self):
        outcome = self.stub.run_main()
        self.assertEqual(outcome.code, 0, outcome.err)
        self.assertEqual(len(outcome.receipts), 1)
        receipt_path = outcome.receipts[0]
        self.assertEqual(stat.S_IMODE(receipt_path.stat().st_mode), 0o600)
        self.assertIn("phase43-profile: capture 1 label=capture-01", outcome.out)
        self.assertIn("phase43-profile: capture 2 label=capture-02", outcome.out)
        self.assertIn("phase43-profile: leaf 1 count=40 total=100 symbol=_platform_memmove",
                      outcome.out)
        self.assertIn("phase43-profile: capture ok receipt=private/", outcome.out)
        text = receipt_path.read_text()
        self.assertNotIn(str(self.stub.root), text)
        self.assertNotIn(str(self.stub.root), outcome.out)
        receipt = json.loads(text)
        self.assertEqual(receipt["schema"], profile.SCHEMA)
        self.assertEqual(receipt["capture_count"], 2)
        self.assertEqual([c["label"] for c in receipt["captures"]],
                         ["capture-01", "capture-02"])
        self.assertTrue(receipt["workload"]["meets_three_seconds"])
        self.assertIsNone(receipt["ceiling"]["speed_verdict"])
        for name, row in receipt["retained_reports"].items():
            self.assertFalse(row["path"].startswith("/"), name)
            self.assertNotIn("..", row["path"].split("/"), name)
        self.assertTrue(receipt["driver"]["override"])
        self.assertEqual(self.stub.sampler_calls, 2)

    def test_short_window_is_recorded_without_the_three_second_claim(self):
        short = self.stub.run_main(last_epoch=10)
        self.assertEqual(short.code, 0, short.err)
        self.assertFalse(json.loads(short.receipts[0].read_text())
                         ["workload"]["meets_three_seconds"])
        self.assertIn("meets_three_seconds=0", short.out)
        long = self.stub.run_main(last_epoch=190)
        self.assertEqual(long.code, 0, long.err)
        fresh = [path for path in long.receipts if path not in short.receipts]
        self.assertEqual(len(fresh), 1)
        self.assertTrue(json.loads(fresh[0].read_text())["workload"]["meets_three_seconds"])
        self.assertIn("meets_three_seconds=1", long.out)

    def test_driver_exit_nonzero_is_refused(self):
        outcome = self.stub.run_main({"capture-01": {"__exit": 3}})
        self.assertRefused(outcome, "capture-not-clean")
        self.assertIn("driver exit 3", outcome.err)

    def test_malformed_driver_json_is_refused(self):
        outcome = self.stub.run_main({"capture-01": {"__garbage": 1}})
        self.assertRefused(outcome, "capture-not-clean")
        self.assertIn("malformed", outcome.err)

    def test_driver_timeout_is_refused_and_the_child_is_killed(self):
        # patched() sets the slack, so the short bound is applied through extra_patches
        outcome = self.stub.run_main(
            {"capture-01": {"__sleep": 60}},
            extra_patches=[mock.patch.object(profile, "SAMPLER_SLACK_SECONDS", 1.0)])
        self.assertRefused(outcome, "capture-timeout")
        self.assertTrue(self.stub.children)
        for child in self.stub.children:
            self.assertIsNotNone(child.poll(), "the child process must be reaped")

    def test_sampler_failure_is_refused(self):
        outcome = self.stub.run_main({"capture-01": {"__sampler_rc": 9}})
        self.assertRefused(outcome, "sampler-failed")

    def test_absent_and_empty_sample_report_are_refused(self):
        self.assertRefused(self.stub.run_main({"capture-01": {"__no_report": 1}}),
                           "sample-report-absent")
        self.assertRefused(self.stub.run_main({"capture-01": {"__empty_report": 1}}),
                           "sample-report-absent")

    def test_oversized_sample_report_is_refused(self):
        outcome = self.stub.run_main(
            extra_patches=[mock.patch.object(profile, "MAX_SAMPLE_BYTES", 100)])
        self.assertRefused(outcome, "sample-report-too-large")

    def test_differing_guest_work_across_captures_is_refused(self):
        self.assertRefused(self.stub.run_main({"capture-02": {"frame_sha256": "e" * 64}}),
                           "guest-output-mismatch")
        self.assertRefused(self.stub.run_main({"capture-02": {"retired_instructions": 300002}}),
                           "guest-output-mismatch")
        self.assertRefused(self.stub.run_main({"capture-02": {"final_cycles": 53567628}}),
                           "guest-output-mismatch")

    def test_driver_json_naming_a_different_image_digest_is_refused(self):
        outcome = self.stub.run_main({"capture-01": {"image_sha256": "d" * 64}})
        self.assertRefused(outcome, "guest-output-mismatch")

    def test_driver_that_changes_during_the_run_is_refused(self):
        outcome = self.stub.run_main({"capture-02": {"__append_driver": 1}})
        self.assertRefused(outcome, "profile-binary-changed")

    def test_driver_uuid_that_differs_from_the_report_is_refused(self):
        self.stub.driver_uuid = "00000000-0000-0000-0000-000000000000"
        self.assertRefused(self.stub.run_main(), "uuid-mismatch")

    def test_fixture_that_is_not_the_pinned_image_is_refused(self):
        self.stub.fixture.write_bytes(b"a different image")
        self.assertRefused(self.stub.run_main(), "image-sha-mismatch")
        self.assertEqual(self.stub.sampler_calls, 0)

    def test_missing_driver_is_refused_before_any_launch(self):
        outcome = self.stub.run_main(driver="build/stub/absent")
        self.assertRefused(outcome, "driver-missing")
        self.assertEqual(self.stub.run_dirs(), [])

    def test_refused_run_keeps_raw_evidence_but_never_a_receipt(self):
        outcome = self.stub.run_main({"capture-02": {"frame_sha256": "e" * 64}})
        self.assertRefused(outcome, "guest-output-mismatch")
        dirs = self.stub.run_dirs()
        self.assertEqual(len(dirs), 1)
        records = sorted(path.name for path in (dirs[0] / "records").iterdir())
        self.assertIn("capture-01.sample.txt", records)
        self.assertFalse((dirs[0] / profile.RECEIPT_NAME).exists())

    def test_real_subprocess_path_runs_the_stub_sampler_through_run_bounded(self):
        clean = self.stub.run_main(real_sampler=True)
        self.assertEqual(clean.code, 0, clean.err)
        self.assertEqual(self.stub.sampler_calls, 0, "the fake sampler must not have run")
        receipt = json.loads(clean.receipts[0].read_text())
        self.assertEqual(receipt["capture_count"], 2)
        failed = self.stub.run_main(real_sampler=True, sampler_fails=True)
        self.assertEqual(failed.code, 2, failed.err)
        self.assertIn("sampler-failed", failed.err)
        self.assertEqual(len(failed.receipts), 1, "only the clean run left a receipt")


class FreshCloneTests(unittest.TestCase):
    def test_capture_refuses_first_and_creates_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests/gates").mkdir(parents=True)
            for name in ("phase35_benchmark.py", "phase41_measure.py", "phase43_profile.py"):
                shutil.copy2(GATES / name, root / "tests/gates" / name)
            env = dict(os.environ)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            done = subprocess.run(
                [sys.executable, "-B", "tests/gates/phase43_profile.py", "capture"],
                cwd=str(root), capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(done.returncode, 2, done.stderr)
            self.assertIn("private-evidence-missing", done.stderr)
            self.assertIn("local-only", done.stderr)
            self.assertIn(measure.FIXTURE_RELATIVE, done.stderr)
            self.assertEqual(done.stdout, "")
            self.assertNotIn("Traceback", done.stderr)
            self.assertFalse((root / "private").exists())
            self.assertFalse((root / "build").exists())


# ---- validate-receipt ---------------------------------------------------------------------


class ValidateCase(StubCase):
    """A receipt produced by the stub capture, plus helpers that mutate and re-validate it."""

    def setUp(self) -> None:
        super().setUp()
        outcome = self.stub.run_main()
        self.assertEqual(outcome.code, 0, outcome.err)
        self.receipt_path = outcome.receipts[0]
        self.data = json.loads(self.receipt_path.read_text())

    def validate(self, data: Optional[Dict[str, Any]] = None, require_files: bool = False,
                 raw: Optional[bytes] = None) -> Dict[str, Any]:
        if raw is None:
            raw = json.dumps(self.data if data is None else data).encode("utf-8")
        with self.stub.patched():
            return profile.validate_receipt(raw, self.stub.root, require_files)

    def mutated(self, change: Any) -> Dict[str, Any]:
        data = copy.deepcopy(self.data)
        change(data)
        return data

    def assertRejects(self, code: str, change: Any, **kwargs: Any) -> Any:
        data = self.mutated(change)
        with self.assertRaises(measure.MeasureError) as caught:
            self.validate(data, **kwargs)
        self.assertEqual(caught.exception.code, code, caught.exception.detail)
        return caught.exception

    def retained(self, name: str) -> Path:
        return self.stub.root / self.data["retained_reports"][name]["path"]


class ReceiptValidateTests(ValidateCase):
    def test_stub_capture_receipt_validates_ok(self):
        result = self.validate()
        self.assertEqual(result["absent"], [])
        self.assertEqual(result["captures"], 2)
        out = io.StringIO()
        with self.stub.patched(), contextlib.redirect_stdout(out):
            code = profile.main(["validate-receipt", "--receipt",
                                 measure.rel(self.receipt_path, self.stub.root),
                                 "--require-files"])
        self.assertEqual(code, 0)
        self.assertIn("phase43-profile: validate ok path=private/", out.getvalue())
        self.assertIn("captures=2 retained-reports-absent=0", out.getvalue())

    def test_absent_retained_files_report_partial_exit_5(self):
        for name in ("sample:capture-01", "record:capture-02", "fixture", "driver"):
            self.retained(name).unlink()
        result = self.validate()
        self.assertEqual(result["absent"], ["driver", "fixture", "record:capture-02",
                                            "sample:capture-01"])
        out = io.StringIO()
        with self.stub.patched(), contextlib.redirect_stdout(out):
            code = profile.main(["validate-receipt", "--receipt",
                                 measure.rel(self.receipt_path, self.stub.root)])
        self.assertEqual(code, profile.PARTIAL_EXIT)
        self.assertEqual(profile.PARTIAL_EXIT, 5)
        self.assertIn("validate partial", out.getvalue())
        self.assertIn("absent=driver,fixture,record:capture-02,sample:capture-01", out.getvalue())

    def test_require_files_refuses_an_absent_file(self):
        self.retained("sample:capture-02").unlink()
        with self.assertRaises(measure.MeasureError) as caught:
            self.validate(require_files=True)
        self.assertEqual(caught.exception.code, "retained-report-absent")

    def test_unknown_or_missing_key_at_any_level_is_refused(self):
        self.assertRejects("receipt-malformed", lambda d: d.update({"extra": 1}))
        self.assertRejects("receipt-malformed", lambda d: d.pop("host"))
        self.assertRejects("receipt-malformed", lambda d: d["workload"].update({"x": 1}))
        self.assertRejects("receipt-malformed", lambda d: d["workload"].pop("window"))
        self.assertRejects("receipt-malformed", lambda d: d["guest_work"].update({"x": 1}))
        self.assertRejects("receipt-malformed", lambda d: d["driver"].pop("override"))
        self.assertRejects("receipt-malformed", lambda d: d["captures"][0].update({"x": 1}))
        self.assertRejects("receipt-malformed", lambda d: d["captures"][1].pop("leaves"))
        self.assertRejects("receipt-malformed",
                           lambda d: d["captures"][0]["leaves"][0].update({"x": 1}))
        self.assertRejects("receipt-malformed",
                           lambda d: d["retained_reports"]["driver"].update({"x": 1}))

    def test_wrong_type_is_refused(self):
        self.assertRejects("receipt-malformed", lambda d: d.update({"capture_count": "2"}))
        self.assertRejects("receipt-malformed",
                           lambda d: d["captures"][0].update({"total_samples": True}))
        self.assertRejects("receipt-malformed",
                           lambda d: d["driver"].update({"macho_uuid": "not-a-uuid"}))

    def test_wrong_schema_and_unparseable_receipt_are_refused(self):
        self.assertRejects("receipt-wrong-schema", lambda d: d.update({"schema": "other/1"}))
        for raw in (b"not json", b"[]", b'{"schema": "x", "schema": "y"}'):
            with self.assertRaises(measure.MeasureError) as caught:
                self.validate(raw=raw)
            self.assertIn(caught.exception.code,
                          ("report-malformed", "receipt-malformed"), raw)

    def test_each_changed_ceiling_field_is_refused(self):
        for key in ("real_time_claim", "frontend_claim", "audio_claim", "adapter_claim",
                    "hardware_claim", "hosted_claim"):
            self.assertRejects("receipt-ceiling-violated",
                               lambda d, k=key: d["ceiling"].update({k: True}))
        self.assertRejects("receipt-ceiling-violated",
                           lambda d: d["ceiling"].update({"speed_verdict": "faster"}))
        self.assertRejects("receipt-ceiling-violated",
                           lambda d: d["ceiling"].update({"kind": "benchmark"}))
        self.assertRejects("receipt-ceiling-violated", lambda d: d["ceiling"].pop("scope"))
        self.assertRejects("receipt-ceiling-violated", lambda d: d["ceiling"].update({"x": 1}))
        self.assertRejects("receipt-ceiling-violated",
                           lambda d: d["guest_work"].update({"equal": False}))

    def test_non_override_receipt_must_be_a_release_build(self):
        self.assertRejects("receipt-ceiling-violated", lambda d: d["driver"].update(
            {"override": False}))

    def test_image_digest_that_differs_from_the_pin_is_refused(self):
        self.assertRejects("receipt-workload-mismatch",
                           lambda d: d["workload"].update({"image_sha256": "0" * 64}))
        self.assertRejects("receipt-workload-mismatch",
                           lambda d: d["guest_work"].update({"image_sha256": "0" * 64}))
        self.assertRejects("receipt-workload-mismatch",
                           lambda d: d["retained_reports"]["fixture"].update(
                               {"sha256": "0" * 64}))

    def test_schedule_digests_must_match_the_current_sources(self):
        for key in ("oracle_sha256", "facts_sha256", "events_sha256"):
            self.assertRejects("receipt-workload-mismatch",
                               lambda d, k=key: d["workload"].update({k: "0" * 64}))
        self.assertRejects("receipt-workload-mismatch",
                           lambda d: d["workload"].update({"schedule": "0:0,1:8,2:0"}))
        self.assertRejects("receipt-workload-mismatch",
                           lambda d: d["workload"].update({"bound_epoch": 99}))
        self.assertRejects("receipt-workload-mismatch",
                           lambda d: d["guest_work"].update({"events_sha256": "0" * 64}))
        self.assertRejects("receipt-workload-mismatch",
                           lambda d: d["retained_reports"]["oracle"].update(
                               {"sha256": "0" * 64}))
        # a changed oracle file on disk is a changed schedule source
        oracle = self.stub.root / measure.ORACLE_RELATIVE
        oracle.write_text(oracle.read_text() + "\n# edited\n")
        with self.assertRaises(measure.MeasureError) as caught:
            self.validate()
        self.assertEqual(caught.exception.code, "receipt-workload-mismatch")

    def test_fewer_than_two_captures_is_refused(self):
        def one(d: Dict[str, Any]) -> None:
            d["captures"] = d["captures"][:1]
            d["capture_count"] = 1
        self.assertRejects("receipt-captures-too-few", one)
        self.assertRejects("receipt-malformed", lambda d: d.update({"capture_count": 3}))

    def test_window_shorter_than_three_seconds_is_refused(self):
        self.assertRejects("window-too-short",
                           lambda d: d["workload"].update({"meets_three_seconds": False}))
        short = self.stub.run_main(last_epoch=10)
        self.assertEqual(short.code, 0, short.err)
        newest = [path for path in short.receipts if path != self.receipt_path][0]
        with self.assertRaises(measure.MeasureError) as caught:
            self.validate(raw=newest.read_bytes())
        self.assertEqual(caught.exception.code, "window-too-short")

    def test_claimed_window_not_backed_by_final_cycles_is_refused(self):
        def shrink(d: Dict[str, Any]) -> None:
            d["guest_work"]["final_cycles"] = 1000
        self.assertRejects("receipt-workload-mismatch", shrink)

    def test_guest_work_that_differs_from_a_capture_record_is_refused(self):
        for key, value in (("frame_sha256", "e" * 64), ("ram_sha256", "e" * 64),
                           ("retired_instructions", 1), ("final_cycles", 53567628)):
            self.assertRejects("receipt-record-mismatch",
                               lambda d, k=key, v=value: d["guest_work"].update({k: v}))

    def test_leaf_list_that_does_not_sum_to_the_thread_total_is_refused(self):
        self.assertRejects("receipt-leaf-sum-mismatch",
                           lambda d: d["captures"][0]["leaves"][0].update({"count": 41}))
        self.assertRejects("receipt-leaf-sum-mismatch",
                           lambda d: d["captures"][1].update({"total_samples": 101}))
        self.assertRejects("receipt-leaf-sum-mismatch",
                           lambda d: d["captures"][0].update({"unresolved_samples": 3}))
        self.assertRejects("receipt-leaf-sum-mismatch", lambda d: d["captures"][0][
            "external_leaf_callers"][0]["callers"][0].update({"count": 1}))

    def test_unresolved_leader_in_a_receipt_is_refused(self):
        def swap(d: Dict[str, Any]) -> None:
            entry = d["captures"][0]
            entry["leaves"][0]["symbol"] = "<deduplicated_symbol>"
            entry["unresolved_samples"] = entry["leaves"][0]["count"]
            entry["external_leaf_callers"] = []
        self.assertRejects("unresolved-symbols", swap)

    def test_retained_path_outside_the_evidence_roots_is_refused(self):
        for text in ("../outside/file", "private/../outside", "/abs/path", "tests/gates/x",
                     "private//x", "~/x", "private/a\\b"):
            self.assertRejects("receipt-path-escape", lambda d, t=text: d["retained_reports"][
                "sample:capture-01"].update({"path": t}))
        self.assertRejects("receipt-path-escape", lambda d: d["retained_reports"][
            "record:capture-02"].update({"path": "tests/witness/x"}))

    def test_retained_symlink_is_refused(self):
        target = self.retained("sample:capture-01")
        copy_path = target.with_name("real.txt")
        target.rename(copy_path)
        os.symlink(str(copy_path), str(target))
        with self.assertRaises(measure.MeasureError) as caught:
            self.validate()
        self.assertEqual(caught.exception.code, "receipt-path-escape")

    def test_driver_digest_that_differs_from_the_retained_row_is_refused(self):
        self.assertRejects("stale-driver", lambda d: d["driver"].update({"sha256": "1" * 64}))
        self.assertRejects("stale-driver", lambda d: d["retained_reports"]["driver"].update(
            {"sha256": "1" * 64}))
        self.assertRejects("stale-driver", lambda d: d["driver"].update(
            {"path": "private/other/driver"}))

    def test_changed_retained_file_is_stale(self):
        for name in ("sample:capture-01", "record:capture-02", "driver", "fixture"):
            self.setUp()
            path = self.retained(name)
            with open(str(path), "ab") as handle:
                handle.write(b"x")
            with self.assertRaises(measure.MeasureError) as caught:
                self.validate()
            self.assertEqual(caught.exception.code, "stale-digest", name)

    def test_capture_rows_must_match_the_capture_entry(self):
        self.assertRejects("receipt-record-mismatch", lambda d: d["captures"][0].update(
            {"sample_report_sha256": "2" * 64}))
        self.assertRejects("receipt-record-mismatch", lambda d: d["captures"][1].update(
            {"driver_record_sha256": "2" * 64}))

    def test_retained_report_that_disagrees_with_the_receipt_leaves_is_refused(self):
        other = thread(100, node(100, "start", "dyld", node(
            100, "main", "rkanoid_measure", node(
                100, "gbl_other", "rkanoid_measure",
                node(70, "_platform_memmove", "libsystem_platform.dylib")))))
        path = self.retained("sample:capture-01")
        text = render_report([other], pid=1,
                             launch=launch_text(self.stub.start))
        path.write_text(text)

        def rebind(d: Dict[str, Any]) -> None:
            digest = REAL_SHA_FILE(path)
            size = path.stat().st_size
            d["captures"][0].update({"sample_report_sha256": digest,
                                     "sample_report_size": size})
            d["retained_reports"]["sample:capture-01"].update({"sha256": digest, "size": size})
        self.assertRejects("receipt-record-mismatch", rebind)

    def test_validation_works_on_a_clone_without_private_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests/gates").mkdir(parents=True)
            (root / "tests/witness").mkdir(parents=True)
            (root / "build").mkdir()
            for name in ("phase35_benchmark.py", "phase41_measure.py", "phase43_profile.py"):
                shutil.copy2(GATES / name, root / "tests/gates" / name)
            shutil.copy2(REPO / measure.ORACLE_RELATIVE, root / measure.ORACLE_RELATIVE)
            shutil.copy2(REPO / measure.FACTS_RELATIVE, root / measure.FACTS_RELATIVE)
            shutil.copy2(self.receipt_path, root / "build" / "receipt.json")
            env = dict(os.environ)
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            done = subprocess.run(
                [sys.executable, "-B", "tests/gates/phase43_profile.py", "validate-receipt",
                 "--receipt", "build/receipt.json"],
                cwd=str(root), capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(done.returncode, profile.PARTIAL_EXIT, done.stderr)
            self.assertIn("validate partial", done.stdout)
            self.assertIn("absent=driver,fixture,record:capture-01", done.stdout)
            self.assertNotIn("Traceback", done.stderr)
            self.assertFalse((root / "private").exists())
            strict = subprocess.run(
                [sys.executable, "-B", "tests/gates/phase43_profile.py", "validate-receipt",
                 "--receipt", "build/receipt.json", "--require-files"],
                cwd=str(root), capture_output=True, text=True, timeout=60, env=env)
            self.assertEqual(strict.returncode, 2)
            self.assertIn("retained-report-absent", strict.stderr)

    def test_missing_receipt_exits_2_without_a_traceback(self):
        err = io.StringIO()
        with self.stub.patched(), contextlib.redirect_stderr(err):
            code = profile.main(["validate-receipt", "--receipt", "build/no-such-receipt.json"])
        self.assertEqual(code, 2)
        self.assertIn("report-malformed", err.getvalue())

    def test_command_classification_matches_the_parser(self):
        choices = set()
        for action in profile.build_parser()._actions:
            if isinstance(action, argparse._SubParsersAction):
                choices = set(action.choices)
        self.assertEqual(profile.PRIVATE_DEPENDENT_COMMANDS,
                         frozenset({"capture", "decide", "compare"}))
        self.assertEqual(profile.PRIVATE_FREE_COMMANDS,
                         frozenset({"validate-receipt", "validate-decision", "prof03-gate",
                                    "build-variant"}))
        self.assertEqual(profile.PRIVATE_DEPENDENT_COMMANDS | profile.PRIVATE_FREE_COMMANDS,
                         choices)

    def test_no_threshold_or_verdict_option_or_constant(self):
        options: List[str] = []
        for action in profile.build_parser()._actions:
            if isinstance(action, argparse._SubParsersAction):
                for sub in action.choices.values():
                    for inner in sub._actions:
                        options.extend(inner.option_strings)
        self.assertTrue(options)
        for text in options:
            self.assertNotRegex(text, r"threshold|verdict|speedup")
        self.assertEqual([n for n in dir(profile) if "THRESHOLD" in n.upper()], [])


# ---- validate-decision ----------------------------------------------------------------------

LIBC_IMAGE = "libsystem_platform.dylib"
MEMMOVE = ("_platform_memmove", LIBC_IMAGE)
BZERO = ("__bzero", LIBC_IMAGE)
OTHER = ("gbl_other", "rkanoid_measure")
SCHED = profile.long_schedule(REPO, 190)
NEED_CYCLES = SCHED["bound_epoch"] * SCHED["frame_cycles"] + 3 * measure.REALTIME_CYCLES_PER_SECOND
DIGEST_A, DIGEST_B = "a" * 64, "b" * 64


class Parts:
    """The formatted pieces of a record; a test edits them and renders the text again."""

    def __init__(self, counts: List[Dict[Tuple[str, str], int]], totals: List[int],
                 verdict: Optional[str] = None, promoted: Optional[str] = None,
                 prof03: Optional[str] = None) -> None:
        grid = [{key: (count, totals[i]) for key, count in per.items()}
                for i, per in enumerate(counts)]
        want, names = profile.recompute_verdict(grid)
        self.header = [
            ("schema", profile.DECISION_SCHEMA), ("verdict", verdict or want),
            ("bar_percent", "20"), ("captures", str(len(counts))), ("last_epoch", "190"),
            ("window", profile.WINDOW_TEXT), ("image_sha256", measure.FIXTURE_SHA256),
            ("driver_sha256", DIGEST_A), ("macho_uuid", DRIVER_UUID),
            ("events_sha256", DIGEST_B), ("final_cycles", str(NEED_CYCLES + 5)),
            ("retired_instructions", "300001"), ("frame_sha256", DIGEST_A),
            ("ram_sha256", DIGEST_B),
            ("promoted_leaves", promoted or (",".join(names) if names else "none")),
            ("prof03", prof03 or ("triggered" if names else "not-triggered")),
            ("claim", profile.CLAIM)]
        self.captures = [["capture-%02d" % (i + 1), DIGEST_A, DIGEST_B, str(totals[i]), "0"]
                         for i in range(len(counts))]
        self.leaves = []
        keys = sorted({key for per in counts for key in per})
        for key in keys:
            for i, per in enumerate(counts):
                self.leaves.append([key[0], key[1], "capture-%02d" % (i + 1), str(per[key]),
                                    str(totals[i]), "%.1f" % (per[key] * 100.0 / totals[i])])
        self.callers = [[profile.leaf_ref(*MEMMOVE), "capture-01", "gbl_a", "300"],
                        [profile.leaf_ref(*MEMMOVE), "capture-01", "main", "50"]]
        self.limitations = list(profile.LIMITATIONS)

    def set_header(self, key: str, value: Optional[str]) -> None:
        self.header = [(k, v if k != key else value) for k, v in self.header
                       if not (k == key and value is None)]

    def text(self) -> str:
        return profile.render_record(self.header, self.captures, self.leaves, self.callers,
                                     self.limitations)


PROMOTE_COUNTS = [{MEMMOVE: 390, BZERO: 340, OTHER: 100}, {MEMMOVE: 340, BZERO: 350, OTHER: 90}]
FILLERS = [("gbl_fill%d" % n, "rkanoid_measure") for n in range(5)]
NO_WIN_COUNTS = [
    {MEMMOVE: 390, BZERO: 150, OTHER: 100, **{key: 70 for key in FILLERS}},
    {MEMMOVE: 199, BZERO: 140, OTHER: 90, **{key: 100 for key in FILLERS}}]


class DecisionCase(unittest.TestCase):
    def valid(self) -> Parts:
        return Parts(copy.deepcopy(PROMOTE_COUNTS), [1000, 1000])

    def check(self, text: str) -> Dict[str, Any]:
        return profile.validate_decision(text, REPO)

    def refused(self, code: str, text: str, baseline: str) -> None:
        self.assertNotEqual(text, baseline)
        with self.assertRaises(measure.MeasureError) as caught:
            self.check(text)
        self.assertEqual(caught.exception.code, code, caught.exception.detail)

    def mutation(self, code: str, change: Any, counts: Any = None) -> None:
        parts = self.valid() if counts is None else counts
        baseline = parts.text()
        change(parts)
        self.refused(code, parts.text(), baseline)

    def replaced(self, code: str, old: str, new: str) -> None:
        baseline = self.valid().text()
        self.assertIn(old, baseline)
        self.refused(code, baseline.replace(old, new, 1), baseline)


class ValidateDecisionTests(DecisionCase):
    def test_promote_record_validates_and_recomputes(self):
        result = self.check(self.valid().text())
        self.assertEqual(result["verdict"], "promote")
        self.assertEqual(result["promoted"], [profile.leaf_ref(*BZERO),
                                              profile.leaf_ref(*MEMMOVE)])
        self.assertEqual(result["captures"], 2)

    def test_no_cheap_win_record_validates_only_with_matching_fields(self):
        parts = Parts(copy.deepcopy(NO_WIN_COUNTS), [1000, 1000])
        self.assertEqual(self.check(parts.text())["verdict"], "no-cheap-win")
        self.assertIn(("promoted_leaves", "none"), parts.header)
        self.assertIn(("prof03", "not-triggered"), parts.header)

    def test_promote_claimed_with_a_leaf_at_19_9_percent_is_refused(self):
        parts = Parts(copy.deepcopy(NO_WIN_COUNTS), [1000, 1000], verdict="promote",
                      promoted=profile.leaf_ref(*MEMMOVE), prof03="triggered")
        self.assertIn("19.9", parts.text())
        with self.assertRaises(measure.MeasureError) as caught:
            self.check(parts.text())
        self.assertEqual(caught.exception.code, "decision-verdict-mismatch")
        self.assertEqual(self.check(Parts(copy.deepcopy(NO_WIN_COUNTS), [1000, 1000]).text())[
            "verdict"], "no-cheap-win")

    def test_record_omitting_a_leaf_above_the_bar_is_refused(self):
        # A genuine promote record, then the promoted leaf's rows dropped and the verdict
        # restated: the counts still add up per row, but the unlisted samples (and nothing else
        # in the record) show that a 20 percent leaf could be hidden.
        hidden = ("gbl_hidden", "rkanoid_measure")
        counts = [{OTHER: 100, hidden: 600, **{key: 30 for key in FILLERS}},
                  {OTHER: 100, hidden: 600, **{key: 30 for key in FILLERS}}]
        honest = Parts(copy.deepcopy(counts), [1000, 1000])
        honest.callers = [[profile.leaf_ref(*OTHER), "capture-01", "main", "10"]]
        self.assertEqual(self.check(honest.text())["promoted"], [profile.leaf_ref(*hidden)])
        forged = Parts(copy.deepcopy(counts), [1000, 1000], verdict="no-cheap-win",
                       promoted="none", prof03="not-triggered")
        forged.leaves = [row for row in forged.leaves if row[0] != "gbl_hidden"]
        forged.callers = [[profile.leaf_ref(*OTHER), "capture-01", "main", "10"]]
        self.assertNotEqual(forged.text(), honest.text())
        with self.assertRaises(measure.MeasureError) as caught:
            self.check(forged.text())
        self.assertEqual(caught.exception.code, "decision-leaves-incomplete")

    def test_unlisted_tail_below_the_bar_in_one_capture_is_accepted(self):
        counts = [{MEMMOVE: 100, **{key: 70 for key in FILLERS}},
                  {MEMMOVE: 100, **{key: 70 for key in FILLERS}}]
        parts = Parts(counts, [1000, 1000])
        parts.callers = [[profile.leaf_ref(*MEMMOVE), "capture-01", "main", "10"]]  # 450 listed of 1000 in both: tail 550, reaches the bar
        with self.assertRaises(measure.MeasureError) as caught:
            self.check(parts.text())
        self.assertEqual(caught.exception.code, "decision-leaves-incomplete")
        parts.captures[0][3] = "500"  # one capture whose tail (50) is below its bar (100)
        for row in parts.leaves:
            if row[2] == "capture-01":
                row[4] = "500"
                row[5] = "%.1f" % (int(row[3]) * 100.0 / 500)
        self.assertEqual(self.check(parts.text())["captures"], 2)

    def test_no_cheap_win_claimed_with_a_leaf_over_the_bar_everywhere_is_refused(self):
        parts = Parts(copy.deepcopy(PROMOTE_COUNTS), [1000, 1000], verdict="no-cheap-win",
                      promoted="none", prof03="not-triggered")
        with self.assertRaises(measure.MeasureError) as caught:
            self.check(parts.text())
        self.assertEqual(caught.exception.code, "decision-verdict-mismatch")

    def test_exactly_the_bar_promotes_and_one_capture_never_does(self):
        at_bar = [{MEMMOVE: (200, 1000)}, {MEMMOVE: (400, 2000)}]
        self.assertEqual(profile.recompute_verdict(at_bar), (
            "promote", [profile.leaf_ref(*MEMMOVE)]))
        below = [{MEMMOVE: (200, 1000)}, {MEMMOVE: (399, 2000)}]
        self.assertEqual(profile.recompute_verdict(below)[0], "no-cheap-win")
        self.assertEqual(profile.recompute_verdict([{MEMMOVE: (900, 1000)}])[0], "no-cheap-win")
        self.assertEqual(profile.recompute_verdict([{MEMMOVE: (900, 1000)}, {}])[0],
                         "no-cheap-win")

    def test_a_single_capture_is_refused(self):
        parts = Parts([copy.deepcopy(PROMOTE_COUNTS[0])], [1000])
        with self.assertRaises(measure.MeasureError) as caught:
            self.check(parts.text())
        self.assertEqual(caught.exception.code, "decision-captures-too-few")

    def test_captures_disagreeing_with_the_table_is_refused(self):
        self.mutation("decision-captures-too-few", lambda p: p.set_header("captures", "3"))
        self.mutation("decision-captures-too-few", lambda p: p.captures.pop())

    def test_stated_percent_differing_from_the_counts_is_refused(self):
        def change(parts: Parts) -> None:
            parts.leaves[0][5] = "41.0"
        self.mutation("decision-percent-mismatch", change)
        self.mutation("decision-percent-mismatch", lambda p: p.leaves[0].__setitem__(5, "39.1"))

    def test_count_above_total_or_total_disagreeing_with_captures_is_refused(self):
        self.mutation("decision-percent-mismatch",
                      lambda p: p.leaves[0].__setitem__(3, "1001"))
        self.mutation("decision-percent-mismatch",
                      lambda p: p.leaves[0].__setitem__(4, "999"))

    def test_wrong_or_non_hex_image_digest_is_refused(self):
        self.mutation("decision-image-mismatch", lambda p: p.set_header("image_sha256", "c" * 64))
        self.mutation("decision-image-mismatch", lambda p: p.set_header("image_sha256", "z" * 64))

    def test_prof03_or_promoted_leaves_inconsistent_with_the_verdict_is_refused(self):
        self.mutation("decision-prof03-mismatch",
                      lambda p: p.set_header("prof03", "not-triggered"))
        self.mutation("decision-prof03-mismatch",
                      lambda p: p.set_header("promoted_leaves", profile.leaf_ref(*MEMMOVE)))
        self.mutation("decision-prof03-mismatch",
                      lambda p: p.set_header("promoted_leaves", "none"))

    def test_changed_or_missing_claim_is_refused(self):
        self.mutation("decision-claim-missing",
                      lambda p: p.set_header("claim", profile.CLAIM + " and more"))
        self.mutation("decision-claim-missing", lambda p: p.set_header("claim", None))
        self.mutation("decision-claim-missing",
                      lambda p: p.set_header("claim", profile.CLAIM.replace("one host class",
                                                                           "any host class")))

    def test_claim_words_outside_the_claim_line_are_refused(self):
        for word in ("real-time", "frontend", "hardware", "hosted", "faster", "playable"):
            self.mutation("decision-claim-overreach",
                          lambda p, w=word: p.limitations.append("The core is %s." % w))
        self.mutation("decision-claim-overreach", lambda p: p.set_header(
            "window", profile.WINDOW_TEXT + " and a speed-up"))

    def test_home_path_email_or_credential_token_is_refused(self):
        home = "/".join(["", "Us" + "ers", "someone", "work"])
        for extra in (home, "an" + "@" + "address.org", "AK" + "IA" + "ABCDEFGHIJKLMNOP"):
            self.mutation("decision-hygiene",
                          lambda p, e=extra: p.limitations.append("Note " + e + "."))

    def test_extra_missing_or_reordered_header_key_is_refused(self):
        self.mutation("decision-malformed", lambda p: p.header.insert(3, ("extra", "1")))
        self.mutation("decision-malformed", lambda p: p.set_header("ram_sha256", None))
        self.mutation("decision-malformed",
                      lambda p: p.header.insert(1, p.header.pop(2)))

    def test_missing_heading_or_malformed_table_is_refused(self):
        self.replaced("decision-malformed", "## Nearest callers\n", "")
        self.replaced("decision-malformed", "| --- | --- | --- | --- | --- |", "| nope |")
        self.mutation("decision-malformed", lambda p: p.captures[0].pop())
        self.mutation("decision-malformed", lambda p: p.leaves[0].__setitem__(3, "x"))
        self.replaced("decision-malformed", "bar_percent: 20", "bar_percent: 25")

    def test_altered_limitations_are_refused(self):
        self.mutation("decision-malformed", lambda p: p.limitations.pop())
        self.mutation("decision-malformed",
                      lambda p: p.limitations.__setitem__(0, "The window is fine."))

    def test_window_shorter_than_three_seconds_is_refused(self):
        self.mutation("decision-window-short",
                      lambda p: p.set_header("final_cycles", str(NEED_CYCLES - 1)))
        parts = self.valid()
        parts.set_header("final_cycles", str(NEED_CYCLES))
        self.assertEqual(self.check(parts.text())["verdict"], "promote")

    def test_leaf_missing_a_row_for_some_capture_is_refused(self):
        self.mutation("decision-leaf-grid", lambda p: p.leaves.pop(1))
        self.mutation("decision-leaf-grid",
                      lambda p: p.leaves.append(list(p.leaves[0])))

    def test_caller_count_above_the_leaf_count_is_refused(self):
        self.mutation("decision-caller-count", lambda p: p.callers[0].__setitem__(3, "391"))
        self.mutation("decision-caller-count", lambda p: p.callers[1].__setitem__(3, "100"))
        self.mutation("decision-caller-count", lambda p: p.callers[0].__setitem__(1, "capture-09"))

    def test_command_prints_the_recomputed_verdict_and_refuses_with_a_stable_code(self):
        with tempfile.TemporaryDirectory() as folder:
            good = Path(folder) / "ok.md"
            good.write_text(self.valid().text())
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = profile.main(["validate-decision", "--record", str(good)])
            self.assertEqual(code, 0)
            self.assertIn("phase43-profile: validate-decision ok verdict=promote promoted=",
                          out.getvalue())
            bad = Path(folder) / "bad.md"
            bad.write_text(self.valid().text().replace("verdict: promote", "verdict: no-cheap-win"))
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = profile.main(["validate-decision", "--record", str(bad)])
            self.assertEqual(code, 2)
            self.assertIn("decision-verdict-mismatch", err.getvalue())
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = profile.main(["validate-decision", "--record",
                                     str(Path(folder) / "absent.md")])
            self.assertEqual(code, 2)
            self.assertIn("decision-malformed", err.getvalue())

    def test_constants_carry_no_forbidden_claim_word_outside_the_claim(self):
        for line in profile.LIMITATIONS + (profile.WINDOW_TEXT,):
            self.assertIsNone(profile.FORBIDDEN_CLAIM_WORDS.search(line), line)
        self.assertIn(measure.FIXTURE_SHA256, profile.CLAIM)
        for text in ("Darwin arm64", "Release core profile", "no real-time, frontend, audio, "
                     "hardware or hosted-runner claim"):
            self.assertIn(text, profile.CLAIM)

    def test_percent_format_rounds_half_up_from_integers(self):
        self.assertEqual(profile.format_percent(199, 1000), "19.9")
        self.assertEqual(profile.format_percent(1, 3), "33.3")
        self.assertEqual(profile.format_percent(2, 3), "66.7")
        self.assertEqual(profile.format_percent(0, 5), "0.0")
        self.assertEqual(profile.format_percent(5, 5), "100.0")


# ---- decide ---------------------------------------------------------------------------------


def no_win_tree() -> Tuple[Any, ...]:
    """1000 samples; every leaf is below 20 percent."""
    leaves = [node(199, "sym_%s" % name, LIBC_IMAGE) for name in "abcde"]
    leaves.append(node(5, "gbl_c", "rkanoid_measure"))
    return thread(1000, node(1000, "start", "dyld", node(1000, "main", "rkanoid_measure",
                                                         *leaves)))


class RenderCompletenessTests(unittest.TestCase):
    """decide lists leaves beyond the top-N until the record satisfies the minimum row rule."""

    def receipt(self, leaf_count: int, each: int) -> Dict[str, Any]:
        captures = []
        for index in (1, 2):
            captures.append({
                "label": "capture-%02d" % index, "sample_report_sha256": DIGEST_A,
                "driver_record_sha256": DIGEST_B, "total_samples": 1000,
                "unresolved_samples": 0,
                "leaves": [{"symbol": "gbl_leaf%02d" % n, "image": "rkanoid_measure",
                            "count": each} for n in range(leaf_count)],
                "external_leaf_callers": []})
        return {"captures": captures, "workload": {"last_epoch": 190, "events_sha256": DIGEST_B},
                "driver": {"sha256": DIGEST_A, "macho_uuid": DRIVER_UUID},
                "guest_work": {"final_cycles": NEED_CYCLES + 5, "retired_instructions": 3,
                               "frame_sha256": DIGEST_A, "ram_sha256": DIGEST_B}}

    def test_a_long_tail_is_listed_until_the_record_validates(self):
        text, verdict, _promoted = profile.render_from_receipt(self.receipt(20, 50))
        self.assertEqual(verdict, "no-cheap-win")
        listed = {line.split(" | ")[0] for line in text.split("\n") if "gbl_leaf" in line
                  and "| capture-01 |" in line}
        self.assertGreater(len(listed), profile.TOP_RECORD_LEAVES)
        self.assertEqual(profile.validate_decision(text, REPO)["verdict"], "no-cheap-win")

    def test_a_short_receipt_lists_only_the_top_leaves(self):
        text, _verdict, _promoted = profile.render_from_receipt(self.receipt(8, 125))
        self.assertEqual(text.count("| capture-01 |") - 1, 8)
        profile.validate_decision(text, REPO)


class DecideTests(StubCase):
    def make_receipt(self, tree: Optional[Tuple[Any, ...]] = None) -> Path:
        if tree is not None:
            self.stub.template.write_text(render_report(
                [tree], pid="@PID@",
                launch=launch_text(self.stub.start + datetime.timedelta(seconds=0.4))))
        outcome = self.stub.run_main()
        self.assertEqual(outcome.code, 0, outcome.err)
        (self.stub.root / "decision").mkdir(exist_ok=True)
        return self.as_release(outcome.receipts[0])

    @staticmethod
    def as_release(path: Path, override: bool = False, build_type: str = "Release") -> Path:
        """The stub captures with a driver override; restate it as a Release build capture."""
        data = json.loads(path.read_text())
        data["driver"]["override"] = override
        data["host"]["build_type"] = build_type
        path.write_text(json.dumps(data))
        return path

    def decide(self, receipt: Path, out: str) -> "Outcome":
        argv = ["decide", "--receipt", measure.rel(receipt, self.stub.root), "--out", out]
        stdout, stderr = io.StringIO(), io.StringIO()
        with self.stub.patched(), contextlib.redirect_stdout(stdout), \
                contextlib.redirect_stderr(stderr):
            code = profile.main(argv)
        return Outcome(code, stdout.getvalue(), stderr.getvalue(), [])

    def revalidate(self, text: str) -> Dict[str, Any]:
        with self.stub.patched():
            return profile.validate_decision(text, self.stub.root)

    def test_override_or_non_release_receipt_is_refused_and_leaves_no_record(self):
        for override, build_type, code in ((True, "Release", "decision-driver-override"),
                                           (True, "Debug", "decision-driver-override"),
                                           (False, "Debug", "receipt-ceiling-violated")):
            receipt = self.as_release(self.make_receipt(), override, build_type)
            outcome = self.decide(receipt, "decision/override.md")
            self.assertEqual(outcome.code, 2, (override, build_type))
            self.assertIn(code, outcome.err)
            self.assertFalse((self.stub.root / "decision/override.md").exists())
        outcome = self.decide(self.make_receipt(), "decision/release.md")
        self.assertEqual(outcome.code, 0, outcome.err)

    def test_promote_receipt_round_trips_through_validate_decision(self):
        receipt = self.make_receipt()
        outcome = self.decide(receipt, "decision/43-DECISION.md")
        self.assertEqual(outcome.code, 0, outcome.err)
        text = (self.stub.root / "decision/43-DECISION.md").read_text()
        result = self.revalidate(text)
        self.assertEqual(result["verdict"], "promote")
        self.assertEqual(result["promoted"], [profile.leaf_ref("__bzero", LIBC_IMAGE),
                                              profile.leaf_ref("_platform_memmove", LIBC_IMAGE),
                                              profile.leaf_ref("gbl_a", "rkanoid_measure")])
        self.assertIn("verdict=promote", outcome.out)
        self.assertEqual(stat.S_IMODE((self.stub.root / "decision/43-DECISION.md").stat().st_mode),
                         0o644)
        out = io.StringIO()
        with self.stub.patched(), contextlib.redirect_stdout(out):
            code = profile.main(["validate-decision", "--record", "decision/43-DECISION.md"])
        self.assertEqual(code, 0)
        self.assertIn("| _platform_memmove | " + LIBC_IMAGE + " | capture-01 | 40 | 100 | 40.0 |",
                      text)
        self.assertIn("| _platform_memmove (in " + LIBC_IMAGE + ") | capture-01 | gbl_a | 40 |",
                      text)

    def test_no_cheap_win_receipt_round_trips(self):
        receipt = self.make_receipt(no_win_tree())
        outcome = self.decide(receipt, "decision/43-DECISION.md")
        self.assertEqual(outcome.code, 0, outcome.err)
        text = (self.stub.root / "decision/43-DECISION.md").read_text()
        result = self.revalidate(text)
        self.assertEqual(result["verdict"], "no-cheap-win")
        self.assertEqual(result["promoted"], [])
        self.assertIn("promoted_leaves: none\nprof03: not-triggered\n", text)
        self.assertIn("| 199 | 1000 | 19.9 |", text)

    def test_top_eight_union_with_a_row_for_every_capture(self):
        leaves = [node(60 + i, "sym_%02d" % i, LIBC_IMAGE) for i in range(10)]
        leaves.append(node(5, "gbl_d", "rkanoid_measure"))
        total = sum(60 + i for i in range(10)) + 5
        receipt = self.make_receipt(thread(total, node(total, "start", "dyld", node(
            total, "main", "rkanoid_measure", *leaves))))
        self.assertEqual(self.decide(receipt, "decision/43-DECISION.md").code, 0)
        text = (self.stub.root / "decision/43-DECISION.md").read_text()
        rows = [line for line in text.splitlines()
                if line.startswith("| sym_") and len(line.split("|")) == 8]
        self.assertEqual(len(rows), 16)
        self.assertEqual({line.split("|")[3].strip() for line in rows}, {"capture-01",
                                                                         "capture-02"})
        self.assertNotIn("| sym_00 ", text)
        self.assertNotIn("gbl_d", text)
        self.assertEqual(self.revalidate(text)["verdict"], "no-cheap-win")

    def test_existing_output_and_unsafe_paths_are_refused(self):
        receipt = self.make_receipt()
        target = self.stub.root / "decision/43-DECISION.md"
        target.write_text("keep me\n")
        outcome = self.decide(receipt, "decision/43-DECISION.md")
        self.assertEqual(outcome.code, 2)
        self.assertIn("decision-already-exists", outcome.err)
        self.assertEqual(target.read_text(), "keep me\n")
        elsewhere = self.stub.root / "decision/real.md"
        elsewhere.write_text("x")
        (self.stub.root / "decision/link.md").symlink_to(elsewhere)
        outcome = self.decide(receipt, "decision/link.md")
        self.assertIn("decision-path-unsafe", outcome.err)
        self.assertEqual(elsewhere.read_text(), "x")
        (self.stub.root / "linked").symlink_to(self.stub.root / "decision")
        self.assertIn("decision-path-unsafe", self.decide(receipt, "linked/new.md").err)
        with tempfile.TemporaryDirectory() as outside:
            self.assertIn("decision-path-unsafe",
                          self.decide(receipt, str(Path(outside) / "x.md")).err)
        self.assertIn("decision-path-unsafe", self.decide(receipt, "../escape.md").err)
        self.assertIn("decision-path-unsafe", self.decide(receipt, "missing/dir/x.md").err)

    def test_an_absent_retained_report_refuses_and_writes_nothing(self):
        receipt = self.make_receipt()
        data = json.loads(receipt.read_text())
        (self.stub.root / data["retained_reports"]["sample:capture-01"]["path"]).unlink()
        outcome = self.decide(receipt, "decision/43-DECISION.md")
        self.assertEqual(outcome.code, 2)
        self.assertIn("retained-report-absent", outcome.err)
        self.assertFalse((self.stub.root / "decision/43-DECISION.md").exists())

    def test_rendered_text_carries_only_symbols_counts_digests_uuid_and_prose(self):
        receipt = self.make_receipt()
        self.assertEqual(self.decide(receipt, "decision/43-DECISION.md").code, 0)
        text = (self.stub.root / "decision/43-DECISION.md").read_text()
        self.assertIsNone(re.search(r"(^|[\s|(])/[A-Za-z]", text))
        self.assertNotIn(HOME_LIKE, text)
        self.assertNotIn(str(self.stub.root), text)
        sample = (self.stub.root / json.loads(receipt.read_text())["retained_reports"][
            "sample:capture-01"]["path"]).read_text()
        for line in sample.splitlines():
            if len(line.strip()) > 20:
                self.assertNotIn(line.strip(), text)
        for word in ("Path:", "Binary Images", "Call graph", "Launch Time"):
            self.assertNotIn(word, text)
        self.assertIn(DRIVER_UUID, text)

    def test_classification_marks_decide_private_dependent_and_validate_decision_free(self):
        self.assertIn("decide", profile.PRIVATE_DEPENDENT_COMMANDS)
        self.assertIn("validate-decision", profile.PRIVATE_FREE_COMMANDS)
        self.assertNotIn("validate-decision", profile.PRIVATE_DEPENDENT_COMMANDS)


class GateTests(DecisionCase):
    def gate(self, text: str, *extra: str) -> Tuple[int, str, str]:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "record.md"
            path.write_text(text)
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = profile.main(["prof03-gate", "--decision", str(path)] + list(extra))
        return code, out.getvalue(), err.getvalue()

    def test_promote_record_with_both_leaves_is_triggered_with_no_unexpected(self):
        code, out, _err = self.gate(self.valid().text(), "--leaf", "_platform_memmove")
        self.assertEqual(code, 0)
        self.assertIn("phase43-profile: prof03: triggered\n", out)
        self.assertIn("phase43-profile: promoted: __bzero,_platform_memmove\n", out)
        self.assertIn("phase43-profile: leaf _platform_memmove: promoted\n", out)
        self.assertIn("phase43-profile: unexpected-leaves: none\n", out)

    def test_one_promoted_leaf_reports_the_other_as_not_promoted(self):
        counts = [{MEMMOVE: 390, BZERO: 150, OTHER: 100, **{key: 70 for key in FILLERS}},
                  {MEMMOVE: 340, BZERO: 140, OTHER: 90, **{key: 80 for key in FILLERS}}]
        code, out, _err = self.gate(Parts(counts, [1000, 1000]).text(), "--leaf", "__bzero")
        self.assertEqual(code, 0)
        self.assertIn("promoted: _platform_memmove\n", out)
        self.assertIn("phase43-profile: leaf __bzero: not-promoted\n", out)
        self.assertIn("unexpected-leaves: none\n", out)

    def test_no_cheap_win_record_is_not_triggered(self):
        code, out, _err = self.gate(Parts(copy.deepcopy(NO_WIN_COUNTS), [1000, 1000]).text())
        self.assertEqual(code, 0)
        self.assertIn("phase43-profile: prof03: not-triggered\n", out)
        self.assertIn("phase43-profile: promoted: none\n", out)
        self.assertIn("unexpected-leaves: none\n", out)

    def test_promoted_unknown_leaf_is_listed_as_unexpected(self):
        counts = [{MEMMOVE: 390, BZERO: 340, OTHER: 250}, {MEMMOVE: 340, BZERO: 350, OTHER: 240}]
        code, out, _err = self.gate(Parts(counts, [1000, 1000]).text())
        self.assertEqual(code, 0)
        self.assertIn("phase43-profile: prof03: triggered\n", out)
        self.assertIn("unexpected-leaves: gbl_other\n", out)

    def test_invalid_record_exits_2_without_a_prof03_line(self):
        text = self.valid().text().replace("verdict: promote", "verdict: no-cheap-win")
        code, out, err = self.gate(text)
        self.assertEqual(code, 2)
        self.assertNotIn("prof03:", out)
        self.assertIn("decision-verdict-mismatch", err)

    def test_missing_record_exits_2(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            code = profile.main(["prof03-gate", "--decision", "build/no-such-record.md"])
        self.assertEqual(code, 2)
        self.assertIn("decision-malformed", err.getvalue())

    def test_classification_marks_prof03_gate_private_free(self):
        self.assertIn("prof03-gate", profile.PRIVATE_FREE_COMMANDS)
        self.assertNotIn("prof03-gate", profile.PRIVATE_DEPENDENT_COMMANDS)


# ---- compare ----------------------------------------------------------------------------

def argv_option(argv: List[str], name: str) -> str:
    return argv[argv.index(name) + 1]


SCHED41 = measure.derive_schedule(REPO)
REV_A, REV_B = "a" * 40, "b" * 40
PCM_DIGEST = "c" * 64


def digest_events(text: str) -> str:
    return measure.events_digest(text)


class CompareFixture:
    """A temp repository root, two stub driver and witness pairs and a fake process launcher."""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        for relative in (measure.ORACLE_RELATIVE, measure.FACTS_RELATIVE):
            (self.root / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(REPO / relative, self.root / relative)
        self.fixture = self.root / measure.FIXTURE_RELATIVE
        self.fixture.parent.mkdir(parents=True)
        self.fixture.write_bytes(b"stub fixture bytes")
        self.paths: Dict[str, Dict[str, Path]] = {}
        for side in ("baseline", "candidate"):
            folder = self.root / "build" / ("phase43-" + side)
            folder.mkdir(parents=True)
            driver, witness = folder / "rkanoid_measure", folder / "rkanoid_witness"
            driver.write_text("driver " + side)
            witness.write_text("witness " + side)
            self.paths[side] = {"driver": driver, "witness": witness}
        ref_dir = self.root / "private" / "ref"
        ref_dir.mkdir(parents=True)
        self.reference = ref_dir / "capture.json"
        self.change: Dict[Tuple[str, str], Dict[str, Any]] = {}
        self.elapsed = lambda side, pair: 1_000_000_000
        self.launched: List[str] = []
        self.resolvable = {REV_A, REV_B}
        self.witness_change: Dict[str, Any] = {}
        self.exit_for: Dict[str, int] = {}
        self.write_reference({})

    def close(self) -> None:
        self.tmp.cleanup()

    def sched_for(self, last_epoch: int) -> Dict[str, Any]:
        return profile.long_schedule(REPO, last_epoch)

    def guest(self, last_epoch: int) -> Dict[str, Any]:
        sched = self.sched_for(last_epoch)
        return {"equal": True, "image_sha256": measure.FIXTURE_SHA256,
                "events_sha256": digest_events(sched["events"]), "epoch_reached": last_epoch,
                "final_cycles": sched["deadline_cycle"] + 3, "retired_instructions": 300001,
                "frame_sha256": "f" * 64, "ram_sha256": "a" * 64}

    def write_reference(self, change: Dict[str, Any]) -> None:
        guest = self.guest(190)
        guest.update(change)
        self.reference.write_text(json.dumps({"workload": {"last_epoch": 190},
                                              "guest_work": guest}))

    def record(self, side: str, argv: List[str]) -> Dict[str, Any]:
        label = argv_option(argv, "--label")
        last_epoch = int(argv_option(argv, "--last-epoch"))
        variant = argv_option(argv, "--variant")
        guest = self.guest(last_epoch)
        pair = int(label.split("pair")[1].split("-")[0]) if "pair" in label else -1
        elapsed = self.elapsed(side, pair) if pair >= 0 else 2_000_000_000
        record = {
            "schema": "gamebloke.rkanoid-measure-run/1", "label": label, "variant": variant,
            "image_sha256": argv_option(argv, "--image-sha256"),
            "events_sha256": guest["events_sha256"], "last_epoch": last_epoch,
            "epoch_reached": last_epoch, "deadline_cycle": self.sched_for(last_epoch)[
                "deadline_cycle"], "stop": "window-complete",
            "final_cycles": guest["final_cycles"], "retired_instructions": 300001,
            "frame_sha256": "f" * 64, "ram_sha256": "a" * 64, "cpu_stopped": 0,
            "cpu_stop_reason": 0, "last_termination": 1, "last_reason": 2, "run_status": 0,
            "capture_status": 0, "clock": "CLOCK_MONOTONIC", "start_ns": 5000,
            "end_ns": 5000 + elapsed, "elapsed_ns": elapsed,
            "pcm_bytes": 1000 if variant == "core-pcm" else 0,
            "pcm_sha256": PCM_DIGEST if variant == "core-pcm" else None, "video_hashes": 0}
        window = label[3:].rsplit("-", 1)[0] if label.startswith("eq-") else None
        for key in ((side, label), (side, window or "")):
            record.update(self.change.get(key, {}))
        return record

    def witness_record(self, side: str, argv: List[str]) -> Dict[str, Any]:
        guest = self.guest(self.sched_last(argv))
        value = {"image_sha256": measure.FIXTURE_SHA256, "events_sha256": guest["events_sha256"],
                 "final_cycles": guest["final_cycles"],
                 "samples": [{"epoch": self.sched_last(argv), "frame_sha256": "f" * 64,
                              "ram_sha256": "a" * 64}]}
        value.update(self.witness_change.get(side, {}))
        return value

    def sched_last(self, argv: List[str]) -> int:
        return int(argv_option(argv, "--first-epoch")) + int(argv_option(argv, "--epochs")) - 1

    def launch(self, argv: Any, timeout: float) -> Any:
        argv = list(argv)
        exe = Path(argv[0])
        side = exe.parent.name
        if exe.name == "rkanoid_witness":
            return measure.Launch(0, (json.dumps(self.witness_record(side, argv)) + "\n").encode(),
                                  "", False, False)
        label = argv_option(argv, "--label")
        self.launched.append("%s:%s" % (side, label))
        if label in self.exit_for:
            return measure.Launch(self.exit_for[label], b"", "driver failed", False, False)
        return measure.Launch(0, (json.dumps(self.record(side, argv)) + "\n").encode(), "",
                              False, False)

    def fake_sha(self, path: Any) -> str:
        target = Path(path)
        if target.resolve() == self.fixture.resolve():
            return measure.FIXTURE_SHA256
        return REAL_SHA_FILE(path)

    @contextlib.contextmanager
    def patched(self) -> Any:
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(measure, "ROOT", self.root))
            stack.enter_context(mock.patch.object(profile, "sha_file", self.fake_sha))
            stack.enter_context(mock.patch.object(measure, "sha_file", self.fake_sha))
            stack.enter_context(mock.patch.object(measure, "launch_driver", self.launch))
            stack.enter_context(mock.patch.object(profile, "mach_uuid",
                                                  lambda path: DRIVER_UUID))
            stack.enter_context(mock.patch.object(profile, "validate_receipt",
                                                  lambda raw, root, files: {}))
            stack.enter_context(mock.patch.object(profile, "load_average", lambda: 1.5))
            stack.enter_context(mock.patch.object(profile, "rev_resolves",
                                                  lambda root, rev: rev in self.resolvable))
            yield

    def args(self, **over: Any) -> argparse.Namespace:
        values: Dict[str, Any] = {
            "baseline_driver": str(self.paths["baseline"]["driver"].relative_to(self.root)),
            "baseline_witness": str(self.paths["baseline"]["witness"].relative_to(self.root)),
            "baseline_rev": REV_A,
            "candidate_driver": str(self.paths["candidate"]["driver"].relative_to(self.root)),
            "candidate_witness": str(self.paths["candidate"]["witness"].relative_to(self.root)),
            "candidate_rev": REV_B,
            "reference_receipt": str(self.reference.relative_to(self.root)),
            "pairs": 6, "last_epoch": 190, "timeout": 30.0,
            "evidence_root": "private/phase43-profile/evidence"}
        values.update(over)
        return argparse.Namespace(**values)

    def run(self, clock: Any = None, **over: Any) -> Dict[str, Any]:
        args = self.args(**over)
        out = io.StringIO()
        with self.patched(), contextlib.redirect_stdout(out):
            kwargs: Dict[str, Any] = {"sleep": lambda seconds: None}
            if clock is not None:
                kwargs["clock_ns"] = clock
            result = profile.run_compare(self.root, args, evidence_root=measure.resolve_evidence_root(
                args.evidence_root), **kwargs)
        self.out = out.getvalue()
        return result


REAL_SHA_FILE = profile.sha_file
NOISE = [0, 150_000_000, -100_000_000, 80_000_000, -60_000_000, 30_000_000]


def faster_series(side: str, pair: int) -> int:
    base = 30_000_000_000 + NOISE[pair % 6]
    return base if side == "baseline" else int(base * 0.70)


def noisy_equal_series(side: str, pair: int) -> int:
    shift = {"baseline": 0, "candidate": 40_000_000}[side]
    return 30_000_000_000 + NOISE[pair % 6] + (shift if pair % 2 else -shift)


def slower_series(side: str, pair: int) -> int:
    base = 30_000_000_000 + NOISE[pair % 6]
    return base if side == "baseline" else int(base * 1.30)


class CompareCase(unittest.TestCase):
    def setUp(self) -> None:
        self.fix = CompareFixture()
        self.addCleanup(self.fix.close)

    def refused(self, code: str, **over: Any) -> measure.MeasureError:
        with self.assertRaises(measure.MeasureError) as caught:
            self.fix.run(**over)
        self.assertEqual(caught.exception.code, code, caught.exception.detail)
        return caught.exception

    def receipts(self) -> List[Path]:
        return sorted(self.fix.root.glob("private/phase43-profile/evidence/run-*/compare.json"))


class CompareTests(CompareCase):
    def test_abba_launch_order_for_six_pairs(self):
        self.fix.elapsed = faster_series
        self.fix.run()
        series = [item for item in self.fix.launched if ":series-" in item]
        slots = [item.split("-")[-1] for item in series]
        self.assertEqual(len(series), 12)
        self.assertEqual(slots, ["a", "b", "b", "a", "a", "b", "b", "a", "a", "b", "b", "a"])
        sides = [item.split(":")[0] for item in series]
        self.assertEqual(sides[:4], ["baseline", "candidate", "candidate", "baseline"])

    def test_candidate_thirty_percent_faster_is_verified_with_all_pair_data(self):
        self.fix.elapsed = faster_series
        receipt = self.fix.run()
        self.assertEqual(receipt["result"], profile.RESULT_VERIFIED)
        stats = receipt["statistics"]
        self.assertEqual(len(stats["gains_ns"]), 6)
        self.assertTrue(all(sign == "+" for sign in stats["gain_signs"]))
        self.assertGreater(stats["gain"]["median"], stats["baseline_elapsed"]["spread"])
        self.assertAlmostEqual(stats["relative_median_gain_percent"], 30.0, delta=1.0)
        self.assertIn("phase43-profile: compare result=improvement-verified", self.fix.out)
        self.assertEqual(self.fix.out.count("phase43-profile: compare pair="), 6)
        self.assertIn("candidate_spread_ns=", self.fix.out)
        self.assertIn("load_average before=1.50 after=1.50", self.fix.out)

    def test_noisy_equal_series_is_pending(self):
        self.fix.elapsed = noisy_equal_series
        receipt = self.fix.run()
        self.assertEqual(receipt["result"], profile.RESULT_PENDING)

    def test_slower_candidate_is_a_regression_and_still_exit_zero_data(self):
        self.fix.elapsed = slower_series
        receipt = self.fix.run()
        self.assertEqual(receipt["result"], profile.RESULT_REGRESSION)
        self.assertTrue(all(sign == "-" for sign in receipt["statistics"]["gain_signs"]))

    def test_paired_statistics_rule_edges(self):
        spread_one = [10, 11]
        stats, result = profile.paired_statistics([100, 101, 100, 101, 100, 101],
                                                  [90, 91, 90, 91, 90, 91])
        self.assertEqual(result, profile.RESULT_VERIFIED)
        stats, result = profile.paired_statistics([100, 105, 100, 105, 100, 105],
                                                  [96, 101, 96, 101, 96, 101])
        self.assertEqual(result, profile.RESULT_PENDING)
        self.assertEqual(spread_one, [10, 11])
        self.assertEqual(stats["gain"]["min"], 4)

    def test_receipt_binds_exact_builds_and_is_private_and_relative(self):
        self.fix.elapsed = faster_series
        self.fix.run()
        (path,) = self.receipts()
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        text = path.read_text()
        data = json.loads(text)
        for key in ("schema", "ceiling", "claim", "pairs", "result", "equality", "series",
                    "statistics"):
            self.assertIn(key, data)
        self.assertEqual(data["schema"], profile.COMPARE_SCHEMA)
        self.assertEqual(data["claim"], profile.COMPARE_CLAIM)
        self.assertEqual(data["baseline_rev"], REV_A)
        self.assertEqual(data["candidate_rev"], REV_B)
        for side in ("baseline", "candidate"):
            retained = path.parent / side / "rkanoid_measure"
            self.assertTrue(retained.is_file())
            self.assertEqual(data[side + "_driver_sha256"], REAL_SHA_FILE(retained))
            self.assertEqual(data[side + "_macho_uuid"], DRIVER_UUID)
        self.assertNotEqual(data["baseline_driver_sha256"], data["candidate_driver_sha256"])
        self.assertNotIn(str(self.fix.root), text)
        self.assertNotIn(str(self.fix.root), self.fix.out)
        self.assertEqual({item["window"] for item in data["equality"]},
                         {"phase41-window", "long-core", "long-core-pcm"})
        self.assertEqual(len(data["launches"]), 6 + 12)

    def test_second_run_in_the_same_directory_is_not_overwritten(self):
        self.fix.elapsed = faster_series
        self.fix.run()
        self.fix.run()
        self.assertEqual(len(self.receipts()), 2)


class CompareEqualityTests(CompareCase):
    def test_changed_retired_instructions_is_refused_before_any_timing(self):
        self.fix.change[("candidate", "long-core")] = {"retired_instructions": 300002}
        error = self.refused("guest-output-mismatch")
        self.assertIn("retired_instructions", error.detail)
        self.assertEqual([i for i in self.fix.launched if ":series-" in i], [])
        self.assertEqual(self.receipts(), [])

    def test_changed_frame_digest_in_the_phase41_window_is_refused(self):
        self.fix.change[("candidate", "phase41-window")] = {"frame_sha256": "e" * 64}
        self.assertIn("frame_sha256", self.refused("guest-output-mismatch").detail)

    def test_changed_ram_digest_cycles_or_events_are_refused(self):
        for field, value in (("ram_sha256", "d" * 64), ("final_cycles", 7),
                             ("events_sha256", "9" * 64)):
            fix = CompareFixture()
            self.addCleanup(fix.close)
            fix.change[("candidate", "long-core")] = {field: value}
            with self.assertRaises(measure.MeasureError) as caught:
                fix.run()
            self.assertEqual(caught.exception.code, "guest-output-mismatch", field)
            self.assertIn(field, caught.exception.detail)

    def test_changed_pcm_digest_is_refused(self):
        self.fix.change[("candidate", "long-core-pcm")] = {"pcm_sha256": "d" * 64}
        self.assertIn("pcm_sha256", self.refused("guest-output-mismatch").detail)

    def test_changed_pcm_byte_count_is_refused(self):
        self.fix.change[("candidate", "long-core-pcm")] = {"pcm_bytes": 999}
        self.assertIn("pcm_bytes", self.refused("guest-output-mismatch").detail)

    def test_baseline_disagreeing_with_the_reference_receipt_is_refused(self):
        self.fix.write_reference({"retired_instructions": 12})
        error = self.refused("guest-output-mismatch")
        self.assertIn("reference receipt", error.detail)

    def test_reference_for_another_window_is_refused(self):
        self.fix.write_reference({})
        data = json.loads(self.fix.reference.read_text())
        data["workload"]["last_epoch"] = 31
        self.fix.reference.write_text(json.dumps(data))
        self.refused("guest-output-mismatch")

    def test_invalid_reference_receipt_is_refused_by_the_real_validator(self):
        args = self.fix.args()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(measure, "ROOT", self.fix.root))
            stack.enter_context(mock.patch.object(profile, "sha_file", self.fix.fake_sha))
            with self.assertRaises(measure.MeasureError):
                profile.reference_guest_work(self.fix.root, args.reference_receipt, 190)

    def test_witness_disagreement_is_refused_for_either_side(self):
        for side in ("baseline", "candidate"):
            fix = CompareFixture()
            self.addCleanup(fix.close)
            fix.witness_change[side] = {"final_cycles": 5}
            with self.assertRaises(measure.MeasureError) as caught:
                fix.run()
            self.assertEqual(caught.exception.code, "witness-crosscheck-mismatch", side)

    def test_a_launch_that_is_not_clean_is_refused_without_retry(self):
        self.fix.exit_for["series-pair1-b"] = 3
        error = self.refused("launch-not-clean")
        self.assertIn("series-pair1-b", error.detail)
        self.assertEqual(self.fix.launched.count("candidate:series-pair1-b"), 1)

    def test_series_launch_disagreeing_on_guest_work_is_refused(self):
        self.fix.change[("candidate", "series-pair2-a")] = {"retired_instructions": 1}
        self.fix.change[("baseline", "series-pair2-a")] = {"retired_instructions": 1}
        self.refused("guest-output-mismatch")

    def test_pair_gap_above_the_limit_is_refused(self):
        ticks = {"n": 0}

        def clock() -> int:
            ticks["n"] += 1
            # every launch takes two clock reads; make one inter-launch gap huge
            return ticks["n"] * 1000 + (11 * 1_000_000_000 if ticks["n"] > 14 else 0)

        with self.assertRaises(measure.MeasureError) as caught:
            self.fix.run(clock=clock)
        self.assertEqual(caught.exception.code, "pair-gap-invalid")


class ComparePreflightTests(CompareCase):
    def test_drivers_in_one_directory_are_refused(self):
        shared = self.fix.root / "build" / "phase43-baseline" / "other"
        shutil.copy2(str(self.fix.paths["candidate"]["driver"]), str(shared))
        error = self.refused("variants-share-directory", candidate_driver=str(
            shared.relative_to(self.fix.root)))
        self.assertIn("one directory", error.detail)

    def test_identical_drivers_are_refused(self):
        self.fix.paths["candidate"]["driver"].write_text("driver baseline")
        self.refused("variants-identical")

    def test_symlink_and_missing_drivers_are_refused(self):
        link = self.fix.root / "build" / "phase43-candidate" / "linked"
        link.symlink_to(self.fix.paths["candidate"]["driver"])
        self.refused("driver-not-regular", candidate_driver=str(link.relative_to(self.fix.root)))
        self.refused("driver-missing", baseline_driver="build/phase43-baseline/absent")

    def test_witness_must_be_a_regular_file(self):
        self.refused("driver-missing", candidate_witness="build/phase43-candidate/absent")

    def test_missing_fixture_is_refused(self):
        self.fix.fixture.unlink()
        self.refused("private-evidence-missing")

    def test_pairs_are_bounded_by_the_option(self):
        for pairs in ("5", "13", "x"):
            err = io.StringIO()
            argv = ["compare", "--baseline-driver", "a", "--baseline-witness", "b",
                    "--baseline-rev", REV_A, "--candidate-driver", "c", "--candidate-witness",
                    "d", "--candidate-rev", REV_B, "--reference-receipt", "r", "--pairs", pairs]
            with contextlib.redirect_stderr(err):
                code = profile.main(argv)
            self.assertEqual(code, 2)
            self.assertIn("arguments-invalid", err.getvalue())

    def test_default_is_six_pairs_and_help_lists_the_option(self):
        parser = profile.build_parser()
        args = parser.parse_args(["compare", "--baseline-driver", "a", "--baseline-witness",
                                  "b", "--baseline-rev", REV_A, "--candidate-driver", "c",
                                  "--candidate-witness", "d", "--candidate-rev", REV_B,
                                  "--reference-receipt", "r"])
        self.assertEqual(args.pairs, 6)
        self.assertEqual(args.last_epoch, 190)

    def write_sidecar(self, side: str, rev: str, **over: Any) -> Path:
        paths = self.fix.paths[side]
        data = {"schema": profile.VARIANT_SCHEMA, "rev": rev,
                "driver_sha256": REAL_SHA_FILE(paths["driver"]),
                "witness_sha256": REAL_SHA_FILE(paths["witness"])}
        data.update(over)
        sidecar = paths["driver"].parent / profile.VARIANT_SIDECAR
        sidecar.write_text(json.dumps(data))
        return sidecar

    def test_revision_that_does_not_resolve_is_refused_before_any_launch(self):
        for key, rev in (("baseline_rev", "c" * 40), ("candidate_rev", "d" * 40)):
            error = self.refused("revision-unresolved", **{key: rev})
            self.assertIn(key.split("_")[0], error.detail)
        self.assertEqual(self.fix.launched, [])

    def test_matching_variant_sidecar_binds_the_revision(self):
        self.write_sidecar("baseline", REV_A)
        self.write_sidecar("candidate", REV_B)
        receipt = self.fix.run()
        self.assertEqual(receipt["baseline_rev_binding"], "variant-sidecar")
        self.assertEqual(receipt["candidate_rev_binding"], "variant-sidecar")

    def test_driver_without_a_sidecar_is_recorded_as_unbound(self):
        receipt = self.fix.run()
        self.assertEqual(receipt["baseline_rev_binding"], "unbound")
        self.assertEqual(receipt["candidate_rev_binding"], "unbound")

    def test_sidecar_that_disagrees_with_the_revision_or_binaries_is_refused(self):
        self.write_sidecar("baseline", REV_B)
        self.refused("variant-identity-mismatch")
        sidecar = self.fix.paths["baseline"]["driver"].parent / profile.VARIANT_SIDECAR
        sidecar.unlink()
        self.write_sidecar("baseline", REV_A, driver_sha256="0" * 64)
        self.refused("variant-identity-mismatch")
        (self.fix.paths["baseline"]["driver"].parent / profile.VARIANT_SIDECAR).unlink()
        self.write_sidecar("baseline", REV_A, witness_sha256="0" * 64)
        self.refused("variant-identity-mismatch")
        self.assertEqual(self.fix.launched, [])

    def test_malformed_sidecar_is_refused(self):
        sidecar = self.fix.paths["candidate"]["driver"].parent / profile.VARIANT_SIDECAR
        sidecar.write_text("{not json")
        self.refused("variant-identity-invalid")
        sidecar.unlink()
        self.write_sidecar("candidate", REV_B, extra="x")
        self.refused("variant-identity-invalid")

    def test_short_or_non_hex_revisions_are_refused(self):
        for rev in ("abc1234", "g" * 40, "A" * 40, "a" * 39, "main"):
            for key in ("baseline_rev", "candidate_rev"):
                with self.assertRaises(measure.MeasureError) as caught:
                    self.fix.run(**{key: rev})
                self.assertEqual(caught.exception.code, "arguments-invalid", rev)
        self.assertEqual(self.fix.launched, [])


class BuildFixture:
    def __init__(self, cache: str = "Release", failing: Optional[str] = None,
                 raising: Optional[str] = None) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        (self.root / "build").mkdir()
        self.calls: List[List[str]] = []
        self.cwds: List[Path] = []
        self.cache = cache
        self.failing = failing
        self.raising = raising
        self.full = "1234567890abcdef1234567890abcdef12345678"

    def close(self) -> None:
        self.tmp.cleanup()

    def run(self, argv: Any, cwd: Path, timeout: float) -> Tuple[int, str]:
        argv = list(argv)
        self.calls.append(argv)
        self.cwds.append(cwd)
        if argv[:3] == ["git", "worktree", "add"]:
            Path(argv[4]).mkdir()  # git creates the checkout directory before it can fail
        if self.raising and self.raising in " ".join(argv):
            raise measure.MeasureError("build", "build-variant-failed", "runner raised")
        if self.failing and self.failing in " ".join(argv):
            return 1, "boom"
        if argv[:2] == ["git", "rev-parse"]:
            return 0, self.full + "\n"
        if argv[:3] == ["cmake", "--preset", "diagnostics-arm"]:
            out = Path(argv[argv.index("-B") + 1])
            out.mkdir()
            (out / "CMakeCache.txt").write_text("CMAKE_BUILD_TYPE:STRING=%s\n" % self.cache)
        if argv[:2] == ["cmake", "--build"]:
            out = Path(argv[2])
            (out / "rkanoid_measure").write_text("driver")
            (out / "rkanoid_witness").write_text("witness")
        return 0, ""

    def call(self, rev: str, name: str) -> Dict[str, str]:
        with mock.patch.object(measure, "ROOT", self.root), \
                mock.patch.object(profile, "run_process", self.run):
            return profile.build_variant(self.root, rev, name)


class BuildVariantTests(unittest.TestCase):
    def make(self, **kwargs: Any) -> BuildFixture:
        fix = BuildFixture(**kwargs)
        self.addCleanup(fix.close)
        return fix

    def test_valid_call_issues_exactly_the_expected_commands_in_order(self):
        fix = self.make()
        built = fix.call("1234567", "candidate-1")
        src = str(fix.root / "build" / "phase43-candidate-1-src")
        out = str(fix.root / "build" / "phase43-candidate-1")
        self.assertEqual(fix.calls, [
            ["git", "rev-parse", "--verify", "1234567^{commit}"],
            ["git", "worktree", "add", "--detach", src, fix.full],
            ["cmake", "--preset", "diagnostics-arm", "-B", out,
             "-DGBL_TOOLCHAIN_ROOT=" + str(fix.root / "build" / "toolchains")],
            ["cmake", "--build", out, "--target", "rkanoid_measure", "rkanoid_witness"],
            ["git", "worktree", "remove", "--force", src]])
        self.assertEqual(fix.cwds[2], Path(src))
        self.assertEqual(fix.cwds[3], Path(src))
        for call in fix.calls:
            self.assertTrue(all(isinstance(part, str) for part in call))
        self.assertEqual(built["rev"], fix.full)
        self.assertEqual(built["driver"], "build/phase43-candidate-1/rkanoid_measure")
        self.assertEqual(built["witness"], "build/phase43-candidate-1/rkanoid_witness")

    def test_command_prints_one_line_with_relative_paths_and_digests(self):
        fix = self.make()
        out = io.StringIO()
        with mock.patch.object(measure, "ROOT", fix.root), \
                mock.patch.object(profile, "run_process", fix.run), \
                contextlib.redirect_stdout(out):
            code = profile.main(["build-variant", "--rev", "1234567", "--name", "base"])
        self.assertEqual(code, 0)
        line = out.getvalue().strip()
        self.assertRegex(line, r"^phase43-profile: build-variant ok name=base rev=[0-9a-f]{40} "
                         r"driver=build/phase43-base/rkanoid_measure sha256=[0-9a-f]{64} "
                         r"witness=build/phase43-base/rkanoid_witness sha256=[0-9a-f]{64}$")
        self.assertNotIn(str(fix.root), line)

    def test_worktree_is_removed_after_a_configure_failure(self):
        fix = self.make(failing="--preset")
        with self.assertRaises(measure.MeasureError) as caught:
            fix.call("1234567", "base")
        self.assertEqual(caught.exception.code, "build-variant-failed")
        self.assertIn(["git", "worktree", "remove", "--force"], [c[:4] for c in fix.calls])

    def test_worktree_is_removed_after_a_build_failure(self):
        fix = self.make(failing="--build")
        with self.assertRaises(measure.MeasureError):
            fix.call("1234567", "base")
        self.assertIn(["git", "worktree", "remove"], [c[:3] for c in fix.calls])

    def test_failed_worktree_add_never_runs_remove_but_clears_the_partial_directory(self):
        fix = self.make(failing="worktree add")
        with self.assertRaises(measure.MeasureError):
            fix.call("1234567", "base")
        self.assertEqual([c[:3] for c in fix.calls if c[:2] == ["git", "worktree"]],
                         [["git", "worktree", "add"], ["git", "worktree", "prune"]])
        self.assertEqual(list((fix.root / "build").iterdir()), [])

    def test_a_failed_build_leaves_no_variant_so_the_retry_is_not_refused(self):
        for failing in ("--preset", "--build"):
            fix = self.make(failing=failing)
            with self.assertRaises(measure.MeasureError) as caught:
                fix.call("1234567", "base")
            self.assertEqual(caught.exception.code, "build-variant-failed")
            self.assertEqual(list((fix.root / "build").iterdir()), [], failing)
            fix.failing = None
            self.assertEqual(fix.call("1234567", "base")["rev"], fix.full)

    def test_debug_cache_failure_removes_the_configured_directory(self):
        fix = self.make(cache="Debug")
        with self.assertRaises(measure.MeasureError):
            fix.call("1234567", "base")
        self.assertEqual(list((fix.root / "build").iterdir()), [])

    def test_a_raising_worktree_remove_never_masks_the_build_failure(self):
        fix = self.make(failing="--build", raising="worktree remove")
        with self.assertRaises(measure.MeasureError) as caught:
            fix.call("1234567", "base")
        self.assertIn("boom", caught.exception.detail)
        self.assertNotIn("runner raised", caught.exception.detail)
        self.assertEqual(list((fix.root / "build").iterdir()), [])

    def test_a_failed_remove_after_a_good_build_is_reported_and_cleans_up(self):
        fix = self.make(failing="worktree remove")
        with self.assertRaises(measure.MeasureError) as caught:
            fix.call("1234567", "base")
        self.assertIn("worktree remove exit 1", caught.exception.detail)
        self.assertEqual(list((fix.root / "build").iterdir()), [])

    def test_success_writes_the_identity_sidecar_compare_checks(self):
        fix = self.make()
        built = fix.call("1234567", "base")
        sidecar = fix.root / "build" / "phase43-base" / profile.VARIANT_SIDECAR
        self.assertEqual(json.loads(sidecar.read_text()), {
            "schema": profile.VARIANT_SCHEMA, "rev": fix.full,
            "driver_sha256": built["driver_sha256"], "witness_sha256": built["witness_sha256"]})
        self.assertEqual(profile.read_variant_identity(
            fix.root / "build" / "phase43-base" / "rkanoid_measure")["rev"], fix.full)

    def test_bad_names_are_refused_before_any_command(self):
        fix = self.make()
        for name in ("", "Base", "a b", "a/b", "..", "../x", "a_b", "x" * 41, "-x;ls", "é"):
            with self.assertRaises(measure.MeasureError) as caught:
                fix.call("1234567", name)
            self.assertEqual(caught.exception.code, "arguments-invalid", name)
        self.assertEqual(fix.calls, [])

    def test_non_hex_or_short_revisions_are_refused(self):
        fix = self.make()
        for rev in ("main", "HEAD", "zzzzzzz", "abc", "-x", "a" * 41, "ABCDEF1", "1234567;ls"):
            with self.assertRaises(measure.MeasureError) as caught:
                fix.call(rev, "base")
            self.assertEqual(caught.exception.code, "arguments-invalid", rev)
        self.assertEqual(fix.calls, [])

    def test_existing_directories_are_refused(self):
        for suffix in ("", "-src"):
            fix = self.make()
            (fix.root / "build" / ("phase43-base" + suffix)).mkdir()
            with self.assertRaises(measure.MeasureError) as caught:
                fix.call("1234567", "base")
            self.assertEqual(caught.exception.code, "variant-exists")
            self.assertEqual(fix.calls, [])

    def test_debug_cache_is_refused_and_worktree_removed(self):
        fix = self.make(cache="Debug")
        with self.assertRaises(measure.MeasureError) as caught:
            fix.call("1234567", "base")
        self.assertEqual(caught.exception.code, "build-not-release")
        self.assertIn(["git", "worktree", "remove"], [c[:3] for c in fix.calls])
        self.assertFalse(any(c[:2] == ["cmake", "--build"] for c in fix.calls))

    def test_unresolvable_revision_stops_before_the_worktree(self):
        fix = self.make(failing="rev-parse")
        with self.assertRaises(measure.MeasureError):
            fix.call("1234567", "base")
        self.assertEqual(len(fix.calls), 1)


class CompareClassificationTests(unittest.TestCase):
    def test_compare_is_private_dependent_and_build_variant_private_free(self):
        self.assertIn("compare", profile.PRIVATE_DEPENDENT_COMMANDS)
        self.assertIn("build-variant", profile.PRIVATE_FREE_COMMANDS)

    def test_compare_help_lists_pairs(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            profile.build_parser().parse_args(["compare", "--help"])


TEST_NAME = "gates.phase43.profile.unit"
INVENTORY_ROW = TEST_NAME + " gate,unit"
ROW_BEFORE = "gates.phase41.measure.unit gate,unit"
ROW_AFTER = "gates.phase44.trace.unit gate,unit"
SCRIPT_PATH = GATES / "phase43_profile.py"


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
    if [row for row in rows if row.startswith("gates.phase43.")] != [INVENTORY_ROW]:
        return "other-phase43-row"
    return None


def check_registration(text: str) -> Optional[str]:
    """Return the first reason the cmake registration text is wrong, or None."""
    names = re.findall(r"gates\.phase43\.[A-Za-z0-9_.${}-]+", text)
    if names != [TEST_NAME] * len(names) or len(names) != 2:
        return "name-count"
    block = re.search(r"gbl_add_test\(\s*NAME " + re.escape(TEST_NAME) + r"\s+(.*?)\)\n", text, re.S)
    if block is None:
        return "not-registered"
    body = " ".join(block.group(1).split())
    for part in ("LABELS gate unit", "-B -m unittest -v test_phase43_profile",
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
        extra = text.replace(row, "gates.phase43.other.unit gate,unit\n" + row)
        cases = (("missing", text.replace(row, ""), "row-count"),
                 ("duplicated", text.replace(row, row + row), "row-count"),
                 ("out of order", "".join(swapped), "row-position"),
                 ("moved to the end", text.replace(row, "") + row, "row-position"),
                 ("another phase43 row", extra, "row-position"))
        for name, mutated, reason in cases:
            with self.subTest(case=name):
                self.assertTrue(mutated != text)
                self.assertEqual(check_inventory(mutated), reason)
        other = text.replace(rows[0], "", 1) + rows[0]
        self.assertTrue(other != text)
        self.assertEqual(check_inventory(other), "not-sorted")
        keys = [r.encode("utf-8") for r in text.splitlines()]
        self.assertEqual(keys, sorted(keys))

    def test_registration_mutations_are_refused(self):
        text = self.registration()
        props = "set_tests_properties(%s PROPERTIES TIMEOUT 60)" % TEST_NAME
        cases = (
            ("not registered", text.replace("NAME " + TEST_NAME, "NAME gates.phase43.renamed"),
             "name-count"),
            ("wrong module", text.replace("-m unittest -v test_phase43_profile",
                                          "-m unittest -v test_phase37_arm"),
             "missing--b"),
            ("wrong labels", text.replace("NAME %s\n    LABELS gate unit" % TEST_NAME,
                                          "NAME %s\n    LABELS gate" % TEST_NAME),
             "missing-labels"),
            ("timeout", text.replace(props, props.replace("60", "600")), "timeout"),
            ("second test", text + "\ngbl_add_test(NAME gates.phase43.speed.unit)\n", "name-count"),
        )
        for name, mutated, reason in cases:
            with self.subTest(case=name):
                self.assertTrue(mutated != text)
                self.assertEqual(check_registration(mutated), reason)

    def test_phase41_coupling_from_this_side(self):
        rows = self.inventory().splitlines()
        index = rows.index(ROW_BEFORE)
        self.assertEqual(rows[index + 1], INVENTORY_ROW)
        old = (GATES / "test_phase41_measure.py").read_text()
        self.assertIn('ROW_AFTER = "%s"' % INVENTORY_ROW, old)
        self.assertNotIn('ROW_AFTER = "%s"' % ROW_AFTER, old)
        text = self.registration()
        self.assertEqual(len(re.findall("phase" + "43", text)), 3)
        self.assertEqual(len(re.findall("phase" + "41", text)), 3)
        mutated = text.replace(TEST_NAME + " PROPERTIES", "gates.phase" + "41.x PROPERTIES")
        self.assertTrue(mutated != text)
        for path in (REPO / "tests").rglob("*.cmake"):
            if path.name == "ci_gates.cmake":
                continue
            body = path.read_text()
            self.assertNotIn("phase" + "43", body, path.name)
            self.assertNotIn("phase" + "41", body, path.name)

    def test_phase41_token_count_mutation_is_detected(self):
        text = self.registration()
        mutated = text.replace("# Phase 43 profile", "# phase" + "41 profile")
        self.assertTrue(mutated != text)
        self.assertEqual(len(re.findall("phase" + "41", mutated)), 4)


class NoThresholdTests(unittest.TestCase):
    def test_no_threshold_or_speedup_option_or_name(self):
        options: List[str] = []
        for action in profile.build_parser()._actions:
            if isinstance(action, argparse._SubParsersAction):
                for sub in action.choices.values():
                    for inner in sub._actions:
                        options.extend(inner.option_strings)
        self.assertTrue(options)
        for text in options:
            self.assertNotRegex(text, r"(?i)threshold|speedup")
        names = [n for n in dir(profile) if re.search(r"threshold|speedup", n, re.I)]
        self.assertEqual(names, [])

    def test_registered_test_carries_no_extras(self):
        text = (REPO / "tests" / "ci_gates.cmake").read_text()
        start = text.index("NAME " + TEST_NAME)
        end = text.index("PROPERTIES TIMEOUT 60)", start)
        region = text[start:end]
        self.assertNotIn("ENVIRONMENT", region)
        self.assertNotIn("budget", region.lower())
        self.assertEqual(len(re.findall(r"set_tests_properties\(", text[start:end + 40])), 1)
        self.assertIn("-B -m unittest -v test_phase43_profile\n", region)
        mutated = text.replace("PROPERTIES TIMEOUT 60)", "PROPERTIES ENVIRONMENT X=1 TIMEOUT 60)")
        self.assertTrue(mutated != text)
        self.assertEqual(check_registration(mutated), "timeout")
        self.assertEqual(check_registration(text), None)
        self.assertEqual(
            check_registration(text.replace("PROPERTIES TIMEOUT 60)", "PROPERTIES TIMEOUT 61)")),
            "timeout")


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

    def test_scan_pattern_detects_a_planted_api(self):
        planted = "x = y." + "remove" + "prefix(" + "'a')"
        self.assertIsNotNone(self.pattern().search(planted))
        self.assertIsNotNone(self.pattern().search("v: li" + "st[int] = []"))


PHASE43_DIR = "phases/43-in-game-profile-and-bounded-fix"
PHASE43_DECISION = ("workstreams/libretro-session-throughput/" + PHASE43_DIR + "/43-DECISION.md")


def locate_tracked_decision(planning: Path) -> Path:
    """The one tracked 43-DECISION.md, found deterministically.

    The phase directory path is the answer while the phase is active. After a milestone archive
    moves it, the record is the single distinct file at <anything>/phases/<phase dir>/ under
    the planning root; identical archived copies are tolerated, different ones are an error."""
    primary = planning / PHASE43_DECISION
    if primary.is_file():
        return primary
    found = sorted(path for path in planning.glob("**/" + PHASE43_DIR + "/43-DECISION.md")
                   if path.is_file())
    if not found:
        raise AssertionError("no 43-DECISION.md at %s or in a phase archive" % PHASE43_DECISION)
    if len({path.read_bytes() for path in found}) != 1:
        raise AssertionError("archived 43-DECISION.md copies differ: %s" % ", ".join(
            str(path.relative_to(planning)) for path in found))
    return found[0]


class PreviewLayoutPinTests(unittest.TestCase):
    """reset/assign split the preview at fixed fields; the build must pin that order (WR-02), and
    the public header must state the unspecified row-capture tail (WR-01)."""

    def test_machine_source_pins_the_field_order_and_header_documents_the_tail(self):
        source = (REPO / "src/machine.c").read_text()
        head = source[:source.index("void gbl_machine_time_preview_reset(")]
        asserts = re.findall(r"_Static_assert\(.*?\);", head[head.rindex("reset and assign split"):],
                             re.S)
        self.assertEqual(len(asserts), 3)
        joined = " ".join(asserts)
        for field in ("ppu_row_capture_count", "ppu_row_captures", "ppu_memory_write_count"):
            self.assertIn("offsetof(gbl_machine_time_preview, %s)" % field, joined)
        header = " ".join((REPO / "include/gamebloke/gamebloke.h").read_text().split())
        self.assertGreaterEqual(header.count("are unspecified"), 2)
        self.assertIn("count-bounded", header)


class LocateDecisionTests(unittest.TestCase):
    def make(self, *relatives: str, texts: Optional[List[str]] = None) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        planning = Path(tmp.name)
        for index, relative in enumerate(relatives):
            path = planning / relative
            path.parent.mkdir(parents=True)
            path.write_text(texts[index] if texts else "record")
        return planning

    def test_the_phase_directory_path_wins_over_archived_copies(self):
        archive = "milestones/v1/" + PHASE43_DIR + "/43-DECISION.md"
        planning = self.make(PHASE43_DECISION, archive, texts=["live", "old"])
        self.assertEqual(locate_tracked_decision(planning), planning / PHASE43_DECISION)

    def test_an_unrelated_43_decision_elsewhere_is_ignored(self):
        planning = self.make(PHASE43_DECISION, "notes/43-DECISION.md", "other/43-DECISION.md")
        self.assertEqual(locate_tracked_decision(planning), planning / PHASE43_DECISION)

    def test_archive_fallback_picks_the_single_or_identical_files(self):
        one = self.make("milestones/v1/" + PHASE43_DIR + "/43-DECISION.md")
        self.assertTrue(locate_tracked_decision(one).is_file())
        twins = self.make("milestones/v1/" + PHASE43_DIR + "/43-DECISION.md",
                          "milestones/v2/" + PHASE43_DIR + "/43-DECISION.md")
        self.assertTrue(locate_tracked_decision(twins).is_file())

    def test_missing_or_conflicting_archives_are_refused(self):
        empty = self.make()
        with self.assertRaises(AssertionError):
            locate_tracked_decision(empty)
        differing = self.make("milestones/v1/" + PHASE43_DIR + "/43-DECISION.md",
                              "milestones/v2/" + PHASE43_DIR + "/43-DECISION.md",
                              texts=["a", "b"])
        with self.assertRaises(AssertionError):
            locate_tracked_decision(differing)

    def test_the_real_tree_resolves_to_the_phase_directory(self):
        planning_guard.require_planning()
        self.assertEqual(locate_tracked_decision(REPO / ".planning"),
                         REPO / ".planning" / PHASE43_DECISION)


class TrackedDecisionTests(unittest.TestCase):
    """Validates the real tracked 43-DECISION.md hermetically (no private/ and no host tool)."""

    @classmethod
    def setUpClass(cls) -> None:
        planning_guard.require_planning()
        cls.text = locate_tracked_decision(REPO / ".planning").read_text()

    def refused(self, code: str, text: str) -> None:
        self.assertNotEqual(text, self.text)
        with self.assertRaises(measure.MeasureError) as caught:
            profile.validate_decision(text, REPO)
        self.assertEqual(caught.exception.code, code, caught.exception.detail)

    def test_tracked_record_validates_and_fields_agree(self):
        result = profile.validate_decision(self.text, REPO)
        fields = dict(line.split(": ", 1) for line in self.text.split("---")[1].strip().split("\n")
                      if ": " in line)
        self.assertEqual(result["verdict"], fields["verdict"])
        promoted = ",".join(result["promoted"]) if result["promoted"] else "none"
        self.assertEqual(promoted, fields["promoted_leaves"])
        self.assertEqual(fields["prof03"], "triggered" if result["promoted"] else "not-triggered")
        self.assertGreaterEqual(result["captures"], 2)

    def test_flipped_verdict_is_refused(self):
        verdict = re.search(r"^verdict: (promote|no-cheap-win)$", self.text, re.M).group(1)
        other = "no-cheap-win" if verdict == "promote" else "promote"
        self.refused("decision-verdict-mismatch",
                     self.text.replace("verdict: " + verdict, "verdict: " + other, 1))

    def test_altered_count_is_refused(self):
        # The record stores one decimal, so a count change of one is only visible on a row
        # whose rounded percent flips; pick such a row (a stored count alone cannot hide).
        pattern = re.compile(r"^\| (\S+) \| (\S+) \| (capture-\d+) \| (\d+) \| (\d+) \| ", re.M)
        for match in pattern.finditer(self.text):
            count, total = int(match.group(4)), int(match.group(5))
            if profile.format_percent(count + 1, total) != profile.format_percent(count, total):
                old = match.group(0)
                new = old.replace("| %d | %d | " % (count, total),
                                  "| %d | %d | " % (count + 1, total), 1)
                self.refused("decision-percent-mismatch", self.text.replace(old, new, 1))
                return
        self.fail("no leaf row whose percent flips on a count change of one")

    def test_altered_percent_is_refused(self):
        match = re.search(r"^(\| .* \| capture-\d+ \| \d+ \| \d+ \| )(\d+)\.(\d) \|$", self.text,
                          re.M)
        old = match.group(0)
        new = "%s%s.%d |" % (match.group(1), match.group(2), (int(match.group(3)) + 1) % 10)
        self.refused("decision-percent-mismatch", self.text.replace(old, new, 1))

    def test_deleted_claim_line_is_refused(self):
        lines = [line for line in self.text.split("\n") if not line.startswith("claim: ")]
        self.refused("decision-claim-missing", "\n".join(lines))


class DocsTests(unittest.TestCase):
    """Claim-ceiling guard for the In-game profile section of docs/verification.md.

    This is a conservative guard, not a prose grader: it checks the fixed headings, the verbatim
    claim sentence, that each sentence naming a forbidden claim word is negated, that documented
    subcommands exist in the parser, and that the stated verdict and promoted leaves equal the
    tracked decision record. It reads repository files only (no private/ and no host tool).
    """

    HEADINGS = ("Profile claim ceiling", "Profile window and method", "How to run the profile",
                "Decision record", "Bounded fix outcome", "Profile CI scope",
                "Dated capture (Phase 55)")
    NEGATION = re.compile(r"\b(no|not|never|without|nothing|neither)\b", re.I)
    ALWAYS = ("capture", "validate-receipt", "decide", "validate-decision", "prof03-gate")
    NOT_TRIGGERED = ("PROF-03 was not triggered: no leaf cleared 20 percent of sampled time in "
                     "every capture.")
    NO_CHANGE = "no code change was made"

    @classmethod
    def setUpClass(cls) -> None:
        planning_guard.require_planning()
        text = (REPO / "docs/verification.md").read_text()
        cls.section = cls.extract(text)
        record = locate_tracked_decision(REPO / ".planning").read_text()
        cls.verdict = re.search(r"^verdict: (promote|no-cheap-win)$", record, re.M).group(1)
        promoted = re.search(r"^promoted_leaves: (.*)$", record, re.M).group(1)
        cls.leaves = [] if promoted == "none" else [
            part.split(" (in ")[0].strip() for part in promoted.split(",")]

    @staticmethod
    def extract(text: str) -> str:
        if len(re.findall(r"^## In-game profile$", text, re.M)) != 1:
            raise AssertionError("expected exactly one In-game profile heading")
        return re.search(r"^## In-game profile$.*?(?=^## |\Z)", text, re.M | re.S).group(0)

    @staticmethod
    def flatten(section: str) -> str:
        return " ".join(section.replace("> ", " ").replace("`", "").split())

    @staticmethod
    def sentences(section: str) -> List[str]:
        blocks: List[str] = []
        current: List[str] = []
        in_code = False
        for line in section.split("\n"):
            if line.startswith("```"):
                in_code = not in_code
                continue
            if in_code:
                continue
            starts = line.startswith(("- ", "| ", "#"))
            if not line.strip() or starts:
                if current:
                    blocks.append(" ".join(current))
                current = [] if not line.strip() else [line.strip()]
            else:
                current.append(line.strip().lstrip("> ").strip())
        if current:
            blocks.append(" ".join(current))
        out: List[str] = []
        for block in blocks:
            out.extend(part for part in re.split(r"(?<=[.!?])\s+", block) if part)
        return out

    @classmethod
    def check(cls, section: str, verdict: str, leaves: List[str]) -> str:
        """Return an empty string when the section passes, else the first refusal code."""
        positions = [section.find("\n### %s\n" % heading) for heading in cls.HEADINGS]
        if min(positions) < 0 or positions != sorted(positions):
            return "docs-heading"
        if section.count("\n### ") != len(cls.HEADINGS):
            return "docs-heading"
        flat = cls.flatten(section)
        if profile.CLAIM not in flat:
            return "docs-claim-missing"
        if "gates.phase43.profile.unit" not in section:
            return "docs-ci-scope"
        if re.search(r"/Us" + r"ers/|/ho" + r"me/|@[A-Za-z0-9.-]+\.[a-z]{2,}|ghp_|AKIA", section):
            return "docs-private-text"
        for sentence in cls.sentences(section):
            if profile.FORBIDDEN_CLAIM_WORDS.search(sentence) is None:
                continue
            if cls.NEGATION.search(sentence) is None and \
                    profile.CLAIM not in sentence.replace("`", ""):
                return "docs-claim-overreach"
        parser = profile.build_parser()
        real = set(next(a for a in parser._actions
                        if isinstance(a, argparse._SubParsersAction)).choices)
        documented = set(re.findall(r"phase43_profile\.py ([a-z][a-z0-9-]*)", section))
        if not documented <= real or not set(cls.ALWAYS) <= documented:
            return "docs-subcommand"
        both = {"compare", "build-variant"}
        if verdict == "no-cheap-win":
            if documented & both:
                return "docs-subcommand"
        elif not both <= documented:
            return "docs-subcommand"
        stated = re.search(r"^Recorded verdict: (\S+)\.$", section, re.M)
        if stated is None or stated.group(1) != verdict:
            return "docs-verdict"
        listed = re.search(r"^Promoted leaves: (.*)\.$", section, re.M)
        names = [] if listed is None else re.findall(r"`([^`]+)`", listed.group(1))
        if (listed is None) or sorted(names) != sorted(leaves) or (not leaves and "none" not in
                                                                    listed.group(1)):
            return "docs-verdict"
        if verdict == "no-cheap-win":
            if cls.NOT_TRIGGERED not in flat:
                return "docs-prof03"
        else:
            if "PROF-03 was triggered" not in flat or not all(leaf in section for leaf in leaves):
                return "docs-prof03"
            if cls.NO_CHANGE in flat.lower() or "PROF-03 was not triggered" in flat:
                return "docs-prof03"  # a promote outcome cannot claim no change or no trigger
        return ""

    def test_real_section_passes(self):
        self.assertEqual(self.check(self.section, self.verdict, self.leaves), "")

    def test_headings_in_order_and_claim_verbatim(self):
        positions = [self.section.find("\n### %s\n" % heading) for heading in self.HEADINGS]
        self.assertEqual(positions, sorted(positions))
        self.assertTrue(all(pos > 0 for pos in positions))
        self.assertIn(profile.CLAIM, self.flatten(self.section))

    def test_names_ci_scope_and_states_no_threshold(self):
        self.assertIn("gates.phase43.profile.unit", self.section)
        self.assertRegex(self.section, r"no speed threshold")

    def test_documented_subcommands_exist_in_the_parser(self):
        parser = profile.build_parser()
        real = set(next(a for a in parser._actions
                        if isinstance(a, argparse._SubParsersAction)).choices)
        documented = set(re.findall(r"phase43_profile\.py ([a-z][a-z0-9-]*)", self.section))
        self.assertTrue(documented <= real, documented - real)
        self.assertTrue(set(self.ALWAYS) <= documented)

    def test_verdict_and_leaves_equal_the_tracked_record(self):
        self.assertIn("Recorded verdict: %s." % self.verdict, self.section)
        for leaf in self.leaves:
            self.assertIn("`%s`" % leaf, self.section)

    def mutated(self, old: str, new: str) -> str:
        self.assertIn(old, self.section)
        return self.section.replace(old, new, 1)

    def refused(self, code: str, text: str, verdict: Optional[str] = None,
                leaves: Optional[List[str]] = None) -> None:
        got = self.check(text, self.verdict if verdict is None else verdict,
                         self.leaves if leaves is None else leaves)
        self.assertEqual(got, code)

    def test_invented_subcommand_is_refused(self):
        self.refused("docs-subcommand",
                     self.section + "\nRun `python3 -B tests/gates/phase43_profile.py ghost`.\n")

    def test_documenting_compare_in_no_cheap_win_record_is_refused(self):
        self.refused("docs-subcommand", self.section, verdict="no-cheap-win", leaves=[])

    def test_unnegated_forbidden_claim_words_are_refused(self):
        self.refused("docs-claim-overreach",
                     self.section + "\nThe profile shows real-time playability.\n")
        self.refused("docs-claim-overreach",
                     self.section + "\nHosted runner variance is known.\n")

    def test_negated_forbidden_word_is_accepted(self):
        self.assertEqual(self.check(
            self.section + "\nThere is no frontend claim.\n", self.verdict, self.leaves), "")

    def test_changed_verdict_is_refused(self):
        other = "no-cheap-win" if self.verdict == "promote" else "promote"
        self.refused("docs-verdict", self.mutated("Recorded verdict: %s." % self.verdict,
                                                  "Recorded verdict: %s." % other))

    def test_changed_promoted_leaves_are_refused(self):
        self.refused("docs-verdict", self.section, leaves=self.leaves[:-1] + ["invented_leaf"])

    def test_deleted_heading_is_refused(self):
        self.refused("docs-heading", self.mutated("### Profile CI scope\n", ""))

    def test_removed_claim_sentence_is_refused(self):
        flat = self.section.replace("> ", "")
        start = flat.index("this fixture only")
        end = flat.index("hosted-runner claim") + len("hosted-runner claim")
        self.refused("docs-claim-missing", flat[:start] + "see the record" + flat[end:])

    def test_home_path_is_refused(self):
        self.refused("docs-private-text", self.section + "\nSample at " + HOME_LIKE + ".\n")

    def test_promote_outcome_cannot_claim_no_code_change_or_no_trigger(self):
        self.assertEqual(self.check(self.section, "promote", self.leaves), "")
        for sentence in ("PROF-03 was not triggered: no code change was made.",
                         "No code change was made."):
            self.refused("docs-prof03", self.section + "\n" + sentence + "\n",
                         verdict="promote")

    def test_no_cheap_win_prose_makes_no_claim_about_code_changes(self):
        self.assertNotIn(self.NO_CHANGE, self.NOT_TRIGGERED.lower())

    def test_removed_prof03_sentence_is_refused(self):
        self.refused("docs-prof03", self.mutated("PROF-03 was triggered", "PROF-03 ran"))


if __name__ == "__main__":
    unittest.main()
