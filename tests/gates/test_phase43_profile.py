"""Hermetic tests for the Phase 43 in-game profile harness.

No private/ evidence, build, real sample(1), dwarfdump, ps or driver is needed. Every host
tool path is replaced for the whole module by a path that does not exist, so a missed patch
fails closed instead of running a real tool. Synthetic report text builds any home-like path
from concatenated fragments, so this file carries no home-directory literal.
"""
from __future__ import annotations

import datetime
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


if __name__ == "__main__":
    unittest.main()
