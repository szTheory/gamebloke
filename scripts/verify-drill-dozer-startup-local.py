#!/usr/bin/env python3
"""Fail-closed, metadata-only admission for a local Drill Dozer route.

The CLI never starts an emulator. A later exact-attempt gate owns any route
execution. All request, authority, and report files must live under the
ignored ``private/owner-roms`` tree; stdout contains only privacy-safe status
codes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import secrets
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath
from typing import Any, Callable


REQUEST_SCHEMA = "gamebloke.drill-dozer-request/1"
CONTENT_SCHEMA = "gamebloke.drill-dozer-content-permission/1"
RIGHTS_SCHEMA = "gamebloke.drill-dozer-rights-use/1"
HOST_SCHEMA = "gamebloke.drill-dozer-host-grant/1"
REPORT_SCHEMA = "gamebloke.drill-dozer-startup-report/1"
MAX_METADATA_BYTES = 1024 * 1024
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
}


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
    })
    for key in ("os", "architecture", "app_id", "app_version", "core_id"):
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
    try:
        args = parser.parse_args(argv)
        repo_root, private_root = _private_roots(_repo_root())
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
