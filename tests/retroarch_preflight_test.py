#!/usr/bin/env python3
"""Content-free command-preparation test for the RetroArch helper."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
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
        self.external_playlist = self.profile / "retroarch/playlists/user.lpl"
        self.external_playlist.parent.mkdir(parents=True)
        self.external_playlist.write_text("user playlist stays untouched", encoding="utf-8")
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

    def test_first_use_guide_matches_build_and_preparation_contract(self) -> None:
        guide = (ROOT / "docs/retroarch-first-use.md").read_text(encoding="utf-8")
        verify_guide = (ROOT / "docs/verify.md").read_text(encoding="utf-8")
        cmake = (ROOT / "CMakeLists.txt").read_text(encoding="utf-8")
        metadata = (ROOT / "adapters/libretro/gamebloke_libretro.info").read_text(encoding="utf-8")
        manifest = json.loads(
            (ROOT / "tests/fixtures/libretro-audio-manifest.json").read_text(encoding="utf-8")
        )
        fixture = next(
            row for row in manifest["fixtures"]
            if row["id"] == "libretro-audio-diagnostic"
        )
        artifact = fixture["build"]["artifact"]["path"]
        artifact_relative = Path(artifact)
        self.assertFalse(artifact_relative.is_absolute())
        self.assertEqual(artifact_relative.parts[:2], ("generated", "fixtures"))
        actual_source_digest = hashlib.sha256(
            (ROOT / "tests/fixtures/libretro_audio_diagnostic.c").read_bytes()
        ).hexdigest()
        self.assertEqual(
            artifact,
            f"generated/fixtures/libretro-audio-diagnostic-{actual_source_digest}.gba",
        )
        self.assertEqual(
            self.artifact_path.relative_to(self.checkout / "build/local-libretro").as_posix(),
            f"generated/fixtures/libretro-audio-diagnostic-{self.source_sha}.gba",
        )

        rows = guide.splitlines()
        linux_row = next(line for line in rows if line.startswith("| Linux x86_64 |"))
        macos_row = next(line for line in rows if line.startswith("| macOS arm64 |"))
        for row, module in (
            (linux_row, "lib/libretro/gamebloke_libretro.so"),
            (macos_row, "lib/libretro/gamebloke_libretro.dylib"),
        ):
            self.assertIn(module, row)
            self.assertIn("share/libretro/info/gamebloke_libretro.info", row)

        self.assertIn('install(TARGETS gamebloke_libretro', cmake)
        self.assertIn("COMPONENT GameblokeLibretro", cmake)
        self.assertIn("add_custom_target(gbl_libretro_audio_provenance", cmake)
        self.assertIn("--component GameblokeLibretro", guide)
        self.assertIn("--target gamebloke_libretro gbl_libretro_audio_provenance", guide)
        self.assertIn('row["build"]["artifact"]["path"]', guide)
        self.assertIn('row["id"] == "libretro-audio-diagnostic"', guide)
        self.assertIn("tests/fixtures/libretro-audio-manifest.json", guide)
        self.assertIn("../tests/fixtures/libretro-audio-NOTICE.md", guide)
        self.assertNotIn("glob(", guide)

        verify_link = re.search(
            r"\[Isolated first-use guide\]\(([^)]+)\)", verify_guide
        )
        self.assertIsNotNone(verify_link)
        verify_target = (ROOT / "docs" / verify_link.group(1)).resolve()
        self.assertEqual(verify_target, (ROOT / "docs/retroarch-first-use.md").resolve())
        self.assertTrue(verify_target.is_file())
        for link in re.findall(r"\]\(([^)]+)\)", guide):
            if link.startswith(("https://", "http://")):
                continue
            target = (ROOT / "docs" / link.split("#", 1)[0]).resolve()
            self.assertTrue(target.is_file(), f"broken guide link: {link}")

        for metadata_key, value in (
            ("libretro_saves", "false"),
            ("savestate", "true"),
            ("savestate_features", "basic"),
        ):
            self.assertIn(f"{metadata_key} = {value}", guide)
            metadata_row = next(
                line for line in metadata.splitlines()
                if line.strip().startswith(metadata_key + " ")
            )
            self.assertRegex(metadata_row, rf'=\s*"{value}"$')
        normalized_guide = " ".join(guide.split()).lower()
        for evidence in (
            "phase 24.1", "scripted dynamic libretro consumer",
            "32,768 samples per second", "not evidence of retroarch host audio",
            "phase 25 verification report", "relocated installed module",
            "phase 26 checks command preparation", "synthetic profile sentinels",
            "actual application discovery, visible presentation", "permitted host",
            "blocking-human", "the preparation helper never launches retroarch",
            "host policy still denies a retroarch launch", "phase 68 rehearsal",
            "one scene, one setup, and one build", "recovered from retained evidence",
            "core information string is not the checkpoint identity",
            "random per-build nonce", "refuse each other's states",
            "exact same core build",
        ):
            self.assertIn(evidence, normalized_guide)
        for stale in (
            "do not launch it or try to work around that policy",
            "start the exact same core build with the exact same cartridge and profile",
        ):
            self.assertNotIn(stale, normalized_guide)

        documented_options = ("--prefix", "--diagnostic", "--task-root", "--retroarch")
        for option in documented_options:
            self.assertIn(option, guide)
        task_root = self._new_root("guide-contract")
        args = [
            "--prefix", str(self.prefix), "--diagnostic", str(self.artifact_path),
            "--task-root", str(task_root), "--retroarch", str(self.fake_executable),
        ]
        result = self._invoke(("Linux", "x86_64"), args)
        self.assertEqual(result.returncode, 0, result.stderr)
        command = shlex.split(result.stdout.strip())
        self.assertEqual(command, [
            "env", "XDG_CONFIG_HOME=" + str(task_root / "xdg-config"),
            "TMPDIR=" + str(task_root / "tmp"), str(self.fake_executable),
            "--config", str(task_root / "retroarch.cfg"), "-L",
            str(self.prefix / "lib/libretro/gamebloke_libretro.so"),
            str(self.artifact_path),
        ])
        self.assertFalse(self.marker.exists(), "fake RetroArch executable was launched")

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
                before_profile = self._tree_snapshot(self.profile)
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
                self.assertEqual(list((task_root / "system").iterdir()), [],
                                 "BIOS-free system directory must stay empty")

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
                self.assertEqual(self._tree_snapshot(self.profile), before_profile)
                self.assertEqual(self.profile_sentinel.read_text(encoding="utf-8"), "leave me alone")
                self.assertEqual(self.external_playlist.read_text(encoding="utf-8"),
                                 "user playlist stays untouched")
                self.assertEqual(self.ambient_tmp_sentinel.read_text(encoding="utf-8"),
                                 "also leave me alone")
                self.assertFalse(self.marker.exists(), "fake RetroArch executable was launched")

    def _assert_refusal(self, host: tuple[str, str], args: list[str], reason: str,
                        task_root: Path | None = None,
                        external_sentinel: Path | None = None) -> None:
        prefix_before = self._tree_snapshot(self.prefix)
        profile_before = self._tree_snapshot(self.profile)
        tmp_before = self._tree_snapshot(self.ambient_tmp)
        root_before = None
        if task_root is not None and task_root.exists():
            root_before = self._tree_snapshot(task_root)
        external_before = (
            external_sentinel.read_bytes()
            if external_sentinel is not None else None
        )
        result = self._invoke(host, args)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(result.stdout, "", "refusal must not emit a launch command")
        self.assertIn(reason, result.stderr)
        self.assertEqual(self._tree_snapshot(self.prefix), prefix_before)
        self.assertEqual(self._tree_snapshot(self.profile), profile_before)
        self.assertEqual(self._tree_snapshot(self.ambient_tmp), tmp_before)
        self.assertFalse(self.marker.exists(), "fake RetroArch executable was launched")
        if root_before is not None:
            self.assertEqual(self._tree_snapshot(task_root), root_before)
        if external_sentinel is not None:
            self.assertEqual(external_sentinel.read_bytes(), external_before)

    def _assert_recovery(self, index: int) -> None:
        task_root = self._new_root(f"recovery-{index}")
        result = self._invoke(("Linux", "x86_64"), self._args(task_root))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((task_root / "retroarch.cfg").is_file())
        self.assertFalse(self.marker.exists(), "fake RetroArch executable was launched")

    def test_fixture_authority_refusals_preserve_inputs_and_recover(self) -> None:
        manifest_path = self.checkout / "tests/fixtures/libretro-audio-manifest.json"
        original_manifest = manifest_path.read_bytes()

        def change_provenance(manifest):
            manifest["fixtures"][0]["expected"]["provenance_class"] = "third-party"

        def change_permitted_use(manifest):
            manifest["fixtures"][0]["permitted_use"] = ["public-ci"]

        def require_bios(manifest):
            manifest["fixtures"][0]["bios_requirement"] = "required"

        def change_source_path(manifest):
            manifest["fixtures"][0]["source"]["path"] = "tests/fixtures/other.c"

        def change_source_revision(manifest):
            manifest["fixtures"][0]["source"]["revision"] = "sha256:" + "0" * 64

        def change_artifact_path(manifest):
            manifest["fixtures"][0]["build"]["artifact"]["path"] = (
                "generated/fixtures/unapproved.gba"
            )

        def change_artifact_digest(manifest):
            manifest["fixtures"][0]["build"]["artifact"]["sha256"] = "0" * 64

        def duplicate_fixture_id(manifest):
            manifest["fixtures"].append(json.loads(json.dumps(manifest["fixtures"][0])))

        cases = (
            ("provenance", change_provenance, "fixture-not-project-authored"),
            ("permitted-use", change_permitted_use, "fixture-not-local-only"),
            ("bios-requirement", require_bios, "fixture-bios-requirement"),
            ("source-path", change_source_path, "fixture-source-revision"),
            ("source-revision", change_source_revision, "fixture-source-revision"),
            ("artifact-path", change_artifact_path, "fixture-artifact-path"),
            ("artifact-digest", change_artifact_digest, "diagnostic-digest"),
            ("duplicate-id", duplicate_fixture_id, "fixture-authority-entry"),
        )

        for index, (label, mutate, reason) in enumerate(cases, start=20):
            with self.subTest(authority_field=label):
                manifest = json.loads(original_manifest)
                mutate(manifest)
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
                task_root = self._new_root(f"fixture-authority-{label}")
                try:
                    self._assert_refusal(
                        ("Linux", "x86_64"), self._args(task_root), reason, task_root
                    )
                finally:
                    manifest_path.write_bytes(original_manifest)
                self._assert_recovery(index)

    def test_unsupported_platform_refuses_without_config_and_recovers(self) -> None:
        task_root = self._new_root("unsupported-host")
        self._assert_refusal(
            ("Linux", "aarch64"), self._args(task_root),
            "unsupported-platform", task_root,
        )
        self._assert_recovery(0)

    def test_refusal_controls_preserve_inputs_and_recover(self) -> None:
        host = ("Linux", "x86_64")
        recovery = 1

        def refuse(args: list[str], reason: str, task_root: Path | None = None,
                   external_sentinel: Path | None = None, restore=None) -> None:
            nonlocal recovery
            self._assert_refusal(host, args, reason, task_root, external_sentinel)
            if restore is not None:
                restore()
            self._assert_recovery(recovery)
            recovery += 1

        task_root = self._new_root("wrong-core")
        wrong_core = self.prefix / "lib/libretro/other.so"
        wrong_core.write_bytes(b"synthetic other module")
        refuse(self._args(task_root) + ["--core", str(wrong_core)],
               "core-does-not-match-installed-module", task_root,
               restore=wrong_core.unlink)

        module = self.prefix / "lib/libretro/gamebloke_libretro.so"
        module_bytes = module.read_bytes()
        task_root = self._new_root("missing-module")
        module.unlink()
        refuse(self._args(task_root), "module-missing", task_root,
               restore=lambda: module.write_bytes(module_bytes))

        info = self.prefix / "share/libretro/info/gamebloke_libretro.info"
        info_bytes = info.read_bytes()
        task_root = self._new_root("missing-info")
        info.unlink()
        refuse(self._args(task_root), "metadata-missing", task_root,
               restore=lambda: info.write_bytes(info_bytes))

        task_root = self._new_root("wrong-info")
        info.write_bytes(b"same-stem substituted metadata")
        refuse(self._args(task_root), "metadata-mismatch", task_root,
               restore=lambda: info.write_bytes(info_bytes))

        task_root = self._new_root("wrong-location")
        wrong_location = self.artifact_path.parent / "different-content.gba"
        wrong_location.write_bytes(IMAGE_BYTES)
        args = self._args(task_root)
        args[args.index("--diagnostic") + 1] = str(wrong_location)
        refuse(args, "diagnostic-path-or-extension", task_root,
               restore=wrong_location.unlink)

        task_root = self._new_root("wrong-extension")
        wrong_extension = self.artifact_path.with_suffix(".agb")
        wrong_extension.write_bytes(IMAGE_BYTES)
        args = self._args(task_root)
        args[args.index("--diagnostic") + 1] = str(wrong_extension)
        refuse(args, "diagnostic-path-or-extension", task_root,
               restore=wrong_extension.unlink)

        task_root = self._new_root("wrong-digest")
        image_bytes = self.artifact_path.read_bytes()
        self.artifact_path.write_bytes(b"x" * len(IMAGE_BYTES))
        refuse(self._args(task_root), "diagnostic-digest", task_root,
               restore=lambda: self.artifact_path.write_bytes(image_bytes))

        outside_root = self.temp_root / "outside-task-root"
        outside_root.mkdir()
        refuse(self._args(outside_root), "task-root-outside-allowed-root", outside_root)

        traversal_root = self._new_root("traversal-root")
        args = self._args(traversal_root)
        args[args.index("--task-root") + 1] = str(
            self.checkout / "build/../build/traversal-root"
        )
        refuse(args, "task-root-parent-traversal", traversal_root)

        redirect_target = self.temp_root / "redirect-target"
        redirected_root = redirect_target / "child"
        redirected_root.mkdir(parents=True)
        redirect_sentinel = redirect_target / "sentinel.txt"
        redirect_sentinel.write_text("outside target unchanged", encoding="utf-8")
        redirect_alias = self.checkout / "build/redirected"
        redirect_alias.symlink_to(redirect_target, target_is_directory=True)
        task_root = redirect_alias / "child"
        refuse(self._args(task_root), "task-root-symlink", task_root,
               redirect_sentinel, restore=redirect_alias.unlink)

        task_root = self._new_root("input-alias")
        diagnostic_alias = self.artifact_path.parent / "diagnostic-alias.gba"
        diagnostic_alias.symlink_to(self.artifact_path)
        args = self._args(task_root)
        args[args.index("--diagnostic") + 1] = str(diagnostic_alias)
        refuse(args, "diagnostic-symlink", task_root,
               restore=diagnostic_alias.unlink)

        task_root = self._new_root("output-symlink")
        output_sentinel = self.temp_root / "external-config-sentinel.txt"
        output_sentinel.write_text("external config target unchanged", encoding="utf-8")
        (task_root / "retroarch.cfg").symlink_to(output_sentinel)
        refuse(self._args(task_root), "task-root-output-symlink", task_root,
               output_sentinel)

        task_root = self._new_root("nonempty-root")
        root_sentinel = task_root / "owner-sentinel.txt"
        root_sentinel.write_text("existing root content", encoding="utf-8")
        refuse(self._args(task_root), "task-root-not-empty", task_root, root_sentinel)

        task_root = self._new_root('task"unsafe')
        refuse(self._args(task_root), "config-unsafe", task_root)

        task_root = self._new_root(r"task\unsafe")
        refuse(self._args(task_root), "config-unsafe", task_root)

        task_root = self._new_root("task\nunsafe")
        refuse(self._args(task_root), "task-root-control-character", task_root)

        task_root = self.checkout / "build" / "task\udcff"
        self._assert_refusal(host, self._args(task_root),
                             "task-root-undecodable", task_root)
        self._assert_recovery(recovery)
        recovery += 1

        for unsupported in (("Windows", "AMD64"), ("Linux", "arm64")):
            task_root = self._new_root(f"unsupported-{unsupported[0]}-{unsupported[1]}")
            self._assert_refusal(unsupported, self._args(task_root),
                                 "unsupported-platform", task_root)
            self._assert_recovery(recovery)
            recovery += 1


if __name__ == "__main__":
    unittest.main(verbosity=2)
