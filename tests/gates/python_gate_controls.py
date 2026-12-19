#!/usr/bin/env python3
"""Mutation controls for the Python gate unit tests (GATE-01).

Copies the gate modules into a scratch tree, applies one exact-count mutation,
runs the unit tests there and passes only when they fail for the named reason.
Tracked files are never modified. Stdlib only.
"""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Files copied into every case tree (mirroring repo paths). Missing globs are skipped.
COPY_GLOBS = (
    "tests/gates/phase35_benchmark.py",
    "tests/gates/phase36_profile.py",
    "tests/gates/phase37_arm.py",
    "tests/gates/phase37_compare.py",
    "tests/gates/test_phase37_*.py",
    "scripts/verify-phase37-fast.sh",
    # The diagnostics-retention test reads the tracked lane inventories.
    "tests/inventory/*.txt",
)

# Unittest targets for the unmutated copy; later plans extend this tuple.
CLEAN_TARGETS = ("test_phase37_arm", "test_phase37_compare", "test_phase37_fresh_clone",
                 "test_phase37_receipts")

ARM_ANCHOR = ('LIVE_UNCHECKED = frozenset({"AGENTS.md", "tests/inventory/ci.txt",\n'
              '                            "adapters/libretro/gamebloke_libretro.c"})')
COMPARE_ANCHOR = 'refuse("ci-test-result-masking-property", f"{name}: {prop_name}")'
GUARD_ANCHOR = "def require_private_evidence(root: Path) -> None:"
SCHEMA_ANCHOR = 'if doc.get("schema") != RECEIPT_SCHEMAS[kind]:'
STALE_ANCHOR = "if actual_sha != recorded_sha:"

# case -> dict(file, anchor, replacement, targets, expect)
CASES = {
    "clean_copy": {
        "file": None,
        "anchor": None,
        "replacement": None,
        "targets": CLEAN_TARGETS,
        "expect": (),
    },
    "broken_arm": {
        "file": "tests/gates/phase37_arm.py",
        "anchor": ARM_ANCHOR,
        "replacement": ('LIVE_UNCHECKED = frozenset({"AGENTS.md", "tests/inventory/ci.txt",\n'
                        '                            "adapters/libretro/gamebloke_libretro.c", "CMakeLists.txt"})'),
        "targets": ("test_phase37_arm",),
        "expect": (
            "test_widening_guard",
            "test_cmakelists_is_the_build_relevant_negative_control",
        ),
    },
    "broken_compare": {
        "file": "tests/gates/phase37_compare.py",
        "anchor": COMPARE_ANCHOR,
        "replacement": "pass",
        "targets": ("test_phase37_compare",),
        "expect": ("test_preview_rejects_result_masking_properties_on_selected_tests",),
    },
    "broken_guard": {
        "file": "tests/gates/phase37_arm.py",
        "anchor": GUARD_ANCHOR,
        "replacement": GUARD_ANCHOR + "\n    return",
        "targets": ("test_phase37_fresh_clone", "test_phase37_arm.GuardTests"),
        "expect": (
            "test_every_dependent_command_refuses_without_private",
            "test_arm_guard_refuses_missing_private",
        ),
    },
    "broken_compare_guard": {
        "file": "tests/gates/phase37_compare.py",
        "anchor": GUARD_ANCHOR,
        "replacement": GUARD_ANCHOR + "\n    return",
        "targets": ("test_phase37_compare.PrivateGuardTests",),
        "expect": ("test_compare_guard_refuses_missing_private",),
    },
    "broken_validate_schema": {
        "file": "tests/gates/phase37_arm.py",
        "anchor": SCHEMA_ANCHOR,
        "replacement": "if False and " + SCHEMA_ANCHOR[len("if "):],
        "targets": ("test_phase37_receipts",),
        "expect": ("test_wrong_schema_each_kind_pair_rejected",),
    },
    "broken_validate_stale": {
        "file": "tests/gates/phase37_arm.py",
        "anchor": STALE_ANCHOR,
        "replacement": "if False and " + STALE_ANCHOR[len("if "):],
        "targets": ("test_phase37_receipts",),
        "expect": ("test_stale_retained_report_bytes_rejected",),
    },
}

TIMEOUT = 100


def usage(message):
    print(message, file=sys.stderr)
    print("usage: python_gate_controls.py --case {%s} --scratch DIR" % ",".join(sorted(CASES)),
          file=sys.stderr)
    return 2


def copy_tree(case_dir):
    for pattern in COPY_GLOBS:
        for src in sorted(glob.glob(os.path.join(ROOT, pattern))):
            rel = os.path.relpath(src, ROOT)
            dst = os.path.join(case_dir, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)


def mutate(case_dir, spec):
    path = os.path.join(case_dir, spec["file"])
    with open(path, encoding="utf-8") as handle:
        text = handle.read()
    if text.count(spec["anchor"]) != 1:
        print("mutate: no-match (%s: anchor count %d)" % (spec["file"], text.count(spec["anchor"])))
        return False
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text.replace(spec["anchor"], spec["replacement"]))
    return True


def run_unittest(case_dir, targets):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-B", "-m", "unittest", "-v"] + list(targets),
        cwd=os.path.join(case_dir, "tests", "gates"), env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        universal_newlines=True, timeout=TIMEOUT)


def main(argv):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--case")
    parser.add_argument("--scratch")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return usage("bad arguments")
    if args.case not in CASES or not args.scratch:
        return usage("unknown case or missing --scratch")
    spec = CASES[args.case]
    case_dir = os.path.join(os.path.abspath(args.scratch), args.case)
    shutil.rmtree(case_dir, ignore_errors=True)
    copy_tree(case_dir)
    if spec["file"] is not None and not mutate(case_dir, spec):
        return 3
    try:
        result = run_unittest(case_dir, spec["targets"])
    except subprocess.TimeoutExpired:
        print("control: timeout")
        return 1
    output = result.stdout
    failing = [line.split()[1] for line in output.splitlines()
               if line.startswith(("FAIL: ", "ERROR: "))]
    if spec["file"] is None:
        print("targets: " + " ".join(spec["targets"]))
        if result.returncode != 0:
            print(output)
            print("clean: failed")
            return 1
        print("control %s: ok" % args.case)
        return 0
    if result.returncode == 0:
        print("control: unexpectedly-passed")
        return 1
    for name in spec["expect"]:
        if name not in failing:
            print(output)
            print("control: wrong-reason: %s not among failures" % name)
            return 1
    print("control %s: ok; failing: %s" % (args.case, ", ".join(failing)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
