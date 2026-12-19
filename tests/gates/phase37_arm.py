#!/usr/bin/env python3
"""Bounded Phase 37 ARM characterization lane and evidence checks."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PHASE35_PATH = ROOT / "tests/gates/phase35_benchmark.py"
COMPARE_PATH = ROOT / "tests/gates/phase37_compare.py"
PRESET = "diagnostics-arm"
TEST = "homebrew.rkanoid.gameplay"
FIXTURE_SHA256 = "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48"
PROFILE = {
    "machine": "agb", "profile_version": 16, "boot": "direct-start",
    "bios": "none", "cartridge": "rom-only", "save": "none",
    "peripherals": "none",
}
MAX_LANE_SECONDS = 780.0
MAX_FAST_SECONDS = 1200.0
MAX_STAGE_SECONDS = 585.0
MAX_COST_SECONDS = 1500.0
MAX_REPORT_BYTES = 32_000_000
OWNER_FILES = (
    "AGENTS.md", "CMakeLists.txt", "adapters/libretro/gamebloke_libretro.c",
    "cmake/CheckContract.cmake", "contracts/evidence.json",
    "docs/evidence-contract.md", "docs/retroarch-first-use.md",
    "tests/gates/contract_case.cmake", "tests/inventory/ci.txt",
    "tests/libretro_frontend_test.c",
)
# Nothing builds from AGENTS.md and reconstruction takes it from the supplement,
# where it is still covered by candidate_rows_sha256; live drift is recorded, not refused.
# tests/inventory/ci.txt only enumerates ci-lane tests: the ARM route builds the
# diagnostics lane and rebuilds baseline/candidate from supplement bytes (never live
# ci.txt), so live drift is recorded, not refused.
# adapters/libretro/gamebloke_libretro.c: reconstruction takes it from the supplement,
# where it stays covered by candidate_rows_sha256, so live drift is recorded, not refused.
# The local fast command must survive an intentional owner-approved edit; the Phase 42
# change is a read-only SYSTEM_RAM export outside retro_run (owner decision recorded in
# 42-CONTEXT [O], 2026-12-05). docs/retroarch-first-use.md stays pinned.
LIVE_UNCHECKED = frozenset({"AGENTS.md", "tests/inventory/ci.txt",
                            "adapters/libretro/gamebloke_libretro.c"})
TASK_FILES = (
    ".planning/config.json", "scripts/verify-phase37-fast.sh",
    "scripts/check-workflow.sh", "tests/gates/phase37_arm.py",
    "tests/gates/phase37_compare.py", ".github/workflows/ci.yml",
    "tests/ci/ci_cases.cmake",
)
RESULT_MASKING_PROPERTIES = frozenset({
    "WILL_FAIL", "PASS_REGULAR_EXPRESSION", "SKIP_REGULAR_EXPRESSION",
    "SKIP_RETURN_CODE",
})


class ArmError(Exception):
    def __init__(self, stage: str, code: str, detail: str):
        super().__init__(f"{stage}: {code}: {detail}")
        self.stage, self.code, self.detail = stage, code, detail


def fail(stage: str, code: str, detail: str) -> None:
    raise ArmError(stage, code, detail)


def load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        fail("preflight", "validator-missing", str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def modules() -> tuple[Any, Any]:
    return load_module("phase35_benchmark", PHASE35_PATH), load_module(
        "phase37_compare", COMPARE_PATH)


def canonical(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                        allow_nan=False) + "\n").encode()


def sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def read_regular_bytes(path: Path) -> bytes:
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
        fail("evidence", "unsafe-file", str(path))
    if info.st_size > MAX_REPORT_BYTES:
        fail("evidence", "file-too-large", str(path))
    data = path.read_bytes()
    if len(data) > MAX_REPORT_BYTES:
        fail("evidence", "file-too-large", str(path))
    return data


def sha_file(path: Path) -> str:
    return sha_bytes(read_regular_bytes(path))


def read_json(path: Path, label: str) -> Any:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        fail("evidence", "missing-report", f"{label}: {exc}")
    if len(raw) > MAX_REPORT_BYTES:
        fail("evidence", "report-too-large", label)
    try:
        return json.loads(raw, parse_constant=lambda item: (_ for _ in ()).throw(
            ValueError(f"invalid constant {item}")))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        fail("evidence", "report-malformed", f"{label}: {exc}")


def run(argv: list[str], *, cwd: Path, deadline: float,
        env: dict[str, str] | None = None,
        stage_limit: float = MAX_STAGE_SECONDS) -> dict[str, Any]:
    phase35, _compare = modules()
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        fail("process", "deadline-expired", argv[0])
    rc, out, err, elapsed = phase35.run_bounded(
        argv, cwd=cwd, timeout=min(stage_limit, remaining),
        output_limit=8_000_000, env=env, check=False,
        absolute_deadline=deadline)
    return {
        "argv": argv, "exit_status": rc, "elapsed_seconds": round(elapsed, 6),
        "stdout_sha256": sha_bytes(out), "stderr_sha256": sha_bytes(err),
        "stdout_tail": out.decode("utf-8", "replace")[-6000:],
        "stderr_tail": err.decode("utf-8", "replace")[-6000:],
    }


def require_success(stage: str, record: dict[str, Any]) -> None:
    if record["exit_status"] != 0:
        detail = record["stderr_tail"] or record["stdout_tail"] or "no process output"
        fail(stage, "command-failed", detail[-2000:])


def record_required_stage(stages: dict[str, Any], name: str,
                         record: dict[str, Any], label: str,
                         before_raise: Any | None = None) -> None:
    """Persist bounded command diagnostics before a required-stage refusal."""
    stages[name] = record
    if record.get("exit_status") != 0 and before_raise is not None:
        before_raise()
    require_success(label, record)


def git_text(*args: str, root: Path = ROOT) -> str:
    record = run(["git", *args], cwd=root, deadline=time.monotonic() + 30)
    require_success("source", record)
    return record["stdout_tail"].strip()


def runtime_manifest_identity(root: Path, phase35: Any,
                              expected_head: str) -> tuple[str, int]:
    try:
        rows, digest, head = phase35.current_source_manifest(root)
    except Exception as exc:
        fail("source", "runtime-manifest-invalid", str(exc))
    if head != expected_head:
        fail("source", "runtime-manifest-head-mismatch", head)
    return digest, len(rows)


def source_identity(root: Path) -> dict[str, Any]:
    head = git_text("rev-parse", "HEAD", root=root)
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        fail("source", "invalid-head", head)
    status = run(["git", "status", "--porcelain=v1", "-z"], cwd=root,
                 deadline=time.monotonic() + 30)
    diff = run(["git", "diff", "--binary", "HEAD"], cwd=root,
               deadline=time.monotonic() + 30)
    require_success("source", status)
    require_success("source", diff)
    # `run` retains bounded tails for diagnostics; hash the complete diff directly
    # through git's bounded binary output helper so source evidence is lossless.
    phase35, _compare = modules()
    rc, raw, err, _elapsed = phase35.run_bounded(
        ["git", "diff", "--binary", "HEAD"], cwd=root, timeout=30,
        output_limit=32_000_000, check=False)
    if rc != 0:
        fail("source", "diff-failed", err.decode("utf-8", "replace")[-2000:])
    phase35, _compare = modules()
    runtime_manifest_sha, runtime_manifest_count = runtime_manifest_identity(
        root, phase35, head)
    input_hashes = {}
    for rel in (*OWNER_FILES, *TASK_FILES):
        path = root / rel
        if path.exists() and path.is_file() and not path.is_symlink():
            input_hashes[rel] = sha_file(path)
    return {"head": head, "status_sha256": sha_bytes(status["stdout_tail"].encode()),
            "diff_sha256": sha_bytes(raw), "input_hashes": input_hashes,
            "runtime_manifest_sha256": runtime_manifest_sha,
            "runtime_manifest_row_count": runtime_manifest_count,
            "status": status["stdout_tail"]}


def allow_candidate_collection_overlay(source_root: Path, phase35: Any,
                                        receipt: dict[str, Any],
                                        candidate_rows: list[dict[str, Any]], *,
                                        expected_base_helper_sha256: str | None = None,
                                        expected_source_head: str | None = None) -> dict[str, Any]:
    """Allow only the already-verified Phase 36 machine.c candidate in Phase35 collection."""
    helper = source_root / "tests/gates/phase35_benchmark.py"
    base_rows = receipt.get("source", {}).get("effective_files")
    if not isinstance(base_rows, list):
        fail("reconstruction", "receipt-source-rows-missing", "Phase 35 effective rows")
    base_helper_rows = [row for row in base_rows if isinstance(row, dict) and
                        row.get("path") == "tests/gates/phase35_benchmark.py"]
    helper_sha = expected_base_helper_sha256
    if helper_sha is None:
        if len(base_helper_rows) != 1:
            fail("reconstruction", "phase35-helper-row-missing", str(len(base_helper_rows)))
        helper_sha = base_helper_rows[0].get("sha256")
    if not isinstance(helper_sha, str) or not re.fullmatch(r"[0-9a-f]{64}", helper_sha) or \
            sha_file(helper) != helper_sha:
        fail("reconstruction", "phase35-helper-source-mismatch", str(helper))
    helper_mode = stat.S_IMODE(helper.stat().st_mode)
    original = helper.read_bytes()
    marker = b'    "tests/gates/phase35_benchmark.py",\n})'
    replacement = b'    "tests/gates/phase35_benchmark.py",\n'
    replacement += b'    # Phase 37 admits only the verified Phase 36 candidate source row.\n'
    replacement += b'    "src/machine.c",\n})'
    if original.count(marker) != 1:
        fail("reconstruction", "phase35-helper-adapter-anchor", str(helper))
    updated = original.replace(marker, replacement, 1)
    helper.write_bytes(updated)
    os.chmod(helper, helper_mode)
    try:
        rows_after, runtime_sha, head = phase35.current_source_manifest(source_root)
    except Exception as exc:
        fail("reconstruction", "candidate-runtime-manifest-invalid", str(exc))
    required_head = expected_source_head or receipt["source"]["head"]
    if head != required_head:
        fail("reconstruction", "candidate-runtime-head-mismatch", head)
    expected_rows = [dict(row) for row in candidate_rows]
    adapter_rows = [row for row in rows_after if row.get("path") ==
                    "tests/gates/phase35_benchmark.py"]
    if len(adapter_rows) != 1:
        fail("reconstruction", "phase35-helper-adapter-row-missing", str(len(adapter_rows)))
    expected_rows = [row for row in expected_rows if row.get("path") !=
                     "tests/gates/phase35_benchmark.py"] + adapter_rows
    expected_rows.sort(key=lambda row: row["path"])
    if rows_after != expected_rows:
        fail("reconstruction", "unexpected-candidate-source-delta",
             ", ".join(sorted(set(row["path"] for row in rows_after) ^
                               set(row["path"] for row in expected_rows))))
    if not any(row.get("path") == "src/machine.c" for row in candidate_rows):
        fail("reconstruction", "candidate-patch-row-missing", "src/machine.c")
    return {"helper_path": str(helper), "base_helper_sha256": helper_sha,
            "adapter_helper_sha256": sha_file(helper),
            "adapter_scope": ["src/machine.c"],
            "candidate_rows_sha256": sha_bytes(canonical(candidate_rows)),
            "runtime_manifest_sha256": runtime_sha,
            "runtime_rows_match_candidate_plus_adapter": True}


def allow_cost_task_overlays(source_root: Path, expected_helper_sha256: str,
                             expected_overlays: dict[str, str], phase35: Any) -> dict[str, Any]:
    """Allow only Phase37 task files copied into the disposable after-cost checkout."""
    helper = source_root / "tests/gates/phase35_benchmark.py"
    if sha_file(helper) != expected_helper_sha256:
        fail("measure-cost", "phase35-adapter-changed-before-task-allowance", str(helper))
    if sorted(expected_overlays) != sorted(TASK_FILES):
        fail("measure-cost", "task-overlay-set-mismatch", str(sorted(expected_overlays)))
    for rel, expected in expected_overlays.items():
        path = source_root / rel
        if sha_file(path) != expected:
            fail("measure-cost", "task-overlay-hash-mismatch", rel)
    original = helper.read_bytes()
    marker = b'    "src/machine.c",\n})'
    lines = [b'    "src/machine.c",\n',
             b'    # Exact Phase37 source overlays for this local cost replay.\n']
    lines.extend((f'    "{rel}",\n'.encode("utf-8") for rel in sorted(TASK_FILES)))
    lines.append(b"})")
    if original.count(marker) != 1:
        fail("measure-cost", "phase35-task-adapter-anchor", str(helper))
    mode = stat.S_IMODE(helper.stat().st_mode)
    helper.write_bytes(original.replace(marker, b"".join(lines), 1))
    os.chmod(helper, mode)
    rows, runtime_sha, head = phase35.current_source_manifest(source_root)
    return {"helper_path": str(helper), "adapter_helper_sha256": sha_file(helper),
            "runtime_manifest_sha256": runtime_sha, "runtime_manifest_row_count": len(rows),
            "source_head": head, "allowed_task_overlays": sorted(TASK_FILES),
            "overlay_hashes": expected_overlays}


def checked_host() -> str:
    system, machine = platform.system().lower(), platform.machine().lower()
    if system == "darwin" and machine in ("arm64", "aarch64"):
        return "darwin-arm64"
    if system == "linux" and machine in ("x86_64", "amd64"):
        return "linux-x64"
    if system == "linux" and machine in ("arm64", "aarch64"):
        return "linux-arm64"
    fail("toolchain", "unsupported-host", f"{platform.system()} {platform.machine()}")


def run_setup(root: Path, deadline: float) -> dict[str, Any]:
    host = checked_host()
    toolchain_root = root / "build/toolchains"
    install = toolchain_root / "arm-none-eabi" / f"{host}-15.2.1-1.1"
    setup: dict[str, Any] | None = None
    if not install.is_dir():
        setup = run(["sh", str(root / "scripts/fetch-toolchain.sh"), "--host", host,
                     "--root", str(toolchain_root)], cwd=root, deadline=deadline)
        require_success("setup", setup)
    check = run(["sh", str(root / "scripts/fetch-toolchain.sh"), "--check",
                 "--host", host, "--root", str(toolchain_root), "--lock",
                 str(root / "toolchain/arm-none-eabi.lock")], cwd=root,
                deadline=deadline)
    require_success("setup", check)
    if not check["stdout_tail"].strip().startswith(f"toolchain-check PASSED host={host} "):
        fail("setup", "toolchain-identity-mismatch", check["stdout_tail"][-1000:])
    return {"host": host, "mode": "fetched" if setup else "existing-validated",
            "setup": setup, "check": check,
            "lock_sha256": sha_file(root / "toolchain/arm-none-eabi.lock")}


def mkdir_private(path: Path) -> None:
    current = path.anchor and Path(path.anchor) or Path("/")
    for part in path.parts[1:]:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            current.mkdir(mode=0o700)
            info = current.lstat()
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            fail("evidence", "unsafe-directory", str(current))


def safe_receipt(path_arg: str, root: Path) -> Path:
    path = Path(path_arg)
    if not path.is_absolute():
        path = root / path
    path = Path(os.path.abspath(path))
    permitted = (root / "build", root / "private/phase37-verified-improvement/evidence")
    if not any(path == base or base in path.parents for base in permitted):
        fail("evidence", "unsafe-receipt-path", str(path))
    mkdir_private(path.parent)
    if path.exists() or path.is_symlink():
        fail("evidence", "receipt-already-exists", str(path))
    return path


def save_receipt(path: Path, receipt: dict[str, Any]) -> str:
    raw = canonical(receipt)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex[:8])
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()
    return sha_bytes(raw)


def ctest_tests(raw: bytes) -> list[dict[str, Any]]:
    try:
        doc = json.loads(raw, parse_constant=lambda item: (_ for _ in ()).throw(
            ValueError(f"invalid constant {item}")))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        fail("selection", "ctest-list-malformed", str(exc))
    tests = doc.get("tests") if isinstance(doc, dict) else None
    if not isinstance(tests, list):
        fail("selection", "ctest-list-malformed", "tests must be an array")
    return tests


def test_properties(test: dict[str, Any]) -> dict[str, Any]:
    properties = test.get("properties")
    if not isinstance(properties, list):
        fail("selection", "ctest-properties-malformed", str(test.get("name")))
    result: dict[str, Any] = {}
    for item in properties:
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or \
                not item["name"] or "value" not in item:
            fail("selection", "ctest-properties-malformed", str(test.get("name")))
        if item["name"] in result:
            fail("selection", "ctest-properties-duplicate", item["name"])
        if item["name"] in RESULT_MASKING_PROPERTIES:
            fail("selection", "ctest-result-masking-property",
                 f"{test.get('name')}: {item['name']}")
        result[item["name"]] = item.get("value")
    return result


def verify_selection(raw: bytes, *, exact: bool) -> dict[str, Any]:
    tests = ctest_tests(raw)
    rows = [row for row in tests if isinstance(row, dict) and row.get("name") == TEST]
    if len(rows) != 1:
        fail("selection", "required-test-cardinality", f"expected one {TEST}, got {len(rows)}")
    props = test_properties(rows[0])
    disabled = props.get("DISABLED", False)
    if disabled not in (False, None, "", 0):
        fail("selection", "required-test-disabled", str(disabled))
    for key in ("FIXTURES_REQUIRED", "FIXTURES_SETUP", "DEPENDS"):
        if props.get(key) not in (None, "", []):
            fail("selection", "unexpected-test-dependency", f"{key}={props[key]}")
    if exact and (len(tests) != 1 or rows[0] is not tests[0]):
        fail("selection", "exact-selection-mismatch",
             ", ".join(str(row.get("name")) for row in tests if isinstance(row, dict)))
    return {"required_test": TEST, "enabled": True, "exact": exact,
            "registered_count": len(tests), "properties": props}


def verify_junit(raw: bytes, *, exact: bool) -> dict[str, Any]:
    if len(raw) > 1_000_000:
        fail("junit", "report-too-large", str(len(raw)))
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        fail("junit", "report-malformed", str(exc))
    cases = list(root.iter("testcase"))
    rows = [case for case in cases if case.attrib.get("name") == TEST]
    if len(rows) != 1:
        fail("junit", "required-test-cardinality", f"expected one {TEST}, got {len(rows)}")
    case = rows[0]
    if any(case.find(tag) is not None for tag in ("failure", "error", "skipped")):
        fail("junit", "required-test-not-passed", ET.tostring(case, encoding="unicode")[-1500:])
    if exact and len(cases) != 1:
        fail("junit", "exact-junit-cardinality", f"expected one testcase, got {len(cases)}")
    for key in ("failures", "errors", "skipped"):
        if root.attrib.get(key) not in (None, "0"):
            fail("junit", "suite-not-passed", f"{key}={root.attrib.get(key)}")
    return {"required_test": TEST, "passing_required_rows": 1,
            "total_rows": len(cases), "exact": exact}


def junit_testcase_seconds(raw: bytes, name: str) -> float:
    """Return one testcase's numeric `time`; refuse a missing or malformed value."""
    if len(raw) > 1_000_000:
        fail("junit", "report-too-large", str(len(raw)))
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        fail("junit", "report-malformed", str(exc))
    rows = [case for case in root.iter("testcase") if case.attrib.get("name") == name]
    if len(rows) != 1:
        fail("junit", "testcase-cardinality", f"expected one {name}, got {len(rows)}")
    raw_time = rows[0].attrib.get("time")
    if raw_time is None:
        fail("junit", "testcase-time-missing", name)
    if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", raw_time) is None:
        fail("junit", "testcase-time-malformed", f"{name}: {raw_time!r}")
    return float(raw_time)


def verify_witness(output: str) -> dict[str, bool]:
    required = {
        "profile": "profile=agb/direct-start/none/rom-only profile_version=16",
        "fixture": f"image_sha256={FIXTURE_SHA256}",
        "right": "scenario=right fresh_process=true",
        "right_repeat": "scenario=right-repeat fresh_process=true",
        "no_right": "scenario=no-right fresh_process=true",
        "replay": "replay_equal=true",
        "changed_input": "changed_input_differs=true",
        "route_pass": "route_passes=1 stage=complete",
        "short_work": "positive=passed short-work=invalid-guest-work",
    }
    missing = [key for key, needle in required.items() if needle not in output]
    if missing:
        fail("witness", "route-witness-missing", ", ".join(missing))
    return {key: True for key in required}


# The diagnostics-arm-post preset is a second ctest run in the same build tree and
# overwrites Testing/Temporary/LastTest.log, so the main CTest log is copied aside first.
CTEST_LOG_ASIDE = "phase37-ctest-LastTest.log"


def snapshot_ctest_log(build: Path) -> None:
    read_test_log(build)  # regular-file and size checks
    aside = build / CTEST_LOG_ASIDE
    if aside.exists() or aside.is_symlink():
        fail("witness", "stale-ctest-log-snapshot", str(aside))
    shutil.copyfile(build / "Testing/Temporary/LastTest.log", aside)


def read_test_log(build: Path, name: str = "Testing/Temporary/LastTest.log"
                  ) -> tuple[str, dict[str, Any]]:
    path = build / name
    try:
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or info.st_size > 8_000_000:
            fail("witness", "unsafe-test-log", str(path))
        raw = path.read_bytes()
    except OSError as exc:
        fail("witness", "test-log-missing", str(exc))
    return raw.decode("utf-8", "replace"), {"path": str(path), "sha256": sha_bytes(raw),
                                               "size": len(raw)}


def verify_collection(path: Path, build: Path, source: dict[str, Any],
                      *, full_profile: bool = False) -> dict[str, Any]:
    phase35, _compare = modules()
    collection = read_json(path, "Phase 35 collection")
    try:
        phase35.check_collection(collection, require_matrix=False)
    except Exception as exc:
        code = getattr(exc, "code", "collection-invalid")
        fail("collection", code, str(exc))
    exe = build / "phase35_rkanoid"
    if not exe.is_file() or exe.is_symlink():
        fail("collection", "executable-missing", str(exe))
    if collection.get("source_head") != source["head"]:
        fail("collection", "source-head-mismatch", str(collection.get("source_head")))
    if collection.get("source_manifest_sha256") != source.get("runtime_manifest_sha256"):
        fail("collection", "candidate-rows-mismatch",
             str(collection.get("source_manifest_sha256")))
    if Path(str(collection.get("build_directory", ""))).resolve() != build.resolve():
        fail("collection", "build-directory-mismatch", str(collection.get("build_directory")))
    if Path(str(collection.get("driver_path", ""))).resolve() != exe.resolve():
        fail("collection", "executable-path-mismatch", str(collection.get("driver_path")))
    exe_sha = sha_file(exe)
    if collection.get("driver_sha256") != exe_sha:
        fail("collection", "executable-digest-mismatch", str(collection.get("driver_sha256")))
    fixture = collection.get("fixture")
    if not isinstance(fixture, dict) or fixture.get("sha256") != FIXTURE_SHA256:
        fail("collection", "fixture-identity-mismatch", str(fixture))
    if collection.get("profile") not in (None, PROFILE) and collection.get("profile") != PROFILE:
        fail("collection", "profile-mismatch", str(collection.get("profile")))
    if full_profile:
        sample = collection["samples"][0]["record"]
        observed_profile = sample.get("profile")
        if observed_profile != PROFILE:
            fail("collection", "profile-mismatch", str(observed_profile))
    sample = collection["samples"][0]["record"]
    return {
        "path": str(path), "sha256": sha_file(path),
        "schema": collection.get("schema"), "source_head": collection.get("source_head"),
        "source_manifest_sha256": collection.get("source_manifest_sha256"),
        "build_directory": collection.get("build_directory"),
        "driver_path": str(exe), "driver_sha256": exe_sha,
        "fixture_sha256": fixture["sha256"], "profile": PROFILE,
        "guest_elapsed_ns": sample.get("window", {}).get("elapsed_ns"),
        "guest_fps": sample.get("throughput_fps"),
        "positive_samples": len(collection.get("samples", [])),
        "short_work_refusal": collection["controls"][0].get("refusal"),
    }


def run_ctest_list(build: Path, root: Path, deadline: float) -> tuple[dict[str, Any], bytes]:
    phase35, _compare = modules()
    argv = ["ctest", "--test-dir", str(build), "--show-only=json-v1",
            "-R", r"^homebrew\.rkanoid\.gameplay$"]
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        fail("selection", "deadline-expired", argv[0])
    rc, raw, err, _elapsed = phase35.run_bounded(
        argv, cwd=root, timeout=min(30.0, remaining), output_limit=1_000_000,
        check=False, absolute_deadline=deadline)
    if rc != 0:
        fail("selection", "ctest-list-failed", err.decode("utf-8", "replace")[-2000:])
    selection = verify_selection(raw, exact=True)
    return selection, raw


def run_admitted(args: argparse.Namespace) -> dict[str, Any]:
    root = ROOT.resolve()
    phase35, compare = modules()
    receipt_path = safe_receipt(args.receipt, root)
    owner_before = compare.owner_fingerprint(phase35)
    started = time.monotonic()
    deadline = min(started + MAX_LANE_SECONDS,
                   getattr(args, "absolute_deadline", started + MAX_LANE_SECONDS))
    requested_build = Path(args.build_dir)
    if not requested_build.is_absolute():
        requested_build = root / requested_build
    requested_build = Path(os.path.abspath(requested_build))
    if requested_build.parent != root / "build" or \
            not requested_build.name.startswith("gamebloke-phase37-fast-"):
        fail("preflight", "unsafe-build-path", str(requested_build))
    bin_dir = Path(args.bin)
    if not bin_dir.is_absolute():
        bin_dir = root / bin_dir
    bin_dir = bin_dir.resolve(strict=True)
    cache_path = bin_dir / "CMakeCache.txt"
    try:
        cache = cache_path.read_text(errors="strict")
    except OSError as exc:
        fail("preflight", "fast-build-cache-missing", str(exc))
    cache_fields = {}
    for line in cache.splitlines():
        if line.startswith(("#", "//")) or ":" not in line or "=" not in line:
            continue
        key, remainder = line.split(":", 1)
        cache_fields[key] = remainder.split("=", 1)[1]
    if cache_fields.get("CMAKE_HOME_DIRECTORY") != str(root) or \
            cache_fields.get("GBL_LANE") not in ("ci", "asan"):
        fail("preflight", "fast-build-identity-mismatch", str(bin_dir))
    if not (0 <= args.inherited_seconds <= MAX_LANE_SECONDS):
        fail("preflight", "invalid-inherited-duration", str(args.inherited_seconds))
    scratch = root / "private" / requested_build.name
    if scratch.exists() or scratch.is_symlink():
        fail("preflight", "scratch-path-already-exists", str(scratch))
    scratch.mkdir(mode=0o700)
    source_root = scratch / "candidate"
    task_build_root = source_root / "build"
    build = task_build_root / requested_build.name
    stages: dict[str, Any] = {}
    source: dict[str, Any] = {}
    status = "refused"
    outcome: dict[str, Any] = {}
    error_text = ""
    candidate_identity: dict[str, Any] = {}
    owner_overlays: dict[str, str] = {}
    try:
        phase35_authority, phase36 = compare.modules()
        receipt_authority, candidate_doc, _profile = compare.load_authorities(
            phase35_authority, phase36)
        candidate_identity = compare.reconstruct_pair(
            scratch, deadline, phase35_authority, phase36, receipt_authority, candidate_doc)
        source_root = Path(candidate_identity["candidate_source"]).resolve(strict=True)
        candidate_rows, candidate_manifest_sha, candidate_head = \
            phase35_authority.current_source_manifest(source_root)
        if candidate_head != candidate_doc["source"]["candidate_head"] or \
                candidate_manifest_sha != candidate_doc["source"]["candidate_rows_sha256"] or \
                candidate_manifest_sha != candidate_identity["candidate_rows_sha256"]:
            fail("reconstruction", "candidate-rows-mismatch", candidate_manifest_sha)
        expected_machine = candidate_doc["source"]["candidate_changed_row"]["sha256"]
        if sha_file(source_root / "src/machine.c") != expected_machine or \
                candidate_identity.get("candidate_rows_sha256") != \
                candidate_doc["source"].get("candidate_rows_sha256") or \
                candidate_identity.get("patch_sha256") != candidate_doc["patch"].get("sha256") or \
                candidate_identity.get("reverse_check") != "passed":
            fail("reconstruction", "candidate-fingerprint-mismatch", str(candidate_identity))
        owner_overlays, live_unchecked = verify_owner_overlays(root, source_root)
        collection_adapter = allow_candidate_collection_overlay(
            source_root, phase35_authority, receipt_authority, candidate_rows)
        source = source_identity(source_root)
        source["candidate_rows_sha256"] = candidate_identity["candidate_rows_sha256"]
        source["runtime_manifest_sha256"] = collection_adapter["runtime_manifest_sha256"]
        source["baseline_rows_sha256"] = candidate_identity["baseline_rows_sha256"]
        source["patch_sha256"] = candidate_identity["patch_sha256"]
        source["changed_paths"] = candidate_identity["changed_paths"]
        source["reverse_check"] = candidate_identity["reverse_check"]
        candidate_identity["collection_adapter"] = collection_adapter
        candidate_identity["owner_overlay_hashes"] = owner_overlays
        candidate_identity["owner_live_unchecked"] = live_unchecked
        stages["reconstruction"] = candidate_identity
        task_build_root.mkdir(mode=0o700)
        shared_toolchain = root / "build/toolchains"
        toolchain_copy = link_toolchain_cache(source_root, shared_toolchain, deadline)
        source_private = source_root / "private"
        source_private.mkdir(mode=0o700)
        phase35_private = source_private / "phase35-matched-release-baseline"
        phase35_private.mkdir(mode=0o700)
        phase35_evidence = phase35_private / "evidence"
        phase35_evidence.mkdir(mode=0o700)
        if any(stat.S_IMODE(path.stat().st_mode) != 0o700 for path in
               (source_private, phase35_private, phase35_evidence)):
            fail("preflight", "unsafe-phase35-evidence-root", str(phase35_evidence))
        stages["setup"] = run_setup(source_root, deadline)
        configure = run(["cmake", "--preset", PRESET, "-B", str(build)], cwd=source_root,
                        deadline=deadline)
        require_success("configure", configure)
        stages["configure"] = configure
        cache_text = (build / "CMakeCache.txt").read_text(errors="strict")
        configured = {}
        for line in cache_text.splitlines():
            if line.startswith(("#", "//")) or ":" not in line or "=" not in line:
                continue
            key, remainder = line.split(":", 1)
            configured[key] = remainder.split("=", 1)[1]
        if configured.get("CMAKE_HOME_DIRECTORY") != str(source_root) or \
                configured.get("CMAKE_BUILD_TYPE") != "Release" or \
                configured.get("GBL_LANE") != "diagnostics" or \
                configured.get("GBL_DIAGNOSTIC_STAGE") != "admitted" or \
                configured.get("GBL_DIAGNOSTIC_GROUP") != "arm":
            fail("configure", "release-build-identity-mismatch", str(configured))
        build_record = run(["cmake", "--build", str(build), "--target",
                            "phase35_rkanoid", "gamebloke-run", "--", "-j2"],
                           cwd=source_root, deadline=deadline)
        require_success("build", build_record)
        stages["build"] = build_record
        selection, list_raw = run_ctest_list(build, source_root, deadline)
        stages["selection"] = {"selection": selection, "stdout_sha256": sha_bytes(list_raw)}
        junit = build / "phase37-arm" / "focused.junit.xml"
        collection_path = build / "phase35-armed/collection.json"
        if junit.exists() or collection_path.exists():
            fail("preflight", "stale-output", "fresh build contains report output")
        junit.parent.mkdir(mode=0o700)
        ctest = run(["ctest", "--test-dir", str(build), "--no-tests=error",
                     "--output-on-failure", "--verbose", "--output-junit", str(junit),
                     "-R", r"^homebrew\.rkanoid\.gameplay$"], cwd=source_root,
                    deadline=deadline,
                    env={**os.environ, "GBL_PHASE35_OUTPUT": str(collection_path),
                         "GBL_PHASE35_SAMPLES": "1"})
        require_success("ctest", ctest)
        stages["ctest"] = ctest
        junit_check = verify_junit(junit.read_bytes(), exact=True)
        collection_check = verify_collection(collection_path, build, source)
        log_text, log_meta = read_test_log(build)
        witnesses = verify_witness(log_text)
        outcome = {"selection": selection, "junit": junit_check,
                   "collection": collection_check, "witnesses": witnesses}
        outcome["test_log"] = log_meta
        status = "passed"
    except ArmError as exc:
        error_text = str(exc)
    except Exception as exc:
        error_text = f"unexpected: {type(exc).__name__}: {exc}"
    finally:
        cleanup = {"scratch_path": str(scratch), "removed": False,
                   "toolchain_cache_mode": "hardlinks-to-verified-shared-cache"}
        for name, path, suffix in (
                ("junit", build / "phase37-arm/focused.junit.xml", ".junit.xml"),
                ("collection", build / "phase35-armed/collection.json", ".collection.json"),
                ("test_log", build / "Testing/Temporary/LastTest.log", ".log")):
            if path.exists() and path.is_file() and not path.is_symlink():
                retained = receipt_path.with_name(receipt_path.stem + suffix)
                try:
                    shutil.copyfile(path, retained)
                    outcome.setdefault("retained_reports", {})[name] = {
                        "path": str(retained), "sha256": sha_file(retained)}
                except OSError as exc:
                    error_text = error_text or f"evidence-copy: {exc}"
        if scratch.exists() and scratch.parent == root / "private" and \
                scratch.name.startswith("gamebloke-phase37-fast-"):
            try:
                shutil.rmtree(scratch)
                cleanup["removed"] = not scratch.exists()
            except OSError as exc:
                error_text = error_text or f"cleanup: {exc}"
        root_toolchain_check = run(["sh", str(root / "scripts/fetch-toolchain.sh"), "--check",
                                    "--host", checked_host(), "--root",
                                    str(root / "build/toolchains"), "--lock",
                                    str(root / "toolchain/arm-none-eabi.lock")],
                                   cwd=root, deadline=time.monotonic() + 30)
        if root_toolchain_check["exit_status"] != 0:
            error_text = error_text or "shared toolchain cache changed during hardlink build"
        cleanup["shared_toolchain_check"] = root_toolchain_check
        owner_after = compare.verify_owner_fingerprint(owner_before, phase35)
        outcome["cleanup"] = cleanup
        outcome["owner_state"] = {"before": owner_before, "after": owner_after,
                                  "unchanged": owner_before == owner_after}
        if not outcome["owner_state"]["unchanged"]:
            error_text = error_text or "owner-worktree-changed"
    receipt = {
        "schema": "gamebloke.phase37-arm-fast/1", "status": status,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source": source, "host": {"system": platform.platform(),
                                      "machine": platform.machine(), "host": checked_host()},
        "task_driver_sha256": sha_file(Path(__file__).resolve()),
        "owner_overlay_hashes": owner_overlays,
        "toolchain_cache": toolchain_copy if "toolchain_copy" in locals() else {},
        "inherited_seconds": args.inherited_seconds,
        "inherited_run": getattr(args, "inherited_run", None),
        "stages": stages, "result": outcome,
        "error": error_text or None,
        "total_elapsed_seconds": round(time.monotonic() - started, 6),
        "canonical_total_seconds": round(args.inherited_seconds +
                                          time.monotonic() - started, 6),
    }
    digest = save_receipt(receipt_path, receipt)
    if status != "passed" or error_text:
        fail("receipt", "refused", f"{error_text}; receipt={receipt_path} sha256={digest}")
    print(f"phase37-arm: admitted route passed receipt={receipt_path} sha256={digest}")
    print(f"phase37-arm timing: inherited-selectors={args.inherited_seconds:.3f}s; "
          f"admitted-route={receipt['total_elapsed_seconds']:.3f}s; "
          f"canonical-total={receipt['canonical_total_seconds']:.3f}s")
    return receipt


def run_fast(args: argparse.Namespace) -> dict[str, Any]:
    root = ROOT.resolve()
    phase35, compare = modules()
    receipt_path = safe_receipt(args.receipt, root)
    owner_before = compare.owner_fingerprint(phase35)
    started = time.monotonic()
    deadline = started + MAX_FAST_SECONDS
    inherited = run(["sh", str(root / "scripts/verify-phase12-fast.sh"),
                     "--bin", args.bin], cwd=root, deadline=deadline,
                    stage_limit=MAX_FAST_SECONDS)
    inherited_seconds = inherited["elapsed_seconds"]
    if inherited["exit_status"] != 0:
        owner_after = compare.verify_owner_fingerprint(owner_before, phase35)
        receipt = {
            "schema": "gamebloke.phase37-arm-fast/1", "status": "refused",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "source": source_identity(root), "task_driver_sha256": sha_file(Path(__file__).resolve()),
            "host": {"system": platform.platform(), "machine": platform.machine(),
                     "host": checked_host()},
            "stages": {"inherited": inherited},
            "error": "inherited Phase 12 exact-selector command failed",
            "owner_state": {"before": owner_before, "after": owner_after,
                            "unchanged": owner_before == owner_after},
            "total_elapsed_seconds": round(time.monotonic() - started, 6),
        }
        digest = save_receipt(receipt_path, receipt)
        fail("inherited", "selectors-failed",
             f"receipt={receipt_path} sha256={digest}; {inherited['stderr_tail'][-1500:]}")
    route_args = argparse.Namespace(bin=args.bin, build_dir=args.build_dir,
                                    receipt=str(receipt_path),
                                    inherited_seconds=inherited_seconds,
                                    inherited_run=inherited,
                                    absolute_deadline=deadline)
    try:
        receipt = run_admitted(route_args)
    except ArmError as exc:
        if not receipt_path.exists():
            owner_after = compare.verify_owner_fingerprint(owner_before, phase35)
            refusal = {
                "schema": "gamebloke.phase37-arm-fast/1", "status": "refused",
                "created_utc": datetime.now(timezone.utc).isoformat(),
                "source": source_identity(root),
                "task_driver_sha256": sha_file(Path(__file__).resolve()),
                "host": {"system": platform.platform(), "machine": platform.machine(),
                         "host": checked_host()},
                "stages": {"inherited": inherited}, "error": str(exc),
                "guest_execution_started": False,
                "owner_state": {"before": owner_before, "after": owner_after,
                                "unchanged": owner_before == owner_after},
                "total_elapsed_seconds": round(time.monotonic() - started, 6),
            }
            save_receipt(receipt_path, refusal)
        raise
    finally:
        owner_after = compare.verify_owner_fingerprint(owner_before, phase35)
    if owner_before != owner_after:
        receipt["status"] = "refused"
        receipt["error"] = "owner-worktree-changed-during-canonical-command"
        receipt["owner_state"] = {"before": owner_before, "after": owner_after,
                                  "unchanged": False}
        digest = save_receipt(receipt_path, receipt)
        fail("cleanup", "owner-worktree-changed", f"receipt={receipt_path} sha256={digest}")
    print(f"phase37-arm: canonical command completed in "
          f"{time.monotonic() - started:.3f}s (deadline={MAX_FAST_SECONDS:.0f}s)")
    return receipt


def workflow_steps() -> list[tuple[str, list[str]]]:
    return [
        ("configure", ["cmake", "--preset", PRESET]),
        ("build", ["cmake", "--build", "--preset", PRESET]),
        ("ctest", ["ctest", "--preset", PRESET]),
        ("post", ["ctest", "--preset", PRESET + "-post"]),
    ]


def setup_seconds(record: dict[str, Any]) -> float:
    setup = record.get("setup")
    check = record.get("check")
    total = (setup.get("elapsed_seconds", 0.0) if isinstance(setup, dict) else 0.0)
    total += check.get("elapsed_seconds", 0.0) if isinstance(check, dict) else 0.0
    return total


def timing_line(stages: dict[str, Any], receipt: dict[str, Any]) -> str:
    return (
        f"phase37-arm timing: setup={setup_seconds(stages['setup']):.3f}s; "
        f"configure={stages['configure']['elapsed_seconds']:.3f}s; "
        f"fixture_prepare={stages['fixture_prepare']['elapsed_seconds']:.3f}s; "
        f"build={stages['build']['elapsed_seconds']:.3f}s; "
        f"ctest={stages['ctest']['elapsed_seconds']:.3f}s; "
        f"post={stages['post']['elapsed_seconds']:.3f}s; "
        f"postprocessing={stages['postprocess']['elapsed_seconds']:.3f}s; "
        f"selection={stages['selection']['elapsed_seconds']:.3f}s; "
        f"diagnostics_execute={stages['diagnostics_execute']['elapsed_seconds']:.3f}s; "
        f"total={receipt['total_elapsed_seconds']:.3f}s; "
        f"guest_fps={receipt['collection'].get('guest_fps')}"
    )


def write_step_summary(stages: dict[str, Any], receipt: dict[str, Any]) -> None:
    """Mirror the timing line into the GitHub step summary when hosted.

    The workflow may not add its own run line here (the policy allows heavy
    jobs only the workflow preset or the lane command), so the lane writes the
    summary itself. Local runs have no GITHUB_STEP_SUMMARY and skip this.
    """
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    try:
        line = timing_line(stages, receipt)
    except (KeyError, TypeError):
        return
    try:
        with open(path, "a", encoding="utf-8") as out:
            out.write("### ARM lane timings\n\n```\n%s\n```\n" % line)
    except OSError:
        return


def verify_workflow_definition(root: Path) -> None:
    data = read_json(root / "CMakePresets.json", "CMakePresets.json")
    workflows = data.get("workflowPresets", [])
    matches = [item for item in workflows if item.get("name") == PRESET]
    expected = [
        {"type": "configure", "name": PRESET},
        {"type": "build", "name": PRESET},
        {"type": "test", "name": PRESET},
        {"type": "test", "name": PRESET + "-post"},
    ]
    if len(matches) != 1 or matches[0].get("steps") != expected:
        fail("preflight", "workflow-steps-mismatch", str(matches))


def run_lane(args: argparse.Namespace) -> dict[str, Any]:
    root = ROOT.resolve()
    phase35, compare = modules()
    receipt_path = safe_receipt(args.receipt, root)
    owner_before = compare.owner_fingerprint(phase35)
    source = source_identity(root)
    verify_workflow_definition(root)
    build = root / "build/diagnostics-arm"
    report_dir = root / "build/phase37-arm"
    mkdir_private(report_dir)
    junit = build / "junit.xml"
    collection_path = build / "phase35-armed/collection.json"
    if build.exists() or junit.exists() or collection_path.exists():
        fail("preflight", "stale-build-or-report", str(build))
    started = time.monotonic()
    deadline = started + MAX_LANE_SECONDS
    stages: dict[str, Any] = {}
    selected: dict[str, Any] = {}
    junit_check: dict[str, Any] = {}
    collection_check: dict[str, Any] = {}
    log_meta: dict[str, Any] = {}
    witnesses: dict[str, bool] = {}
    evidence_started: float | None = None
    status = "refused"
    error_text = ""
    try:
        stages["setup"] = run_setup(root, deadline)
        configure_record = run(workflow_steps()[0][1], cwd=root, deadline=deadline)
        record_required_stage(stages, "configure", configure_record, "configure")
        # The ARM fixture preparation is a direct build-target invocation, not a
        # workflow step, so the four-preset workflow definition stays unchanged.
        fixture_record = run(["cmake", "--build", "--preset", PRESET,
                              "--target", "gbl_fixture_indexes"],
                             cwd=root, deadline=deadline)
        record_required_stage(stages, "fixture_prepare", fixture_record,
                              "fixture_prepare")
        build_record = run(workflow_steps()[1][1], cwd=root, deadline=deadline)
        record_required_stage(stages, "build", build_record, "build")
        selection_started = time.monotonic()
        selection, list_raw = run_ctest_list(build, root, deadline)
        selected = selection
        stages["selection"] = {"required_test": selected["required_test"],
                                "exact": selected["exact"],
                                "registered_count": selected["registered_count"],
                                "elapsed_seconds": round(time.monotonic() - selection_started, 6),
                                "stdout_sha256": sha_bytes(list_raw)}
        if junit.exists() or collection_path.exists():
            fail("preflight", "stale-report", str(junit if junit.exists() else collection_path))
        test_record = run(workflow_steps()[2][1], cwd=root, deadline=deadline)
        record_required_stage(stages, "ctest", test_record, "ctest")
        snapshot_ctest_log(build)
        post_record = run(workflow_steps()[3][1], cwd=root, deadline=deadline)
        record_required_stage(stages, "post", post_record, "post")
        evidence_started = time.monotonic()
        junit_raw = junit.read_bytes()
        junit_check = verify_junit(junit_raw, exact=False)
        stages["diagnostics_execute"] = {
            "elapsed_seconds": round(
                junit_testcase_seconds(junit_raw, "diagnostics.execute"), 6),
            "status": "passed",
        }
        collection_check = verify_collection(collection_path, build, source)
        log_text, log_meta = read_test_log(build, CTEST_LOG_ASIDE)
        witnesses = verify_witness(log_text)
        status = "passed"
    except ArmError as exc:
        error_text = str(exc)
    except Exception as exc:
        error_text = f"unexpected: {type(exc).__name__}: {exc}"
    finally:
        owner_after = compare.verify_owner_fingerprint(owner_before, phase35)
        if owner_before != owner_after:
            error_text = error_text or "owner-worktree-changed"
    retained_reports: dict[str, Any] = {}
    for name, path, suffix in (("junit", junit, ".junit.xml"),
                               ("collection", collection_path, ".collection.json"),
                               ("test_log", build / CTEST_LOG_ASIDE, ".log")):
        if path.exists() and path.is_file() and not path.is_symlink():
            retained = receipt_path.with_name(receipt_path.stem + suffix)
            try:
                shutil.copyfile(path, retained)
                retained_reports[name] = {"path": str(retained), "sha256": sha_file(retained)}
            except OSError as exc:
                error_text = error_text or f"evidence-copy: {exc}"
    if evidence_started is not None:
        stages["postprocess"] = {
            "elapsed_seconds": round(time.monotonic() - evidence_started, 6),
            "status": "passed" if not error_text else "refused",
            "retained_reports": retained_reports,
        }
    if error_text:
        status = "refused"
    receipt = {
        "schema": "gamebloke.phase37-arm-lane/1", "status": status,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "source": source, "host": {"system": platform.platform(),
                                      "machine": platform.machine(), "host": checked_host(),
                                      "runner": os.environ.get("RUNNER_NAME"),
                                      "image": os.environ.get("ImageOS"),
                                      "run_id": os.environ.get("GITHUB_RUN_ID")},
        "workflow_steps": workflow_steps(), "stages": stages,
        "required_test": selected, "junit": junit_check,
        "collection": collection_check, "test_log": log_meta,
        "junit_path": str(junit), "collection_path": str(collection_path),
        "witnesses": witnesses if status == "passed" else {},
        "retained_reports": retained_reports, "error": error_text or None,
        "owner_state": {"before": owner_before, "after": owner_after,
                        "unchanged": owner_before == owner_after},
        "total_elapsed_seconds": round(time.monotonic() - started, 6),
    }
    digest = save_receipt(receipt_path, receipt)
    if status != "passed" or error_text:
        fail("receipt", "refused", f"{error_text}; receipt={receipt_path} sha256={digest}")
    print("phase37-arm: characterization passed; no throughput threshold enabled")
    print(timing_line(stages, receipt))
    write_step_summary(stages, receipt)
    print(f"phase37-arm: receipt={receipt_path} sha256={digest}")
    return receipt


def test_self() -> None:
    if TASK_FILES.count("tests/gates/phase37_compare.py") != 1:
        fail("self-test", "task-overlay-set-mismatch",
             "comparator must be included exactly once in the cost overlay set")
    valid_list = canonical({"tests": [{"name": TEST, "properties": [
        {"name": "DISABLED", "value": False}]}]})
    verify_selection(valid_list, exact=True)
    for bad in (
        canonical({"tests": []}),
        canonical({"tests": [{"name": TEST}, {"name": "extra"}]}),
        canonical({"tests": [{"name": TEST, "properties": [
            {"name": "DISABLED", "value": True}]}]}),
        canonical({"tests": [{"name": TEST, "properties": [
            {"name": "FIXTURES_REQUIRED", "value": "fixture"}]}]}),
    ):
        try:
            verify_selection(bad, exact=True)
        except ArmError:
            pass
        else:
            fail("self-test", "selection-mutation-accepted", bad.decode())
    for name, value in (("WILL_FAIL", True),
                        ("PASS_REGULAR_EXPRESSION", ["false pass"]),
                        ("SKIP_REGULAR_EXPRESSION", ["skip test"]),
                        ("SKIP_RETURN_CODE", 77)):
        masked = canonical({"tests": [{"name": TEST, "properties": [
            {"name": name, "value": value}]}]})
        try:
            verify_selection(masked, exact=True)
        except ArmError as exc:
            if exc.code != "ctest-result-masking-property":
                fail("self-test", "masking-property-wrong-refusal", str(exc))
        else:
            fail("self-test", "masking-property-accepted", name)
    valid_junit = (f'<testsuite tests="2" failures="0" errors="0" skipped="0">'
                   f'<testcase name="{TEST}"/><testcase name="other"/></testsuite>').encode()
    if verify_junit(valid_junit, exact=False)["total_rows"] != 2:
        fail("self-test", "full-junit-summary-mismatch", "expected two rows")
    for bad in (
        b'<testsuite tests="1"><testcase name="other"/></testsuite>',
        f'<testsuite><testcase name="{TEST}"/><testcase name="{TEST}"/></testsuite>'.encode(),
        f'<testsuite><testcase name="{TEST}"><skipped/></testcase></testsuite>'.encode(),
        f'<testsuite><testcase name="{TEST}"><failure/></testcase></testsuite>'.encode(),
        b"<testsuite",
    ):
        try:
            verify_junit(bad, exact=False)
        except ArmError:
            pass
        else:
            fail("self-test", "junit-mutation-accepted", bad.decode("utf-8", "replace"))
    class FakeManifest:
        def current_source_manifest(self, _root: Path) -> tuple[list[dict[str, Any]], str, str]:
            return ([{"path": "src/machine.c"}], "a" * 64, "b" * 40)
    if runtime_manifest_identity(ROOT, FakeManifest(), "b" * 40) != ("a" * 64, 1):
        fail("self-test", "runtime-manifest-summary-mismatch", "valid manifest rejected")
    try:
        runtime_manifest_identity(ROOT, FakeManifest(), "c" * 40)
    except ArmError:
        pass
    else:
        fail("self-test", "runtime-manifest-head-mutation-accepted", "wrong head")
    failed_stage = {"argv": ["ctest", "--preset", PRESET], "exit_status": 8,
                    "stdout_tail": "synthetic CTest failure", "stderr_tail": "diagnostic"}
    recorded_stage: dict[str, Any] = {}
    failure_evidence: dict[str, str] = {}
    def preserve_synthetic_failure() -> None:
        failure_evidence["junit_sha256"] = "d" * 64
    try:
        record_required_stage(recorded_stage, "ctest", failed_stage,
                             "synthetic-ctest", preserve_synthetic_failure)
    except ArmError as exc:
        if exc.code != "command-failed":
            fail("self-test", "failed-stage-wrong-refusal", str(exc))
    else:
        fail("self-test", "failed-stage-accepted", "synthetic nonzero CTest")
    if recorded_stage.get("ctest") != failed_stage or \
            failure_evidence.get("junit_sha256") != "d" * 64:
        fail("self-test", "failed-stage-evidence-lost", str(recorded_stage))
    verify_workflow_definition(ROOT)
    # The post preset reruns ctest in the same tree and overwrites LastTest.log, so the
    # main CTest log must survive in the snapshot taken before it.
    import tempfile
    with tempfile.TemporaryDirectory(prefix="phase37-log-") as tmp:
        build = Path(tmp)
        log = build / "Testing/Temporary/LastTest.log"
        log.parent.mkdir(parents=True)
        log.write_text("route_passes=1 stage=complete\n")
        snapshot_ctest_log(build)
        log.write_text("post-only output\n")
        kept, _meta = read_test_log(build, CTEST_LOG_ASIDE)
        if "route_passes=1 stage=complete" not in kept or "post-only" in kept:
            fail("self-test", "ctest-log-snapshot-lost", kept)
        try:
            snapshot_ctest_log(build)
        except ArmError as exc:
            if exc.code != "stale-ctest-log-snapshot":
                fail("self-test", "snapshot-wrong-refusal", str(exc))
        else:
            fail("self-test", "stale-snapshot-accepted", "second snapshot overwrote the first")
    print("phase37-arm: self-test passed overlay, selectors, result-masking controls, JUnit, source manifest, failed-stage retention, and post-run log snapshot")


def check_selector(args: argparse.Namespace) -> None:
    build = Path(args.build_dir)
    if not build.is_absolute():
        build = ROOT / build
    build = Path(os.path.abspath(build))
    if ROOT / "build" not in build.parents:
        fail("selection", "unsafe-build-path", str(build))
    selection, raw = run_ctest_list(build, ROOT, time.monotonic() + 30)
    print(f"phase37-arm: exact selector passed test={selection['required_test']} "
          f"registered={selection['registered_count']} sha256={sha_bytes(raw)}")


def copy_overlay(source: Path, target: Path, paths: tuple[str, ...]) -> dict[str, str]:
    result: dict[str, str] = {}
    for rel in paths:
        src = source / rel
        dst = target / rel
        if not src.is_file() or src.is_symlink():
            fail("measure-cost", "overlay-missing-or-unsafe", rel)
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        result[rel] = sha_file(src)
    return result


def clone_at(root: Path, dest: Path, ref: str, deadline: float) -> None:
    if dest.exists():
        fail("measure-cost", "stale-scratch", str(dest))
    record = run(["git", "clone", "--quiet", "--shared", "--no-checkout",
                  str(root), str(dest)], cwd=root, deadline=deadline)
    require_success("measure-cost", record)
    record = run(["git", "-C", str(dest), "checkout", "--quiet", "--detach", ref],
                 cwd=dest, deadline=deadline)
    require_success("measure-cost", record)
    actual_head = git_text("rev-parse", "HEAD", root=dest)
    if actual_head != ref:
        fail("measure-cost", "baseline-checkout-mismatch", actual_head)


def link_toolchain_cache(source: Path, shared_root: Path, deadline: float) -> dict[str, Any]:
    build_root = source / "build"
    build_root.mkdir(mode=0o700, exist_ok=True)
    destination = build_root / "toolchains"
    if destination.exists() or destination.is_symlink():
        fail("toolchain-cache", "destination-exists", str(destination))
    record = run(["cp", "-a", "-l", str(shared_root), str(destination)],
                 cwd=source, deadline=deadline)
    require_success("toolchain-cache", record)
    if not destination.is_dir() or destination.is_symlink():
        fail("toolchain-cache", "copy-identity-mismatch", str(destination))
    return {"mode": "hardlinks-to-verified-shared-cache", "source": str(shared_root),
            "destination": str(destination), "command": record}


def prepare_cost_candidate(source: Path, scratch: Path, expected_head: str,
                           receipt: dict[str, Any],
                           candidate: dict[str, Any], phase35: Any, phase36: Any,
                           compare: Any, deadline: float) -> dict[str, Any]:
    """Apply the same receipt-bound Phase 36 source row to both lane variants."""
    rows_before, base_runtime_sha, head = phase35.current_source_manifest(source)
    base_machine_rows = [row for row in receipt.get("source", {}).get("effective_files", [])
                         if isinstance(row, dict) and row.get("path") == "src/machine.c"]
    if len(base_machine_rows) != 1:
        fail("measure-cost", "phase35-machine-row-missing", str(len(base_machine_rows)))
    if head != expected_head:
        fail("measure-cost", "baseline-ref-checkout-mismatch", head)
    before_machine_rows = [row for row in rows_before if row.get("path") == "src/machine.c"]
    if before_machine_rows != base_machine_rows:
        fail("measure-cost", "candidate-base-machine-mismatch", str(before_machine_rows))
    patch_bytes = compare.safe_regular(compare.PHASE36_PATCH, max_bytes=2_000_000,
                                       label="Phase 36 candidate patch")
    compare.wrap_error("cost candidate patch binding", lambda: phase36.validate_patch_binding(
        candidate, compare.PHASE36_PATCH, patch_bytes))
    patch_copy = scratch / (source.name + ".phase36.patch")
    patch_copy.write_bytes(patch_bytes)
    os.chmod(patch_copy, 0o600)
    rc, _out, err, patch_elapsed = phase35.run_bounded(
        ["/usr/bin/patch", "-p1", "--batch", "--forward", "-i", str(patch_copy)],
        cwd=source, timeout=min(20.0, max(0.1, deadline - time.monotonic())),
        output_limit=200_000, check=False, absolute_deadline=deadline)
    if rc != 0:
        fail("measure-cost", "candidate-patch-apply-failed",
             err.decode("utf-8", "replace")[-1500:])
    rows_candidate, candidate_runtime_sha, candidate_head = \
        phase35.current_source_manifest(source)
    after_machine_rows = [row for row in rows_candidate if row.get("path") == "src/machine.c"]
    expected_candidate_row = candidate.get("source", {}).get("candidate_changed_row")
    if candidate_head != head or after_machine_rows != [expected_candidate_row]:
        fail("measure-cost", "candidate-machine-fingerprint-mismatch",
             str(after_machine_rows))
    before_by_path = {row["path"]: row for row in rows_before}
    after_by_path = {row["path"]: row for row in rows_candidate}
    if set(before_by_path) != set(after_by_path):
        fail("measure-cost", "candidate-changed-file-set", "patch changed source file set")
    changed = sorted(path for path in before_by_path
                     if before_by_path[path] != after_by_path[path])
    if changed != ["src/machine.c"]:
        fail("measure-cost", "candidate-extra-source-change", str(changed))
    helper_rows = [row for row in rows_before
                   if row.get("path") == "tests/gates/phase35_benchmark.py"]
    if len(helper_rows) != 1 or sha_file(source / "tests/gates/phase35_benchmark.py") != \
            helper_rows[0].get("sha256"):
        fail("measure-cost", "baseline-helper-row-mismatch", source.name)
    adapter = allow_candidate_collection_overlay(
        source, phase35, receipt, rows_candidate,
        expected_base_helper_sha256=helper_rows[0]["sha256"],
        expected_source_head=expected_head)
    if adapter["candidate_rows_sha256"] != sha_bytes(canonical(rows_candidate)):
        fail("measure-cost", "candidate-adapter-binding-mismatch", source.name)
    return {
        "source_head": head,
        "phase36_base_head": candidate["source"]["base_head"],
        "base_machine_sha256": base_machine_rows[0]["sha256"],
        "candidate_machine_sha256": after_machine_rows[0]["sha256"],
        "base_runtime_manifest_sha256": base_runtime_sha,
        "candidate_rows_sha256": sha_bytes(canonical(rows_candidate)),
        "candidate_runtime_manifest_sha256": adapter["runtime_manifest_sha256"],
        "phase36_candidate_rows_sha256": candidate["source"]["candidate_rows_sha256"],
        "patch_sha256": candidate["patch"]["sha256"],
        "base_helper_sha256": helper_rows[0]["sha256"],
        "changed_paths": changed,
        "patch_elapsed_seconds": round(patch_elapsed, 6),
        "collection_adapter": adapter,
    }


def retain_cost_report(source_path: Path, receipt_path: Path,
                       stem: str, suffix: str) -> dict[str, Any]:
    try:
        info = source_path.lstat()
    except OSError as exc:
        fail("measure-cost", "required-report-missing", f"{source_path}: {exc}")
    if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode) or \
            info.st_size > MAX_REPORT_BYTES:
        fail("measure-cost", "unsafe-report", str(source_path))
    retained = receipt_path.with_name(receipt_path.stem + "-" + stem + suffix)
    if retained.exists() or retained.is_symlink():
        fail("measure-cost", "retained-report-exists", str(retained))
    shutil.copyfile(source_path, retained)
    os.chmod(retained, 0o600)
    return {"path": str(retained), "sha256": sha_file(retained), "size": retained.stat().st_size}


def retain_existing_cost_reports(label: str, build: Path, receipt_path: Path,
                                 lane_receipt: Path | None = None) -> dict[str, Any]:
    candidates = [
        ("junit", build / "junit.xml", ".junit.xml"),
        ("collection", build / "phase35-armed/collection.json", ".collection.json"),
        ("test_log", build / (CTEST_LOG_ASIDE if (build / CTEST_LOG_ASIDE).exists()
                              else "Testing/Temporary/LastTest.log"), ".log"),
    ]
    if lane_receipt is not None:
        candidates.append(("lane_receipt", lane_receipt, ".lane.json"))
    preserved: dict[str, Any] = {}
    for name, path, suffix in candidates:
        if path.exists() and not path.is_symlink():
            preserved[name] = retain_cost_report(
                path, receipt_path, label + "-diagnostic", suffix)
    return preserved


def measure_cost(args: argparse.Namespace) -> dict[str, Any]:
    root = ROOT.resolve()
    phase35, compare = modules()
    phase35_authority, phase36 = compare.modules()
    receipt_path = safe_receipt(args.receipt, root)
    if not re.fullmatch(r"[0-9a-f]{40}", args.baseline_ref):
        fail("preflight", "baseline-ref-not-immutable", args.baseline_ref)
    base_record = run(["git", "cat-file", "-e", args.baseline_ref + "^{commit}"],
                      cwd=root, deadline=time.monotonic() + 30)
    require_success("preflight", base_record)
    receipt_authority, candidate_doc, _profile = compare.load_authorities(
        phase35_authority, phase36)
    owner_before = compare.owner_fingerprint(phase35)
    started = time.monotonic()
    total_deadline = started + MAX_COST_SECONDS
    scratch = root / "private" / f"gamebloke-phase37-arm-cost-{uuid.uuid4().hex[:10]}"
    scratch.mkdir(mode=0o700)
    source_before = scratch / "before"
    source_after = scratch / "after"
    records: dict[str, Any] = {}
    cleanup = {"path": str(scratch), "removed": False}
    retained_reports: dict[str, Any] = {}
    error_text = ""
    owner_after = owner_before
    before_retained: dict[str, Any] = {}
    after_retained: dict[str, Any] = {}
    try:
        for label, dest in (("before", source_before), ("after", source_after)):
            clone_at(root, dest, args.baseline_ref,
                     min(total_deadline, time.monotonic() + 120))
        owner_overlays = copy_overlay(root, source_before, OWNER_FILES)
        after_owner_overlays = copy_overlay(root, source_after, OWNER_FILES)
        if owner_overlays != after_owner_overlays:
            fail("measure-cost", "owner-overlay-mismatch", "before and after owner files differ")
        before_candidate = prepare_cost_candidate(
            source_before, scratch, args.baseline_ref, receipt_authority, candidate_doc,
            phase35_authority, phase36, compare, total_deadline)
        after_candidate = prepare_cost_candidate(
            source_after, scratch, args.baseline_ref, receipt_authority, candidate_doc,
            phase35_authority, phase36, compare, total_deadline)
        if before_candidate["candidate_machine_sha256"] != after_candidate["candidate_machine_sha256"] or \
                before_candidate["patch_sha256"] != after_candidate["patch_sha256"] or \
                before_candidate["base_helper_sha256"] != after_candidate["base_helper_sha256"] or \
                before_candidate["collection_adapter"]["adapter_helper_sha256"] != \
                after_candidate["collection_adapter"]["adapter_helper_sha256"]:
            fail("measure-cost", "candidate-variant-mismatch",
                 "candidate patch or exact baseline helper/adapter differs")
        after_overlays = copy_overlay(root, source_after, TASK_FILES)
        task_adapter = allow_cost_task_overlays(
            source_after, after_candidate["collection_adapter"]["adapter_helper_sha256"],
            after_overlays, phase35_authority)
        before_rows, _before_digest, _before_head = \
            phase35_authority.current_source_manifest(source_before)
        after_rows, _after_digest, _after_head = \
            phase35_authority.current_source_manifest(source_after)
        allowed_after_paths = set(TASK_FILES) | {"tests/gates/phase35_benchmark.py"}
        before_production_rows = [row for row in before_rows
                                  if row["path"] not in allowed_after_paths]
        after_production_rows = [row for row in after_rows
                                 if row["path"] not in allowed_after_paths]
        if before_production_rows != after_production_rows:
            fail("measure-cost", "production-source-rows-differ",
                 str(sorted(set(row["path"] for row in before_production_rows) ^
                             set(row["path"] for row in after_production_rows))))
        before_source = source_identity(source_before)
        after_source = source_identity(source_after)
        if before_source["runtime_manifest_sha256"] != \
                before_candidate["collection_adapter"]["runtime_manifest_sha256"]:
            fail("measure-cost", "baseline-runtime-manifest-mismatch", "adapter identity differs")
        if after_source["runtime_manifest_sha256"] != task_adapter["runtime_manifest_sha256"]:
            fail("measure-cost", "updated-runtime-manifest-mismatch", "task adapter identity differs")
        shared_toolchain = root / "build/toolchains"
        before_cache = link_toolchain_cache(source_before, shared_toolchain, total_deadline)
        after_cache = link_toolchain_cache(source_after, shared_toolchain, total_deadline)
        records["toolchain"] = {
            "mode": "existing-locked-install; setup validation only; no cold fetch measured",
            "before_cache": before_cache, "after_cache": after_cache,
            "lock_sha256": sha_file(root / "toolchain/arm-none-eabi.lock"),
        }
        lane_environment = compare.env_identity()
        records["environment"] = {"host": checked_host(), "platform": platform.platform(),
                                   "machine": platform.machine(),
                                   "processor": platform.processor(),
                                   "env": lane_environment}
        setup_timeout = MAX_LANE_SECONDS
        records["preparation_seconds"] = round(time.monotonic() - started, 6)
        baseline_started = time.monotonic()
        baseline_deadline = min(total_deadline, baseline_started + setup_timeout)
        baseline_steps: dict[str, Any] = {}
        records["before"] = {"source": before_source, "stages": baseline_steps,
                              "mode": "local-baseline-four-preset-steps",
                              "status": "running"}
        baseline_steps["setup"] = run_setup(source_before, baseline_deadline)
        verify_workflow_definition(source_before)

        def preserve_before_ctest_failure() -> None:
            before_retained.update(retain_existing_cost_reports(
                "before", source_before / "build/diagnostics-arm", receipt_path))
            records["before"]["retained_reports"] = before_retained

        for name, argv in workflow_steps():
            if name == "ctest":
                selection_started = time.monotonic()
                selected, selection_raw = run_ctest_list(
                    source_before / "build/diagnostics-arm", source_before, baseline_deadline)
                baseline_steps["selection_precheck"] = {
                    **selected, "elapsed_seconds": round(time.monotonic() - selection_started, 6),
                    "stdout_sha256": sha_bytes(selection_raw),
                }
                # The precheck is reported separately; the baseline duration below sums
                # only its original setup and four workflow steps.
            record = run(argv, cwd=source_before, deadline=baseline_deadline)
            record_required_stage(
                baseline_steps, name, record, "baseline-" + name,
                preserve_before_ctest_failure if name == "ctest" else None)
            if name == "ctest":
                snapshot_ctest_log(source_before / "build/diagnostics-arm")
        baseline_execution_wall = round(time.monotonic() - baseline_started, 6)
        baseline_validation_started = time.monotonic()
        baseline_build = source_before / "build/diagnostics-arm"
        baseline_junit = verify_junit(
            (baseline_build / "junit.xml").read_bytes(), exact=False)
        baseline_collection = verify_collection(
            baseline_build / "phase35-armed/collection.json", baseline_build, before_source)
        baseline_log, baseline_log_meta = read_test_log(baseline_build, CTEST_LOG_ASIDE)
        baseline_witnesses = verify_witness(baseline_log)
        before_retained = {
            "junit": retain_cost_report(baseline_build / "junit.xml", receipt_path,
                                        "before", ".junit.xml"),
            "collection": retain_cost_report(
                baseline_build / "phase35-armed/collection.json", receipt_path,
                "before", ".collection.json"),
            "test_log": retain_cost_report(
                baseline_build / CTEST_LOG_ASIDE, receipt_path,
                "before", ".log"),
        }
        baseline_measured = setup_seconds(baseline_steps["setup"]) + sum(
            baseline_steps[name]["elapsed_seconds"]
            for name in ("configure", "build", "ctest", "post"))
        baseline_validation_seconds = round(time.monotonic() - baseline_validation_started, 6)
        records["before"] = {
            "source": before_source, "stages": baseline_steps,
            "elapsed_seconds": round(baseline_measured, 6),
            "execution_wall_seconds_with_selection_precheck": baseline_execution_wall,
            "validation_after_measured_steps_seconds": baseline_validation_seconds,
            "mode": "local-baseline-four-preset-steps",
            "candidate": before_candidate, "toolchain_cache": before_cache,
            "junit": baseline_junit, "collection": baseline_collection,
            "test_log": baseline_log_meta, "witnesses": baseline_witnesses,
            "retained_reports": before_retained, "status": "passed",
        }
        after_started = time.monotonic()
        after_deadline = min(total_deadline, after_started + setup_timeout)
        receipt_local = source_after / "build/phase37-arm/updated-lane.json"
        records["after"] = {"source": after_source, "mode": "local-updated-driver",
                             "status": "running"}

        def preserve_after_lane_failure() -> None:
            after_retained.update(retain_existing_cost_reports(
                "after", source_after / "build/diagnostics-arm", receipt_path,
                lane_receipt=receipt_local))
            records["after"]["retained_reports"] = after_retained

        updated_command = run([sys.executable, "-B", "tests/gates/phase37_arm.py",
                               "lane", "--receipt", str(receipt_local)], cwd=source_after,
                              deadline=after_deadline)
        record_required_stage(records["after"], "command", updated_command,
                              "updated-lane", preserve_after_lane_failure)
        after_lane_receipt = read_json(receipt_local, "updated lane receipt")
        if after_lane_receipt.get("status") != "passed" or \
                after_lane_receipt.get("source", {}).get("runtime_manifest_sha256") != \
                after_source["runtime_manifest_sha256"] or \
                not after_lane_receipt.get("owner_state", {}).get("unchanged"):
            fail("measure-cost", "updated-lane-binding-mismatch",
                 "lane status/source/owner evidence did not bind to the cost source")
        after_build = source_after / "build/diagnostics-arm"
        after_retained = {
            "junit": retain_cost_report(after_build / "junit.xml", receipt_path,
                                         "after", ".junit.xml"),
            "collection": retain_cost_report(
                after_build / "phase35-armed/collection.json", receipt_path,
                "after", ".collection.json"),
            "test_log": retain_cost_report(
                after_build / CTEST_LOG_ASIDE, receipt_path,
                "after", ".log"),
            "lane_receipt": retain_cost_report(receipt_local, receipt_path,
                                               "after", ".lane.json"),
        }
        records["after"] = {
            "source": after_source,
            "elapsed_seconds": after_lane_receipt["total_elapsed_seconds"],
            "mode": "local-updated-driver", "command": updated_command,
            "receipt_path": str(receipt_local), "receipt_sha256": sha_file(receipt_local),
            "receipt": after_lane_receipt, "toolchain_cache": after_cache,
            "retained_reports": after_retained, "status": "passed",
        }
        records["owner_overlays"] = owner_overlays
        records["task_overlays"] = after_overlays
        records["candidate_match"] = {
            "same_phase36_candidate_machine_sha256":
                before_candidate["candidate_machine_sha256"] ==
                after_candidate["candidate_machine_sha256"],
            "same_phase36_patch_sha256": before_candidate["patch_sha256"] ==
                                         after_candidate["patch_sha256"],
            "same_phase35_base_helper_sha256": before_candidate["base_helper_sha256"] ==
                                              after_candidate["base_helper_sha256"],
            "same_phase35_adapter_sha256":
                before_candidate["collection_adapter"]["adapter_helper_sha256"] ==
                after_candidate["collection_adapter"]["adapter_helper_sha256"],
            "production_source_rows_equal": before_production_rows == after_production_rows,
            "same_owner_overlay_hashes": owner_overlays == after_owner_overlays,
            "after_task_adapter_sha256": task_adapter["adapter_helper_sha256"],
        }
        records["critical_path_delta_seconds"] = round(
            records["after"]["elapsed_seconds"] - records["before"]["elapsed_seconds"], 6)
        records["local_only"] = True
        records["hosted_cost_proven"] = False
        records["source_match"] = records["candidate_match"][
            "same_phase36_candidate_machine_sha256"] and records["candidate_match"][
            "same_phase36_patch_sha256"] and records["candidate_match"][
            "same_phase35_adapter_sha256"] and records["candidate_match"][
            "same_phase35_base_helper_sha256"] and records["candidate_match"][
            "production_source_rows_equal"] and records["candidate_match"][
            "same_owner_overlay_hashes"]
        if not records["source_match"]:
            fail("measure-cost", "source-match-failed", "candidate/owner inputs differ")
        records["status"] = "measured"
    except ArmError as exc:
        error_text = str(exc)
    except Exception as exc:
        error_text = f"unexpected: {type(exc).__name__}: {exc}"
    finally:
        if isinstance(records.get("before"), dict) and records["before"].get("status") == "running":
            records["before"]["status"] = "refused"
            records["before"]["error"] = error_text
        if isinstance(records.get("after"), dict) and records["after"].get("status") == "running":
            records["after"]["status"] = "refused"
            records["after"]["error"] = error_text
        if scratch.exists() and not scratch.is_symlink():
            try:
                shutil.rmtree(scratch)
            except OSError as exc:
                error_text = error_text or f"scratch-cleanup-failed: {exc}"
        cleanup["removed"] = not scratch.exists()
        try:
            owner_after = compare.verify_owner_fingerprint(owner_before, phase35)
        except Exception as exc:
            error_text = error_text or f"owner-fingerprint-failed: {exc}"
    status = "measured" if records.get("status") == "measured" and not error_text else "refused"
    receipt = {
        "schema": "gamebloke.phase37-arm-cost/1", "status": status,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "baseline_ref": args.baseline_ref, "records": records,
        "cleanup": cleanup,
        "owner_state": {"before": owner_before, "after": owner_after,
                        "unchanged": owner_before == owner_after},
        "retained_reports": {"before": before_retained, "after": after_retained},
        "error": error_text or None,
        "total_elapsed_seconds": round(time.monotonic() - started, 6),
    }
    digest = save_receipt(receipt_path, receipt)
    if not cleanup["removed"] or not receipt["owner_state"]["unchanged"]:
        fail("cleanup", "state-check-failed", str(cleanup))
    if status != "measured":
        fail("measure-cost", "refused", f"{error_text}; receipt={receipt_path} sha256={digest}")
    print(f"phase37-arm: local cost measured; before={records['before']['elapsed_seconds']:.3f}s "
          f"after={records['after']['elapsed_seconds']:.3f}s "
          f"delta={records['critical_path_delta_seconds']:.3f}s; hosted cost unproven; "
          f"total={receipt['total_elapsed_seconds']:.3f}s")
    print(f"phase37-arm: cost receipt={receipt_path} sha256={digest}")
    return receipt


def verify_owner_overlays(root: Path, source_root: Path) -> tuple[dict[str, str], dict[str, Any]]:
    overlays: dict[str, str] = {}
    live_unchecked: dict[str, Any] = {}
    for rel in OWNER_FILES:
        current = sha_file(root / rel)
        observed = sha_file(source_root / rel)
        if rel in LIVE_UNCHECKED:
            live_unchecked[rel] = {"live_sha256": current, "supplement_sha256": observed,
                                   "matches": current == observed}
        elif current != observed:
            fail("reconstruction", "owner-overlay-mismatch", rel)
        overlays[rel] = current
    return overlays, live_unchecked


PRIVATE_DEPENDENT_COMMANDS = frozenset({"preflight", "admitted", "fast", "measure-cost"})
# `lane` stays guard-free: measure-cost re-invokes it inside a private-less clone and it is the CI ARM job.
PRIVATE_FREE_COMMANDS = frozenset({"self-test", "check-selector", "lane", "validate"})


def private_evidence_paths(root: Path) -> list[tuple[Path, bool]]:
    evidence = root / "private/phase35-matched-release-baseline/evidence"
    return [
        (evidence / "phase35-release-receipt.json", False),
        (evidence / "source-supplement-manifest.json", False),
        (evidence / "source-supplement", True),
        (root / "private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch", False),
    ]


def require_private_evidence(root: Path) -> None:
    for path, is_dir in private_evidence_paths(root):
        ok = path.is_dir() if is_dir else path.is_file()
        if not ok:
            fail("preflight", "private-evidence-missing",
                 f"private evidence missing: {path} (private/ is gitignored, so this route is "
                 "local-only and cannot run from a fresh clone)")


def owner_preflight(root: Path) -> dict[str, Any]:
    evidence = root / "private/phase35-matched-release-baseline/evidence"
    supplement = evidence / "source-supplement"
    manifest_path = evidence / "source-supplement-manifest.json"
    require_private_evidence(root)
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        rows = {row["path"]: row for row in manifest["files"]}
    except (OSError, ValueError, KeyError, TypeError) as exc:
        fail("preflight", "owner-supplement-corrupt", f"manifest unreadable: {exc}")
    for rel in OWNER_FILES:
        row = rows.get(rel)
        target = supplement / rel
        if row is None or not target.is_file():
            fail("preflight", "private-evidence-missing",
                 f"private evidence missing: supplement file {rel} (local-only route)")
        if sha_file(target) != row.get("sha256"):
            fail("preflight", "owner-supplement-corrupt", rel)
    try:
        _overlays, live_unchecked = verify_owner_overlays(root, supplement)
    except ArmError as exc:
        if exc.code != "owner-overlay-mismatch":
            raise
        rel = exc.detail
        live, pinned = sha_file(root / rel), sha_file(supplement / rel)
        fail("preflight", "owner-file-drifted",
             f"owner build file {rel} drifted from the Phase 35 supplement "
             f"(live {live[:8]} != supplement {pinned[:8]}); restore the file or deliberately re-pin")
    return {"owner_files": len(OWNER_FILES), "live_unchecked": live_unchecked}


def run_preflight() -> None:
    result = owner_preflight(ROOT)
    notes = ", ".join(
        f"{rel} live {'matches' if info['matches'] else 'differs'}"
        for rel, info in sorted(result["live_unchecked"].items()))
    print(f"phase37-arm: preflight ok; {result['owner_files']} owner files checked; "
          f"live-unchecked: {notes}")


RECEIPT_SCHEMAS = {
    "fast": "gamebloke.phase37-arm-fast/1",
    "lane": "gamebloke.phase37-arm-lane/1",
    "cost": "gamebloke.phase37-arm-cost/1",
}
PASSING_STATUS = {"fast": "passed", "lane": "passed", "cost": "measured"}
_NUM = (int, float)
_NONE = type(None)
_ANY = object
RECEIPT_KEYS: dict[str, dict[str, Any]] = {
    "fast": {
        "schema": str, "status": str, "created_utc": str, "source": dict, "host": dict,
        "task_driver_sha256": str, "owner_overlay_hashes": dict, "toolchain_cache": dict,
        "inherited_seconds": _NUM, "inherited_run": _ANY, "stages": dict, "result": dict,
        "error": (str, _NONE), "total_elapsed_seconds": _NUM, "canonical_total_seconds": _NUM,
    },
    "lane": {
        "schema": str, "status": str, "created_utc": str, "source": dict, "host": dict,
        "workflow_steps": list, "stages": dict, "required_test": dict, "junit": dict,
        "collection": dict, "test_log": dict, "junit_path": str, "collection_path": str,
        "witnesses": dict, "retained_reports": dict, "error": (str, _NONE),
        "owner_state": dict, "total_elapsed_seconds": _NUM,
    },
    "cost": {
        "schema": str, "status": str, "created_utc": str, "baseline_ref": str, "records": dict,
        "cleanup": dict, "owner_state": dict, "retained_reports": dict,
        "error": (str, _NONE), "total_elapsed_seconds": _NUM,
    },
}
FAST_RESULT_KEYS = {"owner_state": dict, "retained_reports": dict}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _type_ok(value: Any, spec: Any) -> bool:
    if spec is _ANY:
        return True
    types = spec if isinstance(spec, tuple) else (spec,)
    if isinstance(value, bool) and bool not in types:
        return False
    return isinstance(value, types)


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            fail("validate", "report-malformed", f"duplicate key {key}")
        out[key] = value
    return out


def _check_keys(doc: dict[str, Any], table: dict[str, Any], where: str) -> None:
    for key, spec in table.items():
        if key not in doc:
            fail("validate", "receipt-malformed", f"{where}missing key {key}")
        if not _type_ok(doc[key], spec):
            fail("validate", "receipt-malformed", f"{where}wrong type for {key}")


def receipt_owner_state(kind: str, doc: dict[str, Any]) -> dict[str, Any]:
    return doc["result"]["owner_state"] if kind == "fast" else doc["owner_state"]


def receipt_retained_root(kind: str, doc: dict[str, Any]) -> dict[str, Any]:
    return doc["result"]["retained_reports"] if kind == "fast" else doc["retained_reports"]


def collect_retained(node: Any, prefix: str = "") -> list[tuple[str, dict[str, Any]]]:
    found: list[tuple[str, dict[str, Any]]] = []
    where = prefix or "retained"
    if isinstance(node, dict):
        if "path" in node or "sha256" in node:
            if not ("path" in node and "sha256" in node):
                fail("validate", "receipt-malformed",
                     f"retained report {where}: path/sha256 pair incomplete")
            found.append((where, node))
        else:
            for key in sorted(node):
                found.extend(collect_retained(node[key], f"{prefix}.{key}" if prefix else key))
    else:
        fail("validate", "receipt-malformed",
             f"retained report {where}: expected an object, got {type(node).__name__}")
    return found


def validate_receipt(kind: str, raw: bytes, receipt_dir: Path, *, require_files: bool = False,
                     expect_sha256: str | None = None, nested: bool = False,
                     root_dir: Path | None = None) -> dict[str, Any]:
    if kind not in RECEIPT_SCHEMAS:
        fail("validate", "unknown-kind", kind)
    try:
        doc = json.loads(
            raw, object_pairs_hook=_reject_duplicates,
            parse_constant=lambda item: (_ for _ in ()).throw(
                ValueError(f"invalid constant {item}")))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        fail("validate", "report-malformed", str(exc))
    if not isinstance(doc, dict):
        fail("validate", "report-malformed", "top level is not an object")
    if not isinstance(doc.get("schema"), str):
        fail("validate", "receipt-malformed", "missing or non-string schema")
    if doc.get("schema") != RECEIPT_SCHEMAS[kind]:
        fail("validate", "receipt-wrong-schema",
             f"{doc.get('schema')!r} is not a {kind} receipt ({RECEIPT_SCHEMAS[kind]})")
    status = doc.get("status")
    if not isinstance(status, str):
        fail("validate", "receipt-malformed", "missing or non-string status")
    if status != PASSING_STATUS[kind]:
        fail("validate", "receipt-not-passing",
             f"{kind} receipt status {status!r}, expected {PASSING_STATUS[kind]!r}")
    _check_keys(doc, RECEIPT_KEYS[kind], "")
    if kind == "fast":
        _check_keys(doc["result"], FAST_RESULT_KEYS, "result.")
    owner_state = receipt_owner_state(kind, doc)
    if not isinstance(owner_state.get("unchanged"), bool):
        fail("validate", "receipt-malformed", "owner_state.unchanged missing or not a boolean")
    if kind == "fast" and not SHA256_RE.match(doc["task_driver_sha256"]):
        fail("validate", "receipt-malformed", "task_driver_sha256 is not a sha256 digest")
    entries = collect_retained(receipt_retained_root(kind, doc))
    if not entries:
        fail("validate", "receipt-malformed", "no retained reports recorded")
    if kind == "cost":
        for side in ("before", "after"):
            if not any(name.split(".", 1)[0] == side for name, _entry in entries):
                fail("validate", "receipt-malformed", f"no retained reports recorded for {side}")
    for name, entry in entries:
        if not isinstance(entry["path"], str) or not isinstance(entry["sha256"], str) or \
                not SHA256_RE.match(entry["sha256"]):
            fail("validate", "receipt-malformed", f"retained report {name}: bad path or sha256")
        if "size" in entry and (not _type_ok(entry["size"], int) or entry["size"] < 0):
            fail("validate", "receipt-malformed", f"retained report {name}: bad size")
    raw_sha = sha_bytes(raw)
    if expect_sha256 is not None and raw_sha != expect_sha256:
        fail("validate", "receipt-digest-mismatch",
             f"receipt sha256 {raw_sha} != pinned {expect_sha256}")
    if doc["error"] is not None:
        fail("validate", "receipt-ceiling-violated", f"error is not null: {doc['error']}")
    if owner_state["unchanged"] is not True:
        fail("validate", "receipt-ceiling-violated", "owner_state.unchanged is not true")
    if kind == "cost":
        records = doc["records"]
        for field, wanted in (("local_only", True), ("hosted_cost_proven", False),
                              ("source_match", True)):
            if records.get(field) is not wanted:
                fail("validate", "receipt-ceiling-violated", f"records.{field} is not {wanted}")
    if kind == "fast" and doc["task_driver_sha256"] != sha_file(Path(__file__).resolve()):
        fail("validate", "stale-driver",
             "task_driver_sha256 does not match the current phase37_arm.py")
    absent: list[str] = []
    roots = [(root_dir or receipt_dir).resolve(), (ROOT / "build").resolve(), (ROOT / "private").resolve()]
    resolved: list[tuple[str, dict[str, Any], Path]] = []
    for name, entry in entries:  # containment of every path before any file is hashed
        candidate = Path(entry["path"])
        if not candidate.is_absolute():
            candidate = receipt_dir / candidate
        candidate = candidate.resolve()
        if not any(candidate == root or root in candidate.parents for root in roots):
            fail("validate", "receipt-path-escape",
                 f"retained report {name}: {entry['path']} resolves outside the receipt "
                 "directory, build/ and private/")
        resolved.append((name, entry, candidate))
    for name, entry, candidate in resolved:
        if not os.path.lexists(candidate):
            if require_files:
                fail("validate", "retained-report-absent", name)
            absent.append(name)
            continue
        try:
            candidate_bytes = read_regular_bytes(candidate)
        except ArmError as exc:
            fail("validate", exc.code, f"retained report {name}: {exc.detail}")
        actual_sha = sha_bytes(candidate_bytes)
        recorded_sha = entry["sha256"]
        if actual_sha != recorded_sha:
            fail("validate", "stale-digest", f"retained report {name} bytes changed")
        if "size" in entry:
            actual_size = len(candidate_bytes)
            recorded_size = entry["size"]
            if actual_size != recorded_size:
                fail("validate", "stale-digest", f"retained report {name} size changed")
        if kind == "cost" and name.rsplit(".", 1)[-1] == "lane_receipt" and not nested:
            nested_summary = validate_receipt(
                "lane", candidate_bytes, candidate.parent, require_files=require_files,
                nested=True, root_dir=root_dir or receipt_dir)
            absent.extend(f"{name}:{item}" for item in nested_summary["absent"])
    return {"kind": kind, "status": status, "sha256": raw_sha, "absent": absent}


def validate_receipt_file(kind: str, path: Path | str, *, require_files: bool = False,
                          expect_sha256: str | None = None) -> dict[str, Any]:
    path = Path(path)
    try:
        info = path.lstat()
    except OSError as exc:
        fail("validate", "missing-report", f"{path}: {exc}")
    if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
        fail("validate", "unsafe-file", str(path))
    if info.st_size > MAX_REPORT_BYTES:
        fail("validate", "file-too-large", str(path))
    try:
        raw = path.read_bytes()
    except OSError as exc:
        fail("validate", "missing-report", f"{path}: {exc}")
    summary = validate_receipt(kind, raw, path.parent, require_files=require_files,
                               expect_sha256=expect_sha256)
    summary["path"] = str(path)
    return summary


def run_validate(args: argparse.Namespace) -> None:
    summary = validate_receipt_file(args.kind, args.receipt, require_files=args.require_files,
                                    expect_sha256=args.expect_sha256)
    print(f"phase37-arm: validate ok path={summary['path']} sha256={summary['sha256']} "
          f"kind={summary['kind']} status={summary['status']} "
          f"retained-reports-absent={len(summary['absent'])}")
    for name in summary["absent"]:
        print(f"retained-report-absent: {name}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    subs.add_parser("self-test")
    subs.add_parser("preflight")
    selector = subs.add_parser("check-selector")
    selector.add_argument("--build-dir", required=True)
    admitted = subs.add_parser("admitted")
    admitted.add_argument("--bin", required=True)
    admitted.add_argument("--build-dir", required=True)
    admitted.add_argument("--receipt", required=True)
    admitted.add_argument("--inherited-seconds", type=float, default=0.0)
    fast = subs.add_parser("fast")
    fast.add_argument("--bin", required=True)
    fast.add_argument("--build-dir", required=True)
    fast.add_argument("--receipt", required=True)
    lane = subs.add_parser("lane")
    lane.add_argument("--receipt", required=True)
    cost = subs.add_parser("measure-cost")
    cost.add_argument("--baseline-ref", required=True)
    cost.add_argument("--receipt", required=True)
    validate = subs.add_parser("validate")
    validate.add_argument("--kind", required=True, choices=("fast", "lane", "cost"))
    validate.add_argument("--receipt", required=True)
    validate.add_argument("--expect-sha256")
    validate.add_argument("--require-files", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command in PRIVATE_DEPENDENT_COMMANDS and args.command != "preflight":
            require_private_evidence(ROOT)
        if args.command == "self-test":
            test_self()
        elif args.command == "preflight":
            run_preflight()
        elif args.command == "check-selector":
            check_selector(args)
        elif args.command == "admitted":
            run_admitted(args)
        elif args.command == "fast":
            run_fast(args)
        elif args.command == "lane":
            run_lane(args)
        elif args.command == "validate":
            run_validate(args)
        else:
            measure_cost(args)
    except ArmError as exc:
        print(f"phase37-arm: refused {exc}", file=sys.stderr)
        return 2
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"phase37-arm: refused io-error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        if isinstance(getattr(exc, "code", None), str) and isinstance(getattr(exc, "detail", None), str):
            print(f"phase37-arm: refused {exc}", file=sys.stderr)
            return 2
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
