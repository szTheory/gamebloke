#!/usr/bin/env python3
"""Receipt-bound Phase 37 source reconstruction and Release comparison."""

from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.util
import json
import os
import platform
import re
import shutil
import signal
import shlex
import stat
import subprocess
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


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
                               source_head: str) -> dict[str, Any]:
    """Allow only the Phase 36 validated source-build fingerprint value to differ."""
    evidence: dict[str, Any] = {"allowed_difference": "GBL_LIBRETRO_BUILD_VERSION fingerprint value",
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
        if not left_values or not right_values or len(left_values) != len(right_values) or \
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
            "host": {"system": platform.system(), "release": platform.release(),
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    preflight = sub.add_parser("preflight")
    preflight.add_argument("--self-test", action="store_true", required=True)
    collect = sub.add_parser("collect")
    collect.add_argument("--smoke", action="store_true")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    phase35, phase36 = modules()
    try:
        if args.command == "preflight":
            run_preflight_self_test(phase35, phase36)
        elif args.command == "collect" and args.smoke:
            collect_smoke(phase35, phase36)
        else:
            refuse("full-collection-not-implemented", "full paired collection is added by the next plan task")
        return 0
    except Exception as exc:
        print(f"phase37: refused {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
