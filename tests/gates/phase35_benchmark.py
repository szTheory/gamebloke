#!/usr/bin/env python3
"""Bounded local Phase 35 benchmark collection and receipt validation.

The benchmark driver owns machine execution. This script owns process bounds,
strict JSON parsing, sample cardinality, source/build/fixture identities and the
replayable receipt. It intentionally uses only the Python standard library.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import math
import os
import platform
import re
import selectors
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any


RECEIPT_SCHEMA = "gamebloke.phase35-release/1"
COLLECTION_SCHEMA = "gamebloke.phase35-collection/1"
SAMPLE_SCHEMA = "gamebloke.phase35-sample/1"
PHASE35_TASK_DIR = "phase35-matched-release-baseline"
MAX_PROCESS_TIMEOUT_SECONDS = 1320.0
MAX_DRIVER_TIMEOUT_SECONDS = 180.0
MAX_COLLECTION_TIMEOUT_SECONDS = 1200.0
FIXTURE_ID = "rkanoid-fast-smoke"
FIXTURE_SHA256 = "b04e923227224d4306c2ce11a459be408ae97f514c18d8ff14426093d3a97b48"
POST_MEASUREMENT_METADATA_PATHS = {
    "tests/diagnostics.cmake",
    "tests/gates/homebrew_rkanoid.cmake",
    "tests/gates/phase35_benchmark.py",
}
FIXTURE_SOURCE_COMMIT = "b61cb1e8d6646789c833522a7d3d64adda27581a"
FIXTURE_URL = "https://github.com/benoror/gbadev"
FIXTURE_LOCK = "tests/fixtures/rkanoid-modern-source.lock"
FIXTURE_LOCK_SHA256 = "0a9af9e29254d100338050d0eb5a98c597d004c88e0d7a806a10143dbb5a8403"
FIXTURE_PATCH = "tests/fixtures/rkanoid-fast-boot.patch"
FIXTURE_PATCH_SHA256 = "dab456eb1e2c3e781c183ed5481dc21db53aebc3197abdab208fa9b99a4bc701"
FIXTURE_LICENSE = "tests/fixtures/rkanoid-MIT-LICENSE.txt"
FIXTURE_LICENSE_SHA256 = "5e587e67fe2724a74edce3bbdc78acd5718d5c60727595f941aab4e173a5693a"
FIXTURE_NOTICE = "tests/fixtures/rkanoid-homebrew-NOTICE.md"
PROFILE = {
    "machine": "agb",
    "profile_version": 16,
    "boot": "direct-start",
    "bios": "none",
    "cartridge": "rom-only",
    "save": "none",
    "peripherals": "none",
}
MODES = ("core", "core-pcm", "retro-min", "retro-video-hash", "retro-audio")
MODE_COUNT = 5
SAMPLES_PER_MODE = 5
WARMUP_FRAMES = 24
MEASURED_FRAMES = 120
VIDEO_BYTES = 76800
VIDEO_ROWS = 160
KNOWN_SAMPLE_FIELDS = {
    "schema", "id", "mode", "scenario", "status", "window", "work",
    "video", "audio", "callbacks", "termination", "reason", "fixture_sha256",
    "throughput_fps",
}
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SOURCE_OVERLAY_ALLOWLIST = frozenset({
    # The ten owner-edited files present when this phase began.
    "AGENTS.md",
    "CMakeLists.txt",
    "adapters/libretro/gamebloke_libretro.c",
    "cmake/CheckContract.cmake",
    "contracts/evidence.json",
    "docs/evidence-contract.md",
    "docs/retroarch-first-use.md",
    "tests/gates/contract_case.cmake",
    "tests/inventory/ci.txt",
    "tests/libretro_frontend_test.c",
    # The five Phase 35 implementation files included in the measurement snapshot.
    "tests/benchmarks/phase35_libretro.c",
    "tests/benchmarks/phase35_rkanoid.c",
    "tests/diagnostics.cmake",
    "tests/gates/homebrew_rkanoid.cmake",
    "tests/gates/phase35_benchmark.py",
})


class BenchError(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise BenchError(code, detail)


def project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def owner_project_root() -> Path:
    local_root = project_root()
    task_root = local_root.parent
    if local_root.name == "source" and task_root.name == PHASE35_TASK_DIR and \
            task_root.parent.name == "private":
        owner_root = task_root.parent.parent
        if local_root != owner_root / "private" / PHASE35_TASK_DIR / "source" or \
                not (owner_root / ".git").exists():
            refuse("unsafe-source-root", "isolated Phase 35 clone is outside its task-owned layout")
        return owner_root
    return local_root


def expected_task_root() -> Path:
    return owner_project_root() / "private" / PHASE35_TASK_DIR


def expected_evidence_root() -> Path:
    return expected_task_root() / "evidence"


def expected_source_root() -> Path:
    return expected_task_root() / "source"


def expected_build_root() -> Path:
    return expected_source_root() / "build" / "phase35-release"


def expected_toolchain_root() -> Path:
    return owner_project_root() / "build" / "toolchains"


def validate_timeout(value: float, *, maximum: float, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        refuse("invalid-timeout", f"{label} must be finite, > 0, and <= {maximum:g}s")
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or value <= 0 or value > maximum:
        refuse("invalid-timeout", f"{label} must be finite, > 0, and <= {maximum:g}s")
    return float(value)


def require_exact_path(value: Path, expected: Path, label: str) -> Path:
    candidate = Path(os.path.abspath(value))
    expected = Path(os.path.abspath(expected))
    if candidate != expected:
        refuse("unsafe-path", f"{label} must be the task-owned path {expected}")
    return expected


def require_private_directory(path: Path, *, create: bool = False) -> Path:
    root = owner_project_root()
    relative = path.relative_to(root)
    current = root
    for part in relative.parts:
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if not create:
                refuse("unsafe-output-directory", f"missing private directory: {current}")
            current.mkdir(mode=0o700)
            info = current.lstat()
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            refuse("unsafe-output-directory", f"not a regular directory: {current}")
        mode = stat.S_IMODE(info.st_mode)
        if current == root / "private":
            if mode & 0o022:
                refuse("unsafe-output-directory", f"private parent must not be group/world writable: {current}")
        elif mode != 0o700:
            refuse("unsafe-output-directory", f"directory must have mode 0700: {current}")
    return path


def secure_evidence_directory(*, create: bool = False) -> Path:
    evidence = expected_evidence_root()
    require_private_directory(evidence, create=create)
    relative = evidence.relative_to(owner_project_root())
    rc, _out, _err, _elapsed = run_bounded(
        ["git", "-C", str(owner_project_root()), "check-ignore", "-q", "--", str(relative)],
        timeout=10, check=False)
    if rc != 0:
        refuse("unsafe-output-directory", "Phase 35 evidence directory is not Git-ignored")
    return evidence


def secure_receipt_path(value: Path, *, create_parent: bool = False) -> Path:
    expected = expected_evidence_root() / "phase35-release-receipt.json"
    require_exact_path(value, expected, "receipt")
    secure_evidence_directory(create=create_parent)
    if expected.exists() or expected.is_symlink():
        info = expected.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode) or \
                stat.S_IMODE(info.st_mode) != 0o600:
            refuse("unsafe-output", "receipt must be a regular private file with mode 0600")
    return expected


def secure_evidence_output(value: Path, filename: str) -> Path:
    expected = expected_evidence_root() / filename
    require_exact_path(value, expected, "evidence output")
    secure_evidence_directory()
    try:
        info = expected.lstat()
    except FileNotFoundError:
        return expected
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        refuse("unsafe-output", f"evidence output must be a regular file: {expected}")
    os.chmod(expected, 0o600)
    return expected


def trusted_source_root(value: Path) -> Path:
    expected = expected_source_root()
    require_exact_path(value, expected, "source root")
    task_root = expected_task_root()
    require_private_directory(task_root)
    for directory in (expected,):
        require_private_directory(directory)
    return source_root(expected)


def trusted_build_root(value: Path, source: Path, *, create: bool = False) -> Path:
    expected = expected_build_root()
    require_exact_path(value, expected, "build root")
    require_exact_path(source, expected_source_root(), "source root")
    for directory in (source / "build", expected):
        try:
            info = directory.lstat()
        except FileNotFoundError:
            if not create:
                refuse("unsafe-build-directory", f"missing build directory: {directory}")
            directory.mkdir(mode=0o700)
            info = directory.lstat()
        except OSError as exc:
            refuse("unsafe-build-directory", f"{directory}: {exc}")
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            refuse("unsafe-build-directory", f"not a regular directory: {directory}")
        if stat.S_IMODE(info.st_mode) != 0o700:
            os.chmod(directory, 0o700)
    return expected


def trusted_toolchain_root(value: Path) -> Path:
    expected = expected_toolchain_root()
    require_exact_path(value, expected, "toolchain root")
    owner_root = owner_project_root()
    current = owner_root
    for part in expected.relative_to(owner_root).parts:
        current = current / part
        try:
            info = current.lstat()
        except OSError as exc:
            refuse("wrong-toolchain-identity", f"{current}: {exc}")
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            refuse("wrong-toolchain-identity", f"not a regular directory: {current}")
    return expected


def strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            refuse("duplicate-key", key)
        result[key] = value
    return result


def reject_constant(value: str) -> None:
    refuse("invalid-json-constant", value)


def finite_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        refuse("invalid-json-number", value)
    return result


def strict_json_bytes(data: bytes, limit: int, label: str) -> Any:
    if len(data) > limit:
        refuse("input-too-large", f"{label} exceeds {limit} bytes")
    try:
        return json.loads(
            data.decode("utf-8"), object_pairs_hook=strict_object,
            parse_constant=reject_constant, parse_float=finite_float,
        )
    except BenchError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        refuse("malformed-json", f"{label}: {exc}")


def strict_json_file(path: Path, limit: int, label: str) -> Any:
    data = read_regular(path, limit, label)
    return strict_json_bytes(data, limit, label)


def read_regular(path: Path, limit: int, label: str) -> bytes:
    try:
        info = path.lstat()
    except OSError as exc:
        refuse("missing-file", f"{label}: {exc}")
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        refuse("unsafe-file", f"{label} must be a regular non-symlink file")
    if info.st_size < 0 or info.st_size > limit:
        refuse("input-too-large", f"{label} size {info.st_size} exceeds {limit}")
    try:
        with path.open("rb") as stream:
            data = stream.read(limit + 1)
    except OSError as exc:
        refuse("unreadable-file", f"{label}: {exc}")
    if len(data) > limit:
        refuse("input-too-large", f"{label} exceeds {limit} bytes")
    return data


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path, limit: int = 2_000_000_000) -> str:
    return sha_bytes(read_regular(path, limit, str(path)))


def canonical_json_bytes(value: Any) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def require_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        refuse("wrong-type", f"{label} must be an object")
    return value


def require_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        refuse("wrong-type", f"{label} must be an array")
    return value


def require_int(value: Any, label: str, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        refuse("wrong-type", f"{label} must be an integer >= {minimum}")
    return value


def require_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value:
        refuse("wrong-type", f"{label} must be a nonempty string")
    return value


def require_sha(value: Any, label: str) -> str:
    if not isinstance(value, str) or not HEX64.fullmatch(value):
        refuse("bad-digest", f"{label} must be a lowercase SHA-256 digest")
    return value


def run_bounded(argv: list[str], *, cwd: Path | None = None, timeout: float,
                output_limit: int = 8_000_000, env: dict[str, str] | None = None,
                check: bool = True, absolute_deadline: float | None = None
                ) -> tuple[int, bytes, bytes, float]:
    if not argv or any(not isinstance(part, str) for part in argv):
        refuse("invalid-argv", "command must be a nonempty string array")
    timeout = validate_timeout(timeout, maximum=MAX_PROCESS_TIMEOUT_SECONDS,
                               label="process timeout")
    start = time.monotonic()
    deadline = start + timeout
    if absolute_deadline is not None:
        if isinstance(absolute_deadline, bool) or \
                not isinstance(absolute_deadline, (int, float)) or \
                not math.isfinite(absolute_deadline):
            refuse("invalid-timeout", "absolute process deadline must be finite monotonic time")
        deadline = min(deadline, float(absolute_deadline))
        if deadline <= start:
            refuse("process-timeout", f"{argv[0]} collection deadline expired before launch")
    try:
        child = subprocess.Popen(
            argv, cwd=str(cwd) if cwd else None,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            start_new_session=(os.name == "posix"), env=env,
        )
    except OSError as exc:
        refuse("process-start-failed", f"{argv[0]}: {exc}")
    selector: selectors.BaseSelector | None = None
    buffers: dict[Any, bytearray] = {}
    interrupted: str | None = None
    try:
        selector = selectors.DefaultSelector()
        buffers = {child.stdout: bytearray(), child.stderr: bytearray()}
        for stream in buffers:
            os.set_blocking(stream.fileno(), False)
            selector.register(stream, selectors.EVENT_READ)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                interrupted = "timeout"
                break
            events = selector.select(min(remaining, 0.1))
            for key, _mask in events:
                stream = key.fileobj
                try:
                    chunk = os.read(stream.fileno(), 65536)
                except BlockingIOError:
                    continue
                if not chunk:
                    selector.unregister(stream)
                    continue
                buffer = buffers[stream]
                buffer.extend(chunk)
                if len(buffer) > output_limit:
                    interrupted = "output-limit"
                    break
            if interrupted:
                break
            # If the child exited and all buffered data is drained, EOF events
            # unregister both pipes. If a descendant inherited one, timeout
            # still bounds its lifetime.
        if interrupted:
            if interrupted == "timeout":
                refuse("process-timeout", f"{argv[0]} exceeded {timeout:.1f}s")
            refuse("process-output-too-large", argv[0])
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired(argv, timeout)
        child.wait(timeout=remaining)
    except subprocess.TimeoutExpired:
        refuse("process-timeout", f"{argv[0]} exceeded {timeout:.1f}s")
    finally:
        try:
            if selector is not None:
                selector.close()
        finally:
            terminate_owned_process_group(child)
            for stream in buffers:
                try:
                    stream.close()
                except OSError:
                    pass
    stdout, stderr = bytes(buffers[child.stdout]), bytes(buffers[child.stderr])
    elapsed = time.monotonic() - start
    rc = int(child.returncode)
    if check and rc != 0:
        detail = stderr.decode("utf-8", "replace")[-3000:]
        refuse("process-failed", f"exit={rc} argv={argv[0]} stderr={detail}")
    return rc, stdout, stderr, elapsed


def terminate_owned_process_group(child: subprocess.Popen[bytes]) -> None:
    """Stop any descendants left in this command's private process group."""
    if os.name == "posix":
        try:
            os.killpg(child.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        grace_deadline = time.monotonic() + 0.25
        while time.monotonic() < grace_deadline:
            child.poll()  # Reap the direct child before checking whether its group remains.
            try:
                os.killpg(child.pid, 0)
            except ProcessLookupError:
                break
            except OSError:
                break
            time.sleep(0.01)
        else:
            try:
                os.killpg(child.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if child.poll() is None:
            try:
                child.wait(timeout=0.5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait()
    else:
        if child.poll() is None:
            child.kill()
            child.wait()


def source_root(path: Path) -> Path:
    try:
        root = path.resolve(strict=True)
    except OSError as exc:
        refuse("source-missing", str(exc))
    if not root.is_dir() or not (root / ".git").exists():
        refuse("source-not-repository", str(root))
    rc, out, _err, _elapsed = run_bounded(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"], timeout=10)
    actual = Path(out.decode().strip()).resolve()
    if actual != root:
        refuse("source-root-mismatch", str(root))
    return root


def git_output(root: Path, *args: str, timeout: float = 20) -> str:
    _rc, out, _err, _elapsed = run_bounded(
        ["git", "-C", str(root), *args], timeout=timeout, output_limit=32_000_000)
    return out.decode("utf-8", "strict")


def current_source_manifest(root: Path) -> tuple[list[dict[str, Any]], str, str]:
    head = git_output(root, "rev-parse", "HEAD").strip()
    names_text = git_output(root, "ls-files", "-co", "--exclude-standard", "-z")
    names = names_text.split("\0")
    files: list[dict[str, Any]] = []
    for name in sorted({n for n in names if n}):
        candidate = root / name
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            target = os.readlink(candidate)
            data = target.encode("utf-8", "surrogateescape")
            kind = "symlink"
        elif stat.S_ISREG(info.st_mode):
            if info.st_size > 32_000_000:
                refuse("source-file-too-large", name)
            data = read_regular(candidate, 32_000_000, name)
            kind = "file"
        else:
            continue
        mode = stat.S_IMODE(info.st_mode)
        files.append({"path": name, "kind": kind, "mode": mode,
                      "size": len(data), "sha256": sha_bytes(data)})
    digest = sha_bytes(canonical_json_bytes(files))
    return files, digest, head


def changed_source_paths(before: list[Any], after: list[Any]) -> list[str]:
    def index(rows: list[Any], label: str) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for item_any in rows:
            item = require_mapping(item_any, label)
            name = require_string(item.get("path"), f"{label}.path")
            if name in result:
                refuse("wrong-manifest-identity", f"duplicate path in {label}: {name}")
            result[name] = item
        return result
    before_by_path = index(before, "source manifest row")
    after_by_path = index(after, "source manifest row")
    return sorted(path for path in before_by_path.keys() | after_by_path.keys()
                  if before_by_path.get(path) != after_by_path.get(path))


def capture_source_manifest(root: Path, evidence_dir: Path, filename: str, label: str, *,
                            allow_post_measurement_delta: bool) -> Path:
    require_exact_path(evidence_dir, expected_evidence_root(), "evidence directory")
    secure_evidence_directory()
    files, digest, head = current_source_manifest(root)
    path = evidence_dir / filename
    expected = {"schema": "gamebloke.phase35-source-manifest/1",
                "head": head, "sha256": digest, "files": files}
    if path.exists() or path.is_symlink():
        existing = require_mapping(
            strict_json_file(path, 32_000_000, f"retained {label} source manifest"),
            f"retained {label} source manifest")
        existing_rows = require_list(existing.get("files"), f"retained {label} files")
        if existing.get("schema") != expected["schema"] or existing.get("head") != head or \
                existing.get("sha256") != sha_bytes(canonical_json_bytes(existing_rows)):
            refuse("stale-source-manifest", f"retained {label} source manifest is malformed or has a different HEAD")
        changed = changed_source_paths(existing_rows, files)
        if changed and (not allow_post_measurement_delta or
                        not set(changed).issubset(POST_MEASUREMENT_METADATA_PATHS)):
            refuse("stale-source-manifest",
                   f"retained {label} source differs outside allowed post-measurement metadata")
    else:
        save_json(path, expected)
    return path


def capture_measurement_source_manifest(root: Path, evidence_dir: Path, *,
                                        allow_post_measurement_delta: bool) -> Path:
    return capture_source_manifest(root, evidence_dir,
        "phase35-source-manifest-as-run.json", "measurement",
        allow_post_measurement_delta=allow_post_measurement_delta)


def capture_collection_source_manifest(root: Path, evidence_dir: Path, *,
                                       allow_post_measurement_delta: bool) -> Path:
    return capture_source_manifest(root, evidence_dir,
        "phase35-source-manifest-current.json", "collection",
        allow_post_measurement_delta=allow_post_measurement_delta)


def ensure_secure_directory(path: Path) -> Path:
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        refuse("unsafe-output-directory", str(path))
    os.chmod(path, 0o700)
    return path.resolve()


def ensure_private_child_directory(root: Path, relative: Path) -> Path:
    if relative.is_absolute() or ".." in relative.parts:
        refuse("unsafe-output-directory", f"invalid private child path: {relative}")
    root_info = root.lstat()
    if not stat.S_ISDIR(root_info.st_mode) or stat.S_ISLNK(root_info.st_mode) or \
            stat.S_IMODE(root_info.st_mode) != 0o700:
        refuse("unsafe-output-directory", f"private root is not a mode-0700 directory: {root}")
    current = root
    for part in relative.parts:
        current = current / part
        try:
            current.mkdir(mode=0o700)
        except FileExistsError:
            pass
        try:
            info = current.lstat()
        except OSError as exc:
            refuse("unsafe-output-directory", f"cannot inspect private child {current}: {exc}")
        if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
            refuse("unsafe-output-directory", f"private child is unsafe: {current}")
        if stat.S_IMODE(info.st_mode) != 0o700:
            os.chmod(current, 0o700)
    return current


def atomic_write_private_file(path: Path, data: bytes, mode: int) -> None:
    try:
        existing = path.lstat()
    except FileNotFoundError:
        existing = None
    if existing is not None and (stat.S_ISLNK(existing.st_mode) or
                                 not stat.S_ISREG(existing.st_mode)):
        refuse("unsafe-output", f"private output is not a regular file: {path}")
    temp = path.with_name(path.name + f".tmp-{os.getpid()}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    created = False
    try:
        fd = os.open(temp, flags, 0o600)
        created = True
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp, mode)
        os.replace(temp, path)
    except BaseException:
        if created:
            try:
                temp.unlink()
            except FileNotFoundError:
                pass
        raise


def ensure_output_file(path: Path) -> Path:
    parent = ensure_secure_directory(path.parent)
    resolved = parent / path.name
    if resolved.exists() and (resolved.is_symlink() or resolved.is_dir()):
        refuse("unsafe-output", str(resolved))
    return resolved


def retain_fixture_for_replay(source_path: Path, output_dir: Path) -> Path:
    target_dir = ensure_secure_directory(output_dir / "fixture")
    target = target_dir / "rkanoid-fast-smoke.bin"
    if target.exists():
        if target.is_symlink() or not target.is_file() or sha_file(target, 16_000_000) != FIXTURE_SHA256:
            refuse("wrong-admitted-digest", "existing retained fixture is not the admitted image")
        return target
    data = read_regular(source_path, 16_000_000, "admitted fixture")
    if sha_bytes(data) != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", "fixture changed before replay retention")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except BaseException:
        try:
            target.unlink()
        except FileNotFoundError:
            pass
        raise
    os.chmod(target, 0o600)
    return target


def retained_fixture_path(fixture: Any, evidence_dir: Path) -> Path:
    fixture_row = require_mapping(fixture, "collection.fixture")
    path = Path(require_string(fixture_row.get("path"), "collection.fixture.path"))
    fixture_dir = evidence_dir / "fixture"
    expected = fixture_dir / "rkanoid-fast-smoke.bin"
    if path != expected:
        refuse("unsafe-fixture", "retained fixture path differs from the private evidence path")
    if fixture_dir.is_symlink() or not fixture_dir.is_dir() or \
            stat.S_IMODE(fixture_dir.lstat().st_mode) != 0o700:
        refuse("unsafe-fixture", "retained fixture directory is not a private regular directory")
    if path.is_symlink() or not path.is_file() or \
            stat.S_IMODE(path.lstat().st_mode) != 0o600:
        refuse("unsafe-fixture", "retained fixture is not a private regular file")
    if path.resolve(strict=True) != expected.resolve(strict=True):
        refuse("unsafe-fixture", "retained fixture resolved outside its private evidence path")
    if sha_file(path, 16_000_000) != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", "retained fixture bytes differ from the admitted image")
    return path


def save_json(path: Path, value: Any, mode: int = 0o600) -> str:
    path = ensure_output_file(path)
    payload = canonical_json_bytes(value)
    temp = path.with_name(path.name + f".tmp-{os.getpid()}")
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        os.chmod(path, mode)
    except BaseException:
        try:
            temp.unlink()
        except FileNotFoundError:
            pass
        raise
    return sha_bytes(payload)


def resolve_driver(bin_dir: Path) -> Path:
    candidate = bin_dir / "phase35_rkanoid"
    if os.name == "nt":
        candidate = candidate.with_suffix(".exe")
    if not candidate.exists() or candidate.is_symlink() or not candidate.is_file():
        refuse("benchmark-target-missing", str(candidate))
    return candidate.resolve()


def read_driver_record(stdout: bytes, label: str) -> dict[str, Any]:
    record = strict_json_bytes(stdout, 131_072, label)
    require_mapping(record, label)
    if record.get("schema") != SAMPLE_SCHEMA:
        refuse("sample-schema-mismatch", label)
    extra = set(record) - KNOWN_SAMPLE_FIELDS
    if extra:
        refuse("unknown-sample-fields", f"{label}: {sorted(extra)}")
    if record.get("fixture_sha256") != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", f"{label} driver fixture digest differs")
    return record


def get_work(record: dict[str, Any]) -> dict[str, Any]:
    return require_mapping(record.get("work"), "sample.work")


def get_video(record: dict[str, Any]) -> dict[str, Any]:
    return require_mapping(record.get("video"), "sample.video")


def get_input_rows(work: dict[str, Any]) -> list[dict[str, Any]]:
    rows = require_list(work.get("applied_input"), "work.applied_input")
    converted: list[dict[str, Any]] = []
    for idx, row in enumerate(rows):
        item = require_mapping(row, f"work.applied_input[{idx}]")
        converted.append(item)
    return converted


def guest_work_or_refusal(record: dict[str, Any], *, mode: str, scenario: str,
                          timed: bool, allow_short: bool = False) -> dict[str, Any]:
    if record.get("mode") != mode or record.get("scenario") != scenario:
        refuse("wrong-mode", f"expected {mode}/{scenario}")
    if record.get("termination") != "progress" or record.get("reason") != "cycle-budget":
        refuse("guest-stopped", f"termination={record.get('termination')} reason={record.get('reason')}")
    if allow_short and record.get("status") != "attempt":
        refuse("sample-status", str(record.get("status")))
    work = get_work(record)
    warmup = require_int(work.get("warmup_frames"), "work.warmup_frames")
    frames = require_int(work.get("measured_frames"), "work.measured_frames")
    start_epoch = require_int(work.get("start_epoch"), "work.start_epoch")
    end_epoch = require_int(work.get("end_epoch"), "work.end_epoch")
    start_cycles = require_int(work.get("start_cycles"), "work.start_cycles")
    end_cycles = require_int(work.get("end_cycles"), "work.end_cycles")
    start_instructions = require_int(work.get("start_instructions"), "work.start_instructions")
    end_instructions = require_int(work.get("end_instructions"), "work.end_instructions")
    mask = require_int(work.get("mask"), "work.mask")
    keyinput = require_int(work.get("keyinput"), "work.keyinput")
    if end_cycles <= start_cycles or end_instructions <= start_instructions:
        refuse("invalid-guest-work", "cycles/instructions did not advance")
    if end_epoch < start_epoch:
        refuse("invalid-guest-work", "PPU epoch moved backwards")
    if require_int(work.get("epoch_delta"), "work.epoch_delta") != end_epoch - start_epoch or \
            require_int(work.get("cycle_delta"), "work.cycle_delta") != end_cycles - start_cycles or \
            require_int(work.get("instruction_delta"), "work.instruction_delta") != end_instructions - start_instructions:
        refuse("invalid-guest-work", "reported work deltas differ from boundary observations")
    if allow_short:
        if warmup != WARMUP_FRAMES or frames >= MEASURED_FRAMES or end_epoch - start_epoch != frames:
            refuse("invalid-guest-work", "short-work control did not stop short")
        if frames < 1:
            refuse("invalid-guest-work", "short-work did not execute an instruction window")
        return {"frames": frames, "epochs": end_epoch - start_epoch,
                "cycles": end_cycles - start_cycles,
                "instructions": end_instructions - start_instructions}
    if scenario in ("right", "no-right"):
        if timed or warmup != 0 or frames != 0:
            refuse("invalid-guest-work", "changed-input evidence must be untimed and checkpoint bounded")
    elif scenario == "short-work" and frames < MEASURED_FRAMES:
        refuse("invalid-guest-work", "guest did not complete the fixed frame budget")
    elif warmup != WARMUP_FRAMES or frames != MEASURED_FRAMES or end_epoch - start_epoch != MEASURED_FRAMES:
        refuse("invalid-guest-work", f"expected {WARMUP_FRAMES}+{MEASURED_FRAMES} frame schedule")
    if scenario == "neutral":
        if mask != 0 or keyinput != 1023 or \
                require_int(work.get("start_pressed_mask"), "work.start_pressed_mask") != 0 or \
                require_int(work.get("end_pressed_mask"), "work.end_pressed_mask") != 0 or \
                require_int(work.get("start_keyinput"), "work.start_keyinput") != 1023 or \
                require_int(work.get("end_keyinput"), "work.end_keyinput") != 1023:
            refuse("nonneutral-input", "neutral sample must end at mask 0 / KEYINPUT 1023")
        rows = get_input_rows(work)
        if len(rows) < WARMUP_FRAMES + MEASURED_FRAMES:
            refuse("invalid-input-observation", "neutral schedule lacks per-frame application records")
        operations = [require_int(row.get("operation"), f"applied_input[{idx}].operation")
                      for idx, row in enumerate(rows)]
        if operations != list(range(WARMUP_FRAMES + MEASURED_FRAMES)):
            refuse("invalid-input-observation", "neutral frame operations are not contiguous")
        cycles = [require_int(row.get("cycle"), f"applied_input[{idx}].cycle")
                  for idx, row in enumerate(rows)]
        if any(cycles[idx] >= cycles[idx + 1] for idx in range(len(cycles) - 1)):
            refuse("invalid-input-observation", "neutral input cycles are not strictly increasing")
        for idx, row in enumerate(rows):
            row_mask = require_int(row.get("pressed_mask"), f"applied_input[{idx}].pressed_mask")
            row_keyinput = require_int(row.get("keyinput"), f"applied_input[{idx}].keyinput")
            if row_mask != 0 or row_keyinput != 1023:
                refuse("nonneutral-input", f"input row {idx} differs from neutral")
    elif scenario in ("right", "no-right"):
        rows = get_input_rows(work)
        if len(rows) != 16:
            refuse("correctness-input-mismatch", f"{scenario} must record 16 operations")
        masks = [require_int(row.get("pressed_mask"), f"{scenario}.pressed_mask") for row in rows]
        keyinputs = [require_int(row.get("keyinput"), f"{scenario}.keyinput") for row in rows]
        cycles = [require_int(row.get("cycle"), f"{scenario}.cycle") for row in rows]
        operations = [require_int(row.get("operation"), f"{scenario}.operation") for row in rows]
        if operations != list(range(16)):
            refuse("correctness-input-mismatch", f"{scenario} observation checkpoint is not operation 15")
        if any(cycles[idx] >= cycles[idx + 1] for idx in range(15)):
            refuse("correctness-input-mismatch", f"{scenario} input cycles are not strictly increasing")
        if scenario == "right" and (masks != [0] * 15 + [16] or
                keyinputs != [1023] * 15 + [1007] or
                require_int(work.get("end_pressed_mask"), "work.end_pressed_mask") != 16 or
                require_int(work.get("end_keyinput"), "work.end_keyinput") != 1007):
            refuse("correctness-input-mismatch", "RIGHT was not applied only at operation 15")
        if scenario == "no-right" and (any(mask_value != 0 for mask_value in masks) or
                any(value != 1023 for value in keyinputs) or
                require_int(work.get("end_pressed_mask"), "work.end_pressed_mask") != 0 or
                require_int(work.get("end_keyinput"), "work.end_keyinput") != 1023):
            refuse("correctness-input-mismatch", "no-right replay includes RIGHT")
        if record.get("status") not in ("pass", "candidate"):
            refuse("sample-status", str(record.get("status")))
        return {"frames": 0, "epochs": end_epoch - start_epoch,
                "cycles": end_cycles - start_cycles,
                "instructions": end_instructions - start_instructions}
    if timed:
        window = require_mapping(record.get("window"), "sample.window")
        start_ns = require_int(window.get("start_ns"), "window.start_ns")
        end_ns = require_int(window.get("end_ns"), "window.end_ns")
        elapsed_ns = require_int(window.get("elapsed_ns"), "window.elapsed_ns", 1)
        if end_ns <= start_ns or end_ns - start_ns != elapsed_ns:
            refuse("invalid-timing", "monotonic sample interval does not increase consistently")
        throughput = record.get("throughput_fps")
        if isinstance(throughput, bool) or not isinstance(throughput, (int, float)) or \
                not math.isfinite(float(throughput)):
            refuse("invalid-timing", "timed sample throughput is absent or nonfinite")
        expected_fps = MEASURED_FRAMES * 1_000_000_000 / elapsed_ns
        if abs(float(throughput) - expected_fps) > 0.000001:
            refuse("invalid-timing", "throughput is not derived from verified frame work")
    if not allow_short and record.get("status") not in ("pass", "candidate"):
        if scenario == "short-work" and frames < MEASURED_FRAMES:
            refuse("invalid-guest-work", "guest did not complete the fixed frame budget")
        refuse("sample-status", str(record.get("status")))
    return {"frames": frames, "epochs": end_epoch - start_epoch,
            "cycles": end_cycles - start_cycles,
            "instructions": end_instructions - start_instructions,
            "start_epoch": start_epoch, "end_epoch": end_epoch,
            "start_cycles": start_cycles, "end_cycles": end_cycles,
            "start_instructions": start_instructions, "end_instructions": end_instructions}


def valid_video(record: dict[str, Any]) -> dict[str, Any]:
    video = get_video(record)
    if video.get("state") != "valid":
        refuse("invalid-frame", f"state={video.get('state')}")
    coverage = require_int(video.get("coverage_rows"), "video.coverage_rows")
    byte_length = require_int(video.get("byte_length"), "video.byte_length")
    digest = require_sha(video.get("sha256"), "video.sha256")
    nonblack = video.get("nonblack")
    if coverage != VIDEO_ROWS or byte_length != VIDEO_BYTES or nonblack is not True:
        refuse("invalid-frame", f"coverage={coverage} bytes={byte_length} nonblack={nonblack}")
    return {"state": "valid", "coverage_rows": coverage,
            "byte_length": byte_length, "sha256": digest, "nonblack": True}


def validate_mode_output(record: dict[str, Any], mode: str) -> dict[str, Any]:
    audio = require_mapping(record.get("audio"), "sample.audio")
    callbacks = require_mapping(record.get("callbacks"), "sample.callbacks")
    audio_expected = mode in ("core-pcm", "retro-audio")
    if audio.get("applicable") is not audio_expected:
        refuse("observation-mismatch", f"{mode} raw-audio applicability differs")
    audio_bytes = require_int(audio.get("bytes"), "audio.bytes")
    audio_sha = audio.get("sha256")
    if audio_expected:
        if audio_bytes <= 0:
            refuse("invalid-audio-observation", f"{mode} produced no raw PCM bytes")
        require_sha(audio_sha, "audio.sha256")
    else:
        if audio_bytes != 0 or audio_sha is not None:
            refuse("observation-mismatch", f"{mode} unexpectedly captured raw PCM")
        require_string(audio.get("reason"), "audio.reason")
    for field in ("video_calls", "video_frames", "audio_calls", "audio_frames"):
        require_int(callbacks.get(field), f"callbacks.{field}")
    if callbacks.get("adapter_stopped") is not False:
        refuse("guest-stopped", f"{mode} adapter terminal state")
    retro = mode.startswith("retro-")
    if retro:
        if callbacks["video_calls"] <= 0 or callbacks["video_frames"] <= 0:
            refuse("invalid-callback-observation", f"{mode} delivered no video callback")
    elif any(callbacks[field] != 0 for field in
             ("video_calls", "video_frames", "audio_calls", "audio_frames")):
        refuse("invalid-callback-observation", f"{mode} has host callbacks")
    if mode == "retro-audio":
        if callbacks["audio_calls"] <= 0 or callbacks["audio_frames"] <= 0:
            refuse("invalid-callback-observation", "retro-audio did not consume callback PCM")
    elif callbacks["audio_calls"] != 0 or callbacks["audio_frames"] != 0:
        refuse("invalid-callback-observation", f"{mode} invoked an audio callback")
    sink = callbacks.get("video_sink")
    if mode == "retro-video-hash":
        if sink != "sha256":
            refuse("invalid-callback-observation", "hash sink was not selected")
        require_sha(callbacks.get("video_sha256"), "callbacks.video_sha256")
        if callbacks.get("video_valid") is not True or callbacks.get("video_nonblack") is not True:
            refuse("invalid-callback-observation", "hash sink did not validate nonblack video")
    elif retro and sink != "count":
        refuse("invalid-callback-observation", f"{mode} expected counting video sink")
    return {"audio": audio, "callbacks": callbacks}


def output_identity(record: dict[str, Any]) -> dict[str, Any]:
    return {"video": valid_video(record), "audio": record.get("audio"),
            "callbacks": record.get("callbacks")}


def check_driver_argv(argv_any: Any, *, driver: str | None, rom: str | None,
                      mode: str, scenario: str, untimed: bool) -> None:
    argv = require_list(argv_any, "sample.argv")
    if driver is None or rom is None:
        refuse("invalid-argv", "collection omits driver or fixture path")
    expected = [driver, "--rom", rom, "--mode", mode, "--scenario", scenario]
    if untimed:
        expected.append("--untimed")
    if argv != expected:
        refuse("invalid-argv", f"expected structured invocation for {mode}/{scenario}")


def sample_guest_identity(record: dict[str, Any]) -> dict[str, Any]:
    work = get_work(record)
    fields = ("warmup_frames", "measured_frames", "start_epoch", "end_epoch",
              "start_cycles", "end_cycles", "start_instructions", "end_instructions",
              "mask", "keyinput", "start_pressed_mask", "end_pressed_mask",
              "start_keyinput", "end_keyinput")
    result = {key: work.get(key) for key in fields}
    result["termination"] = record.get("termination")
    result["reason"] = record.get("reason")
    return result


def invoke_driver(driver: Path, rom: Path, mode: str, scenario: str, *,
                  untimed: bool, timeout: float, window_markers: bool = False,
                  absolute_deadline: float | None = None) -> tuple[dict[str, Any], list[str], int]:
    timeout = validate_timeout(timeout, maximum=MAX_DRIVER_TIMEOUT_SECONDS,
                               label="driver timeout")
    argv = [str(driver), "--rom", str(rom), "--mode", mode, "--scenario", scenario]
    if untimed:
        argv.append("--untimed")
    if window_markers:
        argv.append("--window-markers")
    rc, stdout, stderr, _elapsed = run_bounded(argv, timeout=timeout,
        output_limit=131_072, check=False, absolute_deadline=absolute_deadline)
    if stderr:
        # Driver diagnostics are bounded and retained only as sanitized text.
        diagnostic = stderr.decode("utf-8", "replace")[-3000:]
    else:
        diagnostic = ""
    if rc != 0:
        refuse("driver-failed", f"{mode}/{scenario} exit={rc} {diagnostic}")
    record = read_driver_record(stdout, f"{mode}/{scenario}")
    return record, argv, rc


def collection_for(source: Path, bin_dir: Path, rom: Path, *, samples: int,
                   timeout: float, matrix: bool) -> dict[str, Any]:
    timeout = validate_timeout(timeout, maximum=MAX_COLLECTION_TIMEOUT_SECONDS,
                               label="collection timeout")
    source = source_root(source)
    if bin_dir.is_symlink():
        refuse("unsafe-build-directory", str(bin_dir))
    bin_dir = bin_dir.resolve(strict=True)
    if not bin_dir.is_dir() or not bin_dir.is_relative_to(source):
        refuse("unsafe-build-directory", str(bin_dir))
    driver = resolve_driver(bin_dir)
    if rom.is_symlink() or not rom.is_file():
        refuse("unsafe-fixture", str(rom))
    rom = rom.resolve(strict=True)
    if sha_file(rom, 16_000_000) != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", str(rom))
    _fixture_bytes = read_regular(rom, 16_000_000, "admitted fixture")
    if sha_bytes(_fixture_bytes) != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", "fixture changed during collection")
    started = time.monotonic_ns()
    records: list[dict[str, Any]] = []
    replay_records: list[dict[str, Any]] = []
    correctness: list[dict[str, Any]] = []
    controls: list[dict[str, Any]] = []
    modes = MODES if matrix else ("core",)
    repetitions = samples if matrix else 1
    if repetitions < 1 or repetitions > 5:
        refuse("invalid-cardinality", "samples must be between 1 and 5")
    if matrix and repetitions != 5:
        refuse("invalid-cardinality", "the complete matrix requires exactly five repetitions")
    deadline = time.monotonic() + timeout
    schedule = ([mode for rep in range(repetitions)
                 for mode in (MODES[rep % len(MODES):] + MODES[:rep % len(MODES)])]
                if matrix else ["core"])
    for rep in range(repetitions):
        mode_order = (MODES[rep % len(MODES):] + MODES[:rep % len(MODES)]) if matrix else ("core",)
        for mode in mode_order:
            if time.monotonic() >= deadline:
                refuse("collection-timeout", "matrix deadline reached")
            record, argv, rc = invoke_driver(driver, rom, mode, "neutral",
                untimed=False, timeout=min(180.0, deadline - time.monotonic()),
                absolute_deadline=deadline)
            work = guest_work_or_refusal(record, mode=mode, scenario="neutral", timed=True)
            video = valid_video(record)
            validate_mode_output(record, mode)
            require_string(record.get("id"), "sample.id")
            row = {"id": record.get("id"), "mode": mode, "scenario": "neutral",
                   "repetition": rep + 1, "exit_status": rc, "argv": argv,
                   "record": record, "work_validated": work, "video_validated": video,
                   "sample_status": "pass"}
            records.append(row)
    if matrix:
        for mode in MODES:
            if time.monotonic() >= deadline:
                refuse("collection-timeout", "neutral replay deadline reached")
            replay, argv, rc = invoke_driver(driver, rom, mode, "neutral",
                untimed=True, timeout=min(180.0, deadline - time.monotonic()),
                absolute_deadline=deadline)
            work = guest_work_or_refusal(replay, mode=mode, scenario="neutral", timed=False)
            video = valid_video(replay)
            validate_mode_output(replay, mode)
            require_string(replay.get("id"), "replay.id")
            replay_records.append({"id": replay.get("id"), "mode": mode,
                "scenario": "neutral", "exit_status": rc, "argv": argv,
                "record": replay, "work_validated": work,
                "video_validated": video, "sample_status": "pass"})
        for mode in MODES:
            for scenario in ("right", "no-right"):
                if time.monotonic() >= deadline:
                    refuse("collection-timeout", "correctness replay deadline reached")
                replay, argv, rc = invoke_driver(driver, rom, mode, scenario,
                    untimed=True, timeout=min(180.0, deadline - time.monotonic()),
                    absolute_deadline=deadline)
                work = guest_work_or_refusal(replay, mode=mode, scenario=scenario, timed=False)
                video = valid_video(replay)
                validate_mode_output(replay, mode)
                require_string(replay.get("id"), "correctness.id")
                correctness.append({"id": replay.get("id"), "mode": mode,
                    "scenario": scenario, "exit_status": rc, "argv": argv,
                    "record": replay, "work_validated": work,
                    "video_validated": video, "sample_status": "pass"})
    # All modes must perform the same guest work. A media mode may add host or
    # capture observations, but cannot alter the timed guest timeline.
    guest_by_id = [sample_guest_identity(row["record"]) for row in records]
    if not guest_by_id or any(item != guest_by_id[0] for item in guest_by_id[1:]):
        refuse("mode-work-mismatch", "guest cycles/epochs/instructions/input differ")
    for replay in replay_records:
        mode_records = [r for r in records if r["mode"] == replay["mode"]]
        if not mode_records or sample_guest_identity(replay["record"]) != sample_guest_identity(mode_records[0]["record"]):
            refuse("replay-mismatch", f"neutral replay differs for {replay['mode']}")
        if output_identity(replay["record"]) != output_identity(mode_records[0]["record"]):
            refuse("replay-mismatch", f"neutral media/callback replay differs for {replay['mode']}")
    for mode in MODES if matrix else ("core",):
        mode_records = [row for row in records if row["mode"] == mode]
        if any(sample_guest_identity(row["record"]) != sample_guest_identity(mode_records[0]["record"])
               or output_identity(row["record"]) != output_identity(mode_records[0]["record"])
               for row in mode_records[1:]):
            refuse("same-mode-replay-mismatch", mode)
    if matrix:
        for mode in MODES:
            right = next(row["record"] for row in correctness
                         if row["mode"] == mode and row["scenario"] == "right")
            no_right = next(row["record"] for row in correctness
                            if row["mode"] == mode and row["scenario"] == "no-right")
            right_rows = get_input_rows(get_work(right))
            no_right_rows = get_input_rows(get_work(no_right))
            for idx in range(15):
                if (right_rows[idx].get("operation"), right_rows[idx].get("cycle"),
                        right_rows[idx].get("pressed_mask"), right_rows[idx].get("keyinput")) != \
                   (no_right_rows[idx].get("operation"), no_right_rows[idx].get("cycle"),
                        no_right_rows[idx].get("pressed_mask"), no_right_rows[idx].get("keyinput")):
                    refuse("correctness-replay-mismatch", f"{mode} diverged before operation 15")
            if right_rows[15].get("cycle") != no_right_rows[15].get("cycle"):
                refuse("correctness-replay-mismatch", f"{mode} checkpoint cycle differs")
    # Timed RIGHT/no-RIGHT are forbidden; those scenarios above are fresh
    # observation-only processes and remain outside the throughput matrix.
    short_remaining = deadline - time.monotonic()
    if short_remaining <= 0:
        refuse("collection-timeout", "deadline reached before short-work control")
    short, short_argv, short_rc = invoke_driver(driver, rom, "core", "short-work",
        untimed=False, timeout=min(180.0, short_remaining), absolute_deadline=deadline)
    if short_rc != 0:
        refuse("short-work-control-invalid", "driver did not return a candidate record")
    short_work = guest_work_or_refusal(short, mode="core", scenario="short-work",
        timed=True, allow_short=True)
    try:
        guest_work_or_refusal(short, mode="core", scenario="short-work", timed=True)
    except BenchError as exc:
        if exc.code != "sample-status" and exc.code != "invalid-guest-work":
            refuse("short-work-control-invalid", f"wrong refusal class {exc.code}")
        # The acceptance gate maps actual insufficient work to the required
        # stable refusal name, irrespective of whether the candidate carried
        # `status=attempt` or `status=pass`.
        if short_work["frames"] >= MEASURED_FRAMES:
            refuse("short-work-control-invalid", "control unexpectedly completed all work")
        controls.append({"name": "short-work", "scenario": "short-work",
            "argv": short_argv, "exit_status": short_rc, "record": short,
            "actual_guest_work": short_work, "refusal": "invalid-guest-work",
            "status": "expected-refusal"})
    else:
        refuse("short-work-control-invalid", "short-work candidate passed the full validator")
    elapsed_ns = time.monotonic_ns() - started
    return {
        "schema": COLLECTION_SCHEMA,
        "source_head": git_output(source, "rev-parse", "HEAD").strip(),
        "source_manifest_sha256": current_source_manifest(source)[1],
        "build_directory": str(bin_dir),
        "driver_path": str(driver),
        "driver_sha256": sha_file(driver),
        "fixture": {"id": FIXTURE_ID, "path": str(rom), "sha256": FIXTURE_SHA256,
                    "source_commit": FIXTURE_SOURCE_COMMIT},
        "workload": {"scenario": "neutral", "mask": 0,
                     "warmup_frames": WARMUP_FRAMES,
                     "measured_frames": MEASURED_FRAMES},
        "modes": list(MODES if matrix else ("core",)),
        "samples_per_mode": repetitions,
        "samples": records,
        "neutral_replays": replay_records,
        "correctness": correctness,
        "controls": controls,
        "schedule": schedule,
        "collection_elapsed_ns": elapsed_ns,
    }


def parse_junit(path: Path) -> dict[str, Any]:
    data = read_regular(path, 1_000_000, "CTest JUnit")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        refuse("junit-malformed", str(exc))
    cases = list(root.iter("testcase"))
    if len(cases) != 1:
        refuse("junit-cardinality", f"expected exactly one testcase, got {len(cases)}")
    case = cases[0]
    if case.attrib.get("name") != "homebrew.rkanoid.gameplay":
        refuse("junit-wrong-test", str(case.attrib.get("name")))
    if any(case.find(tag) is not None for tag in ("failure", "error", "skipped")):
        refuse("junit-not-one-pass", "required row failed, errored, or skipped")
    if root.attrib.get("tests") not in (None, "1"):
        refuse("junit-count-mismatch", "suite count is not one")
    for key in ("failures", "errors", "skipped"):
        if root.attrib.get(key) not in (None, "0"):
            refuse("junit-not-one-pass", f"{key}={root.attrib.get(key)}")
    return {"testcase": case.attrib["name"], "tests": 1,
            "failures": 0, "errors": 0, "skipped": 0}


def check_collection(collection: Any, *, require_matrix: bool) -> dict[str, Any]:
    c = require_mapping(collection, "collection")
    if c.get("schema") != COLLECTION_SCHEMA:
        refuse("collection-schema-mismatch", str(c.get("schema")))
    expected_modes = list(MODES if require_matrix else ("core",))
    if c.get("modes") != expected_modes:
        refuse("wrong-mode", "collection mode set differs")
    count = SAMPLES_PER_MODE if require_matrix else 1
    if c.get("samples_per_mode") != count:
        refuse("missing-samples", "wrong samples_per_mode")
    driver_path = require_string(c.get("driver_path"), "collection.driver_path")
    require_sha(c.get("driver_sha256"), "collection.driver_sha256")
    fixture = require_mapping(c.get("fixture"), "collection.fixture")
    retained_rom_path = require_string(fixture.get("path"), "collection.fixture.path")
    fixture_sha256 = require_sha(fixture.get("sha256"), "collection.fixture.sha256")
    if fixture_sha256 != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", "collection fixture digest differs")
    rom_path = retained_rom_path
    if require_matrix:
        rom_path = require_string(fixture.get("invocation_path"),
                                  "collection.fixture.invocation_path")
        invocation_sha256 = require_sha(fixture.get("invocation_sha256"),
                                        "collection.fixture.invocation_sha256")
        if invocation_sha256 != fixture_sha256:
            refuse("wrong-admitted-digest", "invocation and retained fixture digests differ")
        build_path = Path(require_string(c.get("build_directory"),
                                         "collection.build_directory")).resolve()
        invocation = Path(rom_path)
        try:
            relative = invocation.relative_to(build_path)
        except ValueError:
            refuse("invalid-argv", "generated fixture invocation path is outside the build root")
        if (len(relative.parts) != 4 or
                not relative.parts[0].startswith("homebrew-rkanoid-") or
                relative.parts[1:] != ("generated", "fixtures", "rkanoid-fast-smoke.bin")):
            refuse("invalid-argv", "invocation path is not the admitted worker fixture")
    samples = require_list(c.get("samples"), "collection.samples")
    expected = len(expected_modes) * count
    if len(samples) != expected:
        refuse("missing-samples", f"expected {expected} samples, got {len(samples)}")
    seen: set[tuple[str, str, int]] = set()
    seen_ids: set[str] = set()
    for idx, row_any in enumerate(samples):
        row = require_mapping(row_any, f"samples[{idx}]")
        mode = require_string(row.get("mode"), f"samples[{idx}].mode")
        if mode not in expected_modes:
            refuse("wrong-mode", mode)
        if row.get("scenario") != "neutral" or row.get("sample_status") != "pass":
            refuse("nonneutral-timing-sample", f"sample {idx} is not a passing neutral timing sample")
        rep = require_int(row.get("repetition"), f"samples[{idx}].repetition", 1)
        key = (mode, "neutral", rep)
        if key in seen:
            refuse("duplicate-sample", str(key))
        seen.add(key)
        record = require_mapping(row.get("record"), f"samples[{idx}].record")
        read_driver_record(canonical_json_bytes(record), f"samples[{idx}].record")
        check_driver_argv(row.get("argv"), driver=driver_path, rom=rom_path,
                          mode=mode, scenario="neutral", untimed=False)
        sample_id = require_string(row.get("id"), f"samples[{idx}].id")
        if sample_id in seen_ids or record.get("id") != sample_id:
            refuse("duplicate-sample", sample_id)
        seen_ids.add(sample_id)
        guest_work_or_refusal(record, mode=mode, scenario="neutral", timed=True)
        valid_video(record)
        validate_mode_output(record, mode)
        window = require_mapping(record.get("window"), f"samples[{idx}].window")
        start_ns = require_int(window.get("start_ns"), "window.start_ns")
        end_ns = require_int(window.get("end_ns"), "window.end_ns")
        elapsed_ns = require_int(window.get("elapsed_ns"), "window.elapsed_ns", 1)
        if end_ns <= start_ns or end_ns - start_ns != elapsed_ns:
            refuse("invalid-timing", str(key))
    required = {(mode, "neutral", rep) for mode in expected_modes for rep in range(1, count + 1)}
    if seen != required:
        refuse("missing-samples", "sample key set differs from expected matrix")
    if require_matrix:
        for section, expected_len in (("neutral_replays", len(MODES)),
                                      ("correctness", len(MODES) * 2)):
            rows = require_list(c.get(section), section)
            if len(rows) != expected_len:
                refuse("missing-replay", f"{section} requires {expected_len} records")
        replays = require_list(c.get("neutral_replays"), "neutral_replays")
        for item_any in replays:
            item = require_mapping(item_any, "neutral replay")
            mode = require_string(item.get("mode"), "neutral replay mode")
            record = require_mapping(item.get("record"), "neutral replay record")
            read_driver_record(canonical_json_bytes(record), "neutral replay record")
            check_driver_argv(item.get("argv"), driver=driver_path, rom=rom_path,
                              mode=mode, scenario="neutral", untimed=True)
            replay_id = require_string(item.get("id"), "neutral replay id")
            if record.get("id") != replay_id or replay_id in seen_ids:
                refuse("duplicate-sample", replay_id)
            seen_ids.add(replay_id)
            if item.get("scenario") != "neutral":
                refuse("altered-replay", "neutral replay has a changed scenario")
            guest_work_or_refusal(record, mode=mode, scenario="neutral", timed=False)
            valid_video(record)
            validate_mode_output(record, mode)
            base = next(s["record"] for s in samples if s["mode"] == mode)
            if sample_guest_identity(record) != sample_guest_identity(base):
                refuse("altered-replay", mode)
            if output_identity(record) != output_identity(base):
                refuse("altered-replay", f"mode {mode} media/callback identity differs")
        correctness = require_list(c.get("correctness"), "correctness")
        seen_correct: set[tuple[str, str]] = set()
        for item_any in correctness:
            item = require_mapping(item_any, "correctness replay")
            mode = require_string(item.get("mode"), "correctness mode")
            scenario = require_string(item.get("scenario"), "correctness scenario")
            if mode not in MODES or scenario not in ("right", "no-right"):
                refuse("wrong-mode", f"correctness {mode}/{scenario}")
            record = require_mapping(item.get("record"), "correctness record")
            read_driver_record(canonical_json_bytes(record), "correctness record")
            check_driver_argv(item.get("argv"), driver=driver_path, rom=rom_path,
                              mode=mode, scenario=scenario, untimed=True)
            correctness_id = require_string(item.get("id"), "correctness id")
            if record.get("id") != correctness_id or correctness_id in seen_ids:
                refuse("duplicate-sample", correctness_id)
            seen_ids.add(correctness_id)
            guest_work_or_refusal(record, mode=mode, scenario=scenario, timed=False)
            valid_video(record)
            validate_mode_output(record, mode)
            pair = (mode, scenario)
            if pair in seen_correct:
                refuse("duplicate-sample", str(pair))
            seen_correct.add(pair)
        if seen_correct != {(mode, scenario) for mode in MODES for scenario in ("right", "no-right") }:
            refuse("missing-replay", "right/no-right correctness set differs")
    controls = require_list(c.get("controls"), "controls")
    if len(controls) != 1:
        refuse("missing-control", "exactly one short-work control is required")
    control = require_mapping(controls[0], "short-work control")
    if control.get("refusal") != "invalid-guest-work" or control.get("status") != "expected-refusal":
        refuse("wrong-control-refusal", "short-work did not refuse as invalid-guest-work")
    record = require_mapping(control.get("record"), "short-work candidate")
    read_driver_record(canonical_json_bytes(record), "short-work candidate")
    check_driver_argv(control.get("argv"), driver=driver_path, rom=rom_path,
                      mode="core", scenario="short-work", untimed=False)
    control_id = require_string(record.get("id"), "short-work id")
    if control_id in seen_ids:
        refuse("duplicate-sample", control_id)
    candidate_work = guest_work_or_refusal(record, mode="core", scenario="short-work",
        timed=True, allow_short=True)
    if candidate_work["frames"] >= MEASURED_FRAMES:
        refuse("wrong-control-refusal", "short-work completed full guest work")
    return c


def source_identity(root: Path, evidence_dir: Path) -> dict[str, Any]:
    require_exact_path(evidence_dir, expected_evidence_root(), "evidence directory")
    secure_evidence_directory()
    files, digest, head = current_source_manifest(root)
    # Preserve only effective non-HEAD input bytes; unchanged source remains
    # reconstructible from the full-history commit named by `head`.
    changed_text = git_output(root, "diff", "--name-only", "-z", head)
    untracked_text = git_output(root, "ls-files", "--others", "--exclude-standard", "-z")
    changed_names = {name for name in changed_text.split("\0") if name}
    untracked_names = {name for name in untracked_text.split("\0") if name}
    overlay_names = changed_names | untracked_names
    unexpected_names = sorted(overlay_names - SOURCE_OVERLAY_ALLOWLIST)
    if unexpected_names:
        refuse("unapproved-source-overlay", ", ".join(unexpected_names[:8]))
    supplement = ensure_secure_directory(evidence_dir / "source-supplement")
    overlay_rows: list[dict[str, Any]] = []
    for row in files:
        name = row["path"]
        current = root / name
        if name not in overlay_names:
            continue
        if row["kind"] != "file":
            refuse("unapproved-source-overlay", f"non-regular overlay file: {name}")
        relative = Path(name)
        parent = ensure_private_child_directory(supplement, relative.parent)
        target = parent / relative.name
        data = read_regular(current, 32_000_000, name)
        atomic_write_private_file(target, data, row["mode"])
        overlay_rows.append({"path": name, "kind": "file", "mode": row["mode"],
                             "sha256": row["sha256"], "size": row["size"]})
    deleted_paths = sorted(name for name in changed_names if not (root / name).exists())
    manifest = {"schema": "gamebloke.phase35-source-supplement/1",
                "base_head": head, "effective_manifest_sha256": digest,
                "files": overlay_rows, "deleted_paths": deleted_paths}
    manifest_path = evidence_dir / "source-supplement-manifest.json"
    manifest_digest = save_json(manifest_path, manifest)
    full_manifest = {"schema": "gamebloke.phase35-source-manifest/1",
                     "head": head, "sha256": digest, "files": files}
    full_manifest_path = evidence_dir / "effective-source-manifest.json"
    full_manifest_file_digest = save_json(full_manifest_path, full_manifest)
    return {"root": str(root), "head": head, "effective_manifest_sha256": digest,
            "effective_files": files, "manifest_path": str(manifest_path),
            "effective_manifest_path": str(full_manifest_path),
            "effective_manifest_file_sha256": full_manifest_file_digest,
            "supplement_root": str(supplement),
            "supplement_manifest_sha256": manifest_digest,
            "supplement_files": overlay_rows}


def toolchain_identity(root: Path, toolchain_root: Path) -> dict[str, Any]:
    machine = platform.machine().lower()
    system = platform.system().lower()
    host = "darwin-arm64" if system == "darwin" and machine in ("arm64", "aarch64") else None
    if system == "linux" and machine in ("x86_64", "amd64"):
        host = "linux-x64"
    if system == "linux" and machine in ("arm64", "aarch64"):
        host = "linux-arm64"
    if host is None:
        refuse("unsupported-toolchain-host", f"{platform.system()} {platform.machine()}")
    rc, out, _err, _elapsed = run_bounded(
        ["sh", str(root / "scripts/fetch-toolchain.sh"), "--check", "--host", host,
         "--root", str(toolchain_root), "--lock", str(root / "toolchain/arm-none-eabi.lock")],
        cwd=root, timeout=30, output_limit=200_000)
    line = out.decode("utf-8", "replace").strip()
    if rc != 0 or not line.startswith(f"toolchain-check PASSED host={host} "):
        refuse("toolchain-check-failed", line[-1000:])
    return {"root": str(toolchain_root), "host": host, "release": "15.2.1-1.1",
            "check_output": line,
            "lock_sha256": sha_file(root / "toolchain/arm-none-eabi.lock")}


def build_metadata(source: Path, build: Path) -> dict[str, Any]:
    cache = strict_cache(build / "CMakeCache.txt")
    compiler = Path(cache.get("CMAKE_C_COMPILER", ""))
    if not compiler.is_absolute() or not compiler.exists():
        refuse("compiler-identity-missing", str(compiler))
    compiler = compiler.resolve(strict=True)
    _rc, version, _err, _elapsed = run_bounded([str(compiler), "--version"], timeout=10,
                                                 output_limit=100_000)
    executable = resolve_driver(build)
    rc, commands_out, _err, _elapsed = run_bounded(
        ["ninja", "-C", str(build), "-t", "commands", "phase35_rkanoid"],
        timeout=30, output_limit=2_000_000, check=False)
    if rc != 0 or not commands_out.strip():
        refuse("build-commands-missing", str(build))
    compile_json = read_regular(build / "compile_commands.json", 16_000_000,
                                "compile_commands.json")
    compile_commands = strict_json_bytes(compile_json, 16_000_000,
                                         "compile_commands.json")
    if not isinstance(compile_commands, list):
        refuse("build-commands-malformed", "compile_commands must be an array")
    return {
        "path": str(build), "generator": cache.get("CMAKE_GENERATOR", ""),
        "build_type": cache.get("CMAKE_BUILD_TYPE", ""),
        "architecture": platform.machine(), "system": platform.platform(),
        "cmake_version": command_version("cmake"),
        "ninja_version": command_version("ninja"),
        "compiler": {"path": str(compiler), "version": version.decode("utf-8", "replace").splitlines()[0]},
        "compile_commands_sha256": sha_bytes(compile_json),
        "compile_commands": compile_commands,
        "effective_target_commands": commands_out.decode("utf-8", "replace").splitlines(),
        "effective_target_commands_sha256": sha_bytes(commands_out),
        "executable": {"path": str(executable), "sha256": sha_file(executable)},
    }


def validate_build_command_records(build: dict[str, Any],
                                   observed_compile_commands: list[Any],
                                   observed_target_commands: list[str]) -> None:
    if require_list(build.get("compile_commands"), "build.compile_commands") != \
            observed_compile_commands:
        refuse("wrong-build-identity", "compile command records differ from compile_commands.json")
    if require_list(build.get("effective_target_commands"),
                    "build.effective_target_commands") != observed_target_commands:
        refuse("wrong-build-identity", "effective target command records differ from Ninja")


def strict_cache(path: Path) -> dict[str, str]:
    data = read_regular(path, 8_000_000, "CMakeCache.txt").decode("utf-8", "strict")
    result: dict[str, str] = {}
    for line in data.splitlines():
        if not line or line.startswith("#") or line.startswith("//") or ":" not in line or "=" not in line:
            continue
        left, value = line.split("=", 1)
        key = left.split(":", 1)[0]
        if key in result and result[key] != value:
            refuse("cmake-cache-duplicate", key)
        result[key] = value
    return result


def command_version(command: str) -> str:
    _rc, out, _err, _elapsed = run_bounded([command, "--version"], timeout=10,
                                             output_limit=100_000)
    return out.decode("utf-8", "replace").splitlines()[0]


def fixture_identity(root: Path, rom: Path) -> dict[str, Any]:
    expected_files = ((FIXTURE_LOCK, FIXTURE_LOCK_SHA256),
                      (FIXTURE_PATCH, FIXTURE_PATCH_SHA256),
                      (FIXTURE_LICENSE, FIXTURE_LICENSE_SHA256))
    files: dict[str, str] = {}
    for rel, expected in expected_files:
        actual = sha_file(root / rel, 1_000_000)
        if actual != expected:
            refuse("fixture-authority-mismatch", rel)
        files[rel] = actual
    notice_sha = sha_file(root / FIXTURE_NOTICE, 1_000_000)
    manifest_sha = sha_file(root / "tests/fixtures/manifest.json", 4_000_000)
    image_sha = sha_file(rom, 16_000_000)
    if image_sha != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", str(rom))
    return {"id": FIXTURE_ID, "url": FIXTURE_URL,
            "source_commit": FIXTURE_SOURCE_COMMIT,
            "source_lock": {"path": FIXTURE_LOCK, "sha256": files[FIXTURE_LOCK]},
            "fast_boot_patch": {"path": FIXTURE_PATCH, "sha256": files[FIXTURE_PATCH]},
            "admission_manifest": {"path": "tests/fixtures/manifest.json",
                                   "sha256": manifest_sha},
            "image": {"path": str(rom), "sha256": image_sha},
            "license": {"spdx": "MIT", "path": FIXTURE_LICENSE,
                        "sha256": files[FIXTURE_LICENSE]},
            "notice": {"path": FIXTURE_NOTICE, "sha256": notice_sha},
            "permitted_use": ["public-ci", "local-only"],
            "profile": PROFILE}


def summarize_samples(samples: list[dict[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for mode in MODES:
        durations = []
        for row in samples:
            if row["mode"] != mode:
                continue
            record = row["record"]
            elapsed = require_int(record["window"]["elapsed_ns"], "elapsed_ns", 1)
            durations.append(elapsed)
        if durations:
            fps = [MEASURED_FRAMES * 1_000_000_000 / d for d in durations]
            result[mode] = {
                "accepted_samples": len(durations),
                "elapsed_ns": {"min": min(durations), "median": sorted(durations)[len(durations) // 2],
                               "max": max(durations), "spread": max(durations) - min(durations)},
                "guest_fps": {"min": min(fps), "median": sorted(fps)[len(fps) // 2],
                              "max": max(fps), "spread": max(fps) - min(fps)},
                "missing": 0, "skipped": 0,
            }
    return result


def create_receipt(source: Path, build: Path, toolchain_root: Path,
                   collection_path: Path, receipt_path: Path,
                   timings: dict[str, Any], junit_path: Path | None) -> dict[str, Any]:
    root = source_root(source)
    collection = strict_json_file(collection_path, 32_000_000, "collection")
    check_collection(collection, require_matrix=True)
    evidence_dir = ensure_secure_directory(receipt_path.parent)
    require_exact_path(evidence_dir, expected_evidence_root(), "evidence directory")
    secure_evidence_directory()
    files, manifest_sha, head = current_source_manifest(root)
    if collection.get("source_head") != head:
        refuse("source-manifest-mismatch", "source HEAD changed during measurement")
    source_info = source_identity(root, evidence_dir)
    if source_info["effective_manifest_sha256"] != manifest_sha:
        refuse("source-manifest-mismatch", "source supplement digest mismatch")
    measured_manifest_path = evidence_dir / "phase35-source-manifest-as-run.json"
    require_exact_path(measured_manifest_path,
                       expected_evidence_root() / "phase35-source-manifest-as-run.json",
                       "measurement source manifest")
    if "measurement_source_manifest_path" in collection:
        require_exact_path(Path(require_string(collection.get("measurement_source_manifest_path"),
                                               "collection.measurement_source_manifest_path")),
                           measured_manifest_path, "collection measurement source manifest")
    measured_manifest_file_sha = sha_file(measured_manifest_path, 32_000_000)
    measured_manifest_sha = require_sha(collection.get(
        "measurement_source_manifest_sha256", collection.get("source_manifest_sha256")),
        "collection.measurement_source_manifest_sha256")
    if sha_file(measured_manifest_path, 32_000_000) != measured_manifest_file_sha:
        refuse("wrong-manifest-identity", "measurement source manifest file digest changed")
    measured_manifest = require_mapping(
        strict_json_file(measured_manifest_path, 32_000_000, "measurement source manifest"),
        "measurement source manifest")
    measured_rows = require_list(measured_manifest.get("files"),
                                 "measurement source manifest.files")
    if measured_manifest.get("schema") != "gamebloke.phase35-source-manifest/1" or \
            measured_manifest.get("head") != head or measured_manifest.get("sha256") != measured_manifest_sha or \
            sha_bytes(canonical_json_bytes(measured_rows)) != measured_manifest_sha:
        refuse("wrong-manifest-identity", "measurement source manifest fields differ")
    collection_manifest_path = evidence_dir / "phase35-source-manifest-current.json"
    require_exact_path(collection_manifest_path,
                       expected_evidence_root() / "phase35-source-manifest-current.json",
                       "collection source manifest")
    collection_manifest = require_mapping(strict_json_file(
        collection_manifest_path, 32_000_000, "collection source manifest"),
        "collection source manifest")
    collection_rows = require_list(collection_manifest.get("files"),
                                   "collection source manifest.files")
    collection_sha = require_sha(collection.get("source_manifest_sha256"),
                                 "collection.source_manifest_sha256")
    if collection_manifest.get("schema") != "gamebloke.phase35-source-manifest/1" or \
            collection_manifest.get("head") != head or collection_manifest.get("sha256") != collection_sha or \
            sha_bytes(canonical_json_bytes(collection_rows)) != collection_sha:
        refuse("source-manifest-mismatch", "collection source manifest differs from the measured collection")
    if collection.get("source_head") != measured_manifest.get("head") or \
            measured_manifest.get("head") != collection_manifest.get("head"):
        refuse("source-manifest-mismatch", "measurement and collection source HEADs differ")
    post_measurement_paths = changed_source_paths(measured_rows, collection_rows)
    post_collection_paths = changed_source_paths(collection_rows, files)
    if not set(post_measurement_paths + post_collection_paths).issubset(POST_MEASUREMENT_METADATA_PATHS):
        refuse("wrong-manifest-identity", "source changed outside post-measurement metadata")
    changed_paths = changed_source_paths(measured_rows, files)
    if not set(changed_paths).issubset(POST_MEASUREMENT_METADATA_PATHS):
        refuse("wrong-manifest-identity", "unexpected post-measurement source changes")
    source_info["measurement_manifest"] = {
        "path": str(measured_manifest_path),
        "file_sha256": measured_manifest_file_sha,
        "sha256": measured_manifest_sha,
        "changed_paths": changed_paths,
    }
    source_info["collection_manifest"] = {
        "path": str(collection_manifest_path),
        "file_sha256": sha_file(collection_manifest_path, 32_000_000),
        "sha256": collection_sha,
        "post_measurement_changed_paths": post_measurement_paths,
        "post_collection_changed_paths": post_collection_paths,
    }
    build_info = build_metadata(root, build.resolve(strict=True))
    toolchain = toolchain_identity(root, toolchain_root.resolve(strict=True))
    retained_rom = retained_fixture_path(collection["fixture"], evidence_dir)
    fixture = fixture_identity(root, retained_rom)
    fixture["invocation"] = {
        "path": require_string(collection["fixture"].get("invocation_path"),
                                "collection.fixture.invocation_path"),
        "sha256": require_sha(collection["fixture"].get("invocation_sha256"),
                              "collection.fixture.invocation_sha256"),
    }
    controls = collection["controls"]
    correctness = collection["correctness"]
    replays = collection["neutral_replays"]
    receipt: dict[str, Any] = {
        "schema": RECEIPT_SCHEMA,
        "source": source_info,
        "build": build_info,
        "host": {"system": platform.system(), "release": platform.release(),
                 "architecture": platform.machine(), "python": platform.python_version(),
                 "clock": "CLOCK_MONOTONIC"},
        "toolchain": toolchain,
        "fixture": fixture,
        "workload": {"scenario": "neutral", "logical_mask": 0,
                     "input_every_operation": 0,
                     "warmup_frames": WARMUP_FRAMES,
                     "measured_frames": MEASURED_FRAMES,
                     "video": {"format": "BGR555", "bytes": VIDEO_BYTES,
                               "rows": VIDEO_ROWS}},
        "modes": {mode: {"samples_required": SAMPLES_PER_MODE,
                         "samples_present": sum(1 for s in collection["samples"] if s["mode"] == mode),
                         "observation_boundary": mode_boundary(mode)} for mode in MODES},
        "samples": collection["samples"],
        "comparisons": summarize_samples(collection["samples"]),
        "correctness": correctness,
        "neutral_replays": replays,
        "controls": controls,
        "timings": {**timings, "collection_elapsed_ns": collection["collection_elapsed_ns"]},
        "phase36": {
            "selected_mode": "core", "scenario": "neutral",
            "sample_id": next(s["id"] for s in collection["samples"] if s["mode"] == "core"),
            "unprofiled_sample_argv": next(s["argv"] for s in collection["samples"]
                                            if s["mode"] == "core" and s["repetition"] == 1),
            "executable": build_info["executable"],
            "configure_argv": phase36_configure_argv(root, build, toolchain_root),
            "build_argv": ["cmake", "--build", str(build), "--target", "phase35_rkanoid", "gamebloke-run"],
            "neutral_replay_argv": [build_info["executable"]["path"], "--rom", fixture["image"]["path"],
                "--mode", "core", "--scenario", "neutral", "--untimed"],
            "profile_window_argv": [build_info["executable"]["path"], "--rom", fixture["image"]["path"],
                "--mode", "core", "--scenario", "neutral", "--window-markers"],
            "marker_format": {"enabled": False, "flag": "--window-markers",
                "clock": "CLOCK_MONOTONIC",
                "begin": "phase35-window begin pid=<pid> mono_ns=<ns> mode=<mode> scenario=<scenario>",
                "end": "phase35-window end pid=<pid> mono_ns=<ns> mode=<mode> scenario=<scenario>"},
            "fixture_reconstruction": {"source_commit": FIXTURE_SOURCE_COMMIT,
                "source_lock": FIXTURE_LOCK, "patch": FIXTURE_PATCH,
                "image_sha256": FIXTURE_SHA256},
            "source_locator": {"head": head, "manifest_sha256": manifest_sha,
                "supplement_manifest": source_info["manifest_path"]},
        },
    }
    if junit_path:
        arm_collection_path = junit_path.parent / "phase35-arm-single.json"
        receipt["arm_gate"] = {**parse_junit(junit_path),
            "junit_path": str(junit_path), "junit_sha256": sha_file(junit_path, 1_000_000),
            "collection_path": str(arm_collection_path),
            "collection_sha256": sha_file(arm_collection_path, 8_000_000)}
    return receipt


def mode_boundary(mode: str) -> dict[str, Any]:
    common = ["CPU/PPU guest execution", "neutral input", "raw guest frame available"]
    details = {
        "core": common + ["native core without PCM extraction"],
        "core-pcm": common + ["bounded raw PCM capture through core audio runner"],
        "retro-min": common + ["Libretro scheduling/conversion and counting video sink; audio callbacks absent"],
        "retro-video-hash": common + ["Libretro scheduling/conversion and hashing video sink; audio callbacks absent"],
        "retro-audio": common + ["Libretro scheduling, PCM capture/staging/queue/delivery and consuming batch callback"],
    }
    return {"includes": details[mode],
            "audio_synthesis_attribution": "not isolated" if mode == "retro-audio" else "not applicable"}


def validate_receipt(receipt: Any, *, verify_paths: bool = True) -> dict[str, Any]:
    doc = require_mapping(receipt, "receipt")
    if doc.get("schema") != RECEIPT_SCHEMA:
        refuse("receipt-schema-mismatch", str(doc.get("schema")))
    source = require_mapping(doc.get("source"), "source")
    build = require_mapping(doc.get("build"), "build")
    fixture = require_mapping(doc.get("fixture"), "fixture")
    workload = require_mapping(doc.get("workload"), "workload")
    phase36 = require_mapping(doc.get("phase36"), "phase36")
    trusted_source = trusted_source_root(
        Path(require_string(source.get("root"), "source.root")))
    trusted_build = trusted_build_root(
        Path(require_string(build.get("path"), "build.path")), trusted_source)
    toolchain = require_mapping(doc.get("toolchain"), "toolchain")
    trusted_toolchain = trusted_toolchain_root(
        Path(require_string(toolchain.get("root"), "toolchain.root")))
    effective_files = require_list(source.get("effective_files"), "source.effective_files")
    if sha_bytes(canonical_json_bytes(effective_files)) != source.get("effective_manifest_sha256"):
        refuse("wrong-manifest-identity", "effective manifest digest does not bind file rows")
    measurement_manifest = require_mapping(source.get("measurement_manifest"),
                                           "source.measurement_manifest")
    collection_manifest = require_mapping(source.get("collection_manifest"),
                                          "source.collection_manifest")
    require_string(measurement_manifest.get("path"), "source.measurement_manifest.path")
    require_sha(measurement_manifest.get("file_sha256"),
                "source.measurement_manifest.file_sha256")
    require_sha(measurement_manifest.get("sha256"), "source.measurement_manifest.sha256")
    evidence_root = expected_evidence_root()
    require_exact_path(Path(measurement_manifest["path"]),
                       evidence_root / "phase35-source-manifest-as-run.json",
                       "measurement source manifest")
    require_string(collection_manifest.get("path"), "source.collection_manifest.path")
    require_sha(collection_manifest.get("file_sha256"),
                "source.collection_manifest.file_sha256")
    require_sha(collection_manifest.get("sha256"), "source.collection_manifest.sha256")
    require_exact_path(Path(collection_manifest["path"]),
                       evidence_root / "phase35-source-manifest-current.json",
                       "collection source manifest")
    require_exact_path(Path(require_string(source.get("manifest_path"), "source.manifest_path")),
                       evidence_root / "source-supplement-manifest.json",
                       "source supplement manifest")
    require_exact_path(Path(require_string(source.get("effective_manifest_path"),
                                           "source.effective_manifest_path")),
                       evidence_root / "effective-source-manifest.json",
                       "effective source manifest")
    require_exact_path(Path(require_string(source.get("supplement_root"),
                                           "source.supplement_root")),
                       evidence_root / "source-supplement", "source supplement")
    changed_paths = [require_string(path, f"source.measurement_manifest.changed_paths[{index}]")
                     for index, path in enumerate(require_list(
                         measurement_manifest.get("changed_paths"),
                         "source.measurement_manifest.changed_paths"))]
    if changed_paths != sorted(set(changed_paths)) or \
            not set(changed_paths).issubset(POST_MEASUREMENT_METADATA_PATHS):
        refuse("wrong-manifest-identity", "measurement source changed_paths is unexpected")
    if fixture.get("id") != FIXTURE_ID:
        refuse("wrong-admitted-digest", "fixture id differs")
    image = require_mapping(fixture.get("image"), "fixture.image")
    if require_sha(image.get("sha256"), "fixture.image.sha256") != FIXTURE_SHA256:
        refuse("wrong-admitted-digest", "receipt image digest differs")
    invocation_image = require_mapping(fixture.get("invocation"), "fixture.invocation")
    require_string(invocation_image.get("path"), "fixture.invocation.path")
    if require_sha(invocation_image.get("sha256"), "fixture.invocation.sha256") != image.get("sha256"):
        refuse("wrong-admitted-digest", "generated and retained fixture digests differ")
    admission = require_mapping(fixture.get("admission_manifest"), "fixture.admission_manifest")
    if admission.get("path") != "tests/fixtures/manifest.json":
        refuse("fixture-authority-mismatch", "admission manifest path differs")
    fixture_files = (("source_lock", FIXTURE_LOCK, FIXTURE_LOCK_SHA256),
                     ("fast_boot_patch", FIXTURE_PATCH, FIXTURE_PATCH_SHA256),
                     ("license", FIXTURE_LICENSE, FIXTURE_LICENSE_SHA256))
    for key, expected_path, expected_sha in fixture_files:
        item = require_mapping(fixture.get(key), f"fixture.{key}")
        if item.get("path") != expected_path or \
                require_sha(item.get("sha256"), f"fixture.{key}.sha256") != expected_sha:
            refuse("fixture-authority-mismatch", f"{key} path or digest differs")
    notice = require_mapping(fixture.get("notice"), "fixture.notice")
    if notice.get("path") != FIXTURE_NOTICE:
        refuse("fixture-authority-mismatch", "notice path differs")
    require_sha(notice.get("sha256"), "fixture.notice.sha256")
    if require_mapping(fixture.get("license"), "fixture.license").get("spdx") != "MIT":
        refuse("fixture-authority-mismatch", "license identifier differs")
    if verify_paths:
        evidence_dir = secure_evidence_directory()
        measurement_path = Path(require_string(measurement_manifest.get("path"),
                                               "source.measurement_manifest.path"))
        require_exact_path(measurement_path,
                           evidence_dir / "phase35-source-manifest-as-run.json",
                           "measurement manifest")
        if sha_file(measurement_path, 32_000_000) != measurement_manifest.get("file_sha256"):
            refuse("wrong-manifest-identity", "measurement source manifest file changed")
        measured = strict_json_file(measurement_path, 32_000_000,
                                    "measurement source manifest")
        measured_rows = require_list(measured.get("files"), "measurement source files")
        if measured.get("schema") != "gamebloke.phase35-source-manifest/1" or \
                measured.get("head") != source.get("head") or \
                measured.get("sha256") != measurement_manifest.get("sha256") or \
                sha_bytes(canonical_json_bytes(measured_rows)) != measurement_manifest.get("sha256"):
            refuse("wrong-manifest-identity", "measurement source manifest fields differ")
        collection_manifest_path = Path(require_string(collection_manifest.get("path"),
                                                       "source.collection_manifest.path"))
        require_exact_path(collection_manifest_path,
                           evidence_dir / "phase35-source-manifest-current.json",
                           "collection source manifest")
        if sha_file(collection_manifest_path, 32_000_000) != collection_manifest.get("file_sha256"):
            refuse("wrong-manifest-identity", "collection source manifest file digest changed")
        collected = require_mapping(strict_json_file(collection_manifest_path, 32_000_000,
                                                     "collection source manifest"),
                                    "collection source manifest")
        collection_rows = require_list(collected.get("files"), "collection source files")
        if collected.get("schema") != "gamebloke.phase35-source-manifest/1" or \
                collected.get("head") != source.get("head") or \
                collected.get("sha256") != collection_manifest.get("sha256") or \
                sha_bytes(canonical_json_bytes(collection_rows)) != collection_manifest.get("sha256"):
            refuse("wrong-manifest-identity", "collection source manifest fields differ")
        if collection_manifest.get("sha256") != sha_bytes(canonical_json_bytes(collection_rows)):
            refuse("wrong-manifest-identity", "collection source manifest digest differs")
        measured_to_collection = changed_source_paths(measured_rows, collection_rows)
        collection_to_current = changed_source_paths(collection_rows, effective_files)
        if measured_to_collection != collection_manifest.get("post_measurement_changed_paths") or \
                collection_to_current != collection_manifest.get("post_collection_changed_paths") or \
                not set(measured_to_collection + collection_to_current).issubset(POST_MEASUREMENT_METADATA_PATHS):
            refuse("wrong-manifest-identity", "collection source deltas differ")
        if collection_manifest.get("sha256") != sha_bytes(canonical_json_bytes(collection_rows)):
            refuse("wrong-manifest-identity", "collection source manifest digest differs")
        measured_by_path = {require_string(row.get("path"), "measurement file.path"): row
                            for row in measured_rows}
        current_by_path = {require_string(row.get("path"), "source file.path"): row
                           for row in effective_files}
        changed_paths = sorted(path for path in current_by_path.keys() | measured_by_path.keys()
                               if current_by_path.get(path) != measured_by_path.get(path))
        if changed_paths != measurement_manifest.get("changed_paths") or \
                not set(changed_paths).issubset(POST_MEASUREMENT_METADATA_PATHS):
            refuse("wrong-manifest-identity", "post-measurement source delta differs")
        retained_fixture_path({"path": require_string(image.get("path"),
                                                       "fixture.image.path")},
                              measurement_path.parent)
        fixture_root = trusted_source
        if sha_file(fixture_root / "tests/fixtures/manifest.json", 4_000_000) != admission.get("sha256"):
            refuse("fixture-authority-mismatch", "admission manifest digest changed")
        for key, rel, expected in fixture_files:
            if sha_file(fixture_root / rel, 1_000_000) != expected:
                refuse("fixture-authority-mismatch", rel)
        if sha_file(fixture_root / FIXTURE_NOTICE, 1_000_000) != notice.get("sha256"):
            refuse("fixture-authority-mismatch", FIXTURE_NOTICE)
    if fixture.get("source_commit") != FIXTURE_SOURCE_COMMIT or \
            fixture.get("url") != FIXTURE_URL or fixture.get("profile") != PROFILE:
        refuse("fixture-authority-mismatch", "fixture source/profile identity differs")
    if fixture.get("permitted_use") != ["public-ci", "local-only"]:
        refuse("fixture-authority-mismatch", "fixture permitted-use declaration differs")
    if workload.get("scenario") != "neutral" or workload.get("logical_mask") != 0 or workload.get("input_every_operation") != 0:
        refuse("nonneutral-timing-sample", "receipt workload is not fixed neutral input")
    if workload.get("warmup_frames") != WARMUP_FRAMES or workload.get("measured_frames") != MEASURED_FRAMES:
        refuse("invalid-guest-work", "receipt workload cardinality differs")
    if verify_paths:
        root = trusted_source
        actual_files, actual_digest, actual_head = current_source_manifest(root)
        if actual_head != source.get("head") or actual_digest != source.get("effective_manifest_sha256"):
            refuse("wrong-manifest-identity", "source manifest or HEAD changed")
        expected_files = source.get("effective_files")
        if expected_files != actual_files:
            refuse("wrong-manifest-identity", "source file manifest differs")
        exe = require_mapping(build.get("executable"), "build.executable")
        exe_path = Path(require_string(exe.get("path"), "build.executable.path"))
        if exe_path != resolve_driver(trusted_build):
            refuse("wrong-executable-identity", "receipt executable is not the task-owned target")
        if sha_file(exe_path) != exe.get("sha256"):
            refuse("wrong-executable-identity", str(exe_path))
        build_path = trusted_build
        if build.get("build_type") != "Release" or build.get("generator") != "Ninja":
            refuse("wrong-build-identity", "benchmark must use Release/Ninja")
        cache = strict_cache(build_path / "CMakeCache.txt")
        if cache.get("CMAKE_COMPILE_WARNING_AS_ERROR") != "ON":
            refuse("wrong-build-identity", "Release build did not enable warning-as-error")
        if exe_path != resolve_driver(build_path):
            refuse("wrong-executable-identity", "driver path differs from the admitted target")
        compile_commands_path = build_path / "compile_commands.json"
        compile_commands_raw = read_regular(compile_commands_path, 16_000_000,
                                            "compile_commands.json")
        if sha_bytes(compile_commands_raw) != build.get("compile_commands_sha256"):
            refuse("wrong-build-identity", "compile_commands.json digest changed")
        compile_commands = strict_json_bytes(compile_commands_raw, 16_000_000,
                                             "compile_commands.json")
        if not isinstance(compile_commands, list):
            refuse("build-commands-malformed", "compile_commands must be an array")
        compile_files = {str(Path(row.get("file", "")).resolve())
                         for row in require_list(compile_commands, "compile_commands")
                         if isinstance(row, dict)}
        for rel in ("tests/benchmarks/phase35_rkanoid.c",
                    "tests/benchmarks/phase35_libretro.c", "runner/sha256.c"):
            if str((root / rel).resolve()) not in compile_files:
                refuse("wrong-build-identity", f"compiled target omitted {rel}")
        rc, target_commands, _err, _elapsed = run_bounded(
            ["ninja", "-C", str(build_path), "-t", "commands", "phase35_rkanoid"],
            timeout=30, output_limit=2_000_000, check=False)
        if rc != 0 or sha_bytes(target_commands) != build.get("effective_target_commands_sha256"):
            refuse("wrong-build-identity", "effective compile/link command record differs")
        validate_build_command_records(
            build,
            compile_commands,
            target_commands.decode("utf-8", "replace").splitlines())
        arm_gate = require_mapping(doc.get("arm_gate"), "arm_gate")
        junit_path = Path(require_string(arm_gate.get("junit_path"), "arm_gate.junit_path"))
        require_exact_path(junit_path, evidence_dir / "phase35-arm-single.xml",
                           "ARM JUnit evidence")
        if sha_file(junit_path, 1_000_000) != arm_gate.get("junit_sha256"):
            refuse("wrong-arm-gate-identity", "JUnit evidence digest changed")
        parsed_gate = parse_junit(junit_path)
        if any(arm_gate.get(key) != parsed_gate[key] for key in parsed_gate):
            refuse("wrong-arm-gate-identity", "JUnit evidence no longer shows one passed row")
        arm_collection_path = Path(require_string(arm_gate.get("collection_path"),
                                                  "arm_gate.collection_path"))
        require_exact_path(arm_collection_path, evidence_dir / "phase35-arm-single.json",
                           "ARM collection evidence")
        if sha_file(arm_collection_path, 8_000_000) != arm_gate.get("collection_sha256"):
            refuse("wrong-arm-gate-identity", "one-sample collection digest changed")
        check_collection(strict_json_file(arm_collection_path, 8_000_000,
                                           "one-sample collection"), require_matrix=False)
        manifest_path = Path(require_string(source.get("manifest_path"), "source.manifest_path"))
        require_exact_path(manifest_path, evidence_dir / "source-supplement-manifest.json",
                           "source supplement manifest")
        require_exact_path(Path(require_string(source.get("effective_manifest_path"),
                                               "source.effective_manifest_path")),
                           evidence_dir / "effective-source-manifest.json",
                           "effective source manifest")
        require_exact_path(Path(require_string(source.get("supplement_root"),
                                               "source.supplement_root")),
                           evidence_dir / "source-supplement", "source supplement")
        supplement_root = Path(require_string(source.get("supplement_root"),
                                              "source.supplement_root"))
        require_private_directory(supplement_root)
        manifest = strict_json_file(manifest_path, 8_000_000, "source supplement manifest")
        if sha_file(manifest_path) != source.get("supplement_manifest_sha256"):
            refuse("wrong-manifest-identity", "source supplement manifest digest changed")
        if set(manifest) != {"schema", "base_head", "effective_manifest_sha256", "files", "deleted_paths"} or \
                manifest.get("schema") != "gamebloke.phase35-source-supplement/1" or \
                manifest.get("base_head") != source.get("head") or \
                manifest.get("effective_manifest_sha256") != source.get("effective_manifest_sha256") or \
                manifest.get("files") != source.get("supplement_files"):
            refuse("wrong-manifest-identity", "source supplement manifest fields differ")
        supplement_files = require_list(manifest.get("files"), "supplement.files")
        for item_any in supplement_files:
            item = require_mapping(item_any, "supplement file")
            rel = Path(require_string(item.get("path"), "supplement.path"))
            if rel.is_absolute() or ".." in rel.parts or rel.as_posix() not in SOURCE_OVERLAY_ALLOWLIST:
                refuse("wrong-manifest-identity", "unsafe source supplement path")
            path = supplement_root / rel
            kind = item.get("kind")
            if kind != "file":
                refuse("wrong-manifest-identity", f"unknown supplement kind {kind}")
            parent = supplement_root
            for part in rel.parts[:-1]:
                parent = parent / part
                try:
                    info = parent.lstat()
                except OSError as exc:
                    refuse("wrong-manifest-identity", f"unsafe supplement parent {parent}: {exc}")
                if not stat.S_ISDIR(info.st_mode) or stat.S_ISLNK(info.st_mode):
                    refuse("wrong-manifest-identity", f"unsafe supplement parent {parent}")
            if sha_file(path, 32_000_000) != item.get("sha256"):
                refuse("wrong-manifest-identity", str(rel))
            if stat.S_IMODE(path.stat().st_mode) != item.get("mode"):
                refuse("wrong-manifest-identity", f"mode differs for {rel}")
        full_manifest_path = Path(require_string(source.get("effective_manifest_path"),
                                                 "source.effective_manifest_path"))
        full_manifest = strict_json_file(full_manifest_path, 32_000_000, "effective source manifest")
        if sha_file(full_manifest_path, 32_000_000) != source.get("effective_manifest_file_sha256"):
            refuse("wrong-manifest-identity", "effective source manifest file digest changed")
        if set(full_manifest) != {"schema", "head", "sha256", "files"} or \
                full_manifest.get("schema") != "gamebloke.phase35-source-manifest/1":
            refuse("wrong-manifest-identity", "effective source manifest schema differs")
        if full_manifest.get("sha256") != source.get("effective_manifest_sha256") or \
                full_manifest.get("files") != effective_files:
            refuse("wrong-manifest-identity", "effective source manifest file differs")
        if full_manifest.get("head") != source.get("head"):
            refuse("wrong-manifest-identity", "effective source manifest HEAD differs")
    modes = require_mapping(doc.get("modes"), "modes")
    if set(modes.keys()) != set(MODES):
        refuse("wrong-mode", "mode set/order differs")
    for mode in MODES:
        row = require_mapping(modes[mode], f"modes.{mode}")
        if row.get("samples_required") != SAMPLES_PER_MODE or row.get("samples_present") != SAMPLES_PER_MODE:
            refuse("missing-samples", mode)
    build_executable = require_mapping(build.get("executable"), "build.executable")
    collection = {"schema": COLLECTION_SCHEMA, "modes": list(MODES),
        "samples_per_mode": SAMPLES_PER_MODE, "samples": doc.get("samples"),
        "source_head": source.get("head"),
        "source_manifest_sha256": collection_manifest.get("sha256"),
        "build_directory": build.get("path"),
        "driver_path": build_executable.get("path"),
        "driver_sha256": build_executable.get("sha256"),
        "fixture": {"path": image.get("path"), "sha256": image.get("sha256"),
            "invocation_path": invocation_image.get("path"),
            "invocation_sha256": invocation_image.get("sha256")},
        "neutral_replays": doc.get("neutral_replays"),
        "correctness": doc.get("correctness"), "controls": doc.get("controls")}
    check_collection(collection, require_matrix=True)
    if collection.get("driver_sha256") != build_executable.get("sha256"):
        refuse("wrong-executable-identity", "sample worker executable digest differs from receipt")
    if collection.get("source_head") != source.get("head") or \
            collection.get("source_manifest_sha256") != collection_manifest.get("sha256"):
        refuse("wrong-manifest-identity", "sample collection source binding differs from receipt")
    if collection.get("build_directory") != build.get("path"):
        refuse("wrong-build-identity", "sample collection build directory differs")
    timings = require_mapping(doc.get("timings"), "timings")
    if require_int(timings.get("matrix_collection_elapsed_ns"),
                   "timings.matrix_collection_elapsed_ns", 1) != \
            require_int(timings.get("collection_elapsed_ns"),
                        "timings.collection_elapsed_ns", 1):
        refuse("wrong-build-identity", "matrix collection duration fields differ")
    worker_status = require_string(timings.get("matrix_worker_outer_status"),
                                   "timings.matrix_worker_outer_status")
    if worker_status == "measured":
        require_int(timings.get("matrix_worker_outer_elapsed_ns"),
                    "timings.matrix_worker_outer_elapsed_ns", 1)
        if timings.get("matrix_worker_outer_reason") is not None:
            refuse("wrong-build-identity", "measured matrix worker has an unavailable reason")
    elif worker_status == "unavailable":
        if timings.get("matrix_worker_outer_elapsed_ns") is not None:
            refuse("wrong-build-identity", "unavailable matrix worker has an elapsed value")
        require_string(timings.get("matrix_worker_outer_reason"),
                       "timings.matrix_worker_outer_reason")
    else:
        refuse("wrong-build-identity", "matrix worker timing status is unknown")
    comparisons = summarize_samples(collection["samples"])
    if doc.get("comparisons") != comparisons:
        refuse("altered-summary", "derived sample summaries differ")
    if phase36.get("selected_mode") != "core" or phase36.get("scenario") != "neutral":
        refuse("wrong-mode", "Phase 36 handoff must select core/neutral")
    selected = next(s for s in doc["samples"] if s["mode"] == "core" and s["repetition"] == 1)
    if phase36.get("sample_id") != selected.get("id"):
        refuse("altered-replay", "selected sample does not match handoff")
    if phase36.get("unprofiled_sample_argv") != selected.get("argv"):
        refuse("altered-replay", "unprofiled selected sample argv differs")
    if phase36.get("executable") != build.get("executable"):
        refuse("wrong-executable-identity", "Phase 36 executable binding differs")
    source_root_path = trusted_source
    build_path_for_replay = trusted_build
    expected_configure = phase36_configure_argv(source_root_path, build_path_for_replay,
        trusted_toolchain)
    if phase36.get("configure_argv") != expected_configure:
        refuse("wrong-build-identity", "Phase 36 configure argv does not match the Release build")
    expected_build_argv = ["cmake", "--build", str(build_path_for_replay),
                           "--target", "phase35_rkanoid", "gamebloke-run"]
    if phase36.get("build_argv") != expected_build_argv:
        refuse("wrong-build-identity", "Phase 36 build argv does not match the Release build")
    expected_source_locator = {
        "head": source.get("head"),
        "manifest_sha256": source.get("effective_manifest_sha256"),
        "supplement_manifest": source.get("manifest_path"),
    }
    if phase36.get("source_locator") != expected_source_locator:
        refuse("wrong-manifest-identity", "Phase 36 source locator does not bind the receipt source")
    expected_reconstruction = {
        "source_commit": FIXTURE_SOURCE_COMMIT,
        "source_lock": FIXTURE_LOCK,
        "patch": FIXTURE_PATCH,
        "image_sha256": FIXTURE_SHA256,
    }
    if phase36.get("fixture_reconstruction") != expected_reconstruction:
        refuse("fixture-authority-mismatch", "fixture reconstruction metadata differs")
    replay_argv = require_list(phase36.get("neutral_replay_argv"), "phase36.neutral_replay_argv")
    sample_argv = require_list(phase36.get("unprofiled_sample_argv"), "phase36.unprofiled_sample_argv")
    profile_argv = require_list(phase36.get("profile_window_argv"), "phase36.profile_window_argv")
    if "--mode" not in replay_argv or replay_argv[replay_argv.index("--mode") + 1:replay_argv.index("--mode") + 2] != ["core"]:
        refuse("altered-replay", "replay argv does not select core")
    if "--scenario" not in replay_argv or replay_argv[replay_argv.index("--scenario") + 1:replay_argv.index("--scenario") + 2] != ["neutral"]:
        refuse("altered-replay", "replay argv is not neutral")
    if "--untimed" not in replay_argv:
        refuse("altered-replay", "Phase 36 replay must omit timing and throughput")
    if "--window-markers" not in profile_argv or "--untimed" in profile_argv:
        refuse("altered-replay", "profiler handoff must use the timed marker window")
    if "--untimed" in sample_argv or "--window-markers" in sample_argv:
        refuse("altered-replay", "handoff sample must be an unprofiled timed measurement")
    expected_exe = require_string(build["executable"].get("path"), "build.executable.path")
    expected_rom = require_string(image.get("path"), "fixture.image.path")
    expected_common = [expected_exe, "--rom", expected_rom, "--mode", "core", "--scenario", "neutral"]
    if replay_argv != expected_common + ["--untimed"] or \
            profile_argv != expected_common + ["--window-markers"]:
        refuse("altered-replay", "Phase 36 replay argv does not bind the selected executable/image")
    marker_format = require_mapping(phase36.get("marker_format"), "phase36.marker_format")
    if marker_format.get("enabled") is not False or marker_format.get("flag") != "--window-markers" or \
            marker_format.get("clock") != "CLOCK_MONOTONIC" or \
            not isinstance(marker_format.get("begin"), str) or not isinstance(marker_format.get("end"), str):
        refuse("altered-replay", "Phase 36 marker format is missing or enabled in baseline timing")
    if verify_paths:
        expected_toolchain = toolchain_identity(root, trusted_toolchain)
        if any(expected_toolchain.get(key) != toolchain.get(key)
               for key in ("root", "host", "release", "check_output", "lock_sha256")):
            refuse("wrong-toolchain-identity", "pinned ARM toolchain check differs")
    return doc


def mutate_path(obj: Any, path: tuple[Any, ...], value: Any) -> None:
    current = obj
    for key in path[:-1]:
        current = current[key]
    current[path[-1]] = value


def self_test(receipt: dict[str, Any]) -> None:
    # Round-trip through the on-disk JSON representation so the test exercises
    # independent fields and cannot inherit Python object aliasing.
    receipt = require_mapping(strict_json_bytes(canonical_json_bytes(receipt),
                                                64_000_000, "self-test receipt"),
                              "self-test receipt")
    self_test_build_command_records(require_mapping(receipt.get("build"), "build"))
    cases = [
        ("receipt-selected-source-root", ("source", "root"),
         str(project_root()), "unsafe-path"),
        ("receipt-selected-build-root", ("build", "path"),
         str(project_root() / "build"), "unsafe-path"),
        ("receipt-selected-toolchain-root", ("toolchain", "root"),
         str(project_root() / "private"), "unsafe-path"),
        ("receipt-selected-measurement-manifest", ("source", "measurement_manifest", "path"),
         "/tmp/outside-measurement.json", "unsafe-path"),
        ("receipt-selected-collection-manifest", ("source", "collection_manifest", "path"),
         "/tmp/outside-collection.json", "unsafe-path"),
        ("receipt-selected-supplement-manifest", ("source", "manifest_path"),
         "/tmp/outside-supplement.json", "unsafe-path"),
        ("receipt-selected-fixture-lock", ("fixture", "source_lock", "path"),
         "../../outside.lock", "fixture-authority-mismatch"),
        ("receipt-selected-notice", ("fixture", "notice", "path"),
         "../../outside-notice.md", "fixture-authority-mismatch"),
        ("altered-build-handoff", ("phase36", "build_argv"),
         ["cmake", "--build", "/tmp/other-build"], "wrong-build-identity"),
        ("altered-source-locator", ("phase36", "source_locator", "supplement_manifest"),
         "/tmp/other-manifest.json", "wrong-manifest-identity"),
        ("altered-fixture-reconstruction", ("phase36", "fixture_reconstruction", "image_sha256"),
         "0" * 64, "fixture-authority-mismatch"),
        ("wrong-image", ("fixture", "image", "sha256"), "0" * 64, "wrong-admitted-digest"),
        ("wrong-manifest", ("source", "effective_manifest_sha256"), "0" * 64, "wrong-manifest-identity"),
        ("unexpected-measurement-delta", ("source", "measurement_manifest", "changed_paths"),
         ["unrelated.c"], "wrong-manifest-identity"),
        ("malformed-measurement-delta-entry", ("source", "measurement_manifest", "changed_paths"),
         [{}], "wrong-type"),
        ("wrong-executable", ("build", "executable", "sha256"), "0" * 64, "wrong-executable-identity"),
        ("wrong-generated-image", ("fixture", "invocation", "sha256"), "0" * 64, "wrong-admitted-digest"),
        ("wrong-generated-path", ("fixture", "invocation", "path"),
         "/tmp/not-the-admitted-worker/rkanoid-fast-smoke.bin", "invalid-argv"),
        ("wrong-configure-argv", ("phase36", "configure_argv"),
         ["cmake", "-S", "source", "-B", "build"], "wrong-build-identity"),
        ("unknown-matrix-worker-timing", ("timings", "matrix_worker_outer_status"),
         "unknown", "wrong-build-identity"),
        ("wrong-mode", ("phase36", "selected_mode"), "retro-audio", "wrong-mode"),
        ("replay-field", ("phase36", "neutral_replay_argv"), ["phase35_rkanoid", "--mode", "retro-audio", "--scenario", "neutral", "--untimed"], "altered-replay"),
    ]
    for name, path, value, expected in cases:
        sample = copy.deepcopy(receipt)
        mutate_path(sample, path, value)
        expect_refusal(sample, expected, name)
    sample = copy.deepcopy(receipt)
    sample["samples"][0]["record"]["mode"] = "not-a-mode"
    expect_refusal(sample, "wrong-mode", "wrong-sample-mode")
    # Matrix failures are exercised from a complete valid receipt and each
    # mutation changes only the field named by the case.
    cases2: list[tuple[str, Any, str]] = []
    sample = copy.deepcopy(receipt)
    sample["samples"].pop()
    cases2.append(("missing-sample", sample, "missing-samples"))
    sample = copy.deepcopy(receipt)
    sample["samples"][0]["sample_status"] = "skipped"
    cases2.append(("skipped-sample", sample, "nonneutral-timing-sample"))
    sample = copy.deepcopy(receipt)
    sample["samples"][-1] = copy.deepcopy(sample["samples"][0])
    cases2.append(("duplicate-sample", sample, "duplicate-sample"))
    sample = copy.deepcopy(receipt)
    sample["samples"][0]["record"]["window"]["end_ns"] = sample["samples"][0]["record"]["window"]["start_ns"]
    cases2.append(("bad-timing", sample, "invalid-timing"))
    sample = copy.deepcopy(receipt)
    sample["samples"][0]["record"]["work"]["measured_frames"] = 1
    cases2.append(("short-work", sample, "invalid-guest-work"))
    sample = copy.deepcopy(receipt)
    callback_sample = next((row for row in sample["samples"]
                            if row.get("mode") == "retro-audio"), None)
    if callback_sample is None:
        refuse("self-test-missing-input", "retro-audio sample required for callback short-work control")
    callbacks = require_mapping(callback_sample["record"].get("callbacks"),
                                "retro-audio.callbacks")
    if require_int(callbacks.get("audio_calls"), "retro-audio.callbacks.audio_calls", 1) < 1 or \
            require_int(callbacks.get("video_calls"), "retro-audio.callbacks.video_calls", 1) < 1:
        refuse("self-test-missing-input", "retro-audio sample must record positive audio/video callbacks")
    callback_sample["record"]["work"]["measured_frames"] = 1
    cases2.append(("short-work-with-positive-callbacks", sample, "invalid-guest-work"))
    sample = copy.deepcopy(receipt)
    sample["samples"][0]["record"]["video"]["state"] = "invalid"
    cases2.append(("invalid-frame", sample, "invalid-frame"))
    sample = copy.deepcopy(receipt)
    sample["samples"][0]["scenario"] = "right"
    cases2.append(("nonneutral", sample, "nonneutral-timing-sample"))
    for name, value, expected in cases2:
        expect_refusal(value, expected, name)
    for raw, expected, label in ((b'{"x":1,"x":2}', "duplicate-key", "duplicate-json-key"),
                                 (b'{"x":NaN}', "invalid-json-constant", "nonfinite-json")):
        try:
            strict_json_bytes(raw, 128, label)
        except BenchError as exc:
            if exc.code != expected:
                refuse("self-test-wrong-refusal", f"{label}: expected {expected}, got {exc.code}")
        else:
            refuse("self-test-accepted-invalid", label)
    for value, maximum, label in ((float("inf"), MAX_DRIVER_TIMEOUT_SECONDS, "infinite replay"),
                                  (float("nan"), MAX_DRIVER_TIMEOUT_SECONDS, "NaN replay"),
                                  (0.0, MAX_DRIVER_TIMEOUT_SECONDS, "zero replay"),
                                  (-1.0, MAX_DRIVER_TIMEOUT_SECONDS, "negative replay"),
                                  (MAX_DRIVER_TIMEOUT_SECONDS + 1,
                                   MAX_DRIVER_TIMEOUT_SECONDS, "oversized replay"),
                                  (MAX_COLLECTION_TIMEOUT_SECONDS + 1,
                                   MAX_COLLECTION_TIMEOUT_SECONDS, "oversized collection")):
        try:
            validate_timeout(value, maximum=maximum, label=label)
        except BenchError as exc:
            if exc.code != "invalid-timeout":
                refuse("self-test-wrong-refusal", f"{label}: expected invalid-timeout, got {exc.code}")
        else:
            refuse("self-test-accepted-invalid", label)
    self_test_process_group_cleanup()
    self_test_process_launch_deadline()
    self_test_selector_setup_cleanup()


def self_test_build_command_records(build: dict[str, Any]) -> None:
    observed_compile_commands = copy.deepcopy(
        require_list(build.get("compile_commands"), "build.compile_commands"))
    observed_target_commands = copy.deepcopy(
        require_list(build.get("effective_target_commands"),
                     "build.effective_target_commands"))
    validate_build_command_records(build, observed_compile_commands,
                                   observed_target_commands)

    compile_sample = copy.deepcopy(build)
    compile_records = require_list(compile_sample.get("compile_commands"),
                                  "build.compile_commands")
    if not compile_records or not isinstance(compile_records[0], dict) or \
            not isinstance(compile_records[0].get("command"), str):
        refuse("self-test-missing-input", "compile command record required")
    compile_records[0]["command"] += " --receipt-self-test-tamper"
    expect_build_command_refusal(compile_sample, observed_compile_commands,
                                 observed_target_commands, "altered-compile-command-array")

    target_sample = copy.deepcopy(build)
    target_records = require_list(target_sample.get("effective_target_commands"),
                                 "build.effective_target_commands")
    if not target_records or not isinstance(target_records[0], str):
        refuse("self-test-missing-input", "effective target command record required")
    target_records[0] += " --receipt-self-test-tamper"
    expect_build_command_refusal(target_sample, observed_compile_commands,
                                 observed_target_commands, "altered-target-command-array")


def expect_build_command_refusal(build: dict[str, Any],
                                 observed_compile_commands: list[Any],
                                 observed_target_commands: list[str],
                                 label: str) -> None:
    try:
        validate_build_command_records(build, observed_compile_commands,
                                       observed_target_commands)
    except BenchError as exc:
        if exc.code == "wrong-build-identity":
            return
        refuse("self-test-wrong-refusal", f"{label}: expected wrong-build-identity, got {exc.code}")
    refuse("self-test-accepted-invalid", label)


def self_test_process_group_cleanup() -> None:
    if os.name != "posix":
        return
    with tempfile.TemporaryDirectory(prefix="gamebloke-phase35-process-group-") as temp_dir:
        marker = Path(temp_dir) / "escaped-descendant"
        descendant = (
            "import signal,sys,time; "
            "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
            "time.sleep(0.7); open(sys.argv[1], 'wb').close()"
        )
        parent = (
            "import subprocess,sys,time; "
            "subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2]], "
            "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(10)"
        )
        try:
            run_bounded([sys.executable, "-c", parent, descendant, str(marker)],
                        timeout=0.1, check=False)
        except BenchError as exc:
            if exc.code != "process-timeout":
                refuse("self-test-wrong-refusal",
                       f"descendant cleanup: expected process-timeout, got {exc.code}")
        else:
            refuse("self-test-accepted-invalid", "timed-out process group")
        time.sleep(0.75)
        if marker.exists():
            refuse("self-test-process-leak", "timed-out descendant survived its process group")


def self_test_process_launch_deadline() -> None:
    original_popen = subprocess.Popen

    def delayed_popen(*args: Any, **kwargs: Any) -> subprocess.Popen[bytes]:
        time.sleep(0.05)
        return original_popen(*args, **kwargs)

    subprocess.Popen = delayed_popen  # type: ignore[assignment]
    try:
        try:
            run_bounded([sys.executable, "-c", "pass"], timeout=1.0, check=False,
                        absolute_deadline=time.monotonic() + 0.01)
        except BenchError as exc:
            if exc.code != "process-timeout":
                refuse("self-test-wrong-refusal",
                       f"delayed launch: expected process-timeout, got {exc.code}")
        else:
            refuse("self-test-accepted-invalid", "delayed process launch beyond timeout")
    finally:
        subprocess.Popen = original_popen  # type: ignore[assignment]


def self_test_selector_setup_cleanup() -> None:
    if os.name != "posix":
        return
    with tempfile.TemporaryDirectory(prefix="gamebloke-phase35-selector-setup-") as temp_dir:
        marker = Path(temp_dir) / "escaped-descendant"
        descendant = (
            "import signal,sys,time; "
            "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
            "time.sleep(0.7); open(sys.argv[1], 'wb').close()"
        )
        parent = (
            "import subprocess,sys,time; "
            "subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2]], "
            "stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(10)"
        )
        original_selector = selectors.DefaultSelector

        def fail_selector() -> selectors.BaseSelector:
            raise OSError("injected selector creation failure")

        selectors.DefaultSelector = fail_selector  # type: ignore[assignment]
        try:
            try:
                run_bounded([sys.executable, "-c", parent, descendant, str(marker)],
                            timeout=5.0, check=False)
            except OSError as exc:
                if "injected selector creation failure" not in str(exc):
                    refuse("self-test-unexpected-error", f"selector setup: {exc}")
            else:
                refuse("self-test-accepted-invalid", "selector creation failure")
        finally:
            selectors.DefaultSelector = original_selector  # type: ignore[assignment]
        time.sleep(0.75)
        if marker.exists():
            refuse("self-test-process-leak", "selector failure left a process-group descendant")


def expect_refusal(receipt: Any, expected: str, label: str) -> None:
    try:
        validate_receipt(receipt, verify_paths=False)
    except BenchError as exc:
        if exc.code == expected:
            return
        refuse("self-test-wrong-refusal", f"{label}: expected {expected}, got {exc.code}")
    refuse("self-test-accepted-invalid", label)


def configure_and_build(source: Path, toolchain_root: Path, build: Path) -> dict[str, int]:
    source = trusted_source_root(source)
    build = trusted_build_root(build, source, create=True)
    configure_argv = phase36_configure_argv(source, build, toolchain_root)
    _rc, _out, _err, configure_seconds = run_bounded(configure_argv, cwd=source,
        timeout=180, output_limit=4_000_000)
    build_argv = ["cmake", "--build", str(build), "--target", "phase35_rkanoid", "gamebloke-run"]
    _rc, _out, _err, build_seconds = run_bounded(build_argv, cwd=source,
        timeout=600, output_limit=8_000_000)
    return {"configure_ns": int(configure_seconds * 1_000_000_000),
            "build_ns": int(build_seconds * 1_000_000_000)}


def phase36_configure_argv(source: Path, build: Path, toolchain_root: Path) -> list[str]:
    return ["cmake", "-S", str(source), "-B", str(build), "-G", "Ninja",
        "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_COMPILE_WARNING_AS_ERROR=ON",
        "-DGBL_LANE=diagnostics", "-DGBL_DIAGNOSTIC_GROUP=arm",
        "-DGBL_DIAGNOSTIC_STAGE=admitted", "-DGBL_REQUIRE_DIAGNOSTICS=ON",
        "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", f"-DGBL_TOOLCHAIN_ROOT={toolchain_root}"]


def run_local(args: argparse.Namespace) -> None:
    source = trusted_source_root(Path(args.source))
    toolchain_root = trusted_toolchain_root(Path(args.toolchain_root))
    receipt_path = secure_receipt_path(Path(args.receipt), create_parent=True)
    evidence_dir = secure_evidence_directory(create=True)
    collection_path = evidence_dir / "phase35-collection.json"
    capture_measurement_source_manifest(source, evidence_dir,
                                        allow_post_measurement_delta=collection_path.exists())
    capture_collection_source_manifest(source, evidence_dir,
                                       allow_post_measurement_delta=collection_path.exists())
    build = source / "build" / "phase35-release"
    timings = configure_and_build(source, toolchain_root, build)
    # The normal ARM row remains separately selected and JUnit-checked. The
    # local matrix uses its explicit longer worker path; it never inherits the
    # 180-second CI row timeout.
    junit_temp = secure_evidence_output(evidence_dir / "phase35-arm-single.xml",
                                       "phase35-arm-single.xml")
    ctest_argv = ["ctest", "--test-dir", str(build), "-R", "^homebrew\\.rkanoid\\.gameplay$",
                  "--no-tests=error", "--output-junit", str(junit_temp), "--output-on-failure"]
    _rc, _out, _err, ctest_seconds = run_bounded(ctest_argv, cwd=source,
        timeout=240, output_limit=8_000_000)
    timings["ctest_ns"] = int(ctest_seconds * 1_000_000_000)
    arm_gate = parse_junit(junit_temp)
    configured_arm_collection = build / "phase35-armed" / "collection.json"
    arm_collection = strict_json_file(configured_arm_collection, 8_000_000,
                                      "CTest one-sample collection")
    check_collection(arm_collection, require_matrix=False)
    save_json(evidence_dir / "phase35-arm-single.json", arm_collection)
    if collection_path.exists():
        # Preserve a complete expensive matrix when only receipt validation
        # needs to be retried. Reuse is allowed only for the exact current
        # source/build/executable and the retained, admitted fixture image.
        collection = strict_json_file(collection_path, 32_000_000, "existing collection")
        check_collection(collection, require_matrix=True)
        measured_manifest = require_mapping(strict_json_file(
            evidence_dir / "phase35-source-manifest-as-run.json", 32_000_000,
            "measurement source manifest"), "measurement source manifest")
        collection_manifest = require_mapping(strict_json_file(
            evidence_dir / "phase35-source-manifest-current.json", 32_000_000,
            "collection source manifest"), "collection source manifest")
        current_rows, _current_manifest_sha, current_head = current_source_manifest(source)
        collection_rows = require_list(collection_manifest.get("files"), "collection source files")
        if collection.get("source_head") != current_head or \
                collection.get("source_head") != collection_manifest.get("head") or \
                collection.get("source_manifest_sha256") != collection_manifest.get("sha256") or \
                collection_manifest.get("sha256") != sha_bytes(canonical_json_bytes(collection_rows)):
            refuse("stale-collection", "collection differs from its retained source manifest")
        measurement_rows = require_list(measured_manifest.get("files"), "measurement source files")
        if measured_manifest.get("head") != collection_manifest.get("head") or \
                measured_manifest.get("sha256") != sha_bytes(canonical_json_bytes(measurement_rows)):
            refuse("stale-collection", "measurement and collection source manifests are inconsistent")
        post_measurement = changed_source_paths(measurement_rows, collection_rows)
        post_collection = changed_source_paths(collection_rows, current_rows)
        if not set(post_measurement + post_collection).issubset(POST_MEASUREMENT_METADATA_PATHS):
            refuse("stale-collection", "source changed outside post-measurement metadata")
        expected_driver = resolve_driver(build)
        if collection.get("build_directory") != str(build.resolve(strict=True)) or \
                collection.get("driver_path") != str(expected_driver) or \
                collection.get("driver_sha256") != sha_file(expected_driver):
            refuse("stale-collection", "build or executable identity changed")
        retained_fixture_path(collection["fixture"], evidence_dir)
    else:
        # Explicit local-only selector for the expanded matrix, in the same
        # admitted CMake worker and fixture lifetime as the v10 correctness route.
        worker_argv = ["cmake", f"-DBIN={build}",
            f"-DMANIFEST={source / 'tests/fixtures/manifest.json'}",
            f"-DTOOLCHAIN_ROOT={toolchain_root}/arm-none-eabi/{toolchain_identity(source, toolchain_root)['host']}-15.2.1-1.1",
            "-DPHASE35_LOCAL_MATRIX=ON", f"-DPHASE35_OUTPUT={collection_path}",
            f"-DPHASE35_SAMPLES={SAMPLES_PER_MODE}", "-DPHASE35_TIMEOUT=1200",
            "-P", str(source / "tests/gates/homebrew_rkanoid.cmake")]
        _rc, _out, _err, matrix_seconds = run_bounded(worker_argv, cwd=source,
            timeout=1320, output_limit=8_000_000)
        timings["matrix_worker_ns"] = int(matrix_seconds * 1_000_000_000)
    collection = strict_json_file(collection_path, 32_000_000, "matrix collection")
    timings["matrix_collection_elapsed_ns"] = require_int(
        collection.get("collection_elapsed_ns"), "collection.collection_elapsed_ns", 1)
    if "matrix_worker_ns" in timings:
        timings["matrix_worker_outer_elapsed_ns"] = timings.pop("matrix_worker_ns")
        timings["matrix_worker_outer_status"] = "measured"
        timings["matrix_worker_outer_reason"] = None
    else:
        timings["matrix_worker_outer_elapsed_ns"] = None
        timings["matrix_worker_outer_status"] = "unavailable"
        timings["matrix_worker_outer_reason"] = (
            "the initial receipt validation failed before outer worker timing was persisted")
    receipt = create_receipt(source, build, toolchain_root, collection_path,
                             receipt_path, timings, junit_temp)
    validate_receipt(receipt, verify_paths=True)
    self_test(receipt)
    digest = save_json(receipt_path, receipt)
    persisted = strict_json_file(receipt_path, 64_000_000, "persisted receipt")
    validate_receipt(persisted, verify_paths=True)
    self_test(persisted)
    print(f"phase35: release receipt ok sha256={digest} selected=core/neutral samples=25")


def secure_collection_output(output: Path, bin_dir: Path) -> Path:
    candidate = Path(os.path.abspath(output))
    gate_output = Path(os.path.abspath(bin_dir / "phase35-armed" / "collection.json"))
    matrix_output = expected_evidence_root() / "phase35-collection.json"
    if candidate == matrix_output:
        secure_evidence_directory()
    elif candidate != gate_output:
        refuse("unsafe-output", "collection output is outside the admitted gate or evidence path")
    return ensure_output_file(candidate)


def command_collect(args: argparse.Namespace) -> None:
    validate_timeout(args.timeout, maximum=MAX_COLLECTION_TIMEOUT_SECONDS,
                     label="collection timeout")
    output = secure_collection_output(Path(args.output), Path(args.bin))
    collection = collection_for(Path(args.source), Path(args.bin), Path(args.rom),
        samples=args.samples, timeout=args.timeout, matrix=(args.samples == SAMPLES_PER_MODE))
    if args.samples == SAMPLES_PER_MODE:
        retained = retain_fixture_for_replay(Path(args.rom), output.parent)
        fixture = collection["fixture"]
        fixture["invocation_path"] = fixture["path"]
        fixture["invocation_sha256"] = fixture["sha256"]
        fixture["path"] = str(retained)
    digest = save_json(output, collection)
    print(f"phase35: arm sample ok sha256={digest} samples={len(collection['samples'])} controls=1")


def command_validate(args: argparse.Namespace) -> None:
    receipt_path = secure_receipt_path(Path(args.receipt))
    receipt = strict_json_file(receipt_path, 64_000_000, "receipt")
    validate_receipt(receipt, verify_paths=True)
    if args.self_test:
        self_test(receipt)
    print("phase35: release receipt ok")


def command_validate_arm(args: argparse.Namespace) -> None:
    result = parse_junit(Path(args.junit))
    print(f"phase35: arm JUnit ok test={result['testcase']} passed=1")


def command_replay(args: argparse.Namespace) -> None:
    timeout = validate_timeout(args.timeout, maximum=MAX_DRIVER_TIMEOUT_SECONDS,
                               label="replay timeout")
    receipt_path = secure_receipt_path(Path(args.receipt))
    receipt = strict_json_file(receipt_path, 64_000_000, "receipt")
    validated = validate_receipt(receipt, verify_paths=True)
    mode = args.mode or validated["phase36"]["selected_mode"]
    scenario = args.scenario or "neutral"
    if scenario not in ("neutral", "right", "no-right"):
        refuse("wrong-mode", "replay scenario not allowed")
    if scenario in ("right", "no-right") and not args.untimed:
        refuse("nonneutral-timing-sample", "changed-input correctness is untimed only")
    build = Path(validated["build"]["path"])
    exe = resolve_driver(build)
    rom = Path(validated["fixture"]["image"]["path"])
    record, argv, rc = invoke_driver(exe, rom, mode, scenario, untimed=args.untimed,
                                     timeout=timeout, window_markers=args.window_markers)
    if scenario == "neutral":
        guest_work_or_refusal(record, mode=mode, scenario=scenario, timed=not args.untimed)
        valid_video(record)
    print(json.dumps({"argv": argv, "exit_status": rc, "record": record},
                     sort_keys=True, separators=(",", ":")))


def add_common_collect(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--source", required=True)
    parser.add_argument("--bin", required=True)
    parser.add_argument("--rom", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--timeout", type=float, default=150.0)
    parser.add_argument("--samples", type=int, default=1)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    collect = commands.add_parser("collect-armed", help="collect the admitted worker samples")
    add_common_collect(collect)
    collect.set_defaults(func=command_collect)
    run = commands.add_parser("run", help="configure/build and collect the local Release matrix")
    run.add_argument("--source", required=True)
    run.add_argument("--toolchain-root", required=True)
    run.add_argument("--receipt", required=True)
    run.set_defaults(func=run_local)
    validate = commands.add_parser("validate", help="validate a retained Phase 35 receipt")
    validate.add_argument("--receipt", required=True)
    validate.add_argument("--self-test", action="store_true")
    validate.set_defaults(func=command_validate)
    arm = commands.add_parser("validate-arm", help="validate exactly one passing ARM CTest row")
    arm.add_argument("--junit", required=True)
    arm.set_defaults(func=command_validate_arm)
    replay = commands.add_parser("replay", help="replay one receipt-bound driver invocation")
    replay.add_argument("--receipt", required=True)
    replay.add_argument("--mode", choices=MODES)
    replay.add_argument("--scenario", choices=("neutral", "right", "no-right"))
    replay.add_argument("--untimed", action="store_true")
    replay.add_argument("--window-markers", action="store_true")
    replay.add_argument("--timeout", type=float, default=120)
    replay.set_defaults(func=command_replay)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        args.func(args)
    except BenchError as exc:
        print(f"phase35: refused {exc.code}: {exc.detail}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"phase35: refused io-error: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("phase35: worker-cancelled", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
