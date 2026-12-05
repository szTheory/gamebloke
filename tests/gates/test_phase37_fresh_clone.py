"""Fresh-clone contract: gates that need ignored private/ evidence refuse cleanly."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import phase37_arm as arm
import phase37_compare as compare

GATES = Path(__file__).resolve().parent
SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
ZEROS = "0" * 40
ARM = "tests/gates/phase37_arm.py"
CMP = "tests/gates/phase37_compare.py"

ARM_ARGS = ["--bin", "B", "--build-dir", "build/x", "--receipt", "build/x/r.json"]
ROWS = (
    ("arm preflight", [sys.executable, "-B", ARM, "preflight"]),
    ("arm admitted", [sys.executable, "-B", ARM, "admitted", *ARM_ARGS]),
    ("arm fast", [sys.executable, "-B", ARM, "fast", *ARM_ARGS]),
    ("arm measure-cost", [sys.executable, "-B", ARM, "measure-cost",
                          "--baseline-ref", ZEROS, "--receipt", "build/x/cost.json"]),
    ("compare preflight", [sys.executable, "-B", CMP, "preflight", "--self-test"]),
    ("compare collect", [sys.executable, "-B", CMP, "collect"]),
    ("compare collect --smoke", [sys.executable, "-B", CMP, "collect", "--smoke"]),
    ("compare ci-selector-check", [sys.executable, "-B", CMP, "ci-selector-check"]),
    ("compare validate", [sys.executable, "-B", CMP, "validate",
                          "--receipt", "private/x/comparison.json"]),
    ("verify-phase37-fast.sh", ["sh", "scripts/verify-phase37-fast.sh"]),
)
ARM_DEPENDENT_ROWS = {"preflight", "admitted", "fast", "measure-cost"}
COMPARE_DEPENDENT_ROWS = {"preflight", "collect", "ci-selector-check", "validate"}


def make_private(root: Path, skip=None):
    paths = {
        "receipt": root / "private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json",
        "manifest": root / "private/phase35-matched-release-baseline/evidence/source-supplement-manifest.json",
        "supplement": root / "private/phase35-matched-release-baseline/evidence/source-supplement",
        "patch": root / "private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch",
    }
    for key, path in paths.items():
        if key == skip:
            continue
        if key == "supplement":
            path.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}")
    return paths


def child_env():
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


class CliRefusalTests(unittest.TestCase):
    def test_every_dependent_command_refuses_without_private(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tests/gates").mkdir(parents=True)
            (root / "scripts").mkdir()
            for name in ("phase35_benchmark.py", "phase36_profile.py",
                         "phase37_arm.py", "phase37_compare.py"):
                shutil.copy2(GATES / name, root / "tests/gates" / name)
            shutil.copy2(SCRIPTS / "verify-phase37-fast.sh", root / "scripts")
            for label, argv in ROWS:
                with self.subTest(command=label):
                    done = subprocess.run(argv, cwd=root, capture_output=True, text=True,
                                          timeout=60, env=child_env())
                    self.assertEqual(done.returncode, 2, done.stderr)
                    self.assertIn("private-evidence-missing", done.stderr)
                    self.assertIn("local-only", done.stderr)
                    self.assertEqual(done.stdout, "")
                    self.assertNotIn("Traceback", done.stderr)
                    self.assertFalse((root / "private").exists())
                    self.assertFalse((root / "build").exists())

    def test_cli_table_covers_every_dependent_command(self):
        arm_rows = {a[3] for label, a in ROWS if label.startswith("arm ")}
        compare_rows = {a[3] for label, a in ROWS if label.startswith("compare ")}
        self.assertEqual(arm_rows, ARM_DEPENDENT_ROWS)
        self.assertEqual(compare_rows, COMPARE_DEPENDENT_ROWS)


def subcommands(parser):
    for action in parser._actions:
        choices = getattr(action, "choices", None)
        if isinstance(choices, dict):
            return set(choices)
    raise AssertionError("no subcommands")


class ClassificationTests(unittest.TestCase):
    def test_every_subcommand_is_classified(self):
        dependent, free = arm.PRIVATE_DEPENDENT_COMMANDS, arm.PRIVATE_FREE_COMMANDS
        self.assertEqual(subcommands(arm.build_parser()), set(dependent) | set(free))
        self.assertFalse(set(dependent) & set(free))
        self.assertEqual(set(dependent), ARM_DEPENDENT_ROWS)
        self.assertEqual(subcommands(compare.build_parser()),
                         set(compare.PRIVATE_DEPENDENT_COMMANDS))
        self.assertEqual(set(compare.PRIVATE_DEPENDENT_COMMANDS), COMPARE_DEPENDENT_ROWS)


def guard_detail(module, error, root):
    with mock.patch.object(module, "ROOT", root):
        try:
            module.require_private_evidence(root)
        except error as exc:
            return exc
    return None


class SharedContractTests(unittest.TestCase):
    def test_arm_and_compare_share_one_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(arm.private_evidence_paths(root),
                             compare.private_evidence_paths(root))
            a = guard_detail(arm, arm.ArmError, root)
            c = guard_detail(compare, compare.CompareError, root)
            self.assertIsNotNone(a)
            self.assertIsNotNone(c)
            self.assertEqual(a.code, "private-evidence-missing")
            self.assertEqual(c.code, "private-evidence-missing")
            self.assertEqual(a.detail, c.detail)
            self.assertTrue(a.detail.startswith("private evidence missing:"))
            self.assertIn("local-only", a.detail)

    def test_complete_fixture_passes_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_private(root)
            self.assertIsNone(arm.require_private_evidence(root))
            self.assertIsNone(compare.require_private_evidence(root))
        for skip in ("receipt", "manifest", "supplement", "patch"):
            with self.subTest(missing=skip), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                paths = make_private(root, skip=skip)
                with self.assertRaises(arm.ArmError) as a:
                    arm.require_private_evidence(root)
                with self.assertRaises(compare.CompareError) as c:
                    compare.require_private_evidence(root)
                self.assertIn(str(paths[skip]), a.exception.detail)
                self.assertIn(str(paths[skip]), c.exception.detail)


class LeakedRefusalTests(unittest.TestCase):
    def test_leaked_refusal_is_not_a_traceback(self):
        class Shaped(Exception):
            code = "x-code"
            detail = "x detail"

        with mock.patch.object(arm, "test_self", side_effect=Shaped("x-code: x detail")):
            with mock.patch("sys.stderr") as err:
                self.assertEqual(arm.main(["self-test"]), 2)
            written = "".join(c.args[0] for c in err.write.call_args_list)
            self.assertIn("refused", written)
        with mock.patch.object(arm, "test_self", side_effect=RuntimeError("bug")):
            with self.assertRaises(RuntimeError):
                arm.main(["self-test"])


class LaneGuardFreeTests(unittest.TestCase):
    def test_lane_stays_guard_free(self):
        self.assertIn("lane", arm.PRIVATE_FREE_COMMANDS)
        self.assertNotIn("lane", arm.PRIVATE_DEPENDENT_COMMANDS)
        refuse = arm.ArmError("preflight", "private-evidence-missing", "forced")
        with mock.patch.object(arm, "require_private_evidence", side_effect=refuse), \
                mock.patch.object(arm, "run_lane") as lane:
            self.assertEqual(arm.main(["lane", "--receipt", "build/x/lane.json"]), 0)
            self.assertEqual(lane.call_count, 1)
            with mock.patch("sys.stderr"):
                self.assertEqual(arm.main(["admitted", *ARM_ARGS]), 2)


if __name__ == "__main__":
    unittest.main()
