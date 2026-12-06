"""Hermetic tests for the Phase 43 in-game profile harness.

No private/ evidence, build, real sample(1), dwarfdump, ps or driver is needed. Every host
tool path is replaced for the whole module by a path that does not exist, so a missed patch
fails closed instead of running a real tool. Synthetic report text builds any home-like path
from concatenated fragments, so this file carries no home-directory literal.
"""
from __future__ import annotations

import contextlib
import datetime
import io
import json
import os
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


if __name__ == "__main__":
    unittest.main()
