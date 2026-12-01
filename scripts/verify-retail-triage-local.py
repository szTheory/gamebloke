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
APPROVED_BINDINGS_FILENAME = "phase24-candidate-bindings.json"
PROFILE_FIELDS = ("id", "profile_version", "boot", "bios_provider", "cart")
APPROVED_TITLES = {
    "mario-kart-super-circuit": "Mario Kart: Super Circuit",
    "warioware-inc": "WarioWare, Inc.",
    "hamtaro-ham-ham-heartbreak": "Hamtaro: Ham-Ham Heartbreak",
}
# These header identities are fixed by the Phase 24 candidate-role decision.
# The manifest digest binds the selected file bytes to each preflight and run;
# the manifest cannot redefine which cartridge header belongs to a role.
APPROVED_HEADERS = {
    "mario-kart-super-circuit": {
        "title_hex": "4d4152494f204b4152540000",
        "game_code_hex": "414d4b45",
        "revision": 0,
    },
    "warioware-inc": {
        "title_hex": "574152494f57415245494e43",
        "game_code_hex": "415a5745",
        "revision": 0,
    },
    "hamtaro-ham-ham-heartbreak": {
        "title_hex": "48414d555441524f33000000",
        "game_code_hex": "41483345",
        "revision": 0,
    },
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
    "route-ineligible": "alternate-not-authorized",
    "probe-order": "probe-order-blocked",
}

PRIMARY_CASE_ID = "mario-kart-super-circuit"
ALTERNATE_CASE_ID = "warioware-inc"
HAMTARO_CASE_ID = "hamtaro-ham-ham-heartbreak"
INITIAL_GUEST_BOUND = 33_707_520
MAX_GUEST_BOUND = 252_806_400
TRACE_RECORD_CAPACITY = 4096
MAX_TRACE_EVIDENCE_BYTES = TRACE_RECORD_CAPACITY * 2048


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
    manifest_sha256: str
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


def _profile_binding(root: Path, logo_override: str | None = None) -> tuple[str, str]:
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


def _manifest_object_with_digest(path: Path) -> tuple[dict[str, Any], str]:
    try:
        data = _bounded_read(path, 2 * 1024 * 1024, minimum=1)
    except RetailError as exc:
        if not path.exists():
            raise RetailError("manifest-missing") from exc
        raise
    manifest = _json_load(data)
    if not isinstance(manifest, dict) or manifest.get("schema") != "gamebloke.retail-probe/1":
        raise RetailError("manifest-invalid")
    return manifest, _sha256(data)


def _manifest_object(path: Path) -> dict[str, Any]:
    return _manifest_object_with_digest(path)[0]


def _exact_keys(value: Any, required: set[str]) -> bool:
    return isinstance(value, dict) and set(value) == required


def _validate_source(case: dict[str, Any], *, test_mode: bool) -> None:
    source = case.get("source")
    if not isinstance(source, dict):
        raise RetailError("manifest-invalid")
    if test_mode:
        valid = (
            source.get("kind") == "generated-for-local-test"
            and source.get("permitted_use") == ["local-test-only"]
            and source.get("reference") == "phase24-original-control"
        )
    else:
        # These fields preserve provenance in the private receipt. They do not grant
        # permission: production admission is authorized separately by the fixed
        # candidate-role and gameplay-test/*.gba path policy below.
        valid = (
            isinstance(source.get("kind"), str)
            and bool(source.get("kind").strip())
            and source.get("permitted_use") == ["local-only"]
            and isinstance(source.get("reference"), str)
            and bool(source.get("reference").strip())
        )
    revision = source.get("revision")
    if (
        not valid
        or not isinstance(revision, (str, int))
        or isinstance(revision, bool)
        or (isinstance(revision, str) and not revision.strip())
    ):
        raise RetailError("manifest-invalid")


def _owner_gameplay_image_path(case: dict[str, Any]) -> str:
    """Return the owner-authorized direct .gba path for one approved role."""
    raw = case.get("image_path")
    if case.get("id") not in APPROVED_TITLES or not isinstance(raw, str):
        raise RetailError("permission-missing")
    relative = PurePosixPath(raw)
    if (
        raw != relative.as_posix()
        or len(relative.parts) != 2
        or relative.parts[0] != "gameplay-test"
        or relative.suffix != ".gba"
    ):
        raise RetailError("permission-missing")
    return raw


def _local_input_schedule_path(raw: Any) -> str:
    """Keep input reads inside the private text-schedule folder."""
    if not isinstance(raw, str):
        raise RetailError("permission-missing")
    relative = PurePosixPath(raw)
    if (
        raw != relative.as_posix()
        or len(relative.parts) != 2
        or relative.parts[0] != "inputs"
        or relative.suffix != ".txt"
    ):
        raise RetailError("permission-missing")
    return raw


def _approved_candidate_bindings(private_root: Path) -> dict[str, dict[str, Any]]:
    """Load the private, separately enrolled identities for the approved roles."""
    try:
        path = _contained_path(
            private_root,
            APPROVED_BINDINGS_FILENAME,
            must_exist=True,
            kind="file",
        )
        record = _read_private_json(path, maximum=64 * 1024)
    except RetailError as exc:
        if exc.code == "candidate-missing":
            raise RetailError("permission-missing") from exc
        raise
    if (
        set(record) != {"schema", "authority", "permitted_use", "roles"}
        or record.get("schema") != "gamebloke.phase24-candidate-bindings/1"
        or record.get("authority") != "owner-authorized-local-gba-phase24-scope"
        or record.get("permitted_use") != "local-only"
    ):
        raise RetailError("candidate-identity")
    roles = record.get("roles")
    if not isinstance(roles, dict) or set(roles) != set(APPROVED_HEADERS):
        raise RetailError("candidate-identity")
    result: dict[str, dict[str, Any]] = {}
    for case_id, expected_header in APPROVED_HEADERS.items():
        binding = roles.get(case_id)
        if not isinstance(binding, dict) or set(binding) != {
            "image_path", "image_sha256", "image_bytes", "header"
        }:
            raise RetailError("candidate-identity")
        image_path = binding.get("image_path")
        image_sha256 = binding.get("image_sha256")
        image_bytes = binding.get("image_bytes")
        if (
            not isinstance(image_path, str)
            or len(PurePosixPath(image_path).parts) != 2
            or PurePosixPath(image_path).parts[0] != "gameplay-test"
            or PurePosixPath(image_path).suffix != ".gba"
            or not isinstance(image_sha256, str)
            or not re.fullmatch(r"[0-9a-f]{64}", image_sha256)
            or not isinstance(image_bytes, int)
            or isinstance(image_bytes, bool)
            or image_bytes < MIN_ROM_BYTES
            or image_bytes > MAX_ROM_BYTES
            or image_bytes % 2 != 0
            or binding.get("header") != expected_header
        ):
            raise RetailError("candidate-identity")
        result[case_id] = binding
    return result


def _validate_case_header(
    data: bytes,
    case: dict[str, Any],
    logo_sha256: str,
    *,
    test_mode: bool,
) -> None:
    expected = case.get("header")
    if not test_mode:
        approved = APPROVED_HEADERS.get(case.get("id"))
        if approved is None or expected != approved:
            raise RetailError("candidate-identity")
        expected = approved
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
    if not isinstance(backup, str) or backup not in {
        "unknown", "none", "sram", "eeprom", "flash"
    }:
        raise RetailError("candidate-identity")
    trusted_binding: dict[str, Any] | None = None
    if test_mode:
        image_relative = case.get("image_path", "")
    else:
        image_relative = _owner_gameplay_image_path(case)
        trusted_binding = _approved_candidate_bindings(private_root).get(case["id"])
        if (
            trusted_binding is None
            or trusted_binding.get("image_path") != image_relative
            or trusted_binding.get("image_sha256") != case.get("image_sha256")
        ):
            raise RetailError("candidate-identity")
    candidate_path = _contained_path(
        private_root, image_relative, must_exist=True, kind="file"
    )
    image = _bounded_read(candidate_path, MAX_ROM_BYTES, minimum=MIN_ROM_BYTES)
    image_sha256 = _sha256(image)
    if (
        len(image) % 2 != 0
        or image_sha256 != case.get("image_sha256")
        or (
            trusted_binding is not None
            and (
                len(image) != trusted_binding.get("image_bytes")
                or image_sha256 != trusted_binding.get("image_sha256")
            )
        )
    ):
        raise RetailError("candidate-identity")
    _validate_case_header(image, case, logo_sha256, test_mode=test_mode)
    try:
        input_relative = (
            case.get("input_path", "")
            if test_mode
            else _local_input_schedule_path(case.get("input_path"))
        )
        input_path = _contained_path(
            private_root, input_relative, must_exist=True, kind="file"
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
            if (
                expected_title is None
                or case.get("title") != expected_title
                or case.get("header") != APPROVED_HEADERS.get(case_id)
            ):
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
    manifest, manifest_sha256 = _manifest_object_with_digest(resolved_manifest)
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
    output_root_path = PurePosixPath(output_root_value) if isinstance(output_root_value, str) else PurePosixPath(".")
    if (
        not isinstance(output_root_value, str)
        or not output_root_value
        or output_root_path.is_absolute()
        or any(part in {"", ".", ".."} for part in output_root_path.parts)
    ):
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
        manifest_sha256=manifest_sha256,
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


def _write_private_json(path: Path, value: dict[str, Any]) -> None:
    repo_root = _repo_root()
    parent_relative = _relative(path.parent.absolute(), repo_root)
    _contained_path(repo_root, parent_relative, must_exist=False, kind="dir")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(path.parent, 0o700)
    _contained_path(repo_root, parent_relative, must_exist=True, kind="dir")
    _contained_path(
        repo_root, _relative(path.absolute(), repo_root), must_exist=False, kind="file"
    )
    _write_private(
        path,
        (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode(),
    )


def _read_private_json(path: Path, *, maximum: int = 2 * 1024 * 1024) -> dict[str, Any]:
    try:
        raw = _bounded_read(path, maximum, minimum=1)
    except RetailError as exc:
        if not path.exists():
            raise RetailError("candidate-missing") from exc
        raise
    value = _json_load(raw)
    if not isinstance(value, dict):
        raise RetailError("manifest-invalid")
    return value


def _preflight_record_path(phase_dir: Path, case_id: str) -> Path:
    return phase_dir / "preflight" / f"{case_id}-{uuid.uuid4().hex}.json"


def _preflight_records(phase_dir: Path, case_id: str) -> list[dict[str, Any]]:
    directory = phase_dir / "preflight"
    if not directory.is_dir() or directory.is_symlink():
        return []
    records: list[dict[str, Any]] = []
    for path in sorted(directory.glob(f"{case_id}-*.json")):
        try:
            record = _read_private_json(path)
        except (OSError, RetailError):
            continue
        if not isinstance(record, dict):
            continue
        created_epoch = record.get("created_epoch")
        created_epoch_ns = record.get("created_epoch_ns")
        manifest_sha256 = record.get("manifest_sha256")
        if (
            record.get("schema") == "gamebloke.retail-preflight/1"
            and record.get("case_id") == case_id
            and isinstance(created_epoch, int)
            and not isinstance(created_epoch, bool)
            and created_epoch >= 0
            and isinstance(created_epoch_ns, int)
            and not isinstance(created_epoch_ns, bool)
            and created_epoch_ns >= 0
            and isinstance(manifest_sha256, str)
            and re.fullmatch(r"[0-9a-f]{64}", manifest_sha256)
            and isinstance(record.get("state"), str)
            and record.get("state") in {"ADMITTED", "MISSING", "REFUSED"}
        ):
            records.append(record)
    return records


def _latest_preflight(phase_dir: Path, case_id: str, manifest_sha256: str) -> dict[str, Any] | None:
    matching = [
        item for item in _preflight_records(phase_dir, case_id)
        if item.get("manifest_sha256") == manifest_sha256
    ]
    if not matching:
        return None
    return max(matching, key=lambda item: item["created_epoch_ns"])


def _native_status_exit_consistent(native: dict[str, Any], exit_code: int) -> bool:
    status = native.get("status")
    if not isinstance(status, str):
        return False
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
    if not isinstance(status, str):
        errors.append("status-shape")
        return errors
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
    if (
        not isinstance(semantic, dict)
        or not isinstance(semantic.get("state"), str)
        or semantic.get("state") not in {
        "absent", "pending", "pass", "fail", "malformed"
        }
    ):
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
    kind = value.get("kind")
    if not isinstance(kind, str) or kind not in {
        "raw-video-review", "human-visual-review", "validated-exception-trace",
    }:
        return False
    if kind == "validated-exception-trace" and required_state != "first-blocker":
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

    scope_expansion = blocker.get("scope_expansion")
    if isinstance(scope_expansion, str) and scope_expansion in {
        "bios", "backup-device", "machine-profile", "broader-milestone"
    }:
        return {
            **pending,
            "status": "owner-decision",
            "scope_decision_required": True,
            "reason": "primary-blocker-requires-scope-decision",
        }
    if scope_expansion is not None and (
        not isinstance(scope_expansion, str)
        or scope_expansion not in {"in-scope", "none"}
    ):
        return pending
    pending.update(
        fallback_eligible=True,
        reason="primary-blocker-supports-fallback-probe",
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


def scene_disposition(lane: Any) -> dict[str, Any]:
    """Classify Hamtaro independently; generic runner output is never a scene."""
    if not isinstance(lane, dict) or lane.get("preflight_status") != "ADMITTED":
        return {"state": "unverified", "reason": "hamtaro-not-admitted"}
    claim = lane.get("scene_claim")
    if not isinstance(claim, dict):
        return {"state": "unverified", "reason": "title-specific-evidence-absent"}
    state = claim.get("state")
    if state == "unavailable":
        pair = claim.get("frame_pair")
        if (
            isinstance(pair, dict)
            and isinstance(pair.get("before_sha256"), str)
            and re.fullmatch(r"[0-9a-f]{64}", pair["before_sha256"])
            and isinstance(pair.get("after_sha256"), str)
            and re.fullmatch(r"[0-9a-f]{64}", pair["after_sha256"])
            and claim.get("input_transition_bound") is True
        ):
            return {"state": "visual-review-pending", "reason": "scene-needs-visual-identification"}
        return {"state": "unverified", "reason": "meaningful-scene-observation-unavailable"}
    if state == "confirmed" and _confirmed_title_claim(claim, required_state="confirmed"):
        if (
            claim.get("target") == "post-name-entry-scene"
            and claim.get("input_received") is True
            and claim.get("name_submission_observed") is True
        ):
            return {"state": "confirmed", "reason": "post-name-entry-scene-supported"}
    if state == "first-blocker" and _confirmed_title_claim(claim, required_state="first-blocker"):
        if claim.get("target") == "first-reproducible-blocker":
            return {"state": "first-blocker", "reason": "first-blocker-supported"}
    return {"state": "unverified", "reason": "scene-claim-unsubstantiated"}


def handoff_disposition(
    route: Any,
    scene: Any,
    *,
    scope_decision: bool = False,
    route_verified: bool = False,
    scene_verified: bool = False,
) -> dict[str, Any]:
    """Ready only when both independent result lanes are evidence-supported."""
    if scope_decision or (isinstance(route, dict) and route.get("scope_decision_required")):
        return {"status": "owner-decision", "ready": False, "reason": "scope-decision-open"}
    if isinstance(route, dict) and route.get("status") == "owner-decision":
        return {"status": "owner-decision", "ready": False, "reason": "scope-decision-open"}
    if isinstance(scene, dict) and scene.get("state") == "visual-review-pending":
        return {"status": "scene-review-pending", "ready": False, "reason": "scene-interpretation-open"}
    if not route_verified:
        return {"status": "evidence-incomplete", "ready": False, "reason": "commercial-route-evidence-unverified"}
    if not scene_verified:
        return {"status": "evidence-incomplete", "ready": False, "reason": "hamtaro-evidence-unverified"}
    if not isinstance(route, dict) or route.get("status") != "selected":
        return {"status": "evidence-incomplete", "ready": False, "reason": "commercial-route-unresolved"}
    if not isinstance(scene, dict) or scene.get("state") not in {"confirmed", "first-blocker"}:
        return {"status": "evidence-incomplete", "ready": False, "reason": "hamtaro-scene-unresolved"}
    return {"status": "ready", "ready": True, "reason": "both-result-lanes-supported"}


def probe_order_allowed(
    case_id: str,
    *,
    primary_preflight_status: str | None,
    primary_attempt_present: bool,
    alternate_authorized: bool,
) -> bool:
    """Enforce the primary-first ordering while keeping Hamtaro independent."""
    if primary_preflight_status is not None and (
        not isinstance(primary_preflight_status, str)
        or primary_preflight_status not in {"ADMITTED", "MISSING", "REFUSED"}
    ):
        return False
    if case_id == PRIMARY_CASE_ID:
        return True
    if case_id == HAMTARO_CASE_ID:
        if primary_preflight_status in {"REFUSED", "MISSING"}:
            return True
        return primary_preflight_status == "ADMITTED" and primary_attempt_present
    if case_id == ALTERNATE_CASE_ID:
        return primary_preflight_status == "ADMITTED" and alternate_authorized
    return False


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
    if not isinstance(receipt, dict) or receipt.get("schema") != "gamebloke.retail-receipt/2":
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
    if not isinstance(admission.get("manifest_sha256"), str) or not re.fullmatch(
        r"[0-9a-f]{64}", admission["manifest_sha256"]
    ):
        errors.append("manifest-binding")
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
    backup_device = admission.get("backup_device")
    if not isinstance(backup_device, str) or backup_device not in {
        "unknown", "none", "sram", "eeprom", "flash"
    }:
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
            evidence.get("kind") not in {"raw-video-review", "human-visual-review", "validated-exception-trace"}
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
    watchdog_seconds: float = 90.0,
    trace_mask: int | None = None,
    capture_video: bool = False,
    capture_swi_context: bool = False,
    test_spawn_sentinel: Path | None = None,
) -> dict[str, Any]:
    case = admission.selected_case
    if case is None or admission.candidate_bytes is None or admission.input_bytes is None:
        raise RetailError("candidate-missing")
    try:
        current_manifest_sha256 = _file_sha256(admission.manifest_path)
    except OSError as exc:
        raise RetailError("manifest-invalid") from exc
    if current_manifest_sha256 != admission.manifest_sha256:
        raise RetailError("manifest-invalid")
    if capture_swi_context and (
        admission.selected_case_id != PRIMARY_CASE_ID
        or trace_mask != 4
        or capture_video
    ):
        raise RetailError("manifest-invalid")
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
    trace_path = attempt / "trace.jsonl"
    video_path = attempt / "frame.bgr555"
    _write_private(image_path, admission.candidate_bytes)
    _write_private(input_path, admission.input_bytes)
    if test_spawn_sentinel is not None:
        _write_private(test_spawn_sentinel, b"runner-started\n")
    image_sha = _sha256(admission.candidate_bytes)
    input_sha = _sha256(admission.input_bytes)
    budget = _decimal(case["cycle_budget"])
    started_at = time.monotonic()
    command = [
        str(admission.runner_path),
        "--rom", str(image_path),
        "--cycles", str(budget),
        "--input-script", str(input_path),
    ]
    if trace_mask is not None:
        command.extend((
            "--trace-mask", str(trace_mask),
            "--trace-capacity", str(TRACE_RECORD_CAPACITY),
            "--trace-output", str(trace_path),
        ))
    if capture_swi_context:
        command.append("--capture-swi-context")
    if capture_video:
        command.extend(("--video-output", str(video_path)))
    process = subprocess.Popen(
        command,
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
    artifacts: dict[str, Any] = {}
    for name, path in (("trace", trace_path), ("video", video_path)):
        if path.exists() and path.is_file() and not path.is_symlink():
            artifacts[name] = {"sha256": _file_sha256(path), "bytes": path.stat().st_size}
        elif (name == "trace" and trace_mask is not None) or (name == "video" and capture_video):
            artifacts[name] = {"state": "not-produced"}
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
        "schema": "gamebloke.retail-receipt/2",
        "attempt_id": attempt_id,
        "admission": {
            "state": "ADMITTED",
            "manifest_sha256": admission.manifest_sha256,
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
        "invocation": {
            "kind": "capture-replay" if trace_mask is not None or capture_video else "baseline",
            "trace_mask": trace_mask,
            "video_requested": capture_video,
            "swi_context_requested": capture_swi_context,
        },
        "capture_artifacts": artifacts,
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


def _save_preflight(
    phase_dir: Path,
    manifest_path: Path,
    case_id: str,
    *,
    admission: Admission | None,
    error: str | None,
) -> None:
    try:
        manifest_sha256 = (
            admission.manifest_sha256 if admission is not None
            else _file_sha256(manifest_path)
        )
    except OSError:
        manifest_sha256 = None
    created_epoch_ns = time.time_ns()
    record: dict[str, Any] = {
        "schema": "gamebloke.retail-preflight/1",
        "case_id": case_id,
        "manifest_sha256": manifest_sha256,
        "created_epoch": created_epoch_ns // 1_000_000_000,
        "created_epoch_ns": created_epoch_ns,
        "state": "ADMITTED" if admission is not None else (
            "MISSING" if error in {"candidate-missing", "manifest-missing"} else "REFUSED"
        ),
        "reason": error or "metadata-valid",
    }
    if admission is not None and admission.selected_case is not None:
        case = admission.selected_case
        record["binding"] = {
            "title": case.get("title"),
            "region": case.get("region"),
            "revision": case.get("revision"),
            "source": case.get("source"),
            "backup_device": case.get("backup_device"),
            "image_sha256": _sha256(admission.candidate_bytes or b""),
            "input_timeline_sha256": admission.canonical_input_sha256,
            "profile_sha256": admission.profile_sha256,
            "build": admission.manifest.get("build"),
        }
    _write_private_json(_preflight_record_path(phase_dir, case_id), record)


def _claim_matches_attempts(
    claim: Any,
    receipts: list[dict[str, Any]],
    *,
    expected_case: str,
    required_state: str = "first-blocker",
) -> bool:
    if not _confirmed_title_claim(claim, required_state=required_state):
        return False
    by_id = {item.get("attempt_id"): item for item in receipts}
    selected = [by_id.get(identifier) for identifier in claim["attempt_ids"]]
    if any(item is None for item in selected):
        return False
    bindings: list[dict[str, str]] = []
    for receipt in selected:
        admission = receipt.get("admission") or {}
        build = admission.get("build") or {}
        if admission.get("case_id") != expected_case:
            return False
        if receipt.get("host", {}).get("watchdog_expired") is not False:
            return False
        if receipt.get("wrapper", {}).get("status") in {"HARNESS_FAIL", "TIMEOUT"}:
            return False
        if not isinstance(receipt.get("runner"), dict):
            return False
        binding = {
            "image_sha256": admission.get("image_sha256"),
            "input_timeline_sha256": admission.get("input_timeline_sha256"),
            "profile_sha256": admission.get("profile_sha256"),
            "runner_sha256": build.get("runner_sha256"),
        }
        if any(not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value)
               for value in binding.values()):
            return False
        bindings.append(binding)
    if any(binding != claim.get("input_binding") for binding in bindings):
        return False
    return all(replay_equivalent(selected[0]["runner"], item["runner"]) for item in selected[1:])


def _claim_artifacts_match(
    claim: Any,
    *,
    phase_dir: Path,
    private_root: Path,
    receipts: list[dict[str, Any]] | None = None,
) -> bool:
    if not isinstance(claim, dict):
        return False
    evidence_path = claim.get("evidence_path")
    if isinstance(evidence_path, str):
        try:
            path = _contained_path(private_root, evidence_path, must_exist=True, kind="file")
            path.relative_to(phase_dir.resolve(strict=True))
        except (OSError, ValueError, RetailError):
            return False
        if claim.get("kind") == "validated-exception-trace":
            try:
                evidence = _bounded_read(path, MAX_TRACE_EVIDENCE_BYTES, minimum=1)
            except RetailError:
                return False
            if _sha256(evidence) != claim.get("evidence_sha256"):
                return False
            attempt_ids = claim.get("attempt_ids")
            if not isinstance(attempt_ids, list) or not _captured_trace_matches(
                evidence, attempt_ids, receipts or []
            ):
                return False
        elif _file_sha256(path) != claim.get("evidence_sha256"):
            return False
    pair = claim.get("frame_pair")
    if pair is not None:
        if not isinstance(pair, dict):
            return False
        for key in ("before_path", "after_path"):
            raw = pair.get(key)
            digest_key = "before_sha256" if key == "before_path" else "after_sha256"
            if not isinstance(raw, str):
                return False
            try:
                frame = _contained_path(private_root, raw, must_exist=True, kind="file")
                frame.relative_to(phase_dir.resolve(strict=True))
            except (OSError, ValueError, RetailError):
                return False
            if _file_sha256(frame) != pair.get(digest_key):
                return False
    return isinstance(evidence_path, str) or isinstance(pair, dict)


def _captured_trace_matches(
    data: bytes,
    attempt_ids: list[Any],
    receipts: list[dict[str, Any]],
) -> bool:
    """Require exception evidence to be byte-bound to a cited captured attempt."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    if not text.endswith("\n"):
        return False
    lines = text.splitlines()
    if not lines or len(lines) > TRACE_RECORD_CAPACITY:
        return False
    records: list[dict[str, Any]] = []
    try:
        for line in lines:
            record = _json_load(line.encode("utf-8"))
            if not isinstance(record, dict):
                return False
            records.append(record)
    except RetailError:
        return False
    if not all(record.get("category") == 4 for record in records):
        return False
    if not any(
        record.get("exception_kind") == 3
        and isinstance(record.get("opcode"), str)
        and re.fullmatch(r"0x[0-9a-fA-F]{8}", record["opcode"])
        for record in records
    ):
        return False

    digest = _sha256(data)
    cited = set(item for item in attempt_ids if isinstance(item, str))
    for receipt in receipts:
        if not isinstance(receipt, dict) or receipt.get("attempt_id") not in cited:
            continue
        invocation = receipt.get("invocation")
        captures = receipt.get("capture_artifacts")
        capture = captures.get("trace") if isinstance(captures, dict) else None
        native = receipt.get("runner")
        trace = native.get("trace") if isinstance(native, dict) else None
        if (
            not isinstance(invocation, dict)
            or invocation.get("trace_mask") != 4
            or not isinstance(capture, dict)
            or capture.get("sha256") != digest
            or capture.get("bytes") != len(data)
            or not isinstance(native, dict)
            or native.get("status") != "GUEST_STOP"
            or native.get("reason") != "no-bios-swi"
            or native.get("termination") != "no-bios-swi"
            or not isinstance(trace, dict)
            or trace.get("mask") != "4"
            or trace.get("complete") is not True
            or trace.get("emitted") is not True
            or trace.get("count") != str(len(records))
        ):
            continue
        return True
    return False


def _verify_attempt_directory(
    directory: Path,
    *,
    repo_root: Path,
    private_root: Path,
    manifest: dict[str, Any],
    case_id: str,
    expected_admission: Admission,
) -> tuple[dict[str, Any] | None, bool]:
    try:
        if (
            expected_admission.selected_case_id != case_id
            or expected_admission.manifest != manifest
            or expected_admission.manifest_sha256 != _file_sha256(expected_admission.manifest_path)
        ):
            return None, False
        _contained_path(private_root, _relative(directory, private_root),
                        must_exist=True, kind="dir")
        receipt_path = directory / "receipt.json"
        _contained_path(private_root, _relative(receipt_path, private_root),
                        must_exist=True, kind="file")
        receipt = _read_private_json(receipt_path)
        admission = receipt.get("admission") or {}
        case = _case_table(manifest, test_mode=False).get(case_id)
        if case is None or admission.get("case_id") != case_id:
            return receipt, False
        if receipt.get("attempt_id") != directory.name.removeprefix("attempt-"):
            return receipt, False
        if (
            admission.get("title") != case.get("title")
            or admission.get("source") != case.get("source")
            or admission.get("backup_device") != case.get("backup_device")
            or admission.get("region") != case.get("region")
            or admission.get("revision") != case.get("revision")
        ):
            return receipt, False
        _validate_source(case, test_mode=False)
        image = _bounded_read(directory / "input.gba", MAX_ROM_BYTES, minimum=MIN_ROM_BYTES)
        input_data = _bounded_read(directory / "input.txt", MAX_INPUT_BYTES, minimum=0)
        events = _parse_timeline(input_data)
        image_sha256 = _sha256(image)
        input_sha256 = _sha256(input_data)
        canonical_sha256 = _canonical_timeline_sha256(events)
        expected_build = _build_binding(repo_root, repo_root / manifest["build"]["runner_path"])
        profile_sha256, _ = _profile_binding(repo_root)
        current_case = expected_admission.selected_case
        current_image = expected_admission.candidate_bytes
        current_input = expected_admission.input_bytes
        if (
            current_case is None
            or current_image is None
            or current_input is None
            or current_case != case
            or image != current_image
            or input_data != current_input
            or image_sha256 != admission.get("image_sha256")
            or image_sha256 != case.get("image_sha256")
            or admission.get("manifest_sha256") != expected_admission.manifest_sha256
            or input_sha256 != admission.get("input_file_sha256")
            or input_sha256 != _sha256(current_input)
            or canonical_sha256 != admission.get("input_timeline_sha256")
            or canonical_sha256 != expected_admission.canonical_input_sha256
            or admission.get("profile_sha256") != profile_sha256
            or admission.get("profile_sha256") != expected_admission.profile_sha256
            or admission.get("build") != expected_build
            or admission.get("build") != expected_admission.manifest.get("build")
        ):
            return receipt, False
        try:
            budget = _decimal((receipt.get("runner") or {}).get("time", {}).get("budget_cycles"))
        except RetailError:
            return receipt, False
        expected = {
            "case_id": case_id,
            "image_sha256": image_sha256,
            "input_file_sha256": input_sha256,
            "canonical_input_sha256": canonical_sha256,
            "profile_sha256": profile_sha256,
            "build": expected_build,
            "cycle_budget": budget,
        }
        errors = validate_receipt(receipt, expected=expected)
        if errors or receipt.get("receipt_validation_errors") != []:
            return receipt, False
        native_path = directory / "runner.stdout.json"
        native = _read_private_json(native_path)
        if native != receipt.get("runner"):
            return receipt, False
        captures = receipt.get("capture_artifacts")
        if not isinstance(captures, dict):
            return receipt, False
        for name, filename in (("trace", "trace.jsonl"), ("video", "frame.bgr555")):
            artifact = captures.get(name)
            path = directory / filename
            if isinstance(artifact, dict) and "sha256" in artifact:
                if not path.is_file() or path.is_symlink() or _file_sha256(path) != artifact.get("sha256"):
                    return receipt, False
                if path.stat().st_size != artifact.get("bytes"):
                    return receipt, False
            elif path.exists():
                return receipt, False
        return receipt, True
    except (OSError, RetailError, KeyError, TypeError, ValueError):
        return None, False


def _verified_preflight(
    manifest_path: Path,
    *,
    repo_root: Path,
    private_root: Path,
    manifest: dict[str, Any],
    case_id: str,
) -> tuple[dict[str, Any] | None, Admission | None, bool]:
    manifest_sha256 = _file_sha256(manifest_path)
    record = _latest_preflight(manifest_path.parent, case_id, manifest_sha256)
    if (
        record is None
        or not isinstance(record.get("state"), str)
        or record.get("state") not in {"ADMITTED", "MISSING", "REFUSED"}
    ):
        return None, None, False
    if record.get("state") == "ADMITTED":
        try:
            admission = _preflight(
                manifest_path,
                repo_root=repo_root,
                private_root=private_root,
                selected_case_id=case_id,
            )
        except RetailError:
            return record, None, False
        case = admission.selected_case or {}
        binding = record.get("binding")
        expected = {
            "title": case.get("title"),
            "region": case.get("region"),
            "revision": case.get("revision"),
            "source": case.get("source"),
            "backup_device": case.get("backup_device"),
            "image_sha256": _sha256(admission.candidate_bytes or b""),
            "input_timeline_sha256": admission.canonical_input_sha256,
            "profile_sha256": admission.profile_sha256,
            "build": manifest.get("build"),
        }
        return record, admission, (
            binding == expected
            and record.get("reason") == "metadata-valid"
            and admission.manifest_sha256 == manifest_sha256
            and admission.manifest == manifest
        )
    reason = record.get("reason")
    if not isinstance(reason, str) or reason not in set(SAFE_REASONS) | {"metadata-valid"}:
        return record, None, False
    try:
        _preflight(
            manifest_path,
            repo_root=repo_root,
            private_root=private_root,
            selected_case_id=case_id,
        )
        return record, None, False
    except RetailError as exc:
        expected_state = "MISSING" if exc.code in {"candidate-missing", "manifest-missing"} else "REFUSED"
        return record, None, record.get("reason") == exc.code and record.get("state") == expected_state


def _verified_attempts(
    manifest_path: Path,
    *,
    repo_root: Path,
    private_root: Path,
    manifest: dict[str, Any],
    case_id: str,
    expected_admission: Admission | None,
) -> tuple[list[dict[str, Any]], bool]:
    if expected_admission is not None:
        try:
            if expected_admission.manifest_path.resolve(strict=True) != manifest_path.resolve(strict=True):
                return [], False
        except OSError:
            return [], False
    output_root = private_root / manifest.get("output_root", "")
    if not output_root.exists():
        return [], True
    try:
        _contained_path(private_root, _relative(output_root, private_root),
                        must_exist=True, kind="dir")
    except (OSError, RetailError):
        return [], False
    receipts: list[dict[str, Any]] = []
    valid = True
    for directory in output_root.glob("attempt-*"):
        if directory.is_symlink() or not directory.is_dir():
            valid = False
            continue
        try:
            _contained_path(private_root, _relative(directory, private_root),
                            must_exist=True, kind="dir")
            receipt = _read_private_json(directory / "receipt.json")
        except (OSError, RetailError):
            valid = False
            continue
        if (receipt.get("admission") or {}).get("case_id") != case_id:
            continue
        if expected_admission is None:
            valid = False
            continue
        checked, is_valid = _verify_attempt_directory(
            directory,
            repo_root=repo_root,
            private_root=private_root,
            manifest=manifest,
            case_id=case_id,
            expected_admission=expected_admission,
        )
        if not is_valid or checked is None:
            valid = False
        else:
            receipts.append(checked)
    return receipts, valid


def _read_decision(path: Path, *, private_root: Path, schema: str) -> dict[str, Any] | None:
    try:
        _contained_path(private_root, _relative(path, private_root),
                        must_exist=True, kind="file")
        value = _read_private_json(path)
    except (OSError, RetailError):
        if path.exists():
            raise RetailError("manifest-invalid")
        return None
    if value.get("schema") != schema:
        raise RetailError("manifest-invalid")
    return value


def _verify_claim(
    claim: Any,
    receipts: list[dict[str, Any]],
    *,
    required_state: str,
    case_id: str,
    phase_dir: Path,
    private_root: Path,
) -> bool:
    if not _claim_matches_attempts(
        claim, receipts, expected_case=case_id, required_state=required_state
    ):
        return False
    return _claim_artifacts_match(
        claim, phase_dir=phase_dir, private_root=private_root, receipts=receipts
    )


def _verify_scope_decision(
    scope: dict[str, Any] | None,
    primary_receipts: list[dict[str, Any]],
    alternate_receipts: list[dict[str, Any]],
    *,
    phase_dir: Path,
    private_root: Path,
) -> bool:
    if scope is None:
        return False
    trigger = scope.get("trigger")
    if not isinstance(trigger, str) or trigger not in {
        "bios", "backup-device", "machine-profile", "broader-milestone"
    }:
        raise RetailError("manifest-invalid")
    for field in ("observation", "nearest_checkpoint", "covered_behavior",
                  "uncovered_behavior", "owner_decision"):
        if not isinstance(scope.get(field), str) or not scope[field].strip():
            raise RetailError("manifest-invalid")
    case_id = scope.get("case_id")
    receipts = primary_receipts if case_id == PRIMARY_CASE_ID else (
        alternate_receipts if case_id == ALTERNATE_CASE_ID else []
    )
    if not _verify_claim(
        scope.get("claim"), receipts, required_state="first-blocker",
        case_id=case_id, phase_dir=phase_dir, private_root=private_root,
    ):
        raise RetailError("manifest-invalid")
    return True


def _lane_snapshot(
    manifest_path: Path,
    *,
    repo_root: Path,
    private_root: Path,
    manifest: dict[str, Any],
    case_id: str,
    require_attempt_if_admitted: bool = True,
) -> tuple[dict[str, Any] | None, list[dict[str, Any]], bool]:
    preflight, admission, preflight_valid = _verified_preflight(
        manifest_path,
        repo_root=repo_root,
        private_root=private_root,
        manifest=manifest,
        case_id=case_id,
    )
    receipts, attempts_valid = _verified_attempts(
        manifest_path,
        repo_root=repo_root,
        private_root=private_root,
        manifest=manifest,
        case_id=case_id,
        expected_admission=admission,
    )
    if preflight is None:
        return None, receipts, False
    if require_attempt_if_admitted and preflight.get("state") == "ADMITTED" and not receipts:
        attempts_valid = False
    if preflight.get("state") != "ADMITTED" and receipts:
        attempts_valid = False
    return preflight, receipts, preflight_valid and attempts_valid


def _verified_route(
    manifest_path: Path,
    *,
    repo_root: Path,
    private_root: Path,
    manifest: dict[str, Any],
    primary_preflight: dict[str, Any] | None,
    primary_receipts: list[dict[str, Any]],
    alternate_preflight: dict[str, Any] | None,
    alternate_receipts: list[dict[str, Any]],
) -> tuple[dict[str, Any], bool]:
    decision = _read_decision(
        manifest_path.parent / "decisions" / "route.json",
        private_root=private_root,
        schema="gamebloke.retail-route/1",
    )
    if decision is None:
        state = primary_preflight.get("state") if primary_preflight else None
        return route_disposition({"preflight_status": state}), True
    primary = decision.get("primary")
    if not isinstance(primary, dict) or primary.get("preflight_status") != (
        primary_preflight or {}
    ).get("state"):
        return route_disposition({}), False
    valid = True
    checkpoint = primary.get("checkpoint")
    blocker = primary.get("blocker")
    if checkpoint is not None:
        valid = valid and _verify_claim(
            checkpoint, primary_receipts, required_state="confirmed",
            case_id=PRIMARY_CASE_ID, phase_dir=manifest_path.parent,
            private_root=private_root,
        )
    if blocker is not None:
        valid = valid and _verify_claim(
            blocker, primary_receipts, required_state="first-blocker",
            case_id=PRIMARY_CASE_ID, phase_dir=manifest_path.parent,
            private_root=private_root,
        )
    alternate = decision.get("alternate")
    if alternate is not None:
        if not isinstance(alternate, dict) or alternate.get("preflight_status") != (
            alternate_preflight or {}
        ).get("state"):
            valid = False
        elif alternate.get("target_checkpoint") is not None:
            valid = valid and _verify_claim(
                alternate["target_checkpoint"], alternate_receipts,
                required_state="confirmed", case_id=ALTERNATE_CASE_ID,
                phase_dir=manifest_path.parent, private_root=private_root,
            )
    elif alternate_receipts:
        valid = False
    if not valid:
        return route_disposition({}), False
    result = route_disposition(primary, alternate)
    if result.get("fallback_eligible") and alternate is not None:
        if alternate.get("preflight_status") == "ADMITTED" and not alternate_receipts:
            return {**result, "status": "pending", "selected_route": None,
                    "reason": "alternate-evidence-incomplete"}, True
    return result, True


def _verified_scene(
    manifest_path: Path,
    *,
    private_root: Path,
    hamtaro_preflight: dict[str, Any] | None,
    hamtaro_receipts: list[dict[str, Any]],
) -> tuple[dict[str, Any], bool]:
    record = _read_decision(
        manifest_path.parent / "decisions" / "hamtaro.json",
        private_root=private_root,
        schema="gamebloke.retail-scene/1",
    )
    if record is None:
        return scene_disposition({
            "preflight_status": (hamtaro_preflight or {}).get("state")
        }), hamtaro_preflight is not None
    if record.get("preflight_status") != (hamtaro_preflight or {}).get("state"):
        return scene_disposition({}), False
    claim = record.get("scene_claim")
    if claim is not None:
        state = claim.get("state") if isinstance(claim, dict) else None
        if state in {"confirmed", "first-blocker"}:
            if not _verify_claim(
                claim,
                hamtaro_receipts,
                required_state=state,
                case_id=HAMTARO_CASE_ID,
                phase_dir=manifest_path.parent,
                private_root=private_root,
            ):
                return scene_disposition({}), False
        elif state == "unavailable":
            if not _claim_artifacts_match(
                claim, phase_dir=manifest_path.parent, private_root=private_root
            ):
                return scene_disposition({}), False
        else:
            return scene_disposition({}), False
    lane = {
        "preflight_status": record.get("preflight_status"),
        "scene_claim": claim,
    }
    return scene_disposition(lane), True


def _verify_cli(
    args: argparse.Namespace,
    *,
    root: Path,
    private_root: Path,
    manifest_path: Path,
) -> int:
    try:
        manifest = _manifest_object(manifest_path)
        _case_table(manifest, test_mode=False)
        primary_pre, primary_receipts, primary_valid = _lane_snapshot(
            manifest_path, repo_root=root, private_root=private_root,
            manifest=manifest, case_id=PRIMARY_CASE_ID,
        )
        hamtaro_pre, hamtaro_receipts, hamtaro_valid = _lane_snapshot(
            manifest_path, repo_root=root, private_root=private_root,
            manifest=manifest, case_id=HAMTARO_CASE_ID,
        )
        alternate_pre, alternate_receipts, alternate_valid = _lane_snapshot(
            manifest_path, repo_root=root, private_root=private_root,
            manifest=manifest, case_id=ALTERNATE_CASE_ID,
            require_attempt_if_admitted=False,
        )
        route, route_valid = _verified_route(
            manifest_path,
            repo_root=root,
            private_root=private_root,
            manifest=manifest,
            primary_preflight=primary_pre,
            primary_receipts=primary_receipts,
            alternate_preflight=alternate_pre,
            alternate_receipts=alternate_receipts,
        )
        scene, scene_valid = _verified_scene(
            manifest_path,
            private_root=private_root,
            hamtaro_preflight=hamtaro_pre,
            hamtaro_receipts=hamtaro_receipts,
        )
        if args.case == "primary":
            valid = primary_valid and route_valid
            if not valid:
                print("status=HARNESS_FAIL reason=private-evidence-invalid")
                return 1
            if primary_pre and primary_pre.get("state") != "ADMITTED":
                print("status=REFUSED reason=preflight-refused")
                return 0
            if route.get("status") == "owner-decision":
                print("status=OWNER_DECISION reason=scope-decision-open")
            elif route.get("status") == "selected":
                print("status=EVIDENCE_VERIFIED reason=route-supported")
            else:
                print("status=EVIDENCE_INCOMPLETE reason=primary-evidence-incomplete")
            return 0
        if args.case == "hamtaro":
            if not hamtaro_valid or not scene_valid:
                print("status=HARNESS_FAIL reason=private-evidence-invalid")
                return 1
            if hamtaro_pre and hamtaro_pre.get("state") != "ADMITTED":
                print("status=REFUSED reason=preflight-refused")
            elif scene.get("state") in {"confirmed", "first-blocker"}:
                print("status=EVIDENCE_VERIFIED reason=scene-or-blocker-supported")
            elif scene.get("state") == "visual-review-pending":
                print("status=SCENE_REVIEW_REQUIRED reason=scene-interpretation-open")
            else:
                print("status=EVIDENCE_INCOMPLETE reason=scene-evidence-gap")
            return 0

        preflights = (primary_pre, alternate_pre, hamtaro_pre)
        preflights_valid = all(item is not None for item in preflights)
        attempts_valid = primary_valid and alternate_valid and hamtaro_valid
        scope = _read_decision(
            manifest_path.parent / "decisions" / "scope.json",
            private_root=private_root,
            schema="gamebloke.retail-scope/1",
        )
        scope_pending = _verify_scope_decision(
            scope, primary_receipts, alternate_receipts,
            phase_dir=manifest_path.parent, private_root=private_root,
        )
        route_scope = bool(route.get("scope_decision_required"))
        if route_scope and not scope_pending:
            raise RetailError("manifest-invalid")
        handoff = handoff_disposition(
            route,
            scene,
            scope_decision=scope_pending,
            route_verified=route_valid,
            scene_verified=scene_valid,
        )
        report = {
            "schema": "gamebloke.retail-handoff/1",
            "status": handoff["status"],
            "reason": handoff["reason"],
            "route": route,
            "scene": scene,
            "scope_decision_required": scope_pending or route_scope,
            "created_epoch": int(time.time()),
        }
        _write_private_json(
            manifest_path.parent / "decisions" / f"handoff-{uuid.uuid4().hex}.json",
            report,
        )
        if not preflights_valid or not attempts_valid or not route_valid or not scene_valid:
            print("status=HARNESS_FAIL reason=private-evidence-invalid")
            return 1
        public_status = {
            "ready": "READY",
            "owner-decision": "OWNER_DECISION",
            "scene-review-pending": "SCENE_REVIEW_REQUIRED",
            "evidence-incomplete": "EVIDENCE_INCOMPLETE",
        }.get(handoff["status"], "HARNESS_FAIL")
        print(f"status={public_status} reason={handoff['reason']}")
        return 0
    except RetailError as exc:
        print(f"status=HARNESS_FAIL reason={_public_reason(exc.code)}")
        return 1
    except (OSError, ValueError, subprocess.SubprocessError):
        print("status=HARNESS_FAIL reason=runner-error")
        return 1


def _alternate_gate(
    manifest_path: Path,
    private_root: Path,
    manifest: dict[str, Any],
) -> bool:
    decision_path = manifest_path.parent / "decisions" / "route.json"
    try:
        _contained_path(private_root, _relative(decision_path, private_root),
                        must_exist=True, kind="file")
        decision = _read_private_json(decision_path)
    except (OSError, RetailError):
        return False
    if decision.get("schema") != "gamebloke.retail-route/1":
        return False
    primary = decision.get("primary")
    if not isinstance(primary, dict) or primary.get("preflight_status") != "ADMITTED":
        return False
    try:
        preflight, current, preflight_valid = _verified_preflight(
            manifest_path,
            repo_root=_repo_root(),
            private_root=private_root,
            manifest=manifest,
            case_id=PRIMARY_CASE_ID,
        )
    except (OSError, RetailError):
        return False
    if not preflight_valid or preflight is None or current is None:
        return False
    if preflight.get("state") != "ADMITTED":
        return False
    attempts, attempts_valid = _verified_attempts(
        manifest_path,
        repo_root=_repo_root(),
        private_root=private_root,
        manifest=manifest,
        case_id=PRIMARY_CASE_ID,
        expected_admission=current,
    )
    if not attempts_valid:
        return False
    if not _verify_claim(
        primary.get("blocker"),
        attempts,
        required_state="first-blocker",
        case_id=PRIMARY_CASE_ID,
        phase_dir=manifest_path.parent,
        private_root=private_root,
    ):
        return False
    case = current.selected_case
    if case is None or case.get("title") != APPROVED_TITLES[PRIMARY_CASE_ID]:
        return False
    result = route_disposition(primary)
    return bool(result.get("fallback_eligible") and not result.get("scope_decision_required"))


def _probe_order_allowed(
    manifest_path: Path,
    private_root: Path,
    manifest: dict[str, Any],
    case_id: str,
) -> bool:
    manifest_sha256 = _file_sha256(manifest_path)
    primary_preflight = _latest_preflight(manifest_path.parent, PRIMARY_CASE_ID, manifest_sha256)
    primary_state = primary_preflight.get("state") if primary_preflight else None
    if primary_state is not None and (
        not isinstance(primary_state, str)
        or primary_state not in {"ADMITTED", "MISSING", "REFUSED"}
    ):
        return False
    primary_attempt_present = False
    if primary_state in {"ADMITTED", "MISSING", "REFUSED"}:
        try:
            _preflight_record, current, preflight_valid = _verified_preflight(
                manifest_path,
                repo_root=_repo_root(),
                private_root=private_root,
                manifest=manifest,
                case_id=PRIMARY_CASE_ID,
            )
            if primary_state in {"MISSING", "REFUSED"} and not preflight_valid:
                return False
            if primary_state == "ADMITTED" and preflight_valid and current is not None:
                attempts, attempts_valid = _verified_attempts(
                    manifest_path,
                    repo_root=_repo_root(),
                    private_root=private_root,
                    manifest=manifest,
                    case_id=PRIMARY_CASE_ID,
                    expected_admission=current,
                )
                primary_attempt_present = attempts_valid and bool(attempts)
        except (OSError, RetailError, KeyError, TypeError, ValueError):
            return False
    alternate_authorized = (
        _alternate_gate(manifest_path, private_root, manifest)
        if case_id == ALTERNATE_CASE_ID
        else False
    )
    return probe_order_allowed(
        case_id,
        primary_preflight_status=primary_state,
        primary_attempt_present=primary_attempt_present,
        alternate_authorized=alternate_authorized,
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
    preflight_parser.add_argument("--case")
    probe_parser = subparsers.add_parser("probe", add_help=False)
    probe_parser.add_argument("--manifest", required=True)
    probe_parser.add_argument("--case", required=True)
    probe_parser.add_argument("--trace-mask", type=int)
    probe_parser.add_argument("--capture-video", action="store_true")
    probe_parser.add_argument("--capture-swi-context", action="store_true")
    verify_parser = subparsers.add_parser("verify", add_help=False)
    verify_parser.add_argument("--manifest", required=True)
    verify_parser.add_argument("--case", required=True, choices=("primary", "hamtaro", "handoff"))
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
            manifest = _manifest_object(manifest_path)
            cases = _case_table(manifest, test_mode=False)
            case_ids = [args.case] if args.case else list(cases)
            outcomes: list[bool] = []
            for case_id in case_ids:
                admission: Admission | None = None
                error: str | None = None
                try:
                    admission = _preflight(
                        manifest_path,
                        repo_root=root,
                        private_root=private_root,
                        selected_case_id=case_id,
                    )
                except RetailError as exc:
                    error = exc.code
                _save_preflight(
                    manifest_path.parent,
                    manifest_path,
                    case_id,
                    admission=admission,
                    error=error,
                )
                outcomes.append(admission is not None)
            if all(outcomes):
                print("status=ADMITTED reason=metadata-valid")
                return 0
            print("status=REFUSED reason=preflight-refused")
            return 1
        if args.command == "verify":
            return _verify_cli(args, root=root, private_root=private_root,
                               manifest_path=manifest_path)
        manifest = _manifest_object(manifest_path)
        if args.trace_mask not in (None, 4):
            raise RetailError("manifest-invalid")
        if args.capture_swi_context and (
            args.case != PRIMARY_CASE_ID
            or args.trace_mask != 4
            or args.capture_video
        ):
            raise RetailError("manifest-invalid")
        if args.case not in {PRIMARY_CASE_ID, ALTERNATE_CASE_ID, HAMTARO_CASE_ID}:
            raise RetailError("candidate-identity")
        if not _probe_order_allowed(manifest_path, private_root, manifest, args.case):
            raise RetailError("route-ineligible" if args.case == ALTERNATE_CASE_ID else "probe-order")
        manifest_sha256 = _file_sha256(manifest_path)
        preflight = _latest_preflight(manifest_path.parent, args.case, manifest_sha256)
        if preflight is None or preflight.get("state") != "ADMITTED":
            raise RetailError("candidate-missing")
        admission = _preflight(
            manifest_path,
            repo_root=root,
            private_root=private_root,
            selected_case_id=args.case,
        )
        if admission.selected_case is None:
            raise RetailError("candidate-missing")
        budget = _decimal(admission.selected_case.get("cycle_budget"))
        if budget < INITIAL_GUEST_BOUND or budget > MAX_GUEST_BOUND:
            raise RetailError("timeline-invalid")
        receipt = _run_admitted(
            admission,
            watchdog_seconds=90.0,
            trace_mask=args.trace_mask,
            capture_video=args.capture_video,
            capture_swi_context=args.capture_swi_context,
        )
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
