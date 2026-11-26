#!/usr/bin/env python3
"""Private, bounded admission and runner evidence for Phase 24.

The public CLI always uses the owner-approved ignored checkout storage and the
tracked logo authority. Tests may call the importable orchestration helpers
with an isolated ignored root and an in-memory logo digest for generated input.
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any


MAX_ROM_BYTES = 32 * 1024 * 1024
MIN_ROM_BYTES = 192
MAX_INPUT_BYTES = 16 * 1024
MAX_INPUT_LINE = 25
MAX_INPUT_EVENTS = 256
UINT64_MAX = (1 << 64) - 1
PROFILE_RELATIVE = "profiles/agb.json"
PROFILE_FIELDS = ("id", "profile_version", "boot", "bios_provider", "cart")
APPROVED_TITLES = {
    "mario-kart-super-circuit": "Mario Kart: Super Circuit",
    "warioware-inc": "WarioWare, Inc.",
    "hamtaro-ham-ham-heartbreak": "Hamtaro: Ham-Ham Heartbreak",
}
SAFE_REASONS = {
    "admitted": "metadata-valid",
    "candidate-missing": "candidate-missing",
    "candidate-identity": "candidate-binding",
    "runner-binding": "runner-binding",
    "profile-binding": "profile-binding",
    "input-binding": "input-binding",
    "output-boundary": "output-boundary",
    "permission-missing": "permission-missing",
    "storage-boundary": "storage-boundary",
    "timeline-invalid": "timeline-invalid",
    "ci-refused": "ci-refused",
    "watchdog": "host-watchdog",
    "result-invalid": "runner-result-invalid",
    "manifest-invalid": "manifest-invalid",
    "manifest-missing": "manifest-missing",
    "runner-error": "runner-error",
}


class RetailError(Exception):
    """A refusal with a stable, privacy-safe code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Admission:
    repo_root: Path
    private_root: Path
    manifest_path: Path
    manifest: dict[str, Any]
    selected_case: dict[str, Any] | None
    selected_case_id: str | None
    candidate_bytes: bytes | None
    input_bytes: bytes | None
    events: tuple[tuple[int, int], ...] | None
    canonical_input_sha256: str | None
    runner_path: Path
    profile_sha256: str
    logo_sha256: str


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RetailError("manifest-invalid")
        result[key] = value
    return result


def _json_load(data: bytes) -> Any:
    try:
        return json.loads(
            data.decode("utf-8"),
            object_pairs_hook=_strict_object,
            parse_constant=lambda _value: (_ for _ in ()).throw(
                RetailError("manifest-invalid")
            ),
        )
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise RetailError("manifest-invalid") from exc


def _repo_root(script_path: Path | None = None) -> Path:
    candidate = (script_path or Path(__file__)).resolve().parent.parent
    try:
        result = subprocess.run(
            ["git", "-C", str(candidate), "rev-parse", "--show-toplevel"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
            text=True,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RetailError("storage-boundary") from exc
    if result.returncode != 0:
        raise RetailError("storage-boundary")
    root = Path(result.stdout.strip()).resolve()
    if root != candidate:
        raise RetailError("storage-boundary")
    return root


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[bytes]:
    try:
        return subprocess.run(
            ["git", "-C", str(root), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RetailError("storage-boundary") from exc


def _relative(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError as exc:
        raise RetailError("storage-boundary") from exc


def _contained_path(
    root: Path,
    raw: str,
    *,
    must_exist: bool,
    kind: str,
    ignored: bool = True,
) -> Path:
    if not isinstance(raw, str) or not raw or "\x00" in raw:
        raise RetailError("storage-boundary")
    relative = PurePosixPath(raw)
    if relative.is_absolute() or any(part in ("", ".", "..") for part in relative.parts):
        raise RetailError("storage-boundary")
    path = root.joinpath(*relative.parts)
    if not path.is_absolute():
        raise RetailError("storage-boundary")
    # Reject symlinks in every existing component before resolving aliases.
    chain: list[Path] = []
    cursor = path
    while cursor != root:
        chain.append(cursor)
        cursor = cursor.parent
    for item in reversed(chain):
        try:
            metadata = item.lstat()
        except FileNotFoundError:
            if must_exist or item != path:
                if must_exist:
                    raise RetailError("candidate-missing")
                continue
            continue
        except OSError as exc:
            raise RetailError("storage-boundary") from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise RetailError("storage-boundary")
        if item == path and kind == "file" and not stat.S_ISREG(metadata.st_mode):
            raise RetailError("storage-boundary")
        if item == path and kind == "dir" and not stat.S_ISDIR(metadata.st_mode):
            raise RetailError("output-boundary")
        if item == path and stat.S_ISREG(metadata.st_mode) and metadata.st_nlink > 1:
            raise RetailError("storage-boundary")
    try:
        resolved = path.resolve(strict=must_exist)
        resolved.relative_to(root.resolve(strict=True))
    except (OSError, ValueError) as exc:
        raise RetailError("storage-boundary") from exc
    if ignored:
        relative_repo = _relative(path, root)
        tracked = _git(root, "ls-files", "-z", "--", relative_repo)
        if tracked.returncode != 0 or tracked.stdout:
            raise RetailError("storage-boundary")
        ignored_result = _git(
            root, "check-ignore", "--no-index", "-q", "--", relative_repo
        )
        if ignored_result.returncode != 0:
            raise RetailError("storage-boundary")
    return resolved


def _bounded_read(path: Path, maximum: int, *, minimum: int = 0) -> bytes:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags)
    except OSError as exc:
        if exc.errno == errno.ENOENT:
            raise RetailError("candidate-missing") from exc
        raise RetailError("storage-boundary") from exc
    try:
        before = os.fstat(descriptor)
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_nlink != 1
            or before.st_size < minimum
            or before.st_size > maximum
        ):
            raise RetailError("candidate-identity")
        chunks: list[bytes] = []
        remaining = maximum + 1
        while remaining:
            block = os.read(descriptor, min(remaining, 1024 * 1024))
            if not block:
                break
            chunks.append(block)
            remaining -= len(block)
        data = b"".join(chunks)
        after = os.fstat(descriptor)
        if (
            len(data) < minimum
            or len(data) > maximum
            or len(data) != before.st_size
            or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns)
            != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)
        ):
            raise RetailError("candidate-identity")
        return data
    finally:
        os.close(descriptor)


def _cache_values(build_root: Path) -> dict[str, str]:
    cache = build_root / "CMakeCache.txt"
    try:
        data = _bounded_read(cache, 4 * 1024 * 1024, minimum=1).decode("utf-8")
    except (UnicodeDecodeError, RetailError) as exc:
        raise RetailError("runner-binding") from exc
    result: dict[str, str] = {}
    for line in data.splitlines():
        match = re.fullmatch(r"([^:#]+):[^=]+=([^\r\n]*)", line)
        if match:
            result[match.group(1)] = match.group(2)
    return result


def _source_inputs_sha256(root: Path) -> str:
    candidates: set[Path] = {
        root / "CMakeLists.txt",
        root / PROFILE_RELATIVE,
        root / "tests/signatures/logo.sha256",
    }
    for directory in (root / "src", root / "runner", root / "include/gamebloke",
                      root / "cmake", root / "tests/fixtures"):
        if not directory.is_dir() or directory.is_symlink():
            raise RetailError("runner-binding")
        candidates.update(
            path for path in directory.rglob("*")
            if path.suffix in {".c", ".h", ".cmake", ".json", ".md"}
        )
    for directory in (root / "contracts", root / "registry"):
        if not directory.is_dir() or directory.is_symlink():
            raise RetailError("runner-binding")
        candidates.update(path for path in directory.rglob("*.json") if path.is_file())
    digest = hashlib.sha256(b"gamebloke-retail-build-source-1\0")
    for path in sorted(candidates, key=lambda item: item.relative_to(root).as_posix()):
        if path.is_symlink() or not path.is_file():
            raise RetailError("runner-binding")
        relative = path.relative_to(root).as_posix().encode("utf-8")
        data = _bounded_read(path, 16 * 1024 * 1024)
        digest.update(len(relative).to_bytes(4, "little"))
        digest.update(relative)
        digest.update(len(data).to_bytes(8, "little"))
        digest.update(data)
    return digest.hexdigest()


def _build_binding(root: Path, runner_path: Path) -> dict[str, Any]:
    if not runner_path.is_file() or runner_path.is_symlink():
        raise RetailError("runner-binding")
    build_root = runner_path.parent
    values = _cache_values(build_root)
    configuration = values.get("CMAKE_BUILD_TYPE")
    compiler_meta = (
        build_root / "CMakeFiles" /
        f"{values.get('CMAKE_CACHE_MAJOR_VERSION', '')}."
        f"{values.get('CMAKE_CACHE_MINOR_VERSION', '')}."
        f"{values.get('CMAKE_CACHE_PATCH_VERSION', '')}" /
        "CMakeCCompiler.cmake"
    )
    try:
        compiler_text = _bounded_read(compiler_meta, 4 * 1024 * 1024).decode("utf-8")
    except (UnicodeDecodeError, RetailError) as exc:
        raise RetailError("runner-binding") from exc
    compiler_id_match = re.search(r'^set\(CMAKE_C_COMPILER_ID "([^"]+)"\)', compiler_text, re.M)
    compiler_version_match = re.search(
        r'^set\(CMAKE_C_COMPILER_VERSION "([^"]+)"\)', compiler_text, re.M
    )
    compiler_id = values.get("CMAKE_C_COMPILER_ID") or (
        compiler_id_match.group(1) if compiler_id_match else None
    )
    compiler_version = values.get("CMAKE_C_COMPILER_VERSION") or (
        compiler_version_match.group(1) if compiler_version_match else None
    )
    source_revision = _git(root, "rev-parse", "HEAD")
    if (
        configuration != "Release"
        or not compiler_id
        or not compiler_version
        or source_revision.returncode != 0
    ):
        raise RetailError("runner-binding")
    return {
        "source_revision": source_revision.stdout.decode("ascii").strip(),
        "source_inputs_sha256": _source_inputs_sha256(root),
        "configuration": configuration,
        "c_standard": "17",
        "compiler_id": compiler_id,
        "compiler_version": compiler_version,
        "runner_path": _relative(runner_path, root),
        "runner_sha256": _file_sha256(runner_path),
    }


def _profile_binding(root: Path, logo_override: str | None) -> tuple[str, str]:
    profile_path = _contained_path(
        root, PROFILE_RELATIVE, must_exist=True, kind="file", ignored=False
    )
    profile_bytes = _bounded_read(profile_path, 1024 * 1024, minimum=1)
    profile = _json_load(profile_bytes)
    expected = {
        "id": "agb",
        "profile_version": 16,
        "boot": "direct-start",
        "bios_provider": "none",
        "cart": {"kind": "rom-only"},
    }
    if not isinstance(profile, dict) or any(profile.get(k) != v for k, v in expected.items()):
        raise RetailError("profile-binding")
    logo_sha256 = logo_override or _tracked_logo_sha256(root)
    if not re.fullmatch(r"[0-9a-f]{64}", logo_sha256):
        raise RetailError("profile-binding")
    return _sha256(profile_bytes), logo_sha256


def _tracked_logo_sha256(root: Path) -> str:
    path = _contained_path(
        root, "tests/signatures/logo.sha256", must_exist=True, kind="file", ignored=False
    )
    try:
        lines = _bounded_read(path, 64 * 1024, minimum=1).decode("ascii").splitlines()
    except (UnicodeDecodeError, RetailError) as exc:
        raise RetailError("profile-binding") from exc
    matches = []
    for line in lines:
        fields = line.split()
        if len(fields) == 2 and fields[1] == "nintendo-logo-window":
            matches.append(fields[0])
    if len(matches) != 1 or not re.fullmatch(r"[0-9a-f]{64}", matches[0]):
        raise RetailError("profile-binding")
    return matches[0]


def _decimal(raw: str) -> int:
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9]+", raw):
        raise RetailError("timeline-invalid")
    value = int(raw)
    if value > UINT64_MAX:
        raise RetailError("timeline-invalid")
    return value


def _parse_timeline(data: bytes) -> tuple[tuple[int, int], ...]:
    if len(data) > MAX_INPUT_BYTES:
        raise RetailError("timeline-invalid")
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError as exc:
        raise RetailError("timeline-invalid") from exc
    events: list[tuple[int, int]] = []
    for raw_line in text.splitlines(keepends=True):
        line = raw_line[:-1] if raw_line.endswith("\n") else raw_line
        if line.endswith("\r"):
            line = line[:-1]
        if not line or len(line) > MAX_INPUT_LINE or not line.strip(" \t\r\v\f"):
            raise RetailError("timeline-invalid")
        if line.count(" ") != 1:
            raise RetailError("timeline-invalid")
        cycle_text, mask_text = line.split(" ")
        cycle = _decimal(cycle_text)
        mask = _decimal(mask_text)
        if mask > 0x03FF or (events and cycle < events[-1][0]):
            raise RetailError("timeline-invalid")
        events.append((cycle, mask))
        if len(events) > MAX_INPUT_EVENTS:
            raise RetailError("timeline-invalid")
    if text and not text.endswith("\n") and not events:
        raise RetailError("timeline-invalid")
    return tuple(events)


def _canonical_timeline_sha256(events: tuple[tuple[int, int], ...]) -> str:
    canonical = bytearray(b"gamebloke-input-timeline-1")
    for cycle, mask in events:
        canonical.extend(cycle.to_bytes(8, "little"))
        canonical.extend(mask.to_bytes(2, "little"))
    return _sha256(bytes(canonical))


def _manifest_object(path: Path) -> dict[str, Any]:
    try:
        data = _bounded_read(path, 2 * 1024 * 1024, minimum=1)
    except RetailError as exc:
        if not path.exists():
            raise RetailError("manifest-missing") from exc
        raise
    manifest = _json_load(data)
    if not isinstance(manifest, dict) or manifest.get("schema") != "gamebloke.retail-probe/1":
        raise RetailError("manifest-invalid")
    return manifest


def _exact_keys(value: Any, required: set[str]) -> bool:
    return isinstance(value, dict) and set(value) == required


def _validate_source(case: dict[str, Any], *, test_mode: bool) -> None:
    source = case.get("source")
    if not isinstance(source, dict):
        raise RetailError("permission-missing")
    if test_mode:
        valid = (
            source.get("kind") == "generated-for-local-test"
            and source.get("permitted_use") == ["local-test-only"]
            and source.get("reference") == "phase24-original-control"
        )
    else:
        valid = (
            source.get("kind") == "owner-approved"
            and source.get("permitted_use") == ["local-only"]
            and isinstance(source.get("reference"), str)
            and bool(source.get("reference"))
        )
    if not valid or not isinstance(source.get("revision"), (str, int)):
        raise RetailError("permission-missing")


def _validate_case_header(data: bytes, case: dict[str, Any], logo_sha256: str) -> None:
    expected = case.get("header")
    if not _exact_keys(expected, {"title_hex", "game_code_hex", "revision"}):
        raise RetailError("candidate-identity")
    title_hex = expected.get("title_hex")
    code_hex = expected.get("game_code_hex")
    revision = expected.get("revision")
    if (
        not isinstance(title_hex, str)
        or not re.fullmatch(r"[0-9a-fA-F]{24}", title_hex)
        or not isinstance(code_hex, str)
        or not re.fullmatch(r"[0-9A-Fa-f]{8}", code_hex)
        or not isinstance(revision, int)
        or isinstance(revision, bool)
        or not 0 <= revision <= 255
    ):
        raise RetailError("candidate-identity")
    try:
        expected_title = bytes.fromhex(title_hex)
        expected_code = bytes.fromhex(code_hex)
    except ValueError as exc:
        raise RetailError("candidate-identity") from exc
    actual_revision = data[0xBC]
    checksum = (-sum(data[0xA0:0xBD]) - 0x19) & 0xFF
    if (
        data[0xA0:0xAC] != expected_title
        or data[0xAC:0xB0] != expected_code
        or actual_revision != revision
        or data[0xBD] != checksum
        or _sha256(data[0x04:0xA0]) != logo_sha256
    ):
        raise RetailError("candidate-identity")


def _candidate_and_input(
    case: dict[str, Any], private_root: Path, logo_sha256: str, *, test_mode: bool
) -> tuple[bytes, bytes, tuple[tuple[int, int], ...], str]:
    _validate_source(case, test_mode=test_mode)
    if not isinstance(case.get("title"), str) or not case["title"]:
        raise RetailError("candidate-identity")
    if not isinstance(case.get("region"), str) or case["region"] != "USA":
        raise RetailError("candidate-identity")
    revision = case.get("revision")
    if not isinstance(revision, int) or isinstance(revision, bool) or revision != 0:
        raise RetailError("candidate-identity")
    backup = case.get("backup_device")
    if backup not in {"unknown", "none", "sram", "eeprom", "flash"}:
        raise RetailError("candidate-identity")
    candidate_path = _contained_path(
        private_root, case.get("image_path", ""), must_exist=True, kind="file"
    )
    image = _bounded_read(candidate_path, MAX_ROM_BYTES, minimum=MIN_ROM_BYTES)
    if len(image) % 2 != 0 or _sha256(image) != case.get("image_sha256"):
        raise RetailError("candidate-identity")
    _validate_case_header(image, case, logo_sha256)
    try:
        input_path = _contained_path(
            private_root, case.get("input_path", ""), must_exist=True, kind="file"
        )
    except RetailError as exc:
        if exc.code == "candidate-missing":
            raise RetailError("input-binding") from exc
        raise
    try:
        input_bytes = _bounded_read(input_path, MAX_INPUT_BYTES, minimum=0)
    except RetailError as exc:
        raise RetailError("input-binding") from exc
    if _sha256(input_bytes) != case.get("input_sha256"):
        raise RetailError("input-binding")
    events = _parse_timeline(input_bytes)
    budget = case.get("cycle_budget")
    if not isinstance(budget, str) or _decimal(budget) <= 0:
        raise RetailError("timeline-invalid")
    return image, input_bytes, events, _canonical_timeline_sha256(events)


def _case_table(manifest: dict[str, Any], *, test_mode: bool) -> dict[str, dict[str, Any]]:
    cases = manifest.get("cases")
    if not isinstance(cases, list) or not cases or len(cases) > 3:
        raise RetailError("manifest-invalid")
    result: dict[str, dict[str, Any]] = {}
    titles: set[str] = set()
    for case in cases:
        if not isinstance(case, dict):
            raise RetailError("manifest-invalid")
        case_id = case.get("id")
        if not isinstance(case_id, str) or not re.fullmatch(r"[a-z0-9-]{1,64}", case_id):
            raise RetailError("manifest-invalid")
        if case_id in result:
            raise RetailError("manifest-invalid")
        if test_mode:
            if case_id != "tracer" or case.get("title") != "Generated local tracer":
                raise RetailError("candidate-identity")
        else:
            expected_title = APPROVED_TITLES.get(case_id)
            if expected_title is None or case.get("title") != expected_title:
                raise RetailError("candidate-identity")
            if case.get("revision") != 0:
                raise RetailError("candidate-identity")
            titles.add(case["title"])
        result[case_id] = case
    if not test_mode and titles != set(APPROVED_TITLES.values()):
        raise RetailError("candidate-identity")
    return result


def _preflight(
    manifest_path: Path,
    *,
    repo_root: Path,
    private_root: Path,
    selected_case_id: str | None = None,
    test_logo_sha256: str | None = None,
    test_mode: bool = False,
) -> Admission:
    repo_root = repo_root.resolve(strict=True)
    private_root = private_root.resolve(strict=True)
    try:
        private_root.relative_to(repo_root)
    except ValueError as exc:
        raise RetailError("storage-boundary") from exc
    manifest_rel = _relative(manifest_path.absolute(), private_root)
    resolved_manifest = _contained_path(
        private_root, manifest_rel, must_exist=True, kind="file"
    )
    manifest = _manifest_object(resolved_manifest)
    if set(manifest) != {"schema", "build", "profile", "output_root", "cases"}:
        raise RetailError("manifest-invalid")

    runner_rel = manifest.get("build", {}).get("runner_path") if isinstance(manifest.get("build"), dict) else None
    runner_path = _contained_path(repo_root, runner_rel or "", must_exist=True, kind="file")
    actual_build = _build_binding(repo_root, runner_path)
    if manifest.get("build") != actual_build:
        raise RetailError("runner-binding")

    profile_sha256, logo_sha256 = _profile_binding(repo_root, test_logo_sha256)
    expected_profile = {
        "path": PROFILE_RELATIVE,
        "sha256": profile_sha256,
        "id": "agb",
        "profile_version": 16,
        "boot": "direct-start",
        "bios_provider": "none",
        "cart": {"kind": "rom-only"},
    }
    if manifest.get("profile") != expected_profile:
        raise RetailError("profile-binding")

    output_root_value = manifest.get("output_root", "")
    if not isinstance(output_root_value, str) or len(PurePosixPath(output_root_value).parts) != 1:
        raise RetailError("output-boundary")
    try:
        _contained_path(
            private_root, output_root_value, must_exist=False, kind="dir"
        )
    except RetailError as exc:
        raise RetailError("output-boundary") from exc
    cases = _case_table(manifest, test_mode=test_mode)
    if selected_case_id is not None:
        case = cases.get(selected_case_id)
        if case is None:
            raise RetailError("candidate-missing")
        selected = [(selected_case_id, case)]
    else:
        selected = list(cases.items())
    selected_case: dict[str, Any] | None = None
    candidate_bytes: bytes | None = None
    input_bytes: bytes | None = None
    events: tuple[tuple[int, int], ...] | None = None
    canonical_sha: str | None = None
    for case_id, candidate_case in selected:
        image, input_data, timeline, timeline_sha = _candidate_and_input(
            candidate_case, private_root, logo_sha256, test_mode=test_mode
        )
        if selected_case_id is not None:
            selected_case = candidate_case
            candidate_bytes = image
            input_bytes = input_data
            events = timeline
            canonical_sha = timeline_sha
    return Admission(
        repo_root=repo_root,
        private_root=private_root,
        manifest_path=resolved_manifest,
        manifest=manifest,
        selected_case=selected_case,
        selected_case_id=selected_case_id,
        candidate_bytes=candidate_bytes,
        input_bytes=input_bytes,
        events=events,
        canonical_input_sha256=canonical_sha,
        runner_path=runner_path,
        profile_sha256=profile_sha256,
        logo_sha256=logo_sha256,
    )


def _write_private(path: Path, data: bytes) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(path, flags, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
        view = memoryview(data)
        while view:
            written = os.write(descriptor, view)
            view = view[written:]
        os.fsync(descriptor)
    finally:
        os.close(descriptor)


def _native_status_exit_consistent(native: dict[str, Any], exit_code: int) -> bool:
    status = native.get("status")
    if status == "PASS":
        return exit_code == 0
    if status in {"GUEST_FAIL", "GUEST_STOP", "HARNESS_FAIL", "TIMEOUT",
                  "CANCELLED", "MISSING", "SKIPPED", "REFUSED"}:
        return exit_code == 1
    return False


def validate_native_result(
    native: Any,
    *,
    image_sha256: str,
    input_sha256: str,
    canonical_input_sha256: str,
    budget: int,
    exit_code: int,
) -> list[str]:
    """Validate runner fields while keeping mailbox status separate from scenes."""
    errors: list[str] = []
    if not isinstance(native, dict) or native.get("schema") != "gamebloke.result/1":
        return ["shape"]
    if not _native_status_exit_consistent(native, exit_code):
        errors.append("exit-status")
    fixture = native.get("fixture")
    claim = native.get("claim")
    if not isinstance(fixture, dict) or not isinstance(claim, dict):
        return errors + ["identity-shape"]
    ran = fixture.get("ran")
    if not isinstance(ran, bool):
        errors.append("ran-shape")
        ran = False
    status = native.get("status")
    guest_statuses = {"PASS", "GUEST_FAIL", "GUEST_STOP", "TIMEOUT"}
    nonrun_statuses = {"MISSING", "SKIPPED", "REFUSED"}
    if status in guest_statuses and ran is not True:
        errors.append("guest-status-without-run")
    if status in nonrun_statuses and ran is not False:
        errors.append("nonrun-status-ran")
    if ran and fixture.get("rom_sha256") != image_sha256:
        errors.append("image-binding")
    cart = claim.get("cart")
    if not isinstance(cart, dict) or (ran and cart.get("rom_sha256") != image_sha256):
        errors.append("claim-binding")
    timeline = claim.get("input_timeline")
    if ran:
        if (
            not isinstance(timeline, dict)
            or timeline.get("kind") != "script"
            or timeline.get("sha256") != canonical_input_sha256
        ):
            errors.append("timeline-binding")
    elif isinstance(timeline, dict) and timeline.get("kind") == "script" and timeline.get("sha256") != canonical_input_sha256:
        errors.append("timeline-binding")
    time_doc = native.get("time")
    if not isinstance(time_doc, dict):
        return errors + ["time-shape"]
    try:
        cycles = _decimal(time_doc.get("cycles"))
        instructions = _decimal(time_doc.get("instructions"))
        actual_budget = _decimal(time_doc.get("budget_cycles"))
    except RetailError:
        return errors + ["time-decimal"]
    if actual_budget != budget or cycles > budget or (ran and (instructions < 1 or cycles < 1)):
        errors.append("time-bound")
    if status == "TIMEOUT":
        if native.get("reason") != "cycle-budget" or native.get("termination") != "timeout":
            errors.append("timeout-relation")
    elif status == "PASS" and native.get("termination") != "mailbox-complete":
        errors.append("pass-relation")
    elif status in nonrun_statuses and not isinstance(native.get("reason"), str):
        errors.append("nonrun-reason")
    if status == "REFUSED" and not isinstance(native.get("refusal"), dict):
        errors.append("refusal-shape")
    semantic = native.get("semantic")
    if not isinstance(semantic, dict) or semantic.get("state") not in {
        "absent", "pending", "pass", "fail", "malformed"
    }:
        errors.append("semantic-shape")
    # The generic mailbox never supplies title-specific evidence.
    if native.get("title_evidence") or native.get("scene_confirmed") is True:
        errors.append("fabricated-scene")
    return errors


def canonical_observations(native: dict[str, Any]) -> dict[str, Any]:
    time_doc = native.get("time", {})
    phase10 = native.get("phase10")
    raw_video = native.get("raw_video")
    audio = native.get("audio")
    observations: dict[str, Any] = {
        "status": native.get("status"),
        "reason": native.get("reason"),
        "termination": native.get("termination"),
        "ran": (native.get("fixture") or {}).get("ran"),
        "rom_sha256": (native.get("fixture") or {}).get("rom_sha256"),
        "input_timeline": (native.get("claim") or {}).get("input_timeline"),
        "cycles": time_doc.get("cycles"),
        "instructions": time_doc.get("instructions"),
        "budget_cycles": time_doc.get("budget_cycles"),
        "semantic": native.get("semantic"),
    }
    if isinstance(phase10, dict):
        observations["phase10"] = {
            key: phase10.get(key)
            for key in ("observed", "line", "line_cycle", "machine_cycles",
                        "frame_started", "capture_state", "capture_reason")
            if key in phase10
        }
    if isinstance(raw_video, dict) and isinstance(raw_video.get("artifact"), dict):
        observations["raw_video_sha256"] = raw_video["artifact"].get("sha256")
    if isinstance(audio, dict) and isinstance(audio.get("artifact"), dict):
        observations["audio_sha256"] = audio["artifact"].get("sha256")
    return observations


def replay_equivalent(first: dict[str, Any], second: dict[str, Any]) -> bool:
    """Compare machine outcomes; deliberately exclude paths and wall time."""
    return canonical_observations(first) == canonical_observations(second)


def _confirmed_title_claim(value: Any, *, required_state: str) -> bool:
    if not isinstance(value, dict) or value.get("state") != required_state:
        return False
    if value.get("kind") not in {
        "project-semantic-signal", "raw-video-review", "human-visual-review",
        "validated-exception-trace",
    }:
        return False
    if not isinstance(value.get("evidence_sha256"), str) or not re.fullmatch(
        r"[0-9a-f]{64}", value["evidence_sha256"]
    ):
        return False
    observation = value.get("observation")
    attempts = value.get("attempt_ids")
    return (
        isinstance(observation, str)
        and bool(observation.strip())
        and isinstance(attempts, list)
        and len(attempts) >= 2
        and all(isinstance(item, str) and item for item in attempts)
        and len(set(attempts)) == len(attempts)
        and value.get("fresh_replays_match") is True
        and isinstance(value.get("input_binding"), dict)
        and all(
            isinstance(value["input_binding"].get(field), str)
            and re.fullmatch(r"[0-9a-f]{64}", value["input_binding"][field])
            for field in ("image_sha256", "input_timeline_sha256", "profile_sha256", "runner_sha256")
        )
    )


def route_disposition(primary: Any, alternate: Any = None) -> dict[str, Any]:
    """Decide whether current evidence supports a route or a gated fallback."""
    pending = {
        "status": "pending",
        "selected_route": None,
        "fallback_eligible": False,
        "scope_decision_required": False,
        "reason": "primary-evidence-incomplete",
    }
    if not isinstance(primary, dict) or primary.get("preflight_status") != "ADMITTED":
        pending["reason"] = "primary-not-admitted"
        return pending
    checkpoint = primary.get("checkpoint")
    if (
        _confirmed_title_claim(checkpoint, required_state="confirmed")
        and primary.get("scope_fit") == "in-scope"
    ):
        return {
            **pending,
            "status": "selected",
            "selected_route": "mario-kart-super-circuit",
            "reason": "primary-checkpoint-supported",
        }

    blocker = primary.get("blocker")
    if not _confirmed_title_claim(blocker, required_state="first-blocker"):
        return pending
    if blocker.get("scope_collision") != "v7.0-primary-endpoint":
        return pending

    pending.update(
        fallback_eligible=True,
        reason="primary-blocker-supports-fallback-probe",
    )
    if blocker.get("scope_expansion") in {"bios", "backup-device", "machine-profile", "broader-milestone"}:
        pending.update(
            status="owner-decision",
            scope_decision_required=True,
            reason="primary-blocker-requires-scope-decision",
        )
    if not isinstance(alternate, dict) or alternate.get("preflight_status") != "ADMITTED":
        return pending
    if not _confirmed_title_claim(
        alternate.get("target_checkpoint"), required_state="confirmed"
    ) or alternate.get("scope_fit") != "in-scope":
        return pending
    pending.update(
        status="selected",
        selected_route="warioware-inc",
        reason="alternate-target-supported",
    )
    return pending


def assess_stall(runs: list[dict[str, Any]]) -> dict[str, Any]:
    """Return a stall only with independent bounds and sampled machine evidence."""
    if len(runs) != 2:
        return {"state": "unknown", "reason": "two-runs-required"}
    a, b = runs
    if a.get("attempt_id") == b.get("attempt_id"):
        return {"state": "unknown", "reason": "fresh-attempts-required"}
    if a.get("cycle_budget") == b.get("cycle_budget"):
        return {"state": "unknown", "reason": "distinct-bounds-required"}
    binding_a = a.get("input_binding")
    binding_b = b.get("input_binding")
    if (
        not isinstance(binding_a, dict)
        or binding_a != binding_b
        or not all(
            isinstance(binding_a.get(field), str)
            and re.fullmatch(r"[0-9a-f]{64}", binding_a[field])
            for field in ("image_sha256", "input_timeline_sha256", "profile_sha256", "runner_sha256")
        )
    ):
        return {"state": "unknown", "reason": "matching-input-bindings-required"}
    samples_a = a.get("progress_samples")
    samples_b = b.get("progress_samples")
    interval = a.get("sample_interval_cycles")
    if (
        not isinstance(samples_a, list)
        or not isinstance(samples_b, list)
        or len(samples_a) < 2
        or len(samples_b) < 2
        or not isinstance(interval, int)
        or interval <= 0
        or b.get("sample_interval_cycles") != interval
    ):
        return {"state": "unknown", "reason": "machine-samples-unavailable"}
    if any(not isinstance(sample, dict) or not sample.get("witness") for sample in samples_a + samples_b):
        return {"state": "unknown", "reason": "meaningful-witness-required"}
    def unchanged(samples: list[dict[str, Any]], bound: int) -> bool:
        try:
            cycles = [_decimal(sample.get("cycle")) for sample in samples]
        except RetailError:
            return False
        if any(cycle > bound for cycle in cycles) or cycles != sorted(cycles):
            return False
        witnesses = [sample.get("witness") for sample in samples]
        if any(
            not isinstance(witness, str)
            or not re.fullmatch(
                r"(?:pc:[0-9a-fA-F]{8}|state-sha256:[0-9a-f]{64}|checkpoint:[A-Za-z0-9._-]{1,80})",
                witness,
            )
            for witness in witnesses
        ):
            return False
        return (
            cycles[-1] - cycles[0] >= interval
            and len(set(witnesses)) == 1
        )
    try:
        bound_a = int(a.get("cycle_budget"))
        bound_b = int(b.get("cycle_budget"))
    except (TypeError, ValueError):
        return {"state": "unknown", "reason": "invalid-cycle-bounds"}
    if bound_a <= 0 or bound_b <= 0:
        return {"state": "unknown", "reason": "invalid-cycle-bounds"}
    if unchanged(samples_a, bound_a) and unchanged(samples_b, bound_b):
        return {"state": "stall", "reason": "repeated-sampled-state",
                "sample_interval_cycles": interval}
    return {"state": "progress-or-unknown", "reason": "samples-changed"}


def classify_wrapper_outcome(
    native: Any,
    *,
    watchdog_expired: bool,
    validation_errors: list[str],
) -> dict[str, str]:
    """Keep host failure separate from the runner's exact native classification."""
    if watchdog_expired:
        return {"status": "HARNESS_FAIL", "reason": "host-watchdog"}
    if validation_errors or not isinstance(native, dict):
        return {"status": "HARNESS_FAIL", "reason": "runner-result-invalid"}
    status = native.get("status")
    if status not in {
        "PASS", "GUEST_FAIL", "GUEST_STOP", "HARNESS_FAIL", "TIMEOUT",
        "CANCELLED", "MISSING", "SKIPPED", "REFUSED",
    }:
        return {"status": "HARNESS_FAIL", "reason": "runner-result-invalid"}
    reason = native.get("reason")
    return {
        "status": status,
        "reason": reason if isinstance(reason, str) and reason else "bounded-result",
    }


def validate_receipt(receipt: Any, *, expected: dict[str, Any]) -> list[str]:
    """Validate the wrapper record against independently supplied bindings."""
    required = {
        "case_id", "image_sha256", "input_file_sha256", "canonical_input_sha256",
        "profile_sha256", "build", "cycle_budget",
    }
    if not isinstance(receipt, dict) or receipt.get("schema") != "gamebloke.retail-receipt/1":
        return ["receipt-shape"]
    if not isinstance(expected, dict) or set(expected) != required:
        return ["expected-binding-shape"]
    errors: list[str] = []
    admission = receipt.get("admission")
    host = receipt.get("host")
    wrapper = receipt.get("wrapper")
    native = receipt.get("runner")
    if not isinstance(admission, dict) or not isinstance(host, dict) or not isinstance(wrapper, dict):
        return ["receipt-section-shape"]
    if admission.get("state") != "ADMITTED":
        errors.append("admission-state")
    binding_fields = {
        "case_id": "case_id",
        "image_sha256": "image_sha256",
        "input_file_sha256": "input_file_sha256",
        "input_timeline_sha256": "canonical_input_sha256",
        "profile_sha256": "profile_sha256",
        "build": "build",
    }
    for receipt_field, expected_field in binding_fields.items():
        if admission.get(receipt_field) != expected[expected_field]:
            errors.append(f"binding:{expected_field}")
    if not isinstance(receipt.get("attempt_id"), str) or not receipt["attempt_id"]:
        errors.append("attempt-identity")
    source = admission.get("source")
    if not isinstance(source, dict) or source.get("permitted_use") not in (
        ["local-only"], ["local-test-only"]
    ):
        errors.append("permission-binding")
    if admission.get("backup_device") not in {"unknown", "none", "sram", "eeprom", "flash"}:
        errors.append("backup-device-binding")
    process_exit = host.get("process_exit")
    watchdog = host.get("watchdog_expired")
    if (process_exit is not None and (not isinstance(process_exit, int) or isinstance(process_exit, bool))) or not isinstance(watchdog, bool):
        errors.append("host-shape")
        process_exit = -1
    try:
        budget = _decimal(str(expected["cycle_budget"]))
    except RetailError:
        errors.append("expected-budget")
        budget = 0
    native_errors = ["watchdog"] if watchdog else validate_native_result(
        native,
        image_sha256=str(expected["image_sha256"]),
        input_sha256=str(expected["input_file_sha256"]),
        canonical_input_sha256=str(expected["canonical_input_sha256"]),
        budget=budget,
        exit_code=process_exit if isinstance(process_exit, int) else -1,
    )
    errors.extend(f"runner:{error}" for error in native_errors)
    expected_wrapper = classify_wrapper_outcome(
        native,
        watchdog_expired=watchdog if isinstance(watchdog, bool) else False,
        validation_errors=native_errors,
    )
    if wrapper.get("status") != expected_wrapper["status"] or wrapper.get("reason") != expected_wrapper["reason"]:
        errors.append("wrapper-outcome")
    if wrapper.get("validation_errors") != native_errors:
        errors.append("wrapper-validation-errors")
    if receipt.get("title_evidence") is not None:
        evidence = receipt.get("title_evidence")
        if not isinstance(evidence, dict):
            errors.append("title-evidence-shape")
        elif evidence.get("state") not in {"unavailable", "confirmed", "first-blocker"}:
            errors.append("title-evidence-state")
        elif evidence.get("state") in {"confirmed", "first-blocker"} and (
            evidence.get("kind") not in {"project-semantic-signal", "raw-video-review", "human-visual-review"}
            or not isinstance(evidence.get("evidence_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", evidence["evidence_sha256"])
        ):
            errors.append("title-evidence-unbound")
    if receipt.get("first_confirmed_checkpoint") is not None and receipt.get("title_evidence") is None:
        errors.append("checkpoint-without-title-evidence")
    if receipt.get("first_unmet_prerequisite") is not None and receipt.get("title_evidence") is None:
        errors.append("prerequisite-without-title-evidence")
    if receipt.get("confidence") not in {"none", "low", "medium", "high"}:
        errors.append("confidence-state")
    return errors


def _run_admitted(
    admission: Admission,
    *,
    watchdog_seconds: float = 30.0,
    test_spawn_sentinel: Path | None = None,
) -> dict[str, Any]:
    case = admission.selected_case
    if case is None or admission.candidate_bytes is None or admission.input_bytes is None:
        raise RetailError("candidate-missing")
    output_path = _contained_path(
        admission.private_root,
        admission.manifest["output_root"],
        must_exist=False,
        kind="dir",
    )
    output_path.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(output_path, 0o700)
    if output_path.is_symlink() or not output_path.is_dir():
        raise RetailError("output-boundary")
    attempt = Path(tempfile.mkdtemp(prefix="attempt-", dir=output_path))
    os.chmod(attempt, 0o700)
    attempt_id = attempt.name.removeprefix("attempt-")
    image_path = attempt / "input.gba"
    input_path = attempt / "input.txt"
    _write_private(image_path, admission.candidate_bytes)
    _write_private(input_path, admission.input_bytes)
    if test_spawn_sentinel is not None:
        _write_private(test_spawn_sentinel, b"runner-started\n")
    image_sha = _sha256(admission.candidate_bytes)
    input_sha = _sha256(admission.input_bytes)
    budget = _decimal(case["cycle_budget"])
    started_at = time.monotonic()
    process = subprocess.Popen(
        [
            str(admission.runner_path),
            "--rom", str(image_path),
            "--cycles", str(budget),
            "--input-script", str(input_path),
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        close_fds=True,
        start_new_session=True,
    )
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=watchdog_seconds)
    except subprocess.TimeoutExpired:
        timed_out = True
        process.terminate()
        try:
            stdout, stderr = process.communicate(timeout=0.5)
        except subprocess.TimeoutExpired:
            process.kill()
            stdout, stderr = process.communicate(timeout=1.0)
    host_elapsed_ms = max(0, int((time.monotonic() - started_at) * 1000))
    _write_private(attempt / "runner.stdout.json", stdout)
    _write_private(attempt / "runner.stderr.log", stderr)
    native: Any = None
    try:
        native = _json_load(stdout)
    except RetailError:
        pass
    errors = validate_native_result(
        native,
        image_sha256=image_sha,
        input_sha256=input_sha,
        canonical_input_sha256=admission.canonical_input_sha256 or "",
        budget=budget,
        exit_code=process.returncode if process.returncode is not None else -1,
    ) if not timed_out else ["watchdog"]
    wrapper_outcome = classify_wrapper_outcome(
        native, watchdog_expired=timed_out, validation_errors=errors
    )
    wrapper_status = wrapper_outcome["status"]
    wrapper_reason = wrapper_outcome["reason"]
    receipt = {
        "schema": "gamebloke.retail-receipt/1",
        "attempt_id": attempt_id,
        "admission": {
            "state": "ADMITTED",
            "case_id": admission.selected_case_id,
            "title": case.get("title"),
            "region": case.get("region"),
            "revision": case.get("revision"),
            "source": case.get("source"),
            "backup_device": case.get("backup_device"),
            "image_sha256": image_sha,
            "input_file_sha256": input_sha,
            "input_timeline_sha256": admission.canonical_input_sha256,
            "profile_sha256": admission.profile_sha256,
            "build": admission.manifest.get("build"),
        },
        "host": {
            "process_exit": process.returncode,
            "watchdog_expired": timed_out,
            "elapsed_ms": host_elapsed_ms,
        },
        "wrapper": {"status": wrapper_status, "reason": wrapper_reason,
                    "validation_errors": errors},
        "runner": native,
        "title_evidence": None,
        "progress_assessment": {
            "state": "unknown",
            "reason": "runner-does-not-expose-interval-samples",
        },
        "first_confirmed_checkpoint": None,
        "first_unmet_prerequisite": None,
        "first_observed_stop": None if native is None else {
            "status": native.get("status"),
            "reason": native.get("reason"),
            "termination": native.get("termination"),
        },
        "confidence": "none",
    }
    expected_bindings = {
        "case_id": admission.selected_case_id,
        "image_sha256": image_sha,
        "input_file_sha256": input_sha,
        "canonical_input_sha256": admission.canonical_input_sha256,
        "profile_sha256": admission.profile_sha256,
        "build": admission.manifest.get("build"),
        "cycle_budget": budget,
    }
    receipt_errors = validate_receipt(receipt, expected=expected_bindings)
    receipt["receipt_validation_errors"] = receipt_errors
    if receipt_errors:
        receipt["wrapper"]["status"] = "HARNESS_FAIL"
        receipt["wrapper"]["reason"] = "runner-result-invalid"
    _write_private(
        attempt / "receipt.json",
        (json.dumps(receipt, sort_keys=True, separators=(",", ":")) + "\n").encode(),
    )
    receipt["private_receipt_path"] = str(attempt / "receipt.json")
    receipt["private_attempt_path"] = str(attempt)
    return receipt


def _test_run_case(
    manifest_path: Path,
    *,
    repo_root: Path,
    private_root: Path,
    case_id: str,
    logo_sha256: str,
    spawn_sentinel: Path,
    watchdog_seconds: float = 8.0,
) -> dict[str, Any]:
    """In-process generated-control seam; not exposed by the public CLI."""
    admission = _preflight(
        manifest_path,
        repo_root=repo_root,
        private_root=private_root,
        selected_case_id=case_id,
        test_logo_sha256=logo_sha256,
        test_mode=True,
    )
    return _run_admitted(
        admission,
        watchdog_seconds=watchdog_seconds,
        test_spawn_sentinel=spawn_sentinel,
    )


def _public_reason(code: str) -> str:
    return SAFE_REASONS.get(code, "preflight-refused")


def run_cli(argv: list[str], *, env: dict[str, str] | None = None) -> int:
    environment = os.environ if env is None else env
    if "CI" in environment:
        print("status=REFUSED reason=ci-refused")
        return 2
    parser = argparse.ArgumentParser(add_help=False)
    subparsers = parser.add_subparsers(dest="command", required=True)
    preflight_parser = subparsers.add_parser("preflight", add_help=False)
    preflight_parser.add_argument("--manifest", required=True)
    probe_parser = subparsers.add_parser("probe", add_help=False)
    probe_parser.add_argument("--manifest", required=True)
    probe_parser.add_argument("--case", required=True)
    try:
        args = parser.parse_args(argv)
        root = _repo_root()
        private_root = root / "private" / "owner-roms"
        # Resolve only the supplied manifest path; CI refusal happened above.
        manifest_path = Path(args.manifest)
        if not manifest_path.is_absolute():
            manifest_path = Path.cwd() / manifest_path
        if not private_root.is_dir() or private_root.is_symlink():
            raise RetailError("manifest-missing")
        private_root = private_root.resolve(strict=True)
        manifest_path = manifest_path.absolute()
        private_rel = _relative(manifest_path, private_root)
        if args.command == "preflight":
            _preflight(
                manifest_path,
                repo_root=root,
                private_root=private_root,
            )
            print("status=ADMITTED reason=metadata-valid")
            return 0
        admission = _preflight(
            manifest_path,
            repo_root=root,
            private_root=private_root,
            selected_case_id=args.case,
        )
        receipt = _run_admitted(admission)
        result_status = receipt["wrapper"]["status"]
        reason = "cycle-budget" if (
            result_status == "TIMEOUT"
            and isinstance(receipt.get("runner"), dict)
            and receipt["runner"].get("reason") == "cycle-budget"
        ) else (receipt["wrapper"]["reason"] if receipt["wrapper"]["reason"] in {
            "host-watchdog", "runner-result-invalid"
        } else "bounded-result")
        print(f"status={result_status} reason={reason}")
        return 0 if result_status == "PASS" else 1
    except RetailError as exc:
        code = exc.code
        status = "MISSING" if code in {"candidate-missing", "manifest-missing"} else "REFUSED"
        if code == "runner-binding" or code == "profile-binding":
            status = "REFUSED"
        print(f"status={status} reason={_public_reason(code)}")
        return 1
    except (OSError, ValueError, subprocess.SubprocessError):
        print("status=HARNESS_FAIL reason=runner-error")
        return 1


if __name__ == "__main__":
    raise SystemExit(run_cli(sys.argv[1:]))
