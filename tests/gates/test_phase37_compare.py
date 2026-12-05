import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import phase37_compare


class PairIdentityTests(unittest.TestCase):
    def test_pair_rejects_reused_driver_record_identity(self):
        raw = {
            "work": {"frames": 120, "applied_input": [{"operation": 0, "pressed_mask": 0}]},
            "video": {"sha256": "a" * 64},
            "audio": {"applicable": False},
            "callbacks": {"video_frames": 0},
        }
        samples = [
            {"sample_id": "baseline-01", "variant": "baseline", "record_id": "reused-record",
             "launch_start_mono_ns": 10, "completion_mono_ns": 20, "raw_record": raw},
            {"sample_id": "candidate-02", "variant": "candidate", "record_id": "reused-record",
             "launch_start_mono_ns": 21, "completion_mono_ns": 30, "raw_record": raw},
        ]

        with self.assertRaises(phase37_compare.CompareError) as caught:
            phase37_compare.verify_pair(samples)

        self.assertEqual("reused-sample", caught.exception.code)


class VersionProbeTests(unittest.TestCase):
    class Runner:
        def __init__(self, result):
            self.result = result

        def run_bounded(self, *_args, **_kwargs):
            return self.result

    def test_version_probe_reads_stdout_after_return_code(self):
        runner = self.Runner((0, b"cmake version 4.4.3\n", b"", 0.01))
        version = phase37_compare.checked_command_version(
            runner, ["cmake", "--version"], "CMake", float("inf"))
        self.assertEqual("cmake version 4.4.3", version)

    def test_version_probe_rejects_nonzero_exit(self):
        runner = self.Runner((1, b"", b"missing tool", 0.01))
        with self.assertRaises(phase37_compare.CompareError) as caught:
            phase37_compare.checked_command_version(
                runner, ["cmake", "--version"], "CMake", float("inf"))
        self.assertEqual("ci-test-build-identity", caught.exception.code)


class CTestSelectorFileTests(unittest.TestCase):
    def test_selector_file_is_exact_and_shared_by_preview_and_execution(self):
        with tempfile.TemporaryDirectory(prefix="gamebloke-phase37-selector-") as tmp:
            run_dir = Path(tmp)
            selector = phase37_compare.write_ci_selector_file(run_dir)
            selector_path = run_dir / selector["path"]
            expected = ("\n".join(phase37_compare.CI_EXPLICIT_TEST_NAMES) + "\n").encode()
            self.assertEqual(expected, selector_path.read_bytes())
            self.assertEqual(phase37_compare.sha_bytes(expected), selector["sha256"])
            build = Path("/private/tmp/gamebloke-phase37-selector/build")
            preview = phase37_compare.ci_test_preview_argv(build, selector_path)
            execution = phase37_compare.ci_test_execution_argv(
                build, selector_path, run_dir / "ci-tests.xml")
            self.assertEqual(preview[preview.index("--tests-from-file") + 1],
                             execution[execution.index("--tests-from-file") + 1])
            self.assertEqual(selector_path.as_posix(),
                             preview[preview.index("--tests-from-file") + 1])

    def test_preview_rejects_result_masking_properties_on_selected_tests(self):
        valid = {"tests": [
            {"name": name, "properties": []}
            for name in phase37_compare.CI_EFFECTIVE_TEST_NAMES
        ]}
        self.assertEqual(
            [row["name"] for row in valid["tests"]],
            phase37_compare.verify_ci_test_preview(json.dumps(valid).encode()),
        )

        mutations = (
            ("WILL_FAIL", True),
            ("PASS_REGULAR_EXPRESSION", ["false pass"]),
            ("SKIP_REGULAR_EXPRESSION", ["skip test"]),
            ("SKIP_RETURN_CODE", 77),
        )
        for property_name, value in mutations:
            with self.subTest(property=property_name):
                mutated = copy.deepcopy(valid)
                mutated["tests"][0]["properties"].append(
                    {"name": property_name, "value": value})
                with self.assertRaises(phase37_compare.CompareError) as caught:
                    phase37_compare.verify_ci_test_preview(json.dumps(mutated).encode())
                self.assertEqual("ci-test-result-masking-property", caught.exception.code)

    def test_preview_rejects_malformed_selected_properties(self):
        for properties in (None, [{"name": "DISABLED"}],
                           [{"name": "DISABLED", "value": False},
                            {"name": "DISABLED", "value": True}]):
            with self.subTest(properties=properties):
                preview = {"tests": [
                    {"name": name, "properties": []}
                    for name in phase37_compare.CI_EFFECTIVE_TEST_NAMES
                ]}
                preview["tests"][0]["properties"] = properties
                with self.assertRaises(phase37_compare.CompareError):
                    phase37_compare.verify_ci_test_preview(json.dumps(preview).encode())


class CTestRoutePreviewTests(unittest.TestCase):
    def setUp(self):
        self.build_root = Path("/private/tmp/gamebloke-phase37-route-selector/build/phase35-release")
        self.run_dir = Path("/private/tmp/gamebloke-phase37-route-selector/run")
        self.variant = "baseline"

    def preview_bytes(self, properties):
        return json.dumps({"tests": [{
            "name": phase37_compare.ADMITTED_ROUTE_NAMES[0],
            "properties": properties,
        }]}).encode()

    def selection_record(self, stdout):
        name = phase37_compare.ADMITTED_ROUTE_NAMES[0]
        return {
            "argv": phase37_compare.route_test_preview_argv(self.build_root),
            "exit_status": 0,
            "selected_tests": [name],
            "registered_count": 1,
            "logs": {
                "stdout_path": f"{self.variant}-route-selection.stdout",
                "stdout_sha256": phase37_compare.sha_bytes(stdout),
                "stdout_size": len(stdout),
                "stderr_path": f"{self.variant}-route-selection.stderr",
                "stderr_sha256": phase37_compare.sha_bytes(b""),
                "stderr_size": 0,
            },
        }

    def test_retained_route_preview_rejects_result_masking_properties(self):
        valid = self.preview_bytes([])
        selection = self.selection_record(valid)
        parsed = phase37_compare.validate_route_selection_preview(
            selection, valid, b"", self.build_root, self.variant)
        self.assertEqual([phase37_compare.ADMITTED_ROUTE_NAMES[0]], parsed["selected_tests"])

        mutations = (
            ("WILL_FAIL", True),
            ("PASS_REGULAR_EXPRESSION", ["false pass"]),
            ("SKIP_REGULAR_EXPRESSION", ["skip test"]),
            ("SKIP_RETURN_CODE", 77),
        )
        for property_name, value in mutations:
            with self.subTest(property=property_name):
                altered = self.preview_bytes([{"name": property_name, "value": value}])
                altered_record = self.selection_record(altered)
                with self.assertRaises(phase37_compare.CompareError) as caught:
                    phase37_compare.validate_route_selection_preview(
                        altered_record, altered, b"", self.build_root, self.variant)
                self.assertEqual("ctest-result-masking-property", caught.exception.code)

    def test_retained_route_preview_rejects_malformed_selected_properties(self):
        for properties in (None, [{"name": "DISABLED"}],
                           [{"name": "DISABLED", "value": False},
                            {"name": "DISABLED", "value": True}]):
            with self.subTest(properties=properties):
                altered = self.preview_bytes(properties)
                altered_record = self.selection_record(altered)
                with self.assertRaises(phase37_compare.CompareError):
                    phase37_compare.validate_route_selection_preview(
                        altered_record, altered, b"", self.build_root, self.variant)


class PrivateGuardTests(unittest.TestCase):
    def test_compare_guard_refuses_missing_private(self):
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaises(phase37_compare.CompareError) as ctx:
                phase37_compare.require_private_evidence(Path(empty))
        self.assertEqual(ctx.exception.code, "private-evidence-missing")
        self.assertTrue(ctx.exception.detail.startswith("private evidence missing:"))
        self.assertIn("local-only", ctx.exception.detail)

    def test_compare_guard_passes_on_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path, is_dir in phase37_compare.private_evidence_paths(root):
                if is_dir:
                    path.mkdir(parents=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("{}")
            self.assertIsNone(phase37_compare.require_private_evidence(root))

    def test_main_guard_precedes_module_load(self):
        with tempfile.TemporaryDirectory() as empty, \
                mock.patch.object(phase37_compare, "ROOT", Path(empty)), \
                mock.patch.object(phase37_compare, "modules",
                                  side_effect=AssertionError("modules loaded before guard")) as mods, \
                mock.patch.object(sys, "argv", ["phase37_compare.py", "collect"]), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(phase37_compare.main(), 2)
        mods.assert_not_called()
        self.assertIn("private-evidence-missing", err.getvalue())

    def test_main_module_load_failure_is_a_refusal_not_a_traceback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for path, is_dir in phase37_compare.private_evidence_paths(root):
                if is_dir:
                    path.mkdir(parents=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("{}")
            with mock.patch.object(phase37_compare, "ROOT", root), \
                    mock.patch.object(phase37_compare, "modules", side_effect=RuntimeError("boom")), \
                    mock.patch.object(sys, "argv", ["phase37_compare.py", "collect"]), \
                    contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(phase37_compare.main(), 2)
        self.assertIn("boom", err.getvalue())


if __name__ == "__main__":
    unittest.main()
