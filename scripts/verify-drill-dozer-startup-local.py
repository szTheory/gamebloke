#!/usr/bin/env python3
"""Fail-closed admission for a local Drill Dozer route.

Preflight and the gated command never start an emulator. The gated command
validates attempt and host evidence before it can reach the blocking-human
launch decision. All request, authority, and report files must live under the
ignored ``private/owner-roms`` tree; stdout contains only privacy-safe status
codes.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import secrets
import signal
import stat
import struct
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any, Callable


REQUEST_SCHEMA = "gamebloke.drill-dozer-request/1"
CONTENT_SCHEMA = "gamebloke.drill-dozer-content-permission/1"
RIGHTS_SCHEMA = "gamebloke.drill-dozer-rights-use/1"
HOST_SCHEMA = "gamebloke.drill-dozer-host-grant/1"
REPORT_SCHEMA = "gamebloke.drill-dozer-startup-report/1"
MAX_METADATA_BYTES = 1024 * 1024
MAX_RUNNER_JSON_BYTES = 4 * 1024 * 1024
MAX_RUNNER_CYCLES = 50_000_000
MAX_HOST_FRAMES = 180
MAX_WATCHDOG_SECONDS = 30
AUTHORITY_FILES = {
    "content_permission": "content-permission.json",
    "rights_use": "rights-use.json",
    "host_grant": "host-grant.json",
}
OBSERVATION_NAMES = (
    "loader_admission",
    "guest_progress",
    "complete_frame",
    "libretro_callback",
    "retroarch_presentation",
    "input_response",
)
ATTEMPT_RE = re.compile(r"[a-z0-9][a-z0-9-]{7,63}\Z")
SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_HOST_SUPPORT_SPEC = importlib.util.spec_from_file_location(
    "drill_dozer_retroarch", Path(__file__).with_name("drill_dozer_retroarch.py")
)
if _HOST_SUPPORT_SPEC is None or _HOST_SUPPORT_SPEC.loader is None:
    raise RuntimeError("drill-dozer host support module is unavailable")
_HOST_SUPPORT = importlib.util.module_from_spec(_HOST_SUPPORT_SPEC)
sys.modules[_HOST_SUPPORT_SPEC.name] = _HOST_SUPPORT
_HOST_SUPPORT_SPEC.loader.exec_module(_HOST_SUPPORT)
PUBLIC_REASONS = {
    "request-invalid": "request-invalid",
    "content-permission-missing": "content-permission-missing",
    "rights-record-missing": "rights-record-missing",
    "host-grant-missing": "host-grant-missing",
    "authority-invalid": "authority-invalid",
    "content-scope-mismatch": "content-scope-mismatch",
    "rights-scope-mismatch": "rights-scope-mismatch",
    "host-scope-mismatch": "host-scope-mismatch",
    "save-access-prohibited": "save-access-prohibited",
    "candidate-path-invalid": "candidate-path-invalid",
    "candidate-metadata-invalid": "candidate-metadata-invalid",
    "metadata-only-ready": "metadata-only-ready",
    "private-storage-invalid": "private-storage-invalid",
    "report-invalid": "report-invalid",
    "runner-fixture-missing": "runner-fixture-missing",
    "runner-build-invalid": "runner-build-invalid",
    "runner-result-invalid": "runner-result-invalid",
    "runner-native-json-invalid": "runner-native-json-invalid",
    "runner-native-content-mismatch": "runner-native-content-mismatch",
    "runner-native-input-mismatch": "runner-native-input-mismatch",
    "runner-native-video-mismatch": "runner-native-video-mismatch",
    "runner-native-budget-mismatch": "runner-native-budget-mismatch",
    "runner-receipt-invalid": "runner-receipt-invalid",
    "attempt-authority-missing": "attempt-authority-missing",
    "host-report-missing": "host-report-missing",
    "host-report-invalid": "host-report-invalid",
    "host-identity-mismatch": "host-identity-mismatch",
    "host-config-mismatch": "host-config-mismatch",
    "effective-config-unobserved": "effective-config-unobserved",
    "sandbox-apply-denied": "sandbox-apply-denied",
    "sandbox-exec-unavailable": "sandbox-exec-unavailable",
    "sandbox-policy-unbound": "sandbox-policy-unbound",
    "sandbox-readiness-unproven": "sandbox-readiness-unproven",
    "sandbox-negative-control-failed": "sandbox-negative-control-failed",
    "sandbox-platform-unsupported": "sandbox-platform-unsupported",
    "save-denial-unproven": "save-denial-unproven",
    "synthetic-host-evidence": "synthetic-host-evidence",
    "callback-not-host-observation": "callback-not-host-observation",
    "blocking-human-run-decision-required": "blocking-human-run-decision-required",
    "host-observation-invalid": "host-observation-invalid",
    "host-observation-source-missing": "host-observation-source-missing",
    "video-driver-unobserved": "video-driver-unobserved",
    "host-video-driver-mismatch": "host-video-driver-mismatch",
    "host-input-mapping-mismatch": "host-input-mapping-mismatch",
}
GENERATED_RUNNER_FIXTURES = {
    "owned-arm-pass": "owned-arm-pass.gba",
    "owned-arm-loop": "owned-arm-loop.gba",
}
GENERATED_RUNNER_CYCLES = 500_000
GENERATED_RUNNER_WATCHDOG_SECONDS = 10
GENERATED_INPUT_SCRIPT = b"0 0\n"


class RouteError(Exception):
    """A safe refusal code; exception text never contains user paths."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _strict_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise RouteError("request-invalid")
        result[key] = value
    return result


def _json_bytes(data: bytes) -> Any:
    if data.startswith(b"\xef\xbb\xbf"):
        raise RouteError("request-invalid")
    try:
        decoded = data.decode("utf-8", errors="strict")
        return json.loads(decoded, object_pairs_hook=_strict_object)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise RouteError("request-invalid") from exc


def _read_json_bytes(data: bytes) -> dict[str, Any]:
    try:
        value = _json_bytes(data)
    except RouteError:
        raise
    if not isinstance(value, dict):
        raise RouteError("request-invalid")
    return value


def _object(value: Any, expected_keys: set[str], code: str = "request-invalid") -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != expected_keys:
        raise RouteError(code)
    return value


def _sha256_text(value: Any) -> bool:
    return isinstance(value, str) and SHA256_RE.fullmatch(value) is not None


def _int(value: Any, minimum: int, maximum: int) -> bool:
    return type(value) is int and minimum <= value <= maximum


def _canonical_digest(value: Any) -> str:
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    return hashlib.sha256(encoded).hexdigest()


def _parse_request(value: Any) -> dict[str, Any]:
    request = _object(value, {
        "schema", "attempt_id", "phase", "content", "host", "profile",
        "bounds", "input", "save_policy",
    })
    if request["schema"] != REQUEST_SCHEMA or request["phase"] != 28:
        raise RouteError("request-invalid")
    attempt_id = request["attempt_id"]
    if not isinstance(attempt_id, str) or ATTEMPT_RE.fullmatch(attempt_id) is None:
        raise RouteError("request-invalid")

    content = _object(request["content"], {"title", "candidate_path", "sha256", "byte_count"})
    if (content["title"] != "Drill Dozer" or not isinstance(content["candidate_path"], str)
            or not _sha256_text(content["sha256"]) or not _int(content["byte_count"], 1, 32 * 1024 * 1024)):
        raise RouteError("request-invalid")

    host = _object(request["host"], {
        "os", "architecture", "app_id", "app_version", "executable_sha256",
        "core_id", "core_sha256", "info_sha256", "config_sha256",
        "video_driver", "input_mapping",
    })
    for key in ("os", "architecture", "app_id", "app_version", "core_id",
                "video_driver", "input_mapping"):
        if not isinstance(host[key], str) or not host[key] or len(host[key]) > 160:
            raise RouteError("request-invalid")
    for key in ("executable_sha256", "core_sha256", "info_sha256", "config_sha256"):
        if not _sha256_text(host[key]):
            raise RouteError("request-invalid")

    profile = _object(request["profile"], {"id", "version", "boot", "bios", "cart"})
    if profile != {"id": "agb", "version": 16, "boot": "direct-start", "bios": "none", "cart": "rom-only"}:
        raise RouteError("request-invalid")

    bounds = _object(request["bounds"], {"runner_cycles", "host_frames", "watchdog_seconds"})
    if (not _int(bounds["runner_cycles"], 1, MAX_RUNNER_CYCLES)
            or not _int(bounds["host_frames"], 1, MAX_HOST_FRAMES)
            or not _int(bounds["watchdog_seconds"], 1, MAX_WATCHDOG_SECONDS)):
        raise RouteError("request-invalid")

    input_value = _object(request["input"], {"events", "sha256"})
    events = input_value["events"]
    if not isinstance(events, list) or len(events) > 256 or not _sha256_text(input_value["sha256"]):
        raise RouteError("request-invalid")
    prior_frame = -1
    for event in events:
        if not isinstance(event, list) or len(event) != 2:
            raise RouteError("request-invalid")
        frame, mask = event
        if not _int(frame, 0, bounds["host_frames"]) or frame <= prior_frame or not _int(mask, 0, 0x3FF):
            raise RouteError("request-invalid")
        prior_frame = frame
    if _canonical_digest(events) != input_value["sha256"]:
        raise RouteError("request-invalid")

    save_policy = _object(request["save_policy"], {"access", "requested", "path"})
    if (save_policy["access"] != "deny" or type(save_policy["requested"]) is not bool
            or (save_policy["path"] is not None and not isinstance(save_policy["path"], str))):
        raise RouteError("request-invalid")
    return request


def _lexical_private_path(raw: str | os.PathLike[str], repo_root: Path, private_root: Path) -> Path:
    """Resolve a metadata/output path without following its filesystem aliases."""
    text = os.fspath(raw)
    lexical = PurePosixPath(text)
    if any(part in {"", ".", ".."} for part in lexical.parts if part != "/"):
        raise RouteError("private-storage-invalid")
    path = Path(text)
    if not path.is_absolute():
        path = repo_root / path
    path = Path(os.path.abspath(path))
    try:
        relative = path.relative_to(private_root)
    except ValueError as exc:
        raise RouteError("private-storage-invalid") from exc
    if not relative.parts:
        raise RouteError("private-storage-invalid")
    return path


def _assert_no_symlink_components(path: Path, stop: Path, *, allow_missing_tail: bool) -> None:
    try:
        relative = path.relative_to(stop)
    except ValueError as exc:
        raise RouteError("private-storage-invalid") from exc
    current = stop
    parts = relative.parts
    for index, part in enumerate(parts):
        current = current / part
        try:
            info = current.lstat()
        except FileNotFoundError:
            if allow_missing_tail:
                return
            raise RouteError("private-storage-invalid")
        except OSError as exc:
            raise RouteError("private-storage-invalid") from exc
        if stat.S_ISLNK(info.st_mode):
            raise RouteError("private-storage-invalid")
        if index < len(parts) - 1 and not stat.S_ISDIR(info.st_mode):
            raise RouteError("private-storage-invalid")


def _git_check(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            ["git", "-C", str(repo_root), *args],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, check=False, timeout=5,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RouteError("private-storage-invalid") from exc


def _is_ignored(repo_root: Path, path: Path) -> bool:
    try:
        relative = path.relative_to(repo_root).as_posix()
    except ValueError:
        return False
    result = _git_check(repo_root, "check-ignore", "-q", "--", relative)
    tracked = _git_check(repo_root, "ls-files", "--error-unmatch", "--", relative)
    return result.returncode == 0 and tracked.returncode != 0


def _private_roots(repo_root: Path) -> tuple[Path, Path]:
    root = repo_root.resolve(strict=True)
    private_root = root / "private" / "owner-roms"
    _assert_no_symlink_components(private_root, root, allow_missing_tail=False)
    resolved = private_root.resolve(strict=True)
    return root, resolved


def _open_private_dir(private_root: Path, directory: Path, *, create: bool = False) -> int:
    """Open a private directory component-by-component without following links."""
    if not hasattr(os, "O_NOFOLLOW") or not hasattr(os, "O_DIRECTORY"):
        raise RouteError("private-storage-invalid")
    try:
        relative = directory.relative_to(private_root)
    except ValueError as exc:
        raise RouteError("private-storage-invalid") from exc
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        current_fd = os.open(private_root, flags)
    except OSError as exc:
        raise RouteError("private-storage-invalid") from exc
    try:
        for part in relative.parts:
            if part in {"", ".", ".."}:
                raise RouteError("private-storage-invalid")
            if create:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=current_fd)
                except FileExistsError:
                    pass
                except OSError as exc:
                    raise RouteError("private-storage-invalid") from exc
            try:
                next_fd = os.open(part, flags, dir_fd=current_fd)
            except OSError as exc:
                raise RouteError("private-storage-invalid") from exc
            info = os.fstat(next_fd)
            if not stat.S_ISDIR(info.st_mode):
                os.close(next_fd)
                raise RouteError("private-storage-invalid")
            os.close(current_fd)
            current_fd = next_fd
        return current_fd
    except Exception:
        os.close(current_fd)
        raise


def _read_private_bytes(path: Path, repo_root: Path, private_root: Path) -> bytes:
    if not _is_ignored(repo_root, path):
        raise RouteError("private-storage-invalid")
    _assert_no_symlink_components(path, private_root, allow_missing_tail=False)
    if not hasattr(os, "O_NOFOLLOW"):
        raise RouteError("private-storage-invalid")
    parent_fd = _open_private_dir(private_root, path.parent)
    fd = -1
    try:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=parent_fd)
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_size < 0 or info.st_size > MAX_METADATA_BYTES):
            raise RouteError("private-storage-invalid")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, 1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_METADATA_BYTES:
                raise RouteError("private-storage-invalid")
            chunks.append(chunk)
        return b"".join(chunks)
    except RouteError:
        raise
    except OSError as exc:
        raise RouteError("private-storage-invalid") from exc
    finally:
        if fd >= 0:
            os.close(fd)
        os.close(parent_fd)


def _read_private_json(path: Path, repo_root: Path, private_root: Path) -> dict[str, Any]:
    return _read_json_bytes(_read_private_bytes(path, repo_root, private_root))


def _existing_private_file(raw: str, repo_root: Path, private_root: Path) -> Path:
    path = _lexical_private_path(raw, repo_root, private_root)
    _assert_no_symlink_components(path, private_root, allow_missing_tail=False)
    _read_private_bytes(path, repo_root, private_root)
    return path


def _private_authority_dir(raw: str | None, repo_root: Path, private_root: Path) -> Path:
    if raw is None:
        return private_root / "drill-dozer-authority"
    return _lexical_private_path(raw, repo_root, private_root)


def _load_authorities(authority_dir: Path, repo_root: Path, private_root: Path) -> tuple[dict[str, Any], dict[str, str]]:
    values: dict[str, Any] = {}
    digests: dict[str, str] = {}
    if not authority_dir.exists():
        return values, digests
    _assert_no_symlink_components(authority_dir, private_root, allow_missing_tail=False)
    if not authority_dir.is_dir() or not _is_ignored(repo_root, authority_dir):
        raise RouteError("authority-invalid")
    for role, filename in AUTHORITY_FILES.items():
        path = authority_dir / filename
        try:
            _assert_no_symlink_components(path, private_root, allow_missing_tail=False)
        except RouteError:
            continue
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not _is_ignored(repo_root, path):
            raise RouteError("authority-invalid")
        try:
            data = _read_private_bytes(path, repo_root, private_root)
            values[role] = _json_bytes(data)
            digests[role] = hashlib.sha256(data).hexdigest()
        except (OSError, RouteError) as exc:
            raise RouteError("authority-invalid") from exc
    return values, digests


def _candidate_path_from_permission(permission: dict[str, Any], request: dict[str, Any]) -> PurePosixPath:
    expected_keys = {"schema", "phase", "title", "candidate_path", "storage_root", "sha256", "byte_count", "permitted_use"}
    permission = _object(permission, expected_keys, "authority-invalid")
    if (permission["schema"] != CONTENT_SCHEMA or permission["phase"] != 28
            or permission["title"] != "Drill Dozer"
            or permission["permitted_use"] != "local-emulation-diagnosis"
            or permission["candidate_path"] != request["content"]["candidate_path"]
            or permission["sha256"] != request["content"]["sha256"]
            or type(permission["byte_count"]) is not int
            or permission["byte_count"] != request["content"]["byte_count"]):
        raise RouteError("content-scope-mismatch")
    storage_root_text = permission["storage_root"]
    candidate_text = permission["candidate_path"]
    if not isinstance(storage_root_text, str) or not isinstance(candidate_text, str):
        raise RouteError("candidate-path-invalid")
    storage_root = PurePosixPath(storage_root_text)
    candidate = PurePosixPath(candidate_text)
    if (storage_root.is_absolute() or candidate.is_absolute()
            or any(part in {"", ".", ".."} for part in storage_root.parts + candidate.parts)
            or not storage_root.parts[:2] == ("private", "owner-roms")
            or candidate.parent != storage_root or candidate.suffix != ".gba"):
        raise RouteError("candidate-path-invalid")
    return candidate


def _validate_authorities(request: dict[str, Any], authorities: dict[str, Any]) -> tuple[str, PurePosixPath | None]:
    if request["save_policy"]["requested"] or request["save_policy"]["path"] is not None:
        return "save-access-prohibited", None
    if "content_permission" not in authorities:
        return "content-permission-missing", None
    if "rights_use" not in authorities:
        return "rights-record-missing", None
    if "host_grant" not in authorities:
        return "host-grant-missing", None
    try:
        candidate = _candidate_path_from_permission(authorities["content_permission"], request)
        rights = _object(authorities["rights_use"], {
            "schema", "phase", "content_sha256", "permitted_use", "source", "rights_basis", "redistribution",
        }, "authority-invalid")
        if (rights["schema"] != RIGHTS_SCHEMA or rights["phase"] != 28
                or rights["content_sha256"] != request["content"]["sha256"]
                or rights["permitted_use"] != "local-emulation-diagnosis"
                or not isinstance(rights["source"], str) or not rights["source"].strip()
                or not isinstance(rights["rights_basis"], str) or not rights["rights_basis"].strip()
                or rights["redistribution"] is not False):
            raise RouteError("rights-scope-mismatch")
        host_grant = _object(authorities["host_grant"], {
            "schema", "phase", "attempt_id", "host", "profile", "bounds", "input_sha256", "save_access", "scope",
        }, "authority-invalid")
        if (host_grant["schema"] != HOST_SCHEMA or host_grant["phase"] != 28
                or host_grant["attempt_id"] != request["attempt_id"]
                or host_grant["host"] != request["host"]
                or host_grant["profile"] != request["profile"]
                or host_grant["bounds"] != request["bounds"]
                or host_grant["input_sha256"] != request["input"]["sha256"]
                or host_grant["save_access"] != "denied"
                or host_grant["scope"] != "one-local-attempt"):
            raise RouteError("host-scope-mismatch")
    except RouteError as exc:
        return exc.code, None
    return "metadata-only-ready", candidate


def _candidate_metadata(candidate: PurePosixPath, repo_root: Path, private_root: Path, expected_bytes: int) -> None:
    """Perform only metadata checks, and only after exact rights/host matches."""
    path = repo_root.joinpath(*candidate.parts)
    _assert_no_symlink_components(path, private_root, allow_missing_tail=False)
    try:
        info = path.lstat()
    except OSError as exc:
        raise RouteError("candidate-metadata-invalid") from exc
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
            or info.st_size != expected_bytes or not _is_ignored(repo_root, path)):
        raise RouteError("candidate-metadata-invalid")


def _protected_read(*_args: Any, **_kwargs: Any) -> bytes:
    """Protected bytes belong to the later, separately authorized runner task."""
    raise RouteError("route-spawn-disabled-in-preflight")


def _save_path_probe(*_args: Any, **_kwargs: Any) -> None:
    """Save paths are never inspected during metadata admission."""
    raise RouteError("save-access-prohibited")


def _spawn_route(*_args: Any, **_kwargs: Any) -> None:
    """The preflight command is deliberately metadata-only."""
    raise RouteError("route-spawn-disabled-in-preflight")


def _validate_host_activation(request: dict[str, Any], attempt_report: Any,
                              host_evidence: Any | None) -> str | None:
    """Require the validated attempt first, then exact host/save evidence."""
    if not isinstance(attempt_report, dict):
        return "attempt-authority-missing"
    disposition = attempt_report.get("disposition")
    if not isinstance(disposition, dict):
        return "attempt-authority-missing"
    if disposition.get("status") != "metadata-only-ready":
        reason = disposition.get("reason")
        return reason if isinstance(reason, str) else "attempt-authority-missing"
    save_policy = request.get("save_policy")
    if (not isinstance(save_policy, dict) or save_policy.get("access") != "deny"
            or save_policy.get("requested") is not False or save_policy.get("path") is not None):
        return "save-access-prohibited"
    if host_evidence is None:
        return "host-report-missing"
    return _HOST_SUPPORT.validate_host_evidence(request, host_evidence)


def _layer_report(reason: str) -> dict[str, dict[str, str]]:
    return {name: {"status": "missing", "reason": reason} for name in OBSERVATION_NAMES}


def _build_report(
    request_value: Any,
    authority_dir: Path,
    repo_root: Path,
    private_root: Path,
    *,
    candidate_metadata: Callable[[PurePosixPath, Path, Path, int], None] | None = None,
    content_reader: Callable[..., Any] | None = None,
    save_probe: Callable[..., Any] | None = None,
    route_spawn: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    """Create an expected preflight report. Route hooks are intentionally never called."""
    if candidate_metadata is None:
        candidate_metadata = _candidate_metadata
    request: dict[str, Any] | None = None
    try:
        request = _parse_request(request_value)
    except RouteError as exc:
        return {
            "schema": REPORT_SCHEMA,
            "attempt_id": None,
            "disposition": {
                "status": "blocked-before-launch",
                "reason": exc.code,
                "launch_allowed": False,
            },
            "human_gate": None,
            "authority": {},
            "bindings": {},
            "observations": _layer_report("request-invalid"),
        }

    authority_digests: dict[str, str] = {}
    try:
        authorities, authority_digests = _load_authorities(authority_dir, repo_root, private_root)
        reason, candidate = _validate_authorities(request, authorities)
        if reason == "metadata-only-ready":
            if candidate is None:
                reason = "candidate-path-invalid"
            else:
                try:
                    candidate_metadata(candidate, repo_root, private_root, request["content"]["byte_count"])
                except RouteError as exc:
                    reason = exc.code
    except RouteError as exc:
        authorities = {}
        reason = exc.code

    ready = reason == "metadata-only-ready"
    human_gate = None
    if reason in {
        "content-permission-missing", "rights-record-missing", "host-grant-missing",
        "content-scope-mismatch", "rights-scope-mismatch", "host-scope-mismatch",
        "save-access-prohibited",
    }:
        human_gate = {"status": "blocking-human", "reason": reason}
    # ``content_reader``, ``save_probe``, and ``route_spawn`` are injectable
    # sentinels for the synthetic test harness only. The metadata-only
    # preflight deliberately has no call site for any of them.
    _ = (content_reader, save_probe, route_spawn)
    return {
        "schema": REPORT_SCHEMA,
        "attempt_id": request["attempt_id"],
        "disposition": {
            "status": "metadata-only-ready" if ready else "blocked-before-launch",
            "reason": reason,
            "launch_allowed": False,
        },
        "human_gate": human_gate,
        "authority": {
            "content_permission": "present" if "content_permission" in authority_digests else "missing-or-invalid",
            "rights_use": "present" if "rights_use" in authority_digests else "missing-or-invalid",
            "host_grant": "present" if "host_grant" in authority_digests else "missing-or-invalid",
            "record_sha256": authority_digests,
        },
        "bindings": {
            "content": request["content"],
            "host": request["host"],
            "profile": request["profile"],
            "bounds": request["bounds"],
            "input": request["input"],
            "save_policy": {"access": "deny", "requested": request["save_policy"]["requested"]},
        },
        "observations": _layer_report("not-launched-metadata-only" if ready else reason),
    }


def _ensure_private_output(report_path: Path, repo_root: Path, private_root: Path, attempt_id: str | None) -> None:
    parent = report_path.parent
    if (report_path.name != "receipt.json" or parent == private_root
            or (attempt_id is not None and parent.name != attempt_id)
            or not _is_ignored(repo_root, report_path)):
        raise RouteError("private-storage-invalid")
    try:
        relative_parent = parent.relative_to(private_root)
    except ValueError as exc:
        raise RouteError("private-storage-invalid") from exc
    if not relative_parent.parts:
        raise RouteError("private-storage-invalid")
    attempt_name = relative_parent.parts[-1]
    ancestor = private_root.joinpath(*relative_parent.parts[:-1])
    ancestor_fd = _open_private_dir(private_root, ancestor, create=True)
    try:
        try:
            os.mkdir(attempt_name, mode=0o700, dir_fd=ancestor_fd)
        except OSError as exc:
            raise RouteError("private-storage-invalid") from exc
    finally:
        os.close(ancestor_fd)
    attempt_fd = _open_private_dir(private_root, parent)
    try:
        os.fchmod(attempt_fd, 0o700)
        if os.listdir(attempt_fd):
            raise RouteError("private-storage-invalid")
    finally:
        os.close(attempt_fd)


def _write_private_new(path: Path, value: dict[str, Any], private_root: Path) -> None:
    if not all(hasattr(os, attribute) for attribute in ("O_NOFOLLOW", "O_DIRECTORY")):
        raise RouteError("private-storage-invalid")
    data = (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n").encode("utf-8")
    fd = -1
    temp_name: str | None = None
    parent_fd = _open_private_dir(private_root, path.parent)
    try:
        temp_name = f".receipt-{secrets.token_hex(12)}"
        fd = os.open(
            temp_name,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=parent_fd,
        )
        remaining = memoryview(data)
        while remaining:
            count = os.write(fd, remaining)
            if count <= 0:
                raise OSError("short-write")
            remaining = remaining[count:]
        os.fsync(fd)
        os.close(fd)
        fd = -1
        os.link(temp_name, path.name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd, follow_symlinks=False)
        os.unlink(temp_name, dir_fd=parent_fd)
        temp_name = None
        os.fsync(parent_fd)
    except (OSError, NotImplementedError) as exc:
        raise RouteError("private-storage-invalid") from exc
    finally:
        if fd >= 0:
            os.close(fd)
        if temp_name is not None:
            try:
                os.unlink(temp_name, dir_fd=parent_fd)
            except OSError:
                pass
        os.close(parent_fd)


def _safe_public_reason(code: str) -> str:
    return PUBLIC_REASONS.get(code, "preflight-refused")


def _strict_native_result(data: bytes) -> dict[str, Any]:
    if not data or len(data) > MAX_RUNNER_JSON_BYTES or data.startswith(b"\xef\xbb\xbf"):
        raise RouteError("runner-result-invalid")
    try:
        value = json.loads(data.decode("utf-8", errors="strict"), object_pairs_hook=_strict_object)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, RouteError) as exc:
        raise RouteError("runner-result-invalid") from exc
    if not isinstance(value, dict) or value.get("schema") != "gamebloke.result/1":
        raise RouteError("runner-result-invalid")
    required = {"fixture", "status", "reason", "refusal", "claim", "semantic", "time", "phase10", "raw_video", "termination"}
    if not required.issubset(value):
        raise RouteError("runner-result-invalid")
    fixture = value["fixture"]
    claim = value["claim"]
    time_value = value["time"]
    phase10 = value["phase10"]
    if (not isinstance(fixture, dict) or type(fixture.get("ran")) is not bool
            or not isinstance(value["status"], str) or not isinstance(value["termination"], str)
            or not isinstance(claim, dict) or not isinstance(value["semantic"], dict)
            or not isinstance(time_value, dict) or not isinstance(phase10, dict)
            or type(phase10.get("observed")) is not bool
            or not isinstance(value["raw_video"], dict)):
        raise RouteError("runner-result-invalid")
    cart = claim.get("cart")
    input_timeline = claim.get("input_timeline")
    if (claim.get("machine") != "agb" or claim.get("boot") != "direct-start"
            or claim.get("bios_provider") != "none" or not isinstance(cart, dict)
            or cart.get("kind") != "rom-only"
            or (cart.get("rom_sha256") is not None and not _sha256_text(cart.get("rom_sha256")))
            or not isinstance(input_timeline, dict)
            or (input_timeline.get("kind") == "script" and not _sha256_text(input_timeline.get("sha256")))
            or input_timeline.get("kind") not in {"script", "none"}):
        raise RouteError("runner-result-invalid")
    for field in ("cycles", "instructions", "budget_cycles"):
        number = time_value.get(field)
        if not isinstance(number, str) or re.fullmatch(r"0|[1-9][0-9]*", number) is None:
            raise RouteError("runner-result-invalid")
    frame = phase10.get("frame")
    if (phase10.get("observed") is True
            and (not isinstance(frame, dict) or not isinstance(frame.get("state"), str))):
        raise RouteError("runner-result-invalid")
    if frame is not None and (not isinstance(frame, dict) or not isinstance(frame.get("state"), str)):
        raise RouteError("runner-result-invalid")
    raw_video = value["raw_video"]
    if (type(raw_video.get("requested")) is not bool or type(raw_video.get("emitted")) is not bool
            or not isinstance(raw_video.get("status"), str)):
        raise RouteError("runner-result-invalid")
    if value["status"] not in {"PASS", "GUEST_FAIL", "GUEST_STOP", "HARNESS_FAIL", "TIMEOUT", "CANCELLED", "MISSING", "SKIPPED", "REFUSED"}:
        raise RouteError("runner-result-invalid")
    return value


def _regular_generated_file(path: Path, *, executable: bool = False) -> os.stat_result:
    try:
        info = path.lstat()
    except OSError as exc:
        raise RouteError("runner-fixture-missing") from exc
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size <= 0
            or (executable and not os.access(path, os.X_OK))):
        raise RouteError("runner-build-invalid")
    return info


def _read_generated_file(path: Path, *, maximum: int) -> bytes:
    if not hasattr(os, "O_NOFOLLOW"):
        raise RouteError("runner-build-invalid")
    fd = -1
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or info.st_size <= 0 or info.st_size > maximum):
            raise RouteError("runner-build-invalid")
        chunks: list[bytes] = []
        total = 0
        while True:
            chunk = os.read(fd, min(1024 * 1024, maximum + 1 - total))
            if not chunk:
                break
            total += len(chunk)
            if total > maximum:
                raise RouteError("runner-build-invalid")
            chunks.append(chunk)
        if total != info.st_size:
            raise RouteError("runner-build-invalid")
        return b"".join(chunks)
    except RouteError:
        raise
    except OSError as exc:
        raise RouteError("runner-build-invalid") from exc
    finally:
        if fd >= 0:
            os.close(fd)


def _runner_binding_digest(events: list[list[int]]) -> str:
    canonical = bytearray(b"gamebloke-input-timeline-1")
    for cycle, mask in events:
        canonical.extend(struct.pack("<QH", cycle, mask))
    return hashlib.sha256(canonical).hexdigest()


def _terminate_process_group(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGTERM)
        else:
            process.terminate()
        process.communicate(timeout=0.25)
    except (OSError, subprocess.TimeoutExpired):
        try:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
        except OSError:
            pass
        try:
            process.communicate(timeout=1)
        except subprocess.SubprocessError:
            pass


def _run_generated_runner_case(
    runner: Path,
    fixture_path: Path,
    fixture_id: str,
    *,
    cycle_budget: int,
    input_path: Path,
    video_path: Path | None,
    build_binding: dict[str, str],
    profile_binding: dict[str, Any],
) -> dict[str, Any]:
    fixture_bytes = _read_generated_file(fixture_path, maximum=32 * 1024 * 1024)
    fixture_digest = hashlib.sha256(fixture_bytes).hexdigest()
    execution_id = secrets.token_hex(16)
    staged_fixture = input_path.parent / f"{fixture_id}-{execution_id}.gba"
    fd = -1
    try:
        fd = os.open(staged_fixture, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        remaining = memoryview(fixture_bytes)
        while remaining:
            count = os.write(fd, remaining)
            if count <= 0:
                raise OSError("short-write")
            remaining = remaining[count:]
        os.fsync(fd)
    except OSError as exc:
        if fd >= 0:
            os.close(fd)
        raise RouteError("runner-build-invalid") from exc
    else:
        os.close(fd)
    command = [str(runner), "--rom", str(staged_fixture), "--cycles", str(cycle_budget),
               "--input-script", str(input_path)]
    if video_path is not None:
        command.extend(["--video-output", str(video_path)])
    process: subprocess.Popen[bytes] | None = None
    timed_out = False
    try:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=(os.name == "posix"),
        )
        try:
            stdout, stderr = process.communicate(timeout=GENERATED_RUNNER_WATCHDOG_SECONDS)
        except subprocess.TimeoutExpired:
            timed_out = True
            _terminate_process_group(process)
            stdout, stderr = process.communicate()
    except OSError as exc:
        raise RouteError("runner-build-invalid") from exc
    if process is None:
        raise RouteError("runner-build-invalid")
    if len(stdout) > MAX_RUNNER_JSON_BYTES or len(stderr) > 64 * 1024:
        raise RouteError("runner-result-invalid")

    video_info: dict[str, Any] = {"present": False, "sha256": None, "byte_count": None}
    if video_path is not None and video_path.exists():
        video_stat = _regular_generated_file(video_path)
        video_data = _read_generated_file(video_path, maximum=76800)
        video_info = {
            "present": True,
            "sha256": hashlib.sha256(video_data).hexdigest(),
            "byte_count": video_stat.st_size,
        }
    if timed_out:
        native_result = None
        native_stdout_sha256 = hashlib.sha256(stdout).hexdigest()
        normalized = {
            "runner_process": {"status": "watchdog-expired", "exit_code": process.returncode,
                               "watchdog_seconds": GENERATED_RUNNER_WATCHDOG_SECONDS},
            "loader_admission": {"status": "unobserved", "reason": "process-watchdog-expired"},
            "guest_progress": {"status": "unobserved", "reason": "process-watchdog-expired"},
            "complete_frame": {"status": "unobserved", "reason": "process-watchdog-expired"},
            "raw_video_artifact": video_info,
        }
    else:
        if process.returncode not in (0, 1):
            raise RouteError("runner-result-invalid")
        try:
            native_result = _strict_native_result(stdout)
        except RouteError as exc:
            raise RouteError("runner-native-json-invalid") from exc
        native_stdout_sha256 = hashlib.sha256(stdout).hexdigest()
        if (native_result["fixture"].get("rom_sha256") != fixture_digest
                or native_result["claim"]["cart"].get("rom_sha256") != fixture_digest):
            raise RouteError("runner-native-content-mismatch")
        expected_input_digest = _runner_binding_digest([[0, 0]])
        timeline = native_result["claim"].get("input_timeline")
        if not isinstance(timeline, dict) or timeline.get("sha256") != expected_input_digest:
            raise RouteError("runner-native-input-mismatch")
        native_video = native_result["raw_video"]
        if (native_video["requested"] != (video_path is not None)
                or native_video["emitted"] != video_info["present"]):
            raise RouteError("runner-native-video-mismatch")
        if native_video["emitted"] and (
            native_video.get("byte_length") != video_info["byte_count"]
            or native_video.get("sha256") != video_info["sha256"]
        ):
            raise RouteError("runner-native-video-mismatch")
        time_value = native_result["time"]
        if (time_value["budget_cycles"] != str(cycle_budget)
                or int(time_value["cycles"]) > cycle_budget):
            raise RouteError("runner-native-budget-mismatch")
        normalized = {
            "runner_process": {"status": "completed", "exit_code": process.returncode,
                               "watchdog_seconds": GENERATED_RUNNER_WATCHDOG_SECONDS},
            "loader_admission": {
                "status": "loaded" if native_result["fixture"]["ran"] else "not-admitted",
                "reason": native_result["reason"],
                "refusal": native_result["refusal"],
            },
            "guest_progress": {
                "ran": native_result["fixture"]["ran"],
                "status": native_result["status"],
                "reason": native_result["reason"],
                "termination": native_result["termination"],
                "cycles": time_value["cycles"],
                "instructions": time_value["instructions"],
                "budget_cycles": time_value["budget_cycles"],
            },
            "complete_frame": native_result["phase10"]["frame"],
            "raw_video_artifact": video_info,
        }

    record = {
        "schema": "gamebloke.generated-runner-integration/1",
        "execution_id": execution_id,
        "fixture": {"id": fixture_id, "byte_count": len(fixture_bytes), "sha256": fixture_digest},
        "build": build_binding,
        "profile": profile_binding,
        "input": {"events": [[0, 0]], "sha256": _runner_binding_digest([[0, 0]])},
        "cycle_budget": cycle_budget,
        "native_stdout_sha256": native_stdout_sha256,
        "native_json": stdout.decode("utf-8", errors="strict") if not timed_out else None,
        "native_result": native_result,
        "observations": {
            **normalized,
            "libretro_callback": {"status": "unobserved", "reason": "runner-only"},
            "retroarch_presentation": {"status": "unobserved", "reason": "runner-only"},
            "input_response": {"status": "unobserved", "reason": "runner-only"},
        },
    }
    try:
        _validate_generated_runner_record(record, {
            "fixture": {"id": fixture_id, "byte_count": len(fixture_bytes), "sha256": fixture_digest},
            "build": build_binding,
            "profile": profile_binding,
            "input": {"events": [[0, 0]], "sha256": _runner_binding_digest([[0, 0]])},
            "cycle_budget": cycle_budget,
        })
    except RouteError as exc:
        raise RouteError("runner-receipt-invalid") from exc
    return record


def _validate_generated_runner_record(record: Any, expected_identity: dict[str, Any]) -> None:
    """Compare runner evidence with a separately retained generated-input tuple."""
    if not isinstance(record, dict) or record.get("schema") != "gamebloke.generated-runner-integration/1":
        raise RouteError("runner-result-invalid")
    for field in ("fixture", "build", "profile", "input", "cycle_budget"):
        if record.get(field) != expected_identity.get(field):
            raise RouteError("runner-result-invalid")
    observations = record.get("observations")
    if not isinstance(observations, dict):
        raise RouteError("runner-result-invalid")
    for name in ("libretro_callback", "retroarch_presentation", "input_response"):
        if observations.get(name) != {"status": "unobserved", "reason": "runner-only"}:
            raise RouteError("runner-result-invalid")
    native_result = record.get("native_result")
    if native_result is None:
        if (record.get("native_json") is not None
                or observations.get("runner_process", {}).get("status") != "watchdog-expired"):
            raise RouteError("runner-result-invalid")
        return
    native_json = record.get("native_json")
    if not isinstance(native_json, str):
        raise RouteError("runner-result-invalid")
    native_bytes = native_json.encode("utf-8", errors="strict")
    if hashlib.sha256(native_bytes).hexdigest() != record.get("native_stdout_sha256"):
        raise RouteError("runner-result-invalid")
    parsed = _strict_native_result(native_bytes)
    if parsed != native_result:
        raise RouteError("runner-result-invalid")
    fixture_digest = expected_identity["fixture"].get("sha256")
    timeline_digest = expected_identity["input"].get("sha256")
    if (native_result["fixture"].get("rom_sha256") != fixture_digest
            or native_result["claim"]["cart"].get("rom_sha256") != fixture_digest
            or native_result["claim"]["input_timeline"].get("sha256") != timeline_digest
            or native_result["time"].get("budget_cycles") != str(expected_identity["cycle_budget"])):
        raise RouteError("runner-result-invalid")
    if observations.get("complete_frame") != native_result["phase10"].get("frame"):
        raise RouteError("runner-result-invalid")
    if observations.get("guest_progress", {}).get("status") != native_result.get("status"):
        raise RouteError("runner-result-invalid")
    raw_observation = observations.get("raw_video_artifact")
    if not isinstance(raw_observation, dict) or raw_observation.get("present") != native_result["raw_video"].get("emitted"):
        raise RouteError("runner-result-invalid")


def run_generated_runner_integration(build_dir: str | os.PathLike[str]) -> list[dict[str, Any]]:
    """Test-only route to the real runner, restricted to the two owned fixtures."""
    repo_root = _repo_root().resolve(strict=True)
    build_root = repo_root / "build"
    requested = Path(build_dir)
    if not requested.is_absolute():
        requested = repo_root / requested
    try:
        _assert_no_symlink_components(requested, repo_root, allow_missing_tail=False)
        resolved_build = requested.resolve(strict=True)
        resolved_build.relative_to(build_root.resolve(strict=True))
    except (OSError, ValueError, RouteError) as exc:
        raise RouteError("runner-build-invalid") from exc
    if not resolved_build.is_dir():
        raise RouteError("runner-build-invalid")

    runner = resolved_build / "gamebloke-run"
    fixture_paths: dict[str, Path] = {}
    for fixture_id, filename in GENERATED_RUNNER_FIXTURES.items():
        path = resolved_build / "generated" / "fixtures" / filename
        _regular_generated_file(path)
        _assert_no_symlink_components(path, resolved_build, allow_missing_tail=False)
        fixture_paths[fixture_id] = path
    try:
        _regular_generated_file(runner, executable=True)
    except RouteError as exc:
        raise RouteError("runner-fixture-missing") from exc
    _assert_no_symlink_components(runner, resolved_build, allow_missing_tail=False)
    cache_path = resolved_build / "CMakeCache.txt"
    _assert_no_symlink_components(cache_path, resolved_build, allow_missing_tail=False)
    try:
        cache = _read_generated_file(cache_path, maximum=4 * 1024 * 1024)
    except OSError as exc:
        raise RouteError("runner-build-invalid") from exc
    cache_text = cache.decode("utf-8", errors="replace")
    source_lines = [line.split("=", 1)[1] for line in cache_text.splitlines()
                    if line.startswith("CMAKE_HOME_DIRECTORY:INTERNAL=")]
    if source_lines != [str(repo_root)]:
        raise RouteError("runner-build-invalid")

    profile_path = repo_root / "profiles" / "agb.json"
    _assert_no_symlink_components(profile_path, repo_root, allow_missing_tail=False)
    profile_bytes = _read_generated_file(profile_path, maximum=MAX_METADATA_BYTES)
    profile = _read_json_bytes(profile_bytes)
    if (profile.get("schema") != "gamebloke.profile/1" or profile.get("profile_version") != 16
            or profile.get("id") != "agb" or profile.get("machine") != "agb"
            or profile.get("boot") != "direct-start" or profile.get("bios_provider") != "none"
            or profile.get("cart") != {"kind": "rom-only"}):
        raise RouteError("runner-build-invalid")
    profile_binding = {
        "path": "profiles/agb.json",
        "sha256": hashlib.sha256(profile_bytes).hexdigest(),
        "values": {"id": "agb", "version": 16, "boot": "direct-start", "bios": "none", "cart": "rom-only"},
    }
    try:
        revision_result = subprocess.run(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, check=True, timeout=5,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise RouteError("runner-build-invalid") from exc
    build_binding = {
        "source_revision": revision_result.stdout.strip(),
        "runner_sha256": hashlib.sha256(_read_generated_file(runner, maximum=128 * 1024 * 1024)).hexdigest(),
        "cmake_cache_sha256": hashlib.sha256(cache).hexdigest(),
    }
    core_library = resolved_build / "libgamebloke_core.a"
    _assert_no_symlink_components(core_library, resolved_build, allow_missing_tail=False)
    _regular_generated_file(core_library)
    build_binding["core_sha256"] = hashlib.sha256(
        _read_generated_file(core_library, maximum=128 * 1024 * 1024)
    ).hexdigest()

    results: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="gamebloke-phase28-generated-runner-", dir="/private/tmp") as temp_name:
        temp = Path(temp_name)
        os.chmod(temp, 0o700)
        input_path = temp / "neutral-input.txt"
        input_path.write_bytes(GENERATED_INPUT_SCRIPT)
        os.chmod(input_path, 0o600)
        for index, (fixture_id, fixture_path) in enumerate(fixture_paths.items()):
            video_path = temp / f"{fixture_id}-{index}.bgr555"
            results.append(_run_generated_runner_case(
                runner, fixture_path, fixture_id,
                cycle_budget=GENERATED_RUNNER_CYCLES,
                input_path=input_path,
                video_path=(video_path if fixture_id == "owned-arm-loop" else None),
                build_binding=build_binding,
                profile_binding=profile_binding,
            ))
            # A second fresh pass fixture run proves that stable inputs retain
            # their identity while the process/execution identity changes.
            if fixture_id == "owned-arm-pass":
                results.append(_run_generated_runner_case(
                    runner, fixture_path, fixture_id,
                    cycle_budget=GENERATED_RUNNER_CYCLES,
                    input_path=input_path,
                    video_path=None,
                    build_binding=build_binding,
                    profile_binding=profile_binding,
                ))
    return results


def _load_inputs(args: argparse.Namespace, repo_root: Path, private_root: Path) -> tuple[Path, Path, Path, dict[str, Any]]:
    request_path = _existing_private_file(args.request, repo_root, private_root)
    report_path = _lexical_private_path(args.report, repo_root, private_root)
    authority_dir = _private_authority_dir(args.authority_dir, repo_root, private_root)
    raw = _read_private_json(request_path, repo_root, private_root)
    return request_path, report_path, authority_dir, raw


def run_cli(argv: list[str], *, env: dict[str, str] | None = None) -> int:
    environment = os.environ if env is None else env
    if "CI" in environment:
        print("status=REFUSED reason=ci-refused")
        return 2
    parser = argparse.ArgumentParser(prog="verify-drill-dozer-startup-local", add_help=False)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("preflight", "validate-report"):
        child = subparsers.add_parser(command, add_help=False)
        child.add_argument("--request", required=True)
        child.add_argument("--report", required=True)
        child.add_argument("--authority-dir")
    gated = subparsers.add_parser("run-gated", add_help=False)
    gated.add_argument("--request", required=True)
    gated.add_argument("--authority-dir", required=True)
    gated.add_argument("--host-report", required=True)
    try:
        args = parser.parse_args(argv)
        repo_root, private_root = _private_roots(_repo_root())
        if args.command == "run-gated":
            request_path = _existing_private_file(args.request, repo_root, private_root)
            authority_dir = _private_authority_dir(args.authority_dir, repo_root, private_root)
            request_value = _parse_request(_read_private_json(request_path, repo_root, private_root))
            attempt_report = _build_report(request_value, authority_dir, repo_root, private_root)
            reason = _validate_host_activation(request_value, attempt_report, None)
            if reason == "host-report-missing":
                host_path = _lexical_private_path(args.host_report, repo_root, private_root)
                _assert_no_symlink_components(host_path, private_root, allow_missing_tail=True)
                if not host_path.exists():
                    reason = "host-report-missing"
                else:
                    host_evidence = _read_private_json(host_path, repo_root, private_root)
                    reason = _validate_host_activation(request_value, attempt_report, host_evidence)
            if reason is None:
                reason = "blocking-human-run-decision-required"
            print(f"status=BLOCKED_BEFORE_LAUNCH reason={_safe_public_reason(reason)}")
            return 1

        request_path, report_path, authority_dir, request_value = _load_inputs(args, repo_root, private_root)
        if args.command == "preflight":
            try:
                attempt_id = _parse_request(request_value)["attempt_id"]
            except RouteError:
                attempt_id = None
            _ensure_private_output(report_path, repo_root, private_root, attempt_id)
            report = _build_report(request_value, authority_dir, repo_root, private_root)
            _write_private_new(report_path, report, private_root)
            status = report["disposition"]["status"]
            reason = report["disposition"]["reason"]
            print(f"status={status.upper().replace('-', '_')} reason={_safe_public_reason(reason)}")
            return 0 if status == "metadata-only-ready" else 1

        _assert_no_symlink_components(report_path, private_root, allow_missing_tail=False)
        report_info = report_path.lstat()
        if (not stat.S_ISREG(report_info.st_mode) or report_info.st_nlink != 1
                or not _is_ignored(repo_root, report_path)
                or report_path.parent.name != _parse_request(request_value)["attempt_id"]):
            raise RouteError("report-invalid")
        actual = _read_private_json(report_path, repo_root, private_root)
        expected = _build_report(request_value, authority_dir, repo_root, private_root)
        if actual != expected:
            raise RouteError("report-invalid")
        status = actual.get("disposition", {}).get("status", "blocked-before-launch")
        reason = actual.get("disposition", {}).get("reason", "report-invalid")
        print(f"status=VALID reason={_safe_public_reason(reason)}")
        return 0
    except RouteError as exc:
        print(f"status=REFUSED reason={_safe_public_reason(exc.code)}")
        return 1
    except (OSError, ValueError, subprocess.SubprocessError):
        print("status=REFUSED reason=preflight-refused")
        return 1


if __name__ == "__main__":
    raise SystemExit(run_cli(sys.argv[1:]))
