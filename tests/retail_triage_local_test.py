#!/usr/bin/env python3
"""Generated-only controls for the private Phase 24 runner boundary."""

from __future__ import annotations

import copy
import contextlib
import hashlib
import importlib.util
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
from typing import Any
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "verify-retail-triage-local.py"
sys.dont_write_bytecode = True
SPEC = importlib.util.spec_from_file_location("retail_triage_local", SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise SystemExit("retail-triage-local: helper-load-failed")
retail = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = retail
SPEC.loader.exec_module(retail)


class TestFailure(Exception):
    pass


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise TestFailure(reason)


def generated_image() -> tuple[bytes, str, str]:
    image = bytearray(256)
    # ARM B . at 0x08000000. The logo window is original deterministic data.
    image[0:4] = bytes.fromhex("feffffea")
    image[4:0xA0] = bytes((index * 37 + 11) & 0xFF for index in range(156))
    title = b"GBL LOCAL TST"
    title = title[:12].ljust(12, b" ")
    game_code = b"TST0"
    image[0xA0:0xAC] = title
    image[0xAC:0xB0] = game_code
    image[0xBC] = 0
    image[0xBD] = (-sum(image[0xA0:0xBD]) - 0x19) & 0xFF
    return bytes(image), title.hex(), game_code.hex()


def generated_role_headers(case_ids: Any) -> dict[str, dict[str, Any]]:
    _image, title_hex, game_code_hex = generated_image()
    return {
        case_id: {
            "title_hex": title_hex,
            "game_code_hex": game_code_hex,
            "revision": 0,
        }
        for case_id in case_ids
    }


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def generated_workspace(build_dir: Path, runner_path: Path) -> tuple[Path, str]:
    """Create fresh source-built control metadata under ignored build output."""
    workspace = Path(tempfile.mkdtemp(prefix="retail-controls-", dir=build_dir))
    os.chmod(workspace, 0o700)
    private_root = workspace / "private"
    private_root.mkdir(mode=0o700)
    image, title_hex, game_code_hex = generated_image()
    input_data = b"0 0\n"
    image_path = private_root / "images" / "tracer.gba"
    input_path = private_root / "inputs" / "neutral.txt"
    image_path.parent.mkdir(mode=0o700)
    input_path.parent.mkdir(mode=0o700)
    image_path.write_bytes(image)
    input_path.write_bytes(input_data)
    os.chmod(image_path, 0o600)
    os.chmod(input_path, 0o600)
    logo_sha = hashlib.sha256(image[4:0xA0]).hexdigest()
    build_binding = retail._build_binding(ROOT, runner_path.resolve())
    profile_sha = hashlib.sha256((ROOT / "profiles/agb.json").read_bytes()).hexdigest()
    manifest = {
        "schema": "gamebloke.retail-probe/1",
        "build": build_binding,
        "profile": {
            "path": "profiles/agb.json",
            "sha256": profile_sha,
            "id": "agb",
            "profile_version": 16,
            "boot": "direct-start",
            "bios_provider": "none",
            "cart": {"kind": "rom-only"},
        },
        "output_root": "attempts",
        "cases": [
            {
                "id": "tracer",
                "title": "Generated local tracer",
                "region": "USA",
                "revision": 0,
                "backup_device": "unknown",
                "source": {
                    "kind": "generated-for-local-test",
                    "reference": "phase24-original-control",
                    "revision": "generated-1",
                    "permitted_use": ["local-test-only"],
                },
                "image_path": "images/tracer.gba",
                "image_sha256": hashlib.sha256(image).hexdigest(),
                "header": {
                    "title_hex": title_hex,
                    "game_code_hex": game_code_hex,
                    "revision": 0,
                },
                "input_path": "inputs/neutral.txt",
                "input_sha256": hashlib.sha256(input_data).hexdigest(),
                "cycle_budget": "4096",
            }
        ],
    }
    manifest_path = private_root / "manifest.json"
    write_json(manifest_path, manifest)
    return manifest_path, logo_sha


def generated_route_workspace(
    build_dir: Path,
    runner_path: Path,
    case_titles: dict[str, str],
) -> tuple[Path, str]:
    manifest_path, logo_sha = generated_workspace(build_dir, runner_path)
    manifest = load_manifest(manifest_path)
    template = manifest["cases"][0]
    private_root = manifest_path.parent
    generated_image_path = private_root / "images" / "tracer.gba"
    scoped_image_path = private_root / "gameplay-test" / "route-control.gba"
    scoped_image_path.parent.mkdir(mode=0o700)
    shutil.copyfile(generated_image_path, scoped_image_path)
    os.chmod(scoped_image_path, 0o600)
    cases = []
    for case_id, title in case_titles.items():
        case = copy.deepcopy(template)
        case["id"] = case_id
        case["title"] = title
        case["image_path"] = "gameplay-test/route-control.gba"
        case["source"] = {
            "kind": "owner-approved",
            "reference": "self-asserted-control-metadata",
            "revision": "generated-1",
            "permitted_use": ["local-only"],
        }
        cases.append(case)
    manifest["cases"] = cases
    write_json(manifest_path, manifest)
    write_json(
        private_root / retail.APPROVED_BINDINGS_FILENAME,
        {
            "schema": "gamebloke.phase24-candidate-bindings/1",
            "authority": "owner-authorized-local-gba-phase24-scope",
            "permitted_use": "local-only",
            "roles": {
                case["id"]: {
                    "image_path": case["image_path"],
                    "image_sha256": case["image_sha256"],
                    "image_bytes": scoped_image_path.stat().st_size,
                    "header": case["header"],
                }
                for case in cases
            },
        },
    )
    return manifest_path, logo_sha


def refresh_generated_role_binding(manifest_path: Path, case_id: str) -> None:
    """Enroll a changed generated control image as a fresh synthetic identity."""
    manifest = load_manifest(manifest_path)
    case = next(item for item in manifest["cases"] if item["id"] == case_id)
    image_path = manifest_path.parent / case["image_path"]
    image = image_path.read_bytes()
    receipt_path = manifest_path.parent / retail.APPROVED_BINDINGS_FILENAME
    receipt = load_manifest(receipt_path)
    receipt["roles"][case_id] = {
        "image_path": case["image_path"],
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "image_bytes": len(image),
        "header": case["header"],
    }
    write_json(receipt_path, receipt)


def run_tracer(runner_path: Path, build_dir: Path) -> dict[str, Any]:
    manifest_path, logo_sha = generated_workspace(build_dir, runner_path)
    private_root = manifest_path.parent
    workspace = private_root.parent
    sentinel = workspace / "runner-started"
    metadata = retail._preflight(
        manifest_path,
        repo_root=ROOT,
        private_root=private_root,
        selected_case_id="tracer",
        test_logo_sha256=logo_sha,
        test_mode=True,
    )
    require(not sentinel.exists(), "metadata-preflight-started-runner")
    require(metadata.selected_case is not None, "metadata-preflight-not-admitted")
    receipt = retail._test_run_case(
        manifest_path,
        repo_root=ROOT,
        private_root=private_root,
        case_id="tracer",
        logo_sha256=logo_sha,
        spawn_sentinel=sentinel,
        watchdog_seconds=8.0,
    )
    require(sentinel.is_file(), "valid-input-did-not-reach-runner")
    native = receipt.get("runner")
    require(isinstance(native, dict), "real-runner-result-missing")
    require(receipt["wrapper"]["status"] == "TIMEOUT",
            "generated-run-status-" + str(receipt["wrapper"]["status"])
            + ":" + str(receipt["wrapper"]["reason"])
            + ":" + ",".join(receipt["wrapper"]["validation_errors"])
            + ":native=" + str(native.get("status")) + "/"
            + str(native.get("reason")) + "/" + str(native.get("termination")))
    require(native.get("status") == "TIMEOUT", "native-cycle-timeout-missing")
    require(native.get("reason") == "cycle-budget", "native-timeout-reason-mismatch")
    require(native.get("termination") == "timeout", "native-termination-mismatch")
    require(native.get("fixture", {}).get("ran") is True, "generated-content-not-run")
    require(native.get("fixture", {}).get("rom_sha256") == hashlib.sha256(
        (private_root / "images/tracer.gba").read_bytes()
    ).hexdigest(), "actual-image-digest-mismatch")
    timeline = native.get("claim", {}).get("input_timeline", {})
    require(timeline.get("kind") == "script", "input-timeline-not-bound")
    require(timeline.get("sha256") == metadata.canonical_input_sha256,
            "canonical-timeline-digest-mismatch")
    time_doc = native.get("time", {})
    cycles = int(time_doc.get("cycles", "0"))
    instructions = int(time_doc.get("instructions", "0"))
    require(cycles > 0 and cycles <= 4096, "guest-progress-outside-bound")
    require(instructions > 0, "instruction-progress-missing")
    receipt_path = Path(receipt["private_receipt_path"])
    require(receipt_path.is_file(), "private-receipt-missing")
    require(stat.S_IMODE(receipt_path.stat().st_mode) == 0o600,
            "private-receipt-permissions-not-restricted")
    require(receipt.get("first_confirmed_checkpoint") is None,
            "generic-runner-result-became-title-checkpoint")
    require(receipt.get("first_unmet_prerequisite") is None,
            "timeout-created-unmet-prerequisite")
    require(receipt.get("progress_assessment", {}).get("state") == "unknown",
            "single-result-inferred-progress-state")
    return receipt


def load_manifest(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def title_claim(state: str) -> dict[str, Any]:
    return {
        "state": state,
        "kind": "human-visual-review",
        "evidence_sha256": "e" * 64,
        "observation": "synthetic title-specific transition",
        "attempt_ids": ["attempt-a", "attempt-b"],
        "fresh_replays_match": True,
        "input_binding": {
            "image_sha256": "a" * 64,
            "input_timeline_sha256": "b" * 64,
            "profile_sha256": "c" * 64,
            "runner_sha256": "d" * 64,
        },
    }

class RetailTriageLocalTest(unittest.TestCase):
    runner_path: Path
    build_dir: Path

    def _new_workspace(self) -> tuple[Path, Path, str, dict[str, Any]]:
        manifest_path, logo_sha = generated_workspace(self.build_dir, self.runner_path)
        return manifest_path, manifest_path.parent.parent, logo_sha, load_manifest(manifest_path)

    def _refusal(
        self,
        manifest_path: Path,
        workspace: Path,
        private_root: Path,
        logo_sha: str,
        expected_code: str,
    ) -> None:
        sentinel = workspace / "runner-started"
        with self.assertRaises(retail.RetailError) as caught:
            retail._test_run_case(
                manifest_path,
                repo_root=ROOT,
                private_root=private_root,
                case_id="tracer",
                logo_sha256=logo_sha,
                spawn_sentinel=sentinel,
            )
        self.assertEqual(caught.exception.code, expected_code)
        self.assertFalse(sentinel.exists(), "refused input touched the runner sentinel")

    def _refuse_mutation(
        self,
        change,
        expected_code: str,
    ) -> None:
        manifest_path, workspace, logo_sha, manifest = self._new_workspace()
        private_root = manifest_path.parent
        change(manifest, workspace, private_root)
        write_json(manifest_path, manifest)
        self._refusal(manifest_path, workspace, private_root, logo_sha, expected_code)

    def test_tracer(self) -> None:
        receipt = run_tracer(self.runner_path, self.build_dir)
        self.assertEqual(receipt["runner"]["status"], "TIMEOUT")
        self.assertEqual(receipt["runner"]["reason"], "cycle-budget")

    def test_profile_binding_defaults_to_tracked_logo_authority(self) -> None:
        profile_sha, logo_sha = retail._profile_binding(ROOT)
        expected_profile_sha = hashlib.sha256(
            (ROOT / "profiles/agb.json").read_bytes()
        ).hexdigest()
        self.assertEqual(profile_sha, expected_profile_sha)
        self.assertRegex(logo_sha, r"^[0-9a-f]{64}$")

    def test_exception_trace_capture_has_bounded_capacity(self) -> None:
        manifest_path, logo_sha = generated_workspace(self.build_dir, self.runner_path)
        manifest = load_manifest(manifest_path)
        image_path = manifest_path.parent / manifest["cases"][0]["image_path"]
        image = bytearray(image_path.read_bytes())
        image[0:4] = bytes.fromhex("000000ef")
        image_path.write_bytes(image)
        manifest["cases"][0]["image_sha256"] = hashlib.sha256(image).hexdigest()
        write_json(manifest_path, manifest)
        admission = retail._preflight(
            manifest_path,
            repo_root=ROOT,
            private_root=manifest_path.parent,
            selected_case_id="tracer",
            test_logo_sha256=logo_sha,
            test_mode=True,
        )
        receipt = retail._run_admitted(
            admission,
            watchdog_seconds=8.0,
            trace_mask=4,
        )
        self.assertEqual(receipt["wrapper"]["status"], "GUEST_STOP")
        self.assertEqual(receipt["runner"]["reason"], "no-bios-swi")
        trace = receipt["runner"].get("trace")
        self.assertIsInstance(trace, dict)
        self.assertTrue(trace["complete"])
        self.assertGreater(int(trace["count"]), 0)
        self.assertLessEqual(int(trace["count"]), retail.TRACE_RECORD_CAPACITY)

    def test_output_alias_is_rejected_before_spawn(self) -> None:
        def create_alias(manifest, workspace, private_root):
            outside = workspace / "outside-output"
            outside.mkdir(mode=0o700)
            (private_root / "output-alias").symlink_to(outside, target_is_directory=True)
            manifest["output_root"] = "output-alias"

        self._refuse_mutation(create_alias, "output-boundary")

    def test_candidate_build_profile_and_permission_fail_closed(self) -> None:
        self._refuse_mutation(
            lambda manifest, _workspace, _root: manifest["cases"][0].update(
                image_path="images/missing.gba"), "candidate-missing"
        )

        def changed_image(_manifest, _workspace, private_root):
            image = bytearray((private_root / "images/tracer.gba").read_bytes())
            image[-1] ^= 0x01
            (private_root / "images/tracer.gba").write_bytes(image)

        self._refuse_mutation(changed_image, "candidate-identity")
        self._refuse_mutation(
            lambda manifest, _workspace, _root: manifest["build"].update(
                runner_sha256="0" * 64), "runner-binding"
        )
        self._refuse_mutation(
            lambda manifest, _workspace, _root: manifest["profile"].update(
                profile_version=15), "profile-binding"
        )
        self._refuse_mutation(
            lambda manifest, _workspace, _root: manifest["cases"][0]["source"].update(
                permitted_use=[]), "manifest-invalid"
        )
        self._refuse_mutation(
            lambda manifest, _workspace, _root: manifest["cases"][0].update(
                backup_device={}), "candidate-identity"
        )

        def changed_header(manifest, _workspace, _root):
            manifest["cases"][0]["header"]["title_hex"] = "00" * 12

        self._refuse_mutation(changed_header, "candidate-identity")
        self._refuse_mutation(
            lambda manifest, _workspace, _root: manifest["cases"][0].update(
                revision=1), "candidate-identity"
        )

    def test_production_admission_enforces_owner_path_scope(self) -> None:
        manifest_path, logo_sha = generated_route_workspace(
            self.build_dir, self.runner_path, retail.APPROVED_TITLES
        )
        private_root = manifest_path.parent
        invalid_paths = (
            "images/tracer.gba",
            "gameplay-test/nested/route-control.gba",
            "gameplay-test/route-control.agb",
            "gameplay-test/../gameplay-test/route-control.gba",
        )
        with (
            patch.object(
                retail,
                "APPROVED_HEADERS",
                generated_role_headers(retail.APPROVED_TITLES),
            ),
            patch.object(retail, "_profile_binding", return_value=(
                hashlib.sha256((ROOT / "profiles/agb.json").read_bytes()).hexdigest(),
                logo_sha,
            )),
        ):
            for raw_path in invalid_paths:
                with self.subTest(image_path=raw_path):
                    manifest = load_manifest(manifest_path)
                    for case in manifest["cases"]:
                        case["image_path"] = raw_path
                    write_json(manifest_path, manifest)
                    with self.assertRaises(retail.RetailError) as caught:
                        retail._preflight(
                            manifest_path,
                            repo_root=ROOT,
                            private_root=private_root,
                            selected_case_id=retail.PRIMARY_CASE_ID,
                        )
                    self.assertEqual(caught.exception.code, "permission-missing")

            manifest = load_manifest(manifest_path)
            for case in manifest["cases"]:
                case["image_path"] = "gameplay-test/route-control.gba"
            manifest["cases"][0]["input_path"] = "owner-private.sav"
            write_json(manifest_path, manifest)
            with self.assertRaises(retail.RetailError) as caught:
                retail._preflight(
                    manifest_path,
                    repo_root=ROOT,
                    private_root=private_root,
                    selected_case_id=retail.PRIMARY_CASE_ID,
                )
            self.assertEqual(caught.exception.code, "permission-missing")

            manifest["cases"][0]["input_path"] = "inputs/neutral.txt"
            write_json(manifest_path, manifest)
            (private_root / retail.APPROVED_BINDINGS_FILENAME).unlink()
            with self.assertRaises(retail.RetailError) as caught:
                retail._preflight(
                    manifest_path,
                    repo_root=ROOT,
                    private_root=private_root,
                    selected_case_id=retail.PRIMARY_CASE_ID,
                )
            self.assertEqual(caught.exception.code, "permission-missing")

    def test_production_role_header_cannot_be_redefined_by_manifest(self) -> None:
        manifest_path, logo_sha = generated_route_workspace(
            self.build_dir, self.runner_path, retail.APPROVED_TITLES
        )
        private_root = manifest_path.parent
        image, _title_hex, _code_hex = generated_image()
        other_image = bytearray(image)
        other_image[0xA0:0xAC] = b"OTHER IMAGE!"
        other_image[0xAC:0xB0] = b"OTHR"
        other_image[0xBD] = (-sum(other_image[0xA0:0xBD]) - 0x19) & 0xFF
        other_path = private_root / "gameplay-test" / "other.gba"
        other_path.write_bytes(other_image)
        os.chmod(other_path, 0o600)
        other_header = {
            "title_hex": bytes(other_image[0xA0:0xAC]).hex(),
            "game_code_hex": bytes(other_image[0xAC:0xB0]).hex(),
            "revision": int(other_image[0xBC]),
        }
        same_header_image = bytearray(image)
        same_header_image[-1] ^= 0x01
        with (
            patch.object(
                retail,
                "APPROVED_HEADERS",
                generated_role_headers(retail.APPROVED_TITLES),
            ),
            patch.object(retail, "_profile_binding", return_value=(
                hashlib.sha256((ROOT / "profiles/agb.json").read_bytes()).hexdigest(),
                logo_sha,
            )),
        ):
            for redefine_header in (True, False):
                manifest = load_manifest(manifest_path)
                primary = next(
                    case for case in manifest["cases"]
                    if case["id"] == retail.PRIMARY_CASE_ID
                )
                primary["image_path"] = (
                    "gameplay-test/other.gba"
                    if redefine_header
                    else "gameplay-test/route-control.gba"
                )
                if not redefine_header:
                    (private_root / primary["image_path"]).write_bytes(same_header_image)
                changed_image = other_image if redefine_header else same_header_image
                primary["image_sha256"] = hashlib.sha256(changed_image).hexdigest()
                if redefine_header:
                    primary["header"] = other_header
                write_json(manifest_path, manifest)
                with self.subTest(manifest_redefines_header=redefine_header):
                    with self.assertRaises(retail.RetailError) as caught:
                        retail._preflight(
                            manifest_path,
                            repo_root=ROOT,
                            private_root=private_root,
                            selected_case_id=retail.PRIMARY_CASE_ID,
                        )
                    self.assertEqual(caught.exception.code, "candidate-identity")

    def test_malformed_preflight_records_are_ignored_and_probe_status_is_safe(self) -> None:
        workspace = Path(tempfile.mkdtemp(
            prefix="retail-preflight-controls-", dir=self.build_dir
        ))
        try:
            preflight_dir = workspace / "preflight"
            preflight_dir.mkdir(mode=0o700)
            digest = "a" * 64
            base = {
                "schema": "gamebloke.retail-preflight/1",
                "case_id": retail.PRIMARY_CASE_ID,
                "manifest_sha256": digest,
                "state": "ADMITTED",
                "created_epoch": 10,
                "created_epoch_ns": 10_000_000_001,
                "reason": "metadata-valid",
            }
            prefix = retail.PRIMARY_CASE_ID + "-"
            write_json(preflight_dir / (prefix + "m-old.json"), base)
            write_json(
                preflight_dir / (prefix + "n-new.json"),
                dict(
                    base,
                    state="REFUSED",
                    reason="candidate-identity",
                    created_epoch=10,
                    created_epoch_ns=10_000_000_002,
                ),
            )
            for name, change in (
                ("a-list-epoch.json", {"created_epoch": []}),
                ("b-object-epoch.json", {"created_epoch": {"x": 1}}),
                ("c-bool-epoch.json", {"created_epoch": True}),
                ("d-list-state.json", {"state": []}),
                ("e-object-state.json", {"state": {"x": 1}}),
                ("g-list-nanoseconds.json", {"created_epoch_ns": []}),
            ):
                write_json(preflight_dir / (prefix + name), dict(base, **change))
            write_json(preflight_dir / (prefix + "f-non-object.json"), ["not", "a", "record"])

            records = retail._preflight_records(workspace, retail.PRIMARY_CASE_ID)
            self.assertEqual(len(records), 2)
            latest = retail._latest_preflight(workspace, retail.PRIMARY_CASE_ID, digest)
            self.assertIsNotNone(latest)
            self.assertEqual(latest["state"], "REFUSED")
            self.assertEqual(latest["created_epoch"], 10)
            self.assertEqual(latest["created_epoch_ns"], 10_000_000_002)
            self.assertFalse(retail.probe_order_allowed(
                retail.HAMTARO_CASE_ID,
                primary_preflight_status=[],
                primary_attempt_present=False,
                alternate_authorized=False,
            ))
            self.assertFalse(retail.probe_order_allowed(
                retail.ALTERNATE_CASE_ID,
                primary_preflight_status={"state": "ADMITTED"},
                primary_attempt_present=True,
                alternate_authorized=True,
            ))
        finally:
            shutil.rmtree(workspace, ignore_errors=True)

    def test_stale_primary_refusal_does_not_unlock_independent_probe(self) -> None:
        manifest_path, logo_sha = generated_route_workspace(
            self.build_dir, self.runner_path, retail.APPROVED_TITLES
        )
        private_root = manifest_path.parent
        profile_sha = hashlib.sha256((ROOT / "profiles/agb.json").read_bytes()).hexdigest()
        with (
            patch.object(
                retail,
                "APPROVED_HEADERS",
                generated_role_headers(retail.APPROVED_TITLES),
            ),
            patch.object(retail, "_profile_binding", return_value=(profile_sha, logo_sha)),
        ):
            retail._save_preflight(
                private_root,
                manifest_path,
                retail.PRIMARY_CASE_ID,
                admission=None,
                error="candidate-missing",
            )
            self.assertFalse(retail._probe_order_allowed(
                manifest_path,
                private_root,
                load_manifest(manifest_path),
                retail.HAMTARO_CASE_ID,
            ))
            with patch.object(
                retail,
                "_verified_preflight",
                side_effect=retail.RetailError("storage-boundary"),
            ):
                self.assertFalse(retail._probe_order_allowed(
                    manifest_path,
                    private_root,
                    load_manifest(manifest_path),
                    retail.HAMTARO_CASE_ID,
                ))

    def test_untrusted_runner_status_shape_is_a_validation_error(self) -> None:
        errors = retail.validate_native_result(
            {
                "schema": "gamebloke.result/1",
                "status": [],
                "fixture": {},
                "claim": {},
            },
            image_sha256="a" * 64,
            input_sha256="b" * 64,
            canonical_input_sha256="c" * 64,
            budget=4096,
            exit_code=1,
        )
        self.assertIn("status-shape", errors)

    def test_input_bindings_and_timeline_constraints_fail_before_spawn(self) -> None:
        self._refuse_mutation(
            lambda manifest, _workspace, _root: manifest["cases"][0].update(
                input_sha256="0" * 64), "input-binding"
        )
        self._refuse_mutation(
            lambda manifest, _workspace, private_root: (private_root / "inputs/neutral.txt").unlink(),
            "input-binding",
        )
        for script in (
            b"0 1024\n",
            b"8 0\n4 0\n",
            b"18446744073709551616 0\n",
            b"0  0\n",
            b"0 0\n" * 257,
        ):
            with self.subTest(script_kind=len(script)):
                def invalid_timeline(manifest, _workspace, private_root, data=script):
                    path = private_root / "inputs/neutral.txt"
                    path.write_bytes(data)
                    manifest["cases"][0]["input_sha256"] = hashlib.sha256(data).hexdigest()
                self._refuse_mutation(invalid_timeline, "timeline-invalid")
        self._refuse_mutation(
            lambda manifest, _workspace, _root: manifest["cases"][0].update(
                cycle_budget="0"), "timeline-invalid"
        )

    def test_media_bounds_header_checksum_and_path_containment(self) -> None:
        def checksum_changed_digest(manifest, _workspace, private_root):
            image = bytearray((private_root / "images/tracer.gba").read_bytes())
            image[0xB0] ^= 1
            image[0xBD] = (-sum(image[0xA0:0xBD]) - 0x19) & 0xFF
            self.assertEqual(image[0xBD], (-sum(image[0xA0:0xBD]) - 0x19) & 0xFF)
            (private_root / "images/tracer.gba").write_bytes(image)

        self._refuse_mutation(checksum_changed_digest, "candidate-identity")

        def oversized(manifest, _workspace, private_root):
            path = private_root / "images/oversized.gba"
            with path.open("wb") as image:
                image.truncate(retail.MAX_ROM_BYTES + 1)
            manifest["cases"][0]["image_path"] = "images/oversized.gba"
            manifest["cases"][0]["image_sha256"] = "0" * 64

        self._refuse_mutation(oversized, "candidate-identity")

        def odd_sized(manifest, _workspace, private_root):
            path = private_root / "images/odd.gba"
            path.write_bytes(b"x" * 193)
            manifest["cases"][0]["image_path"] = "images/odd.gba"
            manifest["cases"][0]["image_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()

        self._refuse_mutation(odd_sized, "candidate-identity")

        self._refuse_mutation(
            lambda manifest, _workspace, _root: manifest["cases"][0].update(
                image_path="../escape.gba"), "storage-boundary"
        )

        def symlink_escape(manifest, workspace, private_root):
            target = workspace / "outside-image.gba"
            target.write_bytes((private_root / "images/tracer.gba").read_bytes())
            (private_root / "images/escape.gba").symlink_to(target)
            manifest["cases"][0]["image_path"] = "images/escape.gba"

        self._refuse_mutation(symlink_escape, "storage-boundary")
        with self.assertRaises(retail.RetailError) as caught:
            retail._contained_path(ROOT, "AGENTS.md", must_exist=True, kind="file")
        self.assertEqual(caught.exception.code, "storage-boundary")

    def test_ci_refusal_does_not_echo_canary_or_read_manifest(self) -> None:
        canary = "PRIVATE-CANARY-24-01-02"
        environment = os.environ.copy()
        environment["CI"] = "1"
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "preflight", "--manifest", canary],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env=environment,
            timeout=5,
            check=False,
            text=True,
        )
        combined = result.stdout + result.stderr
        self.assertEqual(result.returncode, 2)
        self.assertNotIn(canary, combined)
        self.assertEqual(combined.strip(), "status=REFUSED reason=ci-refused")

    def test_receipt_rejects_false_bindings_exit_mismatch_budget_and_scene(self) -> None:
        receipt = run_tracer(self.runner_path, self.build_dir)
        validate = getattr(retail, "validate_receipt", None)
        self.assertTrue(callable(validate), "receipt validation entry point is missing")
        admission = receipt["admission"]
        expected = {
            "case_id": admission["case_id"],
            "image_sha256": admission["image_sha256"],
            "input_file_sha256": admission["input_file_sha256"],
            "canonical_input_sha256": admission["input_timeline_sha256"],
            "profile_sha256": admission["profile_sha256"],
            "build": admission["build"],
            "cycle_budget": 4096,
        }
        self.assertEqual(validate(receipt, expected=expected), [])
        mutations = []
        false_binding = copy.deepcopy(receipt)
        false_binding["admission"]["image_sha256"] = "0" * 64
        mutations.append((false_binding, "binding"))
        exit_mismatch = copy.deepcopy(receipt)
        exit_mismatch["host"]["process_exit"] = 0
        mutations.append((exit_mismatch, "exit"))
        over_budget = copy.deepcopy(receipt)
        over_budget["runner"]["time"]["cycles"] = "4097"
        mutations.append((over_budget, "time"))
        fake_scene = copy.deepcopy(receipt)
        fake_scene["title_evidence"] = {"state": "confirmed", "source": "mailbox"}
        mutations.append((fake_scene, "scene"))
        for mutated, expected_error in mutations:
            with self.subTest(receipt_error=expected_error):
                errors = validate(mutated, expected=expected)
                self.assertTrue(errors, "mutated receipt was accepted")

    def test_wrapper_retains_guest_and_host_outcomes_separately(self) -> None:
        receipt = run_tracer(self.runner_path, self.build_dir)
        classify = getattr(retail, "classify_wrapper_outcome", None)
        self.assertTrue(callable(classify), "host and guest outcome classifier is missing")
        guest_timeout = classify(
            receipt["runner"], watchdog_expired=False, validation_errors=[]
        )
        self.assertEqual(guest_timeout, {"status": "TIMEOUT", "reason": "cycle-budget"})
        watchdog = classify(
            receipt["runner"], watchdog_expired=True, validation_errors=[]
        )
        self.assertEqual(watchdog, {"status": "HARNESS_FAIL", "reason": "host-watchdog"})
        malformed = classify(None, watchdog_expired=False, validation_errors=["shape"])
        self.assertEqual(malformed, {"status": "HARNESS_FAIL", "reason": "runner-result-invalid"})
        stopped = copy.deepcopy(receipt["runner"])
        stopped.update(status="GUEST_STOP", reason="cpu-halt", termination="halt")
        self.assertEqual(
            classify(stopped, watchdog_expired=False, validation_errors=[]),
            {"status": "GUEST_STOP", "reason": "cpu-halt"},
        )
        missing = copy.deepcopy(receipt["runner"])
        missing.update(status="MISSING", reason="input-file-not-found")
        self.assertEqual(
            classify(missing, watchdog_expired=False, validation_errors=[]),
            {"status": "MISSING", "reason": "input-file-not-found"},
        )

    def test_status_alone_is_not_a_stall_and_replays_need_independent_evidence(self) -> None:
        self.assertEqual(
            retail.assess_stall([
                {"attempt_id": "a", "cycle_budget": 4096, "status": "TIMEOUT"},
                {"attempt_id": "b", "cycle_budget": 8192, "status": "TIMEOUT"},
            ])["state"],
            "unknown",
        )
        first = {
            "attempt_id": "a", "cycle_budget": 4096, "sample_interval_cycles": 1024,
            "input_binding": {
                "image_sha256": "a" * 64,
                "input_timeline_sha256": "b" * 64,
                "profile_sha256": "c" * 64,
                "runner_sha256": "d" * 64,
            },
            "progress_samples": [
                {"cycle": "0", "witness": "pc:08000000"},
                {"cycle": "1024", "witness": "pc:08000000"},
            ],
        }
        second = {
            "attempt_id": "b", "cycle_budget": 8192, "sample_interval_cycles": 1024,
            "input_binding": copy.deepcopy(first["input_binding"]),
            "progress_samples": [
                {"cycle": "0", "witness": "pc:08000000"},
                {"cycle": "1024", "witness": "pc:08000000"},
            ],
        }
        self.assertEqual(retail.assess_stall([first, second])["state"], "stall")
        a = run_tracer(self.runner_path, self.build_dir)
        b = run_tracer(self.runner_path, self.build_dir)
        self.assertNotEqual(a["attempt_id"], b["attempt_id"])
        self.assertTrue(retail.replay_equivalent(a["runner"], b["runner"]))

    def test_route_policy_does_not_switch_on_timeout_or_unexplained_stop(self) -> None:
        policy = getattr(retail, "route_disposition", None)
        self.assertTrue(callable(policy), "route-policy evaluator is missing")
        primary = {
            "preflight_status": "ADMITTED",
            "attempts": [
                {"status": "TIMEOUT", "reason": "cycle-budget"},
                {"status": "TIMEOUT", "reason": "cycle-budget"},
            ],
            "blocker": None,
        }
        alternate = {
            "preflight_status": "ADMITTED",
            "attempts": [{"status": "PASS", "reason": "mailbox-complete"}],
        }
        decision = policy(primary, alternate)
        self.assertEqual(decision["status"], "pending")
        self.assertFalse(decision["fallback_eligible"])
        self.assertIsNone(decision["selected_route"])

    def test_route_policy_requires_replay_bound_primary_blocker(self) -> None:
        policy = getattr(retail, "route_disposition", None)
        self.assertTrue(callable(policy), "route-policy evaluator is missing")
        blocker = title_claim("first-blocker")
        blocker["scope_collision"] = "v7.0-primary-endpoint"
        primary = {"preflight_status": "ADMITTED", "blocker": blocker}
        self.assertTrue(policy(primary)["fallback_eligible"])
        blocker["attempt_ids"] = ["attempt-a"]
        self.assertFalse(policy(primary)["fallback_eligible"])

    def test_route_policy_selects_alternate_only_with_its_own_target_evidence(self) -> None:
        policy = getattr(retail, "route_disposition", None)
        self.assertTrue(callable(policy), "route-policy evaluator is missing")
        blocker = title_claim("first-blocker")
        blocker["scope_collision"] = "v7.0-primary-endpoint"
        primary = {"preflight_status": "ADMITTED", "blocker": blocker}
        alternate = {
            "preflight_status": "ADMITTED",
            "target_checkpoint": title_claim("confirmed"),
            "scope_fit": "in-scope",
        }
        self.assertEqual(policy(primary, alternate)["selected_route"], "warioware-inc")
        alternate["target_checkpoint"] = None
        decision = policy(primary, alternate)
        self.assertTrue(decision["fallback_eligible"])
        self.assertIsNone(decision["selected_route"])

    def test_scope_expansion_keeps_alternate_pending_for_owner_decision(self) -> None:
        blocker = title_claim("first-blocker")
        blocker.update(
            scope_collision="v7.0-primary-endpoint",
            scope_expansion="bios",
        )
        alternate = {
            "preflight_status": "ADMITTED",
            "target_checkpoint": title_claim("confirmed"),
            "scope_fit": "in-scope",
        }
        decision = retail.route_disposition(
            {"preflight_status": "ADMITTED", "blocker": blocker}, alternate
        )
        self.assertEqual(decision["status"], "owner-decision")
        self.assertFalse(decision["fallback_eligible"])
        self.assertTrue(decision["scope_decision_required"])
        self.assertIsNone(decision["selected_route"])

    def test_route_policy_keeps_in_scope_primary_checkpoint_selected(self) -> None:
        policy = getattr(retail, "route_disposition", None)
        self.assertTrue(callable(policy), "route-policy evaluator is missing")
        primary = {
            "preflight_status": "ADMITTED",
            "checkpoint": title_claim("confirmed"),
            "scope_fit": "in-scope",
        }
        self.assertEqual(policy(primary)["selected_route"], "mario-kart-super-circuit")

    def test_changed_input_manifest_invalidates_route_and_alternate_authorization(self) -> None:
        role_titles = {
            "primary-control": "Primary generated control",
            "alternate-control": "Alternate generated control",
            "scene-control": "Scene generated control",
        }
        profile_sha = hashlib.sha256((ROOT / "profiles/agb.json").read_bytes()).hexdigest()
        manifest_path, logo_sha = generated_route_workspace(
            self.build_dir, self.runner_path, role_titles
        )
        private_root = manifest_path.parent
        manifest = load_manifest(manifest_path)
        with (
            patch.object(retail, "PRIMARY_CASE_ID", "primary-control"),
            patch.object(retail, "ALTERNATE_CASE_ID", "alternate-control"),
            patch.object(retail, "HAMTARO_CASE_ID", "scene-control"),
            patch.object(retail, "APPROVED_TITLES", role_titles),
            patch.object(retail, "APPROVED_HEADERS", generated_role_headers(role_titles)),
            patch.object(retail, "_profile_binding", return_value=(profile_sha, logo_sha)),
        ):
            admission = retail._preflight(
                manifest_path,
                repo_root=ROOT,
                private_root=private_root,
                selected_case_id="primary-control",
            )
            receipts = [
                retail._run_admitted(admission, watchdog_seconds=8.0)
                for _ in range(2)
            ]
            binding = receipts[0]["admission"]
            blocker = title_claim("first-blocker")
            blocker.update(
                attempt_ids=[item["attempt_id"] for item in receipts],
                scope_collision="v7.0-primary-endpoint",
                input_binding={
                    "image_sha256": binding["image_sha256"],
                    "input_timeline_sha256": binding["input_timeline_sha256"],
                    "profile_sha256": binding["profile_sha256"],
                    "runner_sha256": binding["build"]["runner_sha256"],
                },
            )
            write_json(
                private_root / "decisions/route.json",
                {
                    "schema": "gamebloke.retail-route/1",
                    "primary": {"preflight_status": "ADMITTED", "blocker": blocker},
                },
            )

            changed_input = b"0 0\n1 1\n"
            input_path = private_root / manifest["cases"][0]["input_path"]
            input_path.write_bytes(changed_input)
            manifest["cases"][0]["input_sha256"] = hashlib.sha256(changed_input).hexdigest()
            write_json(manifest_path, manifest)
            current = retail._preflight(
                manifest_path,
                repo_root=ROOT,
                private_root=private_root,
                selected_case_id="primary-control",
            )
            retail._save_preflight(
                private_root, manifest_path, "primary-control",
                admission=current, error=None,
            )
            current_preflight, current_admission, preflight_valid = retail._verified_preflight(
                manifest_path,
                repo_root=ROOT,
                private_root=private_root,
                manifest=current.manifest,
                case_id="primary-control",
            )
            self.assertTrue(preflight_valid)
            self.assertIsNotNone(current_preflight)
            self.assertIsNotNone(current_admission)
            current_receipts, attempts_valid = retail._verified_attempts(
                manifest_path,
                repo_root=ROOT,
                private_root=private_root,
                manifest=current.manifest,
                case_id="primary-control",
                expected_admission=current_admission,
            )
            self.assertFalse(attempts_valid)
            self.assertEqual(current_receipts, [])

            route, route_valid = retail._verified_route(
                manifest_path,
                repo_root=ROOT,
                private_root=private_root,
                manifest=current.manifest,
                primary_preflight=current_preflight,
                primary_receipts=current_receipts,
                alternate_preflight=None,
                alternate_receipts=[],
            )
            self.assertFalse(route_valid)
            self.assertIsNone(route["selected_route"])
            self.assertFalse(retail._probe_order_allowed(
                manifest_path, private_root, current.manifest, "alternate-control"
            ))

    def test_alternate_gate_requires_matching_blocker_artifact(self) -> None:
        role_titles = {
            "primary-control": "Primary generated control",
            "alternate-control": "Alternate generated control",
            "scene-control": "Scene generated control",
        }
        profile_sha = hashlib.sha256((ROOT / "profiles/agb.json").read_bytes()).hexdigest()
        manifest_path, logo_sha = generated_route_workspace(
            self.build_dir, self.runner_path, role_titles
        )
        private_root = manifest_path.parent
        manifest = load_manifest(manifest_path)
        image_path = private_root / manifest["cases"][0]["image_path"]
        image = bytearray(image_path.read_bytes())
        image[0:4] = bytes.fromhex("000000ef")  # A bounded generated ARM SWI stop.
        image_path.write_bytes(image)
        manifest["cases"][0]["image_sha256"] = hashlib.sha256(image).hexdigest()
        write_json(manifest_path, manifest)
        refresh_generated_role_binding(manifest_path, "primary-control")

        with (
            patch.object(retail, "PRIMARY_CASE_ID", "primary-control"),
            patch.object(retail, "ALTERNATE_CASE_ID", "alternate-control"),
            patch.object(retail, "HAMTARO_CASE_ID", "scene-control"),
            patch.object(retail, "APPROVED_TITLES", role_titles),
            patch.object(retail, "APPROVED_HEADERS", generated_role_headers(role_titles)),
            patch.object(retail, "_profile_binding", return_value=(profile_sha, logo_sha)),
        ):
            admission = retail._preflight(
                manifest_path,
                repo_root=ROOT,
                private_root=private_root,
                selected_case_id="primary-control",
            )
            retail._save_preflight(
                private_root, manifest_path, "primary-control",
                admission=admission, error=None,
            )
            receipts = [
                retail._run_admitted(admission, watchdog_seconds=8.0, trace_mask=4)
                for _ in range(2)
            ]
            self.assertTrue(all(item["wrapper"]["status"] == "GUEST_STOP" for item in receipts))
            binding = receipts[0]["admission"]
            blocker = title_claim("first-blocker")
            evidence_rel = "decision-evidence/primary-trace.jsonl"
            evidence_path = private_root / evidence_rel
            blocker.update(
                kind="validated-exception-trace",
                evidence_path=evidence_rel,
                attempt_ids=[item["attempt_id"] for item in receipts],
                scope_collision="v7.0-primary-endpoint",
                scope_expansion="in-scope",
                input_binding={
                    "image_sha256": binding["image_sha256"],
                    "input_timeline_sha256": binding["input_timeline_sha256"],
                    "profile_sha256": binding["profile_sha256"],
                    "runner_sha256": binding["build"]["runner_sha256"],
                },
            )
            route_path = private_root / "decisions/route.json"

            def save_route() -> None:
                write_json(route_path, {
                    "schema": "gamebloke.retail-route/1",
                    "primary": {"preflight_status": "ADMITTED", "blocker": blocker},
                })

            save_route()
            self.assertFalse(retail._alternate_gate(manifest_path, private_root, manifest))

            evidence_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            evidence_path.write_bytes(b"generated exception trace evidence\n")
            blocker["evidence_sha256"] = "0" * 64
            save_route()
            self.assertFalse(retail._alternate_gate(manifest_path, private_root, manifest))

            blocker["evidence_sha256"] = hashlib.sha256(evidence_path.read_bytes()).hexdigest()
            save_route()
            self.assertFalse(retail._alternate_gate(manifest_path, private_root, manifest))

            captured_trace = (
                private_root
                / manifest["output_root"]
                / f"attempt-{receipts[0]['attempt_id']}"
                / "trace.jsonl"
            ).read_bytes()
            self.assertTrue(retail._captured_trace_matches(
                captured_trace, blocker["attempt_ids"], receipts
            ), "trace evidence did not match a cited captured SWI attempt")
            evidence_path.write_bytes(captured_trace)
            blocker["evidence_sha256"] = hashlib.sha256(captured_trace).hexdigest()
            save_route()
            self.assertTrue(retail._alternate_gate(manifest_path, private_root, manifest))

            blocker["scope_expansion"] = "bios"
            save_route()
            self.assertFalse(retail._alternate_gate(manifest_path, private_root, manifest))

    def test_probe_order_keeps_hamtaro_independent_and_alternate_gated(self) -> None:
        allowed = getattr(retail, "probe_order_allowed", None)
        self.assertTrue(callable(allowed), "probe-order policy is missing")
        self.assertTrue(allowed(
            "hamtaro-ham-ham-heartbreak",
            primary_preflight_status="REFUSED",
            primary_attempt_present=False,
            alternate_authorized=False,
        ))
        self.assertFalse(allowed(
            "hamtaro-ham-ham-heartbreak",
            primary_preflight_status="ADMITTED",
            primary_attempt_present=False,
            alternate_authorized=False,
        ))
        self.assertFalse(allowed(
            "warioware-inc",
            primary_preflight_status="ADMITTED",
            primary_attempt_present=True,
            alternate_authorized=False,
        ))

    def test_scene_policy_rejects_unsupported_project_signal(self) -> None:
        policy = getattr(retail, "scene_disposition", None)
        self.assertTrue(callable(policy), "scene policy is missing")
        claim = title_claim("confirmed")
        claim.update(
            kind="project-semantic-signal",
            target="post-name-entry-scene",
            input_received=True,
            name_submission_observed=True,
        )
        result = policy({"preflight_status": "ADMITTED", "scene_claim": claim})
        self.assertEqual(result["state"], "unverified")

    def test_scene_policy_does_not_promote_generic_runner_observations(self) -> None:
        result = retail.scene_disposition({
            "preflight_status": "ADMITTED",
            "runner_status": "TIMEOUT",
            "raw_video_sha256": "f" * 64,
            "scene_claim": None,
        })
        self.assertEqual(result["state"], "unverified")

    def test_hamtaro_scene_evidence_is_independent_of_commercial_gate(self) -> None:
        claim = title_claim("confirmed")
        claim.update(
            target="post-name-entry-scene",
            input_received=True,
            name_submission_observed=True,
        )
        scene = retail.scene_disposition({
            "preflight_status": "ADMITTED",
            "scene_claim": claim,
        })
        blocked_handoff = retail.handoff_disposition(
            {"status": "owner-decision", "scope_decision_required": True}, scene,
            scope_decision=True,
        )
        self.assertEqual(scene["state"], "confirmed")
        self.assertEqual(blocked_handoff["status"], "owner-decision")

    def test_handoff_never_marks_unverified_lane_claims_ready(self) -> None:
        canary = "PRIVATE-HANDOFF-CANARY"
        result = retail.handoff_disposition(
            {"status": "selected", "selected_route": "warioware-inc", "note": canary},
            {"state": "confirmed", "reason": "unverified-scene"},
        )
        self.assertFalse(result["ready"])
        self.assertEqual(result["status"], "evidence-incomplete")
        self.assertNotIn(canary, json.dumps(result))

    def test_handoff_ready_companion_requires_two_verified_lanes(self) -> None:
        route = retail.route_disposition({
            "preflight_status": "ADMITTED",
            "checkpoint": title_claim("confirmed"),
            "scope_fit": "in-scope",
        })
        scene_claim = title_claim("confirmed")
        scene_claim.update(
            target="post-name-entry-scene",
            input_received=True,
            name_submission_observed=True,
        )
        scene = retail.scene_disposition({
            "preflight_status": "ADMITTED",
            "scene_claim": scene_claim,
        })
        result = retail.handoff_disposition(
            route, scene, route_verified=True, scene_verified=True
        )
        self.assertEqual(result["status"], "ready")
        self.assertTrue(result["ready"])

    def test_handoff_single_lane_and_scope_mutations_stay_blocked(self) -> None:
        route = {"status": "selected", "selected_route": "mario-kart-super-circuit"}
        scene = {"state": "confirmed"}
        self.assertFalse(retail.handoff_disposition(
            route, scene, route_verified=False, scene_verified=True
        )["ready"])
        self.assertFalse(retail.handoff_disposition(
            route, scene, route_verified=True, scene_verified=False
        )["ready"])
        self.assertEqual(retail.handoff_disposition(
            route, scene, scope_decision=True,
            route_verified=True, scene_verified=True,
        )["status"], "owner-decision")
        unresolved = {"state": "unverified"}
        self.assertFalse(retail.handoff_disposition(
            route, unresolved, route_verified=True, scene_verified=True
        )["ready"])


def main(argv: list[str]) -> int:
    import argparse

    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--runner", required=True)
    parser.add_argument("--case", required=True)
    args = parser.parse_args(argv)
    runner_path = Path(args.runner).resolve()
    build_dir = runner_path.parent
    workspaces_before = {path.resolve() for path in build_dir.glob("retail-controls-*")}
    try:
        require(runner_path == build_dir / "gamebloke-run", "unexpected-runner-location")
        require(runner_path.is_file(), "runner-missing")
        RetailTriageLocalTest.runner_path = runner_path
        RetailTriageLocalTest.build_dir = build_dir
        suite = unittest.TestSuite()
        if args.case == "tracer":
            names = ["test_tracer", "test_exception_trace_capture_has_bounded_capacity"]
        elif args.case == "admission-and-outcomes":
            names = [
                "test_profile_binding_defaults_to_tracked_logo_authority",
                "test_output_alias_is_rejected_before_spawn",
                "test_candidate_build_profile_and_permission_fail_closed",
                "test_production_admission_enforces_owner_path_scope",
                "test_production_role_header_cannot_be_redefined_by_manifest",
                "test_malformed_preflight_records_are_ignored_and_probe_status_is_safe",
                "test_untrusted_runner_status_shape_is_a_validation_error",
                "test_input_bindings_and_timeline_constraints_fail_before_spawn",
                "test_media_bounds_header_checksum_and_path_containment",
                "test_ci_refusal_does_not_echo_canary_or_read_manifest",
                "test_receipt_rejects_false_bindings_exit_mismatch_budget_and_scene",
                "test_wrapper_retains_guest_and_host_outcomes_separately",
                "test_status_alone_is_not_a_stall_and_replays_need_independent_evidence",
            ]
        elif args.case == "route-policy":
            names = [
                "test_route_policy_does_not_switch_on_timeout_or_unexplained_stop",
                "test_route_policy_requires_replay_bound_primary_blocker",
                "test_route_policy_selects_alternate_only_with_its_own_target_evidence",
                "test_scope_expansion_keeps_alternate_pending_for_owner_decision",
                "test_route_policy_keeps_in_scope_primary_checkpoint_selected",
                "test_changed_input_manifest_invalidates_route_and_alternate_authorization",
                "test_alternate_gate_requires_matching_blocker_artifact",
                "test_probe_order_keeps_hamtaro_independent_and_alternate_gated",
                "test_stale_primary_refusal_does_not_unlock_independent_probe",
            ]
        elif args.case == "scene-policy":
            names = [
                "test_scene_policy_rejects_unsupported_project_signal",
                "test_scene_policy_does_not_promote_generic_runner_observations",
                "test_hamtaro_scene_evidence_is_independent_of_commercial_gate",
            ]
        elif args.case == "handoff-policy":
            names = [
                "test_handoff_never_marks_unverified_lane_claims_ready",
                "test_handoff_ready_companion_requires_two_verified_lanes",
                "test_handoff_single_lane_and_scope_mutations_stay_blocked",
            ]
        else:
            raise TestFailure("unknown-test-case")
        for name in names:
            suite.addTest(RetailTriageLocalTest(name))
        result = unittest.TextTestRunner(stream=sys.stdout, verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1
    except Exception as error:
        # Error text may contain local paths; report only a stable code or type.
        reason = error.code if isinstance(error, retail.RetailError) else (
            str(error) if isinstance(error, TestFailure) else type(error).__name__
        )
        print(f"retail-triage-local: setup failed ({reason})", file=sys.stderr)
        return 1
    finally:
        for path in build_dir.glob("retail-controls-*"):
            if path.resolve() not in workspaces_before and path.parent.resolve() == build_dir.resolve():
                shutil.rmtree(path, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
