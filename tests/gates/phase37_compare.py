#!/usr/bin/env python3
"""Receipt-bound Phase 37 source reconstruction and Release comparison."""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import math
import json
import os
import platform
import re
import shutil
import signal
import shlex
import statistics
import stat
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any
from xml.etree import ElementTree as ET


ROOT = Path(__file__).resolve().parents[2]
PHASE35_RECEIPT = ROOT / "private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json"
PHASE35_EVIDENCE = ROOT / "private/phase35-matched-release-baseline/evidence"
PHASE36_DIR = ROOT / ".planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change"
PHASE36_CANDIDATE = PHASE36_DIR / "36-CANDIDATE.json"
PHASE36_PROFILE = PHASE36_DIR / "36-PROFILE.json"
PHASE36_PATCH = ROOT / "private/phase36-sampled-bottleneck/evidence/candidate/candidate.patch"
PHASE37_PRIVATE = ROOT / "private/phase37-verified-improvement"
PHASE37_EVIDENCE = PHASE37_PRIVATE / "evidence"
FIXTURE_SHA256 = "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48"
FIXTURE_ID = "rkanoid-fast-smoke"
PROFILE = {
    "machine": "agb", "profile_version": 16, "boot": "direct-start",
    "bios": "none", "cartridge": "rom-only", "save": "none",
    "peripherals": "none",
}
WARMUP_FRAMES = 24
MEASURED_FRAMES = 120
MAX_FILE = 32_000_000
MAX_DRIVER_SECONDS = 180.0
MAX_SMOKE_SECONDS = 720.0
MAX_COMPARISON_SECONDS = 1500.0
MAX_CI_SELECTOR_SECONDS = 600.0
BUILD_ENV_KEYS = (
    "PATH", "CC", "CXX", "CFLAGS", "CXXFLAGS", "CPPFLAGS", "LDFLAGS",
    "CMAKE_PREFIX_PATH", "SDKROOT", "MACOSX_DEPLOYMENT_TARGET",
    "DEVELOPER_DIR", "ARCHFLAGS", "CPATH", "LIBRARY_PATH",
)
OWNER_FILES = (
    "AGENTS.md", "CMakeLists.txt", "adapters/libretro/gamebloke_libretro.c",
    "cmake/CheckContract.cmake", "contracts/evidence.json",
    "docs/evidence-contract.md", "docs/retroarch-first-use.md",
    "tests/gates/contract_case.cmake", "tests/inventory/ci.txt",
    "tests/libretro_frontend_test.c",
)


class CompareError(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise CompareError(code, detail)


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def canonical(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        refuse("validator-missing", str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def modules() -> tuple[Any, Any]:
    phase35 = load_module("phase35_benchmark", ROOT / "tests/gates/phase35_benchmark.py")
    phase36 = load_module("phase36_profile", ROOT / "tests/gates/phase36_profile.py")
    return phase35, phase36


def wrap_error(label: str, action: Any) -> Any:
    try:
        return action()
    except CompareError:
        raise
    except Exception as exc:
        code = getattr(exc, "code", "preflight-failed")
        refuse(code, f"{label}: {exc}")


def safe_regular(path: Path, *, max_bytes: int = MAX_FILE, label: str = "file") -> bytes:
    try:
        info = path.lstat()
    except OSError as exc:
        refuse("missing-file", f"{label}: {exc}")
    if not stat.S_ISREG(info.st_mode) or stat.S_ISLNK(info.st_mode):
        refuse("unsafe-file", f"{label} must be regular and not a symlink: {path}")
    if info.st_size < 0 or info.st_size > max_bytes:
        refuse("input-too-large", f"{label} size {info.st_size} exceeds {max_bytes}")
    try:
        with path.open("rb") as stream:
            data = stream.read(max_bytes + 1)
    except OSError as exc:
        refuse("unreadable-file", f"{label}: {exc}")
    if len(data) > max_bytes:
        refuse("input-too-large", label)
    return data


def lstat_directory(path: Path, *, create: bool = False, mode: int = 0o700) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        if not create:
            refuse("missing-directory", str(path))
        path.mkdir(mode=mode)
        info = path.lstat()
    except OSError as exc:
        refuse("unsafe-directory", f"{path}: {exc}")
    if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
        refuse("unsafe-directory", str(path))
    if stat.S_IMODE(info.st_mode) != mode:
        refuse("unsafe-directory-mode", f"{path} must have mode {mode:04o}")


def check_private_evidence_root(*, create: bool) -> None:
    private = ROOT / "private"
    lstat_directory(private, mode=stat.S_IMODE(private.stat().st_mode))
    if stat.S_IMODE(private.stat().st_mode) & 0o022:
        refuse("unsafe-evidence-root", "private directory is group/world writable")
    lstat_directory(PHASE37_PRIVATE, create=create)
    lstat_directory(PHASE37_EVIDENCE, create=create)
    rel = PHASE37_EVIDENCE.relative_to(ROOT)
    rc, _out, _err, _elapsed = modules()[0].run_bounded(
        ["git", "-C", str(ROOT), "check-ignore", "-q", "--", str(rel)],
        timeout=10, check=False)
    if rc != 0:
        refuse("unsafe-evidence-root", "Phase 37 local evidence must be Git-ignored")


def new_run_directory() -> tuple[str, Path]:
    check_private_evidence_root(create=True)
    token = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:10]
    path = PHASE37_EVIDENCE / f"run-{token}"
    try:
        path.mkdir(mode=0o700)
    except OSError as exc:
        refuse("unsafe-evidence-root", f"cannot create fresh run directory: {exc}")
    lstat_directory(path)
    return token, path


def new_scratch(invocation: str) -> Path:
    parent = Path("/private/tmp")
    lstat_directory(parent, mode=stat.S_IMODE(parent.stat().st_mode))
    path = parent / f"gamebloke-phase37-{invocation}"
    try:
        path.mkdir(mode=0o700)
    except OSError as exc:
        refuse("scratch-create-failed", str(exc))
    lstat_directory(path)
    return path


def git_run(phase35: Any, *args: str, cwd: Path = ROOT,
            timeout: float = 60.0, check: bool = True) -> tuple[int, bytes, bytes, float]:
    return phase35.run_bounded(["git", *args], cwd=cwd, timeout=timeout,
                               output_limit=2_000_000, check=check)


def owner_fingerprint(phase35: Any) -> dict[str, Any]:
    root = Path(git_run(phase35, "rev-parse", "--show-toplevel")[1].decode().strip())
    if root.resolve() != ROOT.resolve():
        refuse("worktree-identity-mismatch", f"expected {ROOT}, found {root}")
    index_path = Path(git_run(phase35, "rev-parse", "--git-path", "index")[1].decode().strip())
    if not index_path.is_absolute():
        index_path = ROOT / index_path
    index_digest = sha_bytes(safe_regular(index_path, max_bytes=64_000_000, label="Git index"))
    path_args = ["--", *OWNER_FILES]
    _rc, staged, _err, _elapsed = git_run(
        phase35, "diff", "--cached", "--binary", "HEAD", *path_args, check=False)
    _rc, unstaged, _err, _elapsed = git_run(
        phase35, "diff", "--binary", *path_args, check=False)
    _rc, entries, _err, _elapsed = git_run(
        phase35, "ls-files", "--stage", "-z", "--", *OWNER_FILES, check=False)
    working: dict[str, str] = {}
    for rel in OWNER_FILES:
        path = ROOT / rel
        working[rel] = sha_bytes(safe_regular(path, max_bytes=64_000_000, label="owner-edited file"))
    return {
        "index_sha256": index_digest,
        "owner_index_entries_sha256": sha_bytes(entries),
        "owner_staged_diff_sha256": sha_bytes(staged),
        "owner_unstaged_diff_sha256": sha_bytes(unstaged),
        "owner_working_files": working,
    }


def verify_owner_fingerprint(before: dict[str, Any], phase35: Any) -> dict[str, Any]:
    after = owner_fingerprint(phase35)
    for field in ("owner_index_entries_sha256", "owner_staged_diff_sha256",
                  "owner_unstaged_diff_sha256", "owner_working_files"):
        if before.get(field) != after.get(field):
            refuse("owner-worktree-changed", f"pre-existing owner state changed: {field}")
    return after


def env_identity() -> dict[str, Any]:
    selected = {key: os.environ.get(key) for key in BUILD_ENV_KEYS}
    return {"keys": sorted(selected), "sha256": sha_bytes(canonical(selected))}


def mkdir_safe(root: Path, rel: PurePosixPath) -> Path:
    current = root
    for part in rel.parts[:-1]:
        if part in ("", ".", ".."):
            refuse("unsafe-source-path", str(rel))
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            current.mkdir(mode=0o700)
            info = current.lstat()
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            refuse("unsafe-source-path", str(current))
    return current / rel.name


def copy_supplements(source: Path, destination: Path,
                     rows: list[dict[str, Any]], phase35: Any) -> None:
    for row in rows:
        if not isinstance(row, dict) or row.get("kind") != "file":
            refuse("wrong-manifest-identity", "supplement rows must be regular files")
        rel = PurePosixPath(row.get("path", ""))
        if rel.is_absolute() or any(p in ("", ".", "..") for p in rel.parts):
            refuse("unsafe-source-path", str(rel))
        src = source.joinpath(*rel.parts)
        raw = safe_regular(src, max_bytes=MAX_FILE, label="receipt-listed supplement")
        if len(raw) != row.get("size") or sha_bytes(raw) != row.get("sha256"):
            refuse("wrong-manifest-identity", f"supplement digest/size differs: {rel}")
        if stat.S_IMODE(src.stat().st_mode) != row.get("mode"):
            refuse("wrong-manifest-identity", f"supplement mode differs: {rel}")
        dest = mkdir_safe(destination, rel)
        if dest.exists() or dest.is_symlink():
            if dest.is_symlink() or not dest.is_file():
                refuse("unsafe-source-path", str(dest))
        try:
            with dest.open("wb") as stream:
                stream.write(raw)
            os.chmod(dest, row["mode"])
        except OSError as exc:
            refuse("source-reconstruction-failed", f"{rel}: {exc}")


def clone_exact(source_repo: Path, dest: Path, head: str,
                phase35: Any, deadline: float) -> None:
    if dest.exists() or dest.is_symlink():
        refuse("stale-scratch", str(dest))
    rc, out, err, _elapsed = phase35.run_bounded(
        ["git", "clone", "--quiet", "--no-hardlinks", "--no-checkout", str(source_repo), str(dest)],
        timeout=min(90.0, max(0.1, deadline - time.monotonic())), output_limit=1_000_000,
        check=False, absolute_deadline=deadline)
    if rc != 0:
        refuse("source-reconstruction-failed", err.decode("utf-8", "replace")[-2000:])
    rc, out, err, _elapsed = phase35.run_bounded(
        ["git", "-C", str(dest), "checkout", "--quiet", "--detach", head],
        timeout=min(45.0, max(0.1, deadline - time.monotonic())), output_limit=1_000_000,
        check=False, absolute_deadline=deadline)
    if rc != 0:
        refuse("source-reconstruction-failed", err.decode("utf-8", "replace")[-2000:])
    got = phase35.git_output(dest, "rev-parse", "HEAD").strip()
    if got != head:
        refuse("source-identity-mismatch", f"detached snapshot HEAD {got} != receipt {head}")


def assert_manifest_tree(root: Path, rows: list[dict[str, Any]], head: str,
                         phase35: Any, phase36: Any, label: str) -> str:
    wrap_error(label, lambda: phase36.verify_manifest_tree(root, rows))
    files, digest, actual_head = wrap_error(
        label, lambda: phase35.current_source_manifest(root))
    if actual_head != head or files != rows:
        refuse("source-identity-mismatch", f"{label} exact file set or rows differ")
    return digest


def load_authorities(phase35: Any, phase36: Any) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    receipt, _loaded_phase35 = wrap_error(
        "Phase 35 receipt", lambda: phase36.validate_receipt(PHASE35_RECEIPT))
    profile = wrap_error("Phase 36 profile", lambda: phase36.strict_json(PHASE36_PROFILE, 4_000_000))
    candidate = wrap_error("Phase 36 candidate", lambda: phase36.strict_json(PHASE36_CANDIDATE, 4_000_000))
    for path, expected in (
        (PHASE36_PROFILE, candidate.get("profile_sha256")),
        (PHASE36_CANDIDATE, None),
    ):
        if path.is_symlink() or not path.is_file():
            refuse("unsafe-input-path", str(path))
        if expected is not None and phase35.sha_file(path, 4_000_000) != expected:
            refuse("wrong-profile-identity", "tracked Phase 36 profile digest changed")
    if candidate.get("schema") != "gamebloke.phase36-candidate/1" or candidate.get("status") != "passed":
        refuse("candidate-schema-mismatch", "tracked candidate is not a passed Phase 36 handoff")
    if Path(candidate.get("profile_path", "")) != Path(".planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change/36-PROFILE.json"):
        refuse("wrong-profile-identity", "candidate profile locator differs")
    if Path(candidate.get("receipt_path", "")) != Path("private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json"):
        refuse("wrong-receipt-identity", "candidate receipt locator differs")
    if candidate.get("receipt_sha256") != phase35.sha_file(PHASE35_RECEIPT):
        refuse("wrong-receipt-identity", "candidate receipt digest differs")
    if candidate.get("selected_mode") != "core" or candidate.get("throughput_comparison") != "deferred to Phase 37":
        refuse("wrong-mode", "candidate does not preserve the selected core/neutral scope")
    wrap_error("candidate mode binding", lambda: phase36.validate_candidate_mode(
        candidate, receipt, profile, PHASE35_RECEIPT, PHASE36_PROFILE))
    patch = safe_regular(PHASE36_PATCH, max_bytes=2_000_000, label="Phase 36 candidate patch")
    wrap_error("candidate patch binding", lambda: phase36.validate_patch_binding(
        candidate, PHASE36_PATCH, patch))
    return receipt, candidate, profile


def reconstruct_pair(scratch: Path, deadline: float, phase35: Any,
                     phase36: Any, receipt: dict[str, Any],
                     candidate: dict[str, Any]) -> dict[str, Any]:
    source = receipt["source"]
    head = source["head"]
    if head != candidate.get("source", {}).get("base_head") or \
            head != candidate.get("source", {}).get("candidate_head"):
        refuse("source-identity-mismatch", "Phase 35 and Phase 36 source heads differ")
    effective_rows = source["effective_files"]
    supplement_rows = source["supplement_files"]
    supplement_root = ROOT / "private/phase35-matched-release-baseline/evidence/source-supplement"
    if Path(source.get("supplement_root", "")) != supplement_root:
        refuse("wrong-manifest-identity", "source supplement path is outside the exact receipt locator")
    base = scratch / "baseline"
    cand = scratch / "candidate"
    clone_exact(ROOT, base, head, phase35, deadline)
    clone_exact(ROOT, cand, head, phase35, deadline)
    copy_supplements(supplement_root, base, supplement_rows, phase35)
    copy_supplements(supplement_root, cand, supplement_rows, phase35)
    baseline_digest = assert_manifest_tree(base, effective_rows, head, phase35, phase36, "baseline source")
    candidate_base_digest = assert_manifest_tree(cand, effective_rows, head, phase35, phase36, "candidate base source")
    if baseline_digest != source.get("effective_manifest_sha256") or candidate_base_digest != baseline_digest:
        refuse("source-fingerprint-mismatch", "reconstructed baseline rows differ from receipt")
    patch_bytes = safe_regular(PHASE36_PATCH, max_bytes=2_000_000, label="candidate patch")
    wrap_error("candidate patch binding", lambda: phase36.validate_patch_binding(
        candidate, PHASE36_PATCH, patch_bytes))
    patch_copy = scratch / "candidate.patch"
    patch_copy.write_bytes(patch_bytes)
    rc, _out, err, _elapsed = phase35.run_bounded(
        ["/usr/bin/patch", "-p1", "--batch", "--forward", "-i", str(patch_copy)],
        cwd=cand, timeout=min(20.0, max(0.1, deadline - time.monotonic())),
        output_limit=200_000, check=False, absolute_deadline=deadline)
    if rc != 0:
        refuse("patch-apply-failed", err.decode("utf-8", "replace")[-1500:])
    _base_rows, candidate_rows = wrap_error(
        "candidate source fingerprint", lambda: phase36.validate_candidate_source(
            candidate, receipt, base, cand))
    candidate_digest = sha_bytes(canonical(candidate_rows))
    rc, _out, err, _elapsed = phase35.run_bounded(
        ["/usr/bin/patch", "-p1", "--batch", "-R", "-i", str(patch_copy)],
        cwd=cand, timeout=min(20.0, max(0.1, deadline - time.monotonic())),
        output_limit=200_000, check=False, absolute_deadline=deadline)
    if rc != 0:
        refuse("patch-reverse-failed", err.decode("utf-8", "replace")[-1500:])
    reverse_digest = assert_manifest_tree(cand, effective_rows, head, phase35, phase36,
                                         "reverse-patched baseline")
    if reverse_digest != baseline_digest:
        refuse("patch-reverse-mismatch", "reverse patch did not restore exact baseline rows")
    rc, _out, err, _elapsed = phase35.run_bounded(
        ["/usr/bin/patch", "-p1", "--batch", "--forward", "-i", str(patch_copy)],
        cwd=cand, timeout=min(20.0, max(0.1, deadline - time.monotonic())),
        output_limit=200_000, check=False, absolute_deadline=deadline)
    if rc != 0:
        refuse("patch-reapply-failed", err.decode("utf-8", "replace")[-1500:])
    _base_rows, candidate_rows = wrap_error(
        "candidate source fingerprint", lambda: phase36.validate_candidate_source(
            candidate, receipt, base, cand))
    if sha_bytes(canonical(candidate_rows)) != candidate_digest:
        refuse("patch-reapply-mismatch", "candidate rows changed after reverse check")
    return {
        "baseline_source": str(base), "candidate_source": str(cand),
        "source_head": head,
        "baseline_rows_sha256": source["effective_manifest_sha256"],
        "candidate_rows_sha256": candidate["source"]["candidate_rows_sha256"],
        "patch_sha256": candidate["patch"]["sha256"],
        "changed_paths": candidate["source"]["changed_paths"],
        "reverse_check": "passed",
    }


def preflight_self_test(receipt: dict[str, Any], candidate: dict[str, Any],
                        profile: dict[str, Any], base: Path, cand: Path,
                        phase35: Any, phase36: Any) -> dict[str, str]:
    controls: dict[str, str] = {}
    def expect(code: str, label: str, action: Any) -> None:
        try:
            action()
        except Exception as exc:
            actual = getattr(exc, "code", "")
            if actual != code:
                refuse("preflight-self-test-failed", f"{label}: expected {code}, got {actual}: {exc}")
            controls[label] = "refused " + code
        else:
            refuse("preflight-self-test-failed", f"{label}: tampering was accepted")

    patch_bytes = safe_regular(PHASE36_PATCH, max_bytes=2_000_000, label="candidate patch")
    expect("patch-digest-mismatch", "changed patch bytes", lambda: phase36.validate_patch_binding(
        candidate, PHASE36_PATCH, patch_bytes + b"\n# phase37 mutation control\n"))
    wrong_mode = copy.deepcopy(candidate)
    wrong_mode["selected_mode"] = "retro-video-hash"
    expect("wrong-mode", "changed comparison mode", lambda: phase36.validate_candidate_mode(
        wrong_mode, receipt, profile, PHASE35_RECEIPT, PHASE36_PROFILE))
    stale = copy.deepcopy(candidate)
    stale["source"]["candidate_rows_sha256"] = "0" * 64
    expect("source-fingerprint-mismatch", "stale candidate rows", lambda: phase36.validate_candidate_source(
        stale, receipt, base, cand))
    stale_manifest = copy.deepcopy(receipt["source"]["effective_files"])
    stale_manifest[0] = dict(stale_manifest[0], sha256="0" * 64)
    expect("source-identity-mismatch", "changed manifest row", lambda: phase36.verify_manifest_tree(
        base, stale_manifest))
    return controls


def build_templates(receipt: dict[str, Any], candidate: dict[str, Any],
                    toolchain_root: Path) -> tuple[list[str], list[str], list[str], list[str]]:
    phase35_source = Path(receipt["source"]["root"])
    phase35_build = Path(receipt["build"]["path"])
    configure = receipt["phase36"].get("configure_argv")
    build = receipt["phase36"].get("build_argv")
    candidate_configure = candidate.get("build", {}).get("configure_command_argv")
    candidate_build = candidate.get("build", {}).get("build_command_argv")
    if not all(isinstance(x, list) and x and all(isinstance(y, str) for y in x)
               for x in (configure, build, candidate_configure, candidate_build)):
        refuse("wrong-build-identity", "receipt/candidate build argv is malformed")
    candidate_source = candidate.get("source", {}).get("candidate_build_source", "")
    if not isinstance(candidate_source, str) or not candidate_source.startswith("/private/tmp/gamebloke-phase36-"):
        refuse("wrong-build-identity", "candidate source locator is not the recorded Phase 36 scratch path")
    candidate_build_dir = str(Path(candidate_source) / "build/phase35-release")
    def norm_candidate(argv: list[str]) -> list[str]:
        normalized: list[str] = []
        for arg in argv:
            if candidate_build_dir in arg:
                arg = arg.replace(candidate_build_dir, str(phase35_build))
            if candidate_source in arg:
                arg = arg.replace(candidate_source, str(phase35_source))
            normalized.append(arg)
        return normalized
    normalized_candidate_configure = norm_candidate(candidate_configure)
    if normalized_candidate_configure != configure:
        refuse("wrong-build-identity", "candidate CMake recipe differs beyond source/build path substitutions")
    normalized_candidate_build = norm_candidate(candidate_build)
    if normalized_candidate_build != build:
        refuse("wrong-build-identity", "candidate build recipe differs beyond its recorded source/build prefixes")
    if not any(arg == str(toolchain_root) or arg == f"-DGBL_TOOLCHAIN_ROOT={toolchain_root}" for arg in configure):
        refuse("wrong-toolchain-identity", "receipt configure command does not select the verified pinned toolchain")
    build_types = [arg for arg in configure if arg.startswith("-DCMAKE_BUILD_TYPE=")]
    try:
        generator_index = configure.index("-G")
        generator = configure[generator_index + 1]
    except (ValueError, IndexError):
        generator = ""
    if build_types != ["-DCMAKE_BUILD_TYPE=Release"] or generator != "Ninja":
        refuse("wrong-build-identity", "the selected build is not the receipt-bound Release/Ninja recipe")

    def substitute(argv: list[str], source: Path) -> list[str]:
        build_dir = source / "build/phase35-release"
        result: list[str] = []
        for arg in argv:
            if arg == str(phase35_source):
                result.append(str(source))
            elif arg == str(phase35_build):
                result.append(str(build_dir))
            elif str(phase35_source) in arg:
                refuse("unexpected-build-substitution", arg)
            elif str(phase35_build) in arg:
                refuse("unexpected-build-substitution", arg)
            else:
                result.append(arg)
        if not any(x == str(source) for x in result) or not any(x == str(build_dir) for x in result):
            refuse("wrong-build-identity", "configure command lacks exact source/build paths")
        return result
    def substitute_build(argv: list[str], source: Path) -> list[str]:
        build_dir = source / "build/phase35-release"
        result = []
        for arg in argv:
            if arg == str(phase35_build):
                result.append(str(build_dir))
            elif str(phase35_source) in arg:
                refuse("unexpected-build-substitution", arg)
            elif str(phase35_build) in arg:
                refuse("unexpected-build-substitution", arg)
            else:
                result.append(arg)
        if not any(x == str(build_dir) for x in result):
            refuse("wrong-build-identity", "build command lacks exact build path")
        return result
    return (substitute(configure, Path("__BASE__")), substitute_build(build, Path("__BASE__")),
            normalized_candidate_configure, candidate_build)


def resolve_recipe(argv: list[str], source: Path) -> list[str]:
    result = []
    expected_source = Path("__BASE__")
    expected_build = expected_source / "build/phase35-release"
    actual_build = source / "build/phase35-release"
    for arg in argv:
        if arg == str(expected_source):
            result.append(str(source))
        elif arg == str(expected_build):
            result.append(str(actual_build))
        elif str(expected_source) in arg or str(expected_build) in arg:
            refuse("unexpected-build-substitution", arg)
        else:
            result.append(arg)
    return result


def build_environment() -> tuple[dict[str, str], dict[str, Any]]:
    env = dict(os.environ)
    return env, env_identity()


def persist_command_log(run_dir: Path, name: str, stdout: bytes, stderr: bytes) -> dict[str, Any]:
    stdout_path = run_dir / f"{name}.stdout"
    stderr_path = run_dir / f"{name}.stderr"
    for path, raw in ((stdout_path, stdout), (stderr_path, stderr)):
        if path.exists() or path.is_symlink():
            refuse("stale-output", str(path))
        with path.open("xb") as stream:
            stream.write(raw)
        os.chmod(path, 0o600)
    return {
        "stdout_path": stdout_path.name, "stdout_sha256": sha_bytes(stdout),
        "stdout_size": len(stdout), "stderr_path": stderr_path.name,
        "stderr_sha256": sha_bytes(stderr), "stderr_size": len(stderr),
    }


def normalized_commands(metadata: dict[str, Any], source: Path,
                        build: Path) -> dict[str, Any]:
    def path_text(value: str) -> str:
        result = value
        for prefix, token in sorted(((str(source), "<source>"),
                                     (str(build), "<build>")), key=lambda x: -len(x[0])):
            if prefix in result:
                result = result.replace(prefix, token)
        if str(source.parent) in result or str(build.parent) in result:
            refuse("unexpected-build-substitution", "unrecognized scratch prefix in build commands")
        return result
    comp: list[dict[str, Any]] = []
    for row in metadata["compile_commands"]:
        if not isinstance(row, dict) or set(row) - {"directory", "file", "output", "command"}:
            refuse("build-commands-malformed", "unexpected compile command fields")
        current = dict(row)
        for key, value in current.items():
            if not isinstance(value, str):
                refuse("build-commands-malformed", f"compile command {key} is not text")
            current[key] = path_text(value)
        if current.get("directory") != "<build>" or not current.get("file", "").startswith("<source>/"):
            refuse("wrong-build-identity", "compile command source/build path escaped expected roots")
        command = current.get("command", "")
        if any(flag in command for flag in (" -pg", " -finstrument", " -fprofile", " --coverage", " -fsanitize")):
            refuse("profiled-build", "comparison executable contains profiling/instrumentation flags")
        comp.append(current)
    target = [path_text(item) for item in metadata["effective_target_commands"]]
    if not target:
        refuse("build-commands-missing", "effective target command set is empty")
    return {"compile_commands": comp, "effective_target_commands": target}


def _commands_with_fingerprint_tokens(commands: list[str], source_head: str,
                                      label: str) -> tuple[list[list[str]], list[str], list[int]]:
    if not re.fullmatch(r"[0-9a-f]{40}", source_head):
        refuse("wrong-build-identity", f"{label} receipt source head is malformed")
    macro_re = re.compile(
        r'-DGBL_LIBRETRO_BUILD_VERSION="(0\.0\.0\+g([0-9a-f]{12})\.s([0-9a-f]{12}))"$')
    token_rows: list[list[str]] = []
    values: list[str] = []
    positions: list[int] = []
    for row_index, command in enumerate(commands):
        try:
            tokens = shlex.split(command)
        except ValueError as exc:
            refuse("build-commands-malformed", f"{label} command {row_index}: {exc}")
        found = [i for i, token in enumerate(tokens)
                 if token.startswith("-DGBL_LIBRETRO_BUILD_VERSION=")]
        if len(found) > 1:
            refuse("build-command-mismatch", f"{label} command {row_index} repeats the build fingerprint macro")
        if found:
            index = found[0]
            match = macro_re.fullmatch(tokens[index])
            if match is None:
                refuse("build-command-mismatch", f"{label} command {row_index} has a malformed build fingerprint macro")
            if match.group(2) != source_head[:12]:
                refuse("build-command-mismatch", f"{label} command {row_index} fingerprint names a different receipt source head")
            values.append(match.group(1))
            positions.append(row_index)
            tokens[index] = '-DGBL_LIBRETRO_BUILD_VERSION="<validated-source-build-fingerprint>"'
        token_rows.append(tokens)
    return token_rows, values, positions


def compare_build_command_sets(baseline: dict[str, Any], candidate: dict[str, Any],
                               source_head: str, *, require_macro_presence: bool = True) -> dict[str, Any]:
    """Allow only the Phase 36 validated source-build fingerprint value to differ."""
    evidence: dict[str, Any] = {"allowed_difference": "GBL_LIBRETRO_BUILD_VERSION fingerprint value",
                                "macro_presence_required": require_macro_presence,
                                "source_head_short": source_head[:12], "sets": {}}
    for field in ("compile_commands", "effective_target_commands"):
        left = baseline.get(field)
        right = candidate.get(field)
        if not isinstance(left, list) or not isinstance(right, list) or len(left) != len(right):
            refuse("build-command-mismatch", f"normalized {field} count differs")
        if field == "compile_commands":
            left_rows: list[str] = []
            right_rows: list[str] = []
            for index, (left_row, right_row) in enumerate(zip(left, right)):
                if not isinstance(left_row, dict) or not isinstance(right_row, dict):
                    refuse("build-commands-malformed", f"{field} row {index} is not an object")
                left_keys, right_keys = set(left_row), set(right_row)
                if left_keys != right_keys or left_keys - {"directory", "file", "output", "command"}:
                    refuse("build-command-mismatch", f"{field} row {index} fields differ")
                for key in left_keys - {"command"}:
                    if left_row[key] != right_row[key]:
                        refuse("build-command-mismatch", f"{field} row {index} {key} differs")
                left_rows.append(left_row.get("command", ""))
                right_rows.append(right_row.get("command", ""))
        else:
            left_rows, right_rows = left, right
        left_tokens, left_values, left_positions = _commands_with_fingerprint_tokens(
            left_rows, source_head, "baseline " + field)
        right_tokens, right_values, right_positions = _commands_with_fingerprint_tokens(
            right_rows, source_head, "candidate " + field)
        if (require_macro_presence and (not left_values or not right_values)) or \
                len(left_values) != len(right_values) or \
                left_positions != right_positions:
            refuse("build-command-mismatch", f"{field} fingerprint macro presence/count differs")
        if left_tokens != right_tokens:
            refuse("build-command-mismatch", f"{field} differs beyond the validated build fingerprint macro")
        evidence["sets"][field] = {
            "baseline_macro_values": left_values,
            "candidate_macro_values": right_values,
            "macro_occurrence_count": len(left_values),
            "macro_command_indices": left_positions,
            "remaining_tokens_match_exactly": True,
        }
    return evidence


def build_command_self_test(source_head: str) -> dict[str, str]:
    base = {"compile_commands": [{"directory": "<build>", "file": "<source>/unit.c",
                                  "output": "<build>/unit.o",
                                  "command": f'/usr/bin/cc -O3 -DGBL_LIBRETRO_BUILD_VERSION=\\"0.0.0+g{source_head[:12]}.s2b31580c997e\\" -c <source>/unit.c'}],
            "effective_target_commands": [f'/usr/bin/cc -O3 -DGBL_LIBRETRO_BUILD_VERSION=\\"0.0.0+g{source_head[:12]}.s2b31580c997e\\" -o <build>/unit']}
    cand = copy.deepcopy(base)
    cand["compile_commands"][0]["command"] = cand["compile_commands"][0]["command"].replace(
        "s2b31580c997e", "s95728f76a711")
    cand["effective_target_commands"][0] = cand["effective_target_commands"][0].replace(
        "s2b31580c997e", "s95728f76a711")
    evidence: dict[str, str] = {}
    compare_build_command_sets(base, cand, source_head)
    evidence["fingerprint-only substitution"] = "accepted"

    def expect(label: str, action: Any) -> None:
        try:
            action()
        except CompareError as exc:
            if exc.code != "build-command-mismatch":
                refuse("preflight-self-test-failed", f"{label}: unexpected refusal {exc.code}")
            evidence[label] = "refused build-command-mismatch"
        else:
            refuse("preflight-self-test-failed", f"{label}: tampering was accepted")

    malformed = copy.deepcopy(cand)
    malformed["compile_commands"][0]["command"] = malformed["compile_commands"][0]["command"].replace(
        "s95728f76a711", "s95728f76a71z")
    expect("malformed fingerprint", lambda: compare_build_command_sets(base, malformed, source_head))
    wrong_head = copy.deepcopy(cand)
    wrong_head["effective_target_commands"][0] = wrong_head["effective_target_commands"][0].replace(
        source_head[:12], "0" * 12)
    expect("wrong source head", lambda: compare_build_command_sets(base, wrong_head, source_head))
    missing = copy.deepcopy(cand)
    missing["compile_commands"][0]["command"] = missing["compile_commands"][0]["command"].replace(
        " -DGBL_LIBRETRO_BUILD_VERSION=\\\"0.0.0+g" + source_head[:12] + ".s95728f76a711\\\"", "")
    expect("missing macro", lambda: compare_build_command_sets(base, missing, source_head))
    other_flag = copy.deepcopy(cand)
    other_flag["effective_target_commands"][0] += " -fno-inline"
    expect("other flag change", lambda: compare_build_command_sets(base, other_flag, source_head))
    ci_base = {"compile_commands": [{"directory": "<build>", "file": "<source>/timer.c",
                                      "output": "<build>/timer.o",
                                      "command": "/usr/bin/cc -O3 -DNDEBUG -c <source>/timer.c"}],
               "effective_target_commands": ["/usr/bin/cc -O3 -DNDEBUG -o <build>/timer_test"]}
    ci_candidate = copy.deepcopy(ci_base)
    compare_build_command_sets(ci_base, ci_candidate, source_head,
                               require_macro_presence=False)
    evidence["CI commands without fingerprint"] = "accepted exact comparison"
    ci_candidate["effective_target_commands"][0] += " -fno-inline"
    expect("CI other flag change", lambda: compare_build_command_sets(
        ci_base, ci_candidate, source_head, require_macro_presence=False))
    return evidence


def configure_and_build(variant: str, source: Path, templates: tuple[list[str], list[str], list[str], list[str]],
                        run_dir: Path, env: dict[str, str], deadline: float,
                        phase35: Any, toolchain_root: Path) -> dict[str, Any]:
    source = source.resolve(strict=True)
    build = source / "build/phase35-release"
    configure_template, build_template = templates[0], templates[1]
    configure_argv = resolve_recipe(configure_template, source)
    build_argv = resolve_recipe(build_template, source)
    start_ns = time.monotonic_ns()
    rc, out, err, elapsed = phase35.run_bounded(
        configure_argv, cwd=source, timeout=min(300.0, max(0.1, deadline - time.monotonic())),
        output_limit=4_000_000, env=env, check=False, absolute_deadline=deadline)
    config_log = persist_command_log(run_dir, f"{variant}-configure", out, err)
    if rc != 0:
        refuse("configure-failed", f"{variant}: {err.decode('utf-8', 'replace')[-2000:]}")
    configure_ns = time.monotonic_ns() - start_ns
    start_ns = time.monotonic_ns()
    rc, out, err, elapsed_build = phase35.run_bounded(
        build_argv, cwd=source, timeout=min(600.0, max(0.1, deadline - time.monotonic())),
        output_limit=8_000_000, env=env, check=False, absolute_deadline=deadline)
    build_log = persist_command_log(run_dir, f"{variant}-build", out, err)
    if rc != 0:
        refuse("build-failed", f"{variant}: {err.decode('utf-8', 'replace')[-3000:]}")
    build_ns = time.monotonic_ns() - start_ns
    metadata = wrap_error("Release build metadata", lambda: phase35.build_metadata(source, build))
    toolchain = wrap_error("pinned fixture toolchain", lambda: phase35.toolchain_identity(source, toolchain_root))
    if metadata.get("build_type") != "Release" or metadata.get("generator") != "Ninja":
        refuse("wrong-build-identity", f"{variant} build is not Release/Ninja")
    if metadata.get("compiler") != {"path": "/usr/bin/cc", "version": phase35.command_version("/usr/bin/cc").splitlines()[0]}:
        refuse("wrong-build-identity", f"{variant} compiler identity differs from receipt")
    executable = Path(metadata["executable"]["path"])
    runner = build / "gamebloke-run"
    for exe in (executable, runner):
        if exe.is_symlink() or not exe.is_file() or not os.access(exe, os.X_OK):
            refuse("wrong-executable-identity", f"missing executable: {exe}")
    result = {
        "variant": variant, "source_root": str(source), "build_root": str(build),
        "configure_argv": configure_argv, "configure_status": 0,
        "configure_elapsed_ns": configure_ns, "configure_wall_ns": int(elapsed * 1e9),
        "configure_log": config_log, "build_argv": build_argv, "build_status": 0,
        "build_elapsed_ns": build_ns, "build_wall_ns": int(elapsed_build * 1e9),
        "build_log": build_log, "toolchain": toolchain, "metadata": metadata,
        "executable_sha256": metadata["executable"]["sha256"],
        "runner_path": str(runner), "runner_sha256": phase35.sha_file(runner),
        "normalized_commands": normalized_commands(metadata, source, build),
    }
    return result


def compare_builds(builds: list[dict[str, Any]], phase35: Any,
                   receipt: dict[str, Any]) -> dict[str, Any]:
    if len(builds) != 2:
        refuse("build-pair-incomplete", "baseline and candidate builds are required")
    left, right = builds
    for field in ("toolchain",):
        if left.get(field) != right.get(field):
            refuse("toolchain-mismatch", field)
    command_comparison = compare_build_command_sets(
        left["normalized_commands"], right["normalized_commands"], receipt["source"]["head"])
    for field in ("generator", "build_type", "architecture", "system", "cmake_version", "ninja_version", "compiler"):
        if left["metadata"].get(field) != right["metadata"].get(field):
            refuse("build-identity-mismatch", f"build metadata differs: {field}")
    if left["metadata"].get("build_type") != receipt["build"].get("build_type") or \
            left["metadata"].get("generator") != receipt["build"].get("generator") or \
            left["metadata"].get("compiler") != receipt["build"].get("compiler"):
        refuse("build-identity-mismatch", "build metadata differs from Phase 35 receipt")
    return command_comparison


def check_fixture(phase35: Any, receipt: dict[str, Any]) -> Path:
    fixture = receipt["fixture"]
    path = Path(fixture["image"]["path"])
    expected = ROOT / "private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin"
    if path != expected or path.is_symlink() or not path.is_file():
        refuse("wrong-admitted-fixture", "fixture path is not the receipt-pinned local homebrew image")
    if phase35.sha_file(path, 16_000_000) != FIXTURE_SHA256 or fixture["image"]["sha256"] != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", "retained source-built fixture digest differs")
    if fixture.get("id") != FIXTURE_ID or fixture.get("profile") != PROFILE:
        refuse("wrong-profile", "fixture/profile differs from the authorized agb v16 BIOS-none route")
    return path


def collect_one(variant: str, build: dict[str, Any], fixture: Path,
                sequence: int, phase35: Any, deadline: float) -> dict[str, Any]:
    exe = Path(build["metadata"]["executable"]["path"])
    before_exe = phase35.sha_file(exe)
    before_fixture = phase35.sha_file(fixture, 16_000_000)
    if before_exe != build["executable_sha256"] or before_fixture != FIXTURE_SHA256:
        refuse("launch-identity-mismatch", f"pre-launch identity changed for {variant}")
    launch_ns = time.monotonic_ns()
    record, argv, rc = phase35.invoke_driver(
        exe, fixture, "core", "neutral", untimed=False,
        timeout=min(MAX_DRIVER_SECONDS, max(0.1, deadline - time.monotonic())),
        absolute_deadline=deadline)
    complete_ns = time.monotonic_ns()
    after_exe = phase35.sha_file(exe)
    after_fixture = phase35.sha_file(fixture, 16_000_000)
    if after_exe != before_exe or after_fixture != before_fixture:
        refuse("launch-identity-mismatch", f"post-launch identity changed for {variant}")
    try:
        work = phase35.guest_work_or_refusal(record, mode="core", scenario="neutral", timed=True)
        video = phase35.valid_video(record)
        mode_output = phase35.validate_mode_output(record, "core")
    except Exception as exc:
        refuse("guest-or-output-invalid", f"{variant}: {exc}")
    if argv != [str(exe), "--rom", str(fixture), "--mode", "core", "--scenario", "neutral"]:
        refuse("wrong-launch-argv", f"{variant} run did not use the exact unprofiled neutral route")
    if record.get("fixture_sha256") != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", f"{variant} driver record fixture identity differs")
    elapsed_ns = record.get("window", {}).get("elapsed_ns")
    fps = MEASURED_FRAMES * 1_000_000_000 / elapsed_ns
    return {
        "sample_id": f"{variant}-{sequence:02d}", "variant": variant,
        "record_id": record.get("id"), "launch_order": sequence,
        "launch_start_mono_ns": launch_ns, "completion_mono_ns": complete_ns,
        "exit_status": rc, "argv": argv, "executable_sha256_before": before_exe,
        "executable_sha256_after": after_exe, "fixture_sha256_before": before_fixture,
        "fixture_sha256_after": after_fixture, "source_rows_sha256": build["source_rows_sha256"],
        "build_root": build["build_root"], "build_executable_sha256": build["executable_sha256"],
        "guest_work": work, "guest_work_raw": record.get("work"),
        "video": video, "audio": mode_output["audio"], "callbacks": mode_output["callbacks"],
        "raw_record": record, "elapsed_ns": elapsed_ns, "throughput_fps": fps,
    }


def sample_semantics(sample: dict[str, Any]) -> tuple[Any, Any]:
    record = sample["raw_record"]
    work = record.get("work")
    output = {"video": record.get("video"), "audio": record.get("audio"),
              "callbacks": record.get("callbacks")}
    return work, output


def verify_pair(samples: list[dict[str, Any]]) -> dict[str, Any]:
    if len(samples) != 2 or samples[0]["variant"] == samples[1]["variant"]:
        refuse("pair-incomplete", "one adjacent baseline/candidate pair is required")
    a, b = samples
    if not a.get("sample_id") or not b.get("sample_id") or \
            not a.get("record_id") or not b.get("record_id") or \
            a["sample_id"] == b["sample_id"] or a["record_id"] == b["record_id"]:
        refuse("reused-sample", "paired samples must have distinct nonempty sample and driver record identities")
    left, right = sample_semantics(a), sample_semantics(b)
    if left != right:
        refuse("guest-output-mismatch", "paired revisions differ in complete work/input or applicable output")
    gap_ns = b["launch_start_mono_ns"] - a["completion_mono_ns"]
    if gap_ns < 0 or gap_ns >= 10_000_000_000:
        refuse("pair-gap-invalid", f"adjacent launch gap {gap_ns}ns is not under 10s")
    return {"sample_ids": [a["sample_id"], b["sample_id"]],
            "order": [a["variant"], b["variant"]], "gap_ns": gap_ns,
            "guest_work_equal": True, "outputs_equal": True}


ADMITTED_ROUTE_NAMES = ("homebrew.rkanoid.gameplay",)
CI_EXPLICIT_TEST_NAMES = ("time.events.refusal", "dma.sound_refusal", "determinism.phase10")
CI_FIXTURE_SETUP_NAMES = ("time.events.order", "time.events.boundary", "time.events.refusal",
                          "timer0.model.boundary", "phase7.selection.control")
CI_EFFECTIVE_TEST_NAMES = tuple(sorted(set(CI_EXPLICIT_TEST_NAMES) | set(CI_FIXTURE_SETUP_NAMES)))
CI_TEST_TARGETS = ("timer_test", "dma_test", "determinism_test")
CTEST_RESULT_MASKING_PROPERTIES = frozenset({
    "WILL_FAIL", "PASS_REGULAR_EXPRESSION", "SKIP_REGULAR_EXPRESSION",
    "SKIP_RETURN_CODE",
})


def verify_ci_test_preview(raw: bytes) -> list[str]:
    """Validate the full CTest inventory and properties of every selected test."""
    try:
        document = json.loads(raw, parse_constant=lambda item: (_ for _ in ()).throw(
            ValueError(f"invalid constant {item}")))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        refuse("ci-test-selection-failed", f"CTest selection preview malformed: {exc}")
    tests = document.get("tests") if isinstance(document, dict) else None
    if not isinstance(tests, list):
        refuse("ci-test-selection-failed", "CTest selection preview tests must be an array")

    displayed_names: list[str] = []
    selected_counts = {name: 0 for name in CI_EFFECTIVE_TEST_NAMES}
    for test in tests:
        if not isinstance(test, dict) or not isinstance(test.get("name"), str) or \
                not test["name"]:
            refuse("ci-test-selection-failed", "CTest selection preview contains a malformed test row")
        name = test["name"]
        displayed_names.append(name)
        if name not in selected_counts:
            continue
        selected_counts[name] += 1
        properties = test.get("properties")
        if not isinstance(properties, list):
            refuse("ci-test-selection-failed", f"{name} CTest properties must be an array")
        seen_properties: set[str] = set()
        for prop in properties:
            if not isinstance(prop, dict) or not isinstance(prop.get("name"), str) or \
                    not prop["name"] or "value" not in prop:
                refuse("ci-test-selection-failed", f"{name} has a malformed CTest property")
            prop_name = prop["name"]
            if prop_name in seen_properties:
                refuse("ci-test-selection-failed", f"{name} has duplicate CTest property {prop_name}")
            seen_properties.add(prop_name)
            if prop_name in CTEST_RESULT_MASKING_PROPERTIES:
                refuse("ci-test-result-masking-property", f"{name}: {prop_name}")

    if len(displayed_names) != len(set(displayed_names)):
        refuse("ci-test-selection-mismatch", "CTest selection preview contains duplicate test names")
    missing = sorted(name for name, count in selected_counts.items() if count != 1)
    if missing:
        refuse("ci-test-selection-mismatch",
               f"CTest selection preview omits required names: {missing}")
    return displayed_names


def route_test_preview_argv(build_root: Path) -> list[str]:
    pattern = "^(" + "|".join(re.escape(name) for name in ADMITTED_ROUTE_NAMES) + ")$"
    return ["ctest", "--test-dir", str(build_root), "--show-only=json-v1",
            "-R", pattern]


def verify_route_test_preview(raw: bytes) -> dict[str, Any]:
    """Validate an exact route preview and all properties on its selected test."""
    try:
        document = json.loads(raw, parse_constant=lambda item: (_ for _ in ()).throw(
            ValueError(f"invalid constant {item}")))
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        refuse("route-selection-invalid", f"CTest route preview malformed: {exc}")
    tests = document.get("tests") if isinstance(document, dict) else None
    if not isinstance(tests, list):
        refuse("route-selection-invalid", "CTest route preview tests must be an array")
    if len(tests) != len(ADMITTED_ROUTE_NAMES):
        refuse("route-selection-mismatch", f"expected exactly {len(ADMITTED_ROUTE_NAMES)} route tests")
    rows: list[dict[str, Any]] = []
    for test in tests:
        if not isinstance(test, dict) or not isinstance(test.get("name"), str) or \
                not test["name"]:
            refuse("route-selection-invalid", "CTest route preview contains a malformed test row")
        rows.append(test)
    names = [row["name"] for row in rows]
    if names != list(ADMITTED_ROUTE_NAMES):
        refuse("route-selection-mismatch", f"CTest route preview selected unexpected tests: {names}")

    properties = rows[0].get("properties")
    if not isinstance(properties, list):
        refuse("route-selection-invalid", f"{names[0]} CTest properties must be an array")
    seen: set[str] = set()
    property_values: dict[str, Any] = {}
    for prop in properties:
        if not isinstance(prop, dict) or not isinstance(prop.get("name"), str) or \
                not prop["name"] or "value" not in prop:
            refuse("route-selection-invalid", f"{names[0]} has a malformed CTest property")
        prop_name = prop["name"]
        if prop_name in seen:
            refuse("route-selection-invalid", f"{names[0]} has duplicate CTest property {prop_name}")
        seen.add(prop_name)
        if prop_name in CTEST_RESULT_MASKING_PROPERTIES:
            refuse("ctest-result-masking-property", f"{names[0]}: {prop_name}")
        property_values[prop_name] = prop["value"]
    return {"selected_tests": names, "registered_count": len(tests),
            "properties": property_values}


def validate_route_selection_preview(selection: Any, stdout: bytes, stderr: bytes,
                                     build_root: Path, variant: str) -> dict[str, Any]:
    """Revalidate retained route preview bytes, command identity, and hashes."""
    if not isinstance(selection, dict):
        refuse("route-selection-invalid", f"{variant} route selection record is missing")
    logs = selection.get("logs")
    if not isinstance(logs, dict) or \
            logs.get("stdout_path") != f"{variant}-route-selection.stdout" or \
            logs.get("stderr_path") != f"{variant}-route-selection.stderr" or \
            logs.get("stdout_sha256") != sha_bytes(stdout) or \
            logs.get("stdout_size") != len(stdout) or \
            logs.get("stderr_sha256") != sha_bytes(stderr) or \
            logs.get("stderr_size") != len(stderr) or \
            selection.get("argv") != route_test_preview_argv(build_root) or \
            selection.get("exit_status") != 0:
        refuse("route-identity-mismatch", f"{variant} retained CTest route preview identity differs")
    preview = verify_route_test_preview(stdout)
    if selection.get("selected_tests") != preview["selected_tests"] or \
            selection.get("registered_count") != preview["registered_count"]:
        refuse("route-selection-mismatch", f"{variant} retained CTest route preview summary differs")
    return preview
EXPECTED_VARIANT_ORDER = ("baseline", "candidate", "candidate", "baseline",
                          "baseline", "candidate", "candidate", "baseline",
                          "baseline", "candidate", "candidate", "baseline")


def ci_test_configure_argv(source: Path, build: Path, compiler: str) -> list[str]:
    return ["cmake", "-S", str(source), "-B", str(build), "-G", "Ninja",
            "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_COMPILE_WARNING_AS_ERROR=ON",
            "-DGBL_LANE=ci", "-DGBL_DIAGNOSTIC_STAGE=admitted",
            "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", "-DCMAKE_C_COMPILER=" + compiler]


def ci_test_build_argv(build: Path) -> list[str]:
    # Full lane build: the selected tests' CTest fixture closure needs every test binary
    # (bus_test, policy gates), so a focused --target build leaves the closure failing.
    return ["cmake", "--build", str(build)]


def ci_test_selection_pattern() -> str:
    return "^(" + "|".join(re.escape(name) for name in CI_EXPLICIT_TEST_NAMES) + ")$"


def write_ci_selector_file(run_dir: Path) -> dict[str, Any]:
    path = run_dir / "ci-explicit-tests.txt"
    raw = ("\n".join(CI_EXPLICIT_TEST_NAMES) + "\n").encode("utf-8")
    if path.exists() or path.is_symlink():
        refuse("stale-output", f"CI selector file already exists: {path}")
    try:
        with path.open("xb") as stream:
            stream.write(raw)
        os.chmod(path, 0o600)
    except OSError as exc:
        refuse("ci-test-selector-failed", f"cannot write exact CI selector file: {exc}")
    return {"path": path.name, "sha256": sha_bytes(raw),
            "explicit_tests": list(CI_EXPLICIT_TEST_NAMES)}


def ci_test_preview_argv(build: Path, selector: Path) -> list[str]:
    return ["ctest", "--test-dir", str(build), "--tests-from-file", str(selector),
            "--show-only=json-v1"]


def ci_test_execution_argv(build: Path, selector: Path, junit: Path) -> list[str]:
    return ["ctest", "--test-dir", str(build), "--tests-from-file", str(selector),
            "--output-on-failure", "--verbose", "--output-junit", str(junit)]


def checked_command_version(phase35: Any, argv: list[str], label: str,
                            deadline: float) -> str:
    rc, stdout, stderr, _elapsed = phase35.run_bounded(
        argv, timeout=min(10.0, max(0.1, deadline - time.monotonic())),
        output_limit=100_000, check=False, absolute_deadline=deadline)
    if rc != 0:
        refuse("ci-test-build-identity", f"{label} version probe exit={rc}: "
               f"{stderr.decode('utf-8', 'replace')[-1000:]}")
    lines = stdout.decode("utf-8", "replace").splitlines()
    if not lines or not lines[0].strip():
        refuse("ci-test-build-identity", f"{label} version probe produced no version")
    return lines[0].strip()


def validate_sample_population(samples: list[dict[str, Any]], builds: list[dict[str, Any]],
                               source: dict[str, Any], receipt: dict[str, Any],
                               phase35: Any) -> list[dict[str, Any]]:
    if len(samples) != 12 or len(builds) != 2:
        refuse("missing-samples", "comparison requires exactly twelve timed records and two builds")
    build_by_variant = {build.get("variant"): build for build in builds}
    if set(build_by_variant) != {"baseline", "candidate"}:
        refuse("build-pair-incomplete", "baseline/candidate build identities are required")
    baseline_record = next((row["record"] for row in receipt.get("samples", [])
                            if row.get("mode") == "core" and row.get("scenario") == "neutral"), None)
    if not isinstance(baseline_record, dict):
        refuse("wrong-receipt-identity", "Phase 35 core/neutral semantic record is missing")
    expected_guest = phase35.sample_guest_identity(baseline_record)
    expected_output = phase35.output_identity(baseline_record)
    ids: set[str] = set()
    record_ids: set[str] = set()
    previous_completion = 0
    pairs: list[dict[str, Any]] = []
    for index, sample in enumerate(samples):
        variant = EXPECTED_VARIANT_ORDER[index]
        if sample.get("variant") != variant or sample.get("launch_order") != index + 1:
            refuse("pair-order-invalid", f"sample {index + 1} must be {variant} in the fixed balanced schedule")
        sample_id, record_id = sample.get("sample_id"), sample.get("record_id")
        if not isinstance(sample_id, str) or not sample_id or sample_id in ids or \
                not isinstance(record_id, str) or not record_id or record_id in record_ids:
            refuse("reused-sample", f"sample {index + 1} reuses or omits an identity")
        if sample_id != f"{variant}-{index + 1:02d}":
            refuse("reused-sample", f"sample {index + 1} identifier is not bound to its ordered invocation slot")
        ids.add(sample_id)
        record_ids.add(record_id)
        start, complete = sample.get("launch_start_mono_ns"), sample.get("completion_mono_ns")
        if not isinstance(start, int) or not isinstance(complete, int) or start <= 0 or complete <= start:
            refuse("invalid-timing", f"sample {sample_id} has an invalid host launch interval")
        if start < previous_completion:
            refuse("pair-order-invalid", f"sample {sample_id} overlaps its predecessor")
        previous_completion = complete
        build = build_by_variant[variant]
        exe = build.get("metadata", {}).get("executable", {}).get("path")
        expected_argv = [exe, "--rom", str(receipt["fixture"]["image"]["path"]),
                         "--mode", "core", "--scenario", "neutral"]
        if sample.get("argv") != expected_argv or sample.get("exit_status") != 0:
            refuse("wrong-launch-argv", f"sample {sample_id} did not use the exact fresh unprofiled route")
        if sample.get("source_rows_sha256") != source.get(variant + "_rows_sha256") or \
                sample.get("build_executable_sha256") != build.get("executable_sha256") or \
                sample.get("build_root") != build.get("build_root"):
            refuse("wrong-build-identity", f"sample {sample_id} is not bound to its selected build")
        for field, expected in (("executable_sha256_before", build.get("executable_sha256")),
                                ("executable_sha256_after", build.get("executable_sha256")),
                                ("fixture_sha256_before", FIXTURE_SHA256),
                                ("fixture_sha256_after", FIXTURE_SHA256)):
            if sample.get(field) != expected:
                refuse("launch-identity-mismatch", f"sample {sample_id} {field} differs")
        record = sample.get("raw_record")
        if not isinstance(record, dict) or record.get("id") != record_id:
            refuse("reused-sample", f"sample {sample_id} does not bind its raw driver record")
        try:
            work = phase35.guest_work_or_refusal(record, mode="core", scenario="neutral", timed=True)
            video = phase35.valid_video(record)
            mode_output = phase35.validate_mode_output(record, "core")
        except Exception as exc:
            refuse("guest-or-output-invalid", f"{sample_id}: {exc}")
        if sample.get("guest_work") != work or sample.get("guest_work_raw") != record.get("work") or \
                sample.get("video") != video or sample.get("audio") != mode_output["audio"] or \
                sample.get("callbacks") != mode_output["callbacks"]:
            refuse("work-record-mismatch", f"sample {sample_id} stored validation differs from raw work/output")
        if phase35.sample_guest_identity(record) != expected_guest or \
                phase35.output_identity(record) != expected_output:
            refuse("guest-output-mismatch", f"sample {sample_id} differs from Phase 35 semantics")
        window = record.get("window", {})
        elapsed = window.get("elapsed_ns")
        if not isinstance(elapsed, int) or elapsed <= 0 or \
                window.get("end_ns", 0) - window.get("start_ns", 0) != elapsed or \
                sample.get("elapsed_ns") != elapsed:
            refuse("invalid-timing", f"sample {sample_id} has an invalid guest timing interval")
        expected_fps = MEASURED_FRAMES * 1_000_000_000 / elapsed
        if not isinstance(sample.get("throughput_fps"), (int, float)) or \
                not math.isclose(sample["throughput_fps"], expected_fps, rel_tol=1e-12, abs_tol=1e-12):
            refuse("invalid-timing", f"sample {sample_id} throughput does not match accepted work/window")
    for pair_index in range(6):
        pair_samples = samples[pair_index * 2:pair_index * 2 + 2]
        pair = verify_pair(pair_samples)
        expected_order = ["baseline", "candidate"] if pair_index % 2 == 0 else ["candidate", "baseline"]
        if pair["order"] != expected_order:
            refuse("pair-order-invalid", f"pair {pair_index + 1} order differs")
        pairs.append(pair)
    return pairs


def collect_replays(build: dict[str, Any], fixture: Path, variant: str,
                    phase35: Any, receipt: dict[str, Any], deadline: float,
                    used_ids: set[str]) -> list[dict[str, Any]]:
    exe = Path(build["metadata"]["executable"]["path"])
    expected = next(row["record"] for row in receipt["samples"]
                    if row.get("mode") == "core" and row.get("scenario") == "neutral")
    expected_guest = phase35.sample_guest_identity(expected)
    expected_output = phase35.output_identity(expected)
    result: list[dict[str, Any]] = []
    for replay_number in (1, 2):
        if time.monotonic() >= deadline:
            refuse("comparison-deadline", "deadline reached during untimed replay")
        record, argv, rc = phase35.invoke_driver(
            exe, fixture, "core", "neutral", untimed=True,
            timeout=min(MAX_DRIVER_SECONDS, max(0.1, deadline - time.monotonic())),
            absolute_deadline=deadline)
        replay_id = record.get("id")
        if rc != 0 or not isinstance(replay_id, str) or not replay_id or replay_id in used_ids:
            refuse("reused-sample", f"{variant} replay identity is missing or reused")
        used_ids.add(replay_id)
        try:
            work = phase35.guest_work_or_refusal(record, mode="core", scenario="neutral", timed=False)
            video = phase35.valid_video(record)
            output = phase35.validate_mode_output(record, "core")
        except Exception as exc:
            refuse("replay-mismatch", f"{variant} neutral replay: {exc}")
        if phase35.sample_guest_identity(record) != expected_guest or \
                phase35.output_identity(record) != expected_output:
            refuse("replay-mismatch", f"{variant} replay differs from Phase 35 semantics")
        result.append({"variant": variant, "replay_number": replay_number,
                       "id": replay_id, "exit_status": rc, "argv": argv,
                       "work_validated": work, "video_validated": video,
                       "audio": output["audio"], "callbacks": output["callbacks"],
                       "raw_record": record})
    return result


def collect_route(build: dict[str, Any], variant: str, phase35: Any,
                  run_dir: Path, deadline: float) -> dict[str, Any]:
    build_root = Path(build["build_root"])
    junit = run_dir / f"{variant}-ctest.xml"
    collection_source = build_root / "phase35-armed/collection.json"
    if junit.exists() or junit.is_symlink() or collection_source.exists() or collection_source.is_symlink():
        refuse("stale-output", f"{variant} route outputs already exist")
    pattern = "^(" + "|".join(re.escape(name) for name in ADMITTED_ROUTE_NAMES) + ")$"
    selection_argv = route_test_preview_argv(build_root)
    selection_rc, selection_out, selection_err, _selection_elapsed = phase35.run_bounded(
        selection_argv, timeout=min(30.0, max(0.1, deadline - time.monotonic())),
        output_limit=1_000_000, check=False, absolute_deadline=deadline)
    selection_logs = persist_command_log(
        run_dir, f"{variant}-route-selection", selection_out, selection_err)
    if selection_rc != 0:
        refuse("route-selection-invalid", f"{variant} exact CTest route preview failed")
    selected_preview = verify_route_test_preview(selection_out)
    selection_preview = {
        "argv": selection_argv, "exit_status": selection_rc,
        "selected_tests": selected_preview["selected_tests"],
        "registered_count": selected_preview["registered_count"],
        "logs": selection_logs,
    }
    validate_route_selection_preview(selection_preview, selection_out, selection_err,
                                     build_root, variant)

    argv = ["ctest", "--test-dir", str(build_root), "-R", pattern,
            "--output-on-failure", "--verbose", "--output-junit", str(junit)]
    rc, out, err, elapsed = phase35.run_bounded(
        argv, timeout=min(240.0, max(0.1, deadline - time.monotonic())),
        output_limit=6_000_000, check=False, absolute_deadline=deadline)
    logs = persist_command_log(run_dir, f"{variant}-ctest", out, err)
    if rc != 0:
        refuse("ctest-route-failed", f"{variant} selected route exit={rc}")
    junit_raw = safe_regular(junit, max_bytes=1_000_000, label=f"{variant} CTest JUnit")
    try:
        root = ET.fromstring(junit_raw)
    except ET.ParseError as exc:
        refuse("junit-malformed", f"{variant}: {exc}")
    cases = list(root.iter("testcase"))
    names = [case.attrib.get("name") for case in cases]
    if len(names) != len(ADMITTED_ROUTE_NAMES) or set(names) != set(ADMITTED_ROUTE_NAMES):
        refuse("ctest-selection-mismatch", f"{variant} selected test names differ: {names}")
    if any(case.find(tag) is not None for case in cases for tag in ("failure", "error", "skipped")):
        refuse("ctest-route-failed", f"{variant} required route failed or skipped")
    expected_summary = ("homebrew-rkanoid: replay_equal=true" in out.decode("utf-8", "replace") and
                        "homebrew-rkanoid: changed_input_differs=true" in out.decode("utf-8", "replace") and
                        "short-work=invalid-guest-work" in out.decode("utf-8", "replace"))
    route_text = out.decode("utf-8", "replace")
    frame_hashes: dict[str, str] = {}
    for scenario in ("right", "right-repeat", "no-right"):
        match = re.search(rf"homebrew-rkanoid: scenario={re.escape(scenario)} semantic=\S+ frame=\S+ emitted=true byte_length=76800 sha256=([0-9a-f]{{64}})", route_text)
        if match is None:
            refuse("ctest-route-evidence-missing", f"{variant} {scenario} frame witness missing")
        frame_hashes[scenario] = match.group(1)
    if not expected_summary or frame_hashes["right"] != frame_hashes["right-repeat"] or \
            frame_hashes["right"] == frame_hashes["no-right"]:
        refuse("ctest-route-evidence-mismatch", f"{variant} route replay/input witness differs")
    collection_raw = safe_regular(collection_source, max_bytes=8_000_000,
                                  label=f"{variant} route collection")
    try:
        collection = json.loads(collection_raw)
    except json.JSONDecodeError as exc:
        refuse("collection-malformed", f"{variant}: {exc}")
    phase35.check_collection(collection, require_matrix=False)
    retained_name = f"{variant}-homebrew-collection.json"
    retained_path = run_dir / retained_name
    retained_sha = write_atomic_json(retained_path, collection)
    return {"variant": variant, "status": "passed", "selected_tests": list(ADMITTED_ROUTE_NAMES),
            "selection_preview": selection_preview,
            "argv": argv, "exit_status": rc, "elapsed_ns": int(elapsed * 1e9),
            "junit_path": junit.name, "junit_sha256": sha_bytes(junit_raw),
            "ctest_logs": logs, "route_collection_path": retained_name,
            "route_collection_sha256": retained_sha, "frame_witness_sha256": frame_hashes,
            "checks": {"replay_equal": True, "changed_input_differs": True,
                       "short_work_refused": True}}


def collect_ci_test_build(benchmark_build: dict[str, Any], variant: str,
                          source_identity: dict[str, Any], receipt: dict[str, Any],
                          candidate: dict[str, Any], toolchain_root: Path,
                          run_dir: Path, env: dict[str, str], environment_id: dict[str, Any],
                          phase35: Any, phase36: Any, deadline: float,
                          selector_record: dict[str, Any], *,
                          preview_only: bool = False) -> dict[str, Any]:
    source = Path(source_identity[variant + "_source"]).resolve(strict=True)
    build_root = source / "build/phase37-ci-tests"
    if build_root.exists() or build_root.is_symlink():
        refuse("stale-scratch", f"{variant} CI test build already exists")
    compiler = receipt["build"]["compiler"]["path"]
    configure_argv = ["cmake", "-S", str(source), "-B", str(build_root), "-G", "Ninja",
                      "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_COMPILE_WARNING_AS_ERROR=ON",
                      "-DGBL_LANE=ci", "-DGBL_DIAGNOSTIC_STAGE=admitted",
                      "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON",
                      "-DCMAKE_C_COMPILER=" + compiler]
    configure_start = time.monotonic_ns()
    rc, out, err, configure_elapsed = phase35.run_bounded(
        configure_argv, cwd=source,
        timeout=min(240.0, max(0.1, deadline - time.monotonic())),
        output_limit=5_000_000, env=env, check=False, absolute_deadline=deadline)
    configure_log = persist_command_log(run_dir, f"{variant}-ci-configure", out, err)
    if rc != 0:
        refuse("ci-test-configure-failed", f"{variant} CI test configure exit={rc}")
    configure_ns = time.monotonic_ns() - configure_start

    cache_path = build_root / "CMakeCache.txt"
    cache_text = safe_regular(cache_path, max_bytes=2_000_000,
                              label=f"{variant} CI CMake cache").decode("utf-8", "strict")
    cache_fields: dict[str, str] = {}
    for key in ("CMAKE_C_COMPILER", "CMAKE_BUILD_TYPE", "CMAKE_C_FLAGS",
                "CMAKE_C_FLAGS_RELEASE", "CMAKE_COMPILE_WARNING_AS_ERROR",
                "CMAKE_EXPORT_COMPILE_COMMANDS", "GBL_LANE", "GBL_DIAGNOSTIC_STAGE"):
        match = re.search(rf"^{re.escape(key)}:[^=]+=([^\n]*)$", cache_text, re.M)
        if match is None:
            refuse("ci-test-build-identity", f"{variant} cache missing {key}")
        cache_fields[key] = match.group(1)
    if cache_fields != {
            "CMAKE_C_COMPILER": compiler,
            "CMAKE_BUILD_TYPE": "Release",
            "CMAKE_C_FLAGS": "",
            "CMAKE_C_FLAGS_RELEASE": "-O3 -DNDEBUG",
            "CMAKE_COMPILE_WARNING_AS_ERROR": "ON",
            "CMAKE_EXPORT_COMPILE_COMMANDS": "ON",
            "GBL_LANE": "ci",
            "GBL_DIAGNOSTIC_STAGE": "admitted"}:
        refuse("ci-test-build-identity", f"{variant} cache differs from pinned CI Release profile: {cache_fields}")

    build_argv = ci_test_build_argv(build_root)
    build_start = time.monotonic_ns()
    rc, out, err, build_elapsed = phase35.run_bounded(
        build_argv, cwd=source,
        timeout=min(480.0, max(0.1, deadline - time.monotonic())),
        output_limit=8_000_000, env=env, check=False, absolute_deadline=deadline)
    build_log = persist_command_log(run_dir, f"{variant}-ci-build", out, err)
    if rc != 0:
        refuse("ci-test-build-failed", f"{variant} full CI lane build exit={rc}")
    build_ns = time.monotonic_ns() - build_start

    compiler_version = checked_command_version(phase35, [compiler, "--version"],
                                               "compiler", deadline)
    if {"path": compiler, "version": compiler_version} != receipt["build"]["compiler"]:
        refuse("ci-test-build-identity", f"{variant} host compiler differs from the receipt")
    cmake_version = checked_command_version(phase35, ["cmake", "--version"], "CMake", deadline)
    ninja_version = checked_command_version(phase35, ["ninja", "--version"], "Ninja", deadline)
    if cmake_version != receipt["build"]["cmake_version"] or \
            ninja_version != receipt["build"]["ninja_version"]:
        refuse("ci-test-build-identity", f"{variant} CMake/Ninja identity differs from the receipt")

    for target in CI_TEST_TARGETS:
        executable = build_root / target
        if executable.is_symlink() or not executable.is_file() or not os.access(executable, os.X_OK):
            refuse("ci-test-build-identity", f"{variant} test target is missing: {target}")
    compile_path = build_root / "compile_commands.json"
    compile_raw = safe_regular(compile_path, max_bytes=16_000_000,
                               label=f"{variant} CI compile commands")
    try:
        compile_commands = json.loads(compile_raw)
    except json.JSONDecodeError as exc:
        refuse("ci-test-build-identity", f"{variant} compile commands malformed: {exc}")
    if not isinstance(compile_commands, list) or not compile_commands:
        refuse("ci-test-build-identity", f"{variant} CI compile command set is empty")
    rc, target_out, target_err, _elapsed = phase35.run_bounded(
        ["ninja", "-C", str(build_root), "-t", "commands", *CI_TEST_TARGETS],
        timeout=30, output_limit=4_000_000, check=False, absolute_deadline=deadline)
    if rc != 0 or target_err:
        refuse("ci-test-build-identity", f"{variant} CI target commands unavailable")
    target_commands = [line for line in target_out.decode("utf-8", "strict").splitlines() if line.strip()]
    command_metadata = {"compile_commands": compile_commands,
                        "effective_target_commands": target_commands}
    normalized = normalized_commands(command_metadata, source, build_root)
    command_digest = sha_bytes(canonical(normalized))
    for command in target_commands:
        if any(flag in command for flag in (" -pg", " -finstrument", " -fprofile", " --coverage", " -fsanitize")):
            refuse("ci-test-profiled-build", f"{variant} focused test build has a profiling flag")

    rows_after, source_rows_sha256, source_head_after = phase35.current_source_manifest(source)
    if source_head_after != source_identity["source_head"] or \
            source_rows_sha256 != source_identity[variant + "_rows_sha256"]:
        refuse("source-identity-mismatch", f"{variant} CI test source rows differ")
    wrap_error(variant + " CI test source tree",
               lambda: phase36.verify_manifest_tree(source, rows_after))
    selector_path = run_dir / selector_record.get("path", "")
    selector_raw = safe_regular(selector_path, max_bytes=10_000,
                                label="exact CI test selector")
    expected_selector = ("\n".join(CI_EXPLICIT_TEST_NAMES) + "\n").encode("utf-8")
    if selector_path.parent != run_dir or sha_bytes(selector_raw) != selector_record.get("sha256") or \
            selector_raw != expected_selector or selector_record.get("explicit_tests") != list(CI_EXPLICIT_TEST_NAMES):
        refuse("ci-test-selector-failed", "test selector file differs from the exact three explicit names")

    selection_argv = ci_test_preview_argv(build_root, selector_path)
    rc, selection_out, selection_err, _elapsed = phase35.run_bounded(
        selection_argv, timeout=30, output_limit=2_000_000,
        check=False, absolute_deadline=deadline)
    selection_logs = persist_command_log(run_dir, f"{variant}-ci-selection", selection_out, selection_err)
    if rc != 0:
        refuse("ci-test-selection-failed", f"{variant} exact CTest selection preview failed")
    displayed_names = verify_ci_test_preview(selection_out)
    if len(displayed_names) != len(set(displayed_names)) or \
            not set(CI_EFFECTIVE_TEST_NAMES).issubset(displayed_names):
        refuse("ci-test-selection-mismatch", f"{variant} registry inventory omits required names: {displayed_names}")

    selection_record = {"explicit_tests": list(CI_EXPLICIT_TEST_NAMES),
                        "fixture_setup_tests": list(CI_FIXTURE_SETUP_NAMES),
                        "selector_file": selector_record["path"],
                        "selector_file_sha256": selector_record["sha256"],
                        "preview_kind": "full-registry-inventory",
                        "preview_names": displayed_names,
                        "preview_unrelated_registry_names": sorted(
                            set(displayed_names) - set(CI_EFFECTIVE_TEST_NAMES)),
                        "argv": selection_argv, "logs": selection_logs}
    expected_digest = source_identity[variant + "_rows_sha256"]
    compiler_info = {"path": compiler, "version": compiler_version}
    metadata = {"generator": "Ninja", "build_type": cache_fields["CMAKE_BUILD_TYPE"],
                "architecture": platform.machine(), "system": platform.platform(),
                "cmake_version": cmake_version, "ninja_version": ninja_version,
                "compiler": compiler_info, "cache_fields": cache_fields,
                "compile_commands_sha256": sha_bytes(compile_raw),
                "effective_target_commands_sha256": sha_bytes(canonical(target_commands))}
    result = {"variant": variant, "source_root": str(source),
              "source_rows_sha256": expected_digest, "build_root": str(build_root),
              "configure_argv": configure_argv, "configure_status": 0,
              "build_argv": build_argv, "build_status": 0,
              "selection": selection_record, "metadata": metadata,
              "toolchain": benchmark_build["toolchain"],
              "environment": environment_id, "normalized_commands": normalized,
              "normalized_commands_sha256": command_digest,
              "executables": {target: {"path": str(build_root / target),
                                         "sha256": phase35.sha_file(build_root / target)}
                              for target in CI_TEST_TARGETS},
              "logs": {"configure": configure_log, "build": build_log,
                       "selection": selection_logs},
              "durations_ns": {"configure": configure_ns,
                               "configure_wall": int(configure_elapsed * 1e9),
                               "build": build_ns,
                               "build_wall": int(build_elapsed * 1e9)}}
    if preview_only:
        return result

    junit_path = run_dir / f"{variant}-ci-tests.xml"
    ctest_argv = ci_test_execution_argv(build_root, selector_path, junit_path)
    ctest_start = time.monotonic_ns()
    rc, out, err, ctest_elapsed = phase35.run_bounded(
        ctest_argv, timeout=min(300.0, max(0.1, deadline - time.monotonic())),
        output_limit=6_000_000, check=False, absolute_deadline=deadline)
    ctest_log = persist_command_log(run_dir, f"{variant}-ci-tests", out, err)
    ctest_ns = time.monotonic_ns() - ctest_start
    if rc != 0:
        refuse("ci-test-failed", f"{variant} exact CI test selection exit={rc}")
    junit_raw = safe_regular(junit_path, max_bytes=1_000_000,
                             label=f"{variant} focused CI JUnit")
    try:
        junit_root = ET.fromstring(junit_raw)
    except ET.ParseError as exc:
        refuse("ci-test-junit-invalid", f"{variant} JUnit malformed: {exc}")
    junit_cases = list(junit_root.iter("testcase"))
    junit_names = [case.attrib.get("name") for case in junit_cases]
    # CTest expands the selector to its fixture/dependency closure; require that closure
    # (the previewed set, which contains every required name) to run, pass, and not skip.
    if len(junit_names) != len(set(junit_names)) or \
            set(junit_names) != set(selection_record["preview_names"]) or \
            not set(CI_EFFECTIVE_TEST_NAMES).issubset(junit_names) or \
            any(case.find(tag) is not None for case in junit_cases for tag in ("failure", "error", "skipped")):
        refuse("ci-test-junit-invalid", f"{variant} JUnit is missing, skipped, or has unexpected tests: {junit_names}")
    selection_record["effective_test_names"] = junit_names
    selection_record["automatic_prerequisites"] = sorted(
        set(junit_names) - set(CI_EXPLICIT_TEST_NAMES))

    result.update({"ctest_argv": ctest_argv, "ctest_status": 0,
                   "ctest_logs": ctest_log, "junit_path": junit_path.name,
                   "junit_sha256": sha_bytes(junit_raw), "junit_tests": junit_names})
    result["logs"]["ctest"] = ctest_log
    result["durations_ns"].update({"ctest": ctest_ns,
                                    "ctest_wall": int(ctest_elapsed * 1e9)})
    return result


def collect_ci_selection_check(phase35: Any, phase36: Any) -> Path:
    invocation, run_dir = new_run_directory()
    scratch = new_scratch(invocation)
    owner_before = owner_fingerprint(phase35)
    env, environment_id = build_environment()
    started = time.monotonic()
    deadline = started + MAX_CI_SELECTOR_SECONDS
    attempted = ["strict receipt/patch preflight and source reconstruction"]
    selector_record: dict[str, Any] | None = None
    source: dict[str, Any] | None = None
    test_build: dict[str, Any] | None = None
    controls: dict[str, str] | None = None
    final_error: Exception | None = None
    try:
        receipt, candidate, profile = load_authorities(phase35, phase36)
        source = reconstruct_pair(scratch, deadline, phase35, phase36, receipt, candidate)
        controls = preflight_self_test(receipt, candidate, profile,
                                       Path(source["baseline_source"]),
                                       Path(source["candidate_source"]), phase35, phase36)
        toolchain_root = phase35.trusted_toolchain_root(Path(receipt["toolchain"]["root"]))
        selector_record = write_ci_selector_file(run_dir)
        attempted.append("baseline-only test CI Release configure/build and CTest JSON preview")
        test_build = collect_ci_test_build(
            {"toolchain": receipt["toolchain"]}, "baseline", source, receipt,
            candidate, toolchain_root, run_dir, env, environment_id, phase35,
            phase36, deadline, selector_record, preview_only=True)
        preview_names = test_build["selection"].get("preview_names", [])
        if not set(CI_EFFECTIVE_TEST_NAMES).issubset(preview_names):
            refuse("ci-test-selection-mismatch", "registry inventory omits one of the seven required names")
    except Exception as exc:
        final_error = exc
    finally:
        try:
            shutil.rmtree(scratch)
        except OSError as exc:
            if final_error is None:
                final_error = CompareError("scratch-cleanup-failed", str(exc))
        scratch_absent = not scratch.exists()
        if not scratch_absent:
            final_error = CompareError("scratch-cleanup-failed", str(scratch))
        try:
            owner_after = verify_owner_fingerprint(owner_before, phase35)
        except Exception as exc:
            owner_after = owner_fingerprint(phase35)
            if final_error is None:
                final_error = exc

        preview_names: list[str] = []
        preview_path = run_dir / "baseline-ci-selection.stdout"
        if preview_path.is_file() and not preview_path.is_symlink():
            try:
                preview_doc = json.loads(safe_regular(
                    preview_path, max_bytes=2_000_000, label="CI selector preview"))
                preview_names = [row.get("name") for row in preview_doc.get("tests", [])]
            except Exception:
                preview_names = []
        receipt = {
            "schema": "gamebloke.phase37-ci-selector-check/1",
            "invocation_id": invocation,
            "status": "passed" if final_error is None else "refused",
            "created_utc": datetime.now(timezone.utc).isoformat(),
            "attempted": attempted,
            "reason": str(final_error) if final_error is not None else None,
            "source": source,
            "selector": selector_record,
            "explicit_tests": list(CI_EXPLICIT_TEST_NAMES),
            "fixture_setup_tests": list(CI_FIXTURE_SETUP_NAMES),
            "preview_names": preview_names,
            "expected_effective_names": sorted(CI_EFFECTIVE_TEST_NAMES),
            "ctest_execution_launched": False,
            "test_build": test_build,
            "preflight_controls": controls,
            "environment": environment_id,
            "durations_ns": {"total": int((time.monotonic() - started) * 1e9)},
            "owner_state": {"before": owner_before, "after": owner_after,
                            "unchanged": owner_before == owner_after},
            "scratch_cleanup": {"path": str(scratch), "absent": scratch_absent},
            "evidence_files": evidence_file_inventory(
                run_dir, exclude=("ci-selector-check.json",)),
        }
        write_atomic_json(run_dir / "ci-selector-check.json", receipt)

    check_path = run_dir / "ci-selector-check.json"
    if final_error is not None:
        print(f"phase37: CI selector check refused receipt={check_path} reason={final_error}",
              file=sys.stderr)
        raise final_error
    print(f"phase37: CI selector check passed receipt={check_path} "
          f"sha256={sha_bytes(safe_regular(check_path, max_bytes=4_000_000))}")
    return check_path


def summarize_comparison(samples: list[dict[str, Any]], pairs: list[dict[str, Any]],
                         receipt: dict[str, Any]) -> dict[str, Any]:
    rates = {variant: [float(sample["throughput_fps"]) for sample in samples
                       if sample["variant"] == variant]
             for variant in ("baseline", "candidate")}
    historical = [MEASURED_FRAMES * 1_000_000_000 /
                  row["record"]["window"]["elapsed_ns"]
                  for row in receipt["samples"] if row.get("mode") == "core"]
    if any(len(values) != 6 for values in rates.values()) or len(historical) != 5:
        refuse("missing-samples", "fresh six-pair or historical five-sample population is incomplete")
    baseline_median = statistics.median(rates["baseline"])
    candidate_median = statistics.median(rates["candidate"])
    historical_spread = max(historical) - min(historical)
    fresh_baseline_spread = max(rates["baseline"]) - min(rates["baseline"])
    pair_deltas = []
    for pair in pairs:
        first_id, second_id = pair["sample_ids"]
        first = next(row for row in samples if row["sample_id"] == first_id)
        second = next(row for row in samples if row["sample_id"] == second_id)
        by_variant = {first["variant"]: first, second["variant"]: second}
        pair_deltas.append(by_variant["candidate"]["throughput_fps"] -
                           by_variant["baseline"]["throughput_fps"])
    median_pair_delta = statistics.median(pair_deltas)
    gain = candidate_median - baseline_median
    verified = median_pair_delta > 0 and gain > fresh_baseline_spread
    return {"fresh": {variant: {"count": len(rates[variant]),
                               "min_fps": min(rates[variant]),
                               "median_fps": statistics.median(rates[variant]),
                               "max_fps": max(rates[variant]),
                               "spread_fps": max(rates[variant]) - min(rates[variant])}
                      for variant in rates},
            "historical_phase35_core_range_fps": {"min": min(historical), "max": max(historical),
                                                  "spread": historical_spread,
                                                  "receipt_source_head": receipt["source"]["head"],
                                                  "sample_count": len(historical)},
            "fresh_baseline_range_spread_fps": fresh_baseline_spread,
            "paired_delta_fps": pair_deltas, "median_paired_delta_fps": median_pair_delta,
            "median_gain_fps": gain,
            "median_gain_percent": (gain / baseline_median * 100.0) if baseline_median else None,
            "perf04": "verified improvement" if verified else "pending: gain does not clear historical spread"}


def write_atomic_json(path: Path, data: Any) -> str:
    if path.exists() or path.is_symlink():
        refuse("stale-output", str(path))
    raw = canonical(data)
    temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex[:8])
    try:
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    except OSError as exc:
        try:
            if temp.exists():
                temp.unlink()
        except OSError:
            pass
        refuse("output-write-failed", f"{path}: {exc}")
    return sha_bytes(raw)


def collect_smoke(phase35: Any, phase36: Any) -> Path:
    invocation, run_dir = new_run_directory()
    scratch = new_scratch(invocation)
    owner_before = owner_fingerprint(phase35)
    env, environment_id = build_environment()
    started = time.monotonic()
    deadline = started + MAX_SMOKE_SECONDS
    state: dict[str, Any] = {"attempted": [], "skipped": []}
    receipt_path = run_dir / "smoke.json"
    succeeded = False
    final_error: Exception | None = None
    try:
        state["attempted"].append("receipt, profile, candidate, patch, and source reconstruction preflight")
        receipt, candidate, profile = load_authorities(phase35, phase36)
        source_identity = reconstruct_pair(scratch, deadline, phase35, phase36, receipt, candidate)
        preflight_controls = preflight_self_test(receipt, candidate, profile,
                                                Path(source_identity["baseline_source"]),
                                                Path(source_identity["candidate_source"]),
                                                phase35, phase36)
        if time.monotonic() >= deadline:
            refuse("smoke-deadline", "12-minute smoke deadline reached before build")
        toolchain_root = phase35.trusted_toolchain_root(Path(receipt["toolchain"]["root"]))
        templates = build_templates(receipt, candidate, toolchain_root)
        state["attempted"].append("matched receipt-bound Release builds")
        base_path = Path(source_identity["baseline_source"])
        cand_path = Path(source_identity["candidate_source"])
        base_build = configure_and_build("baseline", base_path, templates, run_dir,
                                         env, deadline, phase35, toolchain_root)
        cand_build = configure_and_build("candidate", cand_path, templates, run_dir,
                                         env, deadline, phase35, toolchain_root)
        base_build["source_rows_sha256"] = source_identity["baseline_rows_sha256"]
        cand_build["source_rows_sha256"] = source_identity["candidate_rows_sha256"]
        command_comparison = compare_builds([base_build, cand_build], phase35, receipt)
        state["attempted"].append("one adjacent unprofiled core/neutral Release pair")
        fixture = check_fixture(phase35, receipt)
        samples = [collect_one("baseline", base_build, fixture, 1, phase35, deadline)]
        samples.append(collect_one("candidate", cand_build, fixture, 2, phase35, deadline))
        pair = verify_pair(samples)
        owner_after = verify_owner_fingerprint(owner_before, phase35)
        smoke = {
            "schema": "gamebloke.phase37-smoke/1", "invocation_id": invocation,
            "status": "passed", "created_utc": datetime.now(timezone.utc).isoformat(),
            "scope": {"mode": "core/neutral", "profile": PROFILE,
                      "warmup_frames": WARMUP_FRAMES, "measured_frames": MEASURED_FRAMES,
                      "fixture_id": FIXTURE_ID, "fixture_sha256": FIXTURE_SHA256,
                      "smoke_excluded_from_comparison": True},
            "source": source_identity, "preflight_controls": preflight_controls,
            "host": {"system": platform.platform(), "release": platform.release(),
                     "architecture": platform.machine(), "clock": "CLOCK_MONOTONIC"},
            "environment": environment_id, "builds": [base_build, cand_build],
            "build_command_comparison": command_comparison,
            "samples": samples, "pair": pair,
            "durations_ns": {"total": int((time.monotonic() - started) * 1e9)},
            "owner_state": {"before": owner_before, "after": owner_after},
            "verdict": None,
        }
        write_atomic_json(receipt_path, smoke)
        succeeded = True
    except Exception as exc:
        final_error = exc
        state["reason"] = str(exc)
        if len(state["attempted"]) == 0:
            state["skipped"].append("all build and guest steps")
        refusal_doc = {
            "schema": "gamebloke.phase37-smoke-refusal/1", "invocation_id": invocation,
            "status": "refused", "created_utc": datetime.now(timezone.utc).isoformat(),
            "attempted": state["attempted"], "skipped": state["skipped"],
            "reason": str(exc), "owner_state_before": owner_before,
        }
        try:
            if not receipt_path.exists():
                write_atomic_json(receipt_path, refusal_doc)
        except Exception as write_exc:
            final_error = write_exc
    finally:
        try:
            shutil.rmtree(scratch)
        except OSError as exc:
            if final_error is None:
                final_error = CompareError("scratch-cleanup-failed", str(exc))
        if scratch.exists():
            final_error = CompareError("scratch-cleanup-failed", str(scratch))
    if final_error is None:
        try:
            owner_after = verify_owner_fingerprint(owner_before, phase35)
            if not succeeded:
                refuse("smoke-refused", "smoke failed; see retained refusal receipt")
            print(f"phase37: smoke ok receipt={receipt_path} sha256={phase35.sha_file(receipt_path)}")
        except Exception as exc:
            final_error = exc
    if final_error is not None:
        print(f"phase37: smoke refused receipt={receipt_path} reason={final_error}", file=sys.stderr)
        raise final_error
    return receipt_path


def run_preflight_self_test(phase35: Any, phase36: Any) -> None:
    invocation = "preflight-" + uuid.uuid4().hex[:10]
    scratch = new_scratch(invocation)
    owner_before = owner_fingerprint(phase35)
    deadline = time.monotonic() + 300.0
    try:
        receipt, candidate, profile = load_authorities(phase35, phase36)
        toolchain_root = phase35.trusted_toolchain_root(Path(receipt["toolchain"]["root"]))
        templates = build_templates(receipt, candidate, toolchain_root)
        synthetic_source = Path("/private/tmp/gamebloke-phase37-preflight-only/baseline")
        resolved_configure = resolve_recipe(templates[0], synthetic_source)
        resolved_build = resolve_recipe(templates[1], synthetic_source)
        if not any(arg == str(synthetic_source) for arg in resolved_configure) or \
                not any(arg == str(synthetic_source / "build/phase35-release") for arg in resolved_configure) or \
                not any(arg == str(synthetic_source / "build/phase35-release") for arg in resolved_build):
            refuse("preflight-self-test-failed", "exact source/build recipe substitutions are incomplete")
        identity = reconstruct_pair(scratch, deadline, phase35, phase36, receipt, candidate)
        controls = preflight_self_test(receipt, candidate, profile,
                                       Path(identity["baseline_source"]),
                                       Path(identity["candidate_source"]), phase35, phase36)
        controls.update(build_command_self_test(receipt["source"]["head"]))
        owner_after = verify_owner_fingerprint(owner_before, phase35)
        print("phase37: preflight ok " + json.dumps({
            "source_head": identity["source_head"],
            "baseline_rows_sha256": identity["baseline_rows_sha256"],
            "candidate_rows_sha256": identity["candidate_rows_sha256"],
            "patch_sha256": identity["patch_sha256"],
            "controls": controls,
            "owner_state_unchanged": owner_before["owner_working_files"] == owner_after["owner_working_files"],
        }, sort_keys=True))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)


def evidence_file_inventory(run_dir: Path, *,
                            exclude: tuple[str, ...] = ("comparison.json",)) -> dict[str, str]:
    result: dict[str, str] = {}
    for path in sorted(run_dir.iterdir()):
        if path.is_symlink() or not path.is_file():
            refuse("unsafe-evidence-file", str(path))
        if path.name in exclude:
            continue
        result[path.name] = sha_bytes(safe_regular(path, max_bytes=8_000_000,
                                                  label="retained Phase 37 evidence"))
    return result


def validate_route_records(routes: list[dict[str, Any]], run_dir: Path,
                           phase35: Any) -> None:
    if len(routes) != 2 or {route.get("variant") for route in routes} != {"baseline", "candidate"}:
        refuse("missing-route", "both baseline and candidate focused routes are required")
    for route in routes:
        variant = route["variant"]
        if route.get("status") != "passed" or route.get("selected_tests") != list(ADMITTED_ROUTE_NAMES):
            refuse("missing-route", f"{variant} focused route is failed, skipped, or incomplete")
        scratch = Path("/private/tmp") / f"gamebloke-phase37-{run_dir.name.removeprefix('run-')}" / variant
        build_root = scratch / "build/phase35-release"
        expected_pattern = "^(" + "|".join(re.escape(name) for name in ADMITTED_ROUTE_NAMES) + ")$"
        expected_argv = ["ctest", "--test-dir", str(build_root), "-R", expected_pattern,
                         "--output-on-failure", "--verbose", "--output-junit",
                         str(run_dir / f"{variant}-ctest.xml")]
        if route.get("argv") != expected_argv or route.get("exit_status") != 0 or \
                not isinstance(route.get("elapsed_ns"), int) or route["elapsed_ns"] <= 0:
            refuse("route-identity-mismatch", f"{variant} CTest selection/command identity differs")
        selection_preview = route.get("selection_preview")
        selection_stdout = safe_regular(
            run_dir / f"{variant}-route-selection.stdout", max_bytes=1_000_000,
            label=f"{variant} retained CTest route preview")
        selection_stderr = safe_regular(
            run_dir / f"{variant}-route-selection.stderr", max_bytes=1_000_000,
            label=f"{variant} retained CTest route preview stderr")
        validate_route_selection_preview(selection_preview, selection_stdout, selection_stderr,
                                         build_root, variant)
        junit_name = f"{variant}-ctest.xml"
        collection_name = f"{variant}-homebrew-collection.json"
        if route.get("junit_path") != junit_name or route.get("route_collection_path") != collection_name:
            refuse("route-identity-mismatch", f"{variant} route evidence path differs")
        junit = safe_regular(run_dir / junit_name, max_bytes=1_000_000, label=f"{variant} CTest JUnit")
        if sha_bytes(junit) != route.get("junit_sha256"):
            refuse("route-identity-mismatch", f"{variant} CTest JUnit digest differs")
        try:
            root = ET.fromstring(junit)
        except ET.ParseError as exc:
            refuse("junit-malformed", f"{variant}: {exc}")
        cases = list(root.iter("testcase"))
        names = [case.attrib.get("name") for case in cases]
        if len(names) != len(ADMITTED_ROUTE_NAMES) or set(names) != set(ADMITTED_ROUTE_NAMES) or \
                any(case.find(tag) is not None for case in cases for tag in ("failure", "error", "skipped")):
            refuse("missing-route", f"{variant} required CTest selection is missing, failed, or skipped")
        collection_raw = safe_regular(run_dir / collection_name, max_bytes=8_000_000,
                                      label=f"{variant} homebrew collection")
        if sha_bytes(collection_raw) != route.get("route_collection_sha256"):
            refuse("route-identity-mismatch", f"{variant} route collection digest differs")
        try:
            phase35.check_collection(json.loads(collection_raw), require_matrix=False)
        except Exception as exc:
            refuse("missing-route", f"{variant} homebrew route collection: {exc}")
        logs = route.get("ctest_logs")
        if not isinstance(logs, dict):
            refuse("missing-route", f"{variant} CTest log identities missing")
        if logs.get("stdout_path") != f"{variant}-ctest.stdout" or \
                logs.get("stderr_path") != f"{variant}-ctest.stderr":
            refuse("route-identity-mismatch", f"{variant} CTest log path is not the task-owned artifact")
        stdout_bytes = safe_regular(run_dir / logs["stdout_path"], max_bytes=8_000_000,
                                    label=f"{variant} CTest stdout")
        stdout_raw = stdout_bytes.decode("utf-8", "replace")
        err = safe_regular(run_dir / logs["stderr_path"], max_bytes=8_000_000,
                           label=f"{variant} CTest stderr")
        if sha_bytes(stdout_bytes) != logs.get("stdout_sha256") or \
                sha_bytes(err) != logs.get("stderr_sha256"):
            refuse("route-identity-mismatch", f"{variant} CTest log digest differs")
        out = stdout_raw
        hashes: dict[str, str] = {}
        for scenario in ("right", "right-repeat", "no-right"):
            match = re.search(rf"homebrew-rkanoid: scenario={re.escape(scenario)} semantic=\S+ frame=\S+ emitted=true byte_length=76800 sha256=([0-9a-f]{{64}})", out)
            if match is None:
                refuse("missing-route", f"{variant} {scenario} frame witness missing")
            hashes[scenario] = match.group(1)
        if route.get("frame_witness_sha256") != hashes or \
                hashes["right"] != hashes["right-repeat"] or hashes["right"] == hashes["no-right"] or \
                route.get("checks") != {"replay_equal": True, "changed_input_differs": True,
                                         "short_work_refused": True}:
            refuse("route-evidence-mismatch", f"{variant} homebrew witness or negative control differs")


def validate_ci_test_builds(records: list[dict[str, Any]], source: dict[str, Any],
                            receipt: dict[str, Any], host: dict[str, Any],
                            environment: dict[str, Any], run_dir: Path,
                            selector_record: dict[str, Any],
                            phase35: Any) -> dict[str, Any]:
    if len(records) != 2 or [row.get("variant") for row in records] != ["baseline", "candidate"]:
        refuse("ci-test-build-incomplete", "both receipt-bound CI test builds are required in order")
    selector_path = run_dir / "ci-explicit-tests.txt"
    selector_raw = safe_regular(selector_path, max_bytes=10_000,
                                label="exact CI test selector")
    expected_selector = ("\n".join(CI_EXPLICIT_TEST_NAMES) + "\n").encode("utf-8")
    if selector_record != {"path": selector_path.name,
                           "sha256": sha_bytes(expected_selector),
                           "explicit_tests": list(CI_EXPLICIT_TEST_NAMES)} or \
            selector_raw != expected_selector:
        refuse("ci-test-selector-failed", "retained selector file is not the exact three-name list")

    def verify_log(log: Any, label: str, expected_prefix: str) -> None:
        if not isinstance(log, dict):
            refuse("ci-test-evidence-invalid", f"{label} log identity is missing")
        stdout_name = expected_prefix + ".stdout"
        stderr_name = expected_prefix + ".stderr"
        if log.get("stdout_path") != stdout_name or log.get("stderr_path") != stderr_name:
            refuse("ci-test-evidence-invalid", f"{label} log paths differ")
        for key, name, digest_key, size_key in (
                ("stdout", stdout_name, "stdout_sha256", "stdout_size"),
                ("stderr", stderr_name, "stderr_sha256", "stderr_size")):
            raw = safe_regular(run_dir / name, max_bytes=8_000_000,
                               label=f"{label} {key}")
            if sha_bytes(raw) != log.get(digest_key) or len(raw) != log.get(size_key):
                refuse("ci-test-evidence-invalid", f"{label} {key} digest/size differs")

    for record in records:
        variant = record["variant"]
        scratch = Path("/private/tmp") / f"gamebloke-phase37-{run_dir.name.removeprefix('run-')}" / variant
        source_root = scratch
        build_root = source_root / "build/phase37-ci-tests"
        expected_compiler = receipt["build"]["compiler"]["path"]
        expected_configure = ci_test_configure_argv(source_root, build_root, expected_compiler)
        expected_build = ci_test_build_argv(build_root)
        if record.get("source_root") != str(source_root) or \
                record.get("build_root") != str(build_root) or \
                record.get("source_rows_sha256") != source.get(variant + "_rows_sha256"):
            refuse("source-identity-mismatch", f"{variant} CI test build source rows/path differ")
        if record.get("configure_argv") != expected_configure or record.get("configure_status") != 0 or \
                record.get("build_argv") != expected_build or record.get("build_status") != 0:
            refuse("ci-test-build-identity", f"{variant} CI test configure/build argv differs")
        metadata = record.get("metadata")
        expected_cache = {
            "CMAKE_C_COMPILER": expected_compiler,
            "CMAKE_BUILD_TYPE": "Release",
            "CMAKE_C_FLAGS": "",
            "CMAKE_C_FLAGS_RELEASE": "-O3 -DNDEBUG",
            "CMAKE_COMPILE_WARNING_AS_ERROR": "ON",
            "CMAKE_EXPORT_COMPILE_COMMANDS": "ON",
            "GBL_LANE": "ci",
            "GBL_DIAGNOSTIC_STAGE": "admitted",
        }
        if not isinstance(metadata, dict) or metadata.get("cache_fields") != expected_cache or \
                metadata.get("generator") != "Ninja" or metadata.get("build_type") != "Release" or \
                metadata.get("system") != host.get("system") or \
                metadata.get("architecture") != host.get("architecture") or \
                metadata.get("compiler") != receipt["build"].get("compiler") or \
                metadata.get("cmake_version") != receipt["build"].get("cmake_version") or \
                metadata.get("ninja_version") != receipt["build"].get("ninja_version"):
            refuse("ci-test-build-identity", f"{variant} CI test host/compiler/Release identity differs")
        if record.get("toolchain") != receipt.get("toolchain") or \
                record.get("environment") != environment:
            refuse("ci-test-build-identity", f"{variant} CI test toolchain/environment differs")
        executables = record.get("executables")
        if not isinstance(executables, dict) or set(executables) != set(CI_TEST_TARGETS):
            refuse("ci-test-build-identity", f"{variant} CI test executables are incomplete")
        for target, executable in executables.items():
            expected_path = str(build_root / target)
            if not isinstance(executable, dict) or executable.get("path") != expected_path or \
                    not re.fullmatch(r"[0-9a-f]{64}", str(executable.get("sha256", ""))):
                refuse("ci-test-build-identity", f"{variant} {target} executable identity is malformed")
        normalized = record.get("normalized_commands")
        if not isinstance(normalized, dict) or \
                sha_bytes(canonical(normalized)) != record.get("normalized_commands_sha256"):
            refuse("ci-test-build-identity", f"{variant} normalized CI commands digest differs")
        if metadata.get("compile_commands_sha256") is None or \
                not re.fullmatch(r"[0-9a-f]{64}", str(metadata["compile_commands_sha256"])) or \
                metadata.get("effective_target_commands_sha256") is None or \
                not re.fullmatch(r"[0-9a-f]{64}", str(metadata["effective_target_commands_sha256"])):
            refuse("ci-test-build-identity", f"{variant} raw CI command digests are malformed")
        for command in normalized.get("effective_target_commands", []):
            if any(flag in command for flag in (" -pg", " -finstrument", " -fprofile", " --coverage", " -fsanitize")):
                refuse("ci-test-profiled-build", f"{variant} focused test build has a profiling flag")

        selection = record.get("selection")
        expected_selection_argv = ci_test_preview_argv(build_root, selector_path)
        if not isinstance(selection, dict) or selection.get("explicit_tests") != list(CI_EXPLICIT_TEST_NAMES) or \
                selection.get("fixture_setup_tests") != list(CI_FIXTURE_SETUP_NAMES) or \
                selection.get("selector_file") != selector_path.name or \
                selection.get("selector_file_sha256") != selector_record["sha256"] or \
                selection.get("argv") != expected_selection_argv:
            refuse("ci-test-selection-mismatch", f"{variant} explicit selector/setup inventory differs")
        preview_raw = safe_regular(run_dir / f"{variant}-ci-selection.stdout",
                                  max_bytes=2_000_000,
                                  label=f"{variant} CTest selection preview")
        verified_preview = verify_ci_test_preview(preview_raw)
        preview = selection.get("preview_names")
        if (not isinstance(preview, list) or preview != verified_preview or
                len(preview) != len(set(preview)) or
                not set(CI_EFFECTIVE_TEST_NAMES).issubset(preview) or
                selection.get("preview_kind") != "full-registry-inventory" or
                selection.get("preview_unrelated_registry_names") !=
                sorted(set(preview) - set(CI_EFFECTIVE_TEST_NAMES))):
            refuse("ci-test-selection-mismatch", f"{variant} CTest registry inventory differs")
        expected_ctest = ci_test_execution_argv(build_root, selector_path,
                                                run_dir / f"{variant}-ci-tests.xml")
        if record.get("ctest_argv") != expected_ctest or record.get("ctest_status") != 0:
            refuse("ci-test-selection-mismatch", f"{variant} executed CTest selector differs")
        junit_name = f"{variant}-ci-tests.xml"
        if record.get("junit_path") != junit_name:
            refuse("ci-test-junit-invalid", f"{variant} JUnit path differs")
        junit_raw = safe_regular(run_dir / junit_name, max_bytes=1_000_000,
                                 label=f"{variant} CI test JUnit")
        if sha_bytes(junit_raw) != record.get("junit_sha256"):
            refuse("ci-test-junit-invalid", f"{variant} JUnit digest differs")
        try:
            junit_root = ET.fromstring(junit_raw)
        except ET.ParseError as exc:
            refuse("ci-test-junit-invalid", f"{variant} JUnit malformed: {exc}")
        cases = list(junit_root.iter("testcase"))
        names = [case.attrib.get("name") for case in cases]
        expected_prerequisites = sorted(set(names) - set(CI_EXPLICIT_TEST_NAMES))
        if len(names) != len(set(names)) or set(names) != set(preview) or \
                not set(CI_EFFECTIVE_TEST_NAMES).issubset(names) or \
                record.get("junit_tests") != names or \
                selection.get("effective_test_names") != names or \
                selection.get("automatic_prerequisites") != expected_prerequisites or \
                any(case.find(tag) is not None for case in cases for tag in ("failure", "error", "skipped")):
            refuse("ci-test-junit-invalid", f"{variant} JUnit missing/skipped/unexpected tests: {names}")

        logs = record.get("logs")
        if not isinstance(logs, dict):
            refuse("ci-test-evidence-invalid", f"{variant} CI command logs are missing")
        log_prefixes = {"configure": "configure", "build": "build",
                        "selection": "selection", "ctest": "tests"}
        for kind, suffix in log_prefixes.items():
            log = logs.get(kind)
            expected_prefix = f"{variant}-ci-{suffix}"
            verify_log(log, f"{variant} CI {kind}", expected_prefix)
        if selection.get("logs") != logs.get("selection") or record.get("ctest_logs") != logs.get("ctest"):
            refuse("ci-test-evidence-invalid", f"{variant} selector/CTest log references differ")
        durations = record.get("durations_ns")
        if not isinstance(durations, dict) or any(not isinstance(durations.get(key), int) or durations[key] <= 0
                for key in ("configure", "build", "ctest")):
            refuse("ci-test-evidence-invalid", f"{variant} CI configure/build/CTest durations are missing")

    return compare_build_command_sets(
        records[0]["normalized_commands"], records[1]["normalized_commands"],
        receipt["source"]["head"], require_macro_presence=False)


def validate_comparison_payload(doc: dict[str, Any], receipt: dict[str, Any], candidate: dict[str, Any],
                                phase35: Any, run_dir: Path) -> None:
    if doc.get("schema") != "gamebloke.phase37-comparison/1" or doc.get("status") != "passed":
        refuse("comparison-schema-mismatch", "comparison receipt is not a complete passed record")
    invocation = doc.get("invocation_id")
    if not isinstance(invocation, str) or run_dir.name != "run-" + invocation:
        refuse("wrong-invocation", "receipt does not identify its exact evidence directory")
    source = doc.get("source")
    candidate_source = candidate.get("source", {})
    if not isinstance(source, dict) or source.get("source_head") != receipt["source"]["head"] or \
            source.get("baseline_rows_sha256") != candidate_source.get("base_rows_sha256") or \
            source.get("candidate_rows_sha256") != candidate_source.get("candidate_rows_sha256") or \
            source.get("patch_sha256") != candidate.get("patch", {}).get("sha256"):
        refuse("source-identity-mismatch", "comparison source/patch fingerprints differ from validated authorities")
    scratch_root = Path("/private/tmp") / f"gamebloke-phase37-{invocation}"
    if source.get("baseline_source") != str(scratch_root / "baseline") or \
            source.get("candidate_source") != str(scratch_root / "candidate") or \
            source.get("changed_paths") != ["src/machine.c"] or source.get("reverse_check") != "passed":
        refuse("source-identity-mismatch", "comparison source reconstruction evidence differs")
    if doc.get("candidate_authority") != {
            "base_rows_sha256": candidate_source.get("base_rows_sha256"),
            "candidate_rows_sha256": candidate_source.get("candidate_rows_sha256"),
            "patch_sha256": candidate.get("patch", {}).get("sha256")}:
        refuse("source-identity-mismatch", "comparison candidate authority binding differs")
    expected_scope = {"profile": PROFILE, "mode": "core/neutral", "fixture_id": FIXTURE_ID,
                      "fixture_sha256": FIXTURE_SHA256, "warmup_frames": WARMUP_FRAMES,
                      "measured_frames": MEASURED_FRAMES, "smoke_excluded": True}
    if doc.get("scope") != expected_scope:
        refuse("wrong-profile", "comparison workload/profile scope differs")
    host = doc.get("host")
    if not isinstance(host, dict) or host.get("system") != receipt["build"].get("system") or \
            host.get("architecture") != receipt["build"].get("architecture") or \
            host.get("clock") != "CLOCK_MONOTONIC":
        refuse("wrong-profile-host", "comparison host/clock differs from the validated receipt")
    environment = doc.get("environment")
    if not isinstance(environment, dict) or environment.get("keys") != sorted(BUILD_ENV_KEYS) or \
            not isinstance(environment.get("sha256"), str) or \
            not re.fullmatch(r"[0-9a-f]{64}", environment["sha256"]):
        refuse("wrong-build-environment", "build environment identity is malformed")
    builds = doc.get("builds")
    if not isinstance(builds, list) or len(builds) != 2:
        refuse("build-pair-incomplete", "both build identities are required")
    for index, build in enumerate(builds):
        variant = "baseline" if index == 0 else "candidate"
        scratch = Path("/private/tmp") / f"gamebloke-phase37-{invocation}" / variant
        if build.get("variant") != variant or build.get("source_root") != str(scratch) or \
                build.get("build_root") != str(scratch / "build/phase35-release"):
            refuse("wrong-build-identity", f"{variant} scratch/build identity differs")
        if build.get("source_rows_sha256") != source.get(variant + "_rows_sha256"):
            refuse("source-identity-mismatch", f"{variant} source row digest differs")
        for digest in (build.get("executable_sha256"), build.get("runner_sha256")):
            if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
                refuse("wrong-build-identity", f"{variant} executable digest is malformed")
    if builds[0].get("toolchain") != builds[1].get("toolchain"):
        refuse("toolchain-mismatch", "retained build toolchain identities differ")
    if builds[0].get("toolchain") != receipt.get("toolchain"):
        refuse("toolchain-mismatch", "retained build toolchain differs from the receipt")
    for field in ("generator", "build_type", "architecture", "system", "cmake_version", "ninja_version", "compiler"):
        if builds[0].get("metadata", {}).get(field) != builds[1].get("metadata", {}).get(field):
            refuse("build-identity-mismatch", f"retained build metadata differs: {field}")
    if builds[0].get("metadata", {}).get("build_type") != "Release" or \
            builds[0].get("metadata", {}).get("generator") != receipt["build"].get("generator") or \
            builds[0].get("metadata", {}).get("compiler") != receipt["build"].get("compiler") or \
            builds[0].get("metadata", {}).get("system") != receipt["build"].get("system") or \
            builds[0].get("metadata", {}).get("architecture") != receipt["build"].get("architecture"):
        refuse("build-identity-mismatch", "retained build metadata differs from Phase 35 receipt")
    commands = compare_build_command_sets(builds[0].get("normalized_commands", {}),
                                          builds[1].get("normalized_commands", {}),
                                          receipt["source"]["head"])
    if commands != doc.get("build_command_comparison"):
        refuse("build-command-mismatch", "retained command comparison does not recompute")
    ci_test_builds = doc.get("ci_test_builds")
    if not isinstance(ci_test_builds, list):
        refuse("ci-test-build-incomplete", "separate CI test-build evidence is missing")
    ci_test_selector = doc.get("ci_test_selector")
    if not isinstance(ci_test_selector, dict):
        refuse("ci-test-selector-failed", "retained exact selector-file identity is missing")
    ci_test_commands = validate_ci_test_builds(ci_test_builds, source, receipt, host,
                                               environment, run_dir, ci_test_selector, phase35)
    if ci_test_commands != doc.get("ci_test_command_comparison"):
        refuse("ci-test-build-identity", "retained CI test command comparison does not recompute")
    samples = doc.get("samples")
    if not isinstance(samples, list):
        refuse("missing-samples", "timed sample list is missing")
    pairs = validate_sample_population(samples, builds, source, receipt, phase35)
    if pairs != doc.get("pairs"):
        refuse("pair-evidence-mismatch", "stored pair schedule/gaps differ from recomputed pairs")
    replays = doc.get("replays")
    if not isinstance(replays, list) or len(replays) != 4:
        refuse("missing-replay", "exactly two untimed neutral replays per variant are required")
    replay_ids = {sample["record_id"] for sample in samples}
    replay_keys: set[tuple[str, int]] = set()
    baseline_record = next(row["record"] for row in receipt["samples"]
                           if row.get("mode") == "core" and row.get("scenario") == "neutral")
    expected_guest, expected_output = phase35.sample_guest_identity(baseline_record), phase35.output_identity(baseline_record)
    for replay in replays:
        variant, number = replay.get("variant"), replay.get("replay_number")
        key = (variant, number)
        record = replay.get("raw_record")
        if variant not in ("baseline", "candidate") or number not in (1, 2) or key in replay_keys or \
                not isinstance(record, dict) or replay.get("id") != record.get("id") or record.get("id") in replay_ids:
            refuse("reused-sample", "neutral replay identity is missing or reused")
        replay_keys.add(key)
        replay_ids.add(record["id"])
        expected_argv = [builds[0 if variant == "baseline" else 1]["metadata"]["executable"]["path"],
                         "--rom", str(receipt["fixture"]["image"]["path"]), "--mode", "core",
                         "--scenario", "neutral", "--untimed"]
        if replay.get("argv") != expected_argv or replay.get("exit_status") != 0:
            refuse("replay-mismatch", f"{variant} replay argv/status differs")
        try:
            work = phase35.guest_work_or_refusal(record, mode="core", scenario="neutral", timed=False)
            video = phase35.valid_video(record)
            output = phase35.validate_mode_output(record, "core")
        except Exception as exc:
            refuse("replay-mismatch", str(exc))
        if phase35.sample_guest_identity(record) != expected_guest or phase35.output_identity(record) != expected_output or \
                replay.get("work_validated") != work or replay.get("video_validated") != video or \
                replay.get("audio") != output["audio"] or replay.get("callbacks") != output["callbacks"]:
            refuse("replay-mismatch", f"{variant} replay work/output differs from receipt")
    if replay_keys != {(variant, number) for variant in ("baseline", "candidate") for number in (1, 2)}:
        refuse("missing-replay", "neutral replay variant/number set differs")
    if replay_ids != {sample["record_id"] for sample in samples} | {replay["id"] for replay in replays}:
        refuse("reused-sample", "timed and replay identity inventory differs")
    routes = doc.get("routes")
    if not isinstance(routes, list):
        refuse("missing-route", "focused route evidence is missing")
    validate_route_records(routes, run_dir, phase35)
    summary = summarize_comparison(samples, pairs, receipt)
    if summary != doc.get("summary"):
        refuse("comparison-result-mismatch", "stored comparison result does not recompute")
    paired_window = doc.get("paired_window_ns")
    if not isinstance(paired_window, dict) or not all(isinstance(paired_window.get(key), int)
            for key in ("start", "end", "duration")) or \
            paired_window["start"] > samples[0]["launch_start_mono_ns"] or \
            paired_window["end"] < samples[-1]["completion_mono_ns"] or \
            paired_window["duration"] != paired_window["end"] - paired_window["start"]:
        refuse("invalid-timing", "paired collection window does not enclose the ordered samples")
    owner = doc.get("owner_state")
    if not isinstance(owner, dict) or owner.get("before") != owner.get("after"):
        refuse("owner-worktree-changed", "owner/index fingerprint changed during comparison")
    before = owner["before"]
    if any(before.get(field) != owner["after"].get(field) for field in (
            "owner_index_entries_sha256", "owner_staged_diff_sha256",
            "owner_unstaged_diff_sha256", "owner_working_files")):
        refuse("owner-worktree-changed", "owner-owned source files or index projection changed")
    inventory = evidence_file_inventory(run_dir)
    if inventory != doc.get("evidence_files"):
        refuse("comparison-evidence-mismatch", "retained evidence file set/digest differs")


def comparison_validator_self_test(doc: dict[str, Any], receipt: dict[str, Any],
                                   candidate: dict[str, Any], phase35: Any,
                                   run_dir: Path) -> dict[str, str]:
    controls: dict[str, str] = {}
    def expect(label: str, action: Any) -> None:
        try:
            action()
        except CompareError as exc:
            if exc.code not in ("guest-or-output-invalid", "work-record-mismatch", "guest-output-mismatch",
                                "missing-route", "route-identity-mismatch", "ci-test-junit-invalid"):
                refuse("validator-self-test-failed", f"{label}: unexpected refusal {exc.code}")
            controls[label] = "refused " + exc.code
        else:
            refuse("validator-self-test-failed", f"{label}: tampering was accepted")
    altered = copy.deepcopy(doc)
    altered["samples"][0]["raw_record"]["work"]["end_epoch"] += 1
    expect("changed work with plausible timing", lambda: validate_comparison_payload(altered, receipt, candidate, phase35, run_dir))
    skipped = copy.deepcopy(doc)
    skipped["routes"].pop()
    expect("missing focused route", lambda: validate_comparison_payload(skipped, receipt, candidate, phase35, run_dir))
    route_skipped = copy.deepcopy(doc)
    route_skipped["routes"][0]["status"] = "skipped"
    expect("skipped focused route", lambda: validate_comparison_payload(route_skipped, receipt, candidate, phase35, run_dir))
    ci_missing_prerequisite = copy.deepcopy(doc)
    ci_missing_prerequisite["ci_test_builds"][0]["selection"]["automatic_prerequisites"].pop()
    expect("missing automatic CI fixture prerequisite",
           lambda: validate_comparison_payload(ci_missing_prerequisite, receipt, candidate, phase35, run_dir))
    return controls


def collect_comparison(phase35: Any, phase36: Any) -> Path:
    invocation, run_dir = new_run_directory()
    scratch = new_scratch(invocation)
    owner_before = owner_fingerprint(phase35)
    env, environment_id = build_environment()
    started = time.monotonic()
    deadline = started + MAX_COMPARISON_SECONDS
    attempted: list[str] = []
    skipped: list[str] = []
    receipt_path = run_dir / "comparison.json"
    succeeded = False
    final_error: Exception | None = None
    try:
        attempted.append("strict receipt/profile/candidate/patch preflight and source reconstruction")
        receipt, candidate, profile = load_authorities(phase35, phase36)
        source = reconstruct_pair(scratch, deadline, phase35, phase36, receipt, candidate)
        controls = preflight_self_test(receipt, candidate, profile,
                                       Path(source["baseline_source"]), Path(source["candidate_source"]),
                                       phase35, phase36)
        toolchain_root = phase35.trusted_toolchain_root(Path(receipt["toolchain"]["root"]))
        templates = build_templates(receipt, candidate, toolchain_root)
        attempted.append("two matched unprofiled Release builds")
        builds = []
        for variant in ("baseline", "candidate"):
            build = configure_and_build(variant, Path(source[variant + "_source"]), templates,
                                        run_dir, env, deadline, phase35, toolchain_root)
            build["source_rows_sha256"] = source[variant + "_rows_sha256"]
            builds.append(build)
        command_comparison = compare_builds(builds, phase35, receipt)
        fixture = check_fixture(phase35, receipt)
        attempted.append("separate Release CI test builds and exact three-test CTest selector per source")
        ci_test_selector = write_ci_selector_file(run_dir)
        ci_test_builds = [collect_ci_test_build(
            builds[index], variant, source, receipt, candidate, toolchain_root,
            run_dir, env, environment_id, phase35, phase36, deadline,
            ci_test_selector)
            for index, variant in enumerate(("baseline", "candidate"))]
        ci_test_command_comparison = compare_build_command_sets(
            ci_test_builds[0]["normalized_commands"], ci_test_builds[1]["normalized_commands"],
            receipt["source"]["head"], require_macro_presence=False)
        attempted.append("focused CTest route, right/repeat/no-right witness, and short-work control per build")
        routes = [collect_route(build, build["variant"], phase35, run_dir, deadline)
                  for build in builds]
        attempted.append("two fresh untimed neutral replays per build")
        replay_ids: set[str] = set()
        replays: list[dict[str, Any]] = []
        for build in builds:
            replays.extend(collect_replays(build, fixture, build["variant"], phase35,
                                           receipt, deadline, replay_ids))
        attempted.append("six fresh adjacent balanced unprofiled Release pairs")
        paired_start = time.monotonic_ns()
        samples: list[dict[str, Any]] = []
        for index, variant in enumerate(EXPECTED_VARIANT_ORDER, start=1):
            if time.monotonic() >= deadline:
                refuse("comparison-deadline", "25-minute deadline reached during six-pair schedule")
            build = next(item for item in builds if item["variant"] == variant)
            samples.append(collect_one(variant, build, fixture, index, phase35, deadline))
        paired_end = time.monotonic_ns()
        pairs = validate_sample_population(samples, builds, source, receipt, phase35)
        summary = summarize_comparison(samples, pairs, receipt)
        owner_after = verify_owner_fingerprint(owner_before, phase35)
        doc = {
            "schema": "gamebloke.phase37-comparison/1", "invocation_id": invocation,
            "status": "passed", "created_utc": datetime.now(timezone.utc).isoformat(),
            "scope": {"profile": PROFILE, "mode": "core/neutral", "fixture_id": FIXTURE_ID,
                      "fixture_sha256": FIXTURE_SHA256, "warmup_frames": WARMUP_FRAMES,
                      "measured_frames": MEASURED_FRAMES, "smoke_excluded": True},
            "source": source, "candidate_authority": {
                "base_rows_sha256": candidate["source"]["base_rows_sha256"],
                "candidate_rows_sha256": candidate["source"]["candidate_rows_sha256"],
                "patch_sha256": candidate["patch"]["sha256"]},
            "preflight_controls": controls,
            "host": {"system": platform.platform(), "release": platform.release(),
                     "architecture": platform.machine(), "clock": "CLOCK_MONOTONIC"},
            "environment": environment_id, "builds": builds,
            "build_command_comparison": command_comparison,
            "ci_test_selector": ci_test_selector,
            "ci_test_builds": ci_test_builds,
            "ci_test_command_comparison": ci_test_command_comparison,
            "routes": routes, "replays": replays,
            "samples": samples, "pairs": pairs, "summary": summary,
            "paired_window_ns": {"start": paired_start, "end": paired_end,
                                 "duration": paired_end - paired_start},
            "durations_ns": {"total": int((time.monotonic() - started) * 1e9)},
            "owner_state": {"before": owner_before, "after": owner_after},
            "evidence_files": evidence_file_inventory(run_dir),
        }
        validate_comparison_payload(doc, receipt,
                                    {"source": {"candidate_rows_sha256": candidate["source"]["candidate_rows_sha256"],
                                                 "base_rows_sha256": candidate["source"]["base_rows_sha256"]},
                                     "patch": {"sha256": candidate["patch"]["sha256"]}},
                                    phase35, run_dir)
        write_atomic_json(receipt_path, doc)
        succeeded = True
    except Exception as exc:
        final_error = exc
        skipped.extend(item for item in ("remaining scheduled pairs", "final comparison validation")
                       if item not in skipped)
        if not receipt_path.exists():
            refusal_doc = {"schema": "gamebloke.phase37-comparison-refusal/1",
                           "invocation_id": invocation, "status": "refused",
                           "created_utc": datetime.now(timezone.utc).isoformat(),
                           "attempted": attempted, "skipped": skipped, "reason": str(exc),
                           "owner_state_before": owner_before,
                           "evidence_files": evidence_file_inventory(run_dir)}
            try:
                write_atomic_json(receipt_path, refusal_doc)
            except Exception as write_exc:
                final_error = write_exc
    finally:
        try:
            shutil.rmtree(scratch)
        except OSError as exc:
            if final_error is None:
                final_error = CompareError("scratch-cleanup-failed", str(exc))
        if scratch.exists():
            final_error = CompareError("scratch-cleanup-failed", str(scratch))
    if final_error is None:
        try:
            verify_owner_fingerprint(owner_before, phase35)
            if not succeeded:
                refuse("comparison-refused", "full collection was refused; see retained refusal receipt")
            print(f"phase37: comparison ok receipt={receipt_path} sha256={phase35.sha_file(receipt_path)}")
        except Exception as exc:
            final_error = exc
    if final_error is not None:
        print(f"phase37: comparison refused receipt={receipt_path} reason={final_error}", file=sys.stderr)
        raise final_error
    return receipt_path


def validate_comparison_receipt(path: Path, phase35: Any, phase36: Any,
                                *, self_test: bool) -> None:
    if path.is_symlink() or not path.is_file():
        refuse("unsafe-receipt", "comparison receipt must be a regular file")
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(PHASE37_EVIDENCE.resolve(strict=True)) or resolved.name != "comparison.json":
        refuse("unsafe-receipt", "comparison receipt must be inside its exact Phase 37 evidence run")
    run_dir = resolved.parent
    invocation = run_dir.name.removeprefix("run-")
    if run_dir.name != "run-" + invocation or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[0-9a-f]{10}", invocation):
        refuse("wrong-invocation", "evidence directory name is malformed")
    raw = safe_regular(resolved, max_bytes=32_000_000, label="comparison receipt")
    try:
        doc = json.loads(raw)
    except json.JSONDecodeError as exc:
        refuse("comparison-malformed", str(exc))
    receipt, candidate, _profile = load_authorities(phase35, phase36)
    if doc.get("schema") == "gamebloke.phase37-comparison-refusal/1":
        refuse("comparison-refused", str(doc.get("reason", "incomplete comparison")))
    validate_comparison_payload(doc, receipt, candidate, phase35, run_dir)
    controls = comparison_validator_self_test(doc, receipt, candidate, phase35, run_dir) if self_test else {}
    digest = sha_bytes(raw)
    print("phase37: comparison receipt valid " + json.dumps({
        "path": str(resolved), "sha256": digest,
        "invocation_id": invocation, "perf04": doc["summary"]["perf04"],
        "self_test": controls,
    }, sort_keys=True))


PRIVATE_DEPENDENT_COMMANDS = frozenset({"preflight", "collect", "ci-selector-check", "validate"})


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
            refuse("private-evidence-missing",
                   f"private evidence missing: {path} (private/ is gitignored, so this route is "
                   "local-only and cannot run from a fresh clone)")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    preflight = sub.add_parser("preflight")
    preflight.add_argument("--self-test", action="store_true", required=True)
    collect = sub.add_parser("collect")
    collect.add_argument("--smoke", action="store_true")
    sub.add_parser("ci-selector-check",
                   help="build the baseline CI test targets and preview the exact selector file")
    validate = sub.add_parser("validate")
    validate.add_argument("--receipt", required=True, type=Path)
    validate.add_argument("--self-test", action="store_true")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command in PRIVATE_DEPENDENT_COMMANDS:
            require_private_evidence(ROOT)
        phase35, phase36 = modules()
        if args.command == "preflight":
            run_preflight_self_test(phase35, phase36)
        elif args.command == "collect" and args.smoke:
            collect_smoke(phase35, phase36)
        elif args.command == "collect":
            collect_comparison(phase35, phase36)
        elif args.command == "ci-selector-check":
            collect_ci_selection_check(phase35, phase36)
        elif args.command == "validate":
            validate_comparison_receipt(args.receipt, phase35, phase36,
                                        self_test=args.self_test)
        else:
            refuse("unsupported-command", str(args.command))
        return 0
    except Exception as exc:
        print(f"phase37: refused {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
