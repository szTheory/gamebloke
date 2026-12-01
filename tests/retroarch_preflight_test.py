#!/usr/bin/env python3
"""Content-free command-preparation test for the RetroArch helper."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import runpy
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
HELPER = ROOT / "scripts/prepare-retroarch.py"
SOURCE_BYTES = b"/* synthetic source revision for RetroArch preflight */\n"
IMAGE_BYTES = bytes((index * 37) % 256 for index in range(1024))
WRITABLE_KEYS = (
    "savefile_directory", "savestate_directory", "playlist_directory",
    "cache_directory", "screenshot_directory", "input_remapping_directory",
    "rgui_config_directory", "core_options_path", "system_directory",
    "content_history_path", "content_favorites_path",
    "content_history_directory", "content_favorites_directory",
    "recording_output_directory", "recording_config_directory", "log_dir",
    "runtime_log_directory",
)


class RetroArchPreflightTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(
            prefix="gamebloke-retroarch-test-", dir=ROOT / "build"
        )
        self.addCleanup(self.temporary.cleanup)
        self.temp_root = Path(self.temporary.name)
        self.checkout = self.temp_root / "checkout"
        self.checkout.mkdir()
        (self.checkout / "scripts").mkdir()
        (self.checkout / "tests/fixtures").mkdir(parents=True)
        (self.checkout / "adapters/libretro").mkdir(parents=True)
        (self.checkout / "build").mkdir()
        shutil.copyfile(HELPER, self.checkout / "scripts/prepare-retroarch.py")
        self.source_sha = hashlib.sha256(SOURCE_BYTES).hexdigest()
        (self.checkout / "tests/fixtures/libretro_audio_diagnostic.c").write_bytes(SOURCE_BYTES)
        actual_metadata = ROOT / "adapters/libretro/gamebloke_libretro.info"
        self.metadata_bytes = actual_metadata.read_bytes()
        (self.checkout / "adapters/libretro/gamebloke_libretro.info").write_bytes(self.metadata_bytes)
        artifact_relpath = (
            "generated/fixtures/libretro-audio-diagnostic-" + self.source_sha + ".gba"
        )
        self.artifact_path = self.checkout / "build/local-libretro" / artifact_relpath
        self.artifact_path.parent.mkdir(parents=True)
        self.artifact_path.write_bytes(IMAGE_BYTES)
        entry = {
            "id": "libretro-audio-diagnostic",
            "source": {
                "kind": "repository-file",
                "path": "tests/fixtures/libretro_audio_diagnostic.c",
                "revision": "sha256:" + self.source_sha,
            },
            "build": {"artifact": {
                "path": artifact_relpath,
                "sha256": hashlib.sha256(IMAGE_BYTES).hexdigest(),
            }},
            "bios_requirement": "none",
            "expected": {"provenance_class": "project-authored"},
            "permitted_use": ["local-only"],
        }
        (self.checkout / "tests/fixtures/libretro-audio-manifest.json").write_text(
            json.dumps({"schema": "gamebloke.manifest/1", "fixtures": [entry]}),
            encoding="utf-8",
        )

        self.prefix = self.temp_root / "installed component"
        for suffix in (".so", ".dylib"):
            module = self.prefix / "lib/libretro" / ("gamebloke_libretro" + suffix)
            module.parent.mkdir(parents=True, exist_ok=True)
            module.write_bytes(b"synthetic module")
        info = self.prefix / "share/libretro/info/gamebloke_libretro.info"
        info.parent.mkdir(parents=True)
        info.write_bytes(self.metadata_bytes)
        (self.prefix / "sentinel.txt").write_text("installed pair stays untouched", encoding="utf-8")

        self.fake_executable = self.temp_root / "fake retroarch"
        self.marker = self.temp_root / "retroarch-was-launched"
        self.fake_executable.write_text(
            "#!/bin/sh\nprintf launched > \"$MARKER\"\n", encoding="utf-8"
        )
        self.fake_executable.chmod(0o755)
        self.profile = self.temp_root / "existing user profile"
        self.profile.mkdir()
        self.profile_sentinel = self.profile / "sentinel.txt"
        self.profile_sentinel.write_text("leave me alone", encoding="utf-8")
        self.ambient_tmp = self.temp_root / "existing ambient tmp"
        self.ambient_tmp.mkdir()
        self.ambient_tmp_sentinel = self.ambient_tmp / "sentinel.txt"
        self.ambient_tmp_sentinel.write_text("also leave me alone", encoding="utf-8")
        self.original_prefix = self._tree_snapshot(self.prefix)

    @staticmethod
    def _tree_snapshot(root: Path) -> dict[str, tuple[str, bytes | None]]:
        result: dict[str, tuple[str, bytes | None]] = {}
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                result[relative] = ("symlink", os.readlink(path).encode())
            elif path.is_file():
                result[relative] = ("file", path.read_bytes())
            elif path.is_dir():
                result[relative] = ("directory", None)
        return result

    def _new_root(self, name: str = "task") -> Path:
        root = self.checkout / "build" / name
        root.mkdir(parents=True)
        return root

    def _args(self, task_root: Path) -> list[str]:
        return [
            "--prefix", str(self.prefix),
            "--diagnostic", str(self.artifact_path),
            "--task-root", str(task_root),
            "--retroarch", str(self.fake_executable),
        ]

    def _invoke(self, host: tuple[str, str], args: list[str], *, native: bool = False):
        script = self.checkout / "scripts/prepare-retroarch.py"
        environment = os.environ.copy()
        environment["XDG_CONFIG_HOME"] = str(self.profile)
        environment["TMPDIR"] = str(self.ambient_tmp)
        environment["MARKER"] = str(self.marker)
        if native:
            return subprocess.run(
                [sys.executable, "-B", str(script), *args],
                cwd=self.checkout, env=environment, text=True,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False,
            )

        previous_argv = sys.argv
        previous_environment = os.environ.copy()
        stdout = StringIO()
        stderr = StringIO()
        try:
            os.environ.update(environment)
            sys.argv = [str(script), *args]
            with mock.patch.object(platform, "system", return_value=host[0]), \
                    mock.patch.object(platform, "machine", return_value=host[1]), \
                    redirect_stdout(stdout), redirect_stderr(stderr):
                try:
                    runpy.run_path(str(script), run_name="__main__")
                    code = 0
                except SystemExit as error:
                    code = error.code if isinstance(error.code, int) else 1
        finally:
            sys.argv = previous_argv
            os.environ.clear()
            os.environ.update(previous_environment)
        return subprocess.CompletedProcess(
            args=[str(script), *args], returncode=code,
            stdout=stdout.getvalue(), stderr=stderr.getvalue(),
        )

    def test_supported_layouts_prepare_exact_command(self) -> None:
        native_pair = (platform.system(), platform.machine().lower())
        if native_pair == ("Linux", "x86_64"):
            hosts = [(native_pair, True), (("Darwin", "arm64"), False)]
        elif native_pair == ("Darwin", "arm64"):
            hosts = [(native_pair, True), (("Linux", "x86_64"), False)]
        else:
            hosts = [(("Linux", "x86_64"), False), (("Darwin", "arm64"), False)]

        for index, (host, native) in enumerate(hosts):
            with self.subTest(host=host):
                task_root = self._new_root("task ' ;$x" if index == 0 else f"task-{index}")
                before_prefix = self._tree_snapshot(self.prefix)
                result = self._invoke(host, self._args(task_root), native=native)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr.strip(),
                                 "prepare-retroarch: command prepared only; RetroArch was not run")
                self.assertEqual(result.stdout.count("\n"), 1)

                command = shlex.split(result.stdout.strip())
                suffix = ".so" if host[0] == "Linux" else ".dylib"
                expected_module = self.prefix / "lib/libretro" / f"gamebloke_libretro{suffix}"
                config = task_root / "retroarch.cfg"
                self.assertEqual(command, [
                    "env",
                    "XDG_CONFIG_HOME=" + str(task_root / "xdg-config"),
                    "TMPDIR=" + str(task_root / "tmp"),
                    str(self.fake_executable), "--config", str(config), "-L",
                    str(expected_module), str(self.artifact_path),
                ])
                self.assertTrue((task_root / "xdg-config").is_dir())
                self.assertTrue((task_root / "tmp").is_dir())
                self.assertFalse((task_root / "xdg-config").is_symlink())
                self.assertFalse((task_root / "tmp").is_symlink())

                values = {}
                for line in config.read_text(encoding="utf-8").splitlines():
                    key, value = line.split(" = ", 1)
                    values[key] = value.strip('"')
                self.assertEqual(values["libretro_directory"], str(expected_module.parent))
                self.assertEqual(values["libretro_info_path"],
                                 str(self.prefix / "share/libretro/info"))
                self.assertEqual(values["config_save_on_exit"], "false")
                self.assertEqual(values["history_list_enable"], "false")
                self.assertEqual(values["core_info_cache_enable"], "false")
                for key in WRITABLE_KEYS:
                    self.assertTrue(values[key].startswith(str(task_root) + os.sep), key)
                self.assertEqual(self._tree_snapshot(self.prefix), before_prefix)
                self.assertEqual(self.profile_sentinel.read_text(encoding="utf-8"), "leave me alone")
                self.assertEqual(self.ambient_tmp_sentinel.read_text(encoding="utf-8"),
                                 "also leave me alone")
                self.assertFalse(self.marker.exists(), "fake RetroArch executable was launched")


if __name__ == "__main__":
    unittest.main(verbosity=2)
