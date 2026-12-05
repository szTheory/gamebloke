#!/usr/bin/env python3
"""Prepare and validate isolated host evidence without launching RetroArch."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from xml.parsers.expat import ExpatError


HOST_EVIDENCE_SCHEMA = "gamebloke.drill-dozer-host-evidence/1"
SANDBOX_PROBE_SCHEMA = "gamebloke.drill-dozer-sandbox-probe/1"
MAX_SANDBOX_SECONDS = 8
PROFILE = {
    "id": "agb",
    "version": 16,
    "boot": "direct-start",
    "bios": "none",
    "cart": "rom-only",
}
WRITABLE_PATHS = {
    "savefile_directory": "save-deny",
    "savestate_directory": "state-deny",
    "playlist_directory": "playlists",
    "cache_directory": "cache",
    "screenshot_directory": "screenshots",
    "input_remapping_directory": "remaps",
    "rgui_config_directory": "rgui",
    "system_directory": "system",
    "content_history_directory": "history",
    "recording_output_directory": "recordings",
    "log_dir": "logs",
}


class HostEvidenceError(Exception):
    """A content-free host evidence refusal."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def _reject_symlink_components(path: Path, label: str) -> None:
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            current.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise HostEvidenceError(f"{label}-unreadable") from exc
        if current.is_symlink():
            raise HostEvidenceError(f"{label}-symlink")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def prepare_isolated_config(task_root: str | os.PathLike[str], module: str | os.PathLike[str],
                            info: str | os.PathLike[str], retroarch: str | os.PathLike[str]) -> dict[str, Any]:
    """Create an isolated, save-denied config and return a non-executable plan."""
    root = Path(task_root)
    module_path = Path(module)
    info_path = Path(info)
    app_path = Path(retroarch)
    for label, path in (("task-root", root), ("module", module_path),
                        ("info", info_path), ("retroarch", app_path)):
        if not path.is_absolute() or any(character in str(path) for character in ('"', "\\", "\n", "\r", "\x00")):
            raise HostEvidenceError(f"{label}-path-invalid")
        _reject_symlink_components(path, label)
    if root.is_symlink() or not root.is_dir():
        raise HostEvidenceError("task-root-invalid")
    if any(root.iterdir()):
        raise HostEvidenceError("task-root-not-empty")
    for label, path in (("module", module_path), ("info", info_path),
                        ("retroarch", app_path)):
        if path.is_symlink() or not path.is_file():
            raise HostEvidenceError(f"{label}-invalid")
    if not os.access(app_path, os.X_OK):
        raise HostEvidenceError("retroarch-not-executable")
    if (not module_path.name.startswith("gamebloke_libretro")
            or info_path.name != "gamebloke_libretro.info"):
        raise HostEvidenceError("module-info-basename-mismatch")
    checkout_info = (Path(__file__).resolve().parent.parent / "adapters" /
                     "libretro" / "gamebloke_libretro.info")
    if not checkout_info.is_file() or info_path.read_bytes() != checkout_info.read_bytes():
        raise HostEvidenceError("module-info-content-mismatch")
    app_info_path = app_path.parent.parent / "Info.plist"
    _reject_symlink_components(app_info_path, "retroarch-app-metadata")
    try:
        if app_info_path.stat().st_size > 1024 * 1024:
            raise HostEvidenceError("retroarch-app-metadata-too-large")
        with app_info_path.open("rb") as stream:
            app_info = plistlib.load(stream)
    except HostEvidenceError:
        raise
    except (OSError, plistlib.InvalidFileException, ExpatError, ValueError) as exc:
        raise HostEvidenceError("retroarch-app-metadata-missing") from exc
    app_id = app_info.get("CFBundleIdentifier")
    app_version = app_info.get("CFBundleShortVersionString")
    app_build = app_info.get("CFBundleVersion")
    if (not isinstance(app_id, str) or not app_id
            or not isinstance(app_version, str) or not app_version
            or not isinstance(app_build, str) or not app_build
            or app_info.get("CFBundleExecutable") != app_path.name):
        raise HostEvidenceError("retroarch-app-metadata-invalid")
    app_version = f"{app_version} (build {app_build})"

    settings = {
        "libretro_directory": str(module_path.parent),
        "libretro_info_path": str(info_path.parent),
        **{key: str(root / relative) for key, relative in WRITABLE_PATHS.items()},
        "config_directory": str(root / "config"),
        "core_options_path": str(root / "core-options" / "gamebloke.opt"),
        "content_history_path": str(root / "history" / "content_history.lpl"),
        "config_save_on_exit": "false",
        "history_list_enable": "false",
        "content_history_enable": "false",
        "savestate_auto_load": "false",
        "savestate_auto_save": "false",
        "sort_savefiles_by_content_enable": "false",
        "sort_savestates_by_content_enable": "false",
        "auto_overrides_enable": "false",
        "auto_remaps_enable": "false",
        "playlist_show_history": "false",
        "input_max_users": "1",
        "input_libretro_device_p1": "1",
    }
    for key, value in settings.items():
        if any(character in value for character in ('"', "\\", "\n", "\r", "\x00")):
            raise HostEvidenceError(f"{key}-config-unsafe")

    directories = {root / "home", root / "xdg-config", root / "xdg-data",
                   root / "xdg-cache", root / "tmp", root / "config",
                   root / "core-options"}
    for relative in WRITABLE_PATHS.values():
        directories.add(root / relative)
    for directory in sorted(directories, key=lambda item: len(item.parts)):
        directory.mkdir(mode=0o700)
    lines = [f'{key} = "{value}"' for key, value in settings.items()]
    content = ("\n".join(lines) + "\n").encode("utf-8")
    config_path = root / "retroarch.cfg"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    descriptor = os.open(config_path, flags, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(content)
    command = [str(app_path), "--config", str(config_path), "-L", str(module_path)]
    environment = {
        "HOME": str(root / "home"),
        "PATH": "/usr/bin:/bin",
        "XDG_CONFIG_HOME": str(root / "xdg-config"),
        "XDG_DATA_HOME": str(root / "xdg-data"),
        "XDG_CACHE_HOME": str(root / "xdg-cache"),
        "TMPDIR": str(root / "tmp"),
    }
    return {
        "status": "prepared-only",
        "command": command,
        "environment": environment,
        "config_path": str(config_path),
        "config_sha256": hashlib.sha256(content).hexdigest(),
        "config_bytes": content,
        "save_access": "denied-by-required-host-policy",
        "effective_config": {"status": "missing", "reason": "not-observed"},
        "host": {
            "os": platform.system(),
            "architecture": platform.machine(),
            "app_id": app_id,
            "app_version": app_version,
            "executable_sha256": _sha256_file(app_path),
            "core_id": "gamebloke",
            "core_sha256": _sha256_file(module_path),
            "info_sha256": _sha256_file(info_path),
            "config_sha256": hashlib.sha256(content).hexdigest(),
        },
        "input_mapping": "retroarch-port-1-libretro-joypad",
        "video_driver": {"status": "missing", "reason": "not-measured"},
    }


def _canonical_sha256(value: Any) -> bool:
    return (isinstance(value, str) and len(value) == 64
            and all(character in "0123456789abcdef" for character in value))


def _strict_object(value: Any, keys: set[str], reason: str) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != keys:
        raise HostEvidenceError(reason)
    return value


def _sandbox_profile(evidence_dir: Path, python: Path) -> str:
    """Default-deny profile for a harmless local control, not RetroArch."""
    read_paths = (
        Path("/System"),
        Path("/usr/lib"),
        Path("/Library/Apple/System/Library"),
    )
    lines = ["(version 1)", "(deny default)"]
    lines.append(f'(allow process-exec (literal "{python}"))')
    lines.append(f'(allow file-read* (literal "{python}"))')
    for path in read_paths:
        if path.exists():
            lines.append(f'(allow file-read* (subpath "{path}"))')
    lines.append(f'(allow file-write* (subpath "{evidence_dir}"))')
    return "\n".join(lines) + "\n"


def run_sandbox_probe(*, sandbox_exec: str | None = None) -> dict[str, Any]:
    """Prove a positive evidence write and denied synthetic reads/writes.

    All fixtures are harmless files in one automatically removed temporary
    directory. The child is Python, never RetroArch or a game runner.
    """
    tool = sandbox_exec or shutil.which("sandbox-exec")
    if sys.platform != "darwin":
        return {
            "schema": SANDBOX_PROBE_SCHEMA,
            "status": "blocked",
            "reason": "sandbox-platform-unsupported",
            "policy_sha256": None,
            "controls": None,
        }
    if not tool or not Path(tool).is_file() or not os.access(tool, os.X_OK):
        return {
            "schema": SANDBOX_PROBE_SCHEMA,
            "status": "blocked",
            "reason": "sandbox-exec-unavailable",
            "policy_sha256": None,
            "controls": None,
        }
    python = Path("/usr/bin/python3")
    if not python.is_file():
        return {
            "schema": SANDBOX_PROBE_SCHEMA,
            "status": "blocked",
            "reason": "sandbox-probe-runtime-unavailable",
            "policy_sha256": None,
            "controls": None,
        }

    try:
        with tempfile.TemporaryDirectory(
            prefix="gamebloke-phase28-sandbox-", dir="/private/tmp"
        ) as temporary:
            root = Path(temporary)
            evidence_dir = root / "evidence"
            save_dir = root / "synthetic-saves"
            evidence_dir.mkdir(mode=0o700)
            save_dir.mkdir(mode=0o700)
            unrelated = root / "unrelated-control.txt"
            save_sentinel = save_dir / "synthetic-control.sav"
            evidence = evidence_dir / "allowed-evidence.json"
            new_save = save_dir / "must-not-be-created.sav"
            unrelated.write_text("unrelated synthetic control", encoding="utf-8")
            save_sentinel.write_text("synthetic save-shaped control", encoding="utf-8")
            os.chmod(unrelated, 0o600)
            os.chmod(save_sentinel, 0o600)
            policy = _sandbox_profile(evidence_dir, python)
            policy_digest = hashlib.sha256(policy.encode("utf-8")).hexdigest()
            probe_code = r'''import json, os, sys
evidence, unrelated, save_read, save_create = sys.argv[1:]
result = {}
try:
    with open(unrelated, "rb") as stream: stream.read(1)
    result["unrelated_read"] = "allowed"
except OSError:
    result["unrelated_read"] = "denied"
try:
    with open(save_read, "rb") as stream: stream.read(1)
    result["save_read"] = "allowed"
except OSError:
    result["save_read"] = "denied"
try:
    fd = os.open(evidence, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.write(fd, b"synthetic evidence")
    os.close(fd)
    result["evidence_write"] = "allowed"
except OSError:
    result["evidence_write"] = "denied"
try:
    fd = os.open(save_create, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    result["save_create"] = "allowed"
except OSError:
    result["save_create"] = "denied"
print(json.dumps(result, sort_keys=True))
'''
            command = [
                tool, "-p", policy, str(python), "-I", "-S", "-c", probe_code,
                str(evidence), str(unrelated), str(save_sentinel), str(new_save),
            ]
            try:
                completed = subprocess.run(
                    command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE, text=True, timeout=MAX_SANDBOX_SECONDS,
                    check=False, env={"PATH": "/usr/bin:/bin"},
                )
            except subprocess.TimeoutExpired:
                return {
                    "schema": SANDBOX_PROBE_SCHEMA,
                    "status": "blocked",
                    "reason": "sandbox-probe-timeout",
                    "policy_sha256": policy_digest,
                    "controls": None,
                }
            except OSError:
                return {
                    "schema": SANDBOX_PROBE_SCHEMA,
                    "status": "blocked",
                    "reason": "sandbox-probe-spawn-failed",
                    "policy_sha256": policy_digest,
                    "controls": None,
                }

            if completed.returncode != 0:
                reason = ("sandbox-apply-denied"
                          if "Operation not permitted" in completed.stderr
                          else "sandbox-probe-process-failed")
                return {
                    "schema": SANDBOX_PROBE_SCHEMA,
                    "status": "blocked",
                    "reason": reason,
                    "policy_sha256": policy_digest,
                    "controls": None,
                }
            try:
                controls = json.loads(completed.stdout)
            except (json.JSONDecodeError, TypeError):
                controls = None
            expected = {
                "evidence_write": "allowed",
                "unrelated_read": "denied",
                "save_read": "denied",
                "save_create": "denied",
            }
            created = evidence.is_file() and not new_save.exists()
            if controls != expected or not created:
                return {
                    "schema": SANDBOX_PROBE_SCHEMA,
                    "status": "blocked",
                    "reason": "sandbox-negative-control-failed",
                    "policy_sha256": policy_digest,
                    "controls": controls,
                }
            return {
                "schema": SANDBOX_PROBE_SCHEMA,
                "status": "pass",
                "reason": "sandbox-controls-proved",
                "policy_sha256": policy_digest,
                "controls": controls,
            }
    except OSError:
        return {
            "schema": SANDBOX_PROBE_SCHEMA,
            "status": "blocked",
            "reason": "sandbox-probe-temp-failed",
            "policy_sha256": None,
            "controls": None,
        }


def validate_host_evidence(request: dict[str, Any], evidence: Any) -> str | None:
    """Return a precise blocker, or None when independent host evidence is ready."""
    try:
        report = _strict_object(evidence, {
            "schema", "attempt_id", "source", "host", "profile", "config",
            "sandbox", "save_policy", "video", "input_mapping", "observations",
        }, "host-report-invalid")
        if report["schema"] != HOST_EVIDENCE_SCHEMA:
            return "host-report-invalid"
        if report["source"] == "synthetic":
            return "synthetic-host-evidence"
        if report["source"] != "live-host" or report["attempt_id"] != request["attempt_id"]:
            return "host-scope-mismatch"
        if report["host"] != request["host"] or report["profile"] != PROFILE:
            return "host-identity-mismatch"

        config = _strict_object(report["config"], {
            "canonical_sha256", "effective_status", "effective_sha256",
        }, "host-report-invalid")
        if config["canonical_sha256"] != request["host"]["config_sha256"]:
            return "host-config-mismatch"
        if config["effective_status"] != "observed" or not _canonical_sha256(config["effective_sha256"]):
            return "effective-config-unobserved"

        video = _strict_object(report["video"], {
            "status", "reason", "driver",
        }, "host-report-invalid")
        if video["status"] != "observed" or not isinstance(video["driver"], str):
            return "video-driver-unobserved"
        if video["driver"] != request["host"]["video_driver"]:
            return "host-video-driver-mismatch"
        if report["input_mapping"] != request["host"]["input_mapping"]:
            return "host-input-mapping-mismatch"

        sandbox = _strict_object(report["sandbox"], {
            "schema", "status", "reason", "policy_sha256", "controls",
        }, "host-report-invalid")
        if sandbox["schema"] != SANDBOX_PROBE_SCHEMA:
            return "host-report-invalid"
        if sandbox["status"] != "pass" or sandbox["reason"] != "sandbox-controls-proved":
            return sandbox["reason"] if isinstance(sandbox["reason"], str) else "sandbox-readiness-unproven"
        if not _canonical_sha256(sandbox["policy_sha256"]):
            return "sandbox-policy-unbound"
        controls = _strict_object(sandbox["controls"], {
            "evidence_write", "unrelated_read", "save_read", "save_create",
        }, "host-report-invalid")
        if controls != {
            "evidence_write": "allowed", "unrelated_read": "denied",
            "save_read": "denied", "save_create": "denied",
        }:
            return "save-denial-unproven"

        save = _strict_object(report["save_policy"], {
            "access", "requested", "path",
        }, "host-report-invalid")
        if save != {"access": "deny", "requested": False, "path": None}:
            return "save-access-prohibited"

        observations = _strict_object(report["observations"], {
            "retroarch_presentation", "input_response",
        }, "host-report-invalid")
        for name in ("retroarch_presentation", "input_response"):
            observation = _strict_object(observations[name], {
                "status", "reason", "source",
            }, "host-report-invalid")
            if observation["status"] not in {"missing", "observed"}:
                return "host-observation-invalid"
            if observation["status"] == "observed" and not observation["source"]:
                return "host-observation-source-missing"
            if (observation["status"] == "observed" and isinstance(observation["source"], str)
                    and ("callback" in observation["source"] or "adapter" in observation["source"])):
                return "callback-not-host-observation"
        return None
    except (HostEvidenceError, KeyError, TypeError):
        return "host-report-invalid"


def make_host_evidence(
    request: dict[str, Any],
    sandbox: dict[str, Any],
    *,
    source: str = "synthetic",
    effective_config_sha256: str | None = None,
) -> dict[str, Any]:
    """Create a testable report shape; synthetic output never grants launch."""
    return {
        "schema": HOST_EVIDENCE_SCHEMA,
        "attempt_id": request["attempt_id"],
        "source": source,
        "host": request["host"],
        "profile": request["profile"],
        "config": {
            "canonical_sha256": request["host"]["config_sha256"],
            "effective_status": "observed" if effective_config_sha256 else "missing",
            "effective_sha256": effective_config_sha256,
        },
        "sandbox": sandbox,
        "save_policy": {"access": "deny", "requested": False, "path": None},
        "video": {"status": "missing", "reason": "not-measured", "driver": None},
        "input_mapping": request["host"]["input_mapping"],
        "observations": {
            "retroarch_presentation": {
                "status": "missing", "reason": "not-observed", "source": None,
            },
            "input_response": {
                "status": "missing", "reason": "not-observed", "source": None,
            },
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("sandbox-probe",))
    args = parser.parse_args(argv)
    result = run_sandbox_probe()
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return 0 if result["status"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
