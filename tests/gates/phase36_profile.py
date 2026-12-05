#!/usr/bin/env python3
"""Receipt-bound local profiling and candidate evidence for Phase 36.

Uses only the Python standard library and the Phase 35 validator. Raw profiles,
launch records, and source-built executables stay in ignored local storage.
"""

from __future__ import annotations

import argparse
import copy
import datetime
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import shlex
import signal
import selectors
import stat
import subprocess
import sys
import tempfile
import time
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path, PurePosixPath
from typing import Any, Callable


ROOT = Path(__file__).resolve().parents[2]
HOME_PLACEHOLDER_PATH = "/Users" + "/USER/*/phase35_rkanoid"
PHASE_DIR = ROOT / ".planning/workstreams/gba-runtime-performance/phases/36-sampled-bottleneck-and-targeted-change"
RECEIPT_DEFAULT = ROOT / "private/phase35-matched-release-baseline/evidence/phase35-release-receipt.json"
EVIDENCE_DIR = ROOT / "private/phase36-sampled-bottleneck/evidence"
PROFILE_PATH = PHASE_DIR / "36-PROFILE.json"
PROFILE_SCHEMA = "gamebloke.phase36-profile/1"
MAX_JSON = 64_000_000
MAX_SAMPLE = 12_000_000
MAX_CAPTURE_SECONDS = 120
SAMPLE_SECONDS = 8
SAMPLE_INTERVAL_MS = 1
MAX_PROCESS_OUTPUT = 2_000_000
TRUSTED_C_COMPILER_PATH = "/usr/bin/cc"
ALLOWED_POST_MEASUREMENT = {
    "tests/diagnostics.cmake",
    "tests/gates/homebrew_rkanoid.cmake",
    "tests/gates/phase35_benchmark.py",
}


class GateError(Exception):
    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def refuse(code: str, detail: str) -> None:
    raise GateError(code, detail)


def sha_bytes(data: bytes | bytearray) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path, limit: int = MAX_JSON) -> str:
    if path.is_symlink() or not path.is_file():
        refuse("unsafe-input-path", f"not a regular file: {path}")
    if path.stat().st_size > limit:
        refuse("input-too-large", str(path))
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read_bounded_file(path: Path, limit: int, *, label: str) -> bytearray:
    """Read a regular file through a no-follow descriptor with a hard byte cap."""
    if limit < 0:
        refuse("invalid-output-limit", f"{label} limit must be nonnegative")
    nofollow = getattr(os, "O_NOFOLLOW", None)
    if nofollow is None:
        refuse("unsafe-input-path", f"no-follow file open is unavailable for {label}")
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | nofollow)
    except OSError as exc:
        refuse("input-read-failed", f"{label}: {exc}")
    try:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode):
            refuse("unsafe-input-path", f"{label} is not a regular file")
        if metadata.st_size > limit:
            refuse("input-too-large", f"{label} exceeds {limit} bytes")
        data = bytearray()
        while len(data) <= limit:
            block = os.read(fd, min(65_536, limit + 1 - len(data)))
            if not block:
                break
            data.extend(block)
        if len(data) > limit:
            refuse("input-too-large", f"{label} grew beyond {limit} bytes while reading")
        return data
    finally:
        os.close(fd)


def canonical(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def _pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            refuse("malformed-json", f"duplicate JSON key: {key}")
        out[key] = value
    return out


def strict_json(path: Path, limit: int = MAX_JSON) -> Any:
    if path.is_symlink() or not path.is_file():
        refuse("unsafe-input-path", f"not a regular JSON file: {path}")
    if path.stat().st_size > limit:
        refuse("input-too-large", str(path))
    try:
        return json.loads(path.read_text(encoding="utf-8"),
                          object_pairs_hook=_pairs,
                          parse_constant=lambda value: refuse("malformed-json", value))
    except GateError:
        raise
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        refuse("malformed-json", f"{path}: {exc}")


def is_inside(path: Path, parent: Path) -> bool:
    try:
        path.relative_to(parent)
        return True
    except ValueError:
        return False


def reject_symlink_components(path: Path, stop: Path) -> None:
    """Reject symlink aliases beneath an already trusted directory."""
    try:
        rel = path.relative_to(stop)
    except ValueError:
        refuse("unsafe-input-path", f"path escapes authorized root: {path}")
    cursor = stop
    if cursor.is_symlink():
        refuse("unsafe-input-path", f"authorized root is a symlink: {cursor}")
    for part in rel.parts:
        if part in ("", ".", ".."):
            refuse("unsafe-input-path", f"invalid path component: {part}")
        cursor = cursor / part
        if cursor.is_symlink():
            refuse("unsafe-input-path", f"symlink path component: {cursor}")


def reject_lexical_parent_components(path: Path, label: str) -> None:
    if ".." in path.parts:
        refuse("unsafe-input-path", f"{label} contains a lexical parent component: {path}")


def project_file(path: Path, *, limit: int = MAX_JSON) -> Path:
    reject_lexical_parent_components(path, "project path")
    absolute = path if path.is_absolute() else ROOT / path
    absolute = Path(os.path.abspath(absolute))
    if not is_inside(absolute, ROOT):
        refuse("unsafe-input-path", f"project path escapes repository: {path}")
    reject_symlink_components(absolute, ROOT)
    if not absolute.is_file() or absolute.stat().st_size > limit:
        refuse("unsafe-input-path", f"missing, non-file, or oversized path: {absolute}")
    return absolute


def write_fresh(path: Path, data: bytes, *, limit: int = MAX_JSON) -> None:
    if len(data) > limit:
        refuse("output-too-large", str(path))
    if path.exists() or path.is_symlink():
        refuse("stale-output", str(path))
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    try:
        fd = os.open(path, flags, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except OSError as exc:
        refuse("output-write-failed", f"{path}: {exc}")


def ensure_private_capture_dir(path: Path) -> Path:
    reject_lexical_parent_components(path, "capture directory")
    absolute = Path(os.path.abspath(path if path.is_absolute() else ROOT / path))
    base = EVIDENCE_DIR.resolve()
    if not is_inside(absolute, base) or absolute == base:
        refuse("unsafe-output-path", f"capture output must be below {base}")
    # The evidence directory is created by the plan bootstrap with mode 0700.
    if not EVIDENCE_DIR.exists():
        EVIDENCE_DIR.mkdir(parents=True, mode=0o700)
    reject_symlink_components(absolute, EVIDENCE_DIR)
    absolute.mkdir(parents=True, exist_ok=True, mode=0o700)
    if stat.S_IMODE(absolute.stat().st_mode) & 0o077:
        refuse("unsafe-output-path", f"capture directory is accessible by group/other: {absolute}")
    return absolute


def scratch_path(path: Path, label: str) -> Path:
    reject_lexical_parent_components(path, label)
    absolute = Path(os.path.abspath(path))
    prefix = Path("/private/tmp")
    if not is_inside(absolute, prefix):
        refuse("unsafe-input-path", f"{label} must be inside /private/tmp/gamebloke-phase36-*: {path}")
    relative = absolute.relative_to(prefix)
    if not relative.parts or not re.fullmatch(r"gamebloke-phase36-[A-Za-z0-9]+", relative.parts[0]):
        refuse("unsafe-input-path", f"{label} is not inside a task-owned Phase 36 directory")
    run_root = prefix / relative.parts[0]
    if run_root.is_symlink() or not run_root.is_dir() or stat.S_IMODE(run_root.stat().st_mode) & 0o077:
        refuse("unsafe-input-path", f"task scratch is not owner-only: {run_root}")
    reject_symlink_components(absolute, run_root)
    return absolute


def authorized_profile_binary(path: Path) -> Path:
    reject_lexical_parent_components(path, "profile executable")
    absolute = Path(os.path.abspath(path))
    evidence_root = EVIDENCE_DIR.resolve()
    if is_inside(absolute, evidence_root):
        if (EVIDENCE_DIR.is_symlink() or stat.S_IMODE(EVIDENCE_DIR.stat().st_mode) & 0o077):
            refuse("unsafe-input-path", "Phase 36 evidence directory is not owner-only")
        reject_symlink_components(absolute, EVIDENCE_DIR)
        if absolute.is_symlink() or not absolute.is_file() or not os.access(absolute, os.X_OK):
            refuse("profile-binary-missing", str(absolute))
        return absolute
    return scratch_path(absolute, "profile executable")


def _terminate_group(pid: int, child: subprocess.Popen[bytes] | None = None) -> None:
    if os.name != "posix":
        if child is not None and child.poll() is None:
            child.kill()
            child.wait(timeout=1)
        return
    try:
        os.killpg(pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    end = time.monotonic() + 0.3
    while time.monotonic() < end:
        if child is not None:
            child.poll()
        try:
            os.killpg(pid, 0)
        except ProcessLookupError:
            break
        except OSError:
            break
        time.sleep(0.01)
    else:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if child is not None and child.poll() is None:
        try:
            child.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def terminate_and_reap_group(pid: int, child: subprocess.Popen[bytes]) -> None:
    """Terminate the owned session even if its leader exited before EOF."""
    _terminate_group(pid, child)
    try:
        child.wait(timeout=1)
    except subprocess.TimeoutExpired:
        _terminate_group(pid, child)
        child.wait(timeout=1)


class BoundedPipeCollector:
    """Incrementally drain child pipes while keeping combined output bounded."""

    def __init__(self, child: subprocess.Popen[bytes], output_limit: int):
        if output_limit < 0:
            refuse("invalid-output-limit", "output limit must be nonnegative")
        self.child = child
        self.output_limit = output_limit
        self.total = 0
        self.stdout = bytearray()
        self.stderr = bytearray()
        self.selector = selectors.DefaultSelector()
        for name, stream in (("stdout", child.stdout), ("stderr", child.stderr)):
            if stream is not None:
                self.selector.register(stream, selectors.EVENT_READ, name)

    def close(self) -> None:
        self.selector.close()

    def _read_ready(self, timeout: float) -> None:
        for key, _ in self.selector.select(timeout):
            remaining_with_control_byte = self.output_limit - self.total + 1
            chunk = os.read(key.fileobj.fileno(), min(65_536, remaining_with_control_byte))
            if not chunk:
                self.selector.unregister(key.fileobj)
                continue
            target = self.stdout if key.data == "stdout" else self.stderr
            target.extend(chunk)
            self.total += len(chunk)
            if self.total > self.output_limit:
                refuse("process-output-too-large", str(self.child.args[0]))

    def drain_ready(self) -> None:
        """Drain currently readable bytes; used while another owned command runs."""
        self._read_ready(0)

    def wait_for_stderr_line(self, *, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while b"\n" not in self.stderr and self.selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(self.child.args, timeout)
            self._read_ready(min(remaining, 0.05))
        return b"\n" in self.stderr

    def finish(self, *, timeout: float,
               on_tick: Callable[[], None] | None = None) -> tuple[bytes, bytes]:
        deadline = time.monotonic() + timeout
        while self.selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(self.child.args, timeout)
            self._read_ready(min(remaining, 0.05))
            if on_tick is not None:
                on_tick()
        remaining = deadline - time.monotonic()
        try:
            self.child.wait(timeout=max(0, remaining))
        except subprocess.TimeoutExpired:
            raise subprocess.TimeoutExpired(self.child.args, timeout) from None
        return bytes(self.stdout), bytes(self.stderr)


def run_bounded(argv: list[str], *, timeout: float, output_limit: int = MAX_PROCESS_OUTPUT,
                cwd: Path | None = None,
                on_tick: Callable[[], None] | None = None) -> tuple[int, bytes, bytes, int, int]:
    if not argv or any(not isinstance(x, str) for x in argv):
        refuse("invalid-argv", "expected a nonempty argument vector")
    start_ns = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
    try:
        child = subprocess.Popen(argv, cwd=str(cwd) if cwd else None,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, start_new_session=True)
    except OSError as exc:
        refuse("process-start-failed", f"{argv[0]}: {exc}")
    collector: BoundedPipeCollector | None = None
    complete = False
    try:
        collector = BoundedPipeCollector(child, output_limit)
        out, err = collector.finish(timeout=timeout, on_tick=on_tick)
        end_ns = time.clock_gettime_ns(time.CLOCK_MONOTONIC)
        complete = True
    except subprocess.TimeoutExpired:
        refuse("process-timeout", f"{argv[0]} exceeded {timeout:.1f}s")
    finally:
        try:
            if not complete:
                terminate_and_reap_group(child.pid, child)
        finally:
            if collector is not None:
                collector.close()
    return child.returncode, out, err, start_ns, end_ns


def run_checked(argv: list[str], *, timeout: float = 30,
                output_limit: int = 2_000_000, cwd: Path | None = None) -> tuple[bytes, bytes, int, int]:
    rc, out, err, start_ns, end_ns = run_bounded(argv, timeout=timeout,
                                                  output_limit=output_limit, cwd=cwd)
    if rc != 0:
        detail = err.decode("utf-8", "replace")[-2000:]
        refuse("process-failed", f"exit={rc} command={argv[0]}: {detail}")
    return out, err, start_ns, end_ns


def trusted_compiler_identity(receipt_path: Any) -> tuple[str, str]:
    """Resolve and invoke only the independently allowed system compiler."""
    if not isinstance(receipt_path, str) or receipt_path != TRUSTED_C_COMPILER_PATH:
        refuse("wrong-build-tool", "receipt compiler path is not the allowed system compiler")
    trusted_path = Path(TRUSTED_C_COMPILER_PATH)
    if (trusted_path.is_symlink() or not trusted_path.is_file() or
            not os.access(trusted_path, os.X_OK) or trusted_path.resolve(strict=True) != trusted_path):
        refuse("wrong-build-tool", "allowed system compiler is missing or has an unexpected path identity")
    compiler_out, _err, _start, _end = run_checked([TRUSTED_C_COMPILER_PATH, "--version"], timeout=10)
    version_lines = compiler_out.decode("utf-8", "replace").splitlines()
    if not version_lines:
        refuse("wrong-build-tool", "allowed system compiler returned no version")
    return TRUSTED_C_COMPILER_PATH, version_lines[0]


def load_phase35() -> Any:
    script = ROOT / "tests/gates/phase35_benchmark.py"
    spec = importlib.util.spec_from_file_location("phase35_benchmark", script)
    if spec is None or spec.loader is None:
        refuse("phase35-validator-missing", str(script))
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def checked_manifest(path: Path, expected_file_sha: str, expected_sha: str,
                     expected_head: str, label: str) -> dict[str, Any]:
    if sha_file(path, 32_000_000) != expected_file_sha:
        refuse("wrong-manifest-identity", f"{label} file digest changed")
    doc = strict_json(path, 32_000_000)
    if not isinstance(doc, dict) or doc.get("schema") != "gamebloke.phase35-source-manifest/1":
        refuse("wrong-manifest-identity", f"{label} schema mismatch")
    rows = doc.get("files")
    if not isinstance(rows, list) or doc.get("head") != expected_head or doc.get("sha256") != expected_sha:
        refuse("wrong-manifest-identity", f"{label} binding mismatch")
    # Phase 35's canonical_json_bytes deliberately includes a trailing LF.
    if sha_bytes(canonical(rows) + b"\n") != expected_sha:
        refuse("wrong-manifest-identity", f"{label} row digest mismatch")
    return doc


def path_row_map(rows: list[dict[str, Any]]) -> dict[str, tuple[Any, ...]]:
    result: dict[str, tuple[Any, ...]] = {}
    for item in rows:
        if not isinstance(item, dict) or not isinstance(item.get("path"), str):
            refuse("wrong-manifest-identity", "malformed manifest row")
        result[item["path"]] = (item.get("kind"), item.get("mode"), item.get("sha256"), item.get("size"))
    return result


def changed_paths(before: list[dict[str, Any]], after: list[dict[str, Any]]) -> list[str]:
    left, right = path_row_map(before), path_row_map(after)
    return sorted(path for path in set(left) | set(right) if left.get(path) != right.get(path))


def verify_manifest_tree(src: Path, rows: list[dict[str, Any]]) -> None:
    if not src.is_dir() or src.is_symlink():
        refuse("source-snapshot-missing", str(src))
    base = src.resolve()
    for item in rows:
        rel_text = item.get("path")
        if not isinstance(rel_text, str):
            refuse("wrong-manifest-identity", "manifest path is not text")
        rel = PurePosixPath(rel_text)
        if rel.is_absolute() or any(part in ("", ".", "..") for part in rel.parts):
            refuse("unsafe-source-path", rel_text)
        path = src.joinpath(*rel.parts)
        kind = item.get("kind")
        if kind == "symlink":
            if not path.is_symlink():
                refuse("source-identity-mismatch", f"expected symlink: {rel_text}")
            target_text = os.readlink(path)
            if Path(target_text).is_absolute():
                refuse("unsafe-source-path", f"absolute symlink: {rel_text}")
            target = (path.parent / target_text).resolve()
            if not is_inside(target, base):
                refuse("unsafe-source-path", f"symlink escapes source: {rel_text}")
            raw = target_text.encode("utf-8")
            mode = stat.S_IMODE(path.lstat().st_mode)
            if sha_bytes(raw) != item.get("sha256") or len(raw) != item.get("size") or mode != item.get("mode"):
                refuse("source-identity-mismatch", rel_text)
        elif kind == "file":
            if path.is_symlink() or not path.is_file():
                refuse("source-identity-mismatch", f"expected regular file: {rel_text}")
            st = path.stat()
            if st.st_size != item.get("size") or stat.S_IMODE(st.st_mode) != item.get("mode") or sha_file(path) != item.get("sha256"):
                refuse("source-identity-mismatch", rel_text)
        else:
            refuse("wrong-manifest-identity", f"unsupported manifest entry kind: {kind}")


def validate_receipt(receipt_path: Path, source_dir: Path | None = None) -> tuple[dict[str, Any], Any]:
    receipt_path = project_file(receipt_path, limit=MAX_JSON)
    validator = ROOT / "tests/gates/phase35_benchmark.py"
    out, _err, _start, _end = run_checked([sys.executable, "-B", str(validator),
                                           "validate", "--receipt", str(receipt_path)], timeout=90)
    if b"phase35: release receipt ok" not in out:
        refuse("phase35-validation-missing", out.decode("utf-8", "replace")[-1000:])
    receipt = strict_json(receipt_path)
    if not isinstance(receipt, dict):
        refuse("receipt-schema-mismatch", "receipt root is not an object")
    phase35 = load_phase35()
    try:
        validated = phase35.validate_receipt(receipt, verify_paths=True)
    except Exception as exc:
        code = getattr(exc, "code", "phase35-validation-failed")
        refuse(code, str(exc))

    phase_dir = ROOT / ".planning/workstreams/gba-runtime-performance/phases/35-matched-release-baseline"
    verification = phase_dir / "35-VERIFICATION.md"
    if not verification.is_file() or not re.search(r"^status:\s*passed\s*$", verification.read_text(), re.M):
        refuse("phase35-not-verified", "passed 35-VERIFICATION.md is required")

    arm = receipt.get("arm_gate")
    if not isinstance(arm, dict):
        refuse("arm-gate-missing", "receipt has no ARM gate")
    for kind in ("collection", "junit"):
        key = f"{kind}_path"
        path = project_file(Path(arm.get(key, "")), limit=32_000_000 if kind == "collection" else 1_000_000)
        if sha_file(path, 32_000_000) != arm.get(f"{kind}_sha256"):
            refuse("arm-gate-digest-mismatch", key)
    junit_path = project_file(Path(arm["junit_path"]), limit=1_000_000)
    out, _err, _start, _end = run_checked([sys.executable, "-B", str(validator),
                                           "validate-arm", "--junit", str(junit_path)], timeout=15)
    if b"phase35: arm JUnit ok test=homebrew.rkanoid.gameplay passed=1" not in out:
        refuse("arm-gate-invalid", out.decode("utf-8", "replace")[-1000:])

    source = receipt["source"]
    phase36 = receipt["phase36"]
    if phase36.get("selected_mode") != "core" or phase36.get("scenario") != "neutral":
        refuse("wrong-mode", "Phase 35 handoff must select core/neutral")
    if phase36.get("source_locator", {}).get("head") != source.get("head") or \
       phase36.get("source_locator", {}).get("manifest_sha256") != source.get("effective_manifest_sha256"):
        refuse("source-manifest-mismatch", "Phase 36 source locator differs from effective source identity")
    workload = receipt.get("workload", {})
    if (workload.get("scenario") != "neutral" or workload.get("logical_mask") != 0 or
            workload.get("warmup_frames") != 24 or workload.get("measured_frames") != 120):
        refuse("wrong-workload", "neutral mask 0, 24 warm-up, and 120 measured frames are required")
    profile = receipt.get("fixture", {}).get("profile", {})
    expected_profile = {"machine": "agb", "profile_version": 16,
                        "boot": "direct-start", "bios": "none", "cartridge": "rom-only",
                        "save": "none", "peripherals": "none"}
    if profile != expected_profile:
        refuse("wrong-profile", f"fixture profile differs: {profile}")
    fixture = receipt.get("fixture", {})
    if fixture.get("id") != "rkanoid-fast-smoke" or fixture.get("license", {}).get("spdx") != "MIT" or \
       "local-only" not in fixture.get("permitted_use", []):
        refuse("fixture-authority-mismatch", "only the admitted MIT local fixture is in scope")

    # Validate both source manifests and the specifically documented metadata-only deltas.
    evidence = ROOT / "private/phase35-matched-release-baseline/evidence"
    measured = source.get("measurement_manifest", {})
    collected = source.get("collection_manifest", {})
    measured_doc = checked_manifest(evidence / "phase35-source-manifest-as-run.json",
                                    measured.get("file_sha256", ""), measured.get("sha256", ""),
                                    source.get("head", ""), "measurement source manifest")
    collection_doc = checked_manifest(evidence / "phase35-source-manifest-current.json",
                                      collected.get("file_sha256", ""), collected.get("sha256", ""),
                                      source.get("head", ""), "collection source manifest")
    effective_path = project_file(Path(source.get("effective_manifest_path", "")), limit=32_000_000)
    if sha_file(effective_path, 32_000_000) != source.get("effective_manifest_file_sha256"):
        refuse("wrong-manifest-identity", "effective source manifest file digest changed")
    effective_doc = strict_json(effective_path, 32_000_000)
    effective_rows = source.get("effective_files")
    if not isinstance(effective_rows, list) or effective_doc.get("files") != effective_rows or \
       sha_bytes(canonical(effective_rows) + b"\n") != source.get("effective_manifest_sha256"):
        refuse("wrong-manifest-identity", "effective source rows do not match receipt")
    manifest_path = project_file(Path(source.get("manifest_path", "")), limit=32_000_000)
    if sha_file(manifest_path, 32_000_000) != source.get("supplement_manifest_sha256"):
        refuse("wrong-manifest-identity", "supplement manifest digest changed")
    supplement = strict_json(manifest_path, 32_000_000)
    if not isinstance(supplement, dict) or supplement.get("files") != source.get("supplement_files") or \
       supplement.get("effective_manifest_sha256") != source.get("effective_manifest_sha256"):
        refuse("wrong-manifest-identity", "supplement manifest binding mismatch")
    delta_measurement = changed_paths(measured_doc["files"], collection_doc["files"])
    delta_collection = changed_paths(collection_doc["files"], effective_rows)
    if delta_measurement != sorted(collected.get("post_measurement_changed_paths", [])) or \
       delta_collection != sorted(collected.get("post_collection_changed_paths", [])):
        refuse("wrong-manifest-identity", "documented post-measurement source deltas differ")
    all_delta = changed_paths(measured_doc["files"], effective_rows)
    if not set(all_delta).issubset(ALLOWED_POST_MEASUREMENT) or \
       sorted(measured.get("changed_paths", [])) != all_delta:
        refuse("wrong-manifest-identity", "measurement-affecting source delta is undocumented")

    # Revalidate the actual replay and both untimed input controls with Phase 35's semantics.
    for row in receipt.get("neutral_replays", []):
        if row.get("mode") != "core":
            continue
        if row.get("scenario") != "neutral" or row.get("exit_status") != 0:
            refuse("replay-mismatch", "receipt has a failed or differently selected neutral replay")
        try:
            phase35.guest_work_or_refusal(row["record"], mode="core", scenario="neutral", timed=False)
            phase35.valid_video(row["record"])
        except Exception as exc:
            refuse("replay-mismatch", str(exc))
    scenarios = {row.get("scenario") for row in receipt.get("correctness", [])
                 if row.get("mode") == "core" and row.get("exit_status") == 0}
    if not {"right", "no-right"}.issubset(scenarios):
        refuse("changed-input-evidence-missing", "untimed RIGHT/no-RIGHT controls are required")
    for row in receipt.get("correctness", []):
        if row.get("mode") == "core" and row.get("scenario") in {"right", "no-right"}:
            try:
                phase35.guest_work_or_refusal(row["record"], mode="core",
                                              scenario=row["scenario"], timed=False)
                phase35.valid_video(row["record"])
            except Exception as exc:
                refuse("changed-input-evidence-invalid", str(exc))

    if source_dir is not None:
        src = scratch_path(source_dir, "source snapshot")
        if src.is_symlink() or not src.is_dir():
            refuse("source-snapshot-missing", str(src))
        head_out, _err, _start, _end = run_checked(["git", "-C", str(src), "rev-parse", "HEAD"], timeout=10)
        if head_out.decode().strip() != source.get("head"):
            refuse("source-identity-mismatch", "snapshot HEAD differs from receipt")
        verify_manifest_tree(src, effective_rows)
    return validated, phase35


def validate_output_target(path: Path, owned_dir: Path) -> Path:
    reject_lexical_parent_components(path, "output path")
    absolute = Path(os.path.abspath(path))
    if not is_inside(absolute, owned_dir):
        refuse("unsafe-output-path", str(path))
    reject_symlink_components(absolute, owned_dir)
    if absolute.exists() or absolute.is_symlink():
        refuse("stale-output", str(absolute))
    return absolute


def verify_pid_command(pid: int, expected_argv: list[str]) -> dict[str, Any]:
    if isinstance(pid, bool) or pid <= 1:
        refuse("foreign-pid", f"invalid target pid {pid}")
    out, _err, start_ns, end_ns = run_checked(
        ["/bin/ps", "-ww", "-p", str(pid), "-o", "pid=", "-o", "lstart=", "-o", "command="], timeout=5)
    text = out.decode("utf-8", "replace").strip()
    fields = text.split(None, 6)
    if len(fields) < 7 or fields[0] != str(pid):
        refuse("foreign-pid", f"target process identity is missing: {text[:500]}")
    start_identity = " ".join(fields[1:6])
    command = fields[6]
    try:
        observed = shlex.split(command)
    except ValueError:
        refuse("foreign-pid", "target process argv cannot be parsed")
    if observed != expected_argv:
        refuse("foreign-pid", f"target pid argv differs: {command[:500]}")
    return {"pid": pid, "start_identity": start_identity, "observed_command": command,
            "checked_mono_start_ns": start_ns,
            "checked_mono_end_ns": end_ns}


def validate_target_argv(recorded_argv: list[str], observed_command: str,
                         expected_argv: list[str]) -> None:
    try:
        observed_argv = shlex.split(observed_command)
    except (TypeError, ValueError):
        refuse("profile-command-mismatch", "recorded process argv is malformed")
    if recorded_argv != expected_argv or observed_argv != expected_argv:
        refuse("profile-command-mismatch", "observed target argv differs from the exact receipt route")


def parse_markers(stderr: bytes, pid: int) -> tuple[dict[str, Any], dict[str, Any]]:
    text = stderr.decode("utf-8", "replace")
    pattern = re.compile(r"^phase35-window (begin|end) pid=(\d+) mono_ns=(\d+) mode=(\w+) scenario=(\w+)$", re.M)
    matches = pattern.findall(text)
    begins = [x for x in matches if x[0] == "begin"]
    ends = [x for x in matches if x[0] == "end"]
    if len(begins) != 1 or len(ends) != 1:
        refuse("marker-mismatch", "exactly one begin and one end marker are required")
    b, e = begins[0], ends[0]
    if b[1] != str(pid) or e[1] != str(pid) or b[3:] != ("core", "neutral") or e[3:] != ("core", "neutral"):
        refuse("marker-mismatch", "marker PID, mode, or scenario differs")
    begin = {"pid": int(b[1]), "mono_ns": int(b[2]), "mode": b[3], "scenario": b[4]}
    end = {"pid": int(e[1]), "mono_ns": int(e[2]), "mode": e[3], "scenario": e[4]}
    if end["mono_ns"] <= begin["mono_ns"]:
        refuse("marker-mismatch", "window markers do not increase")
    return begin, end


def validate_guest_record(record: dict[str, Any], phase35: Any, receipt: dict[str, Any]) -> dict[str, Any]:
    try:
        work = phase35.guest_work_or_refusal(record, mode="core", scenario="neutral", timed=True)
        video = phase35.valid_video(record)
    except Exception as exc:
        refuse("guest-output-invalid", str(exc))
    if record.get("fixture_sha256") != receipt["fixture"]["image"]["sha256"]:
        refuse("wrong-admitted-digest", "run record fixture digest differs")
    return {"work": work, "video": video, "termination": record.get("termination"),
            "reason": record.get("reason"), "applied_mask": record["work"]["mask"],
            "id": record.get("id")}


def _normalize_target_command(command: str, *, baseline_source: str, baseline_build: str,
                              actual_source: str, actual_build: str,
                              allow_debug: bool) -> tuple[list[str], int, int]:
    tokens = shlex.split(command)
    normalized: list[str] = []
    debug_flags = 0
    fingerprint_macros = 0
    for flag in tokens:
        if allow_debug and flag == "-g":
            debug_flags += 1
            continue
        flag = flag.replace(baseline_source, actual_source)
        flag = flag.replace(baseline_build, actual_build)
        if flag.startswith("-DGBL_LIBRETRO_BUILD_VERSION="):
            fingerprint_macros += 1
            flag = "-DGBL_LIBRETRO_BUILD_VERSION=<build-fingerprint>"
        normalized.append(flag)
    return normalized, debug_flags, fingerprint_macros


def build_identity(receipt: dict[str, Any], source_dir: Path,
                   profile_exe: Path) -> tuple[dict[str, Any], Path]:
    """Compare the actual optimized target commands with the receipt recipe."""
    build_dir = profile_exe.parent
    if not build_dir.is_dir() or not (build_dir / "build.ninja").is_file():
        refuse("profile-build-missing", str(build_dir))
    expected_host = receipt["build"].get("system")
    actual_host = platform.platform()
    if actual_host != expected_host or platform.machine() != "arm64":
        refuse("wrong-profile-host", f"expected {expected_host}, got {actual_host}")
    cmake_out, _err, _start, _end = run_checked(["cmake", "--version"], timeout=10)
    cmake_version = cmake_out.decode("utf-8", "replace").splitlines()[0]
    if cmake_version != receipt["build"].get("cmake_version"):
        refuse("wrong-build-tool", f"expected {receipt['build'].get('cmake_version')}, got {cmake_version}")
    compiler_path, compiler_version = trusted_compiler_identity(
        receipt["build"]["compiler"].get("path"))
    if compiler_version != receipt["build"]["compiler"].get("version"):
        refuse("wrong-build-tool", f"compiler changed: {compiler_version}")

    cache = (build_dir / "CMakeCache.txt").read_text(encoding="utf-8", errors="strict")
    cache_fields = {}
    for key in ("CMAKE_C_COMPILER", "CMAKE_BUILD_TYPE", "CMAKE_C_FLAGS", "CMAKE_C_FLAGS_RELEASE"):
        match = re.search(rf"^{re.escape(key)}:[^=]+=([^\n]*)$", cache, re.M)
        if not match:
            refuse("wrong-build-identity", f"missing CMake cache field {key}")
        cache_fields[key] = match.group(1)
    if (cache_fields["CMAKE_C_COMPILER"] != compiler_path or
            cache_fields["CMAKE_BUILD_TYPE"] != "Release" or
            cache_fields["CMAKE_C_FLAGS"] != "" or
            cache_fields["CMAKE_C_FLAGS_RELEASE"] != "-O3 -DNDEBUG -g"):
        refuse("wrong-build-identity", f"unexpected compiler/configuration cache: {cache_fields}")

    commands_out, _err, _start, _end = run_checked(
        ["ninja", "-C", str(build_dir), "-t", "commands", "phase35_rkanoid"],
        timeout=20, output_limit=4_000_000)
    actual_commands = [line for line in commands_out.decode("utf-8", "strict").splitlines() if line.strip()]
    expected_commands = receipt["build"].get("effective_target_commands")
    if not isinstance(expected_commands, list) or len(actual_commands) != len(expected_commands):
        refuse("wrong-build-identity", "target command count differs from the release receipt")
    baseline_source = str(Path(receipt["source"]["root"]))
    baseline_build = str(Path(receipt["build"]["path"]))
    actual_source, actual_build = str(source_dir), str(build_dir)
    expected_norm = [_normalize_target_command(x, baseline_source=baseline_source,
                                               baseline_build=baseline_build,
                                               actual_source=actual_source,
                                               actual_build=actual_build,
                                               allow_debug=False)[0]
                     for x in expected_commands]
    actual_norm = []
    debug_flags = fingerprint_macros = 0
    for command in actual_commands:
        normalized, debug_count, macro_count = _normalize_target_command(
            command, baseline_source=baseline_source, baseline_build=baseline_build,
            actual_source=actual_source, actual_build=actual_build, allow_debug=True)
        actual_norm.append(normalized)
        debug_flags += debug_count
        fingerprint_macros += macro_count
    if expected_norm != actual_norm:
        refuse("wrong-build-identity", "optimized compile/link commands differ beyond -g and verified isolated paths")
    if debug_flags <= 0:
        refuse("debug-symbols-missing", "no -g flag appears in the selected target's actual commands")
    binary_sha = sha_file(profile_exe, 128_000_000)
    uuid_out, _err, _start, _end = run_checked(["/usr/bin/dwarfdump", "--uuid", str(profile_exe)], timeout=15)
    uuid_line = uuid_out.decode("utf-8", "replace").strip()
    if not re.fullmatch(r"UUID: [0-9A-Fa-f-]+ \(arm64\) .+", uuid_line):
        refuse("debug-symbols-missing", f"native Mach-O identity is invalid: {uuid_line}")
    debug_bundle = profile_exe.with_name(profile_exe.name + ".dSYM")
    if debug_bundle.exists() or debug_bundle.is_symlink():
        refuse("stale-output", str(debug_bundle))
    run_checked(["/usr/bin/dsymutil", str(profile_exe), "-o", str(debug_bundle)], timeout=60,
                output_limit=2_000_000)
    if not debug_bundle.is_dir() or debug_bundle.is_symlink():
        refuse("debug-symbols-missing", "dsymutil did not create a regular dSYM bundle")
    bundle_files = sorted(x for x in debug_bundle.rglob("*") if x.is_file())
    if not bundle_files or any(x.is_symlink() for x in debug_bundle.rglob("*")):
        refuse("debug-symbols-missing", "dSYM bundle is empty or contains symlink entries")
    debug_out, _err, _start, _end = run_checked(
        ["/usr/bin/dwarfdump", "--debug-info", str(debug_bundle)], timeout=20,
        output_limit=20_000_000)
    debug_text = debug_out.decode("utf-8", "replace")
    if "DW_TAG_compile_unit" not in debug_text or "phase35_rkanoid.c" not in debug_text:
        refuse("debug-symbols-missing", "linked executable lacks benchmark DWARF source records")
    measured_doc = checked_manifest(
        ROOT / "private/phase35-matched-release-baseline/evidence/phase35-source-manifest-as-run.json",
        receipt["source"]["measurement_manifest"]["file_sha256"],
        receipt["source"]["measurement_manifest"]["sha256"],
        receipt["source"]["head"], "measurement source manifest")
    effective_rows = receipt["source"]["effective_files"]
    measured_map = path_row_map(measured_doc["files"])
    effective_map = path_row_map(effective_rows)
    source_deltas = []
    for path in changed_paths(measured_doc["files"], effective_rows):
        source_deltas.append({"path": path,
                              "measurement_row": next((x for x in measured_doc["files"] if x["path"] == path), None),
                              "effective_row": next((x for x in effective_rows if x["path"] == path), None),
                              "classification": "validated post-measurement metadata-only change"})
    if any(path not in ALLOWED_POST_MEASUREMENT for path in changed_paths(measured_doc["files"], effective_rows)):
        refuse("wrong-manifest-identity", "source input delta includes a measurement-affecting path")
    current_macro_values = []
    baseline_macro_values = []
    macro_re = re.compile(r"GBL_LIBRETRO_BUILD_VERSION=\\?\"?([^\" ]+)" )
    for command in expected_commands:
        token = next((part for part in shlex.split(command)
                      if part.startswith("-DGBL_LIBRETRO_BUILD_VERSION=")), None)
        if token:
            match = macro_re.search(token)
            if match: baseline_macro_values.append(match.group(1).rstrip("\\\""))
    for command in actual_commands:
        token = next((part for part in shlex.split(command)
                      if part.startswith("-DGBL_LIBRETRO_BUILD_VERSION=")), None)
        if token:
            match = macro_re.search(token)
            if match: current_macro_values.append(match.group(1).rstrip("\\\""))
    if not baseline_macro_values or not current_macro_values:
        refuse("wrong-build-identity", "receipt or symbolized target commands lack the build version macro")
    if not all(value.startswith("0.0.0+g" + receipt["source"]["head"][:12] + ".s") for value in baseline_macro_values + current_macro_values):
        refuse("wrong-build-identity", "build version macro does not identify the receipt source revision")
    if baseline_macro_values == current_macro_values:
        macro_change = "same version macro"
    else:
        macro_change = "source fingerprint changes only because the deliberate -g flag participates in CMAKE_C_FLAGS_RELEASE"
    identity = {"schema": "gamebloke.phase36-profile-build/1",
                "receipt_effective_target_commands_sha256": receipt["build"]["effective_target_commands_sha256"],
                "actual_target_commands_sha256": sha_bytes(canonical(actual_commands)),
                "normalized_commands_match": True,
                "verified_differences": {"source_path": [baseline_source, actual_source],
                                          "build_path": [baseline_build, actual_build],
                                          "additional_debug_flag": "-g",
                                          "build_version_macro": macro_change},
                "source_manifest": {"effective_manifest_sha256": receipt["source"]["effective_manifest_sha256"],
                                    "effective_rows_sha256": sha_bytes(canonical(effective_rows)),
                                    "effective_file_count": len(effective_rows),
                                    "post_measurement_metadata_deltas": source_deltas},
                "command_counts": {"release": len(expected_commands), "profile": len(actual_commands)},
                "debug_flags_removed_for_comparison": debug_flags,
                "fingerprint_macros_normalized": fingerprint_macros,
                "release_cache_flags": "-O3 -DNDEBUG",
                "profile_cache_flags": cache_fields["CMAKE_C_FLAGS_RELEASE"],
                "compiler": {"path": compiler_path, "version": compiler_version},
                "cmake_version": cmake_version,
                "host": {"platform": actual_host, "architecture": platform.machine()},
                "profile_executable_sha256": binary_sha,
                "macho_uuid": uuid_line,
                "debug_bundle_source": str(debug_bundle),
                "debug_bundle_file_count": len(bundle_files),
                "dwarf_info_sha256": sha_bytes(debug_out),
                "dwarf_compile_unit_count": debug_text.count("DW_TAG_compile_unit"),
                "optimized_code_flags": ["-O3", "-DNDEBUG"],
                "lto_and_link_settings": "match after exact normalized target command comparison"}
    private_build = EVIDENCE_DIR / "profile-build"
    if private_build.exists() or private_build.is_symlink():
        refuse("stale-output", str(private_build))
    private_build.mkdir(parents=True, mode=0o700)
    destination = private_build / "phase35_rkanoid"
    write_fresh(destination, profile_exe.read_bytes(), limit=128_000_000)
    os.chmod(destination, 0o700)
    if sha_file(destination, 128_000_000) != binary_sha:
        refuse("profile-binary-copy-mismatch", str(destination))
    private_dsym = private_build / "phase35_rkanoid.dSYM"
    if private_dsym.exists() or private_dsym.is_symlink():
        refuse("stale-output", str(private_dsym))
    shutil.copytree(debug_bundle, private_dsym, symlinks=False)
    os.chmod(private_dsym, 0o700)
    for path in private_dsym.rglob("*"):
        if path.is_symlink():
            refuse("debug-symbols-missing", "retained dSYM has a symlink")
        if path.is_dir():
            os.chmod(path, 0o700)
        elif path.is_file():
            os.chmod(path, 0o600)
    retained_uuid_out, _err, _start, _end = run_checked(
        ["/usr/bin/dwarfdump", "--uuid", str(private_dsym)], timeout=15)
    if uuid_line.split()[1] not in retained_uuid_out.decode("utf-8", "replace"):
        refuse("debug-symbols-missing", "retained dSYM UUID does not match sampled executable")
    identity["retained_executable_path"] = str(destination.relative_to(ROOT))
    identity["retained_dsym_path"] = str(private_dsym.relative_to(ROOT))
    identity_path = EVIDENCE_DIR / "profile-build-identity.json"
    identity_bytes = canonical(identity) + b"\n"
    write_fresh(identity_path, identity_bytes)
    identity["identity_path"] = str(identity_path.relative_to(ROOT))
    identity["identity_sha256"] = sha_bytes(identity_bytes)
    return identity, destination


def _sample_report_identity(text: str, pid: int, executable: Path, *,
                            parent_pid: int | None = None,
                            start_identity: str | None = None,
                            binary_sha256: str | None = None,
                            macho_uuid: str | None = None,
                            dsym_path: Path | None = None,
                            verified_argv: list[str] | None = None) -> dict[str, Any]:
    reject_lexical_parent_components(executable, "sampled executable")
    if dsym_path is not None:
        reject_lexical_parent_components(dsym_path, "sampled dSYM")
    process_line = next((x.strip() for x in text.splitlines() if x.strip().startswith("Process:")), "")
    path_line = next((x.strip() for x in text.splitlines() if x.strip().startswith("Path:")), "")
    identifier_line = next((x.strip() for x in text.splitlines() if x.strip().startswith("Identifier:")), "")
    parent_line = next((x.strip() for x in text.splitlines() if x.strip().startswith("Parent Process:")), "")
    launch_line = next((x.strip() for x in text.splitlines() if x.strip().startswith("Launch Time:")), "")
    code_type = next((x.partition(":")[2].strip() for x in text.splitlines() if x.strip().startswith("Code Type:")), "")
    platform_name = next((x.partition(":")[2].strip() for x in text.splitlines() if x.strip().startswith("Platform:")), "")
    if not process_line or process_line.partition(":")[2].strip() != f"phase35_rkanoid [{pid}]":
        refuse("sample-pid-mismatch", process_line or "sample report has no Process line")
    if not path_line:
        refuse("sample-image-mismatch", "sample report does not bind executable path")
    path_value = path_line.partition(":")[2].strip()
    identifier_value = identifier_line.partition(":")[2].strip()
    process_value = process_line.partition(":")[2].strip()
    if identifier_value != "phase35_rkanoid":
        refuse("sample-image-mismatch", identifier_line or "sample report has no Identifier line")
    if parent_pid is not None:
        match = re.search(r"\[(\d+)\]$", parent_line)
        if not match or int(match.group(1)) != parent_pid:
            refuse("sample-parent-mismatch", parent_line or "report has no parent process")
    if start_identity is not None:
        try:
            ps_start = datetime.datetime.strptime(start_identity, "%a %b %d %H:%M:%S %Y").timestamp()
            report_start = datetime.datetime.strptime(
                launch_line.partition(":")[2].strip(), "%Y-%m-%d %H:%M:%S.%f %z").timestamp()
        except ValueError as exc:
            refuse("sample-start-identity-mismatch", f"cannot parse child/report launch time: {exc}")
        if abs(ps_start - report_start) > 1.5:
            refuse("sample-start-identity-mismatch", f"ps/sample launch times differ: {start_identity} / {launch_line}")
    expected_executable = str(Path(os.path.abspath(executable)))
    if expected_executable == path_value:
        path_identity = "exact-path"
    elif path_value in {"/private/tmp/*/phase35_rkanoid", HOME_PLACEHOLDER_PATH}:
        # A redacted path is accepted only when the process is independently
        # bound to the exact task-owned private image, parent, argv, start time,
        # binary digest, and matching Mach-O UUID/dSYM from the launch record.
        if (not is_inside(Path(os.path.abspath(executable)), EVIDENCE_DIR.resolve()) or
                executable.name != "phase35_rkanoid" or
                process_value != f"phase35_rkanoid [{pid}]" or
                identifier_value != "phase35_rkanoid" or parent_pid is None or
                start_identity is None or not binary_sha256 or not macho_uuid or not dsym_path or
                not isinstance(verified_argv, list) or not verified_argv):
            refuse("sample-image-mismatch", f"redacted native image path lacks private-image binding: {path_line}")
        if (not is_inside(Path(os.path.abspath(dsym_path)), EVIDENCE_DIR.resolve()) or
                dsym_path.is_symlink() or not dsym_path.is_dir()):
            refuse("debug-symbols-missing", "redacted sampled executable has no task-owned dSYM")
        path_identity = "darwin-redacted-path-bound-to-private-image"
    else:
        refuse("sample-image-mismatch", path_line)
    if code_type not in {"ARM64", "ARM-64"} or platform_name != "macOS":
        refuse("sample-image-mismatch", f"unexpected sampled image architecture/platform: {code_type}/{platform_name}")
    if binary_sha256 is not None and not re.fullmatch(r"[0-9a-f]{64}", binary_sha256):
        refuse("sample-image-mismatch", "binary digest is malformed")
    if macho_uuid is not None and not re.fullmatch(r"[0-9A-Fa-f-]{36}", macho_uuid):
        refuse("sample-image-mismatch", "Mach-O UUID is malformed")
    if dsym_path is not None:
        if dsym_path.is_symlink() or not dsym_path.is_dir():
            refuse("debug-symbols-missing", "sampled executable dSYM is missing or unsafe")
        if not is_inside(Path(os.path.abspath(dsym_path)), EVIDENCE_DIR.resolve()):
            refuse("debug-symbols-missing", "sampled executable dSYM is outside task-owned evidence")
        if not binary_sha256 or sha_file(executable, 128_000_000) != binary_sha256:
            refuse("wrong-profile-binary", "sampled executable digest differs from the launch binding")
        executable_uuid_out, _err, _start, _end = run_checked(
            ["/usr/bin/dwarfdump", "--uuid", str(executable)], timeout=15)
        executable_uuid_words = executable_uuid_out.decode("utf-8", "replace").split()
        if len(executable_uuid_words) < 2 or executable_uuid_words[1] != macho_uuid:
            refuse("wrong-profile-binary", "sampled executable UUID differs from the launch binding")
        dsym_uuid_out, _err, _start, _end = run_checked(
            ["/usr/bin/dwarfdump", "--uuid", str(dsym_path)], timeout=15)
        if macho_uuid and macho_uuid not in dsym_uuid_out.decode("utf-8", "replace"):
            refuse("sample-image-mismatch", "sample report image UUID is not bound to the retained dSYM")
    if "Call graph:" not in text:
        refuse("malformed-sample", "sample report has no Call graph section")
    return {"process_line": process_line, "path_line": path_line,
            "identifier_line": identifier_line, "parent_line": parent_line,
            "launch_line": launch_line, "code_type": code_type,
            "platform": platform_name, "path_identity": path_identity,
            "parent_pid": parent_pid, "start_identity": start_identity,
            "binary_sha256": binary_sha256, "macho_uuid": macho_uuid,
            "verified_argv": verified_argv}


def parse_call_graph(text: str) -> dict[str, Any]:
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == "Call graph:") + 1
    except StopIteration:
        refuse("malformed-sample", "missing call graph")
    end = next((i for i in range(start, len(lines))
                if lines[i].strip().startswith("Total number in stack")), len(lines))
    section = lines[start:end]
    # The native sampler's branch glyphs have no semantic value. The rendered
    # count column advances by two columns per call level; use its position
    # relative to the thread row, and fail closed on a non-integral level.
    row_re = re.compile(r"^(\s*)([+!|: ]*?)\s*(\d+)\s+(.+?)\s*$")
    thread_nodes: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    stack: list[dict[str, Any]] = []
    thread_column: int | None = None
    for line in section:
        m = row_re.match(line)
        if not m:
            continue
        count_column = m.start(3)
        count, desc = int(m.group(3)), m.group(4)
        if desc.startswith("Thread_") or desc.startswith("Thread "):
            current = {"name": desc, "count": count, "count_column": count_column,
                       "roots": [], "nodes": []}
            thread_nodes.append(current)
            stack = []
            thread_column = count_column
            continue
        if current is None:
            continue
        if thread_column is None:
            refuse("malformed-sample", "call-graph node has no thread-column anchor")
        column_delta = count_column - thread_column
        if column_delta < 0 or column_delta % 2:
            refuse("ambiguous-stack-indentation", f"count column is not aligned to thread indentation: {line}")
        depth = column_delta // 2
        while stack and stack[-1]["indent"] >= depth:
            stack.pop()
        if stack and depth != stack[-1]["indent"] + 1:
            refuse("ambiguous-stack-indentation", f"call-graph depth skips a level: {line}")
        node = {"indent": depth, "count": count, "description": desc,
                "parents": [x["description"] for x in stack], "children": []}
        if stack:
            stack[-1]["children"].append(node)
        else:
            current["roots"].append(node)
        current["nodes"].append(node)
        stack.append(node)
    def describe_frame(desc: str) -> dict[str, Any]:
        source_match = re.search(r"((?:/[^\s:]+)+\.(?:c|cc|cpp|m|mm)):(\d+)", desc)
        image_match = re.search(r"\(in ([^)]+)\)", desc)
        symbol = desc.split(" (in ", 1)[0].strip()
        source = source_match.group(1) if source_match else None
        image = image_match.group(1) if image_match else None
        named = "???" not in symbol and "<unknown>" not in symbol
        if source and "/src/" in source:
            category = "gamebloke_source"
        elif source and "/tests/benchmarks/phase35_rkanoid.c" in source:
            category = "benchmark_harness"
        elif source:
            category = "other_source"
        elif image == "phase35_rkanoid" or not named:
            category = "unresolved"
        elif image:
            category = "external_symbol"
        else:
            category = "unresolved"
        return {"symbol": symbol, "image": image, "source": source,
                "line": int(source_match.group(2)) if source_match else None,
                "named": named, "category": category}

    process_total = 0
    workload_threads: dict[str, int] = {}
    self_counts_by_thread: dict[str, dict[int, int]] = {}
    frame_info_by_node: dict[int, dict[str, Any]] = {}
    frame_counts_by_thread: dict[str, dict[str, int]] = {}
    for thread in thread_nodes:
        process_total += thread["count"]
        self_counts: dict[int, int] = {}
        category_counts = {"gamebloke_source": 0, "benchmark_harness": 0,
                           "other_source": 0, "external_symbol": 0,
                           "unresolved": 0}
        for row in reversed(thread["nodes"]):
            child_count = sum(x["count"] for x in row["children"])
            if child_count > row["count"]:
                refuse("malformed-sample-counts", "call-graph children exceed inclusive parent count")
            self_count = row["count"] - child_count
            self_counts[id(row)] = self_count
            info = describe_frame(row["description"])
            frame_info_by_node[id(row)] = info
            category_counts[info["category"]] += self_count
            if info["source"] and "/tests/benchmarks/phase35_rkanoid.c" in info["source"] and \
               (info["symbol"].startswith("main") or info["symbol"].startswith("phase35_direct_run")):
                workload_threads[thread["name"]] = max(workload_threads.get(thread["name"], 0), row["count"])
        if sum(self_counts.values()) != thread["count"] or sum(category_counts.values()) != thread["count"]:
            refuse("malformed-sample-counts", "exclusive frame categories do not conserve thread observations")
        self_counts_by_thread[thread["name"]] = self_counts
        frame_counts_by_thread[thread["name"]] = category_counts
    if process_total <= 0:
        refuse("unresolved-symbols", "no sampled process observations were parsed")
    if len(workload_threads) != 1:
        refuse("ambiguous-active-thread", f"expected one benchmark execution thread, found {list(workload_threads)}")
    active_name = next(iter(workload_threads))
    active_thread = next(x for x in thread_nodes if x["name"] == active_name)
    active_count = active_thread["count"]
    active_categories = frame_counts_by_thread[active_name]
    active_unresolved = active_categories["unresolved"]
    resolved: list[dict[str, Any]] = []
    external_paths: list[dict[str, Any]] = []
    external_functions: dict[tuple[str, str], int] = {}
    external_callers: dict[tuple[str, str], dict[str, Any]] = {}
    inclusive_candidates: list[dict[str, Any]] = []
    active_self_counts = self_counts_by_thread[active_name]
    for row in active_thread["nodes"]:
        own_count = active_self_counts[id(row)]
        info = frame_info_by_node[id(row)]
        desc = row["description"]
        stack = row["parents"] + [desc]
        if info["category"] == "gamebloke_source":
            resolved.append({"thread": active_name, "count": own_count,
                             "self_count": own_count, "inclusive_count": row["count"],
                             "stack": stack, "symbol": info["symbol"],
                             "source": info["source"], "line": info["line"],
                             "resolved": True}) if own_count else None
            inclusive_candidates.append({"thread": active_name, "count": row["count"],
                                         "self_count": own_count,
                                         "inclusive_count": row["count"],
                                         "stack": stack, "symbol": info["symbol"],
                                         "source": info["source"], "line": info["line"],
                                         "resolved": True})
        elif own_count and info["category"] == "external_symbol":
            caller = None
            for parent_desc in reversed(row["parents"]):
                parent_info = describe_frame(parent_desc)
                if parent_info["category"] == "gamebloke_source":
                    caller = parent_info
                    break
            entry = {"thread": active_name, "count": own_count,
                     "self_count": own_count, "inclusive_count": row["count"],
                     "stack": stack, "symbol": info["symbol"], "image": info["image"],
                     "caller": ({"source": caller["source"], "line": caller["line"],
                                 "symbol": caller["symbol"]} if caller else None),
                     "count_semantics": "exclusive sample observations at the named external leaf"}
            external_paths.append(entry)
            external_functions[(info["image"] or "", info["symbol"])] = \
                external_functions.get((info["image"] or "", info["symbol"]), 0) + own_count
            if caller:
                caller_key = (caller["source"], caller["symbol"])
                group = external_callers.setdefault(caller_key, {"source": caller["source"],
                    "symbol": caller["symbol"], "count": 0, "lines": {}, "external_symbols": {}})
                group["count"] += own_count
                caller_line = str(caller["line"])
                group["lines"][caller_line] = group["lines"].get(caller_line, 0) + own_count
                external_key = f"{info['image']}:{info['symbol']}"
                group["external_symbols"][external_key] = group["external_symbols"].get(external_key, 0) + own_count
    if not resolved:
        refuse("unresolved-symbols", "no resolved Gamebloke source location in sampled stacks")
    resolved.sort(key=lambda x: (-x["count"], x["source"], x["line"] or 0, x["symbol"], x["stack"]))
    top = resolved[0]
    if len(resolved) > 1 and resolved[1]["count"] == top["count"] and \
       (resolved[1]["source"], resolved[1]["line"], resolved[1]["symbol"], resolved[1]["stack"]) != \
       (top["source"], top["line"], top["symbol"], top["stack"]):
        refuse("ambiguous-leader", "top resolved source stacks are tied")
    if active_unresolved >= top["count"]:
        refuse("unresolved-symbols", "unresolved active-thread observations could tie or exceed the named leader")
    resolved_total = active_categories["gamebloke_source"]
    other_thread_count = process_total - active_count
    excluded_breakdown = {"other_threads": other_thread_count,
                          "external_symbols": active_categories["external_symbol"],
                          "benchmark_harness": active_categories["benchmark_harness"],
                          "other_source": active_categories["other_source"]}
    excluded = sum(excluded_breakdown.values())
    if excluded + resolved_total + active_unresolved != process_total:
        refuse("malformed-sample-counts", "resolved, external, harness and unresolved counts do not conserve process observations")
    for item in resolved:
        item["weight"] = item["count"] / active_count
        item["process_weight"] = item["count"] / process_total
        item["count_semantics"] = "exclusive self sample count"
    inclusive_candidates.sort(key=lambda x: (-x["count"], x["source"], x["line"], x["symbol"], x["stack"]))
    for item in inclusive_candidates:
        item["weight"] = item["count"] / active_count
        item["process_weight"] = item["count"] / process_total
        item["count_semantics"] = "inclusive call-tree stack observations; overlaps descendants"
    external_paths.sort(key=lambda x: (-x["count"], x["image"], x["symbol"], x["stack"]))
    for item in external_paths:
        item["weight"] = item["count"] / active_count
        item["process_weight"] = item["count"] / process_total
    external_function_rows = [{"image": image, "symbol": symbol, "count": count,
                               "weight": count / active_count,
                               "count_semantics": "exclusive leaf observations grouped by external function"}
                              for (image, symbol), count in sorted(
                                  external_functions.items(), key=lambda x: (-x[1], x[0]))]
    external_caller_rows = list(external_callers.values())
    for item in external_caller_rows:
        item["weight"] = item["count"] / active_count
        item["line_counts"] = [{"line": int(line), "count": count}
                               for line, count in sorted(item.pop("lines").items(), key=lambda x: int(x[0]))]
        item["external_symbols"] = [{"image_and_symbol": key, "count": count}
                                    for key, count in sorted(item["external_symbols"].items())]
        item["count_semantics"] = "disjoint external self samples grouped by nearest source-backed Gamebloke caller function"
    external_caller_rows.sort(key=lambda x: (-x["count"], x["source"], x["symbol"]))
    return {"denominator": active_count, "process_denominator": process_total,
            "active_thread": {"name": active_name, "inclusive_count": active_count,
                              "process_weight": active_count / process_total},
            "resolved_count": resolved_total, "unresolved_count": active_unresolved,
            "unresolved_breakdown": {"core_image_without_source": sum(
                active_self_counts[id(row)] for row in active_thread["nodes"]
                if frame_info_by_node[id(row)]["category"] == "unresolved" and
                frame_info_by_node[id(row)]["image"] == "phase35_rkanoid"),
                "unknown_or_unsymbolized": sum(
                active_self_counts[id(row)] for row in active_thread["nodes"]
                if frame_info_by_node[id(row)]["category"] == "unresolved" and
                frame_info_by_node[id(row)]["image"] != "phase35_rkanoid")},
            "external_symbol_count": active_categories["external_symbol"],
            "excluded_count": excluded, "excluded_breakdown": excluded_breakdown,
            "active_category_counts": active_categories,
            "top": {**top, "weight": top["count"] / active_count,
                    "count_semantics": "exclusive self sample count",
                    "process_weight": top["count"] / process_total},
            "runner_up": ({**resolved[1]} if len(resolved) > 1 else None),
            "top_paths": resolved,
            "inclusive_paths": inclusive_candidates,
            "external_paths": external_paths,
            "external_function_counts": external_function_rows,
            "external_callers": external_caller_rows,
            "thread_count": len(thread_nodes),
            "threads": [{"name": t["name"], "inclusive_count": t["count"],
                         "active": t["name"] == active_name} for t in thread_nodes]}


def capture_one(receipt: dict[str, Any], phase35: Any, profile_exe: Path,
                capture_dir: Path, source_dir: Path, build_doc: dict[str, Any],
                index: int) -> dict[str, Any]:
    executable = authorized_profile_binary(profile_exe)
    if executable.is_symlink() or not executable.is_file():
        refuse("profile-binary-missing", str(executable))
    before_binary_sha = sha_file(executable, 128_000_000)
    if before_binary_sha != build_doc.get("profile_executable_sha256"):
        refuse("wrong-profile-binary", "sampled private copy differs from the verified profile build")
    uuid_out, _err, _start, _end = run_checked(["/usr/bin/dwarfdump", "--uuid", str(executable)], timeout=15)
    current_uuid = uuid_out.decode("utf-8", "replace").split()
    if len(current_uuid) < 2 or current_uuid[1] != build_doc.get("macho_uuid", "").split()[1]:
        refuse("wrong-profile-binary", "sampled private copy Mach-O UUID differs")
    dsym = executable.with_name(executable.name + ".dSYM")
    if not dsym.is_dir() or dsym.is_symlink():
        refuse("debug-symbols-missing", "sampled private executable has no retained dSYM")
    rom = project_file(Path(receipt["fixture"]["image"]["path"]), limit=16_000_000)
    if sha_file(rom, 16_000_000) != receipt["fixture"]["image"]["sha256"]:
        refuse("fixture-authority-mismatch", "admitted local fixture changed")
    recorded_argv = receipt["phase36"].get("profile_window_argv")
    if (not isinstance(recorded_argv, list) or len(recorded_argv) != 8 or
            recorded_argv[1] != "--rom" or recorded_argv[3:] !=
            ["--mode", "core", "--scenario", "neutral", "--window-markers"] or
            Path(recorded_argv[2]) != rom):
        refuse("profile-command-mismatch", "receipt profile argv is not the exact core/neutral window route")
    argv = [str(executable), *recorded_argv[1:]]
    raw_path = validate_output_target(capture_dir / f"capture-{index:02d}.sample.txt", capture_dir)
    guest_path = validate_output_target(capture_dir / f"capture-{index:02d}.guest.json", capture_dir)
    stderr_path = validate_output_target(capture_dir / f"capture-{index:02d}.stderr.txt", capture_dir)
    sampler_stdout_path = validate_output_target(capture_dir / f"capture-{index:02d}.sampler-stdout.txt", capture_dir)
    launch_path = validate_output_target(capture_dir / f"capture-{index:02d}.launch.json", capture_dir)
    start_wall = time.time_ns()
    try:
        child = subprocess.Popen(argv, cwd=str(ROOT), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                 start_new_session=True)
    except OSError as exc:
        refuse("process-start-failed", str(exc))
    sample_rc: int | None = None
    sampler_start = sampler_end = 0
    collector: BoundedPipeCollector | None = None
    capture_complete = False
    try:
        collector = BoundedPipeCollector(child, MAX_PROCESS_OUTPUT)
        # The begin marker is the readiness signal; it is not accepted as the
        # measured interval edge. Both pipes are drained under one output cap.
        if not collector.wait_for_stderr_line(timeout=10):
            refuse("marker-missing", "benchmark did not emit its begin marker")
        begin_end = collector.stderr.find(b"\n") + 1
        begin_line = bytes(collector.stderr[:begin_end])
        if not begin_line.startswith(b"phase35-window begin "):
            refuse("marker-mismatch", begin_line.decode("utf-8", "replace").strip())
        time.sleep(0.03)
        target = verify_pid_command(child.pid, argv)
        validate_target_argv(argv, target["observed_command"], argv)
        if sha_file(executable, 128_000_000) != before_binary_sha:
            refuse("profile-binary-changed", "executable changed immediately before sampling")
        sampler_argv = ["/usr/bin/sample", str(child.pid), str(SAMPLE_SECONDS),
                        str(SAMPLE_INTERVAL_MS), "-fullPaths", "-file", str(raw_path)]
        sample_rc, sample_stdout, sample_stderr, sampler_start, sampler_end = run_bounded(
            sampler_argv, timeout=SAMPLE_SECONDS + 20, output_limit=MAX_PROCESS_OUTPUT,
            on_tick=collector.drain_ready)
        if sample_rc != 0:
            refuse("sampler-failed", sample_stderr.decode("utf-8", "replace")[-1500:])
        if child.poll() is not None:
            refuse("target-exited-during-capture", f"pid={child.pid}")
        target_after = verify_pid_command(child.pid, argv)
        if target_after["start_identity"] != target["start_identity"]:
            refuse("foreign-pid", "target PID start identity changed during sample")
        stdout, stderr = collector.finish(timeout=MAX_CAPTURE_SECONDS)
        capture_complete = True
    except subprocess.TimeoutExpired:
        refuse("benchmark-timeout", f"benchmark exceeded {MAX_CAPTURE_SECONDS}s")
    except GateError:
        raise
    finally:
        try:
            if not capture_complete:
                terminate_and_reap_group(child.pid, child)
        finally:
            if collector is not None:
                collector.close()
    if child.returncode != 0:
        refuse("benchmark-failed", f"exit={child.returncode}: {stderr[-1000:].decode('utf-8','replace')}")
    if sha_file(executable, 128_000_000) != before_binary_sha:
        refuse("profile-binary-changed", "profile executable identity changed during run")
    begin, end = parse_markers(stderr, child.pid)
    guest = strict_json_from_bytes(stdout, "benchmark guest record")
    if not isinstance(guest, dict):
        refuse("guest-output-invalid", "driver output is not one JSON object")
    guest_summary = validate_guest_record(guest, phase35, receipt)
    win = guest.get("window", {})
    measured_start = win.get("start_ns")
    measured_end = win.get("end_ns")
    if not isinstance(measured_start, int) or not isinstance(measured_end, int) or \
       not (begin["mono_ns"] <= measured_start <= sampler_start < sampler_end <= measured_end <= end["mono_ns"]):
        refuse("capture-outside-window", "native sampler interval is not inside the recorded measured window")
    if not (begin["mono_ns"] <= sampler_start and sampler_end <= end["mono_ns"]):
        refuse("marker-mismatch", "capture escaped marker bounds")
    raw_data = read_bounded_file(raw_path, MAX_SAMPLE, label="native sample report")
    if not raw_data:
        refuse("sample-output-missing", "native sample report is empty")
    report_text = raw_data.decode("utf-8", "replace")
    image = _sample_report_identity(report_text, child.pid, executable,
                                    parent_pid=os.getpid(),
                                    start_identity=target["start_identity"],
                                    binary_sha256=before_binary_sha,
                                    macho_uuid=build_doc["macho_uuid"].split()[1],
                                    dsym_path=dsym, verified_argv=argv)
    full_stacks = parse_call_graph(report_text)
    stacks = public_attribution(full_stacks, source_dir)
    write_fresh(guest_path, canonical(guest) + b"\n")
    write_fresh(stderr_path, stderr)
    write_fresh(sampler_stdout_path, sample_stdout + sample_stderr)
    launch = {"schema": "gamebloke.phase36-launch/1", "started_wall_ns": start_wall,
              "benchmark_argv": argv, "sampler_argv": sampler_argv,
              "benchmark_pid": child.pid, "benchmark_returncode": child.returncode,
              "target_identity": target, "markers": {"begin": begin, "end": end},
              "measured_window": {"start_ns": measured_start, "end_ns": measured_end,
                                  "clock": "CLOCK_MONOTONIC"},
              "sampler_window": {"start_ns": sampler_start, "end_ns": sampler_end,
                                 "clock": "CLOCK_MONOTONIC"},
              "parent_pid": os.getpid(),
              "profile_executable": {"path": str(executable), "sha256": before_binary_sha,
                                     "macho_uuid": build_doc["macho_uuid"].split()[1],
                                     "dsym_path": str(dsym)},
              "profile_source_root": str(source_dir),
              "fixture_sha256": receipt["fixture"]["image"]["sha256"],
              "raw_report_path": str(raw_path), "raw_report_sha256": sha_bytes(raw_data),
              "guest_record_path": str(guest_path), "guest_record_sha256": sha_file(guest_path),
              "stderr_path": str(stderr_path), "stderr_sha256": sha_file(stderr_path),
              "sampler_output_path": str(sampler_stdout_path), "sampler_output_sha256": sha_file(sampler_stdout_path),
              "sample_report_identity": image, "guest": guest_summary,
              "attribution": full_stacks}
    launch_bytes = canonical(launch) + b"\n"
    write_fresh(launch_path, launch_bytes)
    return {"id": index, "pid": child.pid, "start_identity": target["start_identity"],
            "mode": "core", "scenario": "neutral",
            "raw_report_path": str(raw_path.relative_to(ROOT)), "raw_report_sha256": sha_bytes(raw_data),
            "launch_path": str(launch_path.relative_to(ROOT)), "launch_sha256": sha_bytes(launch_bytes),
            "guest_record_path": str(guest_path.relative_to(ROOT)),
            "guest_record_sha256": sha_file(guest_path),
            "measured_window": launch["measured_window"], "sampler_window": launch["sampler_window"],
            "markers": launch["markers"], "attribution": stacks}


def public_attribution(stacks: dict[str, Any], source_dir: Path) -> dict[str, Any]:
    """Replace isolated absolute source paths with repository-relative evidence."""
    result = copy.deepcopy(stacks)
    source_root = Path(os.path.abspath(source_dir))
    for key in ("top", "runner_up"):
        item = result.get(key)
        if item is None:
            continue
        try:
            item["source"] = Path(item["source"]).relative_to(source_root).as_posix()
        except (ValueError, TypeError):
            refuse("source-manifest-mismatch", f"sampled source is outside recovered snapshot: {item.get('source')}")
        item["stack"] = [frame.replace(str(source_root) + "/", "") for frame in item["stack"]]
    for key in ("top_paths", "inclusive_paths"):
        paths = []
        for item in result.get(key, []):
            entry = copy.deepcopy(item)
            try:
                entry["source"] = Path(entry["source"]).relative_to(source_root).as_posix()
            except (ValueError, TypeError):
                refuse("source-manifest-mismatch", f"sampled source is outside recovered snapshot: {entry.get('source')}")
            entry["stack"] = [frame.replace(str(source_root) + "/", "") for frame in entry["stack"]]
            paths.append(entry)
        result[key] = paths
    for item in result.get("external_paths", []):
        if item.get("caller") and item["caller"].get("source"):
            try:
                item["caller"]["source"] = Path(item["caller"]["source"]).relative_to(source_root).as_posix()
            except ValueError:
                refuse("source-manifest-mismatch", f"external leaf caller is outside recovered snapshot: {item['caller']['source']}")
        item["stack"] = [frame.replace(str(source_root) + "/", "") for frame in item["stack"]]
    for item in result.get("external_callers", []):
        try:
            item["source"] = Path(item["source"]).relative_to(source_root).as_posix()
        except ValueError:
            refuse("source-manifest-mismatch", f"external caller is outside recovered snapshot: {item.get('source')}")
    return result


def compact_attribution(attribution: dict[str, Any]) -> dict[str, Any]:
    """Keep ranked evidence in the tracked report; complete trees stay in ignored raw captures."""
    return {
        "denominator": attribution["denominator"],
        "process_denominator": attribution["process_denominator"],
        "resolved_count": attribution["resolved_count"],
        "unresolved_count": attribution["unresolved_count"],
        "unresolved_breakdown": attribution["unresolved_breakdown"],
        "excluded_count": attribution["excluded_count"],
        "excluded_breakdown": attribution["excluded_breakdown"],
        "external_symbol_count": attribution["external_symbol_count"],
        "active_category_counts": attribution["active_category_counts"],
        "active_thread": attribution["active_thread"],
        "thread_count": attribution["thread_count"],
        "top": attribution["top"],
        "runner_up": attribution["runner_up"],
        "top_paths": attribution["top_paths"][:5],
        "inclusive_paths": attribution["inclusive_paths"][:5],
        "external_paths": attribution["external_paths"][:1],
        "external_function_counts": attribution["external_function_counts"],
        "external_callers": attribution["external_callers"],
    }


def compact_capture(row: dict[str, Any]) -> dict[str, Any]:
    result = {key: copy.deepcopy(value) for key, value in row.items() if key != "attribution"}
    result["attribution"] = compact_attribution(row["attribution"])
    return result


def strict_json_from_bytes(data: bytes, label: str) -> Any:
    try:
        if len(data) > 8_000_000:
            refuse("guest-output-invalid", f"{label} is oversized")
        return json.loads(data.decode("utf-8"), object_pairs_hook=_pairs,
                          parse_constant=lambda value: refuse("malformed-json", value))
    except GateError:
        raise
    except (UnicodeError, json.JSONDecodeError) as exc:
        refuse("guest-output-invalid", f"{label}: {exc}")


def perf03_requirement_text(requirements: str) -> str:
    match = re.search(r"(?ms)^- \[[ xX]\] \*\*PERF-03\*\*:\s*(.+?)(?=\n- \[[ xX]\]|\n### |\Z)", requirements)
    if not match:
        refuse("evidence-map-missing", "PERF-03 text was not found")
    return " ".join(match.group(1).split())


def requirement_map() -> dict[str, Any]:
    req = (ROOT / ".planning/workstreams/gba-runtime-performance/REQUIREMENTS.md").read_text()
    road = (ROOT / ".planning/workstreams/gba-runtime-performance/ROADMAP.md").read_text()
    perf03 = perf03_requirement_text(req)
    phase = re.search(r"(?ms)^### Phase 36:.*?(?=^### Phase 37:|\Z)", road)
    if not phase:
        refuse("evidence-map-missing", "Phase 36 roadmap text was not found")
    criteria = re.findall(r"^\d+\. (.+?)(?=\n\d+\. |\n\n\*\*Plans\*\*)", phase.group(0), re.M | re.S)
    criteria = [" ".join(x.split()) for x in criteria]
    if len(criteria) < 2:
        refuse("evidence-map-missing", "both Phase 36 success criteria were not found")
    return {"requirement_id": "PERF-03", "requirement_text": perf03,
            "roadmap_success_criteria": criteria[:2],
            "attribution_evidence": "captures[].attribution plus build/receipt bindings",
            "throughput_source": "Phase 35 unprofiled Release receipt; profile timing is excluded",
            "candidate_evidence": {"path": str(PHASE_DIR.relative_to(ROOT) / "36-CANDIDATE.json"),
                                   "status": "pending until task 36-01-02"}}


def profile_document(receipt_path: Path, receipt: dict[str, Any], profile_exe: Path,
                     capture_dir: Path, captures: list[dict[str, Any]],
                     build_doc: dict[str, Any], retained_exe: Path) -> dict[str, Any]:
    leaders = [(x["attribution"]["top"]["source"], x["attribution"]["top"]["line"],
                x["attribution"]["top"]["symbol"]) for x in captures]
    if len(set(leaders)) != 1:
        refuse("contradictory-leaders", f"capture leaders differ: {leaders}")
    inclusive_leaders = [(x["attribution"]["inclusive_paths"][0]["source"],
                          x["attribution"]["inclusive_paths"][0]["line"],
                          x["attribution"]["inclusive_paths"][0]["symbol"])
                         for x in captures if x["attribution"].get("inclusive_paths")]
    if len(inclusive_leaders) != len(captures) or len(set(inclusive_leaders)) != 1:
        refuse("contradictory-leaders", f"inclusive capture leaders differ or are unresolved: {inclusive_leaders}")
    external_caller_leaders = [(x["attribution"]["external_callers"][0]["source"],
                                x["attribution"]["external_callers"][0]["symbol"])
                               for x in captures if x["attribution"].get("external_callers")]
    if len(external_caller_leaders) != len(captures) or len(set(external_caller_leaders)) != 1:
        refuse("contradictory-leaders", f"external leaf caller differs or is unresolved: {external_caller_leaders}")
    external_function_leaders = [(x["attribution"]["external_function_counts"][0]["image"],
                                  x["attribution"]["external_function_counts"][0]["symbol"])
                                 for x in captures if x["attribution"].get("external_function_counts")]
    if len(external_function_leaders) != len(captures) or len(set(external_function_leaders)) != 1:
        refuse("contradictory-leaders", f"external leaf function differs or is unresolved: {external_function_leaders}")
    leader = captures[0]["attribution"]["top"]
    inclusive_leader = captures[0]["attribution"]["inclusive_paths"][0]
    external_caller_leader = captures[0]["attribution"]["external_callers"][0]
    external_function_leader = captures[0]["attribution"]["external_function_counts"][0]
    # Full paths and argv are retained only in the private launch records.
    return {"schema_version": PROFILE_SCHEMA,
            "receipt": {"path": str(receipt_path.relative_to(ROOT)),
                        "sha256": sha_file(receipt_path),
                        "phase35_sample_id": receipt["phase36"]["sample_id"]},
            "workload": {"fixture_id": receipt["fixture"]["id"],
                         "fixture_sha256": receipt["fixture"]["image"]["sha256"],
                         "profile": receipt["fixture"]["profile"],
                         "mode": "core", "scenario": "neutral", "logical_mask": 0,
                         "warmup_frames": 24, "measured_frames": 120},
            "build": {"source_head": receipt["source"]["head"],
                      "source_manifest_sha256": receipt["source"]["effective_manifest_sha256"],
                      "compiler": receipt["build"]["compiler"],
                      "release_flags_reference": "Phase 35 build.effective_target_commands",
                      "debug_symbols": True,
                      "profile_executable_sha256": sha_file(profile_exe, 128_000_000),
                      "profile_executable_path": str(retained_exe.relative_to(ROOT)),
                      "effective_commands_path": build_doc["identity_path"],
                      "effective_commands_sha256": build_doc["identity_sha256"],
                      "build_identity_summary": {
                          "normalized_commands_match": build_doc["normalized_commands_match"],
                          "command_counts": build_doc["command_counts"],
                          "debug_flags_removed_for_comparison": build_doc["debug_flags_removed_for_comparison"],
                          "fingerprint_macros_normalized": build_doc["fingerprint_macros_normalized"],
                          "verified_differences": ["isolated source/build path substitutions", "-g debug information"],
                          "build_version_macro": build_doc["verified_differences"]["build_version_macro"],
                          "optimized_code_flags": build_doc["optimized_code_flags"],
                          "lto_and_link_settings": build_doc["lto_and_link_settings"],
                          "macho_uuid": build_doc["macho_uuid"].split()[1],
                          "dwarf_info_sha256": build_doc["dwarf_info_sha256"],
                          "source_manifest": {"effective_manifest_sha256": build_doc["source_manifest"]["effective_manifest_sha256"],
                                              "effective_rows_sha256": build_doc["source_manifest"]["effective_rows_sha256"],
                                              "effective_file_count": build_doc["source_manifest"]["effective_file_count"],
                                              "post_measurement_metadata_deltas": build_doc["source_manifest"]["post_measurement_metadata_deltas"]}},
                      "sampler": {"path": "/usr/bin/sample", "version": platform.mac_ver()[0],
                                  "binary_sha256": sha_file(Path("/usr/bin/sample"), 32_000_000),
                                  "interval_ms": SAMPLE_INTERVAL_MS, "duration_seconds": SAMPLE_SECONDS}},
            "host": {"system": platform.platform(), "kernel_release": platform.release(),
                     "architecture": platform.machine(), "python": platform.python_version(),
                     "toolchain_release": receipt["toolchain"].get("release"),
                     "clock": "CLOCK_MONOTONIC"},
            "captures": [compact_capture(row) for row in captures],
            "attribution": {"common_supported_path": {"source": leader["source"],
                                                        "line": leader["line"],
                                                        "symbol": leader["symbol"],
                                                        "stack": leader["stack"],
                                                        "interpretation": "highest-ranked source-backed Gamebloke self stack; its low self weight is not the dominant workload cost",
                                                        "count_semantics": leader["count_semantics"]},
                            "dominant_inclusive_path": {"source": inclusive_leader["source"],
                                                         "line": inclusive_leader["line"],
                                                         "symbol": inclusive_leader["symbol"],
                                                         "stack": inclusive_leader["stack"],
                                                         "count_semantics": inclusive_leader["count_semantics"]},
                            "dominant_external_leaf": {"image": external_function_leader["image"],
                                                        "symbol": external_function_leader["symbol"],
                                                        "sample_count_by_capture": [
                                                            x["attribution"]["external_function_counts"][0]["count"]
                                                            for x in captures],
                                                        "count_semantics": external_function_leader["count_semantics"]},
                            "dominant_source_backed_caller": {
                                "source": external_caller_leader["source"],
                                "symbol": external_caller_leader["symbol"],
                                "sample_count_by_capture": [
                                    x["attribution"]["external_callers"][0]["count"]
                                    for x in captures],
                                "line_counts_by_capture": [
                                    x["attribution"]["external_callers"][0]["line_counts"]
                                    for x in captures],
                                "count_semantics": external_caller_leader["count_semantics"]},
                            "capture_count": len(captures),
                            "corroboration": "independent fresh-process captures repeat the Gamebloke self leader, inclusive CPU path, external leaf function, and nearest source-backed caller; compact ranked paths and runner-ups are retained here, with complete call trees in ignored raw capture evidence",
                            "sample_counts_are": "relative sampled stack observations, not calls or exact durations; external library leaves remain separate from Gamebloke self samples",
            "active_execution_threads": [
                                {"capture": x["id"], **x["attribution"]["active_thread"]} for x in captures],
                            "ranked_paths": [
                                {"capture": x["id"], "denominator": x["attribution"]["denominator"],
                                 "top": x["attribution"]["top"],
                                 "runner_up": x["attribution"].get("runner_up"),
                                 "top_external_path": x["attribution"]["external_paths"][0],
                                 "top_external_caller": x["attribution"]["external_callers"][0],
                                 "excluded_count": x["attribution"]["excluded_count"],
                                 "unresolved_count": x["attribution"]["unresolved_count"]}
                                for x in captures],
                            "throughput_source": "unprofiled Phase 35 Release receipt",
                            "unresolved_and_excluded": [
                                {"capture": x["id"], "denominator": x["attribution"]["denominator"],
                                 "resolved_count": x["attribution"]["resolved_count"],
                                 "unresolved_count": x["attribution"]["unresolved_count"],
                                 "unresolved_breakdown": x["attribution"]["unresolved_breakdown"],
                                 "external_symbol_count": x["attribution"]["external_symbol_count"],
                                 "excluded_count": x["attribution"]["excluded_count"],
                                 "excluded_breakdown": x["attribution"]["excluded_breakdown"]} for x in captures]},
            "evidence_map": requirement_map()}


def validate_capture_row(row: dict[str, Any], receipt: dict[str, Any], capture_dir: Path,
                         *, verify_files: bool = True) -> None:
    if row.get("mode") != "core" or row.get("scenario") != "neutral":
        refuse("wrong-mode", "profile capture does not use core/neutral")
    attribution = row.get("attribution", {})
    top = attribution.get("top", {})
    denominator = attribution.get("denominator")
    if (not isinstance(denominator, int) or isinstance(denominator, bool) or denominator <= 0 or
            not isinstance(top.get("count"), int) or top["count"] <= 0 or top["count"] > denominator or
            not isinstance(top.get("weight"), (int, float)) or
            not math.isclose(top["weight"], top["count"] / denominator, rel_tol=1e-12)):
        refuse("invalid-sample-counts", "top observation count and denominator are inconsistent")
    if top.get("source") is None or not top.get("symbol") or not isinstance(top.get("line"), int):
        refuse("unresolved-symbols", "leading sample must resolve to a named source line and symbol")
    if top.get("count_semantics") != "exclusive self sample count":
        refuse("invalid-sample-counts", "leading path must state its exclusive self-count meaning")
    if not attribution.get("top_paths") or attribution["top_paths"][0] != top:
        refuse("attribution-mismatch", "top sample row differs from the ranked self paths")
    process_denominator = attribution.get("process_denominator")
    resolved_count = attribution.get("resolved_count")
    unresolved_count = attribution.get("unresolved_count")
    excluded_count = attribution.get("excluded_count")
    excluded_breakdown = attribution.get("excluded_breakdown", {})
    active_categories = attribution.get("active_category_counts", {})
    unresolved_breakdown = attribution.get("unresolved_breakdown", {})
    if (not isinstance(excluded_breakdown, dict) or
            not all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
                    for value in excluded_breakdown.values()) or
            not isinstance(active_categories, dict) or
            not all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
                    for value in active_categories.values()) or
            not isinstance(unresolved_breakdown, dict) or
            not all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
                    for value in unresolved_breakdown.values()) or
            not all(isinstance(value, int) and not isinstance(value, bool) and value >= 0
                for value in (process_denominator, resolved_count, unresolved_count, excluded_count)) or
            resolved_count + unresolved_count + excluded_count != process_denominator or
            sum(excluded_breakdown.values()) != excluded_count or
            sum(active_categories.values()) != denominator or
            sum(unresolved_breakdown.values()) != unresolved_count or
            attribution.get("external_symbol_count") != excluded_breakdown.get("external_symbols") or
            active_categories.get("external_symbol") != attribution.get("external_symbol_count")):
        refuse("invalid-sample-counts", "resolved, unresolved and excluded observations do not conserve process counts")
    inclusive_paths = attribution.get("inclusive_paths")
    if not isinstance(inclusive_paths, list) or not inclusive_paths or \
       inclusive_paths[0].get("count_semantics") != "inclusive call-tree stack observations; overlaps descendants":
        refuse("invalid-sample-counts", "leading inclusive path and its overlapping count meaning are required")
    external_paths = attribution.get("external_paths")
    external_callers = attribution.get("external_callers")
    external_functions = attribution.get("external_function_counts")
    if (not isinstance(external_paths, list) or not external_paths or
            not isinstance(external_callers, list) or not external_callers or
            not isinstance(external_functions, list) or not external_functions or
            external_paths[0].get("count_semantics") !=
                "exclusive sample observations at the named external leaf" or
            external_callers[0].get("count_semantics") !=
                "disjoint external self samples grouped by nearest source-backed Gamebloke caller function"):
        refuse("unresolved-symbols", "named external leaf and source-backed caller paths are required")
    if any(not isinstance(x.get("count"), int) or x["count"] <= 0 for x in
           (external_paths[0], external_callers[0], external_functions[0])):
        refuse("invalid-sample-counts", "leading external leaf/caller observations must be positive")
    measured, sampled = row.get("measured_window", {}), row.get("sampler_window", {})
    if sampled.get("clock") != "CLOCK_MONOTONIC" or measured.get("clock") != "CLOCK_MONOTONIC":
        refuse("clock-mismatch", "profile and benchmark windows must use CLOCK_MONOTONIC")
    if not (isinstance(measured.get("start_ns"), int) and isinstance(measured.get("end_ns"), int) and
            isinstance(sampled.get("start_ns"), int) and isinstance(sampled.get("end_ns"), int) and
            measured["start_ns"] <= sampled["start_ns"] < sampled["end_ns"] <= measured["end_ns"]):
        refuse("capture-outside-window", "sample interval does not fit measured window")
    markers = row.get("markers", {})
    if (markers.get("begin", {}).get("pid") != row.get("pid") or
            markers.get("end", {}).get("pid") != row.get("pid") or
            markers.get("begin", {}).get("mode") != "core" or markers.get("end", {}).get("mode") != "core" or
            markers.get("begin", {}).get("scenario") != "neutral" or
            markers.get("end", {}).get("scenario") != "neutral"):
        refuse("marker-mismatch", "profile row does not contain matching workload markers")
    if verify_files:
        report = Path(row.get("raw_report_path", ""))
        launch_path = Path(row.get("launch_path", ""))
        guest_path = Path(row.get("guest_record_path", ""))
        report = report if report.is_absolute() else ROOT / report
        launch_path = launch_path if launch_path.is_absolute() else ROOT / launch_path
        guest_path = guest_path if guest_path.is_absolute() else ROOT / guest_path
        reject_lexical_parent_components(report, "raw profile report")
        reject_lexical_parent_components(launch_path, "launch record")
        reject_lexical_parent_components(guest_path, "guest record")
        report = Path(os.path.abspath(report)); launch_path = Path(os.path.abspath(launch_path))
        guest_path = Path(os.path.abspath(guest_path))
        if not is_inside(Path(os.path.abspath(report)), capture_dir) or not is_inside(Path(os.path.abspath(launch_path)), capture_dir):
            refuse("unsafe-input-path", "capture artifacts are outside owned capture directory")
        if not is_inside(guest_path, capture_dir):
            refuse("unsafe-input-path", "guest record is outside owned capture directory")
        reject_symlink_components(report, capture_dir); reject_symlink_components(launch_path, capture_dir)
        reject_symlink_components(guest_path, capture_dir)
        raw_report_data = read_bounded_file(report, MAX_SAMPLE, label="native sample report")
        if sha_bytes(raw_report_data) != row.get("raw_report_sha256"):
            refuse("sample-output-mismatch", "raw profile digest changed")
        if sha_file(launch_path) != row.get("launch_sha256"):
            refuse("launch-record-mismatch", "launch record digest changed")
        if sha_file(guest_path) != row.get("guest_record_sha256"):
            refuse("guest-output-mismatch", "guest record digest changed")
        launch = strict_json(launch_path)
        if launch.get("benchmark_pid") != row.get("pid"):
            refuse("sample-pid-mismatch", "launch PID differs from profile row")
        if launch.get("target_identity", {}).get("pid") != row.get("pid") or \
           launch.get("target_identity", {}).get("start_identity") != row.get("start_identity"):
            refuse("sample-pid-mismatch", "launch identity differs from exact child process")
        profile_image = launch.get("profile_executable", {})
        image_path = authorized_profile_binary(Path(profile_image.get("path", "")))
        image_digest = profile_image.get("sha256")
        if sha_file(image_path, 128_000_000) != image_digest:
            refuse("wrong-profile-binary", "launch executable no longer matches its recorded digest")
        uuid_out, _err, _start, _end = run_checked(
            ["/usr/bin/dwarfdump", "--uuid", str(image_path)], timeout=15)
        image_uuid = uuid_out.decode("utf-8", "replace").split()
        if len(image_uuid) < 2 or image_uuid[1] != profile_image.get("macho_uuid"):
            refuse("wrong-profile-binary", "launch executable UUID differs")
        dsym_path = Path(profile_image.get("dsym_path", ""))
        reject_lexical_parent_components(dsym_path, "profile dSYM")
        if dsym_path.is_symlink() or not dsym_path.is_dir() or \
           not is_inside(Path(os.path.abspath(dsym_path)), EVIDENCE_DIR.resolve()):
            refuse("debug-symbols-missing", "launch dSYM is missing or outside task evidence")
        expected_recorded_argv = [str(image_path), *receipt["phase36"]["profile_window_argv"][1:]]
        validate_target_argv(launch.get("benchmark_argv", []),
                             launch.get("target_identity", {}).get("observed_command", ""),
                             expected_recorded_argv)
        if launch.get("fixture_sha256") != receipt["fixture"]["image"]["sha256"]:
            refuse("fixture-authority-mismatch", "launch fixture differs")
        mw, sw = launch.get("measured_window", {}), launch.get("sampler_window", {})
        if not (isinstance(mw.get("start_ns"), int) and isinstance(mw.get("end_ns"), int) and
                isinstance(sw.get("start_ns"), int) and isinstance(sw.get("end_ns"), int) and
                mw["start_ns"] <= sw["start_ns"] < sw["end_ns"] <= mw["end_ns"]):
            refuse("capture-outside-window", "sample interval does not fit measured window")
        if mw != measured or sw != sampled or launch.get("markers") != markers:
            refuse("launch-record-mismatch", "profile windows or markers differ from the digest-bound launch record")
        guest = strict_json(guest_path)
        phase35 = load_phase35()
        guest_summary = validate_guest_record(guest, phase35, receipt)
        if guest_summary != launch.get("guest"):
            refuse("guest-output-mismatch", "launch guest summary differs from the retained record")
        stderr = Path(launch.get("stderr_path", ""))
        sampler_output = Path(launch.get("sampler_output_path", ""))
        if not stderr.is_absolute(): stderr = ROOT / stderr
        if not sampler_output.is_absolute(): sampler_output = ROOT / sampler_output
        reject_lexical_parent_components(stderr, "capture stderr")
        reject_lexical_parent_components(sampler_output, "sampler output")
        stderr = Path(os.path.abspath(stderr)); sampler_output = Path(os.path.abspath(sampler_output))
        for path, digest, code in ((stderr, launch.get("stderr_sha256"), "launch-record-mismatch"),
                                   (sampler_output, launch.get("sampler_output_sha256"), "launch-record-mismatch")):
            reject_symlink_components(path, capture_dir)
            if sha_file(path, MAX_SAMPLE) != digest:
                refuse(code, f"capture support output changed: {path.name}")
        markers_from_stderr = parse_markers(stderr.read_bytes(), row["pid"])
        if {"begin": markers_from_stderr[0], "end": markers_from_stderr[1]} != markers:
            refuse("marker-mismatch", "retained stderr marker records differ")
        report_text = raw_report_data.decode("utf-8", "replace")
        report_identity = _sample_report_identity(
            report_text, row["pid"], image_path,
            parent_pid=launch.get("parent_pid"),
            start_identity=launch.get("target_identity", {}).get("start_identity"),
            binary_sha256=image_digest, macho_uuid=image_uuid[1], dsym_path=dsym_path,
            verified_argv=expected_recorded_argv)
        if report_identity != launch.get("sample_report_identity"):
            refuse("sample-image-mismatch", "sample report identity differs from the digest-bound launch record")
        parsed = parse_call_graph(report_text)
        parsed = public_attribution(parsed, Path(launch["profile_source_root"]))
        if compact_attribution(parsed) != row["attribution"]:
            refuse("attribution-mismatch", "profile row does not match raw stacks")


def validate_profile_doc(profile: dict[str, Any], receipt_path: Path, receipt: dict[str, Any],
                         capture_dir: Path, *, verify_files: bool = True) -> None:
    if profile.get("schema_version") != PROFILE_SCHEMA:
        refuse("profile-schema-mismatch", str(profile.get("schema_version")))
    if profile.get("receipt", {}).get("sha256") != sha_file(receipt_path):
        refuse("receipt-binding-mismatch", "profile receipt digest differs")
    if profile.get("receipt", {}).get("phase35_sample_id") != receipt["phase36"]["sample_id"]:
        refuse("receipt-binding-mismatch", "selected Phase 35 sample id differs")
    if profile.get("workload", {}).get("mode") != "core" or profile.get("workload", {}).get("scenario") != "neutral":
        refuse("wrong-mode", "profile must bind core/neutral")
    if profile.get("build", {}).get("source_manifest_sha256") != receipt["source"]["effective_manifest_sha256"]:
        refuse("source-manifest-mismatch", "profile source identity differs")
    identity_path = project_file(Path(profile["build"].get("effective_commands_path", "")))
    if sha_file(identity_path) != profile["build"].get("effective_commands_sha256"):
        refuse("wrong-build-identity", "profile build identity digest differs")
    identity = strict_json(identity_path)
    if identity.get("normalized_commands_match") is not True or \
       identity.get("receipt_effective_target_commands_sha256") != receipt["build"]["effective_target_commands_sha256"] or \
       identity.get("profile_executable_sha256") != profile["build"].get("profile_executable_sha256"):
        refuse("wrong-build-identity", "profile build evidence does not match receipt or binary")
    retained = project_file(Path(profile["build"].get("profile_executable_path", "")), limit=128_000_000)
    if sha_file(retained, 128_000_000) != profile["build"].get("profile_executable_sha256"):
        refuse("wrong-profile-binary", "retained profile executable digest differs")
    captures = profile.get("captures")
    if not isinstance(captures, list) or len(captures) != 2:
        refuse("missing-captures", "exactly two independent captures are required")
    for row in captures:
        validate_capture_row(row, receipt, capture_dir, verify_files=verify_files)
    tops = [(row["attribution"]["top"].get("source"), row["attribution"]["top"].get("line"),
             row["attribution"]["top"].get("symbol")) for row in captures]
    if tops[0] != tops[1]:
        refuse("contradictory-leaders", str(tops))
    if not all(tops[0]):
        refuse("unresolved-symbols", "leader must have a named source location and symbol")
    inclusive_tops = [(row["attribution"]["inclusive_paths"][0].get("source"),
                       row["attribution"]["inclusive_paths"][0].get("line"),
                       row["attribution"]["inclusive_paths"][0].get("symbol")) for row in captures]
    if inclusive_tops[0] != inclusive_tops[1]:
        refuse("contradictory-leaders", str(inclusive_tops))
    external_caller_tops = [(row["attribution"]["external_callers"][0].get("source"),
                             row["attribution"]["external_callers"][0].get("symbol")) for row in captures]
    if external_caller_tops[0] != external_caller_tops[1]:
        refuse("contradictory-leaders", f"external caller stacks differ: {external_caller_tops}")
    external_function_tops = [(row["attribution"]["external_function_counts"][0].get("image"),
                               row["attribution"]["external_function_counts"][0].get("symbol")) for row in captures]
    if external_function_tops[0] != external_function_tops[1]:
        refuse("contradictory-leaders", f"external leaf functions differ: {external_function_tops}")
    evidence = profile.get("evidence_map", {})
    expected = requirement_map()
    if evidence.get("requirement_id") != expected["requirement_id"] or \
       evidence.get("requirement_text") != expected["requirement_text"] or \
       evidence.get("roadmap_success_criteria") != expected["roadmap_success_criteria"]:
        refuse("evidence-map-mismatch", "profile evidence map is stale or incomplete")
    if profile.get("attribution", {}).get("common_supported_path", {}).get("source") != tops[0][0]:
        refuse("attribution-mismatch", "evidence map does not name the observed common path")
    common = profile.get("attribution", {}).get("common_supported_path", {})
    if (common.get("line"), common.get("symbol"), common.get("stack")) != \
       (tops[0][1], tops[0][2], captures[0]["attribution"]["top"].get("stack")):
        refuse("attribution-mismatch", "common self path differs from observed stack")
    inclusive_common = profile.get("attribution", {}).get("dominant_inclusive_path", {})
    if (inclusive_common.get("source"), inclusive_common.get("line"), inclusive_common.get("symbol"),
            inclusive_common.get("stack")) != \
       (*inclusive_tops[0], captures[0]["attribution"]["inclusive_paths"][0].get("stack")):
        refuse("attribution-mismatch", "common inclusive path differs from observed stack")
    source_backed = profile.get("attribution", {}).get("dominant_source_backed_caller", {})
    if (source_backed.get("source"), source_backed.get("symbol")) != external_caller_tops[0] or \
       source_backed.get("sample_count_by_capture") != [
           row["attribution"]["external_callers"][0]["count"] for row in captures] or \
       source_backed.get("line_counts_by_capture") != [
           row["attribution"]["external_callers"][0]["line_counts"] for row in captures]:
        refuse("attribution-mismatch", "dominant source-backed external caller differs from raw stacks")
    external_common = profile.get("attribution", {}).get("dominant_external_leaf", {})
    if (external_common.get("image"), external_common.get("symbol")) != external_function_tops[0] or \
       external_common.get("sample_count_by_capture") != [
           row["attribution"]["external_function_counts"][0]["count"] for row in captures]:
        refuse("attribution-mismatch", "dominant external leaf differs from raw stacks")
    candidate = evidence.get("candidate_evidence", {})
    candidate_status = candidate.get("status")
    if candidate_status == "pending until task 36-01-02":
        pass
    elif candidate_status == "passed":
        candidate_path = project_file(Path(candidate.get("path", "")), limit=4_000_000)
        candidate_doc = strict_json(candidate_path, 4_000_000)
        if candidate_doc.get("status") != "passed" or \
           candidate_doc.get("profile_sha256") != sha_file(PROFILE_PATH) or \
           candidate_doc.get("receipt_sha256") != sha_file(receipt_path):
            refuse("candidate-evidence-binding-mismatch", "passed candidate evidence is not bound to this profile and receipt")
    else:
        refuse("candidate-evidence-status-invalid", f"candidate status is {candidate_status!r}")


def self_test_preflight() -> None:
    with tempfile.TemporaryDirectory(prefix="gamebloke-phase36-selftest-", dir="/private/tmp") as temp:
        area = Path(temp)
        sentinel = area / "sentinel.txt"
        sentinel.write_text("preserve-me")
        before = sha_file(sentinel)
        fake_compiler = area / "receipt-compiler"
        fake_compiler_marker = area / "receipt-compiler.invoked"
        fake_compiler.write_text("#!/bin/sh\nprintf invoked > \"$0.invoked\"\n")
        os.chmod(fake_compiler, 0o700)
        try:
            trusted_compiler_identity(str(fake_compiler))
        except GateError as exc:
            if exc.code != "wrong-build-tool":
                refuse("self-test-failed", f"untrusted compiler expected wrong-build-tool, got {exc.code}")
        else:
            refuse("self-test-failed", "receipt-derived compiler path was accepted")
        if fake_compiler_marker.exists():
            refuse("self-test-failed", "untrusted receipt compiler was executed")
        allowed_compiler, allowed_version = trusted_compiler_identity(TRUSTED_C_COMPILER_PATH)
        if allowed_compiler != TRUSTED_C_COMPILER_PATH or not allowed_version:
            refuse("self-test-failed", "independently allowed compiler identity is unavailable")
        traversal_cases = (
            (area / "../sentinel.txt", "unsafe-input-path"),
            (area / "a/../../sentinel", "unsafe-input-path"),
            (Path("/private/tmp/outside"), "unsafe-output-path"),
        )
        for bad, expected_code in traversal_cases:
            try:
                validate_output_target(bad, area)
            except GateError as exc:
                if exc.code != expected_code:
                    refuse("self-test-failed", f"output traversal expected {expected_code}, got {exc.code}")
            else:
                refuse("self-test-failed", f"production output validator accepted unsafe path {bad}")
        try:
            project_file(ROOT / "tests/gates/../AGENTS.md")
        except GateError as exc:
            if exc.code != "unsafe-input-path":
                refuse("self-test-failed", f"project traversal expected unsafe-input-path, got {exc.code}")
        else:
            refuse("self-test-failed", "production project-path validator accepted lexical traversal")
        link = area / "link"
        link.symlink_to(sentinel)
        try:
            reject_symlink_components(link, area)
        except GateError as exc:
            if exc.code != "unsafe-input-path": raise
        else:
            refuse("self-test-failed", "accepted symlink output")
        # Keep an unrelated process alive while proving owned group cleanup.
        foreign = subprocess.Popen(["/bin/sleep", "30"], start_new_session=True)
        try:
            try:
                verify_pid_command(foreign.pid, ["/deliberately/not-the-foreign-command"])
            except GateError as exc:
                if exc.code != "foreign-pid": raise
            else:
                refuse("self-test-failed", "foreign process argv was accepted")
            try:
                verify_pid_command(99999999, ["/does/not/exist"])
            except GateError as exc:
                if exc.code not in {"process-failed", "foreign-pid"}: raise
            else:
                refuse("self-test-failed", "stale process id was accepted")
            owned: subprocess.Popen[bytes] | None = None
            try:
                owned_code = "import subprocess,time; p=subprocess.Popen(['/bin/sleep','30']); time.sleep(30)"
                owned = subprocess.Popen([sys.executable, "-c", owned_code], start_new_session=True,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                time.sleep(0.05)
                _terminate_group(owned.pid, owned)
                if owned.poll() is None:
                    refuse("self-test-failed", "owned process survived group cleanup")
                if foreign.poll() is not None:
                    refuse("self-test-failed", "unrelated process was terminated")
                ps_out, _err, _s, _e = run_checked(["/bin/ps", "-ww", "-axo", "pgid=,stat="], timeout=5)
                group_members = []
                for line in ps_out.decode("utf-8", "replace").splitlines():
                    fields = line.split()
                    if len(fields) >= 2 and fields[0] == str(owned.pid) and not fields[1].startswith("Z"):
                        group_members.append(line.strip())
                if group_members:
                    refuse("self-test-failed", f"owned process group descendants survived: {group_members}")
            finally:
                if owned is not None:
                    _terminate_group(owned.pid, owned)
            if sha_file(sentinel) != before:
                refuse("self-test-failed", "unsafe-path control changed the sentinel")
        finally:
            _terminate_group(foreign.pid, foreign)
        synthetic = """Call graph:
  10 Thread_0x1000
      10 main (in phase35_rkanoid) /private/base/tests/benchmarks/phase35_rkanoid.c:1
        10 phase35_direct_run (in phase35_rkanoid) /private/base/tests/benchmarks/phase35_rkanoid.c:2
          5 gbl_machine_step (in phase35_rkanoid) /private/base/src/machine.c:100
          + 2 gbl_cpu_step (in phase35_rkanoid) /private/base/src/cpu.c:200
          3 mach_msg_trap (in libsystem_kernel.dylib)
"""
        stacks = parse_call_graph(synthetic)
        if (stacks["denominator"] != 10 or stacks["top"]["source"] != "/private/base/src/machine.c" or
                stacks["runner_up"]["source"] != "/private/base/src/cpu.c" or
                stacks["unresolved_count"] != 0 or stacks["excluded_count"] != 5 or
                stacks["top"]["count_semantics"] != "exclusive self sample count" or
                stacks["inclusive_paths"][0]["count_semantics"] !=
                "inclusive call-tree stack observations; overlaps descendants"):
            refuse("self-test-failed", "synthetic native call-graph counts were not parsed exactly")
        for glyph in ("!", "|", ":"):
            variant = synthetic.replace("          + 2 gbl_cpu_step", f"          {glyph} 2 gbl_cpu_step")
            parsed = parse_call_graph(variant)
            if (parsed["denominator"], parsed["top"]["count"], parsed["runner_up"]["count"],
                    parsed["excluded_count"]) != (10, 3, 2, 5):
                refuse("self-test-failed", f"drawing glyph {glyph!r} changed stack attribution")
        try:
            parse_call_graph(synthetic.replace("          + 2 gbl_cpu_step", "           + 2 gbl_cpu_step"))
        except GateError as exc:
            if exc.code != "ambiguous-stack-indentation":
                refuse("self-test-failed", f"odd rendered column returned {exc.code}")
        else:
            refuse("self-test-failed", "odd rendered column was accepted")
        try:
            parse_call_graph(synthetic.replace("          5 gbl_machine_step", "          11 gbl_machine_step"))
        except GateError as exc:
            if exc.code != "malformed-sample-counts":
                refuse("self-test-failed", f"child overflow returned {exc.code}")
        else:
            refuse("self-test-failed", "call-graph child count above parent was accepted")

        local_now = datetime.datetime.now().astimezone().replace(microsecond=0)
        launch_time = local_now.strftime("%Y-%m-%d %H:%M:%S.%f %z")
        process_start = local_now.strftime("%a %b %d %H:%M:%S %Y")
        sample_exe = Path("/private/tmp/gamebloke-phase36-selftest-image/phase35_rkanoid")
        sample_identity = ("Process: phase35_rkanoid [4242]\n" +
                           f"Path: {sample_exe}\n" +
                           "Identifier: phase35_rkanoid\n" +
                           "Parent Process: python3 [4241]\n" +
                           f"Launch Time: {launch_time}\n" +
                           "Code Type: ARM64\nPlatform: macOS\nCall graph:\n")
        accepted = _sample_report_identity(sample_identity, 4242, sample_exe,
                                           parent_pid=4241, start_identity=process_start,
                                           binary_sha256="a" * 64,
                                           macho_uuid="11111111-1111-1111-1111-111111111111")
        if accepted["path_identity"] != "exact-path":
            refuse("self-test-failed", "exact sampled image path did not pass")

        def identity_refuses(code: str, report: str = sample_identity, *, pid: int = 4242,
                             parent: int = 4241, start: str = process_start,
                             executable: Path = sample_exe) -> None:
            try:
                _sample_report_identity(report, pid, executable, parent_pid=parent,
                                        start_identity=start, binary_sha256="a" * 64,
                                        macho_uuid="11111111-1111-1111-1111-111111111111")
            except GateError as exc:
                if exc.code != code:
                    refuse("self-test-failed", f"sample identity expected {code}, got {exc.code}")
            else:
                refuse("self-test-failed", f"sample identity accepted mismatch {code}")
        identity_refuses("sample-pid-mismatch", pid=4243)
        identity_refuses("sample-parent-mismatch", parent=4243)
        identity_refuses("sample-start-identity-mismatch", start="Mon Jan 01 00:00:00 2001")
        identity_refuses("sample-image-mismatch", report=sample_identity.replace(str(sample_exe), "/private/tmp/other/phase35_rkanoid"))
        identity_refuses("sample-image-mismatch", report=sample_identity.replace(str(sample_exe), "/private/tmp/*/phase35_rkanoid"))
        try:
            validate_target_argv(["/expected", "--mode", "core"], "/wrong --mode core",
                                 ["/expected", "--mode", "core"])
        except GateError as exc:
            if exc.code != "profile-command-mismatch":
                refuse("self-test-failed", f"argv mismatch returned {exc.code}")
        else:
            refuse("self-test-failed", "mismatched observed argv was accepted")


def self_test_attribution(profile: dict[str, Any], receipt_path: Path,
                          receipt: dict[str, Any], capture_dir: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="gamebloke-phase36-sample-limit-",
                                     dir="/private/tmp") as temp:
        oversized = Path(temp) / "oversized.sample"
        with oversized.open("wb") as stream:
            stream.truncate(MAX_SAMPLE + 1)
        try:
            read_bounded_file(oversized, MAX_SAMPLE, label="self-test sample report")
        except GateError as exc:
            if exc.code != "input-too-large":
                refuse("self-test-failed", f"oversized sample expected input-too-large, got {exc.code}")
        else:
            refuse("self-test-failed", "oversized sampler report was read")

    with tempfile.TemporaryDirectory(prefix="gamebloke-phase36-group-timeout-",
                                     dir="/private/tmp") as temp:
        group_path = Path(temp) / "group.pid"
        terminated_path = Path(temp) / "descendant.terminated"
        descendant_code = (
            "import os,signal,sys,time\n"
            "def stop(_sig, _frame):\n"
            "    with open(sys.argv[1], 'w') as stream: stream.write('terminated')\n"
            "    raise SystemExit(0)\n"
            "signal.signal(signal.SIGTERM, stop)\n"
            "os.write(1, b'ready\\n')\n"
            "time.sleep(30)\n"
        )
        parent_code = (
            "import os,subprocess,sys; "
            "open(sys.argv[1], 'w').write(str(os.getpid())); "
            "subprocess.Popen([sys.executable, '-c', sys.argv[2], sys.argv[3]])"
        )
        group_pid: int | None = None
        try:
            try:
                run_bounded([sys.executable, "-c", parent_code, str(group_path),
                             descendant_code, str(terminated_path)],
                            timeout=1, output_limit=1024)
            except GateError as exc:
                if exc.code != "process-timeout":
                    refuse("self-test-failed", f"inherited-pipe control expected process-timeout, got {exc.code}")
            else:
                refuse("self-test-failed", "inherited-pipe descendant did not time out")
            if not group_path.is_file():
                refuse("self-test-failed", "inherited-pipe control did not start its process group")
            group_pid = int(group_path.read_text())
            if not terminated_path.is_file():
                refuse("self-test-failed", "timed-out process group left its pipe-holding descendant alive")
        finally:
            if group_pid is not None:
                _terminate_group(group_pid)

    with tempfile.TemporaryDirectory(prefix="gamebloke-phase36-output-limit-",
                                     dir="/private/tmp") as temp:
        pid_path = Path(temp) / "child.pid"
        noisy_child = (
            "import os,sys,time; "
            "open(sys.argv[1], 'w').write(str(os.getpid())); "
            "os.write(1, b'o' * 600); os.write(2, b'e' * 600); time.sleep(30)"
        )
        try:
            run_bounded([sys.executable, "-c", noisy_child, str(pid_path)],
                        timeout=5, output_limit=1024)
        except GateError as exc:
            if exc.code != "process-output-too-large":
                refuse("self-test-failed", f"bounded output expected process-output-too-large, got {exc.code}")
        else:
            refuse("self-test-failed", "bounded output control accepted excess combined output")
        if not pid_path.is_file():
            refuse("self-test-failed", "bounded output control did not start its child")
        noisy_pid = int(pid_path.read_text())
        try:
            os.kill(noisy_pid, 0)
        except ProcessLookupError:
            pass
        else:
            refuse("self-test-failed", "output-limit refusal left its process alive")

    expected = "sample profile attributes the dominant runtime cost"
    for checkbox in (" ", "x"):
        synthetic_requirements = (
            f"- [{checkbox}] **PERF-03**: sample profile attributes the dominant\n"
            "  runtime cost\n- [ ] **PERF-04**: unrelated requirement\n"
        )
        if perf03_requirement_text(synthetic_requirements) != expected:
            refuse("self-test-failed", f"PERF-03 checkbox state {checkbox!r} parsed incorrectly")

    def expect(code: str, mutate: Any) -> None:
        test = copy.deepcopy(profile)
        mutate(test)
        try:
            validate_profile_doc(test, receipt_path, receipt, capture_dir, verify_files=False)
        except GateError as exc:
            if exc.code != code:
                refuse("self-test-failed", f"expected {code}, got {exc.code}")
        else:
            refuse("self-test-failed", f"negative control did not reject {code}")
    expect("receipt-binding-mismatch", lambda x: x["receipt"].update(sha256="0" * 64))
    expect("wrong-mode", lambda x: x["workload"].update(mode="retro-audio"))
    def move_capture_outside_window(x: dict[str, Any]) -> None:
        x["captures"][0]["measured_window"].update(start_ns=10, end_ns=20)
        x["captures"][0]["sampler_window"].update(start_ns=1, end_ns=2)
    expect("capture-outside-window", move_capture_outside_window)
    def contradict_leader(x: dict[str, Any]) -> None:
        attribution = x["captures"][1]["attribution"]
        attribution["top"].update(source="src/other.c")
        attribution["top_paths"][0].update(source="src/other.c")
    expect("contradictory-leaders", contradict_leader)
    def remove_leader_symbol(x: dict[str, Any]) -> None:
        attribution = x["captures"][0]["attribution"]
        attribution["top"].update(source=None, symbol="???")
        attribution["top_paths"][0].update(source=None, symbol="???")
    expect("unresolved-symbols", remove_leader_symbol)
    expect("candidate-evidence-status-invalid", lambda x: x["evidence_map"]["candidate_evidence"].update(status="unverified"))
    row = profile["captures"][0]
    launch_path = Path(row["launch_path"])
    if not launch_path.is_absolute(): launch_path = ROOT / launch_path
    launch = strict_json(launch_path)
    image = launch["profile_executable"]
    executable = authorized_profile_binary(Path(image["path"]))
    dsym = Path(image["dsym_path"])
    report_path = Path(row["raw_report_path"])
    if not report_path.is_absolute(): report_path = ROOT / report_path
    report_text = read_bounded_file(
        report_path, MAX_SAMPLE, label="native sample report").decode("utf-8", "replace")
    identity_kwargs = {"parent_pid": launch["parent_pid"],
                       "start_identity": launch["target_identity"]["start_identity"],
                       "binary_sha256": image["sha256"],
                       "macho_uuid": image["macho_uuid"],
                       "dsym_path": dsym,
                       "verified_argv": launch["benchmark_argv"]}

    def identity_refuses(code: str, *, report: str = report_text,
                         pid: int = row["pid"], parent: int = launch["parent_pid"],
                         start: str = launch["target_identity"]["start_identity"],
                         digest: str = image["sha256"], uuid: str = image["macho_uuid"],
                         dsym_path: Path = dsym) -> None:
        try:
            _sample_report_identity(report, pid, executable, parent_pid=parent,
                                    start_identity=start, binary_sha256=digest,
                                    macho_uuid=uuid, dsym_path=dsym_path,
                                    verified_argv=launch["benchmark_argv"])
        except GateError as exc:
            if exc.code != code:
                refuse("self-test-failed", f"sample binding expected {code}, got {exc.code}")
        else:
            refuse("self-test-failed", f"sample binding accepted mismatch {code}")

    identity_refuses("sample-pid-mismatch", pid=row["pid"] + 1)
    identity_refuses("sample-parent-mismatch", parent=launch["parent_pid"] + 1)
    altered_launch = re.sub(r"(?m)^Launch Time:.*$", "Launch Time: 2001-01-01 00:00:00.000 -0500", report_text)
    identity_refuses("sample-start-identity-mismatch", report=altered_launch)
    identity_refuses("wrong-profile-binary", digest="0" * 64)
    alternate_uuid = "00000000-0000-0000-0000-000000000000"
    if alternate_uuid == image["macho_uuid"]:
        alternate_uuid = "11111111-1111-1111-1111-111111111111"
    identity_refuses("wrong-profile-binary", uuid=alternate_uuid)
    identity_refuses("debug-symbols-missing", dsym_path=Path("/private/tmp/gamebloke-phase36-missing.dSYM"))
    try:
        _sample_report_identity(re.sub(r"(?m)^Path:.*$", "Path: " + HOME_PLACEHOLDER_PATH, report_text),
                                row["pid"], executable, **identity_kwargs)
    except GateError as exc:
        refuse("self-test-failed", f"fully bound Darwin-redacted path was rejected: {exc.code}")
    try:
        validate_target_argv(launch["benchmark_argv"], "/wrong --mode core",
                             launch["benchmark_argv"])
    except GateError as exc:
        if exc.code != "profile-command-mismatch":
            refuse("self-test-failed", f"target argv mismatch returned {exc.code}")
    else:
        refuse("self-test-failed", "mismatched target argv passed its control")


def do_preflight(args: argparse.Namespace) -> None:
    src = scratch_path(Path(args.source_dir), "source snapshot")
    validate_receipt(Path(args.receipt), src)
    if args.self_test:
        self_test_preflight()
    print("phase36: preflight ok")


def do_capture(args: argparse.Namespace) -> None:
    receipt_path = project_file(Path(args.receipt))
    src = scratch_path(Path(args.source_dir), "source snapshot")
    validated, phase35 = validate_receipt(receipt_path, src)
    capture_dir = ensure_private_capture_dir(Path(args.capture_dir))
    profile_exe = scratch_path(Path(args.profile_executable), "profile executable")
    sample_tool = Path("/usr/bin/sample")
    if not sample_tool.is_file() or sample_tool.is_symlink():
        refuse("sampler-missing", str(sample_tool))
    build_doc, retained_exe = build_identity(validated, src, profile_exe)
    if PROFILE_PATH.exists() or PROFILE_PATH.is_symlink():
        refuse("stale-output", str(PROFILE_PATH))
    captures = [capture_one(validated, phase35, retained_exe, capture_dir, src, build_doc, i) for i in (1, 2)]
    profile = profile_document(receipt_path, validated, profile_exe, capture_dir,
                               captures, build_doc, retained_exe)
    validate_profile_doc(profile, receipt_path, validated, capture_dir)
    write_fresh(PROFILE_PATH, canonical(profile) + b"\n")
    print("phase36: capture ok")


def do_attribution(args: argparse.Namespace) -> None:
    receipt_path = project_file(Path(args.receipt))
    receipt = strict_json(receipt_path)
    validate_receipt(receipt_path)
    profile_path = project_file(Path(args.profile))
    profile = strict_json(profile_path)
    capture_dir = ensure_private_capture_dir(Path(args.capture_dir))
    validate_profile_doc(profile, receipt_path, receipt, capture_dir)
    if args.self_test:
        self_test_attribution(profile, receipt_path, receipt, capture_dir)
    print("phase36: attribution ok")


def evidence_file(value: Any, label: str, *, limit: int = MAX_JSON) -> Path:
    if not isinstance(value, str) or not value:
        refuse("candidate-evidence-missing", f"{label} path is absent")
    path = project_file(Path(value), limit=limit)
    evidence_root = EVIDENCE_DIR.resolve()
    if not is_inside(path, evidence_root):
        refuse("unsafe-input-path", f"{label} is outside Phase 36 evidence: {path}")
    reject_symlink_components(path, EVIDENCE_DIR)
    return path


def validate_junit_bytes(data: bytes, expected_names: list[str]) -> dict[str, Any]:
    if not data or len(data) > 1_000_000:
        refuse("junit-cardinality", "JUnit is empty or oversized")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        refuse("junit-malformed", str(exc))
    cases = list(root.iter("testcase"))
    names = [case.attrib.get("name") for case in cases]
    if names != expected_names:
        refuse("junit-selection-mismatch", f"expected {expected_names}, got {names}")
    for case in cases:
        if any(case.find(tag) is not None for tag in ("failure", "error", "skipped")):
            refuse("junit-not-one-pass", f"test {case.attrib.get('name')} failed, errored, or skipped")
    tests = root.attrib.get("tests")
    if tests not in (None, str(len(expected_names))):
        refuse("junit-count-mismatch", f"tests={tests}")
    for key in ("failures", "errors", "skipped", "disabled"):
        if root.attrib.get(key) not in (None, "0"):
            refuse("junit-not-one-pass", f"{key}={root.attrib.get(key)}")
    return {"testcases": names, "tests": len(names), "failures": 0,
            "errors": 0, "skipped": 0, "disabled": 0}


def validate_candidate_command_output_path(recorded: Any, build_dir: Path,
                                           filename: str, label: str) -> Path:
    if not isinstance(recorded, str) or not recorded:
        refuse("candidate-command-output-path-mismatch", f"{label} path is missing")
    recorded_path = Path(recorded)
    reject_lexical_parent_components(recorded_path, label)
    safe_build = scratch_path(build_dir, f"{label} build")
    expected = safe_build / filename
    if recorded_path != expected:
        refuse("candidate-command-output-path-mismatch",
               f"{label} output must be the generated file {expected}")
    safe_output = scratch_path(recorded_path, label)
    try:
        build_root = safe_build.resolve(strict=True)
        output_path = safe_output.resolve(strict=True)
    except OSError as exc:
        refuse("candidate-command-output-path-mismatch", f"{label} output is missing or unsafe: {exc}")
    if (output_path == build_root or not is_inside(output_path, build_root) or
            not output_path.is_file()):
        refuse("candidate-command-output-path-mismatch", f"{label} output is not a file inside its build directory")
    return safe_output


def validate_ctest_executable(executable: Path, build_dir: Path) -> None:
    reject_lexical_parent_components(executable, "CTest executable")
    if not executable.is_absolute():
        refuse("ctest-selection-mismatch", f"CTest executable is not absolute: {executable}")
    safe_build = scratch_path(build_dir, "CTest build directory")
    safe_executable = scratch_path(executable, "CTest executable")
    try:
        build_root = safe_build.resolve(strict=True)
        executable_path = safe_executable.resolve(strict=True)
    except OSError as exc:
        refuse("ctest-selection-mismatch", f"CTest executable/build path is missing: {exc}")
    if (executable_path == build_root or not is_inside(executable_path, build_root) or
            not executable_path.is_file() or not os.access(executable_path, os.X_OK)):
        refuse("ctest-selection-mismatch", f"focused test executable escapes build: {executable}")


def validate_ctest_selection(path: Path, expected_names: list[str], build_dir: Path,
                             *, arm: bool = False) -> None:
    doc = strict_json(path, 4_000_000)
    if not isinstance(doc, dict) or doc.get("kind") != "ctestInfo":
        refuse("ctest-selection-invalid", f"not CTest JSON: {path.name}")
    tests = doc.get("tests")
    names = [row.get("name") for row in tests] if isinstance(tests, list) else []
    if names != expected_names:
        refuse("ctest-selection-mismatch", f"expected {expected_names}, got {names}")
    for row in tests:
        command = row.get("command")
        if not isinstance(command, list) or not command:
            refuse("ctest-selection-invalid", "selected test has no command")
        props = {x.get("name"): x.get("value") for x in row.get("properties", [])
                 if isinstance(x, dict)}
        if props.get("WORKING_DIRECTORY") != str(build_dir):
            refuse("ctest-selection-mismatch", f"working directory differs for {row.get('name')}")
        if arm:
            if row.get("name") != "homebrew.rkanoid.gameplay" or \
               not any(arg == f"-DBIN={build_dir}" for arg in command):
                refuse("ctest-selection-mismatch", "ARM route command is not bound to candidate build")
        else:
            validate_ctest_executable(Path(command[0]), build_dir)


def self_test_ctest_containment() -> None:
    with tempfile.TemporaryDirectory(prefix="gamebloke-phase36-", dir="/private/tmp") as temp:
        task_root = Path(temp)
        build_dir = task_root / "build"
        outside_dir = task_root / "outside"
        build_dir.mkdir()
        outside_dir.mkdir()
        outside_executable = outside_dir / "test"
        outside_executable.write_text("#!/bin/sh\nexit 0\n")
        outside_executable.chmod(0o700)
        selection_path = task_root / "ctest-selection.json"

        def write_selection(executable: str) -> None:
            selection_path.write_text(json.dumps({
                "kind": "ctestInfo",
                "tests": [{
                    "name": "time.events.refusal",
                    "command": [executable],
                    "properties": [{"name": "WORKING_DIRECTORY", "value": str(build_dir)}],
                }],
            }))

        write_selection(str(build_dir / "../outside/test"))
        try:
            validate_ctest_selection(selection_path, ["time.events.refusal"], build_dir)
        except GateError as exc:
            if exc.code not in ("unsafe-input-path", "ctest-selection-mismatch"):
                refuse("self-test-failed", f"CTest traversal expected path refusal, got {exc.code}")
        else:
            refuse("self-test-failed", "CTest build/../outside executable was accepted")

        in_build_link = build_dir / "test"
        in_build_link.symlink_to(outside_executable)
        write_selection(str(in_build_link))
        try:
            validate_ctest_selection(selection_path, ["time.events.refusal"], build_dir)
        except GateError as exc:
            if exc.code not in ("unsafe-input-path", "ctest-selection-mismatch"):
                refuse("self-test-failed", f"CTest symlink escape expected path refusal, got {exc.code}")
        else:
            refuse("self-test-failed", "CTest symlink executable outside build was accepted")


def self_test_candidate_output_path() -> None:
    host_file = Path("/etc/hosts")
    with tempfile.TemporaryDirectory(prefix="gamebloke-phase36-", dir="/private/tmp") as temp:
        task_root = Path(temp)
        build_dir = task_root / "build"
        build_dir.mkdir()
        expected_output = build_dir / "phase36-focused-base.xml"
        expected_output.write_text("<testsuite/>")
        sha_file_impl = globals()["sha_file"]
        host_hash_attempted = False

        def track_sha_file(path: Path, limit: int = MAX_JSON) -> str:
            nonlocal host_hash_attempted
            if Path(path) == host_file:
                host_hash_attempted = True
                refuse("self-test-host-file-access", "candidate metadata reached arbitrary host file")
            return sha_file_impl(path, limit)

        original_sha_file = sha_file_impl
        globals()["sha_file"] = track_sha_file
        malicious = {
            "focused": {
                "test_names": FOCUSED_NAMES,
                "regex": FOCUSED_REGEX,
                "fixture_setup_exclusion_regex": ".*",
                "fixture_cleanup_exclusion_regex": ".*",
                "base": {"build_dir": str(build_dir), "command_output_path": str(host_file)},
            }
        }
        try:
            try:
                validate_focused_evidence(malicious)
            except GateError as exc:
                if exc.code != "candidate-command-output-path-mismatch":
                    refuse("self-test-failed", f"host output path expected rejection, got {exc.code}")
            else:
                refuse("self-test-failed", "arbitrary host command output path was accepted")
            if host_hash_attempted:
                refuse("self-test-failed", "arbitrary host file reached sha_file")
        finally:
            globals()["sha_file"] = original_sha_file

        valid_output = validate_candidate_command_output_path(
            str(expected_output), build_dir, "phase36-focused-base.xml", "self-test focused output")
        if valid_output != expected_output:
            refuse("self-test-failed", "valid focused command output path changed unexpectedly")

        traversal = str(build_dir / "../outside.xml")
        try:
            validate_candidate_command_output_path(
                traversal, build_dir, "phase36-focused-base.xml", "self-test focused output")
        except GateError as exc:
            if exc.code != "unsafe-input-path":
                refuse("self-test-failed", f"output traversal expected unsafe-input-path, got {exc.code}")
        else:
            refuse("self-test-failed", "traversal command output path was accepted")

        outside_output = task_root / "outside.xml"
        outside_output.write_text("outside")
        expected_output.unlink()
        expected_output.symlink_to(outside_output)
        try:
            validate_candidate_command_output_path(
                str(expected_output), build_dir, "phase36-focused-base.xml", "self-test focused output")
        except GateError as exc:
            if exc.code != "unsafe-input-path":
                refuse("self-test-failed", f"output symlink expected unsafe-input-path, got {exc.code}")
        else:
            refuse("self-test-failed", "symlinked command output path was accepted")


def validate_candidate_mode(candidate: dict[str, Any], receipt: dict[str, Any],
                            profile: dict[str, Any], receipt_path: Path,
                            profile_path: Path) -> None:
    if candidate.get("schema") != "gamebloke.phase36-candidate/1":
        refuse("candidate-schema-mismatch", str(candidate.get("schema")))
    if candidate.get("status") != "passed":
        refuse("candidate-status-mismatch", str(candidate.get("status")))
    if candidate.get("selected_mode") != "core" or receipt["phase36"].get("selected_mode") != "core":
        refuse("wrong-mode", "candidate must preserve the receipt-selected core route")
    if candidate.get("receipt_sha256") != sha_file(receipt_path):
        refuse("receipt-binding-mismatch", "candidate receipt digest differs")
    if candidate.get("profile_sha256") != sha_file(profile_path):
        refuse("profile-binding-mismatch", "candidate attribution digest differs")
    attribution = profile.get("attribution", {}).get("dominant_source_backed_caller", {})
    reported = candidate.get("attribution", {})
    if (reported.get("source"), reported.get("symbol")) != \
       (attribution.get("source"), attribution.get("symbol")):
        refuse("candidate-attribution-mismatch", "candidate does not target the corroborated external caller")
    if attribution.get("source") != "src/machine.c" or attribution.get("symbol") != "gbl_preview_advance_to":
        refuse("candidate-attribution-mismatch", "selected source path is not the measured caller")
    change = candidate.get("change", {})
    if change.get("path") != "src/machine.c" or change.get("symbol") != "gbl_preview_advance_to":
        refuse("candidate-scope-mismatch", "candidate source edit escaped the measured function")
    if candidate.get("throughput_comparison") != "deferred to Phase 37":
        refuse("throughput-authority-mismatch", "Phase 36 must not compare candidate throughput")


def candidate_rows(base_src: Path, candidate_src: Path,
                   receipt: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str, str]:
    phase35 = receipt["source"]
    original = phase35["effective_files"]
    verify_manifest_tree(base_src, original)
    expected_head = phase35["head"]
    for src, label in ((base_src, "base"), (candidate_src, "candidate")):
        head, _err, _start, _end = run_checked(["git", "-C", str(src), "rev-parse", "HEAD"], timeout=10)
        if head.decode().strip() != expected_head:
            refuse("source-identity-mismatch", f"{label} snapshot HEAD differs from Phase 35")
    candidate = copy.deepcopy(original)
    row = next((item for item in candidate if item.get("path") == "src/machine.c"), None)
    path = candidate_src / "src/machine.c"
    if row is None or path.is_symlink() or not path.is_file():
        refuse("source-identity-mismatch", "candidate machine source is missing or unsafe")
    st = path.stat()
    row.update({"sha256": sha_file(path), "size": st.st_size,
                "mode": stat.S_IMODE(st.st_mode)})
    differences = changed_paths(original, candidate)
    if differences != ["src/machine.c"]:
        refuse("candidate-scope-mismatch", f"candidate effective source changes {differences}")
    verify_manifest_tree(candidate_src, candidate)
    base_sha = sha_bytes(canonical(original) + b"\n")
    candidate_sha = sha_bytes(canonical(candidate) + b"\n")
    return original, candidate, base_sha, candidate_sha


def validate_candidate_source(candidate: dict[str, Any], receipt: dict[str, Any],
                              base_src: Path, candidate_src: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    original, rows, base_sha, candidate_sha = candidate_rows(base_src, candidate_src, receipt)
    source = candidate.get("source", {})
    if source.get("base_head") != receipt["source"]["head"] or \
       source.get("candidate_head") != receipt["source"]["head"]:
        refuse("source-identity-mismatch", "candidate/base commit identity differs")
    if source.get("base_manifest_sha256") != receipt["source"]["effective_manifest_sha256"] or \
       source.get("base_rows_sha256") != base_sha or \
       source.get("candidate_rows_sha256") != candidate_sha or \
       source.get("changed_paths") != ["src/machine.c"]:
        refuse("source-fingerprint-mismatch", "candidate source fingerprint or changed path differs")
    changed_row = next(item for item in rows if item["path"] == "src/machine.c")
    if source.get("candidate_changed_row") != changed_row:
        refuse("source-fingerprint-mismatch", "candidate changed file row differs")
    return original, rows


def validate_patch_binding(candidate: dict[str, Any], patch_path: Path,
                           patch_bytes: bytes) -> None:
    patch = candidate.get("patch", {})
    recorded = evidence_file(patch.get("path"), "candidate patch", limit=2_000_000)
    if Path(os.path.abspath(patch_path)) != recorded:
        refuse("patch-binding-mismatch", "--patch differs from candidate document path")
    if sha_bytes(patch_bytes) != patch.get("sha256") or sha_file(recorded, 2_000_000) != patch.get("sha256"):
        refuse("patch-digest-mismatch", "candidate patch digest differs")
    headers = [line for line in patch_bytes.decode("utf-8", "strict").splitlines()
               if line.startswith(("--- ", "+++ "))]
    if headers != ["--- a/src/machine.c", "+++ b/src/machine.c"]:
        refuse("patch-scope-mismatch", f"candidate patch targets {headers}")


def copy_manifest_tree(source: Path, destination: Path,
                       rows: list[dict[str, Any]]) -> None:
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    for row in rows:
        rel = PurePosixPath(row["path"])
        src = source.joinpath(*rel.parts)
        dest = destination.joinpath(*rel.parts)
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if row["kind"] == "symlink":
            os.symlink(os.readlink(src), dest)
        else:
            shutil.copy2(src, dest, follow_symlinks=False)


def verify_patch_reconstruction(base_src: Path, base_rows: list[dict[str, Any]],
                                candidate_rows_doc: list[dict[str, Any]],
                                patch_bytes: bytes) -> None:
    task_root = base_src.parent
    scratch_path(task_root, "patch reconstruction root")
    with tempfile.TemporaryDirectory(prefix="patch-", dir=task_root) as temp_name:
        area = Path(temp_name)
        tree = area / "source"
        copy_manifest_tree(base_src, tree, base_rows)
        verify_manifest_tree(tree, base_rows)
        patch_file = area / "candidate.patch"
        patch_file.write_bytes(patch_bytes)
        out, _err, _start, _end = run_checked(
            ["/usr/bin/patch", "-p1", "--batch", "--forward", "-i", str(patch_file)],
            timeout=15, cwd=tree)
        verify_manifest_tree(tree, candidate_rows_doc)
        out, _err, _start, _end = run_checked(
            ["/usr/bin/patch", "-p1", "--batch", "-R", "-i", str(patch_file)],
            timeout=15, cwd=tree)
        verify_manifest_tree(tree, base_rows)


def candidate_projection(record: dict[str, Any], phase35: Any,
                         scenario: str) -> dict[str, Any]:
    phase35.guest_work_or_refusal(record, mode="core", scenario=scenario, timed=False)
    work = phase35.get_work(record)
    fields = ("end_cycles", "end_epoch", "end_instructions", "end_keyinput",
              "end_pressed_mask", "keyinput", "mask", "measured_frames",
              "start_cycles", "start_epoch", "start_instructions", "start_keyinput",
              "start_pressed_mask", "warmup_frames")
    guest = {key: work[key] for key in fields}
    guest["reason"] = record.get("reason")
    guest["termination"] = record.get("termination")
    return {"guest": guest,
            "output": {"video": phase35.valid_video(record),
                       "audio": record.get("audio"),
                       "callbacks": record.get("callbacks")},
            "reason": record.get("reason"),
            "termination": record.get("termination")}


def validate_candidate_replays(replay_doc: dict[str, Any], receipt: dict[str, Any],
                               phase35: Any, receipt_path: Path,
                               expected_executable: Path,
                               expected_binary_sha256: str) -> None:
    if replay_doc.get("schema") != "gamebloke.phase36-candidate-replays/1" or \
       replay_doc.get("receipt_sha256") != sha_file(receipt_path) or \
       replay_doc.get("fixture_sha256") != receipt["fixture"]["image"]["sha256"] or \
       replay_doc.get("mode") != "core" or replay_doc.get("throughput_used") is not False:
        refuse("replay-binding-mismatch", "candidate replay header differs from the selected receipt")
    rows = replay_doc.get("replays")
    expected_scenarios = ["neutral", "neutral", "right", "no-right"]
    if not isinstance(rows, list) or [row.get("scenario") for row in rows] != expected_scenarios:
        refuse("replay-selection-mismatch", "exact neutral/repeat and untimed input rows are required")
    refs: dict[str, dict[str, Any]] = {}
    for bucket in (receipt.get("neutral_replays", []), receipt.get("correctness", [])):
        for row in bucket:
            record = row.get("record")
            if isinstance(record, dict) and row.get("mode") == "core":
                refs[record.get("id")] = row
    projections: list[dict[str, Any]] = []
    input_traces: dict[str, list[tuple[int, int]]] = {}
    for row in rows:
        scenario = row["scenario"]
        path = evidence_file(row.get("record_path"), f"{scenario} raw replay", limit=8_000_000)
        if sha_file(path, 8_000_000) != row.get("record_sha256"):
            refuse("replay-digest-mismatch", f"{scenario} raw replay digest differs")
        run_doc = strict_json(path, 8_000_000)
        if not isinstance(run_doc, dict) or run_doc.get("exit_status") != 0:
            refuse("replay-binding-mismatch", f"{scenario} command did not pass")
        argv = run_doc.get("argv")
        rom = receipt.get("fixture", {}).get("evidence", {}).get("path") or \
              receipt.get("fixture", {}).get("image", {}).get("path") or \
              str(ROOT / "private/phase35-matched-release-baseline/evidence/fixture/rkanoid-fast-smoke.bin")
        expected_argv = [str(expected_executable), "--rom", str(rom), "--mode", "core",
                         "--scenario", scenario, "--untimed"]
        if argv != expected_argv or sha_file(expected_executable, 128_000_000) != expected_binary_sha256:
            refuse("replay-command-mismatch", f"{scenario} command is not bound to the candidate executable/fixture")
        record = run_doc.get("record")
        if not isinstance(record, dict) or record.get("fixture_sha256") != receipt["fixture"]["image"]["sha256"] or \
           record.get("mode") != "core" or record.get("scenario") != scenario:
            refuse("replay-binding-mismatch", f"{scenario} raw guest record is outside the admitted route")
        projected = candidate_projection(record, phase35, scenario)
        if projected != row.get("candidate_projection"):
            refuse("guest-output-mismatch", f"{scenario} candidate projection differs from its raw record")
        matched_id = row.get("matched_phase35_id")
        reference = refs.get(matched_id)
        if not reference or reference.get("scenario") != scenario or reference.get("exit_status") != 0:
            refuse("replay-binding-mismatch", f"{scenario} row does not name a passing Phase 35 record")
        ref_record = reference["record"]
        try:
            phase35.guest_work_or_refusal(ref_record, mode="core", scenario=scenario, timed=False)
            phase35.valid_video(ref_record)
        except Exception as exc:
            refuse("replay-binding-mismatch", f"Phase 35 {scenario} reference is invalid: {exc}")
        ref_projection = candidate_projection(ref_record, phase35, scenario)
        if row.get("matched_phase35_projection") != ref_projection or projected != ref_projection:
            refuse("replay-output-mismatch", f"candidate {scenario} does not match its exact Phase 35 control")
        projections.append(projected)
        work = phase35.get_work(record)
        input_traces[scenario] = [(item["operation"], item["pressed_mask"])
                                  for item in phase35.get_input_rows(work)]
    if projections[0] != projections[1] or replay_doc.get("same_input_repeat_equal") is not True:
        refuse("replay-repeat-mismatch", "fresh same-input neutral replays do not match")
    if input_traces["right"] == input_traces["no-right"] or \
       replay_doc.get("right_no_right_input_distinct") is not True:
        refuse("changed-input-evidence-missing", "RIGHT and no-RIGHT guest inputs are not distinct")
    if replay_doc.get("right_no_right_checkpoint_frame_equal_to_receipt") is not True:
        refuse("replay-output-mismatch", "untimed input-control frame hashes must match their receipt rows")
    expected_distinction = "covered by admitted timed homebrew.rkanoid.gameplay route; untimed 16-operation correctness records intentionally share the Phase 35 frame hash"
    if replay_doc.get("changed_frame_distinction") != expected_distinction:
        refuse("changed-input-evidence-missing", "timed gameplay route must remain the changed-frame witness")


def validate_candidate_build(candidate: dict[str, Any], receipt: dict[str, Any],
                             candidate_src: Path) -> None:
    build = candidate.get("build", {})
    identity_path = evidence_file(build.get("identity_path"), "candidate build identity", limit=2_000_000)
    if sha_file(identity_path, 2_000_000) != build.get("identity_sha256"):
        refuse("wrong-build-identity", "candidate build identity digest differs")
    identity = strict_json(identity_path, 2_000_000)
    if (identity.get("schema") != "gamebloke.phase36-candidate-build/1" or
            identity.get("receipt_sha256") != sha_file(RECEIPT_DEFAULT) or
            identity.get("phase35_commands_sha256") != receipt["build"]["effective_target_commands_sha256"] or
            identity.get("normalized_commands_match_receipt") is not True or
            identity.get("command_count") != 13 or
            identity.get("build_command_argv") != ["cmake", "--build",
                "<candidate-source>/build/phase35-release", "--target", "phase35_rkanoid", "gamebloke-run"]):
        refuse("wrong-build-identity", "candidate Release recipe differs from the receipt")
    executable = scratch_path(Path(build.get("candidate_executable", "")), "candidate executable")
    if not is_inside(executable, candidate_src) or executable.name != "phase35_rkanoid":
        refuse("unsafe-input-path", "candidate executable is outside candidate source snapshot")
    digest = sha_file(executable, 128_000_000)
    if digest != build.get("binary_sha256") or digest != identity.get("binary_sha256"):
        refuse("wrong-build-identity", "candidate Release executable digest differs")
    replay_executable = scratch_path(Path(build.get("replay_executable", "")),
                                     "candidate replay executable")
    if not replay_executable.is_file() or sha_file(replay_executable, 128_000_000) != digest:
        refuse("wrong-build-identity", "candidate replay executable differs from the source-bound Release build")


FOCUSED_NAMES = ["time.events.refusal", "dma.sound_refusal", "determinism.phase10"]
FOCUSED_REGEX = "^(time\\.events\\.refusal|dma\\.sound_refusal|determinism\\.phase10)$"


def validate_focused_evidence(candidate: dict[str, Any]) -> None:
    focused = candidate.get("focused", {})
    if focused.get("test_names") != FOCUSED_NAMES or focused.get("regex") != FOCUSED_REGEX or \
       focused.get("fixture_setup_exclusion_regex") != ".*" or \
       focused.get("fixture_cleanup_exclusion_regex") != ".*":
        refuse("focused-selection-mismatch", "focused refusal/determinism selection differs")
    for variant in ("base", "candidate"):
        entry = focused.get(variant, {})
        build_dir = scratch_path(Path(entry.get("build_dir", "")), f"{variant} focused build")
        command_output = validate_candidate_command_output_path(
            entry.get("command_output_path"), build_dir,
            f"phase36-focused-{variant}.xml", f"{variant} focused CTest output")
        junit = evidence_file(entry.get("junit_path"), f"{variant} focused JUnit", limit=1_000_000)
        selection = evidence_file(entry.get("selection_path"), f"{variant} focused selection", limit=4_000_000)
        if sha_file(junit, 1_000_000) != entry.get("junit_sha256") or \
           sha_file(selection, 4_000_000) != entry.get("selection_sha256"):
            refuse("focused-evidence-digest-mismatch", f"{variant} focused evidence digest differs")
        result = validate_junit_bytes(junit.read_bytes(), FOCUSED_NAMES)
        validate_ctest_selection(selection, FOCUSED_NAMES, build_dir)
        command = ["ctest", "--test-dir", str(build_dir), "-R", FOCUSED_REGEX,
                   "--output-failure", "--no-tests=error", "--output-junit",
                   str(command_output)]
        selection_command = ["ctest", "--test-dir", str(build_dir), "--show-only=json-v1",
                             "-R", FOCUSED_REGEX, "-FS", ".*", "-FC", ".*"]
        if entry.get("command_argv") != command or \
           entry.get("selection_command_argv") != selection_command or \
           sha_file(command_output, 1_000_000) != entry.get("junit_sha256"):
            refuse("focused-command-mismatch", f"{variant} focused CTest command/output differs")
        if result["tests"] != len(FOCUSED_NAMES):
            refuse("junit-not-one-pass", f"{variant} focused run did not pass all three checks")


def route_hashes_from_log(log: str) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for scenario in ("right", "right-repeat", "no-right"):
        pattern = re.compile(
            rf"(?m)^-- homebrew-rkanoid: scenario={re.escape(scenario)} semantic=absent "
            rf"frame=valid emitted=true byte_length=76800 sha256=([0-9a-f]{{64}}) "
            rf"reported_sha256=([0-9a-f]{{64}}) epoch=21 sample_cycle=5898816 completion_cycle=6095936$")
        match = pattern.search(log)
        if not match or match.group(1) != match.group(2):
            refuse("arm-route-evidence-mismatch", f"{scenario} timed route frame is absent or invalid")
        hashes[scenario] = match.group(1)
    return hashes


def validate_candidate_arm(candidate: dict[str, Any], receipt: dict[str, Any],
                           candidate_src: Path, phase35: Any,
                           receipt_path: Path) -> None:
    arm = candidate.get("arm", {})
    junit = evidence_file(arm.get("junit_path"), "candidate ARM JUnit", limit=1_000_000)
    collection_path = evidence_file(arm.get("collection_path"), "candidate ARM collection", limit=32_000_000)
    log_path = evidence_file(arm.get("ctest_log_path"), "candidate ARM CTest log", limit=4_000_000)
    selection = evidence_file(arm.get("selection_path"), "candidate ARM selection", limit=4_000_000)
    for path, field in ((junit, "junit_sha256"), (collection_path, "collection_sha256"),
                        (log_path, "ctest_log_sha256"), (selection, "selection_sha256")):
        if sha_file(path) != arm.get(field):
            refuse("arm-evidence-digest-mismatch", f"candidate ARM {field} differs")
    summary = phase35.parse_junit(junit)
    if summary != {"testcase": "homebrew.rkanoid.gameplay", "tests": 1,
                   "failures": 0, "errors": 0, "skipped": 0}:
        refuse("arm-junit-invalid", "candidate ARM must have exactly one passing fixture row")
    collection = strict_json(collection_path, 32_000_000)
    try:
        phase35.check_collection(collection, require_matrix=False)
    except Exception as exc:
        refuse(getattr(exc, "code", "arm-collection-invalid"), str(exc))
    if collection.get("build_directory") != str(candidate_src / "build/phase35-release") or \
       collection.get("fixture", {}).get("sha256") != receipt["fixture"]["image"]["sha256"]:
        refuse("arm-collection-invalid", "ARM collection is not from the receipt-bound candidate build/fixture")
    controls = collection.get("controls", [])
    if len(controls) != 1 or controls[0].get("name") != "short-work" or \
       controls[0].get("status") != "expected-refusal" or \
       controls[0].get("refusal") != "invalid-guest-work":
        refuse("arm-short-work-control-invalid", "candidate short-work refusal is absent")
    short_work = phase35.guest_work_or_refusal(controls[0]["record"], mode="core",
                                               scenario="short-work", timed=True, allow_short=True)
    if short_work.get("frames") != 1:
        refuse("arm-short-work-control-invalid", f"short-work produced {short_work.get('frames')} frames")
    build_dir = candidate_src / "build/phase35-release"
    validate_ctest_selection(selection, ["homebrew.rkanoid.gameplay"], build_dir, arm=True)
    command_output = validate_candidate_command_output_path(
        arm.get("command_output_path"), build_dir, "phase36-rkanoid.xml",
        "candidate ARM CTest output")
    command = arm.get("command_argv")
    expected_command = ["ctest", "--test-dir", str(build_dir), "-R", "^homebrew\\.rkanoid\\.gameplay$",
                        "--output-failure", "--no-tests=error", "--output-junit",
                        str(build_dir / "phase36-rkanoid.xml")]
    expected_selection_command = ["ctest", "--test-dir", str(build_dir), "--show-only=json-v1",
                                  "-R", "^homebrew\\.rkanoid\\.gameplay$",
                                  "-FS", ".*", "-FC", ".*"]
    if command != expected_command or \
       arm.get("selection_command_argv") != expected_selection_command or \
       sha_file(command_output, 1_000_000) != arm.get("junit_sha256"):
        refuse("arm-command-mismatch", "recorded CTest command does not match the passing JUnit")
    log = log_path.read_text(encoding="utf-8", errors="replace")
    if "-- homebrew-rkanoid: replay_equal=true" not in log or \
       "-- homebrew-rkanoid: changed_input_differs=true" not in log or \
       "-- homebrew-rkanoid: phase35_samples=1" not in log or \
       "-- phase35: arm characterization ok mode=core scenario=neutral positive=passed short-work=invalid-guest-work" not in log or \
       "-- homebrew-rkanoid: route_passes=1 stage=complete ceiling=patched-input-to-video-replay checks_not_run=" not in log:
        refuse("arm-route-evidence-mismatch", "CTest log lacks replay, input, refusal, or route pass markers")
    hashes = route_hashes_from_log(log)
    events = {}
    for scenario in ("right", "no-right"):
        match = re.search(rf"(?m)^-- homebrew-rkanoid: scenario={re.escape(scenario)} input_events=([^\n]+)$", log)
        if not match:
            refuse("arm-route-evidence-mismatch", f"{scenario} input trace is missing")
        events[scenario] = match.group(1)
    if "4000000/16" not in events["right"] or "4000000/16" in events["no-right"]:
        refuse("arm-route-evidence-mismatch", "timed admitted route input traces do not isolate RIGHT")
    recorded_route = arm.get("changed_input_route", {})
    if (recorded_route.get("source") != "passing homebrew.rkanoid.gameplay CTest output" or
            recorded_route.get("right_frame_sha256") != hashes["right"] or
            recorded_route.get("right_repeat_frame_sha256") != hashes["right-repeat"] or
            recorded_route.get("no_right_frame_sha256") != hashes["no-right"] or
            hashes["right"] != hashes["right-repeat"] or hashes["right"] == hashes["no-right"] or
            recorded_route.get("same_input_repeats_equal") is not True or
            recorded_route.get("changed_input_frames_differ") is not True):
        refuse("arm-route-evidence-mismatch", "right/repeat/no-right frame distinction is not supported")
    if arm.get("candidate_executable_sha256") != candidate.get("build", {}).get("binary_sha256") or \
       arm.get("fixture_sha256") != receipt["fixture"]["image"]["sha256"] or \
       arm.get("receipt_sha256") != sha_file(receipt_path):
        refuse("arm-identity-mismatch", "ARM results do not bind to candidate executable/receipt")
    if arm.get("throughput_comparison") != "deferred to Phase 37":
        refuse("throughput-authority-mismatch", "candidate ARM evidence contains a throughput comparison")


def validate_candidate_doc(candidate: dict[str, Any], receipt_path: Path,
                           profile_path: Path, receipt: dict[str, Any],
                           profile: dict[str, Any], base_src: Path,
                           candidate_src: Path, patch_path: Path) -> None:
    validate_candidate_mode(candidate, receipt, profile, receipt_path, profile_path)
    validate_profile_doc(profile, receipt_path, receipt, ensure_private_capture_dir(
        EVIDENCE_DIR / "captures-bound"))
    base_rows, candidate_manifest_rows = validate_candidate_source(
        candidate, receipt, base_src, candidate_src)
    patch_path = project_file(patch_path, limit=2_000_000)
    patch_bytes = patch_path.read_bytes()
    validate_patch_binding(candidate, patch_path, patch_bytes)
    verify_patch_reconstruction(base_src, base_rows, candidate_manifest_rows, patch_bytes)
    validate_candidate_build(candidate, receipt, candidate_src)

    replay_entry = candidate.get("replay_evidence", {})
    replay_path = evidence_file(replay_entry.get("path"), "candidate replay summary", limit=8_000_000)
    if sha_file(replay_path, 8_000_000) != replay_entry.get("sha256"):
        refuse("replay-digest-mismatch", "candidate replay summary digest differs")
    replay_doc = strict_json(replay_path, 8_000_000)
    phase35 = load_phase35()
    replay_executable = scratch_path(Path(candidate.get("build", {}).get("replay_executable", "")),
                                     "candidate replay executable")
    validate_candidate_replays(replay_doc, receipt, phase35, receipt_path,
                               replay_executable, candidate.get("build", {}).get("binary_sha256", ""))
    validate_focused_evidence(candidate)
    validate_candidate_arm(candidate, receipt, candidate_src, phase35, receipt_path)


def self_test_candidate(candidate: dict[str, Any], receipt_path: Path,
                        profile_path: Path, receipt: dict[str, Any],
                        profile: dict[str, Any], base_src: Path,
                        candidate_src: Path, patch_path: Path) -> None:
    def expect(code: str, action: Any) -> None:
        try:
            action()
        except GateError as exc:
            if exc.code != code:
                refuse("self-test-failed", f"expected {code}, got {exc.code}")
        else:
            refuse("self-test-failed", f"negative control accepted {code}")

    wrong_mode = copy.deepcopy(candidate)
    wrong_mode["selected_mode"] = "retro-video-hash"
    expect("wrong-mode", lambda: validate_candidate_mode(
        wrong_mode, receipt, profile, receipt_path, profile_path))

    patch_bytes = patch_path.read_bytes()
    expect("patch-digest-mismatch", lambda: validate_patch_binding(
        candidate, patch_path, patch_bytes + b"\n# changed patch control\n"))

    stale = copy.deepcopy(candidate)
    stale["source"]["candidate_rows_sha256"] = "0" * 64
    expect("source-fingerprint-mismatch", lambda: validate_candidate_source(
        stale, receipt, base_src, candidate_src))

    replay_entry = candidate["replay_evidence"]
    replay_path = evidence_file(replay_entry["path"], "candidate replay summary", limit=8_000_000)
    replay_doc = strict_json(replay_path, 8_000_000)
    tampered_replay = copy.deepcopy(replay_doc)
    tampered_replay["replays"][0]["candidate_projection"]["output"]["video"]["sha256"] = "0" * 64
    phase35 = load_phase35()
    replay_executable = scratch_path(Path(candidate.get("build", {}).get("replay_executable", "")),
                                     "candidate replay executable")
    expect("guest-output-mismatch", lambda: validate_candidate_replays(
        tampered_replay, receipt, phase35, receipt_path, replay_executable,
        candidate.get("build", {}).get("binary_sha256", "")))

    def synthetic_junit(names: list[str], *, skipped: bool = False) -> bytes:
        rows = []
        for index, name in enumerate(names):
            child = "<skipped/>" if skipped and index == 1 else ""
            rows.append(f'<testcase name="{name}" classname="{name}">{child}</testcase>')
        return (f'<testsuite tests="{len(names)}" failures="0" errors="0" skipped="{int(skipped)}" '
                f'disabled="0">{"".join(rows)}</testsuite>').encode()

    expect("junit-not-one-pass", lambda: validate_junit_bytes(
        synthetic_junit(FOCUSED_NAMES, skipped=True), FOCUSED_NAMES))
    expect("junit-selection-mismatch", lambda: validate_junit_bytes(
        b'<testsuite tests="0" failures="0" errors="0" skipped="0"/>', FOCUSED_NAMES))
    wrong_selection = FOCUSED_NAMES[:-1] + ["phase.not_selected"]
    expect("junit-selection-mismatch", lambda: validate_junit_bytes(
        synthetic_junit(wrong_selection), FOCUSED_NAMES))
    self_test_ctest_containment()
    self_test_candidate_output_path()


def do_candidate(args: argparse.Namespace) -> None:
    receipt_path = project_file(Path(args.receipt))
    profile_path = project_file(Path(args.profile))
    candidate_path = project_file(Path(args.candidate), limit=4_000_000)
    base_src = scratch_path(Path(args.source_dir), "base source snapshot")
    candidate_src = scratch_path(Path(args.candidate_src), "candidate source snapshot")
    patch_path = project_file(Path(args.patch), limit=2_000_000)
    receipt, _ = validate_receipt(receipt_path, base_src)
    profile = strict_json(profile_path)
    candidate = strict_json(candidate_path, 4_000_000)
    validate_candidate_doc(candidate, receipt_path, profile_path, receipt, profile,
                           base_src, candidate_src, patch_path)
    if args.self_test:
        self_test_candidate(candidate, receipt_path, profile_path, receipt, profile,
                            base_src, candidate_src, patch_path)
    print("phase36: candidate ok")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    pre = sub.add_parser("preflight")
    pre.add_argument("--receipt", required=True)
    pre.add_argument("--source-dir", required=True)
    pre.add_argument("--self-test", action="store_true")
    pre.set_defaults(func=do_preflight)
    capture = sub.add_parser("capture")
    capture.add_argument("--receipt", required=True)
    capture.add_argument("--source-dir", required=True)
    capture.add_argument("--profile-executable", required=True)
    capture.add_argument("--capture-dir", required=True)
    capture.set_defaults(func=do_capture)
    attribution = sub.add_parser("attribution")
    attribution.add_argument("--receipt", required=True)
    attribution.add_argument("--profile", required=True)
    attribution.add_argument("--capture-dir", required=True)
    attribution.add_argument("--self-test", action="store_true")
    attribution.set_defaults(func=do_attribution)
    candidate = sub.add_parser("candidate")
    candidate.add_argument("--receipt", required=True)
    candidate.add_argument("--profile", required=True)
    candidate.add_argument("--candidate", required=True)
    candidate.add_argument("--source-dir", required=True)
    candidate.add_argument("--candidate-src", required=True)
    candidate.add_argument("--patch", required=True)
    candidate.add_argument("--self-test", action="store_true")
    candidate.set_defaults(func=do_candidate)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        args.func(args)
    except GateError as exc:
        print(f"phase36: refused {exc.code}: {exc.detail}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"phase36: refused io-error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
