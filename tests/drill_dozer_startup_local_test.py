#!/usr/bin/env python3
"""Synthetic controls for the Phase 28 preflight boundary."""

from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify-drill-dozer-startup-local.py"
sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location("drill_dozer_startup_local", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise SystemExit("drill-dozer-startup-local: helper-load-failed")
route = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = route
SPEC.loader.exec_module(route)


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


class DrillDozerPreflightTest(unittest.TestCase):
    def test_host_activation_gate_is_available_for_independent_authority_checks(self) -> None:
        attempt_report = {
            "disposition": {
                "status": "blocked-before-launch",
                "reason": "content-permission-missing",
            }
        }
        self.assertEqual(
            route._validate_host_activation(self.make_request(), attempt_report, None),
            "content-permission-missing",
        )

    def test_host_evidence_needs_matching_config_effective_state_and_save_controls(self) -> None:
        support = route._HOST_SUPPORT
        sandbox = {
            "schema": support.SANDBOX_PROBE_SCHEMA,
            "status": "pass",
            "reason": "sandbox-controls-proved",
            "policy_sha256": "e" * 64,
            "controls": {
                "evidence_write": "allowed",
                "unrelated_read": "denied",
                "save_read": "denied",
                "save_create": "denied",
            },
        }
        evidence = support.make_host_evidence(
            self.make_request(), sandbox, source="live-host",
            effective_config_sha256="f" * 64,
        )
        evidence["video"] = {"status": "observed", "reason": "", "driver": "synthetic-gl"}
        self.assertIsNone(support.validate_host_evidence(self.make_request(), evidence))

        missing_video = copy.deepcopy(evidence)
        missing_video["video"] = {"status": "missing", "reason": "not-measured", "driver": None}
        self.assertEqual(
            support.validate_host_evidence(self.make_request(), missing_video),
            "video-driver-unobserved",
        )

        synthetic = support.make_host_evidence(
            self.make_request(), sandbox, source="synthetic",
            effective_config_sha256="f" * 64,
        )
        self.assertEqual(
            support.validate_host_evidence(self.make_request(), synthetic),
            "synthetic-host-evidence",
        )

        missing_effective = support.make_host_evidence(
            self.make_request(), sandbox, source="live-host",
        )
        self.assertEqual(
            support.validate_host_evidence(self.make_request(), missing_effective),
            "effective-config-unobserved",
        )

        changed_config = copy.deepcopy(evidence)
        changed_config["config"]["canonical_sha256"] = "0" * 64
        self.assertEqual(
            support.validate_host_evidence(self.make_request(), changed_config),
            "host-config-mismatch",
        )

        changed_core = copy.deepcopy(evidence)
        changed_core["host"]["core_sha256"] = "0" * 64
        self.assertEqual(
            support.validate_host_evidence(self.make_request(), changed_core),
            "host-identity-mismatch",
        )
        changed_info = copy.deepcopy(evidence)
        changed_info["host"]["info_sha256"] = "0" * 64
        self.assertEqual(
            support.validate_host_evidence(self.make_request(), changed_info),
            "host-identity-mismatch",
        )
        changed_mapping = copy.deepcopy(evidence)
        changed_mapping["input_mapping"] = "different-port-map"
        self.assertEqual(
            support.validate_host_evidence(self.make_request(), changed_mapping),
            "host-input-mapping-mismatch",
        )

        callback_only = copy.deepcopy(evidence)
        callback_only["observations"]["retroarch_presentation"] = {
            "status": "observed", "reason": "", "source": "libretro-callback-marker",
        }
        self.assertEqual(
            support.validate_host_evidence(self.make_request(), callback_only),
            "callback-not-host-observation",
        )

        failed_save_control = copy.deepcopy(evidence)
        failed_save_control["sandbox"]["controls"]["save_create"] = "allowed"
        self.assertEqual(
            support.validate_host_evidence(self.make_request(), failed_save_control),
            "save-denial-unproven",
        )

    def test_isolated_host_config_is_explicit_and_never_launches(self) -> None:
        with tempfile.TemporaryDirectory(prefix="gamebloke-phase28-host-prep-", dir="/private/tmp") as directory:
            root = Path(directory)
            task_root = root / "task"
            task_root.mkdir(mode=0o700)
            module = root / "gamebloke_libretro.synthetic"
            info = root / "gamebloke_libretro.info"
            retroarch = root / "RetroArch.app" / "Contents" / "MacOS" / "RetroArch"
            retroarch.parent.mkdir(mode=0o700, parents=True)
            module.write_bytes(b"synthetic module identity")
            info.write_bytes((ROOT / "adapters" / "libretro" / "gamebloke_libretro.info").read_bytes())
            retroarch.write_bytes(b"synthetic executable identity")
            os.chmod(retroarch, 0o700)
            (retroarch.parent.parent / "Info.plist").write_bytes(plistlib.dumps({
                "CFBundleIdentifier": "org.libretro.RetroArch.synthetic",
                "CFBundleShortVersionString": "1.22.test",
                "CFBundleVersion": "1",
                "CFBundleExecutable": "RetroArch",
            }))
            prepared = route._HOST_SUPPORT.prepare_isolated_config(
                task_root, module, info, retroarch,
            )
            config = prepared["config_bytes"].decode("utf-8")
            self.assertEqual(prepared["status"], "prepared-only")
            self.assertIn('config_save_on_exit = "false"', config)
            self.assertIn('savestate_auto_load = "false"', config)
            self.assertIn('savestate_auto_save = "false"', config)
            self.assertIn('auto_overrides_enable = "false"', config)
            self.assertIn('auto_remaps_enable = "false"', config)
            self.assertIn(f'savefile_directory = "{task_root / "save-deny"}"', config)
            self.assertNotIn(str(self.candidate_path), " ".join(prepared["command"]))
            self.assertEqual(prepared["effective_config"]["status"], "missing")
            self.assertEqual(prepared["environment"]["HOME"], str(task_root / "home"))

    def test_run_gated_missing_authority_does_not_read_host_report_or_spawn(self) -> None:
        self.write_request()
        host_path = self.private_root / "host" / "synthetic.json"
        calls: list[str] = []
        real_read_json = route._read_private_json

        def capture_read(path: Path, repo_root: Path, private_root: Path) -> dict[str, Any]:
            if path == host_path:
                calls.append("host-report-read")
            return real_read_json(path, repo_root, private_root)

        def sentinel(*_args: Any, **_kwargs: Any) -> None:
            calls.append("protected-or-spawn")
            raise AssertionError("protected route operation occurred")

        output = io.StringIO()
        with patch.object(route, "_repo_root", return_value=self.root), \
             patch.object(route, "_candidate_metadata", side_effect=sentinel), \
             patch.object(route, "_protected_read", side_effect=sentinel), \
             patch.object(route, "_spawn_route", side_effect=sentinel), \
             patch.object(route, "_read_private_json", side_effect=capture_read), \
             contextlib.redirect_stdout(output):
            code = route.run_cli([
                "run-gated", "--request", str(self.request_path),
                "--authority-dir", str(self.authority_dir),
                "--host-report", str(host_path),
            ], env={})
        self.assertEqual(code, 1)
        self.assertEqual(output.getvalue().strip(),
                         "status=BLOCKED_BEFORE_LAUNCH reason=content-permission-missing")
        self.assertEqual(calls, [])

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="gamebloke-phase28-280101-", dir="/private/tmp")
        self.root = Path(self.temp.name)
        (self.root / ".gitignore").write_text("/private/\n", encoding="utf-8")
        self.private_root = self.root / "private" / "owner-roms"
        self.private_root.mkdir(mode=0o700, parents=True)
        subprocess.run(["git", "init", "-q", str(self.root)], check=True, timeout=5)
        self.attempt_id = "phase28-try-0001"
        self.request_path = self.private_root / "requests" / f"{self.attempt_id}.json"
        self.report_path = self.private_root / "reports" / self.attempt_id / "receipt.json"
        self.authority_dir = self.private_root / "phase28-authority" / self.attempt_id
        self.image = b"synthetic-generated-input-for-metadata-only-test"
        self.candidate_path = self.private_root / "generated" / "drill-dozer-generated.gba"
        self.request = self.make_request()

    def tearDown(self) -> None:
        temp_path = Path(self.temp.name)
        self.temp.cleanup()
        self.assertFalse(temp_path.exists(), "task-owned test directory was not removed")

    def make_request(self, *, save_path: str | None = None, save_requested: bool = False) -> dict[str, Any]:
        events: list[list[int]] = []
        profile = {"id": "agb", "version": 16, "boot": "direct-start", "bios": "none", "cart": "rom-only"}
        host = {
            "os": "synthetic-test-os",
            "architecture": "synthetic-test-arch",
            "app_id": "synthetic-retroarch",
            "app_version": "0.0-test",
            "executable_sha256": "a" * 64,
            "core_id": "gamebloke",
            "core_sha256": "b" * 64,
            "info_sha256": "c" * 64,
            "config_sha256": "d" * 64,
            "video_driver": "synthetic-gl",
            "input_mapping": "synthetic-port-1-joypad",
        }
        return {
            "schema": route.REQUEST_SCHEMA,
            "attempt_id": self.attempt_id,
            "phase": 28,
            "content": {
                "title": "Drill Dozer",
                "candidate_path": self.candidate_path.relative_to(self.root).as_posix(),
                "sha256": digest(self.image),
                "byte_count": len(self.image),
            },
            "host": host,
            "profile": profile,
            "bounds": {"runner_cycles": 500_000, "host_frames": 60, "watchdog_seconds": 10},
            "input": {"events": events, "sha256": route._canonical_digest(events)},
            "save_policy": {"access": "deny", "requested": save_requested, "path": save_path},
        }

    def write_request(self, value: dict[str, Any] | None = None) -> None:
        write_json(self.request_path, self.request if value is None else value)

    def write_authorities(self, *, title: str = "Drill Dozer", attempt_id: str | None = None,
                          use: str = "local-emulation-diagnosis") -> None:
        storage_root = self.candidate_path.parent.relative_to(self.root).as_posix()
        candidate = self.candidate_path.relative_to(self.root).as_posix()
        content_permission = {
            "schema": route.CONTENT_SCHEMA,
            "phase": 28,
            "title": title,
            "candidate_path": candidate,
            "storage_root": storage_root,
            "sha256": self.request["content"]["sha256"],
            "byte_count": len(self.image),
            "permitted_use": use,
        }
        rights_use = {
            "schema": route.RIGHTS_SCHEMA,
            "phase": 28,
            "content_sha256": self.request["content"]["sha256"],
            "permitted_use": use,
            "source": "synthetic://generated-fixture",
            "rights_basis": "synthetic-test-only",
            "redistribution": False,
        }
        host_grant = {
            "schema": route.HOST_SCHEMA,
            "phase": 28,
            "attempt_id": self.attempt_id if attempt_id is None else attempt_id,
            "host": self.request["host"],
            "profile": self.request["profile"],
            "bounds": self.request["bounds"],
            "input_sha256": self.request["input"]["sha256"],
            "save_access": "denied",
            "scope": "one-local-attempt",
        }
        write_json(self.authority_dir / route.AUTHORITY_FILES["content_permission"], content_permission)
        write_json(self.authority_dir / route.AUTHORITY_FILES["rights_use"], rights_use)
        write_json(self.authority_dir / route.AUTHORITY_FILES["host_grant"], host_grant)

    def run_cli(self, command: str = "preflight") -> tuple[int, str]:
        output = io.StringIO()
        args = [
            command,
            "--request", str(self.request_path),
            "--report", str(self.report_path),
            "--authority-dir", str(self.authority_dir),
        ]
        with patch.object(route, "_repo_root", return_value=self.root), contextlib.redirect_stdout(output):
            code = route.run_cli(args, env={})
        return code, output.getvalue().strip()

    def test_missing_authority_writes_validated_six_layer_refusal_before_any_candidate_or_route_access(self) -> None:
        self.write_request()
        calls: list[str] = []

        def sentinel(*_args: Any, **_kwargs: Any) -> None:
            calls.append("called")
            raise AssertionError("protected operation occurred")

        with patch.object(route, "_candidate_metadata", side_effect=sentinel), \
             patch.object(route, "_protected_read", side_effect=sentinel), \
             patch.object(route, "_save_path_probe", side_effect=sentinel), \
             patch.object(route, "_spawn_route", side_effect=sentinel):
            code, stdout = self.run_cli("preflight")
            self.assertEqual(code, 1)
            self.assertEqual(stdout, "status=BLOCKED_BEFORE_LAUNCH reason=content-permission-missing")
            report = json.loads(self.report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["disposition"]["launch_allowed"], False)
            self.assertEqual(len(report["observations"]), 6)
            self.assertEqual(
                {item["reason"] for item in report["observations"].values()},
                {"content-permission-missing"},
            )
            self.assertEqual(calls, [])
            verify_code, verify_stdout = self.run_cli("validate-report")
            self.assertEqual(verify_code, 0)
            self.assertEqual(verify_stdout, "status=VALID reason=content-permission-missing")
            self.assertEqual(calls, [])

    def test_declared_save_need_is_blocked_without_touching_the_save_path(self) -> None:
        relative_save_path = "private/owner-roms/saves/do-not-open.sav"
        save_path = self.root / relative_save_path
        self.write_request(self.make_request(save_path=relative_save_path, save_requested=True))
        calls: list[str] = []

        def sentinel(*_args: Any, **_kwargs: Any) -> None:
            calls.append("called")
            raise AssertionError("protected operation occurred")

        real_lstat = Path.lstat
        real_stat = Path.stat
        real_open = Path.open
        real_read_bytes = Path.read_bytes
        real_exists = Path.exists
        real_os_open = os.open
        real_os_stat = os.stat

        def check_path(value: Any) -> None:
            if os.fspath(value) in {relative_save_path, str(save_path)}:
                calls.append("save-path-filesystem-operation")
                raise AssertionError("save path was touched")

        def guarded_path_call(real: Any) -> Any:
            def call(path: Path, *args: Any, **kwargs: Any) -> Any:
                check_path(path)
                return real(path, *args, **kwargs)
            return call

        def guarded_os_call(real: Any) -> Any:
            def call(path: Any, *args: Any, **kwargs: Any) -> Any:
                check_path(path)
                return real(path, *args, **kwargs)
            return call

        with patch.object(route, "_candidate_metadata", side_effect=sentinel), \
             patch.object(route, "_protected_read", side_effect=sentinel), \
             patch.object(route, "_save_path_probe", side_effect=sentinel), \
             patch.object(route, "_spawn_route", side_effect=sentinel), \
             patch.object(Path, "lstat", guarded_path_call(real_lstat)), \
             patch.object(Path, "stat", guarded_path_call(real_stat)), \
             patch.object(Path, "open", guarded_path_call(real_open)), \
             patch.object(Path, "read_bytes", guarded_path_call(real_read_bytes)), \
             patch.object(Path, "exists", guarded_path_call(real_exists)), \
             patch.object(os, "open", guarded_os_call(real_os_open)), \
             patch.object(os, "stat", guarded_os_call(real_os_stat)):
            code, stdout = self.run_cli("preflight")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "status=BLOCKED_BEFORE_LAUNCH reason=save-access-prohibited")
        report = json.loads(self.report_path.read_text(encoding="utf-8"))
        self.assertEqual(report["disposition"]["reason"], "save-access-prohibited")
        self.assertEqual(report["human_gate"], {
            "status": "blocking-human",
            "reason": "save-access-prohibited",
        })
        self.assertEqual(calls, [])

    def test_adjacent_title_and_stale_host_grant_refuse_before_candidate_metadata(self) -> None:
        self.write_request()
        self.candidate_path.parent.mkdir(mode=0o700, parents=True)
        self.candidate_path.write_bytes(self.image)
        self.write_authorities(title="WarioWare, Inc.")
        calls: list[str] = []

        with patch.object(route, "_repo_root", return_value=self.root), \
             patch.object(route, "_candidate_metadata", side_effect=lambda *_args: calls.append("candidate")):
            code, stdout = self.run_cli("preflight")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "status=BLOCKED_BEFORE_LAUNCH reason=content-scope-mismatch")
        self.assertEqual(calls, [])

        shutil.rmtree(self.report_path.parent)
        self.write_authorities()
        host_path = self.authority_dir / route.AUTHORITY_FILES["host_grant"]
        host_grant = json.loads(host_path.read_text(encoding="utf-8"))
        host_grant["attempt_id"] = "phase28-stale-0001"
        write_json(host_path, host_grant)
        with patch.object(route, "_repo_root", return_value=self.root), \
             patch.object(route, "_candidate_metadata", side_effect=lambda *_args: calls.append("candidate")):
            code, stdout = self.run_cli("preflight")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "status=BLOCKED_BEFORE_LAUNCH reason=host-scope-mismatch")
        self.assertEqual(calls, [])

    def test_matching_generated_records_are_metadata_only_and_never_read_or_spawn(self) -> None:
        self.write_request()
        self.candidate_path.parent.mkdir(mode=0o700, parents=True)
        self.candidate_path.write_bytes(self.image)
        self.write_authorities()
        calls: list[str] = []
        real_metadata = route._candidate_metadata

        def candidate_metadata(*_args: Any) -> None:
            calls.append("metadata")
            return real_metadata(*_args)

        def sentinel(*_args: Any, **_kwargs: Any) -> None:
            calls.append("protected")
            raise AssertionError("protected operation occurred")

        with patch.object(route, "_repo_root", return_value=self.root), \
             patch.object(route, "_candidate_metadata", side_effect=candidate_metadata), \
             patch.object(route, "_protected_read", side_effect=sentinel), \
             patch.object(route, "_save_path_probe", side_effect=sentinel), \
             patch.object(route, "_spawn_route", side_effect=sentinel):
            code, stdout = self.run_cli("preflight")
        self.assertEqual(code, 0)
        self.assertEqual(stdout, "status=METADATA_ONLY_READY reason=metadata-only-ready")
        self.assertEqual(calls, ["metadata"])
        report = json.loads(self.report_path.read_text(encoding="utf-8"))
        self.assertFalse(report["disposition"]["launch_allowed"])
        self.assertTrue(all(v["status"] == "missing" for v in report["observations"].values()))

    def test_injected_protected_reader_save_probe_and_spawn_are_never_called(self) -> None:
        request = self.make_request(save_path="private/owner-roms/saves/never-touch.sav", save_requested=True)
        reader = Mock(side_effect=AssertionError("protected reader called"))
        save_probe = Mock(side_effect=AssertionError("save path inspected"))
        spawn = Mock(side_effect=AssertionError("route process spawned"))
        candidate_metadata = Mock(side_effect=AssertionError("candidate path inspected"))
        report = route._build_report(
            request,
            self.authority_dir,
            self.root,
            self.private_root,
            candidate_metadata=candidate_metadata,
            content_reader=reader,
            save_probe=save_probe,
            route_spawn=spawn,
        )
        self.assertEqual(report["disposition"]["reason"], "save-access-prohibited")
        reader.assert_not_called()
        save_probe.assert_not_called()
        spawn.assert_not_called()
        candidate_metadata.assert_not_called()

    def test_duplicate_json_keys_and_path_traversal_are_refused(self) -> None:
        self.request_path.parent.mkdir(mode=0o700, parents=True)
        self.request_path.write_text('{"schema":"bad","schema":"bad"}\n', encoding="utf-8")
        os.chmod(self.request_path, 0o600)
        with patch.object(route, "_repo_root", return_value=self.root):
            code, stdout = self.run_cli("preflight")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "status=REFUSED reason=request-invalid")
        self.assertFalse(self.report_path.exists())

        self.write_request()
        unsafe_report = self.private_root / "reports" / ".." / "escape" / "receipt.json"
        output = io.StringIO()
        with patch.object(route, "_repo_root", return_value=self.root), contextlib.redirect_stdout(output):
            code = route.run_cli([
                "preflight", "--request", str(self.request_path), "--report", str(unsafe_report),
                "--authority-dir", str(self.authority_dir),
            ], env={})
        self.assertEqual(code, 1)
        self.assertEqual(output.getvalue().strip(), "status=REFUSED reason=private-storage-invalid")

    def test_validator_rejects_receipt_substitution(self) -> None:
        self.write_request()
        code, _stdout = self.run_cli("preflight")
        self.assertEqual(code, 1)
        report = json.loads(self.report_path.read_text(encoding="utf-8"))
        report["disposition"]["status"] = "admitted"
        write_json(self.report_path, report)
        code, stdout = self.run_cli("validate-report")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "status=REFUSED reason=report-invalid")

    def test_existing_attempt_directory_and_candidate_aliases_refuse(self) -> None:
        self.write_request()
        self.report_path.parent.mkdir(mode=0o700, parents=True)
        code, stdout = self.run_cli("preflight")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "status=REFUSED reason=private-storage-invalid")
        self.assertFalse((self.report_path.parent / "receipt.json").exists())

        shutil.rmtree(self.report_path.parent)
        self.candidate_path.parent.mkdir(mode=0o700, parents=True)
        sibling = self.candidate_path.parent / "generated-sibling.gba"
        sibling.write_bytes(self.image)
        self.candidate_path.symlink_to(sibling)
        self.write_authorities()
        code, stdout = self.run_cli("preflight")
        self.assertEqual(code, 1)
        self.assertEqual(stdout, "status=BLOCKED_BEFORE_LAUNCH reason=private-storage-invalid")

    def test_profile_and_encoding_variants_fail_closed(self) -> None:
        malformed = self.make_request()
        malformed["profile"]["bios"] = "gba_bios.bin"
        with self.assertRaises(route.RouteError):
            route._parse_request(malformed)
        for data in (b"\xef\xbb\xbf{}", b"\xff", b"null", b"", b"{\"schema\":null}"):
            with self.assertRaises(route.RouteError):
                route._parse_request(route._json_bytes(data))

    def test_bounds_reject_boolean_fractional_and_excessive_values(self) -> None:
        for field, value in (
            ("runner_cycles", True),
            ("runner_cycles", 2.5),
            ("runner_cycles", route.MAX_RUNNER_CYCLES + 1),
            ("host_frames", False),
            ("host_frames", route.MAX_HOST_FRAMES + 1),
            ("watchdog_seconds", 0),
            ("watchdog_seconds", route.MAX_WATCHDOG_SECONDS + 1),
        ):
            malformed = self.make_request()
            malformed["bounds"][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(route.RouteError):
                route._parse_request(malformed)

    def test_requested_generated_runner_mode_refuses_missing_fixture(self) -> None:
        build_root = ROOT / "build"
        made_build_root = not build_root.exists()
        build_root.mkdir(exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(prefix="gamebloke-phase28-empty-runner-", dir=build_root) as build_dir:
                result = subprocess.run(
                    [sys.executable, str(Path(__file__).resolve()), "--runner-build-dir", build_dir],
                    cwd=ROOT,
                    text=True,
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
        finally:
            if made_build_root:
                try:
                    build_root.rmdir()
                except OSError:
                    pass
        self.assertEqual(
            (result.returncode, result.stdout.strip()),
            (1, "status=BLOCKED reason=runner-fixture-missing"),
        )


def run_generated_runner_mode(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--runner-build-dir", required=True)
    args = parser.parse_args(argv)
    try:
        results = route.run_generated_runner_integration(args.runner_build_dir)
        pass_runs = [item for item in results if item["fixture"]["id"] == "owned-arm-pass"]
        loop_runs = [item for item in results if item["fixture"]["id"] == "owned-arm-loop"]
        if len(pass_runs) != 2 or len(loop_runs) != 1:
            raise AssertionError("generated runner fixture set is incomplete")
        first, second = pass_runs
        if first["execution_id"] == second["execution_id"]:
            raise AssertionError("fresh pass executions reused an execution id")
        for field in ("fixture", "build", "profile", "input", "cycle_budget"):
            if first[field] != second[field]:
                raise AssertionError(f"fresh pass executions changed bound input: {field}")
        expected_identity = {
            field: first[field] for field in ("fixture", "build", "profile", "input", "cycle_budget")
        }
        substituted_identity = copy.deepcopy(first)
        substituted_identity["fixture"]["sha256"] = "0" * 64
        try:
            route._validate_generated_runner_record(substituted_identity, expected_identity)
        except route.RouteError:
            pass
        else:
            raise AssertionError("receipt accepted a substituted generated-input identity")
        substituted_native = copy.deepcopy(first)
        substituted_native["native_result"]["status"] = "TIMEOUT"
        try:
            route._validate_generated_runner_record(substituted_native, expected_identity)
        except route.RouteError:
            pass
        else:
            raise AssertionError("receipt accepted an altered native result")
        for item in results:
            native = item["native_result"]
            if not isinstance(native, dict) or native["schema"] != "gamebloke.result/1":
                raise AssertionError("native runner result was not preserved")
            if item["observations"]["complete_frame"] != native["phase10"]["frame"]:
                raise AssertionError("frame validity was normalized away")
            if item["observations"]["raw_video_artifact"]["present"] != native["raw_video"]["emitted"]:
                raise AssertionError("raw video artifact status was conflated")
            for name in ("libretro_callback", "retroarch_presentation", "input_response"):
                if item["observations"][name] != {"status": "unobserved", "reason": "runner-only"}:
                    raise AssertionError(f"runner result filled host-only observation: {name}")
        for item in pass_runs:
            native = item["native_result"]
            if native["fixture"]["ran"] is not True or native["status"] not in {"GUEST_STOP", "PASS"}:
                raise AssertionError("owned-arm-pass did not produce a guest outcome")
            if int(native["time"]["cycles"]) <= 0:
                raise AssertionError("owned-arm-pass made no guest progress")
        loop = loop_runs[0]["native_result"]
        if (loop["fixture"]["ran"] is not True or loop["status"] != "TIMEOUT"
                or loop["reason"] != "cycle-budget" or int(loop["time"]["cycles"]) <= 0):
            raise AssertionError("owned-arm-loop did not preserve budget exhaustion")
        if (loop["raw_video"]["requested"] is not True
                or not isinstance(loop["phase10"]["frame"].get("state"), str)
                or loop["raw_video"]["status"] == loop["phase10"]["frame"]["state"]):
            raise AssertionError("frame validity and raw artifact status were conflated")

        build_dir = Path(args.runner_build_dir).resolve(strict=True)
        runner = build_dir / "gamebloke-run"
        pass_fixture = build_dir / "generated" / "fixtures" / "owned-arm-pass.gba"
        loop_fixture = build_dir / "generated" / "fixtures" / "owned-arm-loop.gba"
        failure_controls = run_native_failure_controls(runner, pass_fixture, loop_fixture)
        loader_refusal = failure_controls["loader_refusal"]
        if (loader_refusal["status"] != "REFUSED" or loader_refusal["reason"] != "rom-too-short"
                or loader_refusal["fixture"]["ran"] is not False
                or loader_refusal["refusal"].get("postcondition") != "guest-not-executed"):
            raise AssertionError("native loader refusal was not preserved")
        pre_run_error = failure_controls["pre_run_error"]
        if (pre_run_error["status"] != "MISSING" or pre_run_error["fixture"]["ran"] is not False
                or pre_run_error["fixture"]["rom_sha256"] is not None):
            raise AssertionError("native pre-run error was not preserved")
        if failure_controls["watchdog_expired"] is not True:
            raise AssertionError("native process watchdog did not terminate the loop")
    except route.RouteError as exc:
        print(f"status=BLOCKED reason={route._safe_public_reason(exc.code)}")
        return 1
    except AssertionError as exc:
        reason = str(exc).replace("\n", " ").replace("=", "-")[:120] or "runner-check-failed"
        print(f"status=FAILED reason={reason}")
        return 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"status=FAILED reason={type(exc).__name__}")
        return 1
    print("status=PASS reason=generated-runner-integration")
    return 0


def run_native_failure_controls(runner: Path, pass_fixture: Path, loop_fixture: Path) -> dict[str, Any]:
    def invoke(args: list[str], timeout: float, stage: str) -> tuple[dict[str, Any] | None, bool]:
        process = subprocess.Popen(
            [str(runner), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=(os.name == "posix"),
        )
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            route._terminate_process_group(process)
            stdout, stderr = process.communicate()
            if process.poll() is None:
                raise AssertionError("watchdog left a runner process alive")
            return None, True
        if process.returncode not in (0, 1) or len(stderr) > 64 * 1024:
            raise AssertionError("native failure control did not return a bounded result")
        try:
            return route._strict_native_result(stdout), False
        except route.RouteError as exc:
            raise AssertionError(f"{stage} native result was malformed ({exc.code})") from exc

    with tempfile.TemporaryDirectory(prefix="gamebloke-phase28-runner-failures-", dir="/private/tmp") as temp_name:
        temp = Path(temp_name)
        os.chmod(temp, 0o700)
        neutral_input = temp / "neutral-input.txt"
        neutral_input.write_bytes(b"0 0\n")
        os.chmod(neutral_input, 0o600)
        short_rom = temp / "generated-short-rom.gba"
        short_rom.write_bytes(bytes(0xBF))
        os.chmod(short_rom, 0o600)
        missing_input = temp / "not-created-input.txt"
        refusal, timed_out = invoke([
            "--rom", str(short_rom), "--cycles", "500000", "--input-script", str(neutral_input),
        ], 10, "loader-refusal")
        if timed_out or refusal is None:
            raise AssertionError("loader refusal control timed out")
        missing, timed_out = invoke([
            "--rom", str(pass_fixture), "--cycles", "500000", "--input-script", str(missing_input),
        ], 10, "pre-run-error")
        if timed_out or missing is None:
            raise AssertionError("pre-run error control timed out")
        _, watchdog_expired = invoke([
            "--rom", str(loop_fixture), "--cycles", "50000000", "--input-script", str(neutral_input),
        ], 0.05, "watchdog")
    return {
        "loader_refusal": refusal,
        "pre_run_error": missing,
        "watchdog_expired": watchdog_expired,
    }


if __name__ == "__main__":
    if "--runner-build-dir" in sys.argv[1:]:
        raise SystemExit(run_generated_runner_mode(sys.argv[1:]))
    unittest.main(verbosity=2)
