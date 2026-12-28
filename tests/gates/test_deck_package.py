#!/usr/bin/env python3
"""Hermetic controls for the Phase 75 Deck package.

The suite assembles a package in a temporary directory from stub core, fixture,
and runner bytes plus the tracked ``profiles/agb-hle.json``, then asserts the
allowlist, the ``SHA256SUMS`` format and verification, the copied
``build-binding.json``, the generated ``profile-binding.json``, and the four
refusals (an extra file, a wrong fixture digest, a binding path leak, and a
missing input). It touches no Docker, network, build tree, or real binary.
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any, Dict, List, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SCRIPT = ROOT / "scripts" / "deck-qualification.py"
TRACKED_PROFILE = ROOT / "profiles" / "agb-hle.json"

BASE_NAMES = [
    "deck-qualification.py",
    "workload-manifest.txt",
    "gamebloke_libretro.so",
    "rkanoid-fast-smoke.gba",
    "rkanoid-fast-smoke-NOTICE.md",
    "rkanoid-fast-smoke-LICENSE.txt",
]
DECK_NAMES = [
    "gamebloke-run",
    "agb-hle.json",
    "build-binding.json",
    "profile-binding.json",
    "phase35_benchmark.py",
    "phase60_measure.py",
    "phase70_measure.py",
]
BUILD_BINDING = {
    "type": "Release",
    "compiler_id": "GNU",
    "compiler_version": "15.2.0",
    "c_flags": "",
    "c_flags_release": "-O3 -DNDEBUG",
}


def load_gate():
    spec = importlib.util.spec_from_file_location("deck_qualification", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gate = load_gate()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Patched:
    def __init__(self, **values: Any):
        self.values = values
        self.old: Dict[str, Any] = {}

    def __enter__(self) -> "Patched":
        for key, value in self.values.items():
            self.old[key] = getattr(gate, key)
            setattr(gate, key, value)
        return self

    def __exit__(self, *exc: Any) -> None:
        for key, value in self.old.items():
            setattr(gate, key, value)


def run_gate(argv: List[str]) -> Tuple[int, str, str]:
    gate._SUMMARY_EMITTED = False
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = gate.main(argv)
        except SystemExit as exc:
            code = int(exc.code or 0)
    return code, out.getvalue(), err.getvalue()


class PackageTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="deck-package-75-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.core = self.tmp / "gamebloke_libretro.so"
        self.core.write_bytes(b"stub x86_64 core bytes")
        self.fixture = self.tmp / "rkanoid-fast-smoke.bin"
        self.fixture.write_bytes(b"stub pinned fixture bytes")
        self.runner = self.tmp / "gamebloke-run"
        self.runner.write_bytes(b"stub static runner bytes")
        self.binding = self.tmp / "build-binding.json"
        self.binding.write_text(json.dumps(BUILD_BINDING) + "\n")
        self.out = self.tmp / "kit"

    def _argv(self, **overrides: Any) -> List[str]:
        values = {
            "core": str(self.core),
            "fixture": str(self.fixture),
            "runner": str(self.runner),
            "profile": str(TRACKED_PROFILE),
            "build-binding": str(self.binding),
            "out": str(self.out),
        }
        values.update(overrides)
        argv = ["package"]
        for key, value in values.items():
            if value is not None:
                argv.extend(["--" + key, value])
        return argv

    def _assemble(self, **overrides: Any) -> Tuple[int, str, str]:
        with Patched(PINNED_FIXTURE_SHA256=sha256_file(self.fixture)):
            return run_gate(self._argv(**overrides))

    def test_deck_shape_allowlist_and_sums(self) -> None:
        code, _out, err = self._assemble()
        self.assertEqual(code, 0, err)
        expected = sorted(BASE_NAMES + DECK_NAMES + ["SHA256SUMS"])
        self.assertEqual(sorted(entry.name for entry in self.out.iterdir()),
                         expected)
        lines = (self.out / "SHA256SUMS").read_text().splitlines()
        self.assertEqual(len(lines), len(expected) - 1)
        covered = set()
        for line in lines:
            digest, name = line.split("  ", 1)
            self.assertEqual(len(digest), 64)
            self.assertEqual(digest, sha256_file(self.out / name))
            covered.add(name)
        self.assertEqual(covered, set(expected) - {"SHA256SUMS"})
        # The reader accepts the Phase 75 shape.
        kit_sha, core_sha, fixture_sha = gate.package_digests(self.out)
        self.assertEqual(kit_sha, sha256_file(self.out / "deck-qualification.py"))
        self.assertEqual(core_sha, sha256_file(self.out / "gamebloke_libretro.so"))
        self.assertEqual(fixture_sha, sha256_file(self.out / "rkanoid-fast-smoke.gba"))

    def test_isolated_kit_loads_measurement_dependencies(self) -> None:
        code, _out, err = self._assemble()
        self.assertEqual(code, 0, err)
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-c",
             "import runpy; kit = runpy.run_path('deck-qualification.py'); "
             "kit['load_packaged_profile_binding'](kit['Path']('profile-binding.json')); "
             "kit['load_packaged_build_binding'](kit['Path']('build-binding.json')); "
             "kit['load_measure_module']()"],
            cwd=self.out, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_old_shape_still_verifies(self) -> None:
        code, _out, err = self._assemble(
            runner=None, profile=None, **{"build-binding": None})
        self.assertEqual(code, 0, err)
        self.assertEqual(sorted(entry.name for entry in self.out.iterdir()),
                         sorted(BASE_NAMES + ["SHA256SUMS"]))
        gate.package_digests(self.out)

    def test_profile_copy_and_generated_binding(self) -> None:
        code, _out, err = self._assemble()
        self.assertEqual(code, 0, err)
        copy = self.out / "agb-hle.json"
        self.assertEqual(copy.read_bytes(), TRACKED_PROFILE.read_bytes())
        binding = json.loads((self.out / "profile-binding.json").read_text())
        self.assertEqual(binding["profile"], "agb-hle.json")
        self.assertEqual(binding["id"], "agb")
        self.assertEqual(binding["profile_version"], 8)
        self.assertTrue(binding["bios_provider"])
        self.assertIn("contract_version", binding)
        self.assertEqual(binding["fast_path"]["cpu_path"], "direct")
        self.assertIn("halt", binding["fast_path"]["hle_services"])
        self.assertEqual(
            set(binding) - {"fast_path"},
            {"profile", "id", "profile_version", "bios_provider",
             "contract_version"})
        # The kit's packaged reader accepts the generated binding.
        with Patched(KIT_PATH=self.out / "deck-qualification.py"):
            loaded, fast_path = gate.load_packaged_profile_binding(
                self.out / "profile-binding.json")
        self.assertEqual(loaded["profile"], "agb-hle.json")
        self.assertEqual(fast_path["cpu_path"], "direct")

    def test_build_binding_copied_verbatim(self) -> None:
        code, _out, err = self._assemble()
        self.assertEqual(code, 0, err)
        copied = self.out / "build-binding.json"
        self.assertEqual(copied.read_bytes(), self.binding.read_bytes())
        self.assertEqual(json.loads(copied.read_text()), BUILD_BINDING)
        with Patched(KIT_PATH=self.out / "deck-qualification.py"):
            loaded = gate.load_packaged_build_binding(copied)
        self.assertEqual(loaded, BUILD_BINDING)

    def test_refuses_extra_file(self) -> None:
        code, _out, err = self._assemble()
        self.assertEqual(code, 0, err)
        (self.out / "stowaway.bin").write_bytes(b"x")
        expected = BASE_NAMES + DECK_NAMES + ["SHA256SUMS"]
        with self.assertRaises(gate.KitError) as caught:
            gate.check_package_output(self.out, expected)
        self.assertEqual(caught.exception.code, "package-extra-file")
        with self.assertRaises(gate.KitError) as caught:
            gate.package_digests(self.out)
        self.assertEqual(caught.exception.code, "package-allowlist")

    def test_refuses_wrong_fixture_digest(self) -> None:
        code, _out, err = run_gate(self._argv())
        self.assertEqual(code, 2)
        self.assertIn("fixture-digest-mismatch", err)

    def test_refuses_binding_path_leak(self) -> None:
        leaked = dict(BUILD_BINDING)
        leaked["c_flags_release"] = "-O3 -fprofile-use=/" + "Users/someone/pgo-data"
        self.binding.write_text(json.dumps(leaked) + "\n")
        code, _out, err = self._assemble()
        self.assertEqual(code, 2)
        self.assertIn("binding-path-leak", err)

    def test_refuses_private_token_in_binding(self) -> None:
        leaked = dict(BUILD_BINDING)
        leaked["c_flags"] = "-Iprivate/owner-roms"
        self.binding.write_text(json.dumps(leaked) + "\n")
        code, _out, err = self._assemble()
        self.assertEqual(code, 2)
        self.assertIn("binding-path-leak", err)

    def test_binding_paths_allow_repo_relative_labels(self) -> None:
        gate.check_binding_paths(
            {"profile": "profiles/agb-hle.json",
             "c_flags_release": "-O3 -DNDEBUG",
             "compiler_version": "15.2.0"}, "build-binding")
        with self.assertRaises(gate.KitError) as caught:
            gate.check_binding_paths({"profile": "/abs/profile.json"},
                                     "profile-binding")
        self.assertEqual(caught.exception.code, "binding-path-leak")

    def test_refuses_missing_input(self) -> None:
        code, _out, err = self._assemble(runner=str(self.tmp / "absent-runner"))
        self.assertEqual(code, 2)
        self.assertIn("package-missing-input", err)
        code, _out, err = self._assemble(profile=str(self.tmp / "absent.json"))
        self.assertEqual(code, 2)
        self.assertIn("package-missing-input", err)
        code, _out, err = self._assemble(
            **{"build-binding": str(self.tmp / "absent-binding.json")})
        self.assertEqual(code, 2)
        self.assertIn("package-missing-input", err)

    def test_refuses_symlinked_runner(self) -> None:
        link = self.tmp / "runner-link"
        link.symlink_to(self.runner)
        code, _out, err = self._assemble(runner=str(link))
        self.assertEqual(code, 2)
        self.assertIn("package-input-symlink", err)


if __name__ == "__main__":
    unittest.main()
