#!/usr/bin/env python3
"""Prepare an isolated RetroArch command without launching the application."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shlex
import stat
import sys
from pathlib import Path
from typing import Any


FIXTURE_ID = "libretro-audio-diagnostic"
SOURCE_RELATIVE = Path("tests/fixtures/libretro_audio_diagnostic.c")
MANIFEST_RELATIVE = Path("tests/fixtures/libretro-audio-manifest.json")
METADATA_RELATIVE = Path("adapters/libretro/gamebloke_libretro.info")
GENERATED_RELATIVE = Path("generated/fixtures")
IMAGE_SIZE = 1024
WRITABLE_PATHS = {
    "savefile_directory": "saves",
    "savestate_directory": "states",
    "playlist_directory": "playlists",
    "cache_directory": "cache",
    "screenshot_directory": "screenshots",
    "input_remapping_directory": "input-remapping",
    "rgui_config_directory": "rgui",
    "core_options_path": "core-options/gamebloke.opt",
    "system_directory": "system",
    "content_history_path": "history/content_history.lpl",
    "content_favorites_path": "history/favorites.lpl",
    "content_history_directory": "history",
    "content_favorites_directory": "history",
    "recording_output_directory": "recordings",
    "recording_config_directory": "recordings/config",
    "log_dir": "logs",
    "runtime_log_directory": "runtime-logs",
}
WRITABLE_FILE_KEYS = {
    "core_options_path", "content_history_path", "content_favorites_path",
}


class PrepareError(Exception):
    """A user-facing, content-free preparation refusal."""


def _refuse(reason: str) -> None:
    raise PrepareError(reason)


def _check_text(value: str, label: str, *, config_value: bool = False) -> None:
    if any(0xD800 <= ord(character) <= 0xDFFF for character in value):
        _refuse(f"{label}-undecodable")
    try:
        encoded = os.fsencode(value)
        if os.fsdecode(encoded) != value:
            _refuse(f"{label}-undecodable")
    except (UnicodeError, ValueError):
        _refuse(f"{label}-undecodable")
    if "\x00" in value or any(ord(ch) < 32 or ord(ch) == 127 for ch in value):
        _refuse(f"{label}-control-character")
    if config_value and ('"' in value or "\\" in value):
        _refuse(f"{label}-config-unsafe")


def _reject_parent_parts(path: Path, label: str) -> None:
    if ".." in path.parts:
        _refuse(f"{label}-parent-traversal")


def _reject_symlink_components(path: Path, label: str) -> None:
    """Reject symlinks in existing components before any resolve operation."""
    path = Path(os.path.abspath(os.fspath(path)))
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            mode = current.lstat().st_mode
        except FileNotFoundError:
            continue
        except OSError:
            _refuse(f"{label}-path-unreadable")
        if stat.S_ISLNK(mode):
            _refuse(f"{label}-symlink")


def _input_path(raw: str, label: str, *, regular: bool = False,
                directory: bool = False) -> Path:
    path = Path(raw)
    _check_text(raw, label)
    _reject_parent_parts(path, label)
    if not path.is_absolute():
        _refuse(f"{label}-must-be-absolute")
    _reject_symlink_components(path, label)
    try:
        resolved = path.resolve(strict=True)
        mode = resolved.lstat().st_mode
    except (OSError, RuntimeError):
        _refuse(f"{label}-missing")
    if regular and not stat.S_ISREG(mode):
        _refuse(f"{label}-not-regular")
    if directory and not stat.S_ISDIR(mode):
        _refuse(f"{label}-not-directory")
    return resolved


def _contained(path: Path, root: Path, label: str) -> Path:
    try:
        path.relative_to(root)
    except ValueError:
        _refuse(f"{label}-outside-allowed-root")
    return path


def _disjoint(left: Path, right: Path, label: str) -> None:
    if left == right or left in right.parents or right in left.parents:
        _refuse(f"{label}-overlap")


def _platform_suffix() -> str:
    system = platform.system()
    machine = platform.machine().lower()
    if system == "Linux" and machine in ("x86_64", "amd64"):
        return ".so"
    if system == "Darwin" and machine in ("arm64", "aarch64"):
        return ".dylib"
    _refuse("unsupported-platform")
    raise AssertionError("unreachable")


def _find_fixture_entry(manifest: Any) -> dict[str, Any]:
    matches: list[dict[str, Any]] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            if value.get("id") == FIXTURE_ID or value.get("fixture_id") == FIXTURE_ID:
                matches.append(value)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(manifest)
    if len(matches) != 1:
        _refuse("fixture-authority-entry")
    return matches[0]


def _field(entry: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in entry:
            return entry[key]
    return None


def _source_sha256(checkout: Path, entry: dict[str, Any]) -> str:
    source = checkout / SOURCE_RELATIVE
    _reject_symlink_components(source, "fixture-source")
    try:
        source_bytes = source.read_bytes()
    except OSError:
        _refuse("fixture-source-missing")
    digest = hashlib.sha256(source_bytes).hexdigest()
    source_record = entry.get("source")
    if not isinstance(source_record, dict):
        _refuse("fixture-source-record")
    if (source_record.get("path") != SOURCE_RELATIVE.as_posix() or
            source_record.get("revision") != f"sha256:{digest}"):
        _refuse("fixture-source-revision")
    return digest


def _validate_fixture_authority(checkout: Path) -> tuple[dict[str, Any], str]:
    manifest_path = checkout / MANIFEST_RELATIVE
    _reject_symlink_components(manifest_path, "fixture-manifest")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        _refuse("fixture-manifest-invalid")
    entry = _find_fixture_entry(manifest)
    expected = entry.get("expected")
    provenance = expected.get("provenance_class") if isinstance(expected, dict) else None
    permitted = entry.get("permitted_use")
    bios = entry.get("bios_requirement")
    if provenance != "project-authored":
        _refuse("fixture-not-project-authored")
    if permitted != ["local-only"]:
        _refuse("fixture-not-local-only")
    if bios != "none":
        _refuse("fixture-bios-requirement")
    return entry, _source_sha256(checkout, entry)


def _image_sha256(path: Path) -> str:
    try:
        with path.open("rb") as stream:
            data = stream.read(IMAGE_SIZE + 1)
    except OSError:
        _refuse("diagnostic-unreadable")
    if len(data) != IMAGE_SIZE:
        _refuse("diagnostic-size")
    return hashlib.sha256(data).hexdigest()


def _declared_image_sha256(entry: dict[str, Any]) -> str | None:
    build = entry.get("build")
    artifact = build.get("artifact") if isinstance(build, dict) else None
    value = artifact.get("sha256") if isinstance(artifact, dict) else None
    return value if isinstance(value, str) else None


def _declared_artifact_path(entry: dict[str, Any]) -> str | None:
    build = entry.get("build")
    artifact = build.get("artifact") if isinstance(build, dict) else None
    value = artifact.get("path") if isinstance(artifact, dict) else None
    return value if isinstance(value, str) else None


def _format_config(values: dict[str, str]) -> str:
    lines = []
    for key, value in values.items():
        _check_text(value, key, config_value=True)
        lines.append(f'{key} = "{value}"')
    lines.extend([
        'config_save_on_exit = "false"',
        'history_list_enable = "false"',
        'core_info_cache_enable = "false"',
        "",
    ])
    return "\n".join(lines)


def _write_config(root: Path, content: str) -> None:
    directory_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        root_fd = os.open(os.fspath(root), directory_flags)
    except OSError:
        _refuse("task-root-open")
    try:
        existing = os.listdir(root_fd)
        if "retroarch.cfg" in existing:
            try:
                candidate_mode = os.stat(
                    "retroarch.cfg", dir_fd=root_fd, follow_symlinks=False
                ).st_mode
            except OSError:
                _refuse("task-root-output-unreadable")
            if stat.S_ISLNK(candidate_mode):
                _refuse("task-root-output-symlink")
        if existing:
            _refuse("task-root-not-empty")
        directories = {"xdg-config", "tmp"}
        for key, relative in WRITABLE_PATHS.items():
            if key in WRITABLE_FILE_KEYS:
                relative = Path(relative).parent.as_posix()
            if relative not in ("", "."):
                directories.add(relative)
        for relative in sorted(directories):
            parent = root_fd
            parts = Path(relative).parts
            for part in parts:
                try:
                    os.mkdir(part, mode=0o700, dir_fd=parent)
                except FileExistsError:
                    pass
                next_fd = os.open(part, directory_flags, dir_fd=parent)
                if parent != root_fd:
                    os.close(parent)
                parent = next_fd
            if parent != root_fd:
                os.close(parent)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open("retroarch.cfg", flags, 0o600, dir_fd=root_fd)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(content)
    except PrepareError:
        raise
    except OSError:
        _refuse("task-root-write")
    finally:
        os.close(root_fd)


def prepare(args: argparse.Namespace) -> str:
    checkout = Path(__file__).resolve().parent.parent
    build_root = _input_path(str(checkout / "build"), "build-root", directory=True)
    prefix = _input_path(args.prefix, "prefix", directory=True)
    diagnostic = _input_path(args.diagnostic, "diagnostic", regular=True)
    task_root = _input_path(args.task_root, "task-root", directory=True)
    executable = _input_path(args.retroarch, "retroarch", regular=True)
    if not os.access(executable, os.X_OK):
        _refuse("retroarch-not-executable")
    _contained(task_root, build_root, "task-root")

    suffix = _platform_suffix()
    module = prefix / "lib/libretro" / f"gamebloke_libretro{suffix}"
    info = prefix / "share/libretro/info/gamebloke_libretro.info"
    module = _input_path(str(module), "module", regular=True)
    info = _input_path(str(info), "metadata", regular=True)
    if args.core is not None:
        override = _input_path(args.core, "core", regular=True)
        if override != module:
            _refuse("core-does-not-match-installed-module")
    checkout_info = checkout / METADATA_RELATIVE
    _reject_symlink_components(checkout_info, "checkout-metadata")
    try:
        if info.read_bytes() != checkout_info.read_bytes():
            _refuse("metadata-mismatch")
    except OSError:
        _refuse("metadata-missing")

    entry, source_digest = _validate_fixture_authority(checkout)
    expected_relative = GENERATED_RELATIVE / f"libretro-audio-diagnostic-{source_digest}.gba"
    if _declared_artifact_path(entry) != expected_relative.as_posix():
        _refuse("fixture-artifact-path")
    binary_root = _input_path(str(diagnostic.parent.parent.parent),
                              "diagnostic-binary-root", directory=True)
    _contained(binary_root, build_root, "diagnostic-binary-root")
    expected = binary_root / expected_relative
    if diagnostic.suffix != ".gba" or diagnostic != expected:
        _refuse("diagnostic-path-or-extension")
    if _declared_image_sha256(entry) != _image_sha256(diagnostic):
        _refuse("diagnostic-digest")

    _disjoint(task_root, prefix, "task-and-prefix")
    _disjoint(task_root, diagnostic, "task-and-diagnostic")
    _disjoint(prefix, diagnostic, "prefix-and-diagnostic")

    config_values = {
        "libretro_directory": str(module.parent),
        "libretro_info_path": str(info.parent),
        **{key: str(task_root / value) for key, value in WRITABLE_PATHS.items()},
    }
    config = _format_config(config_values)
    # Validate command path text separately; shell quoting keeps ordinary shell syntax as data.
    argv = [
        "env",
        f"XDG_CONFIG_HOME={task_root / 'xdg-config'}",
        f"TMPDIR={task_root / 'tmp'}",
        str(executable), "--config", str(task_root / "retroarch.cfg"),
        "-L", str(module), str(diagnostic),
    ]
    for value in argv:
        _check_text(value, "command")
    _write_config(task_root, config)
    return shlex.join(argv)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--diagnostic", required=True)
    parser.add_argument("--task-root", required=True)
    parser.add_argument("--retroarch", required=True)
    parser.add_argument("--core")
    args = parser.parse_args(argv)
    try:
        command = prepare(args)
    except PrepareError as error:
        print(f"prepare-retroarch: {error}", file=sys.stderr)
        return 2
    print(command)
    print("prepare-retroarch: command prepared only; RetroArch was not run", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
